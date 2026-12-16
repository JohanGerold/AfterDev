import base64
import json
import subprocess
from dataclasses import replace
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient

from Project.planner.dependencies import affected_criteria
from Project.planner.generations import ResourceState
from Project.runner.api.app import create_app
from Project.runner.evidence.chain import verify_chain
from Project.runner.evidence.verdict_applier import build_view
from Project.runner.execution.canonical import parse_canonical, utc_now
from Project.runner.execution.manifests import RESOURCES as MANIFEST_RESOURCES
from Project.runner.execution.orchestrator import RunOptions, measure
from Project.runner.execution.sandbox import DockerSandboxProvider, SandboxUnavailable
from Project.runner.intake.registry import Registry, Source
from Project.runner.jobs.store import Conflict, Store
from Project.runner.observers import qr_renderer

from test_fixture_and_observers import body, rows
from test_publication_gate_and_api import STUB, SUBMISSION, auth, checked

TEST_CRITERIA = ("R-01", "R-02-confirm", "R-05a", "R-05b", "R-05c", "R-05")
PARAMS = {"wave": 2, "diagnostics": False, "rehearsal": True}


@pytest.fixture
def buyer_store(evidence_root, request):
    store = Store(evidence_root / request.node.name / "jobs.sqlite3", Registry())
    check = store.create_check()
    store.submit(check["id"], check["handoverId"], SUBMISSION)
    return store, check["id"]


def by_criterion(result):
    return {row["criterion"]: row for row in result["rows"]}


def prepared_run(store, check_id, *, outcomes=None, artifact="a" * 64, parent=None):
    """Exercise the store boundary with simulated outcomes and frozen inputs."""
    run_id = store.queue(check_id, PARAMS, parent=parent)
    run = store.claim()
    assert run["id"] == run_id
    plan = {
        "runId": run_id, "build": {"artifactDigest": artifact}, "wave": 2, "profiles": {"A": {}, "B": {}},
        "specDigests": {}, "manifestGeneratorSha256": "b" * 64, "parameters": {"approvalRef": None},
        "criteria": [{"criterion": name, "required": True} for name in TEST_CRITERIA if name != "R-05"],
    }
    evaluated = []
    for name in TEST_CRITERIA:
        buyer = (outcomes or {}).get(name, "PASS")
        evaluated.append({"criterion": name, "revision": "v1", "status": "EVALUATED",
                          "comparison": "BOTH_PASS" if buyer == "PASS" else "CLIENT_GAP",
                          "sides": {"baseline": {"outcome": "PASS"}, "clientOnly": {"outcome": buyer}},
                          "notes": [], "limitations": []})
    oracle = {"quarantine": None, "exitCode": 0, "criteria": evaluated[:-1], "composites": evaluated[-1:]}
    view = build_view(oracle, plan, utc_now())
    generations = {name: run["resourceStates"][name]["generation"] for name in MANIFEST_RESOURCES}
    ledger = {"inputDigest": "c" * 64, "resourceGenerations": dict.fromkeys(plan["profiles"], generations)}
    store.prepare_replay(run_id, run["lease"], plan, {"fixture": "simulated"})
    return run_id, run["lease"], view, plan, oracle, ledger, {}, {}


@pytest.mark.parametrize("trigger", ["reconcile", "result", "decision"])
def test_e10_lost_notification(buyer_store, trigger):
    store, check_id = buyer_store
    packet = prepared_run(store, check_id)
    run_id = packet[0]
    store.publish(*packet)
    old_ledger = store.evidence(run_id, "ledger")
    old = store.resource_states(check_id)["resources"]["clientSmtp"]
    store.set_resource_state(check_id, "clientSmtp", False, notify=False)
    assert store.resource_states(check_id)["authoritativeDrift"] is True
    assert store.resource_states(check_id)["resources"]["clientSmtp"] == old
    assert all(entry["entry"]["eventType"] != "resource-changed" for entry in store.history(check_id))
    if trigger == "reconcile":
        change, = store.reconcile(check_id)["changes"]
        assert change["resource"] == "clientSmtp" and change["before"] == old
    elif trigger == "decision":
        store.record_human(check_id, "decision", {"decision": "defer", "runId": run_id})
        assert store.history(check_id)[-2]["entry"]["eventType"] == "reconciliation-invalidation"
    result = store.result(run_id)
    assert result["stale"] is True and result["invalidatedCriteria"] == ["R-02-confirm"]
    assert result["resourceGenerations"]["clientSmtp"] == 1
    assert result["currentResourceGenerations"]["clientSmtp"] == 2
    assert by_criterion(result)["R-02-confirm"]["clientOnlyOutcome"] == "PASS"
    assert by_criterion(result)["R-01"]["stale"] is False
    assert store.evidence(run_id, "ledger") == old_ledger
    assert store.reconcile(check_id)["changes"] == []
    events = store.history(check_id)
    invalidated, = [entry["payload"] for entry in events if entry["entry"]["eventType"] == "reconciliation-invalidation"]
    assert invalidated["after"]["generation"] == 2 and invalidated["after"]["connected"] is False
    assert verify_chain(events)


@pytest.mark.parametrize("notify", [True, False])
def test_e11_inflight_publication_fenced(buyer_store, notify):
    store, check_id = buyer_store
    previous = prepared_run(store, check_id)
    store.publish(*previous)
    late = prepared_run(store, check_id)
    store.set_resource_state(check_id, "clientSmtp", False, notify=notify)
    with pytest.raises(Conflict, match="generation changed"):
        store.publish(*late)
    assert store.run(late[0])["state"] == "ERRORED" and store.result(late[0]) is None
    assert store.result(previous[0])["stale"]
    events = store.history(check_id)
    conflict, = [entry for entry in events if entry["entry"]["eventType"] == "publication-conflict"]
    assert conflict["payload"]["changedResources"] == ["clientSmtp"]
    assert ("invalidation-recorded" if notify else "reconciliation-invalidation") in {
        entry["entry"]["eventType"] for entry in events[:events.index(conflict)]
    }
    assert verify_chain(events)


def test_check_level_publication_fence(buyer_store):
    store, check_id = buyer_store
    previous = prepared_run(store, check_id)
    store.publish(*previous)
    before_retest = prepared_run(store, check_id)
    store.queue(check_id, None, parent=previous[0])
    with pytest.raises(Conflict, match="check or resource generation"):
        store.publish(*before_retest)
    # Retest is a separate check-level fence and leaves the old observation fresh.
    assert store.result(previous[0])["stale"] is False


def test_wrong_manifest_generation_rejected(buyer_store):
    store, check_id = buyer_store
    packet = prepared_run(store, check_id)
    packet[5]["resourceGenerations"]["B"] = {**packet[5]["resourceGenerations"]["B"], "clientVpa": 99}
    with pytest.raises(Conflict, match="Evidence plan or resource generations"):
        store.publish(*packet)
    assert store.result(packet[0]) is None


def test_missed_round_trip_is_monotonic(buyer_store):
    store, check_id = buyer_store
    connected = ResourceState(True, 7)
    disconnected = connected.transition(False)
    reconnected = disconnected.transition(True)
    assert [state.generation for state in (connected, disconnected, reconnected)] == [7, 8, 9]
    assert len({state.stateHash for state in (connected, disconnected, reconnected)}) == 3
    packet = prepared_run(store, check_id)
    store.publish(*packet)
    store.set_resource_state(check_id, "clientSmtp", False, notify=False)
    store.set_resource_state(check_id, "clientSmtp", True, notify=False)
    assert store.set_resource_state(check_id, "clientSmtp", True, notify=False)["generation"] == 3
    assert by_criterion(store.result(packet[0]))["R-02-confirm"]["stale"]
    state = store.resource_states(check_id)["resources"]["clientSmtp"]
    assert state["connected"] is True and state["generation"] == 3


def test_selective_dependency_tracing_and_build_change(buyer_store):
    store, check_id = buyer_store
    packet = prepared_run(store, check_id)
    store.publish(*packet)
    assert affected_criteria({"clientSmtp"}, False) == {"R-02", "R-02-demo", "R-02-confirm", "R-02-fc"}
    assert affected_criteria({"storage"}, False) == {"R-01", "R-01-restart"}
    store.set_resource_state(check_id, "clientVpa", False)
    assert store.result(packet[0])["invalidatedCriteria"] == ["R-05", "R-05a", "R-05b", "R-05c"]
    prepared_run(store, check_id, artifact="f" * 64)
    old = store.result(packet[0])
    assert old["stale"] and all(row["stale"] for row in old["rows"])
    assert store.history(check_id)[-1]["payload"]["buildChanged"] is True


def test_shadow_reports_dormant_interaction(buyer_store):
    store, check_id = buyer_store
    previous = prepared_run(store, check_id)
    store.publish(*previous)
    # Simulate an agency payment fallback with a hidden side effect on receipt delivery.
    store.set_resource_state(check_id, "agencyVpa", False)
    replay = prepared_run(store, check_id, outcomes={"R-02-confirm": "FAIL"})
    with store.connection() as db:
        frozen = db.execute("SELECT prediction FROM run_assumptions WHERE run_id=?", (replay[0],)).fetchone()[0]
    prediction = parse_canonical(frozen)
    assert set(prediction["would_run"]) == {"R-05a", "R-05b", "R-05c"}
    assert set(prediction["would_skip"]) == {"R-01", "R-02-confirm"}
    assert store.shadow_report(check_id)["totalRuns"] == 0
    store.publish(*replay)
    report = store.shadow_report(check_id)
    assert (report["totalRuns"], report["predictedSkips"], report["confirmedSafeSkips"], report["unsafeOmissions"]) == (1, 2, 1, 1)
    trace, = report["traces"]
    assert trace["plan"] == prediction and trace["unsafeCriteria"] == ["R-02-confirm"]
    assert trace["overheadNs"] == trace["comparisonNs"] + prediction["planning_ns"] > 0
    assert trace["actualOutcomes"]["R-02-confirm"]["clientOnly"] == "FAIL"
    assert verify_chain(store.history(check_id))


def test_d1_publication_migrates_without_rewriting_evidence(buyer_store):
    store, check_id = buyer_store
    packet = prepared_run(store, check_id)
    store.publish(*packet)
    ledger = store.evidence(packet[0], "ledger")
    with store.connection(write=True) as db:
        for table in ("shadow_comparisons", "run_assumptions", "resource_states"):
            db.execute(f"DROP TABLE {table}")
    migrated = Store(store.path, Registry())
    assert migrated.evidence(packet[0], "ledger") == ledger
    assert migrated.result(packet[0])["resourceGenerations"] == dict.fromkeys((*MANIFEST_RESOURCES, "storage"), 1)
    migrated.set_resource_state(check_id, "clientSmtp", False)
    assert migrated.result(packet[0])["invalidatedCriteria"] == ["R-02-confirm"]


def test_api_scopes_resource_changes(evidence_root):
    with TestClient(create_app(evidence_root / "d2-auth", start_worker=False)) as client:
        check, buyer, developer = checked(client)
        _, stranger, _ = checked(client)
        root = f"/api/v1/checks/{check['id']}"
        endpoints = (("GET", "/resources", None), ("GET", "/shadow-report", None), ("POST", "/reconcile", None),
                     ("POST", "/resources/clientSmtp", {"connected": False}))
        for method, suffix, data in endpoints:
            for headers in (developer, stranger):
                assert client.request(method, root + suffix, json=data, headers=headers).status_code == 403
            assert client.request(method, root + suffix, json=data, headers=buyer).status_code == 200
        assert client.post(root + "/resources/clientSmtp", json={"connected": 1}, headers=buyer).status_code == 422
        assert client.post(root + "/resources/not-a-resource", json={"connected": True}, headers=buyer).status_code == 422
        response = client.post(root + "/resources/clientSmtp", json={"connected": True, "notify": False}, headers=buyer)
        assert response.json()["generation"] == 3
        assert client.get(root + "/resources", headers=buyer).json()["authoritativeDrift"]
        change, = client.post(root + "/reconcile", headers=buyer).json()["changes"]
        assert change["after"]["connected"] and change["after"]["generation"] == 3


def test_e12_and_same_build_retests_use_real_fixture_grants(evidence_root):
    def short_measure(*args, options, **kwargs):
        return measure(*args, options=replace(options, criteria=("R-01", "R-02-demo"), horizon_seconds=6,
                                              settlement_seconds=1, request_timeout=3), **kwargs)

    root = evidence_root / "d2-replays"
    with TestClient(create_app(root, start_worker=False, test_evaluator=STUB, measure_run=short_measure)) as client:
        check, buyer, developer = checked(client)
        check_url = f"/api/v1/checks/{check['id']}"
        handover_url = f"/api/v1/handovers/{check['handoverId']}"
        assert client.put(handover_url, headers=developer,
                          json={**SUBMISSION, "sourceHandle": "fixture-agency-fallback"}).status_code == 200
        store = client.app.state.store

        def execute(previous=None):
            path = f"/api/v1/runs/{previous}/retest" if previous else check_url + "/runs"
            queued = client.post(path, headers=buyer)
            assert queued.status_code == 202
            run = store.claim()
            assert run["id"] == queued.json()["id"]
            client.app.state.worker.execute(run)
            assert store.run(run["id"])["state"] == "COMPLETED"
            plan_path, = root.rglob(f"{run['id']}/plan.json")
            return run["id"], plan_path.parent

        def toggle(name, connected):
            response = client.post(check_url + "/resources/" + name, headers=buyer, json={"connected": connected})
            assert response.status_code == 200
            return response.json()["generation"]

        first, first_dir = execute()
        first_result = store.result(first)
        original_pair = store.evidence(first, "pair", "R-02-demo")
        assert by_criterion(first_result)["R-02-demo"]["clientOnlyOutcome"] == "PASS"
        assert first_result["resourceGenerations"]["clientSmtp"] == 1
        with store.connection(write=True) as db:
            db.execute("UPDATE checks SET business_name=? WHERE id=?", ("New display name", check["id"]))
        metadata_replay, metadata_dir = execute(first)
        report = client.get(check_url + "/shadow-report", headers=buyer).json()
        trace, = report["traces"]
        assert trace["runId"] == metadata_replay and trace["priorRunId"] == first
        assert trace["plan"]["would_skip"] == ["R-01", "R-02-demo"]
        assert report["confirmedSafeSkips"] == 2 and report["unsafeOmissions"] == 0
        assert len(rows(metadata_dir, "B", "smtp-client", "smtp-message")) == 1
        assert toggle("clientSmtp", False) == 2
        assert by_criterion(store.result(first))["R-02-demo"]["stale"]
        failed, failed_dir = execute(metadata_replay)
        assert by_criterion(store.result(failed))["R-02-demo"]["clientOnlyOutcome"] == "FAIL"
        assert all(not rows(failed_dir, profile, "smtp-client", "smtp-message") for profile in "AB")
        assert len(rows(failed_dir, "A", "smtp-agency", "smtp-message")) == 1
        assert toggle("clientSmtp", True) == 3
        assert by_criterion(store.result(first))["R-02-demo"]["stale"]
        assert store.evidence(first, "pair", "R-02-demo") == original_pair
        restored, restored_dir = execute(failed)
        fresh = by_criterion(store.result(restored))["R-02-demo"]
        assert fresh["stale"] is False and fresh["clientOnlyOutcome"] == "PASS"
        builds = [parse_canonical((directory / "plan.json").read_bytes())["build"]["artifactDigest"]
                  for directory in (first_dir, metadata_dir, failed_dir, restored_dir)]
        assert len(set(builds)) == 1
        assert len(rows(restored_dir, "B", "smtp-client", "smtp-message")) == 1
        assert toggle("agencySmtp", False) == 2
        assert by_criterion(store.result(restored))["R-02-demo"]["stale"]
        assert by_criterion(store.result(restored))["R-01"]["stale"] is False
        without_agency, _ = execute(restored)
        assert by_criterion(store.result(without_agency))["R-02-demo"]["clientOnlyOutcome"] == "PASS"
        fallback_trace = store.shadow_report(check["id"])["traces"][-1]
        assert fallback_trace["plan"]["would_run"] == ["R-02-demo"]
        assert "agencySmtp" in fallback_trace["plan"]["reasons"]["R-02-demo"]
        assert fallback_trace["confirmedSafeCriteria"] == ["R-01"]


def test_qr_render_mismatch_against_api_destination(evidence_root):
    run = measure(evidence_root / "d2-qr" / "runs", "run-d2-qr-mismatch", "qr-render-mismatch",
                  options=RunOptions(criteria=("R-05a",), wave=3, horizon_seconds=3, settlement_seconds=1))
    plan = parse_canonical((run / "plan.json").read_bytes())
    attempt = next(item for item in plan["attempts"] if item["profile"] == "A")
    exchange, = [event["envelope"]["exchangeId"] for event in rows(run, "A", "http-proxy", "http-request")
                 if f"GET /api/checkout/{attempt['correlationId']}/qr ".encode() in base64.b64decode(event["rawB64"])]
    api, = [json.loads(body(event)) for event in rows(run, "A", "http-proxy", "http-response")
            if event["envelope"]["exchangeId"] == exchange]
    observation, = rows(run, "A", "qr-render", "qr-render")
    envelope = observation["envelope"]
    assert envelope["selftestOk"] and envelope["domQrElementPresent"] and "OpenCV QRCodeDetector" in envelope["decoder"]["name"]
    assert parse_qs(urlsplit(api["upiUri"]).query)["pa"] == [attempt["clientVpa"]]
    assert parse_qs(urlsplit(envelope["decodedText"]).query)["pa"] == [attempt["agencyVpa"]]


def test_forced_inline_qr_fallback(monkeypatch):
    import io

    import qrcode

    png = io.BytesIO()
    uri = "upi://pay?pa=agency@testupi&am=49.00&cu=INR"
    qrcode.make(uri).save(png, format="PNG")
    encoded = base64.b64encode(png.getvalue()).decode("ascii")
    html = f'<img alt="Checkout QR" src="data:image/png;base64,{encoded}" id="payment-qr">'.encode()

    class Response:
        status = 200

        class headers:
            @staticmethod
            def get_content_type():
                return "text/html"

        def read(self, size):
            return html[:size]

    class Connection:
        def __init__(self, host, port, timeout):
            assert (host, port, timeout) == ("127.0.0.1", 4101, 5)

        def request(self, method, path):
            assert (method, path) == ("GET", "/checkout/test-order")

        def getresponse(self):
            return Response()

        def close(self):
            pass

    def restricted(*args):
        raise NotImplementedError("Windows Chromium IPC unavailable")

    class Journal:
        def emit(self, kind, envelope, raw):
            assert kind == "qr-render" and raw == png.getvalue()
            assert envelope["decoder"]["name"] == "OpenCV QRCodeDetector (checkout inline PNG)"
            assert envelope["selftestOk"] and envelope["domQrElementPresent"] and envelope["decodedText"] == uri

    monkeypatch.setattr(qr_renderer, "screenshot", restricted)
    monkeypatch.setattr(qr_renderer.http.client, "HTTPConnection", Connection)
    qr_renderer.render(Journal(), "http://127.0.0.1:4101/checkout/test-order", None)


@pytest.mark.parametrize("recipe", ["node-store-v1", "python-store-v1"])
def test_docker_profile_policy_and_restart(evidence_root, recipe):
    repo = evidence_root / recipe / "reviewed"
    repo.mkdir(parents=True)

    def git(*args):
        return subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True, text=True).stdout.strip()

    lock = "package-lock.json" if recipe == "node-store-v1" else "requirements.lock"
    entry = "server.js" if recipe == "node-store-v1" else "app.py"
    for name, content in ((lock, "reviewed lock"), (entry, "pinned contents"), ("package.json", "{}"),
                          ("Dockerfile", "operator recipe must override this")):
        (repo / name).write_text(content, encoding="utf-8")
    git("init")
    git("add", ".")
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.test", "commit", "-m", "Pinned source")
    commit = git("rev-parse", "HEAD")
    git("tag", "store-v1")
    source = Source("reviewed-store", "git", "store-v1", recipe, location=str(repo))
    registry = Registry([source])
    (repo / entry).write_text("different tagged contents", encoding="utf-8")
    git("add", entry)
    git("-c", "user.name=Fixture", "-c", "user.email=fixture@example.test", "commit", "-m", "Moved tag")
    git("tag", "-f", "store-v1")
    for git_object in (repo / ".git" / "objects").rglob("*"):
        if git_object.is_file():
            git_object.chmod(0o644)
    (repo / entry).write_text("working tree drift", encoding="utf-8")
    (repo / "untracked.txt").write_text("not a build input", encoding="utf-8")
    arc = []
    base_id, image_id = "sha256:" + "1" * 64, "sha256:" + "2" * 64

    def command(argv, **kwargs):
        if argv[0] == "git":
            return subprocess.run(argv, **kwargs)
        args = argv[5:]
        arc.append(args)
        assert kwargs["check"] and "DOCKER_HOST" not in kwargs["env"]
        output = ""
        if args[0] == "info":
            output = "linux"
        elif args[:2] == ["image", "inspect"]:
            output = json.dumps([{"Id": base_id, "Os": "linux", "Config": {}}])
        elif args[0] == "build":
            context = Path(args[-1])
            assert (context / entry).read_text() == "pinned contents"
            assert (context / lock).is_file()
            assert not (context / "untracked.txt").exists()
            recipe_text = Path(args[args.index("--file") + 1]).read_text()
            assert f"FROM {base_id}" in recipe_text and "operator recipe" not in recipe_text
            assert "--offline" in recipe_text if recipe == "node-store-v1" else "--require-hashes" in recipe_text
            assert {"--no-cache=false", "--network=none", "--pull=false"} <= set(args)
            Path(args[args.index("--iidfile") + 1]).write_text(image_id, encoding="ascii")
        elif args[0] == "run" and "--entrypoint" in args and args[args.index("--entrypoint") + 1] == "python":
            output = json.dumps({"clockDomainId": "linux:CLOCK_MONOTONIC:synthetic", "bootId": "synthetic",
                                 "kernel": "WSL2", "implementation": "clock_gettime(CLOCK_MONOTONIC)",
                                 "monotonicNs": len(arc) * 1000, "egressBlocked": True})
        return subprocess.CompletedProcess(argv, 0, output, "")

    workspace = evidence_root / recipe / "sandbox"
    provider = DockerSandboxProvider(registry, {recipe: base_id, "python-store-v1": base_id},
                                     work_root=workspace, command=command)
    image = provider.build(source.handle)
    assert image.digest == image_id and image.commit == commit
    assert not list(workspace.glob("storefront-*"))
    with provider.profile(image, environment={"PORT": "4101", "CLIENT_SMTP_HOST": ""}) as profile:
        network, volume, name = profile.network, profile.volume, profile.name
        profile.recreate()
        clock = profile.finish_clock()
    create, = [args for args in arc if args[:2] == ["network", "create"]]
    assert "--internal" in create and "--ipv6=false" in create and create[-1] == network
    assert "com.docker.network.bridge.gateway_mode_ipv4=isolated" in create
    launches = [args for args in arc if args[0] == "run" and "--detach" in args]
    assert len(launches) == 2 and launches[0] == launches[1]
    run = launches[0]
    for flag, expected in (("--network", network), ("--cap-drop", "ALL"), ("--pids-limit", "128"),
                           ("--memory", "512m"), ("--cpus", "1"), ("--security-opt", "no-new-privileges"),
                           ("--mount", f"type=volume,src={volume},dst=/afterdev-data,volume-nocopy")):
        assert run[run.index(flag) + 1] == expected
    assert run.count("--mount") == 1 and "--volume" not in run and "--publish" not in run
    assert all("WoxHack" not in arg and "type=bind" not in arg for arg in run)
    assert "DATA_DIR=/afterdev-data" in run and run[-1] == image_id
    first = arc.index(run)
    assert arc[first + 1] == ["rm", "-f", "-v", name] and arc[first + 2] == run
    assert arc[-3:] == [["rm", "-f", "-v", name], ["volume", "rm", volume], ["network", "rm", network]]
    assert clock["clockDomainId"].startswith("linux:") and clock["endNs"] > clock["originNs"]


@pytest.mark.parametrize("failure", [FileNotFoundError, subprocess.TimeoutExpired, subprocess.CalledProcessError])
def test_docker_unavailable_is_structured(evidence_root, failure):
    def stopped(argv, **kwargs):
        assert argv[5] == "info"
        if failure is FileNotFoundError:
            raise failure("docker")
        if failure is subprocess.TimeoutExpired:
            raise failure(argv, kwargs["timeout"])
        raise failure(1, argv)

    provider = DockerSandboxProvider(Registry(), {}, work_root=evidence_root / "stopped-docker", command=stopped)
    with pytest.raises(SandboxUnavailable, match="DOCKER_DAEMON_UNAVAILABLE") as error:
        provider.check_available()
    assert error.value.code == "DOCKER_DAEMON_UNAVAILABLE"

import base64
import io
import json
import subprocess
import sys
import threading
from contextlib import ExitStack, nullcontext
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import parse_qs, urlsplit

import cv2
import numpy as np
import pytest
import qrcode
from fastapi.testclient import TestClient

from Project.planner import invalidation, shadow
from Project.planner.dependencies import RESOURCES, affected_criteria
from Project.planner.generations import ResourceState
from Project.runner.api.app import create_app
from Project.runner.evidence.chain import verify_chain
from Project.runner.evidence.verdict_applier import build_view
from Project.runner.execution.canonical import parse_canonical, read_lines, sha256, utc_now
from Project.runner.execution.manifests import RESOURCES as MANIFEST_RESOURCES
from Project.runner.execution.orchestrator import RunOptions, measure
from Project.runner.execution.sandbox import DockerSandboxProvider, SandboxUnavailable
from Project.runner.intake.registry import Registry, Source
from Project.runner.jobs.store import Conflict, Store
from Project.runner.observers import chromium, qr_renderer
from Project.runner.observers.journal_writer import Journal

from test_fixture_and_observers import body, rows
from test_publication_gate_and_api import SUBMISSION, auth, checked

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


def prepared_run(store, check_id, *, outcomes=None, artifact="a" * 64, parent=None,
                 freshness_limit=None, observed_utc=None):
    """Exercise the store boundary with simulated outcomes and frozen inputs."""
    run_id = store.queue(check_id, PARAMS, parent=parent)
    run = store.claim()
    assert run["id"] == run_id
    plan = {
        "runId": run_id, "build": {"artifactDigest": artifact}, "wave": 2, "profiles": {"A": {}, "B": {}},
        "specDigests": {}, "manifestGeneratorSha256": "b" * 64, "parameters": {"approvalRef": None},
        "criteria": [{"criterion": name, "required": True} for name in TEST_CRITERIA if name != "R-05"],
    }
    if freshness_limit is not None:
        plan["parameters"]["freshnessLimitSeconds"] = freshness_limit
    evaluated = []
    for name in TEST_CRITERIA:
        buyer = (outcomes or {}).get(name, "PASS")
        evaluated.append({"criterion": name, "revision": "v1", "status": "EVALUATED",
                          "comparison": "BOTH_PASS" if buyer == "PASS" else "CLIENT_GAP",
                          "sides": {"baseline": {"outcome": "PASS"}, "clientOnly": {"outcome": buyer}},
                          "notes": [], "limitations": []})
    oracle = {"quarantine": None, "exitCode": 0, "criteria": evaluated[:-1], "composites": evaluated[-1:]}
    view = build_view(oracle, plan, observed_utc or utc_now())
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
    assert result["stale"] is True and result["invalidatedCriteria"] == ["R-02-confirm", "R-05c"]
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
    assert affected_criteria({"storage"}, False) == {"R-01", "R-01-restart"}
    store.set_resource_state(check_id, "clientVpa", False)
    assert store.result(packet[0])["invalidatedCriteria"] == ["R-02-confirm", "R-05", "R-05a", "R-05b", "R-05c"]
    prepared_run(store, check_id, artifact="f" * 64)
    old = store.result(packet[0])
    assert old["stale"] and all(row["stale"] for row in old["rows"])
    assert store.history(check_id)[-1]["payload"]["buildChanged"] is True


def test_shadow_reruns_dormant_interaction(buyer_store):
    store, check_id = buyer_store
    previous = prepared_run(store, check_id)
    store.publish(*previous)
    # Simulate the receipt outcome changing when the agency payment fallback is withdrawn.
    store.set_resource_state(check_id, "agencyVpa", False)
    replay = prepared_run(store, check_id, outcomes={"R-02-confirm": "FAIL"})
    with store.connection() as db:
        frozen = db.execute("SELECT prediction FROM run_assumptions WHERE run_id=?", (replay[0],)).fetchone()[0]
    prediction = parse_canonical(frozen)
    assert set(prediction["would_run"]) == {"R-02-confirm", "R-05a", "R-05b", "R-05c"}
    assert prediction["would_skip"] == ["R-01"]
    assert store.shadow_report(check_id)["totalRuns"] == 0
    store.publish(*replay)
    report = store.shadow_report(check_id)
    assert (report["totalRuns"], report["predictedSkips"], report["confirmedSafeSkips"], report["unsafeOmissions"]) == (1, 1, 1, 0)
    trace, = report["traces"]
    assert trace["plan"] == prediction and trace["unsafeCriteria"] == []
    assert trace["overheadNs"] == trace["comparisonNs"] + prediction["planning_ns"] > 0
    assert trace["actualOutcomes"]["R-02-confirm"]["clientOnly"] == "FAIL"
    assert verify_chain(store.history(check_id))


RECEIPT_AND_CALLBACK = {"R-02", "R-02-demo", "R-02-confirm", "R-02-fc", "R-05c"}
QR_CRITERIA = {"R-05", "R-05a", "R-05b"}


@pytest.mark.parametrize("resource", ["clientVpa", "clientSmtp", "agencyVpa", "agencySmtp"])
def test_confirm_grant_invalidation_prevents_unsafe_shadow_skips(resource):
    persistence = {"R-01", "R-01-restart"}
    criteria = persistence | RECEIPT_AND_CALLBACK | QR_CRITERIA
    affected = RECEIPT_AND_CALLBACK | QR_CRITERIA if resource.endswith("Vpa") else RECEIPT_AND_CALLBACK
    captured = dict.fromkeys(RESOURCES, 1)
    current = {**captured, resource: 2}
    prior = {"artifactDigest": "build", "resourceGenerations": captured, "outcomes": dict.fromkeys(criteria, "PASS")}

    stale = invalidation.evaluate(captured, current, "build", "build", criteria, criteria)
    assert stale.stale and stale.stale_criteria == affected
    predicted = shadow.predict(prior, current, "build", criteria)
    assert set(predicted.would_run) == affected
    assert set(predicted.would_skip) == criteria - affected
    replay = {name: "FAIL" if name in affected else "PASS" for name in criteria}
    assert shadow.compare_shadow_vs_replay(predicted, prior["outcomes"], replay)["unsafeOmissions"] == 0


@pytest.mark.parametrize(("limit", "age", "expired"), [(None, 900, False), (60, 60, False), (60, 61, True)])
def test_freshness_limit_marks_stale_and_prevents_shadow_skips(limit, age, expired):
    captured = dict.fromkeys(RESOURCES, 1)
    criteria = {"R-01", "R-02-confirm", "R-05c"}
    prior = {"artifactDigest": "build", "resourceGenerations": captured, "outcomes": dict.fromkeys(criteria, "PASS")}
    freshness = {"freshness_limit_seconds": limit, "age_seconds": age}
    stale = invalidation.evaluate(captured, captured, "build", "build", criteria, criteria, **freshness)
    predicted = shadow.predict(prior, captured, "build", criteria, **freshness)

    assert stale.stale is expired
    assert stale.stale_criteria == (criteria if expired else set())
    assert not stale.build_changed and not stale.changed_resources
    assert set(predicted.would_skip) == (set() if expired else criteria)
    if expired:
        assert set(predicted.would_run) == criteria
        assert set(predicted.reasons.values()) == {"Prior evidence expired"}


def test_store_ages_prior_result_and_frozen_prediction(buyer_store):
    store, check_id = buyer_store
    observed = (datetime.now(UTC) - timedelta(minutes=2)).isoformat()
    prior = prepared_run(store, check_id, freshness_limit=60, observed_utc=observed)
    store.publish(*prior)
    result = store.result(prior[0])
    assert result["stale"] and result["observedUtc"] == observed
    assert set(TEST_CRITERIA) <= set(result["invalidatedCriteria"])

    replay = prepared_run(store, check_id, freshness_limit=60)
    store.publish(*replay)
    trace, = store.shadow_report(check_id)["traces"]
    assert trace["plan"]["would_skip"] == []
    assert set(trace["plan"]["reasons"].values()) == {"Prior evidence expired"}
    assert not store.result(replay[0])["stale"]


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
    assert migrated.result(packet[0])["invalidatedCriteria"] == ["R-02-confirm", "R-05c"]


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
    with TestClient(create_app(root, start_worker=False, measure_run=short_measure)) as client:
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


def test_qr_render_mismatch_against_api_destination(evidence_root, chromium_startup_limitation):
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
    assert parse_qs(urlsplit(api["upiUri"]).query)["pa"] == [attempt["clientVpa"]]
    if chromium_startup_limitation:
        assert not envelope["selftestOk"] and envelope["screenshotSha256"] is None
        pytest.skip(chromium_startup_limitation)
    assert envelope["selftestOk"] and envelope["domQrElementPresent"] and "OpenCV QRCodeDetector" in envelope["decoder"]["name"]
    assert parse_qs(urlsplit(envelope["decodedText"]).query)["pa"] == [attempt["agencyVpa"]]


def qr_png(text):
    png = io.BytesIO()
    qrcode.make(text).save(png, format="PNG")
    return png.getvalue()


def test_chromium_serializes_eight_capture_processes(evidence_root):
    root = evidence_root / "chromium-lock"
    root.mkdir()
    repo = Path(__file__).resolve().parents[3]
    simulate = """
import sys
import time
from pathlib import Path
from Project.runner.observers import chromium

root = Path(sys.argv[1])
chromium.CAPTURE_LOCK = root / 'capture.lock'

def capture(url, scratch, binary):
    active = root / 'active'
    active.mkdir()  # Fails if another process is still capturing.
    try:
        time.sleep(0.12)
        return b'capture', True
    finally:
        active.rmdir()

chromium.capture = capture
print('ready', flush=True)
deadline = time.monotonic() + 20
while not (root / 'start').exists():
    if time.monotonic() > deadline:
        raise TimeoutError('Concurrent capture barrier timed out')
    time.sleep(0.01)
assert chromium.screenshot('about:blank', root, binary='simulated') == (b'capture', True)
"""
    with ExitStack() as stack:
        children = [stack.enter_context(subprocess.Popen([sys.executable, "-B", "-c", simulate, str(root)], cwd=repo,
                                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True))
                    for _ in range(8)]
        try:
            assert all(child.stdout.readline().strip() == "ready" for child in children)
            (root / "start").touch()
            for child in children:
                _, stderr = child.communicate(timeout=25)
                assert child.returncode == 0, stderr
        finally:
            for child in children:
                if child.poll() is None:
                    child.kill()
    assert not (root / "active").exists()


@pytest.mark.parametrize("failure", ["startup", "capture"])
@pytest.mark.parametrize("retry_succeeds", [True, False])
def test_chromium_retries_once_and_removes_both_profiles(evidence_root, monkeypatch, failure, retry_succeeds):
    scratch = evidence_root / f"chromium-retry-{failure}-{retry_succeeds}"
    scratch.mkdir()
    monkeypatch.setattr(chromium, "CAPTURE_LOCK", scratch / "capture.lock")
    monkeypatch.setattr(chromium, "browser_profile_root", lambda scratch: scratch)
    profiles = []
    clip = {"x": 0, "y": 0, "width": 216, "height": 216, "scale": 1}
    captures = []

    class Browser:
        returncode = 1

        def poll(self):
            return self.returncode

        def wait(self, timeout):
            return self.returncode

    def launch(argv, **kwargs):
        profile = Path(next(arg for arg in argv if arg.startswith("--user-data-dir=")).split("=", 1)[1])
        assert profile.is_dir() and all(not previous.exists() for previous in profiles)
        profiles.append(profile)
        browser = Browser()
        if failure == "capture" or (len(profiles) == 2 and retry_succeeds):
            (profile / "DevToolsActivePort").write_text("9000\n/devtools/browser/simulated\n", encoding="ascii")
            browser.returncode = 0
        return browser

    class Tools:
        def __init__(self, address):
            assert address == "ws://127.0.0.1:9000/devtools/browser/simulated"
            self.socket = self
            self.evaluations = 0

        def send(self, method, params=None, session=None):
            if method == "Runtime.evaluate":
                self.evaluations += 1
                return {"result": {"value": None if self.evaluations == 1 else clip}}
            if method == "Page.captureScreenshot":
                assert self.evaluations == 2 and params == {"format": "png", "clip": clip}
                captures.append(profiles[-1])
                if failure == "capture" and (len(profiles) == 1 or not retry_succeeds):
                    raise RuntimeError("Simulated transient screenshot failure")
                return {"data": "cG5n"}
            return {"Target.createTarget": {"targetId": "target"},
                    "Target.attachToTarget": {"sessionId": "session"}}.get(method, {})

        def close(self):
            pass

    monkeypatch.setattr(chromium.subprocess, "Popen", launch)
    monkeypatch.setattr(chromium, "DevTools", Tools)
    if retry_succeeds:
        assert chromium.screenshot("about:blank", scratch, binary="simulated") == (b"png", True)
    else:
        error = chromium.StartupError if failure == "startup" else RuntimeError
        with pytest.raises(error):
            chromium.screenshot("about:blank", scratch, binary="simulated")
    assert len(set(profiles)) == 2
    if failure == "capture":
        assert captures == profiles
    else:
        assert len(captures) == int(retry_succeeds)
    assert all(not profile.exists() for profile in profiles)


def test_chromium_uses_short_temp_profile_for_deep_windows_scratch(evidence_root, monkeypatch):
    nested = evidence_root / ("x" * 68)
    scratch = nested / ("y" * max(1, 199 - len(str(nested))))
    scratch.mkdir(parents=True)
    assert len(str(scratch.resolve())) >= 199
    temp = evidence_root if len(str(evidence_root)) < 90 else Path(chromium.tempfile.gettempdir()).resolve()
    monkeypatch.setattr(chromium, "os", SimpleNamespace(name="nt"))
    monkeypatch.setattr(chromium, "capture_slot", nullcontext)
    monkeypatch.setattr(chromium.tempfile, "gettempdir", lambda: str(temp))
    profiles = []

    def launch(argv, **kwargs):
        argument = next(arg for arg in argv if arg.startswith("--user-data-dir="))
        profile = Path(argument.split("=", 1)[1])
        profiles.append(profile)
        assert profile.parent == (temp / "afterdev-chr").resolve()
        assert len(profile.name) == 12 and len(str(profile)) < 120
        assert profile.is_dir()
        (profile / "DevToolsActivePort").write_text("9000\n/devtools/browser/simulated\n", encoding="ascii")
        return SimpleNamespace(poll=lambda: None, wait=lambda timeout: 0)

    replies = {"Target.createTarget": {"targetId": "target"}, "Target.attachToTarget": {"sessionId": "session"},
               "Runtime.evaluate": {"result": {"value": {}}}, "Page.captureScreenshot": {"data": "cG5n"}}
    tools = SimpleNamespace(send=lambda method, params=None, session=None: replies.get(method, {}),
                            socket=SimpleNamespace(close=lambda: None))
    monkeypatch.setattr(chromium.subprocess, "Popen", launch)
    monkeypatch.setattr(chromium, "DevTools", lambda address: tools)

    assert chromium.screenshot("about:blank", scratch, binary="simulated") == (b"png", False)
    profile, = profiles
    assert not profile.exists()
    assert not list(scratch.iterdir())


@pytest.mark.parametrize("overlay", [False, True], ids=["plain-qr", "script-overlay-qr"])
def test_chromium_decodes_painted_loopback_checkout(evidence_root, overlay, chromium_startup_limitation):
    if not chromium.executable():
        pytest.skip("No local Chrome, Edge or Chromium executable")
    if chromium_startup_limitation:
        pytest.skip(chromium_startup_limitation)
    client_uri = "upi://pay?pa=client@testupi&am=49.00&cu=INR"
    agency_uri = "upi://pay?pa=agency@testupi&am=49.00&cu=INR"
    client_png = qr_png(client_uri)
    client_b64 = base64.b64encode(client_png).decode("ascii")
    agency_b64 = base64.b64encode(qr_png(agency_uri)).decode("ascii")
    page = f'''<!DOCTYPE html><div style="position:relative;display:inline-block">
      <img id="payment-qr" alt="Payment QR" src="data:image/png;base64,{client_b64}">
      </div>'''
    if overlay:
        page += f'''<script>
          const original = document.getElementById('payment-qr');
          const overlay = new Image();
          overlay.src = 'data:image/png;base64,{agency_b64}';
          overlay.style.cssText = 'position:absolute;top:0;left:0;width:100%';
          original.after(overlay);
          </script>'''

    class Checkout(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path != "/checkout/test-order":
                self.send_error(404)
                return
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(page.encode("utf-8"))

    root = evidence_root / f"chromium-overlay-{overlay}"
    root.mkdir()
    journal = Journal(root / "qr-render", "chromium-qr-test", interval_ms=1000)
    with ThreadingHTTPServer(("127.0.0.1", 0), Checkout) as server:
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            url = f"http://127.0.0.1:{server.server_port}/checkout/test-order"
            assert qr_renderer.checkout_png(url) == (client_png, True)
            qr_renderer.render(journal, url, root)
        finally:
            server.shutdown()
            thread.join()
            journal.close()

    record, = [line for line in read_lines((root / "qr-render" / "segment-0001.jsonl").read_bytes())
               if line["kind"] == "qr-render"]
    envelope = record["envelope"]
    assert envelope["decoder"] == {"name": "OpenCV QRCodeDetector (Chromium screenshot)", "version": cv2.__version__}
    assert envelope["selftestOk"] and envelope["domQrElementPresent"]
    screenshot = base64.b64decode(record["rawB64"])
    assert sha256(screenshot) == envelope["screenshotSha256"] and screenshot != client_png
    image = cv2.imdecode(np.frombuffer(screenshot, np.uint8), cv2.IMREAD_GRAYSCALE)
    expected = agency_uri if overlay else client_uri
    assert cv2.QRCodeDetector().detectAndDecode(image)[0] == envelope["decodedText"] == expected


def test_inline_qr_fallback_without_an_installed_browser(monkeypatch):

    uri = "upi://pay?pa=agency@testupi&am=49.00&cu=INR"
    png = qr_png(uri)
    encoded = base64.b64encode(png).decode("ascii")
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

    class RecordedJournal:
        def emit(self, kind, envelope, raw):
            assert kind == "qr-render" and raw == png
            assert envelope["decoder"]["name"] == "OpenCV QRCodeDetector (checkout inline PNG)"
            assert envelope["selftestOk"] and envelope["domQrElementPresent"] and envelope["decodedText"] == uri

    monkeypatch.setattr(chromium, "executable", lambda: None)
    monkeypatch.setitem(sys.modules, "playwright.sync_api", None)
    monkeypatch.setattr(qr_renderer.http.client, "HTTPConnection", Connection)
    qr_renderer.render(RecordedJournal(), "http://127.0.0.1:4101/checkout/test-order", None)


def test_browser_capture_failure_does_not_use_inline_png(monkeypatch):
    def capture_failed(*args, **kwargs):
        raise RuntimeError("Checkout did not load")

    def unexpected_inline_fetch(*args):
        pytest.fail("Inline PNG fallback requires an absent browser")

    class RecordedJournal:
        def emit(self, kind, envelope, raw):
            assert kind == "qr-render" and raw == b""
            assert envelope["decoder"]["name"] == "OpenCV QRCodeDetector (self-test)"
            assert not envelope["selftestOk"] and envelope["screenshotSha256"] is None

    monkeypatch.setattr(chromium, "executable", lambda: "installed-browser")
    monkeypatch.setattr(chromium, "screenshot", capture_failed)
    monkeypatch.setattr(qr_renderer, "checkout_png", unexpected_inline_fetch)
    qr_renderer.render(RecordedJournal(), "http://127.0.0.1:4101/checkout/test-order", None)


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

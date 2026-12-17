import json
import os
import shutil
import socket
import subprocess
import threading
import time
from dataclasses import replace
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from Project.runner.api.app import create_app
from Project.runner.evidence.chain import verify_chain
from Project.runner.evidence.publication import PublicationRefused, collect, publish
from Project.runner.execution.canonical import canonical, parse_canonical, sha256
from Project.runner.execution.orchestrator import PROGRESS_STEPS, RunOptions, measure
from Project.runner.intake.registry import Registry, Source
from Project.runner.integration import oracle_adapter
from Project.runner.jobs.store import Conflict, Store

STUB = Path(__file__).with_name("stub_oracle.py")
SUBMISSION = {"sourceHandle": "fixture-healthy", "sourceRef": "v1.1", "recipeId": "owned-storefront-v1",
              "agencyResourceNames": ["AGENCY_SMTP_HOST"]}


def auth(token):
    return {"Authorization": f"Bearer {token}"}


def checked(client):
    response = client.post("/api/v1/checks")
    assert response.status_code == 201
    check = response.json()
    buyer = auth(check["buyerToken"])
    response = client.post("/api/v1/handovers/exchange", json={"capability": check["handoverCapability"]})
    assert response.status_code == 200
    developer = auth(response.json()["developerToken"])
    return check, buyer, developer


def eventually(client, url, headers, states, timeout=45):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        result = client.get(url, headers=headers).json()
        if result["state"] in states:
            return result
        time.sleep(0.15)
    pytest.fail(f"Run did not finish: {result}")


def progress_events(response):
    assert response.status_code == 200
    assert "passed" not in response.text.lower() and "failed" not in response.text.lower()
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data:")]


def test_full_api_lifecycle(evidence_root, monkeypatch):
    runtime = evidence_root / "api"
    monkeypatch.setattr(oracle_adapter, "DEFAULT_EVALUATOR", runtime / "missing-evaluate.py")
    payment_started = threading.Event()
    resume = threading.Event()

    def short_measure(*args, options, on_step, **kwargs):
        def report(step, state):
            on_step(step, state)
            if (step, state) == ("payment", "running"):
                payment_started.set()
                assert resume.wait(15), "API test did not release the payment phase"

        return measure(*args, options=replace(options, criteria=("R-01", "R-01-restart", "R-05a"), horizon_seconds=3,
                                               settlement_seconds=2, request_timeout=2), on_step=report, **kwargs)

    with TestClient(create_app(runtime, test_evaluator=STUB, measure_run=short_measure)) as client:
        check, buyer, developer = checked(client)
        check_url = f"/api/v1/checks/{check['id']}"
        handover = f"/api/v1/handovers/{check['handoverId']}"
        assert client.get(check_url, headers=buyer).json()["id"] == check["id"]
        assert client.get(handover, headers=developer).json()["submission"] is None
        assert client.post("/api/v1/handovers/exchange", json={"capability": check["handoverCapability"]}).status_code == 403
        assert client.get("/api/v1/sources", headers=developer).json()["sources"]
        assert client.get("/api/v1/spec/viewer-labels").status_code == 200
        assert client.get("/api/v1/spec/verdict-map").status_code == 200
        assert client.get("/").status_code == 200
        assert client.put(handover, json=SUBMISSION, headers=developer).status_code == 200
        assert client.get(check_url, headers=buyer).json()["runs"] == []
        idem = {**buyer, "Idempotency-Key": "start-fixture"}
        queued = client.post(check_url + "/runs", headers=idem)
        assert queued.status_code == 202
        run_id = queued.json()["id"]
        run_url = f"/api/v1/runs/{run_id}"
        try:
            assert client.post(check_url + "/runs", headers=idem).json()["id"] == run_id
            assert payment_started.wait(30), "Worker never began the payment phase"
            current = client.get(run_url, headers=buyer).json()
            assert current["state"] == "RUNNING"
            steps = {row["step"]: row["state"] for row in current["steps"]}
            assert steps["payment"] == "running" and steps["evaluate"] == "pending"
        finally:
            resume.set()
        state = eventually(client, run_url, buyer, {"COMPLETED", "ERRORED"})
        assert state["state"] == "COMPLETED"
        assert state["steps"] == [{"step": step, "state": "done"} for step in PROGRESS_STEPS]
        feed = client.get(run_url + "/events", headers=buyer)
        data = progress_events(feed)
        assert [row["state"] for row in data if row["step"] is None] == ["pending", "running", "done"]
        assert {row["state"] for row in data} <= {"pending", "running", "done", "could_not_finish"}
        for step in PROGRESS_STEPS:
            assert [row["state"] for row in data if row["step"] == step] == ["pending", "running", "done"]
        payment_id = next(row["id"] for row in data if (row["step"], row["state"]) == ("payment", "running"))
        remaining = client.get(run_url + "/events", headers={**buyer, "Last-Event-ID": str(payment_id)})
        assert progress_events(remaining) == [row for row in data if row["id"] > payment_id]
        assert data[-2]["step"] == "evaluate" and data[-2]["state"] == "done"
        model = client.get(run_url + "/result", headers=buyer).json()
        assert model["headlineKey"] == "could_not_finish" and model["provenanceTier"] == "LEDGER-CONSISTENT"
        raw = client.get(run_url + "/pairs/R-01", headers=buyer)
        assert raw.status_code == 200 and raw.headers["content-type"] == "application/json"
        path, = list(runtime.rglob("pair-R-01.json"))
        assert raw.content == path.read_bytes()
        ledger = client.get(run_url + "/ledger", headers=buyer).json()
        assert ledger["pairDigests"]["R-01"] == sha256(raw.content)
        digest = ledger["segments"][0]["sha256"]
        captured = client.get(run_url + "/segments/" + digest, headers=buyer)
        assert sha256(captured.content) == digest
        packet = {"decision": "defer", "note": "Review production requirements later", "runId": run_id}
        assert client.post(check_url + "/decisions", json=packet, headers=developer).status_code == 403
        def forbid_socket(*args, **kwargs):
            pytest.fail("A human decision tried to open a network connection")
        with monkeypatch.context() as patch:
            patch.setattr(socket, "create_connection", forbid_socket)
            patch.setattr(socket.socket, "connect", forbid_socket)
            assert client.post(check_url + "/decisions", json=packet, headers=buyer).status_code == 201
        assert client.get(run_url + "/result", headers=buyer).json() == model
        review = {"runId": run_id, "reviewer": "Local operator", "status": "PASS", "note": "Clean setup rehearsal"}
        assert client.post(check_url + "/r04", json=review, headers=buyer).status_code == 201
        assert next(row for row in client.get(run_url + "/result", headers=buyer).json()["rows"]
                    if row["criterion"] == "R-04")["humanStatus"] == "PASS"
        dispute = {"runId": run_id, "criterion": "R-01", "note": "Review the storage mapping"}
        assert client.post(check_url + "/disputes", json=dispute, headers=buyer).status_code == 201
        history = client.get(check_url + "/history", headers=buyer).json()["entries"]
        assert verify_chain(history)
        assert [item["entry"]["eventType"] for item in history][-3:] == ["decision-recorded", "r04-recorded", "dispute-recorded"]
        history[1]["payload"] = {"forged": True}
        assert not verify_chain(history)


def test_business_name_persists_across_store_reopen(evidence_root):
    runtime = evidence_root / "business-name"
    name = "Café & <East>"
    with TestClient(create_app(runtime, start_worker=False)) as client:
        created = client.post("/api/v1/checks", json={"businessName": name})
        assert created.status_code == 201
        check = created.json()
        assert check["businessName"] == name
        alias = client.post("/api/v1/checks", json={"name": "Legacy name"})
        assert alias.status_code == 201 and alias.json()["businessName"] == "Legacy name"
        assert client.post("/api/v1/checks").json()["businessName"] is None
        assert client.post("/api/v1/checks", json={"businessName": "x" * 121}).status_code == 422
    with TestClient(create_app(runtime, start_worker=False)) as client:
        saved = client.get(f"/api/v1/checks/{check['id']}", headers=auth(check["buyerToken"]))
        assert saved.status_code == 200 and saved.json()["businessName"] == name


def test_store_migrates_legacy_checks_and_lifecycle_events(evidence_root):
    runtime = evidence_root / "legacy-progress"
    before = Store(runtime / "jobs.sqlite3", Registry())
    check = before.create_check()
    before.submit(check["id"], check["handoverId"], SUBMISSION)
    run_id = before.queue(check["id"], {"wave": 2, "diagnostics": False, "rehearsal": False})
    with before.connection(write=True) as db:
        db.execute("DELETE FROM run_events WHERE step IS NOT NULL")
        db.execute("ALTER TABLE run_events DROP COLUMN step")
        db.execute("ALTER TABLE checks DROP COLUMN business_name")
    with TestClient(create_app(runtime, start_worker=False)) as client:
        headers = auth(check["buyerToken"])
        assert client.get(f"/api/v1/checks/{check['id']}", headers=headers).json()["businessName"] is None
        run = client.get(f"/api/v1/runs/{run_id}", headers=headers).json()
        assert run["steps"] == [{"step": step, "state": "pending"} for step in PROGRESS_STEPS]
        legacy_events = client.app.state.store.events(run_id, 0)
        assert [(row["step"], row["state"]) for row in legacy_events] == [(None, "pending")]


def test_reject_secrets_commands_query_bearer_and_foreign_scope(evidence_root):
    with TestClient(create_app(evidence_root / "auth", start_worker=False)) as client:
        check, buyer, developer = checked(client)
        url = f"/api/v1/handovers/{check['handoverId']}"
        for request in ({**SUBMISSION, "installCmd": "python arbitrary.py"},
                        {**SUBMISSION, "agencyResourceNames": ["AGENCY_SMTP_HOST=ghp_secret123"]},
                        {**SUBMISSION, "agencyResourceNames": ["AGENCY_AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA"]},
                        {**SUBMISSION, "sourceRef": "main; python arbitrary.py"}):
            response = client.put(url, json=request, headers=developer)
            assert response.status_code == 422
            assert "secret123" not in response.text
        assert client.get(url, params={"access_token": check["buyerToken"]}, headers=buyer).status_code == 400
        _, foreign, _ = checked(client)
        assert client.get(url, headers=foreign).status_code == 403
        assert client.put(url, json=SUBMISSION, headers=buyer).status_code == 403


@pytest.fixture(scope="module")
def evaluated(evidence_root):
    run = measure(evidence_root / "gate" / "runs", "run-gate-fixture",
                  options=RunOptions(criteria=("R-01",), horizon_seconds=3, settlement_seconds=2, request_timeout=2))
    invocation = oracle_adapter.invoke(run)
    assert invocation.exit_code == 0
    collect(run, invocation)
    return run, invocation


@pytest.mark.parametrize("mutation", [
    "segment", "tampered-with-recomputed-input", "clock", "missing", "mismatch", "invalid-pair",
    "unplanned-composite", "unplanned-diagnostic", "exit",
])
def test_publication_gate_refuses_invalid_evidence(evaluated, evidence_root, mutation):
    source, invocation = evaluated
    run = evidence_root / mutation / source.name
    shutil.copytree(source, run)
    result = run / "oracle" / "oracle-result.json"
    if mutation in {"segment", "tampered-with-recomputed-input"}:
        path = next(run.rglob("segment-0001.jsonl"))
        path.write_bytes(path.read_bytes() + b"{}\n")
        if mutation == "tampered-with-recomputed-input":
            from Project.runner.execution.canonical import compute_input_digest
            doc = parse_canonical(result.read_bytes())
            result.write_bytes(canonical({**doc, "inputDigest": compute_input_digest(run)}))
    elif mutation == "clock":
        path = run / "clock.json"
        doc = parse_canonical(path.read_bytes())
        path.write_bytes(canonical({**doc, "epsNs": doc["epsNs"] + 1}))
    elif mutation == "missing":
        result.unlink()
    elif mutation == "mismatch":
        doc = parse_canonical(result.read_bytes())
        result.write_bytes(canonical({**doc, "inputDigest": "0" * 64}))
    elif mutation == "invalid-pair":
        path = run / "oracle" / "pair-R-01.json"
        doc = parse_canonical(path.read_bytes())
        path.write_bytes(canonical({**doc, "comparison": "REVERSE_GAP"}))
        doc = parse_canonical(result.read_bytes())
        doc["criteria"][0]["pairSha256"] = sha256(path.read_bytes())
        result.write_bytes(canonical(doc))
    elif mutation in {"unplanned-composite", "unplanned-diagnostic"}:
        doc = parse_canonical(result.read_bytes())
        if mutation == "unplanned-composite":
            doc["composites"] = [{"criterion": "R-05"}]
        else:
            doc["diagnostics"]["withdrawalPair"] = {"baselineProfile": "C", "clientOnlyProfile": "D"}
        result.write_bytes(canonical(doc))
    else:
        invocation = oracle_adapter.Invocation(3)
    with pytest.raises(PublicationRefused):
        collect(run, invocation)


@pytest.mark.parametrize("relative", [".", "oracle", "journals/A/storage"])
def test_publication_rejects_linked_run_directories(evaluated, evidence_root, relative):
    source, invocation = evaluated
    root = evidence_root / ("link-" + relative.replace("/", "-"))
    run = root / source.name
    shutil.copytree(source, run)
    entry = run / relative
    target = root / "displaced"
    entry.rename(target)
    if os.name == "nt":
        subprocess.run(["cmd.exe", "/d", "/c", "mklink", "/J", str(entry), str(target)],
                       check=True, capture_output=True)
        assert entry.is_junction()
    else:
        entry.symlink_to(target, target_is_directory=True)
        assert entry.is_symlink()
    try:
        with pytest.raises(PublicationRefused):
            collect(run, invocation)
    finally:
        if entry.is_junction():
            entry.rmdir()
        else:
            entry.unlink()


def test_no_publication_when_standalone_evaluator_is_missing(evaluated, evidence_root, monkeypatch):
    source, _ = evaluated
    run = evidence_root / "evaluator-missing" / source.name
    shutil.copytree(source, run, ignore=shutil.ignore_patterns("oracle"))
    missing = evidence_root / "missing-evaluate.py"
    monkeypatch.setattr(oracle_adapter, "DEFAULT_EVALUATOR", missing)
    with pytest.raises(oracle_adapter.OracleUnavailable):
        publish(None, run.name, "no-lease", run)
    assert not (run / "oracle").exists()


def test_valid_exit_two_retains_quarantine(evaluated, evidence_root):
    source, _ = evaluated
    run = evidence_root / "quarantine" / source.name
    shutil.copytree(source, run)
    file = run / "oracle" / "oracle-result.json"
    document = parse_canonical(file.read_bytes())
    for row in document["criteria"]:
        if row["pairFile"]:
            (run / row["pairFile"]).unlink()
        row.update(status="QUARANTINED", comparison=None, pairFile=None, pairSha256=None,
                   pairOmittedReason="QUARANTINED", sides=None)
    document["exitCode"] = 2
    document["quarantine"] = {"reasons": [{"code": "CONTRADICTORY_EVIDENCE", "scope": "criterion",
        "profiles": ["A"], "criteria": ["R-01"], "detail": "Conflicting acceptance evidence"}]}
    file.write_bytes(canonical(document))
    _, result, _, pairs, _ = collect(run, oracle_adapter.Invocation(2))
    assert result["quarantine"] and pairs == {}


def test_lease_recovery_and_idempotent_retest(evidence_root):
    store = Store(evidence_root / "lease" / "jobs.sqlite3", Registry())
    check = store.create_check()
    check_id = check["id"]
    store.submit(check_id, check["handoverId"], SUBMISSION)
    params = {"wave": 2, "diagnostics": False, "rehearsal": True}
    run_id = store.queue(check_id, params, "initial")
    first = store.claim()
    assert store.record_step(run_id, first["lease"], "health", "running")
    with store.connection(write=True) as db:
        db.execute("UPDATE runs SET lease_until=0 WHERE id=?", (run_id,))
    recovered = store.claim()
    assert recovered["id"] == first["id"] and recovered["lease"] != first["lease"]
    assert not store.renew(run_id, first["lease"])
    assert not store.record_step(run_id, first["lease"], "health", "done")
    assert store.run(run_id)["steps"][0] == {"step": "health", "state": "pending"}
    with pytest.raises(Conflict):
        store.publish(run_id, first["lease"], {}, {"runId": run_id}, {}, {}, {}, {})
    with pytest.raises(ValueError):
        store.record_step(run_id, recovered["lease"], "evaluate", "passed")
    assert store.record_step(run_id, recovered["lease"], "evaluate", "running")
    store.cancel(run_id)
    assert not store.renew(run_id, recovered["lease"])
    store.fail(run_id, recovered["lease"])
    assert store.run(run_id)["state"] == "ABORTED"
    assert store.run(run_id)["steps"][-1] == {"step": "evaluate", "state": "could_not_finish"}
    retest_id = store.queue(check_id, None, "retry", parent=run_id)
    assert store.queue(check_id, None, "retry", parent=run_id) == retest_id
    assert store.run(retest_id)["parentRunId"] == run_id
    assert store.claim()["generation"] > recovered["generation"]
    assert verify_chain(store.history(check_id))


def test_operator_local_and_git_intake(evidence_root):
    registry = Registry([
        Source("local-store", "local", "handover-v1", "isolated-storefront-v1", location=str(evidence_root)),
        Source("git-store", "git", "c" * 40, "isolated-storefront-v1", location=str(evidence_root)),
    ])
    for name in ("local-store", "git-store"):
        info = registry.sources[name].public()
        del info["kind"]
        assert registry.validate({**info, "agencyResourceNames": []}).handle == name

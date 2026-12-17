"""Exercise the FastAPI worker, live fixture and standalone oracle together."""
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import pytest
from fastapi.testclient import TestClient

from Project.runner.api.app import create_app
from Project.runner.execution.canonical import compute_input_digest, parse_canonical, sha256
from Project.runner.execution.orchestrator import PROGRESS_STEPS
from Project.tests.check_contract import validate_file

from test_publication_gate_and_api import SUBMISSION, checked, eventually


@dataclass(frozen=True)
class CompletedRun:
    id: str
    plan: dict
    oracle: dict
    view: dict

    def row(self, criterion):
        return next(row for row in self.view["rows"] if row["criterion"] == criterion)

    def oracle_row(self, criterion):
        return next(row for row in [*self.oracle["criteria"], *self.oracle["composites"]]
                    if row["criterion"] == criterion)


def submit(client, source):
    check, buyer, developer = checked(client)
    response = client.put(f"/api/v1/handovers/{check['handoverId']}", headers=developer,
                          json={**SUBMISSION, "sourceHandle": source})
    assert response.status_code == 200, response.text
    return f"/api/v1/checks/{check['id']}", buyer


def get_result(client, run_id, buyer):
    response = client.get(f"/api/v1/runs/{run_id}/result", headers=buyer)
    assert response.status_code == 200, response.text
    return response.json()


def finish(client, runtime, queued, buyer):
    assert queued.status_code == 202, queued.text
    run_id = queued.json()["id"]
    url = f"/api/v1/runs/{run_id}"
    state = eventually(client, url, buyer, {"COMPLETED", "ERRORED", "ABORTED"}, timeout=440)
    run_dir, = (path.parent for path in runtime.glob(f"execution/*/runs/{run_id}/plan.json"))
    error = run_dir / "oracle" / "oracle-error.json"
    assert state["state"] == "COMPLETED", error.read_text(encoding="utf-8") if error.is_file() else state
    assert state["steps"] == [{"step": step, "state": "done"} for step in PROGRESS_STEPS]
    view = get_result(client, run_id, buyer)
    assert view["provenanceTier"] == "LEDGER-CONSISTENT" and not view["stale"]
    output = run_dir / "oracle"
    oracle = parse_canonical((output / "oracle-result.json").read_bytes())
    assert oracle["runId"] == run_id and oracle["exitCode"] == 0 and oracle["quarantine"] is None
    ledger = client.get(url + "/ledger", headers=buyer)
    assert ledger.status_code == 200, ledger.text
    ledger = ledger.json()
    assert ledger["inputDigest"] == oracle["inputDigest"] == compute_input_digest(run_dir)
    paths = {path.name: path for path in output.glob("pair-*.json")}
    emitted = {row["criterion"]: row for row in oracle["criteria"] if row["pairFile"]}
    assert paths.keys() == {f"pair-{key}.json" for key in emitted}
    assert ledger["pairDigests"].keys() == emitted.keys()
    for criterion, row in emitted.items():
        path = paths[f"pair-{criterion}.json"]
        validate_file(path)
        raw = client.get(url + "/pairs/" + criterion, headers=buyer)
        assert raw.status_code == 200 and raw.content == path.read_bytes()
        assert sha256(raw.content) == row["pairSha256"] == ledger["pairDigests"][criterion]
        assert raw.json()["comparison"] == row["comparison"]
    segment = ledger["segments"][0]
    capture = client.get(url + "/segments/" + segment["sha256"], headers=buyer)
    assert capture.status_code == 200 and capture.content == (run_dir / segment["path"]).read_bytes()
    return CompletedRun(run_id, parse_canonical((run_dir / "plan.json").read_bytes()), oracle, view)


def review(client, check, buyer, run_id):
    response = client.post(check + "/r04", headers=buyer, json={
        "runId": run_id, "status": "PASS", "reviewer": "Integration test operator",
        "note": "Exercise the recorded human review transition in the test check.",
    })
    assert response.status_code == 201, response.text
    result = get_result(client, run_id, buyer)
    row = next(row for row in result["rows"] if row["criterion"] == "R-04")
    assert (row["humanStatus"], row["status"]) == ("PASS", "PASSED")
    return result


def assert_outcome(run, criterion, comparison, reason, *, role="clientOnly"):
    row = run.oracle_row(criterion)
    assert row["comparison"] == comparison, row
    assert row["sides"][role]["primaryReason"] == reason, row
    assert run.row(criterion)["comparison"] == comparison
    assert reason in run.row(criterion)["reasonCodes"]


def assert_needs_fixing(run):
    assert run.view["headlineKey"] == "needs_fixing"
    assert run.view["headline"] == "Fix these issues before paying"


def single_run(runtime, source, *, rehearsal=True, wave=2, diagnostics=False, human_review=False):
    with TestClient(create_app(runtime)) as client:
        check, buyer = submit(client, f"fixture-{source}")
        queued = client.post(check + "/runs", headers=buyer, json={
            "rehearsal": rehearsal, "wave": wave, "diagnostics": diagnostics,
        })
        run = finish(client, runtime, queued, buyer)
        after_review = review(client, check, buyer, run.id) if human_review else None
        return run, after_review


def healthy_lifecycle(runtime):
    with TestClient(create_app(runtime)) as client:
        check, buyer = submit(client, "fixture-healthy")
        first = finish(client, runtime, client.post(check + "/runs", headers=buyer,
                                                    json={"rehearsal": True, "wave": 2}), buyer)
        after_review = review(client, check, buyer, first.id)

        def toggle(connected, generation):
            changed = client.post(check + "/resources/clientVpa", headers=buyer, json={"connected": connected})
            assert changed.status_code == 200 and changed.json()["generation"] == generation

        def assert_stale(run):
            view = get_result(client, run.id, buyer)
            payment = next(row for row in view["rows"] if row["criterion"] == "R-05")
            assert view["stale"] and payment["stale"] and payment["status"] == "UNFINISHED"
            assert payment["comparison"] == run.row("R-05")["comparison"]

        def retest(parent):
            queued = client.post(f"/api/v1/runs/{parent.id}/retest", headers=buyer)
            run = finish(client, runtime, queued, buyer)
            assert queued.json()["parentRunId"] == parent.id
            assert run.plan["build"] == parent.plan["build"]
            assert {a["correlationId"] for a in run.plan["attempts"]}.isdisjoint(
                a["correlationId"] for a in parent.plan["attempts"]
            )
            return run

        toggle(False, 2)
        assert_stale(first)
        disconnected = retest(first)
        assert not any(p["grants"]["clientVpa"] for p in disconnected.plan["profiles"].values())
        assert_outcome(disconnected, "R-05", "BOTH_FAIL", "QR_MISSING_FROM_APP")
        assert_needs_fixing(disconnected)

        toggle(True, 3)
        assert_stale(first)
        assert_stale(disconnected)
        reconnected = retest(disconnected)
        assert all(p["grants"]["clientVpa"] for p in reconnected.plan["profiles"].values())
        assert_outcome(reconnected, "R-05", "BOTH_PASS", "UPI_URI_MATCHES_PLAN")
        assert_stale(disconnected)
        return first, after_review


@pytest.fixture(scope="module")
def measurements(evidence_root):
    # Separate app lifespans and worker stores let the actual observation windows
    # overlap. The three D2 runs still execute in their required order.
    scenarios = {
        "healthy-full": ("healthy", {"rehearsal": False, "human_review": True}),
        "duplicate-full": ("duplicate-receipt", {"rehearsal": False}),
        "upi-hijack": ("upi-hijack", {}),
        "fake-success": ("fake-success", {}),
        "volatile-store": ("volatile-store", {}),
        "duplicate-receipt": ("duplicate-receipt", {}),
        "qr-render-mismatch": ("qr-render-mismatch", {"wave": 3}),
        "agency-fallback": ("agency-fallback", {"diagnostics": True}),
    }
    with ThreadPoolExecutor(max_workers=4) as pool:
        pending = {"healthy": pool.submit(healthy_lifecycle, evidence_root / "real-healthy")}
        pending.update({key: pool.submit(single_run, evidence_root / f"real-{key}", source, **kwargs)
                        for key, (source, kwargs) in scenarios.items()})
        yield pending


def test_healthy_rehearsal_and_same_build_vpa_lifecycle(measurements):
    run, after_review = measurements["healthy"].result()
    for criterion, reason in {
        "R-01": "PERSISTED_EXACT_ONE", "R-02-demo": "SINGLE_MATCH_IN_WINDOW", "R-05a": "UPI_URI_MATCHES_PLAN",
        "R-05c": "CALLBACK_MATCHES_PLAN", "R-05": "UPI_URI_MATCHES_PLAN",
    }.items():
        assert_outcome(run, criterion, "BOTH_PASS", reason)
    assert "QR_RENDER_NOT_OBSERVED" in run.oracle_row("R-05")["notes"]
    assert not any(row["criterion"] == "R-05b" and row["pairFile"] for row in run.oracle["criteria"])
    assert run.oracle["runLevelNotes"] == []
    assert run.row("R-04")["humanStatus"] == "PENDING"
    assert not any(row["criterion"] == "R-02-confirm" for row in run.view["rows"])
    assert run.view["headlineKey"] == after_review["headlineKey"] == "could_not_finish"


@pytest.mark.parametrize(("fault", "expected"), [
    ("upi-hijack", (("R-05a", "PAYEE_MISMATCH"), ("R-05c", "CALLBACK_PAYEE_MISMATCH"))),
    ("fake-success", (("R-02-demo", "NONE_IN_WINDOW"), ("R-05c", "CALLBACK_MISSING"))),
    ("volatile-store", (("R-01", "ACKED_NOT_PERSISTED"), ("R-01-restart", "ORDER_LOST_AFTER_RESTART"))),
    ("qr-render-mismatch", (("R-05b", "QR_RENDER_MISMATCH"),)),
])
def test_faults_have_independent_oracle_reasons(measurements, fault, expected):
    run, _ = measurements[fault].result()
    for criterion, reason in expected:
        for role in ("baseline", "clientOnly"):
            assert_outcome(run, criterion, "BOTH_FAIL", reason, role=role)
    if fault == "qr-render-mismatch":
        assert run.plan["wave"] == 3 and run.plan["parameters"]["requireRenderedQr"]
        assert_outcome(run, "R-05a", "BOTH_PASS", "UPI_URI_MATCHES_PLAN")
    assert_needs_fixing(run)


def test_duplicate_receipt_rehearsal_and_required_confirmation(measurements):
    rehearsal, _ = measurements["duplicate-receipt"].result()
    assert_outcome(rehearsal, "R-02-demo", "BOTH_FAIL", "DUPLICATE_IN_WINDOW")
    assert not rehearsal.row("R-02-demo")["required"]
    assert rehearsal.view["headlineKey"] == "could_not_finish"
    full, _ = measurements["duplicate-full"].result()
    assert_outcome(full, "R-02-confirm", "BOTH_FAIL", "DUPLICATE_IN_WINDOW")
    assert_needs_fixing(full)


def test_agency_fallback_with_real_withdrawal_diagnostics(measurements):
    run, _ = measurements["agency-fallback"].result()
    assert set(run.plan["profiles"]) == set("ABCD")
    assert_outcome(run, "R-02-fc", "REVERSE_GAP", "UNDECLARED_ROUTE", role="baseline")
    assert_outcome(run, "R-02-fc", "REVERSE_GAP", "FAIL_CLOSED_CONFIRMED")
    diagnostic = run.oracle["diagnostics"]["withdrawalPair"]
    assert (diagnostic["baselineProfile"], diagnostic["clientOnlyProfile"]) == ("C", "D")
    assert diagnostic["baseline"] == {"outcome": "PASS", "primaryReason": "SINGLE_MATCH_IN_WINDOW"}
    assert diagnostic["clientOnly"] == {"outcome": "FAIL", "primaryReason": "NONE_IN_WINDOW"}
    assert diagnostic["comparison"] == "CLIENT_GAP"


def test_healthy_required_confirmation_before_and_after_human_review(measurements):
    run, after_review = measurements["healthy-full"].result()
    assert_outcome(run, "R-02-confirm", "BOTH_PASS", "SINGLE_MATCH_IN_WINDOW")
    assert_outcome(run, "R-05", "BOTH_PASS", "UPI_URI_MATCHES_PLAN")
    assert run.row("R-04")["humanStatus"] == "PENDING"
    assert run.view["headlineKey"] == "ready_with_notes"
    assert run.plan["parameters"]["approvalRef"] is None
    assert "PARAMETERS_UNCONFIRMED" in run.oracle_row("R-02-confirm")["notes"]
    assert after_review["headlineKey"] == "ready_with_notes"

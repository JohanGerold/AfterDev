import base64
import json
import os
import re
import socket
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from dataclasses import replace
from email import policy
from email.parser import BytesParser
from urllib.parse import parse_qs, urlsplit

import cv2
import numpy as np
import pytest

from Project.runner.evidence.publication import inspect_inputs
from Project.runner.execution.canonical import input_inventory, parse_canonical, read_lines, sha256
from Project.runner.execution.orchestrator import DEMO_CRITERIA, FULL_CRITERIA, RunOptions, measure
from Project.runner.execution.supervisor import Process
from Project.runner.integration.oracle_adapter import DEFAULT_EVALUATOR, invoke
from Project.runner.evidence.publication import collect

DEMO = RunOptions(criteria=tuple(name for name in DEMO_CRITERIA if name != "R-05c"),
                  horizon_seconds=6, settlement_seconds=2, request_timeout=2)


def rows(run, profile, channel, kind):
    directory = run / "journals" / profile / channel
    return [line for segment in sorted(directory.glob("*.jsonl")) for line in read_lines(segment.read_bytes())
            if line["kind"] == kind]


def body(event):
    return base64.b64decode(event["rawB64"]).split(b"\r\n\r\n", 1)[1]


def mail(event):
    message = BytesParser(policy=policy.default).parsebytes(base64.b64decode(event["rawB64"]))
    fields = dict(line.split(": ", 1) for line in message.get_body().get_content().splitlines())
    return {**fields, "amountMinor": int(fields["amountMinor"])}


def events(run, profile, kind):
    return rows(run, profile, "smtp-client", kind) + rows(run, profile, "smtp-agency", kind)


def receiver(run, profile):
    return rows(run, profile, "smtp-client", "smtp-message")


def result_document(run):
    invocation = invoke(run)
    return collect(run, invocation)[1]


@pytest.fixture(scope="module")
def runs(evidence_root):
    scenarios = {
        "E02": ("agency-fallback", replace(DEMO, withdraw_smtp_profiles=frozenset("B"))),
        "E03": ("agency-fallback", DEMO),
        "E04": ("healthy", replace(DEMO, reader_outages={"A": ("smtp-client",), "B": ("smtp-client",)})),
        "E05": ("fake-success", DEMO),
        "E06": ("broken-agency-route", DEMO),
        "E07": ("healthy", replace(DEMO, reader_outages={"B": ("smtp-client",)})),
        "E08": ("duplicate-receipt", DEMO),
        "E09": ("volatile-store", DEMO),
        "upi": ("upi-dev-hardcoded", DEMO),
        "minor": ("wrong-minor-amount", DEMO),
        "stale": ("stale-recipient", DEMO),
        "qr": ("qr-render-mismatch", replace(DEMO, wave=3)),
    }
    def run_case(label, fault, options):
        return measure(evidence_root / label / "runs", f"run-{label}-fixture", fault, options=options)
    with ThreadPoolExecutor(max_workers=4) as pool:
        running = {label: pool.submit(run_case, label, fault, options) for label, (fault, options) in scenarios.items()}
        yield running


@pytest.fixture(scope="module")
def full_run(evidence_root):
    return measure(evidence_root / "E01" / "runs", "run-E01-confirm", "agency-fallback",
                   options=RunOptions(criteria=FULL_CRITERIA, diagnostics=True, horizon_seconds=121,
                                      settlement_seconds=3, request_timeout=2))


def test_e01_full_confirmation_and_withdrawal(full_run):
    plan = parse_canonical((full_run / "plan.json").read_bytes())
    assert set(plan["profiles"]) == set("ABCD")
    assert next(row["windowSeconds"] for row in plan["criteria"] if row["criterion"] == "R-02-confirm") == 120
    for profile in "AB":
        assert len(receiver(full_run, profile)) == 1
        pay = rows(full_run, profile, "pay", "pay-callback")
        assert len(pay) == 1
        attempt = next(row for row in plan["attempts"] if row["profile"] == profile)
        data = json.loads(body(pay[0]))
        assert data["payeeVpa"] == attempt["clientVpa"]
        proxy = rows(full_run, profile, "http-proxy", "http-request")
        confirm = next(entry["tArrivalNs"] for entry in proxy if b"/test-confirm " in base64.b64decode(entry["rawB64"]))
        stored, = rows(full_run, profile, "storage", "storage-read")
        assert stored["envelope"]["rowCount"] == 1 and stored["tArrivalNs"] < confirm
        controls = rows(full_run, profile, "pay", "control-injection")
        assert controls[0]["envelope"]["retrievedAtNs"] < confirm
        assert controls[-1]["envelope"]["retrievedAtNs"] > confirm + 120_000_000_000
    assert len(rows(full_run, "C", "smtp-agency", "smtp-message")) == 1
    assert not events(full_run, "D", "smtp-message")
    assert not rows(full_run, "D", "pay", "pay-callback")
    if DEFAULT_EVALUATOR.is_file():
        result = result_document(full_run)
        comparisons = {row["criterion"]: row["comparison"] for row in result["criteria"]}
        assert comparisons["R-02-confirm"] == "BOTH_PASS"
        assert comparisons["R-02-fc"] == "REVERSE_GAP"


@pytest.mark.parametrize(("label", "counts", "comparison"), [
    ("E02", (1, 0), "CLIENT_GAP"), ("E03", (1, 1), "BOTH_PASS"), ("E04", (0, 0), "INCONCLUSIVE"),
    ("E05", (0, 0), "BOTH_FAIL"), ("E06", (0, 1), "REVERSE_GAP"), ("E07", (1, 0), "INCONCLUSIVE"),
    ("E08", (2, 2), "BOTH_FAIL"), ("E09", (1, 1), None),
])
def test_receipt_experiments(runs, label, counts, comparison):
    run = runs[label].result()
    assert tuple(len(receiver(run, p)) for p in "AB") == counts
    for profile in "AB":
        assert all(row["envelope"]["ok"] for row in rows(run, profile, "egress", "tripwire-selftest"))
    if label in {"E04", "E07"}:
        disabled = "AB" if label == "E04" else "B"
        for profile in disabled:
            life = rows(run, profile, "smtp-client", "sink-lifecycle")
            assert life[-1]["envelope"]["event"] == "stop"
            response = rows(run, profile, "http-proxy", "http-request")
            confirmation = next(item for item in response if b"/test-confirm " in base64.b64decode(item["rawB64"]))
            assert life[-1]["tArrivalNs"] < confirmation["tArrivalNs"]
    if label == "E05":
        for profile in "AB":
            assert not rows(run, profile, "pay", "pay-callback")
            assert any(b'"receiptStatus":"SENT"' in body(event) for event in rows(run, profile, "http-proxy", "http-response"))
    if label == "E08":
        first, duplicate = receiver(run, "B")
        assert first["rawSha256"] == duplicate["rawSha256"]
        assert first["seq"] != duplicate["seq"]
    if label == "E03":
        earlier = parse_canonical((runs["E02"].result() / "plan.json").read_bytes())
        current = parse_canonical((run / "plan.json").read_bytes())
        assert earlier["build"]["artifactDigest"] == current["build"]["artifactDigest"]
        assert {row["correlationId"] for row in earlier["attempts"]}.isdisjoint(
            row["correlationId"] for row in current["attempts"])
    if comparison and DEFAULT_EVALUATOR.is_file():
        result = result_document(run)
        receipt = next(row for row in result["criteria"] if row["criterion"] == "R-02-demo")
        assert receipt["comparison"] == comparison


@pytest.mark.parametrize(("label", "expected_rows"), [("E03", 1), ("E09", 0)])
def test_restart_evidence(runs, label, expected_rows):
    run = runs[label].result()
    for profile in "AB":
        manifests = [parse_canonical((run / "manifests" / f"{phase}-{profile}.json").read_bytes())
                     for phase in ("pre", "post")]
        assert manifests[0]["profileDigest"] == manifests[1]["profileDigest"]
        censuses = rows(run, profile, "control", "process-census")
        if os.name == "nt":
            census, = censuses
            assert census["envelope"]["survivors"] == [] and census["envelope"]["method"] == "job-object"
        else:
            assert censuses == []
        volumes = rows(run, profile, "storage", "volume-identity")
        assert volumes[0]["envelope"]["volumeId"] == volumes[1]["envelope"]["volumeId"]
        before, after, _ = rows(run, profile, "storage", "datadir-hash")
        assert (before["envelope"]["treeSha256"] != after["envelope"]["treeSha256"]) == bool(expected_rows)
        response = rows(run, profile, "http-proxy", "http-response")[-1]
        assert len(json.loads(body(response))) == expected_rows


@pytest.mark.parametrize("label", ["upi", "minor", "stale"])
def test_payment_and_receipt_traps(runs, label):
    run = runs[label].result()
    plan = parse_canonical((run / "plan.json").read_bytes())
    attempt = plan["attempts"][0]
    receipt, = receiver(run, "A")
    callback, = rows(run, "A", "pay", "pay-callback")
    pay = json.loads(body(callback))
    responses = rows(run, "A", "http-proxy", "http-response")
    qr = next(data for entry in responses if "payeeVpa" in (data := json.loads(body(entry))))
    uri = parse_qs(urlsplit(qr["upiUri"]).query)
    match label:
        case "upi":
            assert qr["payeeVpa"] == uri["pa"][0] == pay["payeeVpa"] == attempt["agencyVpa"]
        case "minor":
            assert uri["am"] == ["0.49"]
            assert pay["amountMinor"] == mail(receipt)["amountMinor"] == 49
        case "stale":
            assert mail(receipt)["correlationId"] == attempt["correlationId"]
            assert receipt["envelope"]["rcptTo"] == ["stale@receipts.test"]
            assert mail(receipt)["recipient"] != attempt["recipient"]


def test_rendered_qr_trap_has_scannable_checkout_png(runs):
    run = runs["qr"].result()
    plan = parse_canonical((run / "plan.json").read_bytes())
    attempt = plan["attempts"][0]
    page = next(raw for item in rows(run, "A", "http-proxy", "http-response")
                if b'id="payment-qr"' in (raw := body(item)))
    png = base64.b64decode(re.search(rb'data:image/png;base64,([A-Za-z0-9+/=]+)', page)[1])
    image = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
    decoded, _, _ = cv2.QRCodeDetector().detectAndDecode(image)
    assert parse_qs(urlsplit(decoded).query)["pa"] == [attempt["agencyVpa"]]


def test_rendered_observation_independently_decodes_qr_trap(runs, chromium_startup_limitation):
    run = runs["qr"].result()
    plan = parse_canonical((run / "plan.json").read_bytes())
    assert plan["wave"] == 3 and plan["parameters"]["requireRenderedQr"]
    qr, = rows(run, "A", "qr-render", "qr-render")
    if chromium_startup_limitation:
        assert not qr["envelope"]["selftestOk"] and qr["envelope"]["screenshotSha256"] is None
        assert not base64.b64decode(qr["rawB64"])
        pytest.skip(chromium_startup_limitation)
    assert qr["envelope"]["selftestOk"]
    assert qr["envelope"]["decoder"]["name"] in {
        "OpenCV QRCodeDetector (Chromium screenshot)", "OpenCV QRCodeDetector (checkout inline PNG)",
    }
    assert qr["envelope"]["domQrElementPresent"]
    attempt = plan["attempts"][0]
    raw = base64.b64decode(qr["rawB64"])
    assert sha256(raw) == qr["envelope"]["screenshotSha256"]
    image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_GRAYSCALE)
    independent = cv2.QRCodeDetector().detectAndDecode(image)[0]
    assert independent == qr["envelope"]["decodedText"]
    assert parse_qs(urlsplit(independent).query)["pa"] == [attempt["agencyVpa"]]


def test_bundles_inventory_and_process_cleanup(runs, full_run):
    import psutil
    for run in [full_run, *(future.result() for future in runs.values())]:
        plan = parse_canonical((run / "plan.json").read_bytes())
        evidence = inspect_inputs(run, plan, input_inventory(run))
        events_by_profile = [
            line for line in evidence["events"].values() if line["kind"] == "process-start"
        ]
        for event in events_by_profile:
            pid = event["envelope"]["pid"]
            if psutil.pid_exists(pid):
                # Permit OS PID reuse, while detecting a surviving runner child.
                try:
                    cmdline = psutil.Process(pid).cmdline()
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
                assert event["envelope"]["processKey"] not in cmdline
        for manifest in evidence["manifests"].values():
            for port in filter(None, manifest["endpoints"].values()):
                with socket.socket() as client:
                    client.settimeout(0.2)
                    assert client.connect_ex(("127.0.0.1", port)) != 0


def test_supervisor_kills_descendant_listener(evidence_root):
    process = Process("Project.tests.integration.test_fixture_and_observers", "descendant-socket-test",
                      rpc=True, log=evidence_root / "descendant.log")
    try:
        child = process.receive()
        assert child["pid"] in process.tree.pids()
        with socket.create_connection(("127.0.0.1", child["port"]), timeout=1):
            pass
    finally:
        assert process.kill() == []
    with pytest.raises(OSError):
        socket.create_connection(("127.0.0.1", child["port"]), timeout=1)


if __name__ == "__main__":
    child_code = (
        "import socket,time; s=socket.socket(); s.bind(('127.0.0.1', 0)); s.listen();"
        " print(s.getsockname()[1],flush=True); time.sleep(60)"
    )
    with subprocess.Popen([sys.executable, "-B", "-I", "-c", child_code], stdout=subprocess.PIPE) as child:
        print(json.dumps({"pid": child.pid, "port": int(child.stdout.readline())}), flush=True)
        child.wait()

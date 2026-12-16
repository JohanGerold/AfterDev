"""Private stdin/stdout control plane for a single independent observer."""
import json
import subprocess
import sys
from pathlib import Path
from uuid import uuid4

from ..execution.canonical import canonical, sha256
from .egress_tripwire import LocalEvents
from .health_prober import health_probe
from .journal_writer import Journal
from .payment_sink import payment_sink
from .recording_proxy import recording_proxy
from .smtp_sink import SmtpSink
from .storage_reader import database_read, datadir_hash, volume_identity

CONTROL_READER = (
    "import hashlib,json,pathlib,sys,time;"
    "raw=pathlib.Path(sys.argv[1]).read_bytes();"
    "print(json.dumps([hashlib.sha256(raw).hexdigest(),time.perf_counter_ns()]))"
)


def positive_control(journal, scratch, phase):
    identifier = "control-" + uuid4().hex
    payload = canonical({"controlId": identifier, "namespace": "control", "phase": phase})
    inbox = scratch / identifier
    inbox.write_bytes(payload)
    retrieved = None
    try:
        completed = subprocess.run(
            [sys.executable, "-I", "-B", "-c", CONTROL_READER, str(inbox)],
            capture_output=True, timeout=5, check=True,
        )
        actual, stamp = json.loads(completed.stdout)
        if actual == sha256(payload):
            retrieved = stamp
    except (OSError, ValueError, subprocess.SubprocessError):
        pass
    finally:
        inbox.unlink()
    journal.emit("control-injection", {
        "phase": phase, "controlId": identifier, "namespace": "control", "retrievedAtNs": retrieved,
    }, payload)
    return retrieved is not None


def main():
    config = json.loads(sys.stdin.readline())
    channel = config["channel"]
    scratch = Path(config["scratch"])
    journal = Journal(Path(config["directory"]), config["sink"], config["interval"])
    server = None
    try:
        if channel in ("smtp-client", "smtp-agency"):
            server = SmtpSink(journal, config["port"], config.get("reject", False))
        elif channel == "pay":
            server = payment_sink(journal, config["port"])
        elif channel == "http-proxy":
            server = recording_proxy(journal, config["port"], config["upstream"], config["profile"],
                                     config["attempts"], config["timeout"])
        elif channel in ("storage", "egress"):
            server = LocalEvents(journal, config["token"])
        print(json.dumps({"port": server.port if server else None}), flush=True)

        for line in sys.stdin:
            operation, *args = json.loads(line)
            result = None
            if operation == "end":
                break
            if operation == "positive" and channel in ("smtp-client", "smtp-agency", "pay"):
                result = positive_control(journal, scratch, *args)
            elif operation == "process" and channel == "control":
                journal.emit(*args)
            elif operation == "probe" and channel == "health":
                result = health_probe(journal, *args)
            elif operation == "selftest" and channel == "egress":
                result = server.selftested.wait(2)
                journal.emit("tripwire-selftest", {"ok": result})
            elif operation == "read" and channel == "storage":
                data, mapping, correlation = args
                result = database_read(journal, Path(data), mapping, correlation, scratch)
            elif operation == "hash" and channel == "storage":
                data, phase, excludes = args
                datadir_hash(journal, Path(data), phase, excludes)
            elif operation == "volume" and channel == "storage":
                data, phase = args
                volume_identity(journal, Path(data), phase)
            elif operation == "render" and channel == "qr-render":
                from .qr_renderer import render
                render(journal, args[0], scratch)
            else:
                raise ValueError("Unexpected observer operation")
            print(json.dumps({"result": result}), flush=True)
    finally:
        try:
            if server:
                server.close()
        finally:
            journal.close()


if __name__ == "__main__":
    main()

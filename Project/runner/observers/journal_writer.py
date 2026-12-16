"""Single-owner append-only journal with rotation and sealed handoff."""
import base64
import hashlib
import re
import threading
from time import perf_counter_ns
from uuid import uuid4

from ..execution.canonical import canonical, parse_canonical, sha256


class Journal:
    def __init__(self, directory, sink_id, interval_ms, max_lines=512):
        if max_lines < 1 or interval_ms < 1:
            raise ValueError("Invalid journal limits")
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=True)
        self.sink_id = sink_id
        self.lifecycle = "life-" + uuid4().hex
        self.sequence = self.last_arrival = 0
        self.lock = threading.RLock()
        self.finished = threading.Event()
        self.interval = interval_ms / 2000
        self.max_lines = max_lines
        self.file = None
        prior = sorted(directory.glob("segment-*.jsonl"))
        self.segment = len(prior)
        self.handoff = None
        for index, path in enumerate(prior, 1):
            if path.stem != f"segment-{index:04d}":
                raise ValueError("Nonconsecutive prior segments")
            seal = parse_canonical(path.with_suffix(".seal").read_bytes())
            if seal["segmentSha256"] != sha256(path.read_bytes()):
                raise ValueError("Prior segment hash changed")
            self.handoff = {key: seal[key] for key in ("lifecycleId", "lastSeq", "segmentSha256")}
        if any(not re.fullmatch(r"segment-\d{4}\.(jsonl|seal)", p.name) for p in directory.iterdir()):
            raise ValueError("Unexpected journal file")
        self.emit("sink-lifecycle", {"event": "handoff" if self.handoff else "start"})
        self.thread = threading.Thread(target=self._heartbeat, daemon=True)
        self.thread.start()

    def _heartbeat(self):
        while not self.finished.wait(self.interval):
            if self.directory.name != "qr-render":
                self.emit("heartbeat", {})

    def _open(self):
        self.segment += 1
        if self.segment > 9999:
            raise OverflowError("Segment namespace exhausted")
        self.path = self.directory / f"segment-{self.segment:04d}.jsonl"
        self.file = self.path.open("xb")
        self.digest = hashlib.sha256()
        self.first = self.sequence + 1

    def _seal(self):
        if not self.file:
            return
        self.file.close()
        self.file = None
        seal = {
            "firstSeq": self.first, "lastSeq": self.sequence, "lifecycleId": self.lifecycle,
            "segmentSha256": self.digest.hexdigest(), "v": 1,
        }
        if self.handoff:
            seal["handoffFrom"] = self.handoff
            self.handoff = None
        with self.path.with_suffix(".seal").open("xb") as output:
            output.write(canonical(seal))

    def emit(self, kind, envelope, raw=b""):
        with self.lock:
            arrival = perf_counter_ns()
            seq = self.sequence + 1
            if arrival < self.last_arrival:
                raise RuntimeError("Monotonic clock went backwards")
            line = canonical({
                "v": 1, "sinkInstanceId": self.sink_id, "writerLifecycleId": self.lifecycle, "seq": seq,
                "tArrivalNs": arrival, "kind": kind, "envelope": envelope,
                "rawB64": base64.b64encode(raw).decode("ascii"), "rawSha256": sha256(raw),
            }) + b"\n"
            if not self.file:
                self._open()
            self.file.write(line)
            self.file.flush()
            self.digest.update(line)
            self.sequence, self.last_arrival = seq, arrival
            if seq - self.first + 1 >= self.max_lines:
                self._seal()
            return arrival

    def close(self):
        self.finished.set()
        self.thread.join()
        with self.lock:
            self.emit("sink-lifecycle", {"event": "stop"})
            self._seal()

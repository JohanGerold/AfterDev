"""Byte-level encoding and hashing for the frozen observation interface."""
import hashlib
import json
import re
from datetime import UTC, datetime
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
NS_FIELDS = frozenset("tNs tArrivalNs retrievedAtNs aLoNs aHiNs originNs endNs startedNs loNs hiNs".split())
CHANNELS = frozenset("smtp-client smtp-agency pay http-proxy control health egress storage qr-render".split())
SPEC_FILES = {
    "reasonCodes": "reason-codes.json",
    "criteriaTruthTables": "truth-tables/criteria-truth-tables.json",
    "pairComparison": "truth-tables/pair-comparison.json",
    "verdictMap": "verdict-map.v1.json",
}


def utc_now():
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def sha256(raw):
    return hashlib.sha256(raw).hexdigest()


def check_value(value, key=None):
    if type(value) is int:
        if abs(value) > (1 << (63 if key in NS_FIELDS else 53)) - 1:
            raise ValueError("Integer out of range")
    elif isinstance(value, str):
        if "\0" in value:
            raise ValueError("NUL in JSON string")
        value.encode("utf-8", errors="strict")
    elif isinstance(value, dict):
        for name, child in value.items():
            if not isinstance(name, str):
                raise ValueError("JSON object keys must be strings")
            check_value(name)
            check_value(child, name)
    elif isinstance(value, list):
        for child in value:
            check_value(child)
    elif value is not None and type(value) is not bool:
        raise ValueError("Only JSON objects, arrays, strings, integers, booleans and null are supported")


def canonical(value):
    check_value(value)
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def parse_canonical(raw):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"Duplicate key {key}")
            result[key] = value
        return result

    result = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    if canonical(result) != raw:
        raise ValueError("Input is not canonical JSON")
    return result


def read_lines(raw):
    if not raw or not raw.endswith(b"\n"):
        raise ValueError("JSONL must be nonempty and LF-terminated")
    return [parse_canonical(line) for line in raw[:-1].split(b"\n")]


def write_doc(path, doc):
    path.write_bytes(canonical(doc))


def spec(name):
    return json.loads((PROJECT / "spec" / name).read_bytes())


def spec_digests():
    return {key: sha256((PROJECT / "spec" / name).read_bytes()) for key, name in SPEC_FILES.items()}


def input_inventory(run_dir):
    run_dir = Path(run_dir)
    if run_dir.is_symlink() or run_dir.is_junction():
        raise ValueError("Linked run directory")
    for name in ("plan.json", "plan.sha256", "clock.json", "actions.jsonl"):
        path = run_dir / name
        if not path.is_file() or path.is_symlink():
            raise ValueError(f"Invalid input file {name}")
    plan_hash = (run_dir / "plan.sha256").read_bytes()
    if not re.fullmatch(rb"[0-9a-f]{64}\n", plan_hash):
        raise ValueError("Malformed plan.sha256")
    if sha256((run_dir / "plan.json").read_bytes()).encode("ascii") != plan_hash[:-1]:
        raise ValueError("PLAN_DIGEST_MISMATCH")

    def inventory(directory):
        root = run_dir / directory
        if not root.is_dir() or root.is_symlink() or root.is_junction():
            raise ValueError(f"Invalid inventory directory {directory}")
        for item in sorted(root.rglob("*"), key=lambda path: path.relative_to(run_dir).as_posix().encode("utf-8")):
            if item.is_symlink() or item.is_junction():
                raise ValueError(f"Linked input {item.name}")
            if item.is_file():
                yield item.relative_to(run_dir).as_posix(), sha256(item.read_bytes())
            elif not item.is_dir():
                raise ValueError(f"Invalid inventory item {item.name}")

    manifests = []
    segments = []
    seals = []
    for path, digest in inventory("manifests"):
        if not re.fullmatch(r"manifests/(pre|post)-[ABCD]\.json", path):
            raise ValueError(f"Unexpected manifest {path}")
        manifests.append({"path": path, "sha256": digest})
    for path, digest in inventory("journals"):
        match = re.fullmatch(r"journals/[ABCD]/([^/]+)/segment-(\d{4})\.(jsonl|seal)", path, re.ASCII)
        if not match or match[1] not in CHANNELS or match[2] == "0000":
            raise ValueError(f"Unexpected journal file {path}")
        target = segments if match[3] == "jsonl" else seals
        target.append({"path": path, "sha256": digest})
    return {
        "recipe": "afterdev-input-digest-v1",
        "planSha256": plan_hash[:-1].decode("ascii"),
        "clockSha256": sha256((run_dir / "clock.json").read_bytes()),
        "actionsSha256": sha256((run_dir / "actions.jsonl").read_bytes()),
        "manifests": manifests,
        "segments": segments,
        "seals": seals,
    }


def compute_input_digest(run_dir):
    return sha256(canonical(input_inventory(run_dir)))

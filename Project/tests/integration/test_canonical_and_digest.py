import pytest

from Project.runner.evidence.verdict_applier import VERDICT, headline_key
from Project.runner.execution.canonical import canonical, compute_input_digest, parse_canonical, sha256
from Project.runner.observers.journal_writer import Journal


def test_frozen_c1_digest_vector(evidence_root):
    run = evidence_root / "digest-vector"
    data = {
        "plan.json": b'{"v":1}', "clock.json": b'{"v":1}', "actions.jsonl": b'{"seq":1}\n',
        "manifests/pre-A.json": b"pre-A", "manifests/post-A.json": b"post-A",
        "journals/A/pay/segment-0001.jsonl": b"line1\n", "journals/A/pay/segment-0001.seal": b"seal1",
    }
    data["plan.sha256"] = sha256(data["plan.json"]).encode() + b"\n"
    for name, raw in data.items():
        file = run / name
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(raw)
    assert compute_input_digest(run) == "476b59de731c79e4cf3581e8c267e478fe8faa3b0c15e03b7daa2cb549537194"
    (run / "clock.json").write_bytes(b'{"v":2}')
    assert compute_input_digest(run) != "476b59de731c79e4cf3581e8c267e478fe8faa3b0c15e03b7daa2cb549537194"
    (run / "journals/A/pay/segment-0001.seal").unlink()
    assert len(compute_input_digest(run)) == 64
    (run / "journals/A/pay/stray.txt").write_bytes(b"stray")
    with pytest.raises(ValueError):
        compute_input_digest(run)


@pytest.mark.parametrize("raw", [
    b'{"x":1,"x":2}', b'{"x":-0}', b'{"x":2.0}', b'{"x":2e0}', b'{"x":NaN}',
    b'{"x":9007199254740992}', b'{"tNs":9223372036854775808}', b'{"x":"\\ud800"}',
    b'{"x":"\\u0000"}', b'{"x":"\xff"}', b'\xef\xbb\xbf{}', b'{}\n', b'{"x": 1}',
])
def test_reject_noncanonical(raw):
    with pytest.raises(ValueError):
        parse_canonical(raw)


def test_unicode_and_clock_range():
    doc = {"z": None, "a": "β", "tNs": 9223372036854775807}
    raw = '{"a":"β","tNs":9223372036854775807,"z":null}'.encode()
    assert canonical(doc) == raw
    assert parse_canonical(raw) == doc


@pytest.mark.parametrize("vector", VERDICT["testVectors"], ids=lambda item: item["name"])
def test_locked_verdict_vector(vector):
    assert headline_key(
        vector["rows"], mode=vector["mode"], provenance=vector["provenanceTier"],
        incomplete=vector["runIncomplete"], minor_note=vector["runMinorNote"],
    ) == vector["expectHeadlineKey"]


def test_rotation_and_lifecycle_handoff(evidence_root):
    directory = evidence_root / "writer"
    first = Journal(directory, "sink-A-pay", 1000, max_lines=2)
    first.emit("heartbeat", {})
    first.close()
    last = directory / "segment-0002.seal"
    previous = parse_canonical(last.read_bytes())
    second = Journal(directory, "sink-A-pay", 1000, max_lines=2)
    second.close()
    actual = parse_canonical((directory / "segment-0003.seal").read_bytes())
    assert actual["handoffFrom"] == {key: previous[key] for key in ("lifecycleId", "lastSeq", "segmentSha256")}
    assert actual["firstSeq"] == 1 and actual["lastSeq"] == 2
    first_row = (directory / "segment-0003.jsonl").read_bytes().splitlines()[0]
    assert parse_canonical(first_row)["envelope"] == {"event": "handoff"}

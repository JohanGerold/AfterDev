"""Test-only transport stub. It emits one synthetic pair to exercise API publication."""
import hashlib
import json
import sys
from pathlib import Path


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def canonical(value):
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def read(path):
    return json.loads(path.read_bytes())


def file_digest(path):
    return digest(path.read_bytes())


def main(run):
    plan = read(run / "plan.json")
    output = run / "oracle"
    short = digest(plan["runId"].encode())[:12]
    project = Path(__file__).resolve().parents[2]
    codes = {item["code"]: item["description"] for item in read(project / "spec" / "reason-codes.json")["codes"]}
    actions = [json.loads(line) for line in (run / "actions.jsonl").read_bytes().splitlines()]
    plan_hash = (run / "plan.sha256").read_text().strip()

    def listing(path):
        return [{"path": p.relative_to(run).as_posix(), "sha256": file_digest(p)} for p in sorted(run.glob(path))]

    recipe = {
        "recipe": "afterdev-input-digest-v1", "planSha256": plan_hash, "clockSha256": file_digest(run / "clock.json"),
        "actionsSha256": file_digest(run / "actions.jsonl"), "manifests": listing("manifests/*"),
        "segments": listing("journals/*/*/*.jsonl"), "seals": listing("journals/*/*/*.seal"),
    }
    criteria = []
    for item in plan["criteria"]:
        criterion = item["criterion"]
        row = {
            "criterion": criterion, "revision": item["revision"], "windowSeconds": item["windowSeconds"],
            "baselineProfile": item["sides"]["baseline"], "clientOnlyProfile": item["sides"]["clientOnly"],
            "status": "NOT_EVALUATED", "comparison": None, "notes": [], "limitations": [],
            "pairFile": None, "pairOmittedReason": "NOT_OBSERVED", "pairSha256": None, "sides": None,
        }
        criteria.append(row)
        if criterion != "R-01":
            continue
        limitations = ["Synthetic test-only API evaluator output.",
                       "The window and tolerance values have not yet been formally agreed."]
        pair = {
            "schemaVersion": "1.0", "mode": "local_fixture", "pairId": f"pair-{short}-{criterion}",
            "criterion": criterion, "revision": item["revision"], "artifact": "sha256:" + plan["build"]["artifactDigest"],
            "plan": "sha256:" + plan_hash, "startedUtc": None, "windowSeconds": item["windowSeconds"],
            "comparison": "BOTH_PASS", "limitations": limitations,
        }
        row.update(status="EVALUATED", comparison="BOTH_PASS", limitations=limitations, pairOmittedReason=None, sides={})
        relevant = []
        for side, profile in item["sides"].items():
            manifest = read(run / "manifests" / f"pre-{profile}.json")
            attempt = next(row for row in plan["attempts"] if row["profile"] == profile and criterion in row["criteria"])
            relevant.append(attempt["attemptId"])
            journal = run / "journals" / profile / "storage"
            observed = next((path, entry) for path in sorted(journal.glob("*.jsonl"))
                            for line in path.read_bytes().splitlines() if (entry := json.loads(line))["kind"] == "storage-read")
            path, entry = observed
            evidence = [f"ev-{short}-{criterion}-{profile}-storage-{path.stem[-4:]}-{entry['seq']}"]
            reason = "PERSISTED_EXACT_ONE"
            row["sides"][side] = {
                "anchor": None, "attemptId": attempt["attemptId"], "counts": {}, "coverage": "full",
                "evidenceIds": evidence, "observerHealthy": True, "outcome": "PASS", "primaryReason": reason,
                "secondaryReasons": [],
            }
            pair["environment"] = "sha256:" + manifest["environmentDigest"]
            pair[side] = {
                "correlationId": attempt["correlationId"], "profileDigest": "sha256:" + manifest["profileDigest"],
                "outcome": "PASS", "observerHealthy": True, "reason": f"{reason}: {codes[reason]}",
                "evidenceIds": evidence,
            }
        pair["startedUtc"] = next(action["utc"] for action in actions if action["attemptId"] in relevant)
        raw = canonical(pair)
        row["pairFile"] = f"oracle/pair-{criterion}.json"
        row["pairSha256"] = digest(raw)
        (run / row["pairFile"]).write_bytes(raw)
    result = {
        "v": 1, "oracleVersion": "1.0.0", "runId": plan["runId"], "exitCode": 0, "quarantine": None,
        "inputDigest": digest(canonical(recipe)), "specDigests": plan["specDigests"], "diagnostics": {"withdrawalPair": None},
        "composites": [], "criteria": criteria, "runLevelNotes": [],
    }
    (output / "oracle-result.json").write_bytes(canonical(result))


if __name__ == "__main__":
    main(Path(sys.argv[1]))

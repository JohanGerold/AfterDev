"""AfterDev C2 raw-count benchmark scorer (standard library only).

    python -B Project/benchmark/scoring.py --runs RUNS_DIR [--reveal PATH] [--other RUNS_DIR2] [--json OUT.json]

``RUNS_DIR`` holds one directory per seed id.  Each one contains the output of
the evaluator under test, in the shape the oracle writes:

    RUNS_DIR/<seedId>/oracle/oracle-result.json        (exit 0 or 2)
    RUNS_DIR/<seedId>/oracle/oracle-error.json         (exit 3: no verdict)

The scorer never runs an evaluator and never imports one.  It compares what an
evaluator reported with the independently authored expectations in
``expected/public-expectations.json`` (and, after a reveal, with the held-out
entries whose commitments match ``expected/heldout-seals.json``).

It reports raw counts only.  No percentage, rate or pass/fail target is
computed: with 10 clean controls one false alarm moves any rate by ten points,
so the counts and their denominators are the result.
"""
import argparse
import hashlib
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
DEFAULT_CATALOG = HERE / "fault-catalog" / "catalog.json"
DEFAULT_PUBLIC = HERE / "expected" / "public-expectations.json"
DEFAULT_SEALS = HERE / "expected" / "heldout-seals.json"
NO_VERDICT = ("BLOCKED", "QUARANTINED", "NOT_EVALUATED", "MISSING", "EXIT3")


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def load_json(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def normalize_observed(result):
    """oracle-result.json -> {exitCode, criteria{name: {...}}, composite, withdrawalComparison}."""
    criteria = {}
    for c in result.get("criteria", []):
        sides = c.get("sides")
        criteria[c["criterion"]] = {
            "status": c["status"],
            "baseline": None if not sides else {"outcome": sides["baseline"]["outcome"], "primaryReason": sides["baseline"]["primaryReason"]},
            "clientOnly": None if not sides else {"outcome": sides["clientOnly"]["outcome"], "primaryReason": sides["clientOnly"]["primaryReason"]},
            "comparison": c.get("comparison"),
        }
    comp = None
    for c in result.get("composites", []):
        if c.get("sides"):
            comp = {
                "comparison": c.get("comparison"),
                "baseline": c["sides"]["baseline"]["outcome"],
                "clientOnly": c["sides"]["clientOnly"]["outcome"],
            }
    wp = (result.get("diagnostics") or {}).get("withdrawalPair")
    return {
        "exitCode": result.get("exitCode"),
        "criteria": criteria,
        "composite": comp,
        "withdrawalComparison": wp.get("comparison") if wp else None,
    }


def load_observed(runs_dir, seed_id):
    base = Path(runs_dir) / seed_id / "oracle"
    result = base / "oracle-result.json"
    if result.exists():
        return normalize_observed(load_json(result))
    if (base / "oracle-error.json").exists():
        return {"exitCode": 3, "criteria": {}, "composite": None, "withdrawalComparison": None}
    return None


def verify_reveal(reveal_path, seals_path, catalog_path, public_path):
    """Return (valid entries by seed id, list of violations)."""
    seals_doc = load_json(seals_path)
    violations = []
    if sha(Path(catalog_path).read_bytes()) != seals_doc["catalogSha256"]:
        violations.append("catalog.json changed after sealing")
    if sha(Path(public_path).read_bytes()) != seals_doc["publicExpectationsSha256"]:
        violations.append("public-expectations.json changed after sealing")
    commits = {s["seedId"]: s["commit"] for s in seals_doc["seals"]}
    valid = {}
    seen = set()
    for entry in load_json(reveal_path)["entries"]:
        seed = entry["seedId"]
        seen.add(seed)
        if commits.get(seed) is None:
            violations.append("%s: no seal exists" % seed)
        elif sha(canon(entry)) != commits[seed]:
            violations.append("%s: reveal does not match its commitment" % seed)
        else:
            valid[seed] = entry
    for seed in sorted(set(commits) - seen):
        violations.append("%s: sealed seed not revealed" % seed)
    if violations:
        return {}, violations
    return valid, []


def side_units(expected_crit):
    for role in ("baseline", "clientOnly"):
        if expected_crit.get(role):
            yield role, expected_crit[role]


def score(runs_dir, catalog_path=DEFAULT_CATALOG, public_path=DEFAULT_PUBLIC, seals_path=DEFAULT_SEALS, reveal_path=None, other_dir=None):
    catalog = load_json(catalog_path)
    public = {e["seedId"]: e for e in load_json(public_path)["expectations"]}
    held_ids = sorted(s["id"] for s in catalog["seeds"] if s["class"] == "held-out")
    classes = {s["id"]: s["class"] for s in catalog["seeds"]}
    scored_by = {s["id"]: s["scoredBy"] for s in catalog["seeds"]}
    expectations = {}
    for seed_id, e in public.items():
        expectations[seed_id] = {"class": classes[seed_id], "severity": e["severity"], "expected": e["expected"]}
    violations = []
    revealed = {}
    if reveal_path is not None:
        revealed, violations = verify_reveal(reveal_path, seals_path, catalog_path, public_path)
        for seed_id, entry in revealed.items():
            expectations[seed_id] = {"class": "held-out", "severity": entry["severity"], "expected": entry["expected"]}
    counts = {
        "seedsInCatalog": len(catalog["seeds"]),
        "seedsScored": 0,
        "seedsNotOracleScored": 0,
        "heldOutSeeds": len(held_ids),
        "heldOutScored": 0,
        "heldOutUnrevealed": 0 if revealed else len(held_ids),
        "sealViolations": len(violations),
        "seedsWithNoResult": 0,
        "sideChecks": 0,
        "seededDefects": 0,
        "detections": 0,
        "detectionsWithExpectedReason": 0,
        "criticalDefects": 0,
        "criticalMisses": 0,
        "expectedPassSides": 0,
        "falseAlarms": 0,
        "cleanControlSeeds": 0,
        "cleanControlFalseAlarms": 0,
        "cleanControlBlockedSides": 0,
        "blockedRuns": 0,
        "blockedAsExpected": 0,
        "oracleDisagreements": 0,
        "reasonDisagreements": 0,
        "comparisonDisagreements": 0,
        "exitCodeDisagreements": 0,
        "compositeDisagreements": 0,
        "crossEvaluatorDisagreements": 0,
    }
    detail = {"criticalMissSeeds": [], "falseAlarmSeeds": [], "blockedRunSeeds": [], "disagreementSeeds": [], "noResultSeeds": [], "crossEvaluatorSeeds": []}
    for seed_id in sorted(expectations):
        if scored_by.get(seed_id) != "oracle":
            counts["seedsNotOracleScored"] += 1
            continue
        info = expectations[seed_id]
        exp = info["expected"]
        obs = load_observed(runs_dir, seed_id)
        counts["seedsScored"] += 1
        if info["class"] == "held-out":
            counts["heldOutScored"] += 1
        if info["class"] == "clean":
            counts["cleanControlSeeds"] += 1
        if obs is None:
            counts["seedsWithNoResult"] += 1
            detail["noResultSeeds"].append(seed_id)
        disagree = False
        if obs is not None and obs["exitCode"] != exp["exitCode"]:
            counts["exitCodeDisagreements"] += 1
            disagree = True
        for name, ecrit in sorted(exp["criteria"].items()):
            ocrit = None if obs is None else obs["criteria"].get(name)
            ostatus = "MISSING" if obs is None else ("EXIT3" if obs["exitCode"] == 3 else (ocrit["status"] if ocrit else "MISSING"))
            for role, eside in side_units(ecrit):
                counts["sideChecks"] += 1
                o = None if ocrit is None else ocrit.get(role)
                oo = o["outcome"] if o else ostatus
                is_defect = eside["outcome"] == "FAIL"
                if is_defect:
                    counts["seededDefects"] += 1
                    if info["severity"] == "critical":
                        counts["criticalDefects"] += 1
                if eside["outcome"] == "PASS":
                    counts["expectedPassSides"] += 1
                if oo == "FAIL":
                    if is_defect:
                        counts["detections"] += 1
                        if o["primaryReason"] == eside["primaryReason"]:
                            counts["detectionsWithExpectedReason"] += 1
                    elif eside["outcome"] == "PASS":
                        counts["falseAlarms"] += 1
                        detail["falseAlarmSeeds"].append("%s/%s/%s" % (seed_id, name, role))
                        if info["class"] == "clean":
                            counts["cleanControlFalseAlarms"] += 1
                if is_defect and oo != "FAIL":
                    if info["severity"] == "critical":
                        counts["criticalMisses"] += 1
                        detail["criticalMissSeeds"].append("%s/%s/%s" % (seed_id, name, role))
                if eside["outcome"] in ("PASS", "FAIL") and oo in NO_VERDICT:
                    counts["blockedRuns"] += 1
                    detail["blockedRunSeeds"].append("%s/%s/%s" % (seed_id, name, role))
                    if info["class"] == "clean":
                        counts["cleanControlBlockedSides"] += 1
                if eside["outcome"] == "BLOCKED" and oo == "BLOCKED":
                    counts["blockedAsExpected"] += 1
                if oo != eside["outcome"]:
                    disagree = True
                elif o and o["primaryReason"] != eside["primaryReason"]:
                    counts["reasonDisagreements"] += 1
                    disagree = True
            if obs is not None and obs["exitCode"] != 3:
                if (ocrit["status"] if ocrit else "MISSING") != ecrit["status"]:
                    disagree = True
                elif ocrit and ocrit["comparison"] != ecrit["comparison"]:
                    counts["comparisonDisagreements"] += 1
                    disagree = True
        if obs is not None and obs["exitCode"] != 3:
            ec = exp.get("composite")
            if ec is not None:
                oc = obs["composite"]
                if oc is None or (oc["comparison"], oc["baseline"], oc["clientOnly"]) != (ec["comparison"], ec["baseline"], ec["clientOnly"]):
                    counts["compositeDisagreements"] += 1
                    disagree = True
            if exp.get("withdrawalComparison") is not None and obs["withdrawalComparison"] != exp["withdrawalComparison"]:
                counts["compositeDisagreements"] += 1
                disagree = True
        if disagree:
            counts["oracleDisagreements"] += 1
            detail["disagreementSeeds"].append(seed_id)
        if other_dir is not None:
            other = load_observed(other_dir, seed_id)
            if canon(other) != canon(obs):
                counts["crossEvaluatorDisagreements"] += 1
                detail["crossEvaluatorSeeds"].append(seed_id)
    return {"scoringVersion": "1.0", "counts": counts, "detail": {k: sorted(v) for k, v in detail.items()}, "sealViolationMessages": violations}


def render(report):
    c = report["counts"]
    lines = [
        "AfterDev C2 benchmark: raw counts (no rates, no targets)",
        "seeds in catalog: %d | scored by oracle: %d | not oracle-scored (planner): %d" % (c["seedsInCatalog"], c["seedsScored"], c["seedsNotOracleScored"]),
        "held-out seeds: %d | scored after reveal: %d | unrevealed (excluded): %d | seal violations: %d" % (c["heldOutSeeds"], c["heldOutScored"], c["heldOutUnrevealed"], c["sealViolations"]),
        "seeds with no result: %d" % c["seedsWithNoResult"],
        "side checks: %d" % c["sideChecks"],
        "seeded defects detected (FAIL reported on a FAIL-expected side): %d of %d" % (c["detections"], c["seededDefects"]),
        "  ...with the expected primary reason: %d of %d" % (c["detectionsWithExpectedReason"], c["seededDefects"]),
        "critical defects missed: %d of %d" % (c["criticalMisses"], c["criticalDefects"]),
        "false alarms (FAIL reported on a PASS-expected side): %d of %d expected-pass sides" % (c["falseAlarms"], c["expectedPassSides"]),
        "clean controls: %d seeds, %d false alarms, %d blocked sides" % (c["cleanControlSeeds"], c["cleanControlFalseAlarms"], c["cleanControlBlockedSides"]),
        "blocked runs (no verdict where one was expected): %d | blocked as expected: %d" % (c["blockedRuns"], c["blockedAsExpected"]),
        "disagreements with the independent expectation: %d seeds (reason-only: %d, comparison: %d, exit code: %d, composite/withdrawal: %d)"
        % (c["oracleDisagreements"], c["reasonDisagreements"], c["comparisonDisagreements"], c["exitCodeDisagreements"], c["compositeDisagreements"]),
        "disagreements between two evaluators: %d" % c["crossEvaluatorDisagreements"],
    ]
    for key in ("criticalMissSeeds", "falseAlarmSeeds", "blockedRunSeeds", "disagreementSeeds", "noResultSeeds", "crossEvaluatorSeeds"):
        if report["detail"][key]:
            lines.append("%s: %s" % (key, ", ".join(report["detail"][key])))
    for v in report["sealViolationMessages"]:
        lines.append("SEAL VIOLATION: " + v)
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--runs", required=True, help="directory with one subdirectory per seed id")
    ap.add_argument("--catalog", default=str(DEFAULT_CATALOG))
    ap.add_argument("--public", default=str(DEFAULT_PUBLIC))
    ap.add_argument("--seals", default=str(DEFAULT_SEALS))
    ap.add_argument("--reveal", default=None, help="private reveal file; only use after the evaluator under test is frozen")
    ap.add_argument("--other", default=None, help="second evaluator's runs directory, to count cross-evaluator disagreements")
    ap.add_argument("--json", default=None, help="write the report here as canonical JSON")
    args = ap.parse_args(argv)
    for p in (args.runs, args.catalog, args.public):
        if not Path(p).exists():
            sys.stderr.write("missing input: %s\n" % p)
            return 2
    if args.reveal is not None and not Path(args.reveal).exists():
        sys.stderr.write("missing reveal file: %s\n" % args.reveal)
        return 2
    report = score(args.runs, args.catalog, args.public, args.seals, args.reveal, args.other)
    print(render(report))
    if args.json:
        Path(args.json).write_bytes(canon(report))
    return 1 if report["counts"]["sealViolations"] else 0


if __name__ == "__main__":
    sys.exit(main())

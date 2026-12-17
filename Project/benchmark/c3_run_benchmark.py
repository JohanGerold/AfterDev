"""C3 driver: materialize every oracle-scored seed, run the standalone oracle, score with scoring.py.

    python -B Project/benchmark/c3_run_benchmark.py --json Project/benchmark/C3-scores.json

Measurement tool only. It reuses the independent synthetic run builder inside
``Project/tests/oracle/test_oracle.py`` (file formats only, no runner logic) and
imports nothing from ``Project/runner`` or ``Project/planner``. Held-out recipes
are read from the private reveal file *locally in memory*; neither recipes nor
expected decisions are written to the output. Only raw aggregate counts and
seed ids of any anomaly are reported.
"""
import argparse
import importlib.util
import json
import platform
import shutil
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORACLE_TESTS = HERE.parent / "tests" / "oracle"
sys.path.insert(0, str(ORACLE_TESTS))
sys.path.insert(0, str(HERE))

import scoring  # noqa: E402


def _load_oracle_tests():
    """Load the oracle test module (the synthetic run builder) by path; it is not a sibling module."""
    path = ORACLE_TESTS / "test_oracle.py"
    spec = importlib.util.spec_from_file_location("c3_oracle_tests", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


T = _load_oracle_tests()


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", required=True)
    args = ap.parse_args(argv)

    catalog = json.loads(T.CATALOG_PATH.read_text(encoding="utf-8"))
    seeds = {s["id"]: s for s in catalog["seeds"]}
    public = T._public()
    reveal = T._reveal()
    work = Path(tempfile.mkdtemp(prefix="c3-bench-"))
    runs = work / "runs"
    timings = {"clean": [], "development": [], "held-out": []}
    exits = {}
    started = time.perf_counter()
    try:
        for seed_id in sorted(seeds):
            s = seeds[seed_id]
            if s["scoredBy"] != "oracle":
                continue
            if seed_id in public:
                recipe = s["recipe"]
            elif seed_id in reveal:
                recipe = reveal[seed_id]["recipe"]
            else:
                continue  # held-out seed with no reveal material: counted as unrevealed by the scorer
            t0 = time.perf_counter()
            tmp = work / "build" / seed_id
            tmp.mkdir(parents=True)
            code, res, odir = T.run_seed(recipe, tmp, seed_id)
            elapsed = time.perf_counter() - t0
            timings[s["class"]].append(elapsed)
            exits[s["class"]] = exits.get(s["class"], {})
            exits[s["class"]][str(code)] = exits[s["class"]].get(str(code), 0) + 1
            shutil.copytree(odir, runs / seed_id / "oracle")
        total = time.perf_counter() - started

        public_only = scoring.score(runs)
        sealed = scoring.score(runs, reveal_path=T.REVEAL_PATH)
    finally:
        shutil.rmtree(work, ignore_errors=True)

    def stats(xs):
        if not xs:
            return {"seeds": 0}
        xs = sorted(xs)
        return {"seeds": len(xs), "totalSeconds": round(sum(xs), 3), "medianSeconds": round(xs[len(xs) // 2], 3), "maxSeconds": round(xs[-1], 3)}

    additive = ["seedsScored", "sideChecks", "seededDefects", "detections", "detectionsWithExpectedReason", "criticalDefects",
                "criticalMisses", "expectedPassSides", "falseAlarms", "blockedRuns", "blockedAsExpected", "oracleDisagreements"]
    held_only = {k: sealed["counts"][k] - public_only["counts"][k] for k in additive}
    out = {
        "task": "C3",
        "heldOutOnlyCounts_derivedAsRevealedMinusPublicOnly": held_only,
        "cleanAndDevelopmentOnlyCounts": {k: public_only["counts"][k] for k in additive},
        "evidenceKind": "measurement on the synthetic catalog (owned fixtures, standalone oracle, in-process)",
        "python": platform.python_version(),
        "platform": platform.platform(),
        "catalogSeedCounts": catalog["seedCounts"],
        "plannerOnlySeedIds": sorted(i for i, s in seeds.items() if s["scoredBy"] != "oracle"),
        "scoredPublicOnly_heldOutUnrevealed": public_only,
        "scoredWithVerifiedReveal": sealed,
        "oracleExitCodesBySeedClass": exits,
        "runtimeSeconds": {
            "wallClockTotalIncludingMaterialization": round(total, 3),
            "perClass": {k: stats(v) for k, v in timings.items()},
        },
    }
    Path(args.json).write_text(json.dumps(out, indent=2, sort_keys=True, allow_nan=False) + "\n", encoding="utf-8")
    c = sealed["counts"]
    print(scoring.render(sealed))
    print("public-only pass held-out unrevealed:", public_only["counts"]["heldOutUnrevealed"])
    print("wall clock %.1fs" % total)
    return 0


if __name__ == "__main__":
    sys.exit(main())

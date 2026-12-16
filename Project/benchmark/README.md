# AfterDev C2 benchmark: independent fault catalog and blind-test scoring

Task `C2` (`20261216-010-C2-Claude`). Everything here is **synthetic**: no real mail, money, bank, UPI account or personal data. All values are local fixtures with random synthetic identities.

> **Evidence boundary.** The catalog and the scorer are a *proposal and a measurement tool*. Nothing in this folder measures how accurate AfterDev is. The scorer reports raw counts. It states no accuracy target, no rate and no pass mark.

## What is in this folder

| Path | Purpose |
|---|---|
| `fault-catalog/build_catalog.py` | Authoring script. Holds every seed and, written by hand, every expected decision. Imports no evaluator, no runner, no oracle code. |
| `fault-catalog/catalog.json` | Public catalog: clean controls, development seeds (full recipe) and held-out seeds (commitment only). |
| `expected/public-expectations.json` | Independent expected decisions for the clean and development seeds. |
| `expected/heldout-seals.json` | Commit-reveal seals for the held-out seeds, plus the SHA-256 of the two public files at sealing time. |
| `expected/heldout-reveal.local.json` | **Private** reveal material (nonce, recipe, expected decisions of the held-out seeds). Listed in `.gitignore`. Never share it with anyone who tunes against the benchmark. |
| `scoring.py` | Raw-count scorer. Standard library only. Never runs or imports an evaluator. |

## Seeds

82 seeds at the time of writing: **10 clean controls, 47 development seeds, 25 held-out seeds** (about 30 percent of all seeds), `catalog.json` `seedCounts` is authoritative.

Groups (public, also for held-out seeds):

| Group | What it covers |
|---|---|
| `clean-control` | Healthy apps. A false alarm here is a defect of the evaluator, not of the app. Includes benign noise. |
| `e-case` | The demonstration cases `E01` to `E09` (`Global/Knowledge/Evaluation protocol.md`): sender unavailable, reader disabled, success-only app, broken preferred route, one dead reader, duplicate receipt, volatile store, hidden duplicate rows, cache outside `DATA_DIR`, surviving old process, replaced volume, acknowledged but not stored. |
| `boundary` | Receipt arrival at `eps/2`, `W - delta`, `W`, `W + eps`, `W + eps + delta`, before the anchor, and beyond the horizon. |
| `late-events` | Late receipts, an extra late copy, reader death after two duplicates, commit plus timeout, timeout without a row, sealed and unsealed receiver restart, the 5 second rehearsal window. |
| `counterexample` | Misdirected copy (`L09`), credential TTL before and after expiry (`L09`), wrong amount, unattributable message, missing positive control, agency-only delivery. |
| `shared-fallback` | `R-02-fc`: agency fallback (Trap 2), fake success (Trap 3), egress attempt, unhealthy tripwire. |
| `counterexample-upi` | `R-05a`: duplicate `pa` (both orders), `%2540` double encoding, Cyrillic and full-width and zero-width homoglyphs, upper-case handle, `am=49` and `49.0`, `cu=inr`, `tr` with a trailing newline, agency payee, order versus `/qr` mismatch, missing QR. |
| `counterexample-callback` | `R-05c`: spoofed `channel: "client"` with an agency payee, missing, duplicate, `NaN` body, late, wrong amount, unattributable body. |
| `counterexample-render` | `R-05b` (Wave 3): rendered QR mismatch, no QR element, and the Wave 2 "API-declared QR only" case. |
| `integrity` | Manifest drift, cross-profile leak, tampered segment, wrong raw hash, in-attempt retry (all exit code `2`). |
| `planner` | `E10`, `E11`, `E12`. These are decided by the invalidation planner, not by the oracle. They are listed so the catalog covers `E01` to `E12`; the scorer counts them as *not oracle-scored*. |

Severity (`critical`, `major`) is assigned in `build_catalog.py` **before** any evaluator is run, as the evaluation protocol requires.

## Recipes

A development seed carries a `recipe`:

```json
{ "criteria": ["R-02-confirm"], "profiles": ["A", "B"], "storage": false, "wave": 2,
  "approvalRef": "D-010", "faults": { "B": ["no-receipt"] }, "run": [] }
```

`faults` lists named faults per profile and `run` lists run-level faults. The names are interpreted by the synthetic run builder inside `Project/tests/oracle/test_oracle.py` (`materialize`, `apply_fault`), which writes a complete `runs/<runId>/` directory in the `observation-interface.v1` format. The builder knows file formats only; it contains no runner logic. Any other implementation can materialize the same seeds from the same recipes.

## Expected decisions

`public-expectations.json` stores, per seed and criterion: `status`, both side outcomes with `primaryReason` and `secondaryReasons`, the `comparison`, required `notes`, and the run `exitCode`. Composite `R-05` and the withdrawal reading are recorded where relevant.

These were written from the C1 criteria and truth tables, **not copied from oracle output**. While the catalog was first checked against the oracle, three authoring errors surfaced and were corrected by re-reading the criterion text (not by changing the oracle): `LATE-reader-death` must list `OBS_PARTIAL` as a secondary reason, `R05-uppercase` must list `QR_API_INCONSISTENT` (the app's `payeeVpa` field and its URI disagree), and the `R-05c` agency-payee recipes belong on profile A, which is the only profile with an agency VPA. Because the seals were created before these fixes, the held-out seals were regenerated (`--reseal`) once; any later change should be treated as a protocol event.

## Commit-reveal protocol (blind test)

Purpose: let a later builder or tuner work against the development seeds, then be measured on seeds it never saw.

1. **Seal.** `build_catalog.py` draws a random 128-bit nonce for each held-out seed and writes `commit = SHA-256(canonical JSON of {seedId, nonce, recipe, expected, severity, tags})` into `heldout-seals.json`. The seals file also binds `catalog.json` and `public-expectations.json` by SHA-256. Changing either public file after sealing breaks the seal. `build_catalog.py` refuses to run in that state unless `--reseal` is given on purpose.
2. **Freeze.** The party being measured freezes its evaluator (commit hash recorded). From then on `heldout-reveal.local.json` is not shared with it.
3. **Run.** The evaluator is run on all seeds; held-out recipes are handed over *only* as materialized `runs/<runId>/` directories, never as recipes or expectations.
4. **Reveal.** The benchmark owner supplies `heldout-reveal.local.json` to `scoring.py --reveal`. The scorer recomputes every commitment. A changed entry, a missing entry, or a changed public file is a `SEAL VIOLATION`: no held-out seed is scored and the exit code is `1`.
5. **Report.** Held-out and development counts are reported separately (`heldOutScored`, `heldOutUnrevealed`).

Limits that remain: the same author wrote the seeds and the expectations (`L15` incorrect expectations). Expected decisions need independent human review before any result is published as a measurement. The held-out set is sealed against the *evaluator under test*, not against the benchmark author.

## Scoring

```text
python -B Project/benchmark/scoring.py --runs <RUNS_DIR> [--reveal <private reveal file>] [--other <RUNS_DIR_2>] [--json report.json]
```

`RUNS_DIR/<seedId>/oracle/oracle-result.json` (or `oracle-error.json` for exit `3`) is read for each seed. Exit code: `0` normal, `1` seal violation, `2` missing input.

Counts reported (all raw, with the denominator printed next to the count):

| Count | Meaning |
|---|---|
| `seededDefects`, `detections` | Expected-`FAIL` sides, and how many of them the evaluator reported as `FAIL`. `detectionsWithExpectedReason` also requires the expected primary reason. |
| `criticalDefects`, `criticalMisses` | Critical expected-`FAIL` sides, and how many were not reported as `FAIL`. Each miss is listed by `seed/criterion/side`. |
| `expectedPassSides`, `falseAlarms` | Expected-`PASS` sides reported as `FAIL`. `cleanControlFalseAlarms` counts those inside clean-control seeds. |
| `blockedRuns` | Sides where a verdict was expected (`PASS` or `FAIL`) but the evaluator gave none: `BLOCKED`, quarantined, not evaluated, missing, or exit `3`. A blocked side is never a detection. |
| `blockedAsExpected` | Expected-`BLOCKED` sides reported as `BLOCKED`. |
| `oracleDisagreements` | Seeds where any reported status, outcome, comparison or exit code differs from the expectation. Also split into `reasonDisagreements`, `comparisonDisagreements`, `exitCodeDisagreements`, `compositeDisagreements`. |
| `crossEvaluatorDisagreements` | Seeds where two evaluators (`--runs` and `--other`) report different results. |
| `seedsWithNoResult`, `heldOutUnrevealed`, `seedsNotOracleScored` | What is *unmeasured*. Reported, never silently dropped. |

There is deliberately **no** recall, precision, false-alarm rate or accuracy target in the output. Small denominators (10 clean controls) make any rate misleading, and the aspirational targets in the evaluation protocol are not agreed measurements. If a rate is needed later, derive it from these counts and state the denominator and the uncertainty.

## Reproducing

```text
python -B Project/benchmark/fault-catalog/build_catalog.py      # verify, or build on first use
pytest -q Project/tests/oracle/test_oracle.py                   # materializes every seed, runs the oracle, compares with the expectations
```

The catalog tests check that the oracle agrees with every development and clean expectation, and (when the private reveal file is present) with every held-out expectation.

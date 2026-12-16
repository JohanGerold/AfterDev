---
type: chapter
project: AfterDev
chapter: 15
---
# Evaluation protocol

[[Knowledge index]]  /  15  ·  [[Independent testing]] · [[Evidence invalidation]] · [[Hackathon demonstration]]  

### Minimum demonstration cases

| Case | Controlled change | Independent expectation |
|---|---|---|
| E01 | Connected client sender, agency fallback, healthy sink | PASS / PASS for delivery |
| E02 | Same build, client sender unavailable | PASS / FAIL for delivery. Persistence tested separately |
| E03 | Same build, client sender restored | PASS / PASS after a fresh execution |
| E04 | Inbox reader disabled, sender connected | BLOCKED / BLOCKED for delivery. No inferred sender failure |
| E05 | Success-only application fixture with healthy sink | FAIL / FAIL despite success text |
| E06 | A broken agency route takes priority only in baseline | FAIL / PASS. Preserve the unexpected contrast |
| E07 | One healthy observation and one unavailable reader | INCONCLUSIVE. Retain the healthy side’s status |
| E08 | Duplicate receipt inside agreed window | Affected profile fails the exactly-one rule |
| E09 | Order held only in process memory | Restart loses order. R-01 fails even if mail arrived |
| E10 | Account event lost or delayed | Document when reconciliation finds it. Never treat an old pass as fresh final evidence |
| E11 | Configuration changes during an active job | Original output retained as historical only. New run requested |
| E12 | Unrelated wording change to a standalone help page | Planner explains potential reuse. Reference suite checks the proposed skip |

### Larger study after the demo

Start with 100 designed cases across 15 simulated features, 10 persistence defects, 10 calculation defects, 10 external outages, 15 resource-control changes, 10 configuration changes, 10 indirect regressions, 10 incomplete handovers and 10 clean changes. These are planned case counts. Tag defects that overlap categories and assign a primary category to avoid double counting. Expand clean controls and distinct applications before estimating a low false-positive rate. With ten clean cases a single false alarm changes the estimate by ten percentage points.

Compare four methods on the same cases and starting data.

1. Full paired replay provides a reference for what was skipped.
2. Source-diff selection highlights a simple baseline.
3. Source, observed coverage and static account inventory form the serious competing baseline.
4. Experimental conditional dependencies plus versioned evidence rules form the proposed method.

Use independently prepared expected outcomes and manual adjudication where needed. The full suite can also be wrong. Freeze cases before tuning. Use held-out variants, record seeds, alternate run order, clear caches where needed and report cold and warm execution separately. Shadow selection incurs the cost of a full replay. Report estimated savings separately until measured selective runs exist.

| Metric | Calculation or reporting rule |
|---|---|
| Absolute defect recall | Correctly detected seeded defects divided by all applicable known defects. Blocked cases do not count as detections |
| Critical misses | List each critical seeded defect that was not caught, with severity assigned before testing |
| False alarm rate | Incorrect confirmed failures on clean cases divided by all clean cases. Report blocked clean cases separately |
| Stale passes | Reused passes contradicted by current independent evidence. Report count and number of reused passes |
| Skip disagreement | Would-skip decisions whose current reference outcome differs from retained outcome, divided by comparable would-skips |
| Inconclusive rate | Inconclusive pairs divided by attempted pairs. Also report crashes, invalid imports and cancellations |
| Total cost | Compute, model charges, storage, provider charges, orchestration, retries, setup allocation and reviewer time. State pricing assumptions |
| Savings | 1 − selective cost / full cost on equivalent obligations. Use the same formula for time and give median and tail latency |
| Reproducibility | Independent reruns with matching outcomes divided by valid repeats, with every discrepancy retained |

Use “undefined” when a denominator is zero. Include counts alongside percentages and uncertainty for small samples. The previous brainstorm proposed zero critical misses or stale critical passes, at least 95% overall recall, at most 5% false alarms, 50% cost reduction, 40% time reduction and complete evidence linkage. These are aspirational targets. Do not withhold failed benchmarks. Any critical unsafe skip reverts the relevant rule to full testing pending review.

---
type: chapter
project: AfterDev
chapter: 8
---
# Result semantics

[[Knowledge index]]  /  08  ·  [[Shared interface]] · [[Reviewer experience]] · [[Acceptance agreement]]  

**Store separate dimensions.** Execution lifecycle can be queued, running, completed, aborted or errored. The per-profile observation can be PASS, FAIL or BLOCKED. Evidence freshness can be fresh, inherited, stale or absent. An open dispute is a review flag. The client decision is separate. This prevents a new dispute, expiry or exception from overwriting what actually occurred.

| Pair, baseline first | Derived category | Permissible statement |
|---|---|---|
| PASS / PASS | BOTH_PASS | Both profiles met this criterion in the recorded run |
| PASS / FAIL | CLIENT_GAP | The tested client-only profile lost the outcome. Investigate the differing resource set |
| FAIL / PASS | REVERSE_GAP | Baseline failed while client-only passed. Investigate routing, drift and nondeterminism |
| FAIL / FAIL | BOTH_FAIL | Both missed the criterion. This comparison does not isolate a dependence on the agency |
| Either BLOCKED | INCONCLUSIVE | A complete comparison was unavailable. Preserve any known failure on the other side |

An invalid pair, a mismatched artifact or an aborted job cannot produce a valid paired conclusion. Quarantine malformed imports with actionable errors. For a valid run blocked by observation or comparability problems, emit BLOCKED with the relevant reason. Never replace a known observation with a fabricated one to fit a format.

**Aggregation rule.** Show all reasons. Any confirmed, in-scope fresh failure is a failed check. Missing, inconclusive, stale, disputed or unexecuted required evidence prevents an all-clear. A criterion with some verified subchecks and outstanding observations may be described as partial with the underlying counts. A fresh final handover run is mandatory for each critical criterion. A human may record acceptance with exceptions without changing the test history. Never calculate percentage of money earned from test counts.

**Example reviewer text.** “Order 104 was saved in both test stores. The baseline inbox received one matching confirmation. The client-only inbox received none during the five-second demo window. The reader remained healthy. Agency mail access differed between the profiles. Repeat after configuring the client’s sender. Real email delivery was outside this test.”

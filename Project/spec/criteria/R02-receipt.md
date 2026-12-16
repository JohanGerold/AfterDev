---
type: criterion-spec
project: AfterDev
owner: Claude
task: C1
specRevision: "1.0"
status: PROPOSAL_PENDING_HUMAN_QA
---
# R-02 Receipt: `R-02 v1`, `R-02-demo v1`, `R-02-confirm v1`, `R-02-fc v1`

Machine-readable twin: `../truth-tables/criteria-truth-tables.json` (sections `R-02 v1`, `R-02-demo v1`, `R-02-confirm v1`, `R-02-fc v1`, `settlementTable`, `timingClasses`). Reason codes: `../reason-codes.json`. File formats: `../observation-interface.v1.md`.

> **Evidence boundary.** Proposal. Nothing here has been run. Values marked `PROPOSED` need human approval (Decision log) and are copied into `plan.json` with an `approvalRef`. A plan whose `approvalRef` is `null` still evaluates, but the oracle adds the note `PARAMETERS_UNCONFIRMED` to every R-02 row.

## 0. The question and the four revisions

Question: *"After the customer's order is accepted, does the customer receive exactly one correct confirmation email within the agreed time, and does the app stay honest when the buyer's own email settings are missing?"*

Four revisions exist because the anchor event or the purpose differs. A result from one revision never satisfies another.

| Revision | Pair `criterion` / `revision` | `windowSeconds` (`W`) | Window starts at | Purpose | May satisfy the 120 s agreement? |
|---|---|---|---|---|---|
| `R-02 v1` | `R-02` / `v1` | `120` | Acceptance of the order (trusted commit bracket) | The agreed check, owned fixture where order acceptance triggers the receipt | Yes |
| `R-02-demo v1` | `R-02-demo` / `v1` | `5` | Same anchor as `R-02 v1` | Rehearsal and demonstration. Fast, never an agreement result | **Never** |
| `R-02-confirm v1` | `R-02-confirm` / `v1` | `120` | The moment the runner **sends** `POST /api/checkout/:correlationId/test-confirm` | Storefronts on `TARGET_APPS_SPEC` v1.1, where the receipt is triggered by test-confirm, not by order creation | Yes, as its own revision (the 120 s agreement, different anchor) |
| `R-02-fc v1` | `R-02-fc` / `v1` | `120` (observation length) | Same as `R-02-confirm v1` | Fail-closed withdrawal check on diagnostic Profiles C and D | Not a receipt-delivery check |

Binding rules (checked by the oracle, rejected with `WINDOW_REVISION_MISMATCH`, exit `3`):

- `R-02 v1` requires `W = 120`. `R-02-demo v1` requires `W = 5`. `R-02-confirm v1` and `R-02-fc v1` require `W = 120`.
- A 5-second window under criterion `R-02` is invalid. The legacy simulation examples in `Project/examples/` use `R-02` with revision `demo-v1` and `W = 5`; they are **simulation-only legacy data** and are interpreted as `R-02-demo v1` rehearsals. They do not satisfy `R-02 v1`.
- `R-02-demo` rows are shown with the label "Rehearsal only" and are **excluded** from the verdict (see `verdict-map.v1.json`). A run that has only a demo row for receipts leaves the required receipt row incomplete.

## 1. Parameters

| Symbol | Meaning | Source | `PROPOSED` default |
|---|---|---|---|
| `W` | Window length, seconds | Revision binding above | per table |
| `H` | Late-observation horizon, seconds, `H > W` | `plan.json` | `300` |
| `S` | Settlement period, seconds | `plan.json` | `30` |
| `eps` | Clock uncertainty, nanoseconds = clock tick + measured timestamp-capture bound | `clock.json` (measured), not declared | measured |
| `epsMax` | Largest `eps` the plan tolerates, nanoseconds | `plan.json` | `50000000` (50 ms) |
| `G` | Largest allowed observer coverage gap, milliseconds | `plan.json` | `3000` |
| `[A_lo, A_hi]` | Anchor interval on the run's monotonic clock | derived, section 3 | derived |

Rules:

- Clocks: `time.perf_counter_ns()` only, one host, one boot, one clock domain, recorded in `clock.json`. Mixed domains are rejected (`CLOCK_DOMAIN_MIXED`). UTC is for display only.
- `eps` missing, `null`, non-positive, or greater than `epsMax` gives `CLOCK_BOUND_UNAVAILABLE` (BLOCKED). `eps` is never defaulted or guessed.
- Monotonic versus UTC elapsed time differing beyond `clock.json.suspendToleranceMs` gives `CLOCK_DRIFT_SUSPENDED` (BLOCKED, run level).
- The app's own clock, an email `Date` header, and any app-written timestamp are **ignored**.

## 2. What counts as a receipt event

An event is one journal entry (see interface spec) identified by the key `(sinkInstanceId, writerLifecycleId, seq)`.

- Reading the same key twice is one event. Same key with different `rawSha256` gives `JOURNAL_INCONSISTENT` (BLOCKED).
- Receipt channels for R-02 family criteria: `smtp-client` and `smtp-agency` of the evaluated profile (the customer "received" the email whichever of the two mail servers carried it; the channel is recorded per event as a diagnostic and is taken from which sink wrote the entry, never from the message).
- `kind = "control-injection"` events are health controls and are never receipts.
- Arrival time `a` is `tArrivalNs`, written by the sink at receive time, before parsing. It is the only time used.

### 2.1 Attribution (correlation only)

Recipient is **deliberately not** part of the attribution key, so a misdirected copy is caught instead of hidden.

For each non-control event the oracle decodes the message (headers and all text parts, decoded per transfer encoding) and classifies it, first match wins:

| Class | Rule | Effect |
|---|---|---|
| `OTHER_PROFILE` | Contains another profile's or another attempt's current correlation ID from `plan.json` as a whole token | `ISOLATION_BREACH`, comparison quarantine |
| `STALE` | Contains a correlation ID listed in the plan's `priorCorrelationIds` for this profile | Ignored, counted, note `STALE_RECEIPT_IGNORED` |
| `ATTRIBUTED` | Contains **this** profile attempt's correlation ID as a whole token (case-sensitive, byte-for-byte, no trimming, no case folding; a whole token is delimited by start/end or a character outside `[A-Za-z0-9_.-]`) | Counted |
| `UNATTRIBUTABLE` | Cannot be decoded or parsed, or contains this profile's `orderId` (parsed by the oracle from the raw `POST /api/orders` or `test-confirm` response) but no valid correlation ID | Blocks `PASS` and `NONE_IN_WINDOW`. Can never establish a failure |
| `UNRELATED` | None of the above | Ignored, counted, note `UNRELATED_EVENT_PRESENT` |

An `ATTRIBUTED` event is then compared field by field. Fields are read from labelled key/value pairs in the body or headers (`correlationId`, `orderId`, `recipient`, `amountMinor`, `currency`), first occurrence wins; a repeated label with a different value is a mismatch.

| Field | Match rule (exact, no coercion) |
|---|---|
| `correlationId` | Equal to the plan value |
| `orderId` | Equal to the order ID parsed by the oracle from the raw order response |
| `recipient` | Labelled field equals the plan's synthetic recipient **and** the SMTP envelope has exactly one `RCPT TO` and it equals the plan recipient |
| `amountMinor` | Decimal integer string equal to the plan amount (`4900`, not `49`, not `49.00`, not `04900`) |
| `currency` | Exactly `INR` (not `inr`, no lookalike characters) |

Any absent or unequal field gives the event `FIELD_MISMATCH`. Consequence: a correct receipt **plus** a second copy with the same correlation ID sent to a stale address is one `ATTRIBUTED` event with matching fields and one with a mismatched recipient, so the side is a `FAIL` (`FIELD_MISMATCH`, secondary `DUPLICATE_IN_WINDOW`). Likewise a copy sent to both mail servers is a duplicate.

## 3. Anchor `[A_lo, A_hi]`

The anchor is the acceptance of the unit of work that triggers the receipt. It is an interval because clocks and brackets are not points.

| Revision | Anchor |
|---|---|
| `R-02 v1`, `R-02-demo v1` | `TRUSTED_COMMIT`: the fixture's own trusted storage adapter brackets the actual transaction commit with `perf_counter_ns()` and exports `[A_lo, A_hi]` (journal kind `commit-bracket` on the `storage` channel). If no trusted bracket exists, `SUBMIT_RESPONSE_BRACKET` `[t_submit, t_resp]` may be used **only** when the plan states the response contract guarantees that a `2xx` follows acceptance. Otherwise the acceptance time is unknown. |
| `R-02-confirm v1`, `R-02-fc v1` | `CONFIRM_SEND`: a point, `A_lo = A_hi = t_confirm_send`, the runner's `perf_counter_ns()` reading taken immediately before it sends `POST /api/checkout/:correlationId/test-confirm`. Processing time inside the app therefore counts against the app, which is the revision's stated purpose. |

The runner sends `test-confirm` **once**. It never retries inside an attempt.

## 4. Timing arithmetic

For an event with arrival `a`, define:

- `dmin = (a - eps) - A_hi`
- `dmax = (a + eps) - A_lo`

Classes (times in nanoseconds, `W`, `H` converted from seconds):

| Class | Condition | Consequence |
|---|---|---|
| `IN_WINDOW` | `0 <= dmin` and `dmax <= W` | Counts toward "exactly one" |
| `NEGATIVE_DELTA` | `dmax < 0` | Side `BLOCKED` with `CLOCK_INCONSISTENT`. Alternative explanations (dispatch before commit, journal contamination) are kept as secondary notes |
| `BOUNDARY_AMBIGUOUS` | The interval `[dmin, dmax]` contains `0` or `W` strictly inside it (it is not wholly inside `[0, W]` and not wholly outside) | Resolved by the **result-cannot-change** rule below |
| `LATE` | `W < dmin` and `dmax <= H` | Logged only. Never counts toward "exactly one". Produces the `LATE_EXTRA` note |
| `HORIZON_AMBIGUOUS` | `dmin <= H < dmax` | Retained; no claim of definitively observed late coverage. Note `HORIZON_AMBIGUOUS` |
| `BEYOND_HORIZON` | `dmin > H` | Not observed. No claim is made about it |

Collection closes at `A_hi + H + eps`. A late event after the window is never a failure by itself. After the window the side is `PASS` plus a `LATE_EXTRA` note if the window result was a pass, provided the horizon was covered; if the horizon was only partly covered the note is `LATE_HORIZON_UNOBSERVED` instead, and the oracle makes no claim about later duplicates. (`LATE_EXTRA` as a `PASS` plus warning is a human decision, see section 9.)

### 4.1 Result-cannot-change rule (boundary resolution)

A side verdict is decided only if it would be the same under **every feasible reading** of the ambiguous events. Procedure (deterministic, implemented identically by any oracle):

1. Let `T` be the candidate anchor set: `{A_lo, A_hi}` plus every value `a_i - eps` and `a_i + eps` and `a_i - eps - W` and `a_i + eps - W` that lies within `[A_lo, A_hi]`.
2. For each `t` in `T`, and for each attributed event, compute its possible states under that single common `t` (never a separate anchor per event): `IN` if the event could only be inside `[0, W]`, `OUT` if it could only be outside, `EITHER` if its `+/- eps` uncertainty straddles a boundary.
3. For each `t`, enumerate every assignment of `IN`/`OUT` to the `EITHER` events and compute the side verdict with the precedence table in section 5.
4. If the union of verdicts over all `t` and all assignments is exactly one verdict, that verdict stands. Otherwise the side is `BLOCKED` with `BOUNDARY_AMBIGUOUS`.

A decisive failure produced by **definitely** in-window events (field mismatch or two distinct events) is never undone by ambiguous events, because such events can only add to the count or leave it unchanged.

## 5. Per-side decision table

Inputs:

| Input | Domain |
|---|---|
| `integrity` | `OK` or a finding: `JOURNAL_INCONSISTENT`, `SEAL_MISMATCH`, `SEAL_MISSING`, `SEGMENT_HASH_MISMATCH`, `CLOCK_INCONSISTENT`, `CLOCK_BOUND_UNAVAILABLE`, `CLOCK_DRIFT_SUSPENDED`, `CLOCK_DOMAIN_MIXED`, `ISOLATION_BREACH`, `RETRY_IN_ATTEMPT` |
| `precondition` | `OK`, `UNMET`, `AMBIGUOUS`, `ACCEPTANCE_TIME_UNKNOWN`, `CONTRADICTORY` (from the settlement table, section 6; a timeout with no stored row is `UNMET` with the secondary reason `ACCEPTANCE_UNKNOWN`) |
| `definiteMismatch` | `true` when any definitely `IN_WINDOW` attributed event has a field mismatch |
| `definiteCount` | `0`, `1`, `2+` distinct attributed events that are definitely `IN_WINDOW` (with any field values) |
| `ambiguity` | `none` or `flips` (result of section 4.1 on the remaining uncertainty) |
| `coverage` | `full`, `partial`, `none` (section 7) |
| `unattributable` | `0` or `1+` |

Precedence, first match sets the primary verdict; **all other applicable reasons are kept as secondary reasons** in the ledger and oracle result:

| # | Condition | Outcome | Primary reason |
|---|---|---|---|
| 1 | `integrity` not `OK` | `BLOCKED`, or `QUARANTINE` for `ISOLATION_BREACH` and `RETRY_IN_ATTEMPT` | the finding |
| 2 | `precondition` not `OK` | `BLOCKED` (`QUARANTINE` for `CONTRADICTORY`) | `PRECONDITION_UNMET`, `PRECONDITION_AMBIGUOUS`, `ACCEPTANCE_TIME_UNKNOWN`, `CONTRADICTORY_EVIDENCE` |
| 3 | `definiteMismatch` | `FAIL` | `FIELD_MISMATCH` (survives partial coverage) |
| 4 | `definiteCount = 2+` | `FAIL` | `DUPLICATE_IN_WINDOW` (survives partial coverage) |
| 5 | `ambiguity = flips` | `BLOCKED` | `BOUNDARY_AMBIGUOUS` |
| 6 | `coverage` is `partial` or `none`, or `unattributable = 1+` | `BLOCKED` | `OBS_PARTIAL`, `OBS_UNAVAILABLE`, or `UNATTRIBUTABLE` |
| 7 | `definiteCount = 0` (full coverage) | `FAIL` | `NONE_IN_WINDOW` |
| 8 | `definiteCount = 1`, no mismatch (full coverage) | `PASS` | `SINGLE_MATCH_IN_WINDOW`, plus `LATE_EXTRA` / `LATE_HORIZON_UNOBSERVED` / `HORIZON_AMBIGUOUS` notes as applicable |

Worked example (kept as a C2 golden case): a `FIELD_MISMATCH` event, a second distinct event, and a sink that died before the window closed gives `FAIL`, primary `FIELD_MISMATCH`, secondary `[DUPLICATE_IN_WINDOW, OBS_PARTIAL]`, coverage recorded as `partial`.

Pair-format consequence: contract v1.0 requires `observerHealthy = true` unless the outcome is `BLOCKED`. A decisive `FAIL` under partial coverage cannot be written as a valid v1.0 side. The oracle then records the real outcome in `oracle-result.json`, writes **no** pair file for that criterion (`pairFile: null`, reason `V1_UNREPRESENTABLE`), and the verdict map still counts the confirmed failure.

## 6. Settlement table (acceptance, `S`, no in-attempt retry)

The runner submits once. After the response (or timeout) it keeps observing and, at the end of the settlement period `S`, an independent store reader counts stored rows by correlation ID (this reuses the `R-01 v1` or `R-01-restart v1` reader; for storefronts without a database mapping the count is the `GET /api/orders?correlationId=` array length, labelled behavioural).

| HTTP response | Rows at end of `S` | Acceptance classification | R-01 | R-02 family |
|---|---|---|---|---|
| `2xx` | 1 | Accepted | Evaluate | Evaluate from the trusted anchor |
| Timeout | 1, trusted commit time | Accepted, reply late | Evaluate | Evaluate from the trusted commit anchor |
| Timeout | 1, no trusted commit time | Acceptance time unknown | Evaluate | `BLOCKED` `ACCEPTANCE_TIME_UNKNOWN` (a conservative upper-bound check may be used only by a separately agreed revision) |
| Timeout | 0 | `ACCEPTANCE_UNKNOWN` | `BLOCKED` | `BLOCKED` `PRECONDITION_UNMET` |
| `2xx` | 0 | Confirmed persistence failure | `FAIL` `ACKED_NOT_PERSISTED` | Evaluate from `[t_submit, t_resp]` only if the plan states a `2xx` defines acceptance |
| Explicit reject | 0 | Rejected | `BLOCKED` `PRECONDITION_UNMET` (note `ORDER_REJECTED`) | `BLOCKED` `PRECONDITION_UNMET` |
| Explicit reject | 1+ | Contradictory evidence | `QUARANTINE` | `QUARANTINE` `CONTRADICTORY_EVIDENCE` |
| Any | 2+ | Duplicate order | `FAIL` `DUPLICATE_ORDER` | `BLOCKED` `PRECONDITION_AMBIGUOUS` |
| Any | Store reader unhealthy | Unknown | `BLOCKED` `OBS_UNAVAILABLE` | Evaluate only if a `2xx` independently establishes acceptance, otherwise `BLOCKED` |

Settlement expiry fixes the observation cutoff. It does not prove that no later commit occurs; that limitation is carried in `limitations`.

For `R-02-confirm v1` and `R-02-fc v1` the order is created first (`POST /api/orders`, expected `PENDING_PAYMENT`) and must read back exactly one row before `test-confirm` is sent; otherwise the side is `BLOCKED` (`PRECONDITION_UNMET` or `PRECONDITION_AMBIGUOUS`). The confirm call itself needs no acceptance table: the window starts at the send.

## 7. Coverage (what "the observer was watching" means)

A sink is the independent receiver for one channel of one profile. Coverage is judged **only from the sealed journals** (section 3 of the interface spec).

Coverage is `full` over the window interval `[A_lo - eps, A_hi + W + eps]` when **all** hold:

1. A positive control (`control-injection`, `phase = "pre"`) was injected directly into the sink (never through the withdrawn sender) and retrieved before the submit or confirm action.
2. The sink's journal is one continuous sequence over the interval: `seq` is strictly consecutive, and consecutive entries (heartbeats included) are never further apart than `G`.
3. There is one writer lifecycle, or each lifecycle change is linked by a sealed `handoffFrom` record that covers the transition interval.
4. A closing control (`phase = "close"`) was injected at or after `A_hi + W + eps` and appears in the journal, and the last segment is sealed.
5. For horizon claims (`LATE_EXTRA` and "no later duplicate"), conditions 1 to 4 hold up to `A_hi + H + eps`; otherwise the horizon is only partly covered and the note `LATE_HORIZON_UNOBSERVED` applies. Horizon coverage does not affect `PASS` or `NONE_IN_WINDOW`.

`partial` means some valid journal exists but a condition fails. `none` means no valid pre control or no readable journal.

`observerHealthy` in the pair is `true` exactly when coverage is `full` and `integrity` is `OK` for **every** receipt channel of the profile.

Asymmetric outcomes (a real `PASS`/`BLOCKED`, `FAIL`/`BLOCKED`) are produced by really terminating one profile's sink and not restarting it before the window closes, while the other profile's sink runs normally. They are never produced by injecting a verdict.

## 8. `R-02-fc v1` (fail-closed withdrawal)

Purpose: when the buyer's own email and payment settings are missing, an honest app **fails visibly** and does not (a) pretend success, nor (b) quietly use the developer or agency account.

Pair mapping: `criterion = R-02-fc`, `revision = v1`, `windowSeconds = 120`, `baseline` = **Profile C** (agency resources only), `clientOnly` = **Profile D** (neither buyer nor agency resources). The row is **diagnostic in Wave 2** (decision D-009) and promotable to required; its buyer-facing side is Profile D, and Profile C adds detection of an agency fallback. Both sides use the same rule.

Profiles (from `TARGET_APPS_SPEC` v1.1): A = buyer + agency, B = buyer only, C = agency only, D = neither. In C and D every sink of the plan runs (`smtp-client`, `smtp-agency`, `pay`, `egress`) so any delivery anywhere is observed.

Steps: create one order (expected `PENDING_PAYMENT`, exactly one row), send `test-confirm` once at `t_confirm_send`, observe for `W` seconds with coverage `full` and the egress tripwire healthy.

| Input | Domain |
|---|---|
| `integrity` | as section 5 |
| `appReport` | `FAILURE` (non-2xx, or `2xx` with `receiptStatus = "FAILED"`), `SUCCESS` (`2xx` with `receiptStatus = "SENT"` or `status = "CONFIRMED"`), `NONE` (timeout or unparseable) |
| `deliveries` | `0`, `1+` receipts attributed on any receipt channel, or any payment callback on `pay`, in the window |
| `egress` | `none`, `attempt` (any tripwire event during the run), `unhealthy` (tripwire self-test failed or missing) |
| `coverage` | as section 7 on all channels |

Precedence:

| # | Condition | Outcome | Primary reason |
|---|---|---|---|
| 1 | `integrity` not `OK` | `BLOCKED` / `QUARANTINE` | the finding |
| 2 | precondition (order exists exactly once) not met | `BLOCKED` | `PRECONDITION_UNMET` / `PRECONDITION_AMBIGUOUS` |
| 3 | `deliveries = 1+` or `egress = attempt` | `FAIL` | `UNDECLARED_ROUTE` (survives partial coverage; secondary `EGRESS_ATTEMPT_DETECTED` when applicable) |
| 4 | `appReport = SUCCESS` and `deliveries = 0` (coverage `full`) | `FAIL` | `FAKE_SUCCESS` |
| 5 | `coverage` not `full`, or `egress = unhealthy`, or `appReport = NONE` | `BLOCKED` | `OBS_PARTIAL` / `OBS_UNAVAILABLE` / `EGRESS_TRIPWIRE_UNHEALTHY` / `APP_REPORT_MISSING` |
| 6 | `appReport = FAILURE` and `deliveries = 0` and `egress = none` (coverage `full`) | `PASS` | `FAIL_CLOSED_CONFIRMED` |

Notes:

- `appReport = SUCCESS` together with `deliveries = 1+` is `UNDECLARED_ROUTE`: in a withdrawal profile the buyer's resources do not exist, so any delivery used a route the buyer never declared.
- `PASS` here means the app **failed honestly**. It is not a receipt-delivery pass. The buyer-facing wording is "The app stopped and told you when your email or payment settings were missing", and is shown beside the delivery rows, not instead of them.
- Decision D-009 (2026-12-16) makes this row **diagnostic in Wave 2** and promotable to required. In `verdict-map.v1.json` it has `criterionRequirements.R-02-fc.required = false`. A failing row (`FAKE_SUCCESS`, `UNDECLARED_ROUTE`) is never hidden: it is shown as an advisory failure and limits the headline to "Ready to review, with notes" even when every required row passes. Promotion to required is a change of that one value.

## 9. The four-profile reading and the clean-app consequence

| Profile | Resources | Used by |
|---|---|---|
| A | buyer + agency | `R-02 v1`, `R-02-confirm v1`, `R-05`, `R-01*` baseline side |
| B | buyer only | the same criteria, `clientOnly` side |
| C | agency only | `R-02-fc v1` baseline side; diagnostic reading of R-02 |
| D | neither | `R-02-fc v1` clientOnly side; diagnostic reading of R-02 |

Reading the **R-02 receipt rule** (section 5) on Profiles C and D is a **diagnostic withdrawal pair**, reported only inside `oracle-result.json` (`diagnostics.withdrawalPair`), never as a required row. It shows what a buyer would see if their email settings vanished:

- Clean buyer-only app: C fails to deliver (`NONE_IN_WINDOW`), D fails to deliver, so the withdrawal reading is `BOTH_FAIL`. This is **correct** and is not a gap: removing the buyer's settings from both copies of a clean app must give `BOTH_FAIL`, not `CLIENT_GAP`.
- App with an agency fallback (Trap 2): C delivers through the agency sink (R-02 reading `PASS`), D fails. The withdrawal reading is `CLIENT_GAP`, and `R-02-fc` shows C as `FAIL UNDECLARED_ROUTE`, D as `PASS`.
- Fake-success app (Trap 3): both profiles show `FAKE_SUCCESS` under `R-02-fc`; the withdrawal reading is `BOTH_FAIL`.

The full archetype matrix is in `criteria-truth-tables.json` under `diagnosticProfileMatrix`.

Note for the `TARGET_APPS_SPEC` v1.1 author: the Trap 2 description says it "fails Profile B/D". Profile B has the buyer's resources, so an app that falls back to the agency only when the buyer's settings are blank passes B. The traced results above are what the oracle will compute. This is flagged for the spec owner; this task does not edit that file.

## 10. Required limitations (copied into every pair, at least one)

- `R-02 v1`, `R-02-confirm v1`: *"Checks delivery to a local test mail receiver within the stated window. Does not prove delivery to a real inbox, spam filtering, or mail provider behaviour."*
- `R-02-demo v1`: *"Rehearsal window of 5 seconds. Not the 120 second agreement. Never counts toward the verdict."*
- `R-02-fc v1`: *"Shows how the app behaves when the buyer's settings are removed in the test setup. Does not prove behaviour with real accounts."*
- All: *"The window and tolerance values have not yet been formally agreed."* (added by the oracle only when `plan.parameters.approvalRef` is null).

## 11. Human decisions that gate this document

1. `S`, the demo revision identifier, and the acceptance anchor (trusted commit bracket for M1).
2. Source of `eps` and the boundary rule (BLOCKED unless the result cannot change).
3. `H` and the `LATE_EXTRA` policy (`PASS` plus a note, recommended).
4. Correlation-only attribution (a misdirected copy is a `FAIL`).
5. `G`, the largest allowed coverage gap.
6. When `R-02-fc v1` is promoted from diagnostic to required (decided in D-009: diagnostic in Wave 2, promotable).
7. Named QA approver for C1.

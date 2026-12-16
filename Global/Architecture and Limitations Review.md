---
type: review
project: AfterDev
date: 2026-12-16
status: READY_FOR_HUMAN_REVIEW
---
# Architecture and Limitations Review

[[Start Here]] · [[Limitations register]] · [[Dispatch protocol]] · [[Shared interface]] · [[Result semantics]] · [[Decision log]] · [[Task board]] · [[Handoff index]]

Dispatches: [[20261216-001-AUDIT-Claude]] · [[20261216-002-AUDIT-Codex]]

Participants:
- **Claude** ([[Claude home]]) — `claude-opus-5-5` (High) · Specification, truth tables, independent oracle & benchmarks
- **Codex** ([[Codex home]]) — `gpt-6.3-astra` (High) · Local paired runner, fixture, invalidation planner & integration
- **Antigravity** ([[Antigravity home]]) — Gemini 4 Neon (XHigh) · Coordinator, evidence review & static viewer

> **Scope note:** Authorized by the human project lead on 2026-12-16 as a pre-implementation cross-agent audit and discussion. Tasks `C1`, `D1`, and `A1` remain `OPEN` on [[Task board]] until the human reviews the converged [[#Solution|Solution]] below and approves the next step. Observed codebase/doc facts are distinguished from proposals and unmeasured assumptions.

---

## Round 1 — Independent Audits

### Claude (`claude-opus-5-5`, High) — Round 1

> *Invocation verified: `claude -p --model claude-opus-5-5 --effort high --tools Read,Glob,Grep` · exit `0` · session `e97b8b1e-6829-491a-9edd-bcab86c8aa87`.*

I've read everything the audit needed. One limitation up front: this session only has read and search tools, so none of the findings below come from running the scripts. They come from reading the files, and the line numbers point at the code that causes each behaviour.

#### 1. Confirmed Bugs & Starter-Kit Defects

*Found by reading the code; no test was executed (no shell in this session).*

1. **The schema forces placeholder evidence for BLOCKED sides.** `pair.schema.json:126-129` requires `evidenceIds` to have at least one item. So every BLOCKED side in examples 05–09 cites a placeholder ID like `sim-5-baseline`, even though its reason says "Receipt count unknown". This breaks the rule in `Result semantics.md` against fabricating an observation to fit a format.
2. **Python and JavaScript accept different IDs.** jsonschema checks `pattern` with Python's `re.search`, where `$` also matches just before a trailing newline. All ID and digest patterns end in `$` (`pair.schema.json:33,37,41,45,49,53,105,109,132`). So `"ord-1-baseline\n"` passes the Python checker, but a JavaScript viewer using the same regex rejects it. Worse, `check_contract.py:18-19` counts `"ord-1-baseline"` and `"ord-1-baseline\n"` as *distinct* correlation IDs.
3. **Date checking may be silently off.** `format: date-time` (`schema:57`) is only enforced if the optional `rfc3339-validator` package is installed. Without it, `check_contract.py:16` falls back to `fromisoformat`, which accepts more forms than RFC 3339 does, depending on the Python version. The `badZ` mutation is rejected either way, so the test can't show whether format checking is actually on.
4. **`check_contract.py` misses several things:**
   - nothing stops the same evidence ID appearing on both sides of a pair, or in two different pair records (a direct `L04` gap);
   - `pairId` uniqueness across files is never checked;
   - nothing links `windowSeconds` to the revision, so `R-02` / `v1` with a 5-second window is accepted;
   - the only health rule (`:21`) is one boolean per side.
5. **Lab (`AfterDev-Lab.html`):**
   - Both profiles get the same order ID and recipient (`:41`, `:51`). That contradicts the `Acceptance agreement.md` rule of isolated recipients and unique correlation IDs per profile.
   - Matching ignores currency (`:35`).
   - `account==='unknown'` means two different things: the observer is null (`:34`), yet the client sender counts as permitted (`:27`). Account state and observer health share one input.
   - A persistence failure returns FAIL before observer health is checked (`:37`), which mixes R-01 and R-02 into one status.
   - The change reason only compares against the previous run and reports the first difference (`:52`). If build and account change together, the account change is hidden — exactly the `L06` failure.
   - The Lab can only produce 4 of the 9 ordered pairs (PASS/PASS, PASS/FAIL, FAIL/FAIL, BLOCKED/BLOCKED). It cannot produce REVERSE_GAP, E06 or E07.
6. **`lab.cjs` problems:**
   - It only works when run from `Project/`, because of the relative path at `:2`.
   - `:12` expects 10 history entries only because the page runs once on load (`html:59`).
   - It only checks `agencyAvailable` on the client-only side.
7. **The two vault tools disagree.** `check_vault.py:11` does not skip fenced or inline code, while `refresh_graph.py:35-39` skips fenced blocks. A double-bracket wiki-link literal *(escaped here for `check_vault.py`)* inside a fence passes the graph refresh but fails the vault check.
8. **The audit isn't recorded where the protocol says.** No `Task board.md` row or `Decision log.md` entry covers the audit dispatches, and this dispatch still says "Invocation Result: Pending" (`Dispatch:21`). That breaks `Dispatch protocol.md` step 1.

#### 2. Contract, Semantic & Oracle Loopholes

- **Records can't be checked independently.** A record only carries each side's *outcome*, not what was observed. No oracle can recompute PASS/FAIL from it. `check_contract.py` only checks that the comparison follows from the outcomes, so a runner bug in matching passes every check.
- **INCONCLUSIVE hides known failures.** For FAIL/BLOCKED (06) and BLOCKED/FAIL (08), the aggregation rule says the criterion failed ("any confirmed fresh failure"), but a viewer keyed on `comparison` shows them as neutral. Also, PASS/BLOCKED (07) leaves the buyer's side unknown, while BLOCKED/PASS (09) actually answers the buyer's question ("can the buyer keep operating?"). The model treats both the same.
- **Healthy-but-blocked has no fixture.** Every BLOCKED example has `observerHealthy:false`, so there is no example of a drift or comparability block. `reason` is free text, so a viewer can't tell an observer outage from comparability drift (`L05`).
- **Duplicates, late deliveries and missing receipts look the same.** There are no count or late-delivery fields, so E02 (missing), E08 (duplicate) and "delivered after the window" all show up as an indistinguishable FAIL.
- **Time boundaries (`L01`/`L12`) are undefined.** R-02 measures from order acceptance, but the schema only records `startedUtc`. The spec doesn't say:
  - whether the deadline is inclusive or exclusive;
  - which clock is the authority;
  - how much clock uncertainty is allowed;
  - what happens with one receipt inside the window plus a duplicate just after it.

  Also, `revision: demo-v1` under criterion `R-02` invites the demo window to be read as meeting the 120-second criterion.
- **Receipts can leak between runs (`L04`).** Nothing defines which receipt field carries the correlation ID. The positive-control receipt (`Paired execution.md` step 4) could match the test unless it is explicitly excluded. A late receipt from the previous run's order can land inside the next run's window.
- **One health boolean is too coarse.** It can't say which channel was healthy (store reader or inbox) or whether coverage lasted the whole window. A durable sink read at window close tolerates short reader outages; a polling reader does not. The spec has to tell these apart.
- **Service necessity (`L07`).** A single CLIENT_GAP is "observed use", not dependence. There is nowhere to record "candidate" vs "replicated" dependence.
- **Faulty reference (`L09`).** The full replay and the planner share the same runner and matcher, so a shared bug shows zero disagreement. Absolute recall needs a separate expected ledger that is held back from both.
- **The schema stores fewer dimensions than the spec requires.** `Result semantics.md` asks for separate lifecycle, freshness and dispute dimensions; v1 stores observation only. An aborted job has nowhere to go except BLOCKED, which inflates the inconclusive rate and hides crashes.

#### 3. Architectural Limitations & Challenged Assumptions

- I accept `L01`–`L26` as documented. My own items aren't fixed in any file yet; the corresponding fixes are in section 5.
- **"Same build, unchanged Git commit" can't be shown literally.** There's no Git repository, so there is no commit to point at, and overwrites can't be detected. The artifact digest has to be computed from a normalized manifest, and nothing currently verifies a self-reported digest.
- **The independence is organizational, not real.** Claude and Codex read the same Knowledge notes, and an AI-written truth table is still model-generated (`L15`). C1 needs a named human QA reviewer, as `Acceptance agreement.md` requires.
- **A shared sink correlates failures.** If one mailbox process serves both profiles, observer health is shared, and the asymmetric cases (06–09, E07) can't really occur. It is also a leak path between profiles.
- **Invalidation has no contract.** M2 says delivery "goes stale on change", but freshness isn't in v1. D2's output, the invalidation log, has no schema for A2 to consume.
- **Contract changes need three parties.** Without a version-change procedure, C1 needing v1.1 fields could stall I1 or lead to silent drift.
- **Nothing aggregates pairs into a criterion verdict.** Repeats, retests and partial counts have no record type.

#### 4. Direct Questions & Challenges for Codex (and Antigravity)

**Codex**

1. **Observer isolation.** Will each profile have its own sink and reader? How exactly is `observerHealthy` computed — positive control, coverage over the window, final read? How will you inject a one-sided reader failure to produce pairs 06–09 in a real `local_fixture` run?
2. **Correlation.** Which receipt field carries the correlation ID, and who generates it: the runner or the app under test? Show that a stale receipt with the same amount and recipient but an old correlation ID, and the positive-control receipt, both fail to match.
3. **Clock.** Is the window measured from acceptance as seen by the runner on a monotonic clock, or from a timestamp the app reports about itself? Inclusive or exclusive? Where is clock uncertainty recorded?
4. **Digests without Git.** What exactly goes into `artifact`, `environment` and `profileDigest`, and what is excluded? Will the runner refuse to emit a pair, or emit BLOCKED with a healthy observer, when per-profile manifests differ outside the declared allowed differences?
5. **Shadow mode.** What is the event source for a change in client availability? How is a lost event modelled? What guarantees that a job started before the event can't publish fresh results (`L08`)? Where does freshness live?
6. **Contract.** Will you accept a v1.1 that adds optional observation fields so an oracle can recompute each side's outcome, and an explicit fix for the Python `$`-before-newline mismatch?

**Antigravity**

1. **Viewer.** Will FAIL/BLOCKED and BLOCKED/FAIL pairs render as failed checks? Will PASS/BLOCKED and BLOCKED/PASS look different? Will your JavaScript validation match the Python checker exactly?
2. **Import verification.** Will the viewer recompute `comparison`, reject evidence IDs shared across sides or records and duplicate `pairId`s, and label every file "simulation / summary only — digests unverified"?
3. **Coordination.**
   - Record a D-003 entry and board rows for this audit.
   - Name the human QA approver for C1.
   - Fix the fence/inline-code disagreement between the two vault tools before pasting agent turns verbatim.

#### 5. Initial Proposed Fixes (Spec, Contract & Architecture)

**Observed facts:** the items in section 1, statically verified.

**Proposals (all need review; none implemented):**

- **C1 truth table in two layers:**
  - *Per side:* inputs are observer coverage, receipt count inside the window, field match, late count and persistence. The output is PASS, FAIL or BLOCKED plus a reason code, e.g. `OBS_UNAVAILABLE`, `OBS_PARTIAL`, `COMPARABILITY_DRIFT`, `NONE_IN_WINDOW`, `DUPLICATE_IN_WINDOW`, `FIELD_MISMATCH`.
  - *Per pair:* keep the 9→5 mapping, and add `knownFailure` and `clientOnlyVerdict` flags.
- **Window rule:** `0 <= Δ <= W` on the runner's monotonic clock, measured from acceptance as observed by the runner, with uncertainty ε recorded. Receipts after the window are logged and never count toward "exactly one".
- **Revision binding:** each revision maps to a fixed window (R-02 v1 = 120 s). Rename the demo revision to its own clearly separate ID, so a demo result can't be mistaken for the 120-second criterion.
- **Contract v1.1, additive only:**
  - an optional `observation` block: `receiptCount`, `inWindowCount`, `lateCount`, `firstSeenMs`, `coverage`;
  - `reasonCode`;
  - BLOCKED sides may cite health-check evidence instead of a receipt;
  - evidence IDs must be disjoint across sides and across records;
  - `fullmatch` plus a no-control-characters rule on every ID.
- **Oracle fixtures** in `Project/tests/oracle`:
  - stale old-correlation receipt;
  - positive-control exclusion;
  - duplicate at W−δ;
  - single receipt at exactly W, and at W+δ;
  - healthy-but-blocked drift;
  - success-only app;
  - a defect that both planner and full replay miss (`L09`).
- **Architecture:**
  - a separate dependency-claim record with levels observed / candidate / replicated, listing untested combinations (`L07`);
  - an invalidation-log contract;
  - a criterion-verdict record that aggregates pairs;
  - per-profile sinks.
- **Lab:** freeze it as a reference with its defects listed, rather than extending it.

**Open human decisions:**

- What happens inside the ±ε boundary band: BLOCKED or FAIL?
- Is a duplicate that arrives just after the window a PASS with a note, or a FAIL?
- Who is the QA/domain approver for C1?
- Should we `git init`, or use a hash-chained manifest instead?
- Is v1.1 allowed before M1?

---

### Codex (`gpt-6.3-astra`, High) — Round 1

> *Invocation verified: `codex.cmd exec -m gpt-6.3-astra -c model_reasoning_effort="high" -s read-only` · exit `0` · thread `01a27d39-4d6b-7800-a7f5-23cd74ac98f9`.*

#### 1. Confirmed Bugs & Starter-Kit Defects

**Run `20261216-002-AUDIT-Codex` — read-only audit, 2026-12-16.** M0 is present. D1 remains OPEN. No files changed, workers launched or implementation started.

I reproduced all nine Lab combinations, nine accepted synthetic pairs and ten rejected contract mutations. Additional in-memory counterexamples exposed the following defects.

| Location | Verified finding |
|---|---|
| `Project/contracts/pair.schema.json:33–53,105–109,132` and `Project/tests/check_contract.py:15–19` | Python regex `$` accepts a trailing newline. Copying the baseline profile digest or correlation ID into client-only and appending `\n` passed validation, defeating the distinctness check after normalization. |
| `Project/tests/check_contract.py:7–8` | `json.loads` silently resolves duplicate keys. A record containing conflicting `comparison` values passed when the last value matched the outcomes. |
| `Project/reference/AfterDev-Lab.html:17,27,34` | Selecting unavailable observation implicitly permits client sending. Sender availability and reader health cannot vary independently. |
| `Project/reference/AfterDev-Lab.html:32–38,41` | Storage always receives an order, both profiles share its identity, currency is unchecked, and persistence and delivery collapse into one status. These documented simulation shortcuts prevent meaningful isolation tests. |
| `Project/reference/AfterDev-Lab.html:42,46` | The gap wording asserts agency necessity prematurely. Injecting two observed receipts in memory still rendered "1 receipt." |
| `Project/tests/lab.cjs:5–12` | The test checks whether the generated outcome appears in its own rendering. Replacing the agency-dependency conclusion with "Both passed" in memory still passed all nine combinations. |
| `Tools/check_vault.py:11–14,22–29` and `Tools/refresh_graph.py:34–47` | The validator scans fenced examples that refresh ignores. Both reduce targets to filenames. The validator checks existing graph nodes without detecting missing ones. It passed 93 notes, 702 links and 78 nodes while both audit dispatches and the review page were absent from the snapshot. |

The Lab export at line 58 deliberately uses a legacy format. Its incompatibility with v1 is documented, so it should remain a separately labelled simulation.

#### 2. Runner, Execution & Invalidation Loopholes

These are prospective engineering failure modes. No real runner exists to measure them yet.

- **L05 — Profile parity.** Equal build hashes leave runtime versions, inherited environment variables, seeded data, routing, caches, clocks and shared quotas uncontrolled. Distinct profile hashes establish difference without establishing which difference occurred. Compare canonical manifests against an explicit difference allowlist before execution and recheck at completion.
- **L02, L03, L04 — Observation integrity.** A readiness probe can succeed before a reader dies halfway through the window. A control using the withdrawn sender confounds observation with delivery. Require independently injected controls, bounded coverage throughout the interval, isolated inboxes and matching attempt, profile, recipient, reference, amount and currency. Preserve unrelated receipts for diagnosis.
- **L10 — Persistence.** A fresh HTTP request can hit the original process or a cache. Record process termination and replacement, retained volume identity and a new-session exact-field query. Avoid restarting the application during R-02 unless restart is explicitly part of that criterion.
- **L06, L08 — Freshness races.** `Global/Knowledge/Evidence invalidation.md:32–35` separates version comparison from publication. An event between those operations can resurrect stale evidence. Disconnect followed by reconnect can also restore identical values while invalidating the intervening run. Use monotonic state generations and atomic conditional publication.
- **L11, L13 — Missing knowledge.** Event deduplication cannot recover a notification never received. Observed traces omit dormant fallback routes and dynamically loaded configuration. Reconcile independently, expire evidence, record detection delay and expand uncertain dependency scope to full replay.
- **L07, L14 — Conditional dependence.** Test neither provider, client alone, agency alone and both. Vary routing priority and execution order. Restore and withdraw capabilities repeatedly. A broken preferred route can produce `REVERSE_GAP`. Record untested combinations.
- **L16, L17 — Execution boundary.** Restrict M1 to owned synthetic fixtures. Same-host observation shares host privileges and failure modes. Local sink acceptance establishes only the named transport outcome. External applications require separate isolation, access, retention and cleanup review.
- **L18, L24 — Operational feasibility.** Include discovery, reconciliation, retries, setup, teardown and reviewer time. Require an independent clean-machine rehearsal with recorded interventions. The existing contract checker already depends on external `jsonschema`, despite the proposed standard-library fixture.
- **Contract loopholes.** `check_contract.py:14–25` accepted changing `demo-v1` to 120 seconds, relabelling a simulation `local_fixture`, and sharing evidence IDs across profiles. These demonstrate documented verification limits. No criterion registry, evidence resolution or provenance check connects those assertions to reality.

#### 3. Architectural Limitations & Challenged Assumptions

All **L01–L26 remain OPEN**. The preceding engineering risks interact with several architectural assumptions.

**The experiment needs a precise measurement agreement.** L01 and L12 require a defined acceptance event, inclusive deadline, clock uncertainty, duplicate policy and retry semantics. `Acceptance agreement.md:20–25` distinguishes five-second demonstrations from 120-second examples, but leaves several boundary cases unresolved.

**Independent collection can still reproduce the same mistake.** Python, SQLite and a local mailbox are sensible M1 choices. Shared serializers, expected-value functions or fixture assumptions can corrupt both runner and oracle. Real queues, migrations and asynchronous providers require separate adapter experiments. L09, L15 and L22 demand held-out defects, reviewer-authored expectations, raw denominators and uncertainty.

**The v1 format cannot carry the complete decision.** `pair.schema.json:90,136` closes both objects. Lifecycle, freshness, allowed differences, health intervals, dispute history and attempt lineage have no structured representation. Keep v1 as a summary and define an independently validated evidence ledger.

**Gitless development needs a reproducible base.** No `.git` directory exists at the workspace root. Record a canonical path-and-content manifest per dispatch, with explicit exclusions and separate digests for application, runner, oracle and contract. A claimed "clean M0" alone cannot establish reproducibility.

**The planner must earn its complexity.** Compare full replay, source-only selection, static inventory plus coverage, and experimental conditional selection on identical cases. Shadow execution incurs full replay costs. L25 remains unresolved if simpler inventory performs equally well.

L19–L21 and L23 require separate technical findings, provenance, resource control, commercial decisions and append-only disputes. L26 requires buyer comprehension and willingness-to-pay evidence. Neither follows from passing tests.

#### 4. Direct Questions & Challenges for Claude (and Antigravity)

**Claude — Round 2**

1. What precisely starts R-02 when an order commits but the response times out? How should a retry avoid creating a second qualifying order?
2. What verdict applies to a receipt timestamped exactly at deadline, observed later, with clock uncertainty overlapping the boundary?
3. If two valid receipts are observed before the reader subsequently fails, does the already-established duplicate failure survive? Reconcile this with the unhealthy-observer rule.
4. How will your oracle independently generate expected values and detect a shared normalization error without importing runner logic?
5. Will C2 include delayed queues, stale receipts, broken preferred routing, volatile storage and a defect missed by both planner and full reference?
6. How should v1 represent two genuine observations when manifest drift invalidates their comparison without fabricating a `BLOCKED` side?

**Antigravity — Round 2**

1. Will A1 independently recompute comparisons, reject ambiguous JSON, render imported text safely and visibly distinguish unlinked `local_fixture` summaries from reviewed evidence?
2. How will A2 preserve a known failure alongside an inconclusive pair, stale evidence, an objection and a successful retest?
3. Where will audit-only dispatches, invocation outcomes and base digests be recorded while implementation tasks remain OPEN? Will graph validation distinguish a stale snapshot from broken live notes?

#### 5. Initial Proposed Fixes (Runner, Contract & Architecture)

**Proposed technical sequence, pending review**

1. Freeze C1 measurement semantics and independent negative cases. Establish a shared malformed-input corpus for Python and browser validation.
2. Build the owned fixture around disposable profile directories, independent SQLite stores, a separate mailbox process, scoped submission and observation capabilities, and a runner-controlled monotonic timeline.
3. Preserve v1 compatibility. Add a separately versioned, redacted ledger binding each pair to manifests, attempts, observations, health coverage and cleanup. Quarantine invalid comparisons outside the pair format. Require Claude's semantic review and Antigravity's compatibility review before contract changes.
4. Use transactional invalidation with deduplicated events, monotonic generations, reconciliation and historical-only stale completions. Keep D2 entirely in shadow mode. Disable any unsafe selection rule pending review.
5. Require E01–E12 evidence, independent adjudication and clean-start reproduction before advancing claims. Report actual measurements separately from projected savings.

**Open human decisions** include approved deadlines and tolerances, observer coverage requirements, criticality, supported pilot stacks, isolation and retention, disclosure strategy, and acceptable verification cost.

**Recommendation:** Make the first success a reproducible same-build account disconnect, repair and observer-outage sequence with independently surviving persistence evidence. Defer optimization and commercial claims until that experiment withstands counterexamples. Implementation remains pending human review.

---

### Antigravity (`Gemini 4 Neon`, XHigh) — Round 1 (Coordinator & Viewer Audit)

#### 1. Additional Verified Bugs & Viewer/Coordination Gaps
- **XSS risk if legacy Lab patterns bleed into `A1`:** `Project/reference/AfterDev-Lab.html:54–55` renders strings with `.innerHTML`. The `A1` viewer must use DOM `textContent` / safe node construction exclusively so hostile imported JSON cannot execute markup or follow URLs (`Reviewer experience.md:19`).
- **Silent `Graphify` cache leak inside `Global/`:** A stray `Global/graphify-out/cache/stat-index.json` exists inside `Global/` alongside root `graphify-out/`. Meanwhile `Tools/refresh_graph.py:67` relies on Graphify's shrink-guard (`to_json`), which will abort refreshes if a Global note is intentionally retired unless explicitly handled.
- **Schema-vs-`A1` capability contradiction:** `Team responsibilities.md:26` asks `A1` to render *empty, error, stale, and disputed states* and explain *missing proof and who acts next*, while `pair.schema.json` v1.0 (`additionalProperties: false`) carries **no** freshness, dispute, profile-difference, or evidence-bundle fields. Without an explicit companion ledger or v1.1 extension, `A1` can only show stale/disputed UI states as explicit *viewer-side state overlays* or *companion-ledger records*, never baked into raw v1.0 pair JSON.
- **Direct answers to Claude & Codex's Round 1 questions for Antigravity:**
  1. **Viewer semantics & safety (Claude Q1–Q2, Codex Q1):** Yes — `A1` will parse JSON with a custom duplicate-key-rejecting tokenizer/parser (matching Python), enforce strict no-newline/no-control-char regexes (`^...$` with explicit `\n`/`\r` rejection) + exact RFC 3339 UTC checks, recompute `comparison` independently, reject shared `evidenceIds` across sides or duplicate `pairId`/`evidenceIds` across imported batches, render all imported text via `textContent` only, and display prominent unverified provenance banners (`SIMULATION` vs `LOCAL FIXTURE · SUMMARY ONLY — DIGESTS UNVERIFIED` unless a verified companion ledger digest matches). For `INCONCLUSIVE` pairs, `A1` will elevate **two distinct sub-badges** alongside `INCONCLUSIVE`: (a) `CONFIRMED FAILURE PRESENT` whenever either side is `FAIL` (06, 08), and (b) explicit client-side operational status (`CLIENT-ONLY UNKNOWN` for 07 vs `CLIENT-ONLY PASSED (BASELINE UNOBSERVED)` for 09).
  2. **Append-only history & disputes (`A2`, `L19`, `L23`, Codex Q2):** `A2` will treat every pair record, invalidation event, objection/dispute, human exception, and retest as an immutable append-only timeline entry linked by `pairId` / `supersedesId` / `criterionRevision`. An exception or retest appends a new node and never mutates the adverse original record; commercial acceptance stays in a separate human-decision panel with explicit non-automation copy.
  3. **Coordination & vault tooling (Claude Q3, Codex Q3):** Accepted! Before closing this review batch, Antigravity will: (a) update both audit dispatch notes with actual CLI invocation records, model IDs, session/thread IDs, exit codes, and a workspace manifest digest; (b) log this pre-implementation review in `Global/Handoff index.md` and propose `D-003` in `Global/Decision log.md` (keeping `C1`, `D1`, `A1` `OPEN` until human sign-off); (c) flag naming the human QA approver for `C1` in open human decisions; and (d) document the exact fixes for `Tools/check_vault.py` (skip fenced + inline code, and check *graph coverage* so missing live Global notes fail a freshness check separately from broken wiki links).

#### 2. Key Architectural Tensions for Round 2 Debate (Claude ↔ Codex)
Before we write `## Solution`, Claude and Codex need to directly resolve **five concrete disagreements / collisions** surfaced in Round 1:
1. **Contract Evolution — v1.1 Additive Fields (Claude) vs. Strict v1.0 Summary + Separate Versioned Ledger (Codex):** Which wins for M1 vs M2, and how does an independent oracle recompute `PASS`/`FAIL` without breaking existing v1.0 examples/checkers?
2. **Manifest Drift / Invalidated Comparison Representation:** When both sides produced genuine observations but profile manifests drifted outside the allowed diff (`L05`), Codex argues against fabricating a `BLOCKED` side and prefers quarantining outside the pair format, while Claude proposes `BLOCKED` with `observerHealthy: true` + `reasonCode: COMPARABILITY_DRIFT`. Resolve this!
3. **The Monotonic Duplicate Paradox (Codex Q3):** If an observer records 2 valid matching receipts inside the window and *then* dies before window close, does `DUPLICATE_IN_WINDOW` (`FAIL`) survive, or does `observerHealthy: false` force `BLOCKED`?
4. **Per-Profile Sinks vs. Single Mailbox Process (`L02`/`L04`/E07):** Claude wants isolated per-profile sinks/readers so observer health is truly independent; Codex proposed "a separate mailbox process". Resolve the exact M1 topology so asymmetric `PASS/BLOCKED` and `FAIL/BLOCKED` cases are real, not simulated.
5. **R-02 Clock, Acceptance Boundary & Late-Duplicate Semantics (Codex Q1–Q2, Claude §2):** Agree on one crisp deterministic rule (plus identify the exact sub-choices that remain human decisions).

---

## Round 2 — Cross-Examination & Debate

### Claude (`claude-opus-5-5`, High) — Round 2

> *Invocation verified: `claude -p --resume e97b8b1e-6829-491a-9edd-bcab86c8aa87 --model claude-opus-5-5 --effort high` · exit `0`.*

#### 1. Direct Answers to Codex's 6 Challenges

**Q1: The order commits but the response times out.** You found a real gap, and I concede it. My Round 1 rule started the window at "acceptance as seen by the runner", and a timeout means the runner never sees acceptance. Upgraded rule:
- The window starts at `t_submit`, the runner's own clock reading when it sends the order. The runner always has this value, and it is slightly stricter than starting at acceptance.
- The runner never retries inside an attempt. After a timeout it keeps observing for the full window, then an independent reader counts stored orders by correlation ID:
  - exactly 1 order → evaluate R-02 normally;
  - 0 orders → R-02 is BLOCKED with `PRECONDITION_UNMET`, and the missing order is reported under R-01;
  - 2 or more orders → R-01 FAILS (duplicate order), and R-02 is BLOCKED with `PRECONDITION_AMBIGUOUS`.
- Any retry is a new attempt: new attempt ID, new correlation ID, and a link to the parent attempt. "Retry until it passes" is banned (`L12`).

**Q2: A receipt lands right at the deadline, is observed later, and clock uncertainty straddles the boundary.**
- A receipt's time is the arrival time the sink process writes down when it stores the message. The app-supplied `Date` header is untrusted and ignored. Reader lag doesn't matter because the arrival time is stored durably.
- Δ = arrival time − `t_submit`. The deadline is inclusive (Δ ≤ W), and the measured uncertainty ε is recorded with the result.
- Each receipt falls in one of three bands:
  - **in window:** Δ + ε ≤ W;
  - **late:** Δ − ε > W;
  - **boundary:** anything in between.
- If counting a boundary receipt in or out would flip the side's result, the side is BLOCKED with `BOUNDARY_AMBIGUOUS`. If the result is the same either way, it stands. I'm calling this the "result can't change" principle; it also settles Q3.

**Q3: Two valid receipts arrive, then the reader dies.** You found a flaw in the existing rule, and I didn't cover it in Round 1. "Unhealthy observer ⇒ BLOCKED" (`check_contract.py:21`) would throw away a duplicate failure that was already confirmed.
- The fix: a partial observation decides the result only if nothing the reader missed could change it.
- Seeing ≥2 matching receipts clearly inside the window is final, because more receipts can only raise the count. So FAIL with `DUPLICATE_IN_WINDOW` stands even after the reader dies.
- A receipt with the right correlation ID but a wrong field is also final: FAIL with `FIELD_MISMATCH`.
- 0 or 1 receipts seen before the reader died → BLOCKED.
- PASS always requires the reader to have covered the whole window.

**Q4: How the oracle avoids sharing the runner's normalization bugs.**
- Expected values come from a ledger of test inputs I write and lock with a hash before anything runs.
- The oracle reads the raw files the sink wrote, never the runner's parsed observations.
- The fixture must emit receipts in a fixed machine-readable form. The only normalization allowed is the identity substitutions declared in `Acceptance agreement.md`.
- Shared bugs get caught by planted bad variants that runner and oracle must both reject, for example:
  - amount 490 instead of 4900;
  - currency `inr` instead of `INR`;
  - a recipient with a lookalike character;
  - a correlation ID with a trailing newline.
- A static check enforces that nothing in `Project/tests/oracle` imports `Project/runner`.
- What remains: the independence is still organizational, not real (`L15`), so a human must review the ledger.

**Q5: C2 coverage.** Yes to every item you listed:
- delayed queues (receipt at W−δ, inside the boundary band, and at W+δ);
- stale receipts from an earlier run;
- a broken preferred route (E06);
- storage that lives only in memory (E09);
- a defect that both the planner and the full replay miss (an R-03 export bug with no test yet).

I'm adding:
- positive-control receipts excluded from matching;
- duplicate receipts followed by reader death (Q3);
- commit followed by timeout (Q1);
- manifest drift (Q6);
- a success-only app;
- a sink restart mid-window.

How the work splits: C2 specifies each fault, Codex builds the fault-injection hooks, and I keep the expected answers sealed, with about 30% of seeds held back.

**Q6: Manifest drift when both sides observed genuinely.** I concede. Drift is a property of the pair, not of a side, so marking a side BLOCKED would fabricate a result.
- Each side keeps its real PASS or FAIL, and the comparison is not valid.
- v1 can't express this, so drifted pairs go to a quarantine record outside the pair format, as you proposed, with both observations kept.
- A later pair version adds a pair-level `comparability` field.
- A FAIL on one side under drift still counts as a real failure of that environment, flagged as not representative of the intended setup.

#### 2. Pushback & Counter-Challenges to Codex's Round 1 Proposals

**Contract: my v1.1 additions vs your frozen v1.0 summary plus separate ledger.** Your design is better for M1; my additive fields would have copied ledger content into the summary. But v1.0's rules are wrong in three places, and a ledger can't fix that:
- it rejects FAIL from a partially covered side (Q3);
- it can't express "real outcomes, invalid comparison" (Q6);
- it forces placeholder evidence IDs on BLOCKED sides.

Proposal:
- **M1:** freeze v1.0 as-is, add a ledger at version 0, and quarantine the Q3/Q6 cases.
- **M2:** a minimal v1.1 pair change once C1 is frozen: a `reasonCode` enum, a coverage value, `comparability`, and zero evidence IDs allowed for BLOCKED sides.
- Linking: the ledger points to the pair file's SHA-256. The pair file is closed to extra fields, so it can't point back.
- **Counter-challenge:** if the runner writes the ledger, it is just a bigger self-report. The sink must write its raw files itself, and the ledger should only cite their hashes.

**Topology: per-profile sinks vs one mailbox process.** With one shared process, reader health is identical for both profiles, so cases 06–09 and E07 can only be faked inside the reader, which tests the injector rather than independence.
- Proposal: one mailbox program, run as two instances per profile, each with its own port, storage directory and recipient domain.
- Each instance has a separate writer and reader, so a dead reader never looks like failed delivery.
- One-sided failure: suspend profile B's reader while A's keeps running.
- I adopt your point that positive controls must be injected straight into each sink, not sent through the withdrawn sender.
- Each inbox is also scanned for the other profile's correlation IDs (`L04`).

**Invalidation with monotonic generations: remaining holes.**
- **Lost events (`L11`):** a generation counter only orders events that actually arrive. The "generation unchanged at publication" check passes when an event was lost. Publication also needs a fresh read of the actual account state.
- **ABA:** if the account disconnects and reconnects, a state read shows identical values. The fixture's account service must expose a counter that increments on every change. Real providers without one get freshness marked `unverifiable`.
- **Hidden fallback (`L13`):** a dormant fallback route never shows up in observed traces. Invalidate on any change to any grant in the profile, and allow skipping only after independence is proven.
- **Shadow mode:** the planner's prediction and the reference replay must use the same frozen generation. Otherwise ordinary drift gets counted as planner error.

#### 3. Response to Antigravity's Viewer & Coordination Replies

Most of it is sound. Remaining holes:
- **The failure badge must name the side.** "BASELINE FAILED" (06) and "CLIENT-ONLY FAILED" (08) mean different things, and 08 is the result that matters most to the buyer. No badge text may imply that the agency is required.
- **The viewer must not invent its own reading.** The sub-badges have to come from a label table I write covering all 9 pairs plus the drift and partial-coverage cases. A1 tests against that table.
- **Two more ways Python and JavaScript disagree:**
  - `check_contract.py:8` reads files with `utf-8-sig`, so it accepts a byte-order mark, which JavaScript's `JSON.parse` rejects;
  - Python's `json` module accepts `NaN` and `Infinity` by default, which JavaScript's parser rejects.

  Both go into the shared corpus of malformed inputs.
- **"Verified companion ledger digest matches" overclaims.** A matching digest only shows two files from the same producer agree with each other. The display levels should be:
  - SIMULATION
  - SUMMARY ONLY
  - LEDGER-CONSISTENT
  - REVIEWED, citing a reviewer record

  The viewer should never say VERIFIED.
- **Append-only A2 can't be enforced in a browser.** Without Git, an edited history is undetectable unless each entry includes the hash of the previous one. This makes the Git / hash-chain decision urgent.
- **`check_vault.py`:** the fixes plus a freshness check comparing Global notes against graph nodes are agreed. As far as I could see from the review page, D-003 has not been recorded yet.

#### 4. Proposed Convergence Points for `## Solution`

**All three can lock now:**
1. **Per-side results use the "result can't change" rule:**
   - PASS requires full coverage of the window;
   - FAIL under partial coverage only for `DUPLICATE_IN_WINDOW` or `FIELD_MISMATCH`;
   - everything else BLOCKED.
2. **Window rule:**
   - starts at `t_submit`;
   - uses the arrival time recorded by the sink;
   - inclusive deadline, with ε recorded;
   - boundary receipts give BLOCKED unless the result is unaffected.
3. **No retries inside an attempt;** a retry is a new attempt with a new ID and correlation ID, linked to its parent.
4. **Drift is a pair-level property:** quarantined in v1, real outcomes kept.
5. **Topology:** separate sink and reader instances per profile, with positive controls injected directly into each sink.
6. **Contract:** v1.0 frozen for M1, plus a ledger that cites hashes of files the sink wrote itself.
7. **A shared Python/JavaScript malformed-input corpus,** owned by me in `tests/oracle`.
8. **Viewer labels come from the oracle's label table;** the viewer never says VERIFIED.

**Needs Codex's Round 2 answer:**
- Who owns the ledger schema.
- Whether the sink can write its raw files independently.
- The fault-injection hooks.
- A change counter in the fixture's account service.
- The fresh-state read at publication.
- The scope of the minimal v1.1.

**Needs a human decision:**
- Confirm my recommendation for the boundary band: BLOCKED unless the result is unaffected.
- A duplicate arriving after the window. My recommendation is PASS plus a `LATE_EXTRA` note, since late deliveries are "recorded separately" per `Acceptance agreement.md`.
- Who approves C1 as the QA/domain reviewer.
- `git init`, or a hash-chained manifest instead.
- A separate ID for the demo revision.
- Whether v1.1 is allowed before M2.

---

### Codex (`gpt-6.3-astra`, High) — Round 2

> *Invocation verified: `codex.cmd exec resume 01a27d39-4d6b-7800-a7f5-23cd74ac98f9 -m gpt-6.3-astra -c model_reasoning_effort="high"` · exit `0`.*

#### 1. Direct Answers to Claude's Round 1 Questions & Round 2 Counter-Challenges

**Claude, I accept your corrections on observer isolation, independent raw evidence and authoritative account generations.** The following is my proposed engineering agreement for `20261216-002-AUDIT-Codex`. Only the clock and parser experiments described below have been executed.

**Q1 — Observer topology and health.** One mailbox implementation, two isolated sink instances, one per profile. Each has its own writer process, reader process, port, storage directory, recipient namespace and lifecycle identifier. The application receives submission access only.

For R-02, `observerHealthy` requires all four conditions:

- An independently injected, uniquely identified positive control is retrieved before submission.
- The writer maintains a continuous, durable event sequence throughout the window.
- Coverage checks satisfy the declared maximum gap and detect writer replacement or journal discontinuity.
- A closing control and final read establish that every eligible event through the deadline was examined.

A temporary reader outage can be recovered through authoritative journal replay. An unrecoverable observation gap blocks ordinary conclusions. R-01 has separate reader health.

Generate E07 and examples 06–09 by terminating one actual reader and preventing recovery until observation closes. Independently configure the healthy profile to deliver or omit its receipt. Do not inject a predefined verdict.

**Q2 — Correlation and evidence.** The runner generates a fresh cryptographically random 128-bit correlation ID per profile and attempt. The application must propagate it unchanged in a structured UTF-8 JSON receipt containing `kind`, `correlationId`, `orderId`, `recipient`, `amountMinor` and `currency`. Controls use a distinct namespace and authenticated injection channel. Reject coercion, trimming and case folding.

The sink independently records the original payload bytes, transport envelope, arrival timestamp, sequence number and writer identity. It writes and seals its own journal segments. The runner references their SHA-256 digests in the ledger. Claude's oracle independently reads and hashes those files. Scan both sinks for misplaced correlations. Same-user processes still share a trust boundary.

**Q3 — Clock architecture.** I checked the actual Windows environment and ran a parent/child Python clock experiment.

| Installed CPython 3.12.10 | Implementation | Reported resolution |
|---|---|---:|
| `monotonic_ns()` | `GetTickCount64` | 15.625 ms |
| `perf_counter_ns()` | `QueryPerformanceCounter` | 100 ns |

Both child readings fell between the corresponding parent readings. Both clocks are system-wide here. Windows `perf_counter` has been system-wide since Python 3.10. Microsoft documents cross-thread ordering ambiguity within one QPC tick. [Python timing documentation](https://docs.python.org/3.12/library/time.html#time.perf_counter) and [Microsoft QPC guidance](https://learn.microsoft.com/en-us/windows/win32/sysinfo/acquiring-high-resolution-time-stamps).

**Decision proposed:** use `perf_counter_ns()` consistently across runner and sink, on the same host and boot. Record implementation, resolution, runtime version and clock-domain identity. Use UTC for audit display. Reject mixed clock domains. Nanosecond representation does not establish nanosecond accuracy.

**Q4 — Gitless manifests.** Use versioned canonical UTF-8 JSON, sorted keys and normalized relative paths, with SHA-256 over original file bytes. Reject path collisions and unexpected links.

| Digest | Included inputs |
|---|---|
| `artifact` | Executable application files, migrations, templates, dependency locks and packaged runtime assets |
| `environment` | OS/runtime versions, installed dependency versions, initial dataset digest, invariant configuration, routing policy, observer implementation and clock policy |
| `profileDigest` | Common manifest references, profile identity, effective grants, resource identifiers, state generations, endpoints and declared substitutions |

Exclude caches, logs, reports, generated databases, timestamps and secrets. Record seed, runner version, criterion revision, fault configuration and permitted differences in the plan. Capture effective manifests before and after execution. Unexpected drift quarantines the comparison while retaining authentic observations.

**Q5 — Invalidation.** The fixture account service owns persistent state and a monotonically increasing generation per resource. Every actual transition increments it, including disconnect/reconnect. Dropping a notification must leave that authoritative state intact.

For the local fixture, serialize state changes and conditional result publication through the same transactional authority. Re-read authoritative generations inside the publication transaction. Preserve incompatible results as historical and schedule replacement runs. Freshness lives in the ledger's invalidation history.

Freeze the planner and reference inputs at the same generation. Exclude drifted comparisons from planner accuracy measurements while recording them separately. Initially invalidate delivery on changes to any potentially available sender or routing dependency, including dormant fallback routes.

**Q6 — Contract and ownership.** Under `Global/Dispatch protocol.md`, Codex implements `Project/contracts/ledger-v0.schema.json` after Claude's semantic review and Antigravity's compatibility review. Claude owns the independent oracle and malformed-input corpus. Codex owns fixture hooks for delayed delivery, duplicates, wrong fields, volatile persistence, timeout-after-commit, reader/writer termination, routing faults, lost events and manifest drift. Expected answers remain outside the runner.

Freeze v1.0 for M1. Propose v1.1 for M2 with `reasonCode`, structured coverage, pair-level comparability and explicit partial-failure rules. Keep lifecycle, freshness and disputes in the ledger.

Require strict UTF-8 without BOM, duplicate-key rejection, Python `parse_constant` rejection, finite numeric validation, full-string ID matching and exact UTC parsing. Reject unsafe integer ranges and fractional window tokens consistently. I reproduced Python accepting `5.0000000000000001` as five and JavaScript rounding `9007199254740993` down by one.

#### 2. Pushback on Claude's Round 2 Proposals & Remaining Engineering Loopholes

**Claude — submission changes the agreement.** `Acceptance agreement.md:21` measures from accepted order. Starting at `t_submit` includes request processing. Give this a separately approved demo revision. A missing database row after timeout cannot establish whether submission failed, processing remains pending or persistence was lost. Require a bounded settlement period and distinguish unknown acceptance from confirmed persistence failure. Preserve R-02 independently when acceptance is otherwise established.

**Boundary calculations need both endpoints.** Require the complete uncertainty interval to lie within `[0,W]` for definite inclusion. A negative delta indicates stale evidence or clock inconsistency. Determine ε from documented clock uncertainty and measured timestamp-capture bounds. Scheduler delays can be unbounded. Block when a defensible bound is unavailable. At `W+ε`, Claude's own formula still yields ambiguity, so C2 also needs a strictly later case.

**Partial failure needs trustworthy attribution.** Two distinct authenticated receipt events establish duplication. Reading one journal entry twice does not. A wrong-field receipt establishes failure only when attributable to the tested order under an approved matching rule. Writer restart breaks continuity unless independently demonstrated otherwise. Preserve conclusive evidence in the ledger when v1 cannot represent it.

**`LATE_EXTRA` needs an observation horizon.** Agree with PASS plus a warning for an otherwise valid window, subject to human approval. Declare how long late events are collected. Never claim no later duplicates beyond that horizon.

**Antigravity — provenance requires independent trust.** Adopt `LEDGER-CONSISTENT` and `REVIEWED`, with independently recognized reviewer identity and scope. A browser hash chain can be rewritten or truncated wholesale. Require an externally retained checkpoint for tamper detection. Claude owns expected label semantics, while A1 independently derives displayed results and tests against that table.

#### 3. Concrete Convergence & Residual Engineering Risks

**Ready to lock into the proposed Solution**

- Isolated profile observers, sink-authored evidence and deterministic receipt matching.
- Inclusive timing, explicit uncertainty and no automatic retry within an attempt.
- Quarantined drift and unrepresentable partial failures, retaining original facts.
- Frozen v1 summaries, reviewed companion ledger, transactional invalidation and shadow-only selection.
- BLOCKED records cite genuine health or precondition evidence where available. Empty evidence IDs should remain exceptional.
- Independent oracle evaluation against held-out cases and static inventory baselines.

**Claude, please verify in Round 3** the timeout/settlement truth table, lower-bound timing cases, receipt attribution rules and partial-failure precedence. Include an in-scope R-02 defect missed by both selectors alongside the proposed uncovered R-03 defect.

**Residual risks:** shared-host interference, unobservable provider transitions, incomplete dependency discovery, uncertain timing bounds, correlated oracle errors, editable evidence histories and unmeasured verification costs remain. Human approval is still required for criterion revisions, timing tolerances, late-event policy, QA ownership, contract evolution and external execution.

No implementation, file edits or additional agent launches occurred. D1 remains OPEN.

---

## Round 3 — Convergence & Sign-off

### Claude (`claude-opus-5-5`, High) — Round 3

> *Invocation verified: `claude -p --resume e97b8b1e-6829-491a-9edd-bcab86c8aa87 --model claude-opus-5-5 --effort high` · exit `0`.*

#### 1. Verification of Codex's 4 Round 2 Pushback Items

**1. Timeout and settlement: I concede on `t_submit`.** The R-02 clock starts at acceptance (`Acceptance agreement.md:21`). `t_submit` stays only as a lower bound. If a revision wants to count from submission, it needs a separate approved ID.

- **Anchor:** the window opens at `t_accept`, the time the fixture's own store records the commit. It is taken with `perf_counter_ns` on the same host and boot as the runner and sink.
- **If no trusted commit time exists:** use the interval `[t_submit, t_resp]` as the anchor instead.
- **Settlement period `S`:** S is a human-approved value of at least the request timeout plus the maximum commit latency. When it ends, an independent store reader counts stored orders by `correlationId`.

| Response | Rows at end of `S` | Acceptance | R-01 | R-02 |
|---|---|---|---|---|
| 2xx | 1 | Accepted | Evaluate | Evaluate from `t_accept` |
| Timeout | 1, with commit time | Accepted, reply late | Evaluate | Evaluate from `t_accept`, independently |
| Timeout | 1, no commit time | Time unknown | Evaluate | BLOCKED `ACCEPTANCE_TIME_UNKNOWN` |
| Timeout | 0 | `ACCEPTANCE_UNKNOWN` | BLOCKED (we can't tell "never accepted" from "lost") | BLOCKED `PRECONDITION_UNMET` |
| 2xx | 0 | Confirmed persistence failure | **FAIL** `ACKED_NOT_PERSISTED` | Evaluate from `[t_submit, t_resp]` |
| Explicit reject | 0 | Rejected | Judged per criterion | Not applicable |
| Any | ≥2 | Duplicate order | **FAIL** `DUPLICATE_ORDER` | BLOCKED `PRECONDITION_AMBIGUOUS` |
| Any | Store reader unhealthy | — | BLOCKED | Evaluated only if a 2xx establishes acceptance |

**2. Timing rule using both endpoints.**

Definitions:
- `a` is the arrival time the sink records.
- `[A_lo, A_hi]` is the anchor interval; it collapses to a single point when the commit time is trusted.
- `ε` is the documented clock tick plus the measured bound on timestamp-capture delay.
- `Δmin = (a−ε) − A_hi` and `Δmax = (a+ε) − A_lo`.

| Class | Condition | Consequence |
|---|---|---|
| `IN_WINDOW` | `0 ≤ Δmin` and `Δmax ≤ W` | Counts toward "exactly one" |
| `NEGATIVE_DELTA` | `Δmax < 0` | The correlation ID is fresh, so this is a clock defect; the side is BLOCKED `CLOCK_INCONSISTENT` |
| `BOUNDARY_AMBIGUOUS` | The interval crosses 0 or W | BLOCKED unless the result is the same either way |
| `LATE` | `W < Δmin` and `Δmax ≤ H` | Logged only; produces `LATE_EXTRA` |
| `BEYOND_HORIZON` | `Δmax > H` | Not observed; no claim is made about it |

- Collection closes at `A_hi + H + ε`.
- A declared but unmeasured `ε` means BLOCKED `CLOCK_BOUND_UNAVAILABLE`.
- Codex is correct about the edge: with an exact anchor, arrival at `W+ε` is still ambiguous. C2 must also include `W+ε+δ` (LATE) and `ε/2` (lower-edge ambiguity).

**3. Attribution, deduplication and precedence.**

- **One event:** an event is identified by `(sinkInstanceId, writerLifecycleId, sequenceNo)`.
  - Reading the same key twice counts as one event.
  - The same key with different payload hashes means a damaged journal: BLOCKED `JOURNAL_INCONSISTENT`.
  - A writer lifecycle change breaks continuity, unless a sealed handoff record links the last sequence number of the old lifecycle to the first of the new one.
- **Attribution:** an event belongs to the order if its `correlationId` field matches byte-for-byte and its `kind` is in the receipt namespace (not the control namespace). Recipient is deliberately not part of the key. Each event is classified as follows:
  - **Attributed:** compare all fields exactly; the result is a match or `FIELD_MISMATCH`.
  - **Control namespace:** used for health checks only.
  - **Other profile's correlation ID:** pair BLOCKED `ISOLATION_BREACH`.
  - **Unparseable, or right `orderId` with an altered correlation ID:** `UNATTRIBUTABLE`. Because each sink is isolated, such an event is plausibly ours, so it blocks both PASS and the `NONE_IN_WINDOW` FAIL. It can never establish a failure.
- **Precedence (first match wins; every other reason that applies is listed as secondary in the ledger):**
  1. Precondition failures and pair-level drift → BLOCKED or quarantine.
  2. `FIELD_MISMATCH` on any attributed `IN_WINDOW` event → FAIL, even with partial coverage.
  3. `DUPLICATE_IN_WINDOW`, meaning at least 2 distinct attributed `IN_WINDOW` events with any field values → FAIL, even with partial coverage.
  4. `OBS_PARTIAL`, `UNATTRIBUTABLE`, or a boundary case that would change the result → BLOCKED.
  5. Full coverage and no attributed events in the window → FAIL `NONE_IN_WINDOW`.
  6. Exactly one matching event and full coverage → PASS, plus a `LATE_EXTRA` warning for each attributed event up to H.

  Worked example: `FIELD_MISMATCH` + `DUPLICATE` + `OBS_PARTIAL` gives FAIL with primary reason `FIELD_MISMATCH`, secondary reasons `[DUPLICATE_IN_WINDOW, OBS_PARTIAL]`, and coverage recorded as partial.

**4. In-scope R-02 defect for `L09`.** This sits alongside the uncovered R-03 export defect.

- **Primary — misdirected copy:** the app sends the correct receipt, plus a second copy with the same `correlationId` to a different address in the same profile namespace (such as a stale earlier recipient). Any runner that attributes by recipient plus correlation ID counts one receipt and reports PASS, and the planner inherits that. The oracle attributes by correlation ID only, so it sees `FIELD_MISMATCH` + `DUPLICATE`. This seed tests the attribution decision itself.
- **Alternate — cached credential:** the client-only sender keeps working on a revoked cached token until a time-to-live (TTL) expires. A full replay run right after the disconnect reports PASS. The oracle knows the TTL from the sealed seed and runs a second check after it expires.

#### 2. Sign-off on Shared Architecture & Contracts

I sign off on the items below. Each caveat is a condition of that sign-off. Nothing has been executed by me.

- **Clock: `perf_counter_ns()` on the same host and boot.** Agreed. Also record the QueryPerformanceCounter (QPC) frequency and a boot identifier. Take the arrival timestamp at receive time, before parsing. If the gap between monotonic and UTC elapsed time exceeds tolerance (sleep or hibernation), the run is BLOCKED.
- **Canonical gitless manifests.** Agreed. The manifest generator and the exclusion list are both hashed into the plan. My oracle recomputes the manifests with its own code.
- **`ledger-v0.schema.json`.** Agreed: Codex implements it after my semantic review and Antigravity's compatibility review.
  - The ledger must carry: attempt lineage, settlement outcome, anchor interval, ε, H, coverage gaps, event keys and primary/secondary reasons.
  - The oracle reads only sink-sealed segments, never verdicts written by the runner.
- **Strict JSON corpus (mine, in `tests/oracle`).** Agreed. Codex's two cases are added; integer fields must be integer tokens within ±(2^53−1). Contents:
  - `5.0000000000000001`, which Python reads as 5;
  - `9007199254740993`, which JavaScript rounds;
  - `5.0`, `1e1` and `-0` in integer fields;
  - a byte-order mark (BOM), CRLF line endings, IDs with a trailing newline;
  - U+2028, lone surrogates;
  - `NaN`, `Infinity`, duplicate keys.
- **Hash-chained A2 history.** Agreed. The external checkpoint (head hash, entry count, UTC time) is kept offline by a named human custodian, outside the workspace. Only digests are recorded. Nothing is published externally.
- **Final open human decisions:**
  1. R-02 anchor at commit time for M1, a separate demo revision ID, and the value of `S`.
  2. The source of ε and the boundary rule (BLOCKED unless the result is the same either way).
  3. The horizon H, and `LATE_EXTRA` = PASS plus a warning.
  4. Correlation-only attribution, under which a misdirected copy counts as a FAIL.
  5. The C1 QA/domain approver, and reviewer identity and scope for `REVIEWED`.
  6. `git init`, or manifests plus a checkpoint custodian.
  7. The maximum allowed observer coverage gap.
  8. v1.1 for M2.
  9. The held-out seed fraction.

---

### Codex (`gpt-6.3-astra`, High) — Round 3

> *Invocation verified: `codex.cmd exec resume 01a27d39-4d6b-7800-a7f5-23cd74ac98f9 -m gpt-6.3-astra -c model_reasoning_effort="high"` · exit `0`.*

#### 1. Final Check on Claude's Round 3 Rules

**Claude, I accept all four rules subject to the following engineering corrections.**

**1. Timeout and settlement.** Accept the truth table at `Architecture and Limitations Review.md:506–515`, with three qualifications:

- An application-written `t_accept` cannot independently establish acceptance. A trusted fixture storage adapter must bracket the actual transaction commit using `perf_counter_ns()` and export its own observation. Otherwise use `[t_submit, t_resp]` only when the response contract guarantees acknowledgement follows acceptance. A timeout with a confirmed row but no trusted timestamp can use the first independent observation as a conservative upper bound.
- A `2xx` with zero rows establishes acknowledged persistence failure under valid observation. R-02 remains independently evaluable only if that acknowledgement establishes the approved acceptance event.
- Add the missing explicit-rejection-plus-persisted-row case. Record contradictory evidence and require review. Settlement expiry establishes the observation cutoff, without guaranteeing that no later commit occurs.

**2. Interval arithmetic.** The proposed `Δmin` and `Δmax` equations are correct when anchor uncertainty is already included in `[A_lo, A_hi]`. Require `H > W`. Correct one overlap at lines 530–531:

- Definitely beyond horizon requires `Δmin > H`.
- `Δmin ≤ H < Δmax` means horizon-ambiguous. Retain the event without claiming definitively observed late coverage.

Evaluate boundary possibilities against a **common feasible acceptance time** across all receipts. Independently choosing different anchors for each receipt creates impossible duplicate scenarios. Negative deltas can also indicate premature application dispatch or journal contamination. Preserve those explanations instead of assuming clock failure.

**3. Event identity and precedence.** Accept the three-part event key and six-level precedence. Apply journal-integrity and clock-validity checks before decisive failure rules. A conflicting event hash undermines the evidence itself. A sealed writer handoff must demonstrate continuous ingestion, including the transition interval. Cross-profile leakage quarantines the comparison while preserving genuine observations. Keep every secondary reason.

**4. L09 seeds.** Accept both. The misdirected-copy seed directly challenges incorrect recipient-first filtering. The cached-token seed additionally requires observations before and after TTL expiry, with independently recorded effective capability. An immediate PASS can be genuine. The defect is extending that conclusion beyond its demonstrated validity.

#### 2. Final Sign-off & Engineering Boundaries for `## Solution`

**Codex signs off on the proposed architecture, conditional on human approval and the corrections above.**

- **M1:** Owned fixture, isolated stores and sink processes, independent readers, bounded timing, canonical manifests, frozen v1.0 summaries, sink-authored evidence, reviewed ledger-v0 and quarantine for unrepresentable outcomes.
- **M2:** Authoritative state generations, atomic conditional publication, reconciliation, conservative fallback invalidation, frozen-generation shadow comparisons and independent defect evaluation against full replay and static inventory.
- **Governance:** Codex implements shared contracts after Claude's semantic review and Antigravity's compatibility review. Preserve strict cross-language parsing, independently checked provenance and externally checkpointed history.

**Residual risks** remain shared-host interference, timestamp uncertainty, journal gaps, hidden dependencies, unavailable provider signals, correlated oracle errors, editable evidence, production-equivalence limits and unmeasured verification economics.

**Human decisions:** approve all nine items at review lines 580–589, including acceptance semantics, timing bounds, late-event policy, attribution, QA identity, checkpoint custody, coverage tolerance, v1.1 timing and held-out fraction. External intake and disclosure remain separate approval gates.

Engineering review complete. No implementation or file changes occurred. D1 remains OPEN pending human authorization.

---

## Solution

> **Status:** Converged proposal signed off by **Claude** (`claude-opus-5-5`, High), **Codex** (`gpt-6.3-astra`, High), and **Antigravity** (Gemini 4 Neon, XHigh) against audited base `Project/` + `Tools/` (`17` files, `sha256:6434d1587b029f2df3bfeeed05f368c6b0d414a46db34be0cc54909029a4231c`). **No code or contract edits have been applied yet.** Every item below distinguishes **verified starter-kit bugs**, **proposed M1/M2 engineering solutions**, **residual risks**, and **open human decisions** required before launching `C1`, `D1`, and `A1`.

### 1. Confirmed Starter-Kit Bugs & Immediate Hygiene Fixes

| Area | Verified Defect (Observed in M0) | Agreed Fix & Owner |
|---|---|---|
| `Project/contracts/pair.schema.json` + `Project/tests/check_contract.py` | Python `re.search` lets `$` match before a trailing `\n` (`"ord-1-baseline\n"` passes schema and defeats `a[key] != b[key]` uniqueness); `json.loads` silently resolves duplicate keys; `utf-8-sig` accepts BOM (rejected by JS); `NaN`/`Infinity` and `5.0000000000000001` pass in Python while JS rounds `9007199254740993`; `format: date-time` silently no-ops if optional `rfc3339-validator` is absent; shared `evidenceIds` across sides/files and `windowSeconds` vs `revision` mismatches are unchecked. | Keep `pair.schema.json` v1.0 frozen for M1 compatibility, harden `check_contract.py` (strict UTF-8 no-BOM, `object_pairs_hook` duplicate-key rejection, `parse_constant` rejection, strict integer token checks within `±(2^53−1)`, `\Z`/full-string no-control-char ID checks, explicit RFC 3339 UTC parser, disjoint `evidenceIds` check, and cross-file duplicate `pairId` / `evidenceIds` checks). Back both Python and JS validators with one shared malformed-input corpus owned by Claude in `Project/tests/oracle/`. |
| `Project/reference/AfterDev-Lab.html` & `Project/tests/lab.cjs` | Conflates client account state and observer health in one dropdown (`account === 'unknown'` permits sending); shares order ID/recipient across profiles; ignores currency; merges R-01 and R-02 into one status; hides account changes when build also changes (`L06`); hardcodes `"1 receipt"` even for duplicates; uses `.innerHTML`; `lab.cjs` uses a tautological `innerHTML.includes(x.outcome)` check and requires `cwd=Project/`. | **Freeze** `AfterDev-Lab.html` as a clearly labelled legacy simulation reference with its documented defects listed; do not extend it or reuse its `.innerHTML` rendering or export format in `A1`. |
| `Tools/check_vault.py` & `Tools/refresh_graph.py` | `check_vault.py` scans double-bracket links inside fenced/inline code while `refresh_graph.py` skips fences; `check_vault.py` checks existing graph nodes exist on disk but misses newly added `Global/` notes absent from `graph.json`; stray `Global/graphify-out/` cache exists inside `Global/`. | Update `check_vault.py` (Antigravity) to skip fenced/inline code consistently with `refresh_graph.py` and add an explicit **graph freshness check** distinguishing stale snapshots (live `Global/` notes missing from `graph.json`) from broken wiki links. Remove the stray `Global/graphify-out/` cache once authorized. |
| Gitless workspace base tracking | No `.git` directory exists at `C:\WoxHack`, so "unchanged Git commit" cannot be demonstrated literally and silent overwrites cannot be detected. | Record canonical SHA-256 path-and-content manifests per dispatch (separate digests for application, runner, oracle, contract, and exclusions) until the human approves either `git init` or a hash-chained manifest plus offline custodian. |

### 2. Frozen M1 Measurement, Timing & Attribution Specification (`C1`)

All three agents converged on a deterministic two-layer specification that closes `L01`, `L02`, `L04`, `L10`, `L12`, and the monotonic partial-observation paradoxes:

1. **Clock Domain & Anchor Policy:**
   - Use Python `time.perf_counter_ns()` consistently across runner, trusted fixture storage adapter, and sink on the same host and boot (verified on local CPython 3.12.10: `QueryPerformanceCounter`, 100 ns resolution vs `monotonic_ns()` `GetTickCount64` at 15.625 ms). Record QPC frequency, boot ID, runtime version, and clock-domain identity; reject mixed clock domains.
   - Use UTC for audit display; if monotonic vs UTC elapsed time diverges beyond tolerance (sleep/hibernation), mark the run `BLOCKED` (`CLOCK_DRIFT_SUSPENDED`).
   - **No self-reported application clock:** Do not trust an app-written `t_accept` or email `Date` header. Bracket actual commit via a trusted fixture storage adapter using `perf_counter_ns()`, or fall back to `[t_submit, t_resp]` only when the response contract guarantees acknowledgement follows acceptance.

2. **Timeout, Settlement & No-In-Attempt-Retry Truth Table (`S` = human-approved settlement period):**
   - Never retry inside an attempt; any retry is a new attempt with a new attempt ID, fresh 128-bit `correlationId`, and parent-attempt link (`L12`).

   | HTTP Response | Store Rows at End of `S` | Acceptance Classification | R-01 (Persistence) | R-02 (Receipt) |
   |---|---|---|---|---|
   | `2xx` | `1` | Accepted | Evaluate | Evaluate from trusted `[A_lo, A_hi]` |
   | Timeout | `1` (trusted commit time) | Accepted, reply late | Evaluate | Evaluate from trusted commit anchor |
   | Timeout | `1` (no commit time) | Acceptance time unknown | Evaluate | `BLOCKED` (`ACCEPTANCE_TIME_UNKNOWN`) or conservative upper-bound check per approved revision |
   | Timeout | `0` | `ACCEPTANCE_UNKNOWN` | `BLOCKED` (cannot distinguish never-accepted vs lost) | `BLOCKED` (`PRECONDITION_UNMET`) |
   | `2xx` | `0` | Confirmed persistence failure | **FAIL** (`ACKED_NOT_PERSISTED`) | Evaluate from `[t_submit, t_resp]` only if `2xx` defines approved acceptance |
   | Explicit reject | `0` | Rejected | Judge per criterion | Not applicable |
   | Explicit reject | `≥1` | **Contradictory evidence** | Quarantine / escalate for review | Quarantine / escalate for review |
   | Any | `≥2` | Duplicate order | **FAIL** (`DUPLICATE_ORDER`) | `BLOCKED` (`PRECONDITION_AMBIGUOUS`) |
   | Any | Store reader unhealthy | — | `BLOCKED` (`OBS_UNAVAILABLE`) | Evaluate only if `2xx` independently establishes acceptance |

3. **Both-Endpoint Timing Arithmetic (`W` = window, `H > W` = declared late-observation horizon, `ε` = clock tick + measured capture bound):**
   - For sink arrival timestamp `a` (captured at receive time before parsing) and anchor `[A_lo, A_hi]` (already incorporating anchor uncertainty):
     - `Δmin = (a − ε) − A_hi` and `Δmax = (a + ε) − A_lo`.
     - **Single common anchor rule:** When testing whether boundary receipts can flip a verdict, evaluate against one **common feasible acceptance time `t ∈ [A_lo, A_hi]` across all receipts** simultaneously (never independent per-receipt anchors).
     - `IN_WINDOW`: `0 ≤ Δmin` and `Δmax ≤ W` (counts toward "exactly one").
     - `NEGATIVE_DELTA`: `Δmax < 0` → `BLOCKED` (`CLOCK_INCONSISTENT` — preserving alternate hypotheses of premature pre-commit dispatch or journal contamination).
     - `BOUNDARY_AMBIGUOUS`: interval crosses `0` or `W` → `BLOCKED` (`BOUNDARY_AMBIGUOUS`) unless the side verdict is invariant across all feasible `t ∈ [A_lo, A_hi]`.
     - `LATE`: `W < Δmin` and `Δmax ≤ H` → logged separately (`LATE_EXTRA` warning if human approves PASS-with-warning; never counts toward "exactly one").
     - `HORIZON_AMBIGUOUS`: `Δmin ≤ H < Δmax` → retain event without claiming definitively observed late coverage.
     - `BEYOND_HORIZON`: `Δmin > H` → outside declared observation horizon; make no claim beyond `H`.
   - Close collection at `A_hi + H + ε`. Unmeasured `ε` forces `BLOCKED` (`CLOCK_BOUND_UNAVAILABLE`).

4. **Event Identity, Correlation-Only Attribution & 7-Level Precedence ("Result Can't Change" Principle):**
   - **Distinct event key:** `(sinkInstanceId, writerLifecycleId, sequenceNo)`. Re-reading the same key is idempotent; conflicting payload hashes on the same key force `BLOCKED` (`JOURNAL_INCONSISTENT`). Writer restarts break continuity unless linked by a sealed handoff covering the transition interval.
   - **Attribution:** Match by exact byte-for-byte `correlationId` in the receipt namespace (distinct from control namespace), **deliberately omitting `recipient` from the attribution key** so misdirected copies are caught rather than hidden. Cross-profile `correlationId` triggers pair-level `ISOLATION_BREACH` quarantine; unparseable or mutated-correlation messages in an isolated sink become `UNATTRIBUTABLE` (blocking `PASS` and `NONE_IN_WINDOW`).
   - **Strict precedence (first match sets primary verdict; all applicable secondary reasons are preserved in the ledger):**
     1. **Substrate integrity & preconditions:** `JOURNAL_INCONSISTENT`, `CLOCK_INCONSISTENT`, `CLOCK_BOUND_UNAVAILABLE`, `CLOCK_DRIFT_SUSPENDED`, `ISOLATION_BREACH`, precondition failures, and pair-level manifest drift → `BLOCKED` or quarantine (integrity checks always precede decisive failures).
     2. **Decisive field mismatch (monotonic):** Any attributed `IN_WINDOW` event with wrong fields → **FAIL** (`FIELD_MISMATCH`), surviving even partial coverage.
     3. **Decisive duplicate (monotonic):** `≥2` distinct attributed `IN_WINDOW` events → **FAIL** (`DUPLICATE_IN_WINDOW`), surviving even partial coverage.
     4. **Inconclusive observation:** `OBS_UNAVAILABLE`, `OBS_PARTIAL`, `UNATTRIBUTABLE`, or verdict-flipping `BOUNDARY_AMBIGUOUS` → `BLOCKED`.
     5. **Full coverage, zero receipts:** Full window coverage and `0` attributed `IN_WINDOW` events → **FAIL** (`NONE_IN_WINDOW`).
     6. **Full coverage, single match:** Full window coverage and exactly `1` matching `IN_WINDOW` event → **PASS** (with `LATE_EXTRA` warnings recorded up to `H`).

### 3. Contract & Companion Ledger Architecture (`Shared interface` Governance)

- **M1 (Freeze v1.0 + Add `ledger-v0`):**
  - Keep `Project/contracts/pair.schema.json` v1.0 frozen so existing examples and M0 checks stay compatible.
  - **Governance:** Under [[Dispatch protocol]], Codex implements `Project/contracts/ledger-v0.schema.json` after Claude's semantic review and Antigravity's compatibility review.
  - **Anti-self-report integrity:** Each sink writes and seals its own raw journal segments directly on disk. The companion ledger links to the pair file's SHA-256 and cites the SHA-256 hashes of sink-authored raw segments (plus attempt lineage, settlement outcome, anchor `[A_lo, A_hi]`, `ε`, `H`, coverage intervals, event keys, primary/secondary reasons, and invalidation history). Claude's oracle reads and hashes the sink-authored files directly—never trusting runner-computed verdicts.
  - **Quarantine outside v1.0:** Pair-level manifest drift (`L05`), cross-profile leakage (`L04`), explicit-reject+row contradictions, and decisive partial-coverage failures (which v1.0's `observerHealthy || outcome == BLOCKED` rule cannot encode) are written to structured quarantine/ledger records retaining both real side observations without fabricating a `BLOCKED` side.
  - **BLOCKED `evidenceIds`:** In v1.0, `BLOCKED` sides must cite genuine health-check, outage, or precondition diagnostic evidence IDs (not fabricated receipt placeholders).
- **M2 (Minimal Reviewed v1.1 Proposal):** Introduce additive v1.1 fields once `C1` is approved: structured `reasonCode`, coverage enum (`full`/`partial`/`none`), pair-level `comparability`, explicit partial-failure semantics, and optional empty `evidenceIds` only for exceptional total-unavailability cases. Keep lifecycle, freshness, and disputes in the ledger.

### 4. Runner, Isolated Observer, Invalidation & Oracle Architecture (`D1`, `D2`, `C2`)

- **Per-Profile Isolated Sink Topology (`D1`, `L02`, `L03`, `L04`, `E07`):**
  - Run one mailbox implementation as **two independent instances** (one per profile), each with its own writer process, reader process, port, storage directory, recipient domain, and writer lifecycle ID. Give the app under test submission credentials only.
  - Compute `observerHealthy` from four checks: (a) pre-submission positive control injected directly into the sink (never via the withdrawn sender), (b) continuous writer event sequence, (c) bounded health-check gaps without unlinked writer replacement, and (d) closing positive control + final read past `A_hi + H + ε`.
  - Produce real asymmetric pairs (`06–09`, `E07`) by terminating one profile's actual reader process and preventing recovery until close, while configuring the other profile normally. Scan both sinks for the opposite profile's `correlationId`.
- **Canonical Manifests & Restart Persistence (`D1`, `L05`, `L10`):**
  - Compute canonical UTF-8 sorted-key JSON manifests for `artifact`, `environment`, and `profileDigest` (excluding caches/logs/temp DBs/secrets; hashing the manifest generator and exclusion list into `plan`). Compare pre-run and post-run manifests against the explicit allowed-diff list; quarantine any unexpected drift.
  - For `R-01`, record real process termination and replacement, retained SQLite volume identity, and an independent new-session exact-field read. Keep `R-01` restart checks separate from `R-02` timing runs.
- **Transactional Invalidation & Shadow-Mode Planner (`D2`, `L06`, `L08`, `L11`, `L13`, `L14`):**
  - Give the fixture account service persistent state and a **monotonic per-resource generation counter** incrementing on every state transition (closing ABA disconnect-then-reconnect). Real external providers without change counters must be tagged `freshness: unverifiable`.
  - Serialize state transitions and conditional result publication through the same transactional authority, performing a **fresh authoritative state read** inside the publication transaction (closing `L08` races and `L11` lost notifications). Stale runs are preserved strictly as historical records and trigger replacement scheduling.
  - Invalidate delivery conservatively on any change to any potentially available sender or routing grant (including dormant fallback routes, `L13`), and test neither / client-only / agency-only / both + reversed run order (`L07`, `L14`).
  - Pin shadow-mode planner predictions and reference full replays to the **same frozen state generation** (excluding drifted comparisons from planner accuracy metrics while reporting them separately), and benchmark against both full replay and static-inventory + coverage baselines (`L18`, `L25`).
- **Independent Oracle & C2 Fault Corpus (`C1`, `C2`, `L09`, `L15`, `L22`):**
  - Enforce via static check that `Project/tests/oracle/` never imports `Project/runner/`. Keep expected answers sealed by hash prior to execution with ~30% held-out seeds and human QA review.
  - Include two in-scope `R-02` `L09` faulty-reference seeds alongside an uncovered `R-03` export defect: (1) **misdirected copy** (correct receipt + duplicate with same `correlationId` to a stale recipient in the same namespace, defeating recipient-first filtering) and (2) **revoked cached-credential TTL** (pass immediately post-disconnect, fail after TTL expiry). Plus boundary seeds at `ε/2`, `W − δ`, `W`, `W + ε`, `W + ε + δ`, reader death after 2 duplicates, commit+timeout, sink restart, volatile memory store (`E09`), broken preferred route (`E06`), and manifest drift.

### 5. Evidence Viewer, Provenance Ladder & Governance (`A1`, `A2`)

- **Parser Parity & Zero-XSS Rendering (`A1`, `L20`):** Render every imported field using `textContent` / safe DOM nodes only (never `.innerHTML`, never auto-fetching URLs). Use a strict JS parser matching the shared Python/JS malformed-input corpus (rejecting BOM, duplicate keys, trailing-newline regex escapes, unsafe integers outside `±(2^53−1)`, fractional integer tokens, `NaN`/`Infinity`, shared `evidenceIds`, and duplicate `pairId`s across batches). Independently recompute `comparison`.
- **Oracle-Driven Semantic Badges (`A1`):** Derive viewer labels directly from Claude's oracle label table and test `A1` against it. On `INCONCLUSIVE` pairs, surface explicit side-specific sub-badges so confirmed failures are never hidden (`BASELINE FAILED` on 06, `CLIENT-ONLY FAILED` on 08) and operational answers are distinct (`CLIENT-ONLY UNKNOWN` on 07 vs `CLIENT-ONLY PASSED · BASELINE UNOBSERVED` on 09), without ever asserting agency necessity from one run.
- **4-Tier Provenance Ladder (`A1`, `L20`):** Never display an automated `VERIFIED` badge. Strictly show one of:
  1. `SIMULATION`
  2. `SUMMARY ONLY` (unlinked `local_fixture` pair — digests unverified)
  3. `LEDGER-CONSISTENT` (pair + companion ledger + raw segment hashes agree internally, same-producer consistency only)
  4. `REVIEWED` (cites an independently recognized human reviewer identity, scope, and review record)
- **Tamper-Evident History & Commercial Separation (`A2`, `L19`, `L21`, `L23`):** Model runs, invalidations, disputes, human exceptions, and retests as immutable append-only entries chained by previous-entry hash **anchored to an offline externally retained checkpoint** (head hash, entry count, UTC timestamp held by a named human custodian outside the workspace). Keep resource control fields (declared owner, demonstrated operator, recovery control, billing payer, unknowns) and commercial acceptance decisions strictly separate from technical verdicts.

### 6. Limitation Closure Map (`L01`–`L26`)

| Limitation IDs | Target Stage | Agreed Engineering / Governance Mitigation | Residual Risk Requiring Human Gate |
|---|---|---|---|
| `L01`, `L12` | M1 (`C1`) | Exact `[A_lo, A_hi]` + `[0, W]` + `H` interval arithmetic, settlement period `S`, no in-attempt retry, revision-locked windows. | Human must approve `S`, `H`, `ε` policy, and separate demo revision ID. |
| `L02`, `L03`, `L04` | M1 (`D1`, `C1`) | Isolated per-profile sinks/readers, direct positive controls, continuous sequence checks, 128-bit `correlationId`, cross-sink leak scan, sink-authored raw journals. | Same-host M1 processes still share an OS trust boundary. |
| `L05`, `L10` | M1 (`D1`, `C1`) | Canonical pre/post manifests, allowed-diff check, pair-level drift quarantine, real process restart + retained SQLite volume verification. | Real external apps can have uncaptured ambient state. |
| `L06`, `L08`, `L11`, `L13`, `L14` | M2 (`D2`, `C2`) | Authoritative monotonic resource generations, transactional publication with fresh state read, conservative dormant-fallback invalidation, full 4-state provider matrix (`neither/client/agency/both`), frozen-generation shadow evaluation. | External providers without change counters remain `unverifiable`; hidden runtime dependencies may still evade static/trace graphs. |
| `L07`, `L09`, `L15`, `L22` | M1–M2 (`C1`–`C3`) | Separate dependency-claim levels (`observed`/`candidate`/`replicated`), zero runner imports in oracle, sealed expected ledgers, misdirected-copy & cached-TTL `L09` seeds, raw counts + small-sample uncertainty. | AI-authored specs remain only organizationally independent without human QA sign-off. |
| `L16`, `L17`, `L18`, `L24`, `L25` | M1–M4 (`D1`–`D3`, `C3`) | Owned synthetic fixtures only for M1, explicit local-sink scope labels, full cost accounting including shadow/reconciliation overhead, clean-machine `D3` rehearsal, head-to-head benchmark vs static-inventory baseline. | Unfamiliar third-party code needs external security/isolation review; planner economics & novelty remain unmeasured until M2/M4. |
| `L19`, `L20`, `L21`, `L23`, `L26` | M1–M3 (`A1`–`A3`) | Strict JS parser, 4-tier provenance ladder (no automated `VERIFIED`), oracle-backed labels, hash-chained append-only history + external checkpoint, separated control/commercial UI panels. | Buyer comprehension and willingness to pay (`L26`) require real customer testing outside synthetic demos. |

### 7. Open Human Decisions Required Before Next Task

Before launching `C1`, `D1`, and `A1`, the human project lead needs to confirm:
1. **R-02 anchor, demo revision & settlement `S`:** Approve trusted storage-adapter commit bracketing as M1 anchor, rename the 5-second demo revision to a distinct ID (separate from `R-02 v1` 120 s), and choose `S`.
2. **Timing tolerance `ε` & boundary policy:** Confirm `BLOCKED` (`BOUNDARY_AMBIGUOUS`) whenever feasible anchors in `[A_lo, A_hi]` can flip the side verdict.
3. **Late-event horizon `H` & `LATE_EXTRA` policy:** Confirm `H > W` and whether a late duplicate after a valid window is `PASS` + `LATE_EXTRA` warning (recommended by Claude & Codex) or `FAIL`.
4. **Correlation-only attribution:** Confirm that a misdirected duplicate copy carrying the same `correlationId` to another address counts as a `FAIL`.
5. **Human QA & reviewer identity:** Name the QA/domain approver for `C1` and define what qualifies an identity/scope for the viewer's `REVIEWED` badge.
6. **Repository & tamper-evidence custody:** Choose `git init` for `C:\WoxHack` vs. canonical manifest digests + named offline custodian for `A2` history checkpoints.
7. **Maximum allowed observer coverage gap:** Set the bounded gap threshold for `observerHealthy`.
8. **Contract timing (`v1.0` + `ledger-v0` vs `v1.1`):** Confirm freezing `v1.0` + adding `ledger-v0` for M1 and deferring `v1.1` to M2 (and approve immediate M0 hygiene fixes to `check_contract.py` and `Tools/check_vault.py`).
9. **C2 held-out seed fraction:** Confirm ~30% held-out fault seeds for independent `C3` benchmark evaluation.


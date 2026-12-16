---
type: plan
project: AfterDev
date: 2026-12-16
status: READY_FOR_HUMAN_REVIEW
---
# Implementation Architecture and Build Plan

[[Start Here]] · [[Architecture and Limitations Review]] · [[Codex Web Design]] · [[Target App Handover Spec]] · [[Task board]] · [[Handoff index]] · [[Decision log]] · [[Human decisions]]

[[20261216-007-PLAN-Claude]] · [[20261216-008-PLAN-Codex]] · [[Claude home]] · [[Codex home]] · [[Antigravity home]]

> **Status:** Converged Phase 2 architecture and build plan ready for human review. **No implementation code has been written** and tasks `C1`–`G1` remain `OPEN` on [[Task board]].
> **Evidence boundary:** The M0 contract check (`python -B Project/tests/check_contract.py`: `9` simulated pairs accepted, `10` invalid variants rejected) and the static monochrome frontend (`Project/viewer/codex-design/`) are **measured/observed**. Every backend, runner, observer, sandbox, oracle, and benchmark behavior described below is a **proposal** until built and verified.

---

## 1. Executive Summary

AfterDev's monochrome obsidian frontend (`Project/viewer/codex-design/`, documented in [[Codex Web Design]]) is complete as a visual and UX prototype. This plan specifies how **Claude**, **Codex**, **Antigravity**, and the **4 human teammates** will turn that static frontend into a real, local-first, evidence-driven handover verification engine—without breaking the frontend design or weakening the independent-evidence invariants established in [[Architecture and Limitations Review]].

**Cross-agent planning provenance (strictly read-only, 2 rounds, all exits `0`):**
- **[[Claude home|Claude]]** (`claude-opus-5-5`, `--effort medium`, dispatch [[20261216-007-PLAN-Claude]], session `453da684-5be0-4786-826c-9c2cb25faf0b`)
- **[[Codex home|Codex]]** (`gpt-6.3-astra`, `model_reasoning_effort="medium"`, dispatch [[20261216-008-PLAN-Codex]], thread `01a27ffb-ae07-7712-ae5f-8c0b1a78e989`)
- **[[Antigravity home|Antigravity]]** (Coordinator, Gemini 4 Neon High)

**Core architectural invariant:**
> Application output, runner observation, independent oracle evaluation, and buyer verdict presentation remain strictly separated. The backend **refuses to publish any buyer verdict** unless Claude's standalone oracle evaluates the sealed raw observer segments and produces a verified `inputDigest` match through a trusted execution path.

---

## 2. Frontend-to-Backend Gap Audit (What Is Currently Simulated)

Both Claude and Codex inspected `Project/viewer/codex-design/` (`index.html`, `check.html`, `codex-startup.js`, `01`–`06`), `Project/viewer/design/app.js`, and the live screenshots in `Global/Design Assets/monochrome/`.

| Frontend Surface | Current Simulated Behavior | Live Backend / Viewer Replacement |
|---|---|---|
| Landing page (`index.html`) | Visual animations, 3D cards, 4 Google Flow videos, navigation | **Preserve unchanged** (keep `?demo=1` clearly labeled) |
| Buyer intake (`check.html:29-45`, `codex-startup.js:315-330`) | Generates an unregistered random 128-bit browser fragment; discards UPI ID and email | `POST /api/v1/checks` creates server-side check, scoped buyer + developer tokens, and expiring handover capability |
| Developer screen (`#developer`, `codex-startup.js:343+`) | Static checklist accepted for any syntactically valid hex fragment | `POST /api/v1/handovers/exchange` + `GET/PUT /api/v1/handovers/{id}` with pre-registered sources, pinned commits/tags, and approved recipes |
| Live progress (`#progress`, `codex-startup.js:302-313`) | Fixed `setTimeout` timers (~2.2s) that **flash `#passed` ticks before any verdict exists** *(honesty bug)* | `GET /api/v1/runs/{id}/events` (SSE + `Last-Event-ID` + polling fallback) with **neutral states only**: `pending`, `running`, `done`, `could_not_finish` until oracle finishes |
| Plain-English verdict (`codex-startup.js:205-238`) | 3 hardcoded preview objects + manual verdict switcher tabs + canned developer message | `GET /api/v1/runs/{id}/result` derived from `oracle-result.json` + Claude's `verdict-map.v1.json`; remove switcher tabs in `live` mode |
| Technical report (`01`–`06`, `design/app.js`) | `mkPair()`, `fakeHex()`, `techFor()`, `sessionStorage` imports; `describe(pair)` uses **receipt-only copy even for R-01/R-05** *(integration defect)* | Shared live data provider (`demo \| import \| live`) linked via `?run=<runId>`, raw v1.0 pair bytes + ledger + segments, per-criterion copy from `Project/spec/viewer-labels.json` |
| History & decisions (`06-history-inventory.html`) | Synthetic timeline and locally generated chain | `GET /api/v1/checks/{id}/history` (append-only SHA-256 hash chain) + `POST /api/v1/checks/{id}/decisions` (human-only record, zero outbound/payment calls) |

**Critical UI guardrails:**
- **No silent demo fallback:** A network or API error in `live` mode must show an explicit error/unavailable state and never fall back to simulated demo data.
- **Same-device M1 scope:** The `http://127.0.0.1:8787/check.html#handover=...` link is explicitly labeled as a **same-device local demonstration** for M1. Cross-device remote HTTPS handover requires a separate, reviewed deployment phase.
- **Keep existing viewer safety intact:** Preserve `strictParse`, `validatePair`, `deriveComparison`, `classify`, quarantine display, zero `innerHTML`/unsafe sinks, zero emojis, and zero automated `VERIFIED` / `Safe to pay` wording.

---

## 3. Critical Pre-Build Contract Bugs Caught (Fix in Wave 1 Before Coding)

Both AIs independently uncovered concrete defects in `TARGET_APPS_SPEC.md` and dispatch references that would have broken M1/M2 if left unfixed:

| # | Defect Found | Impact | Agreed Resolution (`TARGET_APPS_SPEC` v1.1 + Wave 1) |
|---|---|---|---|
| 1 | **Port collision (`TARGET_APPS_SPEC.md:32,36`)** | Copy A assigns `:7101` to BOTH SMTP and `PAYMENT_SINK_URL` HTTP | Dynamic port allocation injected via env vars. Dev defaults: App HTTP `:4101/:4102`, Buyer SMTP `:7101/:7102`, Agency SMTP `:7111` (Copy A only), Payment callback HTTP `:7201/:7202`. |
| 2 | **Invisible agency email route** | Copy A points both `AGENCY_SMTP_*` and `CLIENT_SMTP_*` to `:7101` | Dedicated Agency SMTP sink (`:7111`) on Copy A so the sink itself records which channel received each message (evidence for `L07`). |
| 3 | **Schema path drift** | Earlier briefs cited `Project/reference/pair.schema.json` (does not exist) | Always reference `Project/contracts/pair.schema.json` (v1.0, SHA-256 `d7877848072fb52a187ae7d2bae7a5bfa5dae9df729fa0eddd5cae75cb3bb02e`). |
| 4 | **Conflated order & payment confirmation** | `POST /api/orders` returns `CONFIRMED` immediately; no defined trigger for receipts or callbacks | `POST /api/orders` returns `PENDING_PAYMENT`; add test-only `POST /api/checkout/:correlationId/test-confirm` called only by the runner. Use an explicitly approved confirmation-anchored R-02 revision without silently altering acceptance-based `R-02 v1`. |
| 5 | **Untrusted app-authored callback fields** | Callback JSON includes app-reported `channel: "client"\|"agency"` and uses `SETTLEMENT_*` wording | Oracle **ignores `channel`** and judges payee solely from raw bytes (`pa=` and `payeeVpa`). Rename `SETTLEMENT_*` codes to **`CALLBACK_*`** because local callbacks cannot prove real bank settlement. |
| 6 | **Hardcoded spec VPA loophole** | Apps can hardcode `buyer-store@testupi` and pass naive tests | Automated runs generate **random per-run synthetic VPAs** (e.g., `buyer-7f3a@testupi`, `agency-91c2@testupi`) and synthetic recipients. Real buyer UPI IDs are never injected into test runs. |
| 7 | **Blind-test leakage (`TRAP_MODE` & repo location)** | Setting `TRAP_MODE` env leaks app identity; placing App 1/App 2 inside `C:\WoxHack` lets agents read source | Blind tests use **Git tags only** (runner never sets `TRAP_MODE`). App 1 and App 2 live in **separate private repositories** outside `C:\WoxHack`. |
| 8 | **Clean-app withdrawal expectation bug (`TARGET_APPS_SPEC:94`)** | Expected clean App 2 to return `CLIENT_GAP` when buyer credentials are removed | Removing buyer credentials from both copies of a clean buyer-only app correctly produces **`BOTH_FAIL`**, not `CLIENT_GAP`. Trap 2 (agency fallback) is surfaced via diagnostic profiles **C (agency only)** and **D (neither)** + new fail-closed revision **`R-02-fc v1`**. |
| 9 | **Missing `R-05` & duplicate-row lookup** | `Acceptance agreement.md` stops at `R-04`; `GET /api/orders/:correlationId` hides duplicate rows | Define `R-05 v1` (`05a` / `05b` / `05c`) in C1; add `GET /api/orders?correlationId=` array support in `TARGET_APPS_SPEC` v1.1; split `R-01 v1` (trusted DB read) from `R-01-restart v1` (behavioural container-recreate). |
| 10 | **Windows 11 Home isolation boundary** | Windows 11 Home lacks Windows Sandbox and Hyper-V Manager; `npm install` postinstall scripts can access host files | Owned fixture runs in supervised local processes with Windows Job Objects (Wave 2). External storefronts (Friends 2 & 3) run in **WSL2 + Docker containers** with default-deny egress and a **single WSL2 Linux monotonic clock domain** (Wave 3). |

---

## 4. Converged System Architecture

### 4.1 End-to-End Topology

```text
Buyer Browser (check.html / 01–06)          Developer Browser (#handover=...)
               │                                            │
               └─────────────────────┬──────────────────────┘
                                     ▼
        ┌─── Local AfterDev API (Windows, 127.0.0.1:8787, FastAPI) ───┐
        │ Static viewer + /api/v1/* · SQLite transactional job store   │
        │ Append-only SHA-256 history chain · Mandatory inputDigest    │
        │ publication gate · Deterministic verdict-map.v1.json applier │
        └──────────────────┬───────────────────────────▲───────────────┘
                   enqueue │                           │ verified oracle-result.json
                           ▼                           │
        ┌─── Execution Worker (Windows in Wave 2; WSL2 in Wave 3) ────┐
        │ Build artifact ONCE → immutable digest → sealed plan.json    │
        │ Profiles A (buyer+agency), B (buyer-only) [+ C, D diagnostic]│
        │ Single monotonic clock domain · Random synthetic VPAs/ports  │
        └─────────┬────────────────────────────────────────┬───────────┘
                  │ isolated network (default-deny egress) │
           ┌──────▼──────┐                          ┌──────▼──────┐
           │ Copy A App  │                          │ Copy B App  │
           │ (DATA_DIR A)│                          │ (DATA_DIR B)│
           └──┬───┬───┬──┘                          └──┬───┬───┬──┘
              │   │   └─ Egress tripwire (DNS/connect) │   │   └─ Egress tripwire
              │   └─ Recording HTTP proxy (raw bytes)  │   └─ Recording HTTP proxy
              └─ Buyer SMTP (:7101) / Agency (:7111)   └─ Buyer SMTP (:7102)
                 Pay Callback HTTP (:7201)                Pay Callback HTTP (:7202)
                                     │
                     Sealed raw journals (.jsonl + .seal)
                                     ▼
        ┌─── Independent Oracle (Claude: python -I Project/tests/oracle/evaluate.py) ───┐
        │ Zero imports from Project/runner/ · Independent HTTP/UPI/SMTP/DB parsers       │
        │ Outputs runs/<runId>/oracle/{oracle-result.json, pair-<criterion>.json}        │
        └────────────────────────────────────────────────────────────────────────────────┘
```

### 4.2 Technology Stack (Local-First, Zero Paid Dependencies)

| Layer | Technology |
|---|---|
| Frontend | Existing HTML, CSS, vanilla JS (`Project/viewer/codex-design/` + `01`–`06`) |
| Backend API & Server | Python 3.12 + FastAPI + Pydantic + Uvicorn bound strictly to `127.0.0.1:8787` |
| Job Store & History | SQLite with transactional writes, worker leases/heartbeats, append-only SHA-256 chain |
| Observers | Independent `aiosmtpd` SMTP sinks, dedicated HTTP payment callback listener, HTTPX recording proxy, egress tripwire, read-only SQLite reader |
| Rendered QR Verification | Playwright (pinned browser, fixed viewport) + local QR decoder (Wave 3) |
| Isolation & Clock | Wave 2 (owned fixture): Windows Job Objects + `perf_counter_ns()`. Wave 3 (storefronts): WSL2 + Docker containers + single WSL2 Linux monotonic clock domain (never subtract Windows vs. Linux timestamps). |

### 4.3 Locked HTTP API Contract (`/api/v1/` on `http://127.0.0.1:8787`)

Coordinator lock: Use **`/api/v1/checks`** as the canonical resource path (aligning `check.html` with Codex's Round 2 canonical table). Bearer tokens travel in `Authorization: Bearer` headers (never in URL query strings or paths); fragments are exchanged once via `POST` and stripped from the browser URL.

| Method | Endpoint | Purpose & Guardrail |
|---|---|---|
| `POST` | `/api/v1/checks` | Create buyer check + scoped buyer/developer tokens + expiring handover capability (synthetic test identities for M1/M2; no real financial credentials collected for display-only use) |
| `POST` | `/api/v1/handovers/exchange` | Exchange URL-fragment capability for a restricted developer session |
| `GET` | `/api/v1/handovers/{id}` | Return developer handover checklist, expected env-var names, and pre-registered recipes |
| `PUT` | `/api/v1/handovers/{id}` | Submit registered source handle/repo, pinned tag/commit, approved recipe ID, and agency resource **names only** (rejects secret-like values with `422`; rejects arbitrary shell commands; never auto-starts execution) |
| `POST` | `/api/v1/checks/{id}/runs` | Queue an approved paired execution (`Idempotency-Key` supported; browser cannot inject desired verdicts) |
| `GET` | `/api/v1/runs/{id}` | Persistent job lifecycle (`QUEUED \| RUNNING \| COMPLETED \| ABORTED \| ERRORED`) and neutral progress states (`pending \| running \| done \| could_not_finish`) |
| `GET` | `/api/v1/runs/{id}/events` | Resumable Server-Sent Events (`Last-Event-ID`) with plain polling fallback |
| `POST` | `/api/v1/runs/{id}/cancel` | Safely abort running job and terminate process trees / containers |
| `POST` | `/api/v1/runs/{id}/retest` | Create a new linked attempt with fresh 128-bit correlation IDs and resource generations |
| `GET` | `/api/v1/runs/{id}/result` | Oracle-derived buyer view model (`headline`, `rows[]` with `reasonCodes[]`, `observedUtc`, `buildDigestShort`, `criterionRevision`, `provenanceTier`, `stale`, `limitations[]`) |
| `GET` | `/api/v1/runs/{id}/pairs/{criterion}` | **Raw bytes** of the v1.0 pair JSON produced by the oracle (served as stored, never re-serialized) |
| `GET` | `/api/v1/runs/{id}/ledger` | Companion `ledger-v0` record referencing sealed segments, manifests, and diagnostic profiles |
| `GET` | `/api/v1/runs/{id}/segments/{digest}` | Authorized read of a sealed observer segment by SHA-256 digest |
| `GET` | `/api/v1/checks/{id}/history` | Append-only SHA-256 hash-chained history (`sequence`, `eventType`, `previousHash`, `entryHash`) |
| `POST` | `/api/v1/checks/{id}/decisions` | Human-only commercial decision record (`accept \| defer \| exceptions`, note) — append-only with **zero outbound or payment side effects** |

---

## 5. Locked Runner ↔ Oracle Interface & Publication Gate

### 5.1 File-Based Handoff Layout

The runner writes everything outside `oracle/`. The oracle writes **only** inside `oracle/`.

```text
runs/<runId>/
  plan.json + plan.sha256         # criteria+revisions, W/H/S, seeds, synthetic VPAs/recipients,
                                  # profiles, ports, allowed-diff list, manifest-generator digest
  clock.json                      # monotonic clock domain, freq, bootId, measured eps uncertainty
  manifests/{pre,post}-{A,B,C,D}.json
  actions.jsonl                   # runner ACTIONS only (submit, confirm, kill, recreate) — NEVER counts/verdicts
  journals/<profile>/<channel>/
    segment-NNNN.jsonl            # {"v":1,"sinkInstanceId","writerLifecycleId","seq","tArrivalNs",
                                  #  "kind","rawB64","rawSha256","envelope":{...}}
    segment-NNNN.seal             # {"segmentSha256","firstSeq","lastSeq","lifecycleId","handoffFrom"?}
                                  # written by the independent SINK
  oracle/
    oracle-result.json            # {oracleVersion, inputDigest, criteria[{...}], quarantine?}
    pair-<criterion>.json         # frozen v1.0 pair JSON, authored ONLY by the oracle
```

- **Channels:** `smtp-client | smtp-agency | pay | http-proxy | control | health | egress`.
- **Invocation:** `python -I Project/tests/oracle/evaluate.py <runDir>` via a separate trusted execution path whose output directory is inaccessible to target apps and ordinary observation-writing processes.
- **Exit codes:** `0 = ok`, `2 = quarantine`, `3 = invalid input`. Canonical byte-identical JSON across repeated invocations.

### 5.2 Mandatory Publication Gate

Before exposing any buyer result via `GET /api/v1/runs/{id}/result`, the backend **must**:
1. Independently recompute the canonical SHA-256 input digest from `plan.sha256` + authoritative segment inventory + all `.seal` files + `actions.jsonl`.
2. Verify `oracle-result.json.inputDigest` matches byte-for-byte.
3. Verify oracle version, schema validity of `pair-<criterion>.json`, and unchanged resource generations (D2 freshness check).
4. Deterministically apply Claude's `Project/spec/verdict-map.v1.json`.
5. Publish transactionally in SQLite + append to the hash chain.

**Hard rule:** If any gate check fails, publication is **blocked**. There is no runner-generated fallback verdict.

---

## 6. Versioned Criteria & 4-Headline Buyer Verdict Precedence

### 6.1 Criteria Revisions (Defined by Claude in Wave 1)

| Criterion Revision | Scope & Honest Buyer Claim |
|---|---|
| `R-01 v1` *(trusted)* | Owned fixture (or app with declared SQLite schema). Oracle reads a DB copy directly and counts exact rows (detects hidden duplicates). |
| `R-01-restart v1` *(behavioural)* | Third-party storefronts (App 1 / App 2). Requires container recreate keeping only `DATA_DIR`, verified zero surviving old processes, `DATA_DIR` content hash change, and new-session `GET /api/orders?correlationId=` array match. Labeled *"behaviour after restart, as reported by the app"*—never claimed as independent storage proof. |
| `R-02 v1` / `R-02-demo` | Customer confirmation email in independent SMTP sink (`120s` window for `R-02 v1`; separate `5s` rehearsal revision for `R-02-demo`; confirmation-anchored revision for `test-confirm` storefronts). |
| `R-02-fc v1` *(fail-closed)* | Diagnostic withdrawal check (Profile D: neither buyer nor agency resources). `PASS` = zero receipts + app reports failure; `FAIL FAKE_SUCCESS` = app claims `SENT` with empty sinks; `FAIL UNDECLARED_ROUTE` = delivery hits agency sink or egress tripwire. |
| `R-04 v1` *(human)* | Independent clean-machine setup performed and recorded by a named human operator (Friend 1). Never automated. |
| `R-05 v1` (`05a` / `05b` / `05c`) | **Payment QR destination check** (*"The payment QR points to the UPI ID you set up"* — explicitly excludes bank settlement & ownership): `05a` = proxy-captured `POST /api/orders` + `GET /qr` raw bytes (RFC 3986 single-decode, rejects duplicate `pa`, homoglyphs, amount/ref/currency mismatch); `05b` = Wave 3 Playwright screenshot + local QR decode (`QR_RENDER_MISMATCH`, or explicit *"API-declared QR only"* limitation in Wave 2); `05c` = local payment callback journal (`CALLBACK_PAYEE_MISMATCH`, `CALLBACK_MISSING`, ignoring app-authored `channel`). |

### 6.2 Buyer Verdict Precedence (`Project/spec/verdict-map.v1.json`)

Evaluated strictly in priority order; never displays `"Verified"`, `"Safe to pay"`, or `"Approved"`:

| Priority | Condition | Buyer Headline |
|---|---|---|
| **1** | Any confirmed fresh required failure (including client-only `FAIL`, human `R-04 FAIL`, or baseline-only `FAIL` with distinct explanatory copy) | **Fix these issues before paying** |
| **2** | No confirmed failure, but any required evidence is `BLOCKED`, stale, disputed, quarantined, or incomplete | **We couldn't finish checking** |
| **3** | All required technical checks passed, but manual `R-04` is pending or minor notes apply | **Ready to review, with notes** |
| **4** | All approved required checks pass, including recorded human `R-04` | **All agreed checks passed** |

Every rendered verdict must display: provenance tier (`SIMULATION → SUMMARY ONLY → LEDGER-CONSISTENT → REVIEWED`), observed UTC timestamp, short build digest, and explicit `stale` badge if the build digest or resource generation changes.

---

## 7. Exact AI & Human Responsibility Matrix (Zero Overlapping Write Roots)

| Owner | Exclusive Write Roots | Deliverables & Tasks | Strict Boundaries |
|---|---|---|---|
| **[[Claude home\|Claude]]** | `Project/spec/`<br>`Project/tests/oracle/`<br>`Project/benchmark/` | **C1:** Versioned criteria (`R-01`, `R-01-restart`, `R-02`, `R-02-demo`, `R-02-fc`, `R-04`, `R-05 a/b/c`), truth tables, `reason-codes.json`, `verdict-map.v1.json`, `viewer-labels.json`, `observation-interface.v1.md`, shared Python/JS malformed-input corpus, semantic reviews of `api-v1`, `ledger-v0`, and `TARGET_APPS_SPEC` v1.1.<br>**C2:** Standalone `evaluate.py` + independent HTTP/UPI/SMTP/SQLite/timing parsers, no-import static check, golden cases, fault catalog (~30% sealed held-out expectations).<br>**C3:** Blind-test raw-count scoring & miss analysis. | Never writes `runner/`, `fixture/`, `planner/`, `viewer/`, or Global indexes. Oracle never imports `Project/runner/`. |
| **[[Codex home\|Codex]]** | `Project/runner/`<br>`Project/fixture/`<br>`Project/planner/`<br>`Project/tests/integration/` | **D1:** FastAPI `/api/v1/*` (`runner/api/`), SQLite job store & worker (`runner/jobs/`), source intake & recipe policy (`runner/intake/`), process/container supervisor & manifests (`runner/execution/`), independent SMTP/callback/proxy/egress/storage observers (`runner/observers/`), journals/ledger/hash-chain/publication gate (`runner/evidence/`), oracle invocation adapter (`runner/integration/`), owned `Project/fixture/` with switchable fault seeds.<br>**D2:** `Project/planner/` resource generations, same-build invalidation, shadow-mode replay comparator.<br>**D3 / I1:** WSL2/Docker isolation + egress verification, Playwright `R-05b` QR decode, clean-machine runbook support, end-to-end integration tests. | Never writes `spec/`, `tests/oracle/`, `benchmark/`, or `viewer/`. No top-level `Project/backend/` or `Project/observers/`. Shared contract edits require recorded compatibility review. |
| **[[Antigravity home\|Antigravity]]** | `Project/viewer/`<br>`Project/tests/viewer/`<br>`Tools/`<br>`Global/` coordination | **A1:** Shared live data provider (`demo \| import \| live`, zero silent demo fallback), strict JSON parser parity against Claude's shared corpus, criterion-specific copy from `viewer-labels.json` (fixing `describe(pair)`), neutral `#progress` states.<br>**A2 / A3:** Wire `check.html` + `01`–`06` to `/api/v1/*` via `?run=<runId>`, developer intake form, history/decision/dispute panels, independent client-side verdict cross-check, automated viewer + XSS + CDP verification.<br>**Coordinator:** Dispatch management, compatibility reviews, `TARGET_APPS_SPEC.md` v1.1 (after human approval), Graphify refresh. | Never writes oracle or runner logic; never touches `Local/Claude/` or `Local/Codex/`. |
| **Founder** | Decisions & approvals | Approve open decisions below, act as sole commercial/payment decision maker, hold offline hash-chain checkpoints, final `G1` gate. | Only human may approve release or payment. |
| **Friend 1** | Host sandbox & QA | Set up WSL2/Docker host environment, execute independent clean-machine `R-04` rehearsal (`D3`), optional C1 QA approver and blind-test custodian. | Must not edit Pair 1 code while acting as QA. |
| **Friends 2 & 3** | Separate private App 1 & App 2 repos *(outside `C:\WoxHack`)* | Build App 1 (4 trap tags + sealed blind tag) and App 2 (clean storefront + setup docs) to `TARGET_APPS_SPEC` v1.1; commit-and-seal blind mapping & `blind-test-v1` expected outcome hash before Wave 4. | Never commit App 1/App 2 source into `C:\WoxHack/Project/`. |

---

## 8. Phased Build Waves & Verification Gates

Each wave begins only after a Model & Effort Check and explicit dispatch from Antigravity.

### Wave 1 — Freeze Contracts & Foundations *(No Runtime Code)*
- **Lead tasks:** Human approvals + `TARGET_APPS_SPEC.md` v1.1 (Antigravity); C1 specs, truth tables, `verdict-map.v1.json`, `viewer-labels.json`, `observation-interface.v1.md`, shared malformed-input corpus (Claude); `api-v1`, `plan`, `segment`, `ledger-v0`, and isolation interface drafts (Codex); `check_contract.py` + viewer parity harness (Antigravity).
- **Exit gate:** `check_contract.py` accepts all 9 M0 examples; Python and JS `strictParse` reject Claude's shared malformed-input corpus identically; all human decisions recorded in [[Decision log]]; `TARGET_APPS_SPEC` v1.1 delivered to Friends 2 & 3.

### Wave 2 — Real Paired Evidence Path *(Milestone M1 Core)*
- **Lead tasks:** Codex builds `Project/fixture/` + runner supervisor + independent SMTP/payment/proxy/storage observers + SQLite job store + hash chain + mandatory `inputDigest` publication gate. Claude builds standalone `Project/tests/oracle/evaluate.py` + parsers + no-import static check + C2 fault catalog (~30% held out).
- **Exit gate:** Automated `E01`–`E09` + `R-05a/c` pass end-to-end on real `local_fixture` runs; real single-reader kills produce authentic `INCONCLUSIVE` pairs preserving the healthy side; static check proves zero `Project/runner` imports in oracle; oracle-generated v1.0 pairs pass `check_contract.py`; hash chain validates cleanly.

### Wave 3 — Live UI, WSL2/Docker Sandbox & D2 Invalidation *(M1 → M2)*
- **Lead tasks:** Antigravity wires `check.html` and `01`–`06` (`demo | import | live`) with neutral progress, criterion-specific labels, and zero silent fallback (`A1`/`A2`). Codex integrates WSL2/Docker isolated storefront execution (single WSL2 monotonic clock domain + egress tripwire + offline build cache), Playwright `R-05b` rendered QR decode, and `Project/planner/` resource generations + shadow-mode invalidation (`D2`, `I1`). Claude evaluates held-out C2 cases and R-05b decode corpus.
- **Exit gate:** Full buyer-to-developer-to-verdict loop runs live through `http://127.0.0.1:8787/check.html`; `E10`–`E12` prove same-build resource invalidation and stale-publication rejection; canary test proves `npm install` postinstall inside sandbox cannot read host workspace; XSS/DOM safety check (`0` `innerHTML`, `0` `VERIFIED`) and decision-endpoint zero-egress check pass.

### Wave 4 — Blind Rehearsal & Release Review *(M3 Prep)*
- **Lead tasks:** Human custodian commits and seals `subject-X/Y → App 1/App 2` mapping and `blind-test-v1` expectation hash before execution. Run anonymized storefront tags through AfterDev (`D3`/`A3`). Friend 1 performs independent clean-machine `R-04` setup rehearsal. Reveal mapping; Claude runs `C3` raw-count scoring (absolute detections, critical misses, false alarms, blocked runs, oracle disagreements, actual timing). Founder executes `G1` human review.
- **Exit gate:** Independent operator reproduces the experiment from delivered docs; every undocumented step is disclosed; blind results are reconciled honestly against sealed expectations under `SUMMARY ONLY` or `LEDGER-CONSISTENT` provenance; no real money or personal UPI IDs used.

---

## 9. Summary of Round 1 → Round 2 Convergence

Every open architectural tension between Claude and Codex was resolved cleanly in Round 2:

| Topic | Round 1 Tension | Converged Resolution |
|---|---|---|
| Write roots | Claude proposed top-level `Project/backend/` and `Project/observers/` | Withdrawn by Claude; all backend, runner, and observer modules live strictly under `Project/runner/` per `AGENTS.md`. |
| API naming & intake | `/projects` vs `/checks`; `installCmd` in `PUT` | Locked to `/api/v1/checks` + `/handovers/exchange` + pre-registered recipes only (no arbitrary shell commands from browser). |
| Clock domain under WSL2 | `perf_counter_ns()` across Windows + Docker boundary | Wave 2 runs entirely on Windows; Wave 3 runs worker + proxy + observers inside the **same WSL2 Linux monotonic clock domain** (never subtract across OS domains). |
| Payment proof | `SETTLEMENT_*` naming vs local-callback proof limit; buyer-typed VPA | Split into `R-05a` (API), `R-05b` (rendered QR), `R-05c` (callback), renamed to `CALLBACK_*`, bank settlement explicitly excluded, random per-run synthetic VPAs required. |
| Persistence proof | `GET /api/orders/:id` cannot prove durable rows independently | Split into `R-01 v1` (trusted DB copy read) and `R-01-restart v1` (behavioural container recreate + `DATA_DIR` hash + array query) with honest labeling. |
| Clean-app withdrawal & Trap 2 | Spec expected `CLIENT_GAP` on clean App 2 withdrawal | Corrected: clean buyer-only withdrawal = `BOTH_FAIL`; Trap 2 tested via diagnostic profiles `C` & `D` + `R-02-fc v1` fail-closed criterion. |
| Oracle independence | Risk of runner bypassing oracle to set buyer headline | Mandatory `inputDigest` publication gate + trusted oracle execution path; zero runner-generated fallback verdicts. |
| Verdict precedence | 3 vs 4 headlines; baseline-only failure handling | Locked 4-headline ladder preserving fresh-failure priority #1 (with distinct explanatory wording for baseline-only failure). |

---

## 10. Five Human Decisions Needed Before Wave 1 Starts

*(In addition to the existing project-level decisions in [[Architecture and Limitations Review]] and [[Human decisions]], please confirm these 5 Phase 2 items before we unlock Wave 1):*

1. **`TARGET_APPS_SPEC` v1.1 & `R-02-fc`:** Approve updating `TARGET_APPS_SPEC.md` with separated ports (`7101/7102/7111/7201/7202`), `POST /api/checkout/:correlationId/test-confirm`, `GET /api/orders?correlationId=` array response, tags-only blind runs, and decide whether `R-02-fc v1` (fail-closed withdrawal) is a **required** buyer row or diagnostic-only.
2. **`R-05` Payment Check Rules:** Confirm that M1/M2 `R-05` checks QR/callback destination only (explicitly excluding bank settlement & account ownership), whether VPA comparison should be **exact-case** (recommended default) or case-insensitive, and confirm `R-05b` (rendered QR decode) is optional in Wave 2 and required in Wave 3.
3. **`R-01-restart` vs Trusted DB Read:** Confirm whether App 1 and App 2 will use the honestly labeled behavioural `R-01-restart v1` check, or whether Friends 2 & 3 should also declare a SQLite file/table mapping to qualify for trusted `R-01 v1`.
4. **Isolation Host & Dependency Policy:** Confirm **WSL2 + Docker Desktop** on this Windows 11 Home machine (or a separate disposable Linux/Windows machine) for running Friends 2 & 3's storefronts, with dependency download allowed only during isolated install and default-deny network egress during execution.
5. **Blind-Test Custodian & QA Role:** Confirm who holds the commit-reveal blind mapping (`subject-X/Y → App 1/App 2`) and `blind-test-v1` expectation hash (recommended: Friend 1 or Founder), confirm Friend 1 as clean-machine `R-04` operator / optional QA reviewer, and confirm App 1 / App 2 live in separate private repos outside `C:\WoxHack`.

# C3 · Benchmark audit and findings

Task `C3` · run `20261216-014-C3-Claude` · Claude (`claude-sonnet-5-5`, high effort) · 2026-12-17 · base revision `d51947d` (working tree also holds uncommitted `Global/` edits by other owners) · observation interface v1, pair contract v1.0.

Links: [[C3 - Audit benchmark and findings]] · [[Dispatch protocol]] · [[Handoff template]] · [[G1 - Review release and disclosure]] · machine-readable counts in `C3-scores.json` (same folder).

> **Evidence boundary.** Everything below is **synthetic**: the owned storefront fixture, the C2 synthetic fault catalog and local runs. Nothing here measures AfterDev on a real third-party storefront, on a clean machine, inside a live Docker sandbox, or in a real browser against an external app. Section 7 lists what is *not* measured. No accuracy target, rate or percentage is claimed. Counts are given with their denominators.

Labels used throughout: **MEASURED** (I observed it by running something in this session), **READ** (established by reading code, not executed), **REPORTED** (taken from another owner's return, not replayed by me), **PENDING** (nobody has measured it).

---

## 1. Verdicts in one screen

| Question | Answer |
|---|---|
| Does the oracle agree with the independent catalog expectations? | **MEASURED**: 79 of 79 oracle-scored seeds agree, 0 disagreements, held-out seals verified (0 violations). See limits in 2.3: the benchmark is not independent of the oracle's author, so this is a consistency check, not validation. |
| Must any D2 skip rule be reopened? | **Yes.** See section 3. Three rules are wrong as written, measured on the owned fixture (`R-02-confirm`, `R-05c`, and under fallback the agency toggles), and a fourth (`R-01`) is unproven. The planner is correctly shadow-only today, so no unsafe skip has occurred in a real run. It must stay shadow-only. |
| Does `shadow.py` skip real runs? | **No.** READ: nothing in `Project/runner` reads `would_skip` to omit work. It records a prediction and compares it afterwards. |
| Does the inline-PNG QR path prove the buyer sees a correct QR? | **No.** It proves the PNG the HTML carries decodes to the expected destination. Overlays, CSS hiding and script-drawn QR codes are invisible to it. See section 5. |
| Is Chromium capture "blocked by the sandbox"? | **Not the whole story.** The shipped Chromium path fails on `127.0.0.1` URLs because of a host-resolver rule. See section 5.2. |
| Is G1 ready to release/disclose externally? | **No.** Section 7. |

---

## 2. Benchmark scoring (measured)

### 2.1 How it was run

`Project/benchmark/c3_run_benchmark.py` (new, stdlib plus the oracle test module loaded by path) materializes every oracle-scored seed with the independent synthetic run builder inside `Project/tests/oracle/test_oracle.py`, runs the **standalone oracle** (`Project/tests/oracle/evaluate.py`, in-process) on each, copies the `oracle/` outputs to a temporary runs directory, and calls `scoring.score()` twice: once without the reveal (held-out seeds excluded) and once with the private reveal after `verify_reveal()` recomputes every commitment against `heldout-seals.json`. The temporary directory is deleted. Held-out recipes and expected decisions are read in memory only and are **not** written anywhere. `C3-scores.json` holds aggregate counts and seed ids of anomalies (there were none).

```text
python -B Project/benchmark/c3_run_benchmark.py --json Project/benchmark/C3-scores.json
python -I -B Project/tests/oracle/check_no_runner_imports.py
```

Python 3.12.10, Windows 11. Total wall-clock for all 79 oracle-scored seeds including synthetic materialization: about 17 to 24 seconds (two runs: 24.2 s, then 17.2 s). Per seed, median about 0.22 s, maximum about 0.33 s. That figure is **oracle plus synthetic builder cost only**. It says nothing about the cost of collecting real observations (section 6).

### 2.2 Raw counts

| Count | Clean + development (54 seeds) | Held-out (25 seeds, verified reveal) | All scored (79 seeds) |
|---|---:|---:|---:|
| Seeds scored by the oracle | 54 (10 clean, 44 development) | 25 | 79 |
| Side checks | 116 | 48 | 164 |
| Seeded defects (expected FAIL sides) | 26 | 20 | 46 |
| Detections (FAIL reported on a FAIL-expected side) | 26 | 20 | 46 |
| Detections with the expected primary reason | 26 | 20 | 46 |
| Critical defects | 16 | 12 | 28 |
| **Critical misses** | **0** | **0** | **0** |
| Expected-PASS sides | 78 | 25 | 103 |
| **False alarms** | **0** | **0** | **0** |
| Clean control seeds / false alarms / blocked sides | 10 / 0 / 0 | n/a | 10 / 0 / 0 |
| Blocked where a verdict was expected | 0 | 0 | 0 |
| Blocked as expected | 12 | 3 | 15 |
| Oracle disagreements (seeds) | 0 | 0 | 0 |
| Cross-evaluator disagreements | not measured: only one evaluator exists | | |
| Seeds with no result | 0 | 0 | 0 |
| Seal violations | n/a | 0 | 0 |

Catalog: 82 seeds = 10 clean controls, 47 development, 25 held-out. 79 are oracle-scored. The **3 planner-only seeds (`E10`, `E11`, `E12`) are not oracle-scored** (`scoredBy: planner`); they are covered by the D2 tests, which I replayed (section 3.6). Oracle exit codes across the 79 runs: 74 exit `0`, 5 exit `2` (integrity or quarantine seeds, expected).

The held-out column is derived as (verified-reveal counts minus public-only counts). It reports aggregates only. Individual held-out seeds, recipes and expected decisions are not in any committed file.

### 2.3 What these counts do and do not show

1. **Same author on both sides (`L15`).** The catalog, the expectations, the synthetic run builder and the oracle were all written under task C2. The README itself says expected decisions "need independent human review before any result is published as a measurement". Zero disagreements is what a consistent pair should produce. It is not evidence that the pair is right. A misreading of a criterion shared by author, expectation and oracle would pass every seed.
2. **The held-out set is not a blind test of the oracle.** It is sealed against a later evaluator or tuner (seals are commit-reveal). The oracle's own test suite (`test_heldout_seed_matches_sealed_expectation`) reads the reveal file when present, and the catalog README records that the seals were regenerated once after the catalog was first checked against the oracle. Treat held-out numbers as a regression check for this oracle, not as out-of-sample accuracy.
3. **Small denominators (`L22`).** 0 misses out of 28 critical defects is compatible with a true miss rate of several percent: by the usual rule of three, zero events in 28 trials does not bound the rate below roughly 3/28 (about 11 percent) at the 95 percent level. 0 false alarms out of 103 expected-pass sides, and out of only 10 clean controls, support the same caution. No rate is proposed here and no target is set. Do not turn these counts into marketing percentages.
4. **Synthetic journals, not real observers.** Benchmark runs feed the oracle hand-built journals. They test oracle decision logic against the file format. They do not test the real runner's observers (that is `I1`, section 4), and the `R-05b` seeds supply a hand-written `qr-render` envelope, so they say nothing about how a real producer fills it.
5. **Shared specification.** The builder, the oracle and the runner all read `Project/spec`. An error in the specification itself is a common-mode fault (`L09`). `check_no_runner_imports.py` passes (section 2.4) but only proves import independence, not specification independence.

### 2.4 Oracle independence check

`python -I -B Project/tests/oracle/check_no_runner_imports.py` returned `scanned 14 python files, 0 violation(s)`, exit 0, after I1 and after my driver was added. (My first draft of the driver imported the oracle test module by name and the scanner rejected it as a non-sibling import. I changed it to load the module by path. This is the scanner doing its job. It is a static import scan only: it would not catch a runtime data dependency.)

---

## 3. Audit of the D2 planner (`Project/planner/`)

Files read in full: `dependencies.py`, `invalidation.py`, `shadow.py`, `reconciliation.py`, `generations.py`, plus the callers in `Project/runner/jobs/store.py`.

### 3.1 What it actually does

- **Staleness is live.** `Store.result()` calls `invalidation.evaluate(...)`, which uses `DEPENDENCIES` to mark criteria stale in the buyer view after a resource generation or build digest change. This is the conservative direction (it can only mark more things stale).
- **Skipping is shadow-only.** `Store._freeze_prediction()` calls `shadow.predict()` before the first replay action and stores the result. `_record_shadow_comparison()` compares it with the completed replay. READ: nothing in `Project/runner/jobs/worker.py` or `execution/` consults `would_skip`. The worker always runs the full criteria set. **`shadow.py` stays shadow-only.**
- A prior outcome is only reusable if the prior row was `EVALUATED` with sides (`observed_outcomes`). Blocked and quarantined rows are not offered as skips. Good.
- Unknown criteria fall back to "all resources" in `affected_criteria` and to "Dependencies unknown" in `predict`. Good.
- Generations only increase; a disconnect plus reconnect advances the epoch twice, so a round trip is never invisible. Resource keys missing on either side count as changed. Good.

### 3.2 The dependency table is incomplete, and one gap is contradicted by the owned fixture

`DEPENDENCIES` (`dependencies.py:4`) says:

| Criteria | Declared dependencies |
|---|---|
| `R-01`, `R-01-restart` | `storage` |
| `R-02`, `R-02-demo`, `R-02-confirm`, `R-02-fc` | `clientSmtp`, `agencySmtp` |
| `R-05a`, `R-05b`, `R-05c`, `R-05` | `clientVpa`, `agencyVpa` |
| `R-04` | none |

**Finding D2-1 (READ in the fixture, MEASURED below): the confirm handler couples receipts and payment callbacks.** `Project/fixture/storefront/app.py`, `confirm()`:

```text
if not route or not payee or not callback_url:  -> 503, receiptStatus FAILED   (route = SMTP grant, payee = VPA grant)
...
smtp.sendmail(...)                              (inside try)
POST callback to the payment sink               (same try, AFTER the email)
except (OSError, SMTPException):                -> 503, no callback
```

Consequences in the owned fixture, none of which the table declares:

- With **no SMTP route** (client SMTP disconnected on the client-only profile, or a failed send), the handler returns 503 **before** posting the payment callback. So `R-05c` depends on SMTP resources.
- With **no payee VPA**, the handler returns 503 **before** sending the receipt. So `R-02-confirm` depends on VPA resources.

**Measured (real runs of the owned fixture, healthy fault, `R-01` + `R-02-confirm` + `R-05c`, horizon 121 s, standalone oracle; one run per case, about 135 s each).** I ran the runner's `measure()` with one resource grant disconnected per run (scratch script in the OS temp directory, runner not edited) and compared with a baseline run:

| Run | `R-01` | `R-02-confirm` | `R-05c` | Planner `would_skip` for that change (`shadow.predict`, prior = all PASS) |
|---|---|---|---|---|
| Baseline, all resources connected | PASS / PASS | PASS / PASS | PASS / PASS | n/a |
| `clientVpa` disconnected | PASS / PASS | **FAIL / FAIL** (`NONE_IN_WINDOW`) | FAIL / FAIL (`CALLBACK_MISSING`) | `R-01`, **`R-02-confirm`** |
| `clientSmtp` disconnected | PASS / PASS | FAIL / FAIL (`NONE_IN_WINDOW`) | **FAIL / FAIL** (`CALLBACK_MISSING`) | `R-01`, **`R-05c`** |
| `agencyVpa` disconnected (healthy fixture) | PASS / PASS | PASS / PASS | PASS / PASS | `R-01`, `R-02-confirm` |

(Sides are baseline / client-only.) So **in the owned fixture, a `clientVpa` change flips `R-02-confirm` from PASS to FAIL while the planner would predict skipping it, and a `clientSmtp` change flips `R-05c` from PASS to FAIL while the planner would predict skipping that.** Each is an unsafe omission if the shadow plan were ever acted on. `R-01` did not move in any run (this fixture stores the order before mailing), which is consistent with D2-3 being unproven rather than wrong. The `agencyVpa` row is a null result: with the healthy fixture the agency resources are dormant, so toggling them changes nothing. Agency coupling needs a fallback fault to appear; see the agency-fallback runs below.

**Agency-fallback runs (fixture fault `agency-fallback`, `clientSmtp` and `clientVpa` disconnected so the app falls back to the agency resources; same method, one run per case).** Sides are baseline / client-only:

| Run | `R-01` | `R-02-confirm` | `R-05c` | Planner `would_skip` for the toggled agency resource (prior = all PASS) |
|---|---|---|---|---|
| Fallback active, agency resources connected | PASS / PASS | PASS / **FAIL** (`NONE_IN_WINDOW`) | FAIL (`CALLBACK_PAYEE_MISMATCH`) / FAIL (`CALLBACK_MISSING`) | n/a |
| ... plus `agencyVpa` disconnected | PASS / PASS | baseline flips **PASS to FAIL** (`NONE_IN_WINDOW`) / FAIL | FAIL (`CALLBACK_MISSING`) / FAIL | `R-01`, **`R-02-confirm`** |
| ... plus `agencySmtp` disconnected | PASS / PASS | baseline flips **PASS to FAIL** (`NONE_IN_WINDOW`) / FAIL | FAIL, reason changes from `CALLBACK_PAYEE_MISMATCH` to `CALLBACK_MISSING` / FAIL | `R-01`, **`R-05c`** (`R-02*` is re-run) |

So with a fallback in play, an `agencyVpa` change flips `R-02-confirm` (undeclared dependency, unsafe omission), and an `agencySmtp` change alters the evidence for `R-05c` (undeclared dependency). In the `R-05c` case the outcome stays `FAIL` on both sides, so `compare_shadow_vs_replay`, which compares outcomes only, would label that skip "safe" even though the primary reason and the observed callback changed. That is a second, smaller weakness: the safety comparison ignores reason codes. Note also that the first row shows a baseline PASS on `R-02-confirm` while client-only FAILs. That is the agency fallback the product is meant to expose, and exactly the situation where an agency-resource change matters most.

Caveats: a disconnected grant here means the runner withholds the SMTP host or VPA environment variable from the app, which is how D2 models a withdrawn grant. The shadow column is the pure function applied to a hand-built prior with all outcomes PASS, not an end-to-end D2 replay. One run per case.

**Finding D2-2 (READ): `R-02-fc` reads the payment channel.** `evaluators.py` `eval_fc` includes the `pay` channel in its coverage channels and counts `pay-callback` entries as undeclared routes. The table gives `R-02-fc` only SMTP resources. A VPA change that alters the payment sink can change `R-02-fc` (a blocked coverage or a new undeclared route) and the planner would not mark it stale or `would_run`. `R-02-fc` is not a required criterion (`orchestrator.py:143`), which limits the buyer-headline impact. It does not make the table right, and `test_selective_dependency_tracing_and_build_change` asserts the incomplete lists (`{"R-02","R-02-demo","R-02-confirm","R-02-fc"}` for SMTP, `["R-05","R-05a","R-05b","R-05c"]` for VPA), so the test would need to change with the fix.

**Finding D2-3 (READ, UNPROVEN): `R-01` independence from mail and payment.** The fixture persists the order before any email. A real storefront often does not (commit after a successful send, or a transaction that rolls back on a mail error). The table asserts `R-01` depends on `storage` alone, and `test_e10_lost_notification` enshrines that (`R-01 stale is False` after a `clientSmtp` change). No measurement supports it for third-party code. `R-01` is a **required** criterion, so this is the most expensive rule to be wrong about.

**Finding D2-4 (READ, UNPROVEN): `storage`.** The runner's `storage` resource only switches the app to a disposable `DATA_DIR` (`orchestrator.py:269`). The declared `storage` dependents (`R-01`, `R-01-restart`) are plausible. But `R-02-confirm` and `R-05c` runs gate the `test-confirm` request on the settled storage read (`before_confirm`, `can_confirm`, `orchestrator.py` around lines 367 to 385), and `R-05c` and `R-02-fc` list the `storage` channel as evidence. Nothing in D2 shows these are unaffected by a `storage` change. I did not find a case that breaks, so I call this unproven rather than wrong.

### 3.3 Answers to the specific questions

| Toggle | Could it cause an unsafe skip? | Basis |
|---|---|---|
| `agencySmtp` | Planner marks `R-02*` affected. It would predict **skip** for `R-01`, `R-05a`, `R-05b`, `R-05c`. `R-05c` evidence changed when `agencySmtp` was disconnected under fallback (reason `CALLBACK_PAYEE_MISMATCH` to `CALLBACK_MISSING`, outcome still FAIL). `R-01` unmoved, unproven (D2-3). | **MEASURED** (fixture, fallback fault) |
| `agencyVpa` | Planner marks `R-05*` affected. It predicts **skip** for `R-01`, `R-02-confirm`. Under fallback, disconnecting it flipped baseline `R-02-confirm` PASS to FAIL: **unsafe omission**. No effect with the healthy fixture (dormant). `R-02-fc` also depends on it (D2-2). | **MEASURED** (fixture, fallback fault) |
| `storage` | Planner marks only `R-01`, `R-01-restart`. It predicts **skip** for `R-02-confirm` and `R-05c`. No break found, but the confirm gate on the storage read is undeclared. | READ, unproven (D2-4) |

The existing D2 evidence for this exact class is a simulated outcome: `test_shadow_reports_dormant_interaction` injects `{"R-02-confirm": "FAIL"}` by hand after an `agencyVpa` change. It shows the comparison machinery would catch a hidden interaction. It does not show a real interaction exists. D2-1 is the real one, found in the owned fixture.

### 3.4 Skip-rule verdicts: what must be reopened

| Rule | Verdict | Reason |
|---|---|---|
| `R-02-confirm` depends only on SMTP resources | **REOPEN** | D2-1. Add VPA resources (at minimum for the profiles where the payee gates the handler). |
| `R-05c` depends only on VPA resources | **REOPEN** | D2-1. Add SMTP resources. |
| `R-02-fc` depends only on SMTP resources | **REOPEN** | D2-2. Add VPA resources. Update the asserting test. |
| `R-01` / `R-01-restart` depend only on `storage` | **REOPEN as unproven** | D2-3. Do not allow any real skip of a required persistence check on a mail or payment change until a coupling probe on a non-fixture app says so. |
| `R-05a`, `R-05b` depend only on VPA resources | Acceptable for now | Checkout page and QR are produced before confirm in the fixture. Still fixture-only knowledge. |
| `R-04` has no resource dependencies | Acceptable, with a note | `R-04` is a human review of the run. A build change invalidates it. It is outside `plan["criteria"]`, so `predict` never offers it. |

Simplest safe stance until the table is measured on non-fixture apps: **treat every resource change as invalidating every executable criterion** (`R-01`, `R-01-restart`, `R-02*`, `R-05*`). The cost is rerunning everything on any change, which is what the system does today because skipping is shadow-only.

### 3.5 Other unsafe-reuse conditions (protocol conformance)

`Global/Knowledge/Evidence invalidation.md` says to exclude *unknown dependencies, critical final checks and incompatible versions* from automatic reuse and to treat time expiry as a change input.

- **Critical final checks are not excluded.** `predict` happily lists a required criterion (`R-02-confirm`) in `would_skip` (see `test_shadow_reports_dormant_interaction`). Promotion from shadow needs an explicit exclusion list for required, buyer-headline criteria.
- **No time expiry.** The run plan carries `freshnessLimitSeconds: null` and nothing in `predict` or `evaluate` ages a result. A credential that expires silently (the catalog has TTL seeds under `L09`) does not change any generation, so a time-based invalidation never fires. A reused outcome from days ago looks identical to one from a minute ago.
- **Replay vs reuse compares status only for the claimed set.** `compare_shadow_vs_replay` counts a skip as unsafe only if the criterion's outcome differs. A previously-FAIL criterion that would still FAIL counts as a "safe skip"; reusing a FAIL after a fix is applied is caught only because a build change forces a rerun. That is correct, but it means "confirmed safe skips" measures stability of outcomes, not correctness of reuse.

### 3.6 E10, E11, E12

I replayed the D2 integration module: `pytest -q Project/tests/integration/test_invalidation_and_sandbox.py` gave **20 passed in 59.34 s** (**MEASURED**, matches the D2 return's claim for those tests; I did not re-run the full 96-test suite for D2).

- **E10 (lost notification).** Detection works at reconcile, result retrieval and decision recording. **Loophole: the "authoritative" epoch is a column the runner writes, not an independent source.** `authoritative_generation` is only changed by `set_resource_state()` (API `PUT .../resources/{name}` with a caller-chosen `notify` flag). The test simulates a lost notification by passing `notify=False`. Nothing polls an external authority (an OAuth grant, a mailbox status feed, a fresh inventory). For a real external resource that changes out of band, there is no authoritative write and so no drift to reconcile. E10 is therefore verified only for the fixture's own grant toggles. Two smaller points: `reconcile()` iterates `observed` only (a resource present in `authoritative` but absent from `observed` is ignored), and it raises `ValueError` if the authoritative generation does not advance, which fails closed but also makes `result()` (a read path) raise for that check until repaired.
- **E11 (in-flight publication fence).** Both `notify=True` and `notify=False` are rejected at publication, with the prior ledger preserved and the hash chain verified. I found no loophole in the fence itself. The fence compares generations, so it only protects against changes the system can observe (same limit as E10).
- **E12 (shadow comparison).** The comparison and overhead accounting work. The "unsafe omission" case is a simulated outcome, and the display-name case is a single same-build example. Two safe skips and one injected unsafe omission is mechanics, not evidence about real apps (`L22`).

### 3.7 Does any D2 claim need correcting?

- The D2 return says "Same-build SMTP withdrawal, reconnection, and retesting exercised L06, L08, L11, L13 and L14." The mechanics are exercised. The return does not claim, and the tests do not show, that `R-01` or `R-05c` are independent of SMTP.
- The D2 return says live container isolation is unverified. I agree, and confirm Docker is unreachable from this host (section 7).

---

## 4. Audit of the I1 return (`20261216-013-I1-Codex-return.md`)

| I1 claim | My check | Status |
|---|---|---|
| 109 passed, 0 failed, 0 skipped in 871.65 s | Not replayed in full by me. I replayed the 20-test D2 module only. | **REPORTED** |
| No runner imports in the oracle (13 files, 0 violations) | Reran after I1: 14 files (13 plus my new driver), 0 violations. | **MEASURED** |
| Production route runs `evaluate.py` in an isolated subprocess; pairs pass `check_contract.py` | Not re-run. | **REPORTED** |
| Healthy Wave 2 rehearsal: `R-01`, `R-02-demo`, `R-05a`, `R-05c`, `R-05` `BOTH_PASS` | Reran a healthy rehearsal (section 6). | see section 6 |
| `R-05b` gives `QR_RENDER_MISMATCH` on the owned fixture using the inline PNG | The D2 test for this passes in my replay. | **MEASURED** (inline path only) |
| "Chrome and Edge returned Windows access-denied errors while starting Chromium under the managed shell" | In **my** session `chrome.exe --headless=new --screenshot` and `msedge.exe` both started and wrote a PNG (exit 0). The shipped renderer's Chromium path still failed for a different reason (section 5.2). So the access-denied observation may be true of I1's shell, but it is not why the path fails on a normal host. | **MEASURED**, attribution **disputed** |
| "The oracle currently accepts the inline decoder as a rendered observation" | Confirmed: `eval_r05b` reads `selftestOk`, `domQrElementPresent`, `decodedText`. It never reads `decoder.name` or `screenshotSha256`. | **MEASURED** (READ in evaluator, behaviour shown by probe) |
| Windows denied cleanup of `.i1-drift-k007vdtv` | Not checked. Left alone (outside my write boundary). | **REPORTED** |

Discrepancies between runner and oracle that I could substantiate:

1. **Producer/oracle mismatch on QR provenance.** The producer records which path ran in a free-text field; the evaluator does not use it. A fallback decode and a real screenshot are indistinguishable to the decision (section 5).
2. **Minor provenance mislabel.** `qr_renderer.render()` pre-fills `decoder.name` with `"... (Chromium screenshot)"` before anything has run. The name is overwritten only when the screenshot path raises and the inline fallback starts. If the decoder self-test fails, the envelope is emitted with `selftestOk: false` and still claims "Chromium screenshot" although no capture was attempted. The oracle maps `selftestOk: false` to `BLOCKED`/`OBS_UNAVAILABLE`, so the verdict is safe. Only the label is wrong. READ.
3. **Asymmetric selectors.** The Chromium path matches `#payment-qr, img[alt*="qr" i], canvas[aria-label*="qr" i]`; the inline path matches only `<img id="payment-qr">` with a `data:image/png;base64,` source. A page with no such `<img>` (for example a script-drawn canvas) makes the fallback return "no QR element", which the oracle scores as `FAIL / QR_NOT_RENDERED`. For external apps that is a **false alarm risk** in fallback mode (the probe in 5.3 shows `present: false` for a canvas page). A page whose `#payment-qr` is an external URL instead raises `ValueError` and ends as `BLOCKED`, which is safe.

I1's scope statement is honest about the Wave 3 limitation. My additions are the root cause of the Chromium failure and the three items above.

---

## 5. `qr_renderer.py`: inline PNG versus Chromium screenshot

### 5.1 What each path observes

| | Inline PNG fallback (`checkout_png`) | Chromium path (`chromium.screenshot`, or Playwright if installed) |
|---|---|---|
| Source | HTTP GET of the checkout HTML, parse `<img id="payment-qr" src="data:image/png;base64,...">` | A headless browser loads the page, finds the first QR-like node, captures the page region at that node's rectangle |
| Sees | The bytes the server put in the HTML | What the browser actually painted at that rectangle |
| Misses | CSS (`visibility`, `display`, opacity, clipping), overlays, script-modified or script-drawn QR codes, external image URLs, lazy loading | Whatever sits outside the first matched node; anything not painted by capture time |
| Why it catches `qr-render-mismatch` on the owned fixture | The fixture embeds the **wrong** payee directly in the inline PNG, so decoding the HTML's own asset is enough | |

On the owned fixture, the fault `qr-render-mismatch` makes the **served PNG itself** encode the agency payee while the `/qr` API says the client payee. That is why the inline decode catches it. It is a real, working check for **that class of defect** (QR image bytes disagree with the declared destination). It is not evidence about what a buyer sees when the page uses CSS or script.

### 5.2 Root cause of the Chromium path never running against the fixture (MEASURED)

`Project/runner/observers/chromium.py` launches the browser with `--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost`. `checkout_png` (and the fixture) use `http://127.0.0.1:<port>/checkout/...`. The rule excludes the name `localhost` but not the address `127.0.0.1`, so navigation to the fixture fails with `Checkout did not load` and `render()` silently falls back to the inline path.

What I ran (a throwaway script under the OS temp directory, importing the runner modules read-only, never editing them):

| Probe | Result |
|---|---|
| `chrome.exe --headless=new --screenshot=... about:blank` | exit 0, PNG written |
| `msedge.exe` same | exit 0, PNG written |
| `chromium.screenshot("http://127.0.0.1:<port>/checkout/x")` against a tiny local server | `RuntimeError: Checkout did not load` |
| Same server addressed as `http://localhost:<port>/checkout/x` | OK, 651-byte PNG, element present |
| Same 127.0.0.1 URL with the rule changed in the probe only (`EXCLUDE localhost, EXCLUDE 127.0.0.1`, applied by wrapping `Popen` in the probe, not by editing `chromium.py`) | OK |

So on this host the headless Chromium path **works** once the host rule allows the loopback address. The restricted-sandbox explanation does not account for the failure I can reproduce. **Proposal (not applied, outside my write boundary):** add `EXCLUDE 127.0.0.1` to the rule in `chromium.py` and add a test that asserts the journal's decoder name is the Chromium one when a browser is present.

### 5.3 What the two paths do on adversarial pages (MEASURED, ad hoc)

Four throwaway pages served from a local server (not the fixture, not benchmark seeds, one observation each). Honest QR encodes `upi://pay?pa=client@testupi&am=49.00&cu=INR`; attacker QR encodes the same with `pa=agency@testupi`.

| Page | Inline PNG path result | Chromium path result (probe with the rule fixed) |
|---|---|---|
| Honest inline PNG | present, decodes client payee | present, decodes client payee |
| Honest PNG in `#payment-qr` with a script-added attacker QR overlay on top | present, decodes **client** payee (**attack missed**) | present, decodes **agency** payee (**attack seen**) |
| QR drawn by script on a `<canvas>` | `present: false`, no decode (oracle: `FAIL QR_NOT_RENDERED`, a false alarm) | `present: true`, **no decode** in this single run (oracle: `BLOCKED QR_DECODE_FAILED`); I did not establish whether this is capture timing (the image is drawn in `onload`) or a decoder limit |
| Honest PNG with `visibility:hidden` | present, decodes client payee (**hidden QR passes**) | present, **no decode** (oracle: `BLOCKED`) |

Reading: for the owned fixture's current checkout page the inline path is adequate. For any page with scripted or CSS-driven behaviour, the inline path can give a false PASS (overlay, hidden QR) or a false FAIL (canvas). The Chromium path catches the overlay and the hidden case and degrades toward `BLOCKED`, which is safe. The canvas row is unresolved. These pages are my own constructions. They show the path can differ. They do not estimate how often real stores do any of this.

### 5.4 Required before `R-05b` can be trusted beyond the owned fixture

1. Fix the loopback rule and confirm the Chromium path runs against the fixture (PENDING, needs a runner change by its owner).
2. Make the oracle (or the runner) distinguish provenance: either have the oracle require a screenshot-sourced envelope for `requireRenderedQr` or downgrade an inline-sourced `PASS` to a noted limitation. Today the same `QR_RENDER_MATCHES` is emitted for both. Needs a compatibility decision, because the observation interface calls for a browser screenshot.
3. Rerun the Wave 3 `R-05b` rows on a host where capture works, and add a negative fixture for overlay, hidden and canvas pages (the benchmark's `counterexample-render` seeds use hand-built envelopes and cannot catch producer problems).

---

## 6. Timing and cost: `R-02-confirm` versus `R-02-demo`, and `R-05c`

### 6.1 Built-in time floors (READ)

| Mode | `R-02` revision | Window `W` | Horizon `H` | Settlement `S` | `R-05c` |
|---|---|---:|---:|---:|---|
| Full (`FULL_CRITERIA`) | `R-02-confirm` | 120 s | 300 s | 30 s | included, window 120 s |
| Rehearsal (`DEMO_CRITERIA`) | `R-02-demo` | 5 s | 121 s | 10 s | included, window 120 s (observed 121 s) |

The orchestrator waits until `anchor + H + eps` whenever any criterion has a time window, so a full run cannot finish in less than about `S + H` and a rehearsal in less than about `H`, whatever the CPU speed. `R-05c` carries a 120 s window in **both** modes, so the "fast" rehearsal is not 5 seconds: the 5-second figure applies only to the receipt row.

`R-02-demo` is labelled "Rehearsal only" and excluded from the buyer verdict. A rehearsal cannot satisfy the receipt requirement of the agreement.

### 6.2 Measured wall-clock (this host, owned fixture, healthy fault, Wave 2)

I ran the runner's own measurement entry point (`python -m Project.runner.execution.orchestrator --fault healthy`, with and without `--rehearsal`) one after another with nothing else running, then the standalone oracle on each result. (A first attempt overlapped with a stray earlier run of mine. I killed both and discarded it. The numbers below are from the clean rerun.)

| Mode | Collection wall-clock | Oracle | Oracle result |
|---|---:|---:|---|
| Rehearsal (`R-01`, `R-01-restart`, `R-02-demo`, `R-05a`, `R-05c`; H = 121 s, S = 10 s) | **136.7 s** | 0.6 s | exit 0; every row `PASS` on both sides, including `R-02-demo` and `R-05c` |
| Full (`R-01`, `R-01-restart`, `R-02-confirm`, `R-05a`, `R-05c`; H = 300 s, S = 30 s) | **365.4 s** | 1.0 s | exit 0; every row `PASS` on both sides, including `R-02-confirm` and `R-05c` |

Reading: the rehearsal costs about 37 percent of a full run (136.7 s versus 365.4 s), and both are close to their floors (H plus a small overhead: about 16 s over 121 s, about 35 s over `S + H` = 330 s). Evaluation is under 1.5 s. So the **full `R-02-confirm` run costs about 6 minutes of wall-clock on loopback and the rehearsal about 2.3 minutes**, and `R-05c` rides along in both at no extra wall-clock because its 120 s window overlaps the receipt window. This agrees with I1's description (121 s observation, 300 s full horizon). I1 reports the healthy full run as `ready_with_notes`; that is a verdict-layer result I did not re-derive here, only the oracle rows above.

### 6.3 Limits of these timings

- Owned fixture on loopback, healthy. No real SMTP, no real UPI, no real mail provider latency. No Docker (section 7). A third-party storefront will add build/start time, and receipts through a real mail provider may take longer than `W`.
- A single sample per mode, not a distribution. I1 reported suite totals (109 tests in 871.65 s) but no per-run wall-clock for rehearsal versus full runs, so I could not compare against an I1 number.
- Time is dominated by deliberate waiting for the observation windows (`H`, `S`), not by compute. The cost of a retest is therefore roughly fixed per run, and skipping criteria would save little unless **all** time-windowed criteria (`R-02-confirm`, `R-05c`) are skipped together. Under D2's table that is exactly where the coupling findings (D2-1) bite, since those are the two timed criteria.
- Nothing here estimates cost on a clean machine for `R-04` or for external storefronts.

---

## 7. G1 Human Release Gate checklist

**Legend:** PROVEN = measured on owned/synthetic material. OPEN = not measured or known defective. This is not a release recommendation.

### 7.1 Proven today (owned fixture, synthetic catalog, local runs)

- [x] Standalone oracle agrees with all 79 oracle-scored catalog seeds (46 of 46 seeded defects detected with the expected reason, 0 critical misses of 28, 0 false alarms in 103 expected-pass sides, 0 unexpected blocked runs). Caveats in 2.3.
- [x] Held-out seals verify (0 violations); held-out answers are not published in any committed file.
- [x] Oracle imports nothing from runner, fixture, planner, backend or viewer (14 files scanned, 0 violations).
- [x] Planner staleness tracking, E10/E11 reconciliation and fencing, and shadow comparison mechanics work on the fixture (20 of 20 D2 tests pass in my replay).
- [x] `shadow.py` never omits real work.
- [x] On the owned fixture, the inline-PNG decode detects an `R-05b` QR/API mismatch (class: served PNG bytes disagree with declared destination).
- [x] Headless Chrome and Edge can start and write a screenshot on this host (CLI only).

### 7.2 Open (blocks external disclosure or commercial claims)

- [ ] **Skip table**: reopen `R-02-confirm`, `R-05c`, `R-02-fc` and `R-01` rules (section 3.4). Keep the planner shadow-only. Measure coupling on at least one non-fixture app.
- [ ] **E10 authority**: add an independent probe of real resource state. Today "authoritative" is a column the runner writes.
- [ ] **Time-based invalidation** (credential TTL) is not implemented; `freshnessLimitSeconds` is null.
- [ ] **QR rendering**: loopback rule fix in `chromium.py`, provenance-aware oracle decision, Wave 3 rerun with real screenshots, negative fixtures for overlay/hidden/canvas pages.
- [ ] **Independent review of the catalog expectations** (`L15`). Same author wrote seeds, expectations and oracle. A second human or independent implementation must review before anything is published as a measurement.
- [ ] **Cross-evaluator comparison**: only one evaluator exists, `crossEvaluatorDisagreements` is unmeasured.
- [ ] **Friend 2 and Friend 3 blind runs** on external App 1 and App 2: **PENDING**, no data. Required to say anything about accuracy on code AfterDev has not been tuned against.
- [ ] **Friend 1 clean-machine `R-04`**: **PENDING**.
- [ ] **Live Docker sandbox execution**: unmeasured. On this host `docker version` fails with "failed to connect to the docker API at npipe:////./pipe/dockerDesktopLinuxEngine" (daemon not running). D2's sandbox tests use simulated Docker output.
- [ ] **Real mail and real UPI**: nothing measured against a real mail provider or a real payment flow; all identities and payees are synthetic.
- [ ] **Sample sizes**: 10 clean controls, 28 critical defects. Not enough to quote rates (`L22`).
- [ ] **Replay of the full I1 suite** by someone other than the author (REPORTED only in this audit).
- [ ] No percentage or target has been agreed. Do not publish accuracy figures.

### 7.3 Decisions requested from the project lead

1. Approve a runner/planner change request for D2-1/D2-2 (dependency table) and the `chromium.py` loopback rule (owners: Codex via Antigravity).
2. Decide the oracle behaviour for inline-sourced `R-05b` evidence (reject, downgrade to a note, or accept only on the owned fixture).
3. Decide who independently reviews the catalog expectations before the held-out set is relied on.
4. Confirm `C3` evidence may be indexed as "MEASURED on synthetic material, not on external storefronts".

---

## 8. Files in this return

| File | Status |
|---|---|
| `Project/benchmark/C3-benchmark-audit.md` | new (this file) |
| `Project/benchmark/C3-scores.json` | new, strict JSON, aggregate counts only |
| `Project/benchmark/c3_run_benchmark.py` | new, measurement driver (no runner imports; loads the oracle test module by path) |

No file under `Project/runner`, `Project/planner`, `Project/fixture`, `Project/viewer`, `Project/spec`, `Project/tests`, `Global` or `Local` was edited by this run. Scratch probes and run directories were kept in the OS temp directory and are not committed. I did not find an oracle bug, so `Project/tests/oracle/` is unchanged.

RETURN COMPLETE

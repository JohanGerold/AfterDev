---
type: handoff-return
project: AfterDev
author: Claude (for Shreev)
date: 2026-12-17
status: for review
---
# Return · Website ↔ backend integration (gaps 1–5 and 7)

[[Dispatch protocol]] · [[Handoff index]] · [[20261217-backend-integration-handoff]]

- **Task:** connect `hackathon Main Landing page/` to `Project/runner/` following [[20261217-backend-integration-handoff]].
- **Branch:** `afterdev/shreev/backend-integration`, base `main` at `d036e69`.
- **Status:** for review. Gaps 1, 2, 3, 4 (fixture rehearsal + developer view), 5 and 7 are done and were run end to end in a browser. **Gap 6 (real apps through the isolated Docker provider) was not started**, by agreement with the project lead's teammate.
- **Contract version:** no contract, schema, oracle or benchmark file changed.
- **Commits:** `ea790a5` (integration), `7cf3884` (QA audit fixes), plus this note's update.

## Changes

| File | Change |
|---|---|
| `Project/runner/api/app.py` | Gap 1. Serves `hackathon Main Landing page/` at `/` (same origin as `/api/v1`). The earlier viewer (`Project/viewer/codex-design`) moves to `/viewer/`. No CORS policy added. |
| `Project/runner/tools/rehearse_clean_env.py` | Same title check as the test below, as a regex (`<title>…AfterDev…</title>`), so the R-04 rehearsal tool accepts the new check page. Found by the independent review. |
| `Project/tests/integration/test_clean_setup.py` | One assertion loosened from `<title>AfterDev` to `AfterDev</title>` for `/check.html`, because the new page's title is "Check my app · AfterDev". `/` still checks `<title>AfterDev`. |
| `hackathon Main Landing page/js/api.js` | Live provider rewritten. `BASE = "/api/v1"` (gap 1). Buyer and developer tokens kept in a closure only, sent as `Authorization: Bearer`; never in storage, URL, DOM or logs (gap 3). Create-check sends only `businessName` (gap 2). Handover: link carries the capability after `#handover=`; developer exchange + `PUT /handovers/{id}`; labelled rehearsal path that hands over an owned fixture (gap 4). Progress by polling `GET /runs/{id}` with the bearer header; `EventSource` removed (gap 5). Backend result view mapped to the site's row shape in `api.js` only (gap 7). Report decisions mapped to the backend `Decision` model. |
| `hackathon Main Landing page/js/check.js` | Live: create the check on form submit, real handover link (shown shortened, copied in full), "Developer has submitted" asks the backend, rehearsal button, developer view when the page is opened with `#handover=` (capability removed from the address bar at once; also handled on `hashchange`). |
| `hackathon Main Landing page/js/report.js` | Live history only when this tab still holds the buyer token; decision payload carries `runId`. |
| `hackathon Main Landing page/css/app.css` | Layout for the rehearsal block and developer view. |

Not changed: `css/base.css`, `js/core.js` (shared files), `index.html`, `js/landing.js`, anything under `Project/tests/oracle`, `Project/benchmark`, `Project/spec`, `Project/contracts`.

## Decisions taken (please confirm)

1. **Gap 2: only `businessName` is sent.** UPI ID, receipt email, app link and repo link stay in the browser tab. The backend schema is unchanged. Open question 2 in the handoff (should the backend store them?) is still open.
2. **Rehearsal path.** App 1 maps to `fixture-upi-dev-hardcoded`, App 2 to `fixture-healthy`. The button and the result header say "Rehearsal · owned test storefront · Demo data · synthetic". The run is requested with `rehearsal: true` (5 s receipt window, which never counts toward the verdict, per the backend).
3. **Headline and rows.** In live mode the backend's `headlineKey` and each row's `status` are authoritative: the backend applies the full verdict map (stale, disputed, superseded and quarantined evidence, the R-02-fc client-only rule, advisory rows, provenance minimum). A row with status UNFINISHED is never shown as a pass or a fail. The local derivation is kept as a fallback and as a recorded cross-check (`headlineMismatch`); it agreed with the backend in every run below. Rows with `required:false` are `supportingRows`: shown in the technical details, and shown to the buyer as "Supporting check · …" when they FAILED (advisory rows are always shown, per the verdict map).
4. **Synthetic label.** After the handover, the buyer's tab reads its own handover (`GET /handovers/{id}`, buyer token) to learn the source kind. Fixture sources mark the result "Demo data · synthetic".
5. **Report page decisions** are sent to the backend only while the page holds the buyer token (same page). A report opened by navigation has no token by design; the decision is then saved in the browser and labelled "Saved in this browser only. It was not sent to the AfterDev backend".

## Reproduction

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r Project/fixture/storefront/requirements.txt aiosmtpd numpy opencv-python-headless websocket-client jsonschema pytest httpx psutil
python -B -m Project.runner.api.run_server
```

Open `http://127.0.0.1:8787/check.html?mode=live`, fill the form with the synthetic values (`buyer-store@testupi`, `buyer-test@receipts.test`), choose App 1, press "Rehearsal: use AfterDev's own test storefront".

## Results

### Test suites (Windows 11, Python 3.12.6 venv, Node 22.16, nothing else running)

Both integration runs were made in the same checkout `D:\AfterDev`, one after the other, with the dev server stopped: first `git checkout main` (`d036e69`), then this branch (`7cf3884`).

| Suite | `main` d036e69 | this branch 7cf3884 |
|---|---|---|
| `pytest -q Project/tests/integration/` | 8 failed, 131 passed | **5 failed, 134 passed** |
| `pytest -q Project/tests/oracle/` | not run | 1 failed, 336 passed, 3 skipped |
| `python -I -B Project/tests/oracle/check_no_runner_imports.py` | | 0 violations |
| `python -B Project/tests/check_contract.py --corpus` | passes | passes (9/9 pairs, 3/3 valid, 50/50 invalid rejected) |
| `node Project/tests/viewer/test_parity.mjs` | | passes |
| `node Project/tests/viewer/test_viewer_security.mjs` | | passes (0 unsafe sinks) |
| `node tests/lab.cjs` (from `Project/`) | | all 9 combinations passed |

**All 5 integration failures on the branch also fail on `main` in the same environment** (no new failure):
`test_clean_setup::test_clean_start_stop_reset_and_restart`, `test_real_oracle_e2e::test_healthy_rehearsal_and_same_build_vpa_lifecycle`, `::test_faults_have_independent_oracle_reasons[upi-hijack]`, `::test_duplicate_receipt_rehearsal_and_required_confirmation`, `::test_healthy_required_confirmation_before_and_after_human_review`. The other 3 `main` failures passed on the branch run (timing-sensitive).

Environment causes found (not fixed, proposals for the owners):

- **Windows venv launcher.** `.venv\Scripts\python.exe` is a launcher; the real interpreter (`C:\Program Files\Python312\python.exe`) runs as its child. `test_clean_setup` looks for the listening port on the launcher's PID only, so it finds none (`assert port is not None`) although the log shows Uvicorn running. Running with the base interpreter plus `PYTHONPATH` does not work either: the supervisor passes only approved variables to child processes (`execution/supervisor.py:30`), so observers then fail to import their packages and runs end ERRORED.
- **Fixture runs stalling at `payment`.** The four `test_real_oracle_e2e` failures are `Run did not finish` with the `payment` step still running at the 440 s limit; four runs start at the same second. Same failures on `main`.
- **Line endings.** `core.autocrlf=true` on this machine checks `Project/benchmark/fault-catalog/catalog.json` out with CRLF; the oracle test `test_seals_bind_the_public_files_and_every_held_out_seed` then sees hash `81cf…` instead of the sealed `554b…` (the committed LF file hashes to exactly `554b…`). Proposal: a `.gitattributes` with `* text=auto eol=lf` for sealed JSON.
- `Tools/check_vault.py` needs `graphify-out/graph.json` (generated, gitignored) and could not be run.

### Browser audit (`http://127.0.0.1:8787/check.html?mode=live`, synthetic data only)

| Scenario | Observed |
|---|---|
| Same-origin API, no CORS | pass |
| Create check, real handover link with capability after `#` (shown shortened) | pass |
| "Developer has submitted" before submission | pass: "Nothing has been submitted yet" |
| Real developer path: link opened in a second tab, capability removed from the address bar, sources listed, `fixture-healthy` submitted, buyer confirms, **full (non-rehearsal) run** | pass end to end. Result "We couldn't finish checking" (R-02-confirm and R-05 `OBS_PARTIAL`, an observer condition on this machine); backend `could_not_finish` = local; result labelled "Owned test storefront · Demo data · synthetic" |
| Rehearsal App 1 (`fixture-upi-dev-hardcoded`) | pass: "Fix these issues before paying", "Payment QR points to your UPI ID" Broken (both copies), supporting R-05a / R-05c shown; backend `needs_fixing` = local |
| Runner ERRORED | pass: "We could not finish checking", no result, no pass shown |
| Retry on the same check | pass: new run on the same check |
| Cancel while the run is being created (API level) | pass: `/cancel` sent for the new run id; backend state ABORTED |
| Cancel from the UI | pass: "Check cancelled", backend ABORTED; no non-terminal runs left |
| Unknown or used capability | pass: "already used or has expired", one panel only |
| Handover link pasted into the buyer's own tab | pass: not used, no exchange request, message shown |
| Token-like value / credentials in a link / invalid UPI / non-GitHub repo | pass: cleared or refused before any request |
| Stored result (`sessionStorage`) | contains no token or capability |
| Report page opened from a live result | pass: result and synthetic label shown; decision saved locally and labelled as not sent; no `/decisions` request |
| Demo mode (no `?mode=live`) | unchanged: 9 simulated steps, demo link, result, 0 API calls |
| Guardrail scan of the diff | no `innerHTML`/`insertAdjacentHTML`/`eval`/inline `on*`/console logging; none of the banned buyer words |

### Independent review

A separate reviewer read the diff without running anything and reported 8 findings. All were checked against the code:

1. `rehearse_clean_env.py` title check: **fixed**.
2. Report-page decisions silently local: **fixed** (labelled; backend post only with a token in the page).
3. Cancel while the run is being created left it running: **fixed** and verified (ABORTED).
4. Advisory failures hidden: **fixed** (shown as "Supporting check").
5. Row display could disagree with the backend status: **fixed** (backend row status authoritative).
6. Synthetic label missing on the developer path: **fixed** and verified.
7. Handover edge cases: buyer pasting own link **fixed**; failed rehearsal submit can now be retried **fixed**; developer reload before submit is inherent to a one-use, memory-only capability: the developer view now warns about it.
8. Nits: unreachable message no longer names the port; the 20-minute client timeout still leaves the backend run alone (stated in the message); there is no R-04 review form in the site, so a live headline cannot reach "All agreed checks passed" yet (product gap).

## Limitations and open items

- **Gap 6 not started.** The app link and GitHub repo typed by a buyer are never cloned or run.
- **Report page in a new tab** cannot load live history or post decisions: the buyer token is memory-only by design. It shows the result the check page saved in `sessionStorage` (the result, never a credential).
- **Rehearsal results have no R-02 row**: the backend only emits the non-counting `R-02-demo` in rehearsal mode. The full run emits `R-02-confirm`.
- **No R-04 review form in the site**, so a live check cannot reach "All agreed checks passed" from the UI yet.
- **"What your developer provides"** on step 02 still shows the original static example values; it marks them Received but does not show the submitted source.
- **Full runs on this machine end `could_not_finish`** with `OBS_PARTIAL` on R-02-confirm and R-05 (observer condition; matches the integration failures above).
- **R-01 flakiness under load (finding, not fixed):** the first browser rehearsal of `fixture-upi-dev-hardcoded`, run while the integration suite was also running, reported R-01 `REVERSE_GAP` (Copy A `ACKED_NOT_PERSISTED`). A repeat on the same build digest `a04713e0bd92` with nothing else running reported `BOTH_PASS`. Worth a look by the runner owner.
- **Credential hygiene during testing:** one throwaway local test capability was printed in the agent's tool output while testing the developer view. It was exchanged (consumed) immediately afterwards and was never written to a file. Later tests passed links between tabs with an in-memory `BroadcastChannel` and never returned them.

## Next action

Review the PR. Decide open question 2 (store buyer fields or not). Runner owner: look at the payment-step stalls, the venv launcher PID issue in `test_clean_setup`, and a `.gitattributes` for sealed files. Then gap 6 with the app builders (`TARGET_APPS_SPEC.md`, `Project/runner/execution/sandbox.py`).

RETURN COMPLETE

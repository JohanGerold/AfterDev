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

## Changes

| File | Change |
|---|---|
| `Project/runner/api/app.py` | Gap 1. Serves `hackathon Main Landing page/` at `/` (same origin as `/api/v1`). The earlier viewer (`Project/viewer/codex-design`) moves to `/viewer/`. No CORS policy added. |
| `Project/tests/integration/test_clean_setup.py` | One assertion loosened from `<title>AfterDev` to `AfterDev</title>` for `/check.html`, because the new page's title is "Check my app · AfterDev". `/` still checks `<title>AfterDev`. |
| `hackathon Main Landing page/js/api.js` | Live provider rewritten. `BASE = "/api/v1"` (gap 1). Buyer and developer tokens kept in a closure only, sent as `Authorization: Bearer`; never in storage, URL, DOM or logs (gap 3). Create-check sends only `businessName` (gap 2). Handover: link carries the capability after `#handover=`; developer exchange + `PUT /handovers/{id}`; labelled rehearsal path that hands over an owned fixture (gap 4). Progress by polling `GET /runs/{id}` with the bearer header; `EventSource` removed (gap 5). Backend result view mapped to the site's row shape in `api.js` only (gap 7). Report decisions mapped to the backend `Decision` model. |
| `hackathon Main Landing page/js/check.js` | Live: create the check on form submit, real handover link (shown shortened, copied in full), "Developer has submitted" asks the backend, rehearsal button, developer view when the page is opened with `#handover=` (capability removed from the address bar at once; also handled on `hashchange`). |
| `hackathon Main Landing page/js/report.js` | Live history only when this tab still holds the buyer token; decision payload carries `runId`. |
| `hackathon Main Landing page/css/app.css` | Layout for the rehearsal block and developer view. |

Not changed: `css/base.css`, `js/core.js` (shared files), `index.html`, `js/landing.js`, anything under `Project/tests/oracle`, `Project/benchmark`, `Project/spec`, `Project/contracts`.

## Decisions taken (please confirm)

1. **Gap 2: only `businessName` is sent.** UPI ID, receipt email, app link and repo link stay in the browser tab. The backend schema is unchanged. Open question 2 in the handoff (should the backend store them?) is still open.
2. **Rehearsal path.** App 1 maps to `fixture-upi-dev-hardcoded`, App 2 to `fixture-healthy`. The button and the result header say "Rehearsal · owned test storefront · Demo data · synthetic". The run is requested with `rehearsal: true` (5 s receipt window, which never counts toward the verdict, per the backend).
3. **Headline.** Derived locally from `required` rows only; if the backend's `headlineKey` is more cautious, the more cautious headline wins. Rows with `required:false` (R-01-restart, R-02-demo, R-05a, R-05c) are kept as `supportingRows` and are not shown in the buyer list.
4. **Quarantined evidence** (`evidenceQuarantined` / `comparisonQuarantined`) is mapped to BLOCKED / INCONCLUSIVE, never to pass or fail.

## Reproduction

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r Project/fixture/storefront/requirements.txt aiosmtpd numpy opencv-python-headless websocket-client jsonschema pytest httpx psutil
python -B -m Project.runner.api.run_server
```

Open `http://127.0.0.1:8787/check.html?mode=live`, fill the form with the synthetic values (`buyer-store@testupi`, `buyer-test@receipts.test`), choose App 1, press "Rehearsal: use AfterDev's own test storefront".

## Results

RESULTS_PLACEHOLDER

## Limitations and open items

- **Gap 6 not started.** The app link and GitHub repo typed by a buyer are never cloned or run.
- **Report page in a new tab** cannot load live history or post decisions: the buyer token is memory-only by design. It shows the result the check page saved in `sessionStorage` (the result, never a credential).
- **Rehearsal results have no R-02 row**: the backend only emits the non-counting `R-02-demo` in rehearsal mode. A full (non-rehearsal) run was not exercised from the browser.
- **"What your developer provides"** on step 02 still shows the original static example values; it marks them Received but does not show the submitted source.
- **R-01 flakiness under load (finding, not fixed):** the first browser rehearsal of `fixture-upi-dev-hardcoded`, run while the integration suite was also running, reported R-01 `REVERSE_GAP` (Copy A `ACKED_NOT_PERSISTED`). A repeat on the same build digest `a04713e0bd92` with nothing else running reported `BOTH_PASS`. Worth a look by the runner owner.
- **Credential hygiene during testing:** one throwaway local test capability was printed in the agent's tool output while testing the developer view. It was exchanged (consumed) immediately afterwards and was never written to a file.

## Next action

Review the PR. Decide open question 2 (store buyer fields or not). Then gap 6 with the app builders (`TARGET_APPS_SPEC.md`, `Project/runner/execution/sandbox.py`).

RETURN COMPLETE

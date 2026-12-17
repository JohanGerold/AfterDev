---
type: handoff
project: AfterDev
author: Claude (for Johan's teammate)
date: 2026-12-17
status: for review
---
# Handoff · Connect the new website to the AfterDev backend

[[Dispatch protocol]] · [[Handoff index]] · [[Architecture and Limitations Review]]

**Who this is for:** the teammate who will wire the new website (`hackathon Main Landing page/`) to the existing Python backend (`Project/runner/`) using their own Claude session.

**Read first, in this order:** `CONTRIBUTING.md` → `Project/runner/README.md` → `Project/runner/CLEAN_SETUP.md` → this note → `hackathon Main Landing page/BRIEF.md` (product rules the UI must keep).

**Base revision:** branch `afterdev/claude/site-and-handoff`, on top of `main` at `101b3cc`.

---

## 1. What is where

| Piece | Path | State |
|---|---|---|
| New website (landing, Check my app, report) | `hackathon Main Landing page/` | Static HTML/CSS/vanilla JS, no build step. Runs fully on its own in a **browser simulation** ("demo provider"). Live mode is opt-in with `?mode=live`. |
| Site ↔ backend client | `hackathon Main Landing page/js/api.js` (section "live provider", ~line 527) | Written against a *guessed* API. It does **not** match the real backend yet (see §3). |
| Check my app flow | `hackathon Main Landing page/js/check.js` | Form → handover link → live check → result. Collects business name, UPI ID, receipt email, **app link**, **GitHub repo link**. |
| Backend API | `Project/runner/api/` (`app.py`, `routes.py`, `models.py`, `run_server.py`) | FastAPI, binds `127.0.0.1:8787`, prefix `/api/v1`. |
| Job store and worker | `Project/runner/jobs/` | SQLite at `Project/runner/runtime/jobs.sqlite3`; worker runs paired executions. |
| Paired execution (Copy A / Copy B) | `Project/runner/execution/`, `observers/` | Builds one release twice, mail sink, payment-callback sink, restart census, QR decode. |
| Sources an operator allows | `Project/runner/intake/registry.py` | Built-in `fixture-*` sources (owned storefront with fault modes). External `local`/`git` sources can be registered but **cannot run yet** (see §3, gap 6). |
| Result evaluation (independent oracle) | `Project/tests/oracle/evaluate.py` | Do not change expected answers to match the runner; they are deliberately independent. |
| Target apps contract (App 1 tricky, App 2 clean) | `TARGET_APPS_SPEC.md` | Env vars, six endpoints, SMTP receipt, payment callback, README. |

## 2. How the real backend flow works (from `routes.py` + `jobs/store.py`)

1. `POST /api/v1/checks` (no auth) → `201` with `checkId`, `handoverId`, `buyerToken`, `developerToken`, `handoverCapability` (one-use, 1 hour).
   Body model `NewCheck` accepts **only** `businessName` (alias `name`). `extra="forbid"`, so any other field gives `422`.
2. Developer side: `POST /api/v1/handovers/exchange` with `{"capability": ...}` → fresh developer token.
   Then `PUT /api/v1/handovers/{handoverId}` (developer bearer) with `{sourceHandle, sourceRef, recipeId, agencyResourceNames}`. `GET /api/v1/sources` lists allowed handles.
3. Buyer starts a run: `POST /api/v1/checks/{checkId}/runs` (buyer bearer), body `{rehearsal, diagnostics, wave}`. Returns `409 "Developer handover is required"` until step 2 is done.
4. Progress: `GET /api/v1/runs/{runId}` (poll) or `GET /api/v1/runs/{runId}/events` (SSE, events are named `progress`).
5. Result: `GET /api/v1/runs/{runId}/result` → `404` until published. Evidence: `/pairs/{criterion}`, `/ledger`, `/segments/{digest}`.
6. Human records: `/checks/{id}/decisions`, `/disputes`, `/r04`.

Every endpoint except `POST /checks`, `/handovers/exchange` and `/spec/*` needs `Authorization: Bearer <token>`. **Any query string on `/api/v1/*` is rejected with 400** (`protect_tokens` middleware).

## 3. Gaps between the website and the backend (the actual work)

Verified by reading the code on 2026-12-17. Nothing below has been run end to end yet.

| # | Gap | Where | Suggested fix |
|---|---|---|---|
| 1 | **Cross-origin.** The site is served on its own port; the API has no CORS middleware, so the browser blocks every call. | `Project/runner/api/app.py` | Preferred: serve the new site from the backend so it is same-origin. In `create_app`, mount `PROJECT.parent / "hackathon Main Landing page"` at `/` instead of `viewer/codex-design`, and change `BASE` in `js/api.js` to `"/api/v1"`. Avoid a wildcard CORS policy. |
| 2 | **Create-check body rejected.** Site sends `target, scenario, businessName, buyerUpiId, receiptEmail, appUrl, repoUrl`; `NewCheck` forbids all but `businessName` → `422`. | `js/api.js` `liveRun`, `api/models.py` | Decide which fields the backend should store. Either extend `NewCheck` (validate UPI, email, https URL, github.com URL; keep the strict pattern style) and the `checks` table, or send only `businessName` for now. `target`/`scenario` belong to the simulation only. |
| 3 | **No bearer tokens.** `http()` never sends `Authorization`. All follow-up calls return `401`. | `js/api.js` `http()` | Keep `buyerToken` from the create response in memory only (not in `localStorage`, not in URLs), add it as a header. |
| 4 | **Handover step is fake in the site.** The "Developer has submitted" button only animates; the backend requires a real `exchange` + `PUT /handovers/{id}`, otherwise the run is refused with `409`. | `js/check.js` step 02, `js/api.js` | The handover link should carry `handoverCapability` **after `#`** (fragment, never sent to a server). Build a developer page (or a developer view in `check.html`) that exchanges the capability and submits the source handle from `GET /sources`. For the hackathon demo, a rehearsal path that submits a fixture source is acceptable if it is labelled as such. |
| 5 | **Progress stream can't authenticate and uses a named event.** `EventSource` cannot send headers, and the server emits `event: progress`, which `es.onmessage` never receives. | `js/api.js` `liveRun` | Simplest: drop `EventSource` and poll `GET /runs/{id}` with the bearer header (the code already has a polling fallback). Or read the stream with `fetch` + `ReadableStream`. Do not put the token in the query string (rejected, and leaks). |
| 6 | **Real apps by URL are not runnable yet.** The form now asks for an app link and GitHub repo, but the worker only executes `fixture` sources: external sources raise `"Registered external storefront requires the isolated execution provider"`. | `Project/runner/jobs/worker.py` ~line 65, `intake/registry.py` | This is the biggest piece. Register each real app as an operator `Source` (`kind="git"`, pinned commit, `recipe` = `node-store-v1` or `python-store-v1`), then implement the isolated (Docker) execution provider. See `TARGET_APPS_SPEC.md` and `Project/runner/execution/sandbox.py`. Never clone or execute an arbitrary URL typed by a buyer without isolation. |
| 7 | **Result shape not verified.** Site's `normalizeResult` expects `rows[]` with `baseline`, `clientOnly`, `comparison`, `manual`, `pending`, `explanation`, plus `buildDigest`, `observedUtc`, `provenanceTier`, `limitations`. The backend view also has `rows`, but field names were not compared one by one. | `js/api.js` `normRow`/`normalizeResult`, `jobs/store.py` `result()` | Run one fixture check and compare the JSON with `normRow`. Map fields in `api.js`, not in the backend view. |

## 4. Suggested order of work

1. Set up the backend from `CLEAN_SETUP.md` and confirm `http://127.0.0.1:8787/api/v1/spec/verdict-map` returns JSON.
2. Gap 1 (same-origin), then gap 3 (tokens), then gap 2 (create body).
3. Gap 4 with a **fixture** source, and gap 5 (polling). Now `check.html?mode=live` can run a full fixture check end to end.
4. Gap 7: make the result page render the live result.
5. Gap 6: real App 1 / App 2 through the isolated provider. Coordinate with the app builders (`TARGET_APPS_SPEC.md`).

## 5. How to check it

```powershell
python -B -m Project.runner.api.run_server
```

```powershell
pytest -q Project/tests/integration/
```

```powershell
python Project/tests/check_contract.py
```

Then open `http://127.0.0.1:8787/check.html?mode=live` (after gap 1), fill the form and run a check. Without `?mode=live` the site uses the in-browser simulation, which is useful for UI work only.

## 6. Rules to keep (from `BRIEF.md` and `CONTRIBUTING.md`)

- Work on a branch `afterdev/<name>/<task>`, open a pull request, never push to `main`.
- Don't edit `Global/Task board.md`, `Global/Decision log.md`, `Global/Handoff index.md`. Put your return note in `Global/Handoffs/Claude/` with a unique name.
- Site code: no `innerHTML`/`insertAdjacentHTML`/`eval`/inline `on*` attributes. Build DOM with `AD.el` and `textContent`.
- Never ask for, store or echo passwords, API keys or tokens. The form clears anything that looks like one, including inside the app/GitHub links.
- Never show "Verified", "Safe to pay", "Approved", "Guaranteed" or trust scores. Only the four buyer headlines in `BRIEF.md`. Findings are repair requests, not accusations. Status is never shown by colour alone.
- AfterDev never moves money.
- Don't change oracle expectations to match runner output.

## 7. Recent website changes (context)

- Main page: revised by ChatGPT (Codex) after Johan's video review. Not changed by Claude.
- Check my app (Claude, 2026-12-17, from Johan's video review): removed the demo/synthetic labels, the step bar, the scenario dropdown and the link-fragment barcode; added app link and GitHub repo fields; live check is black instead of blue; result is in plain English with technical details folded into an optional section. The simulation still picks the first trap for App 1 because the scenario picker was removed.

## 8. Open questions for Johan

- Which two real apps (names, repos, pinned commits) should replace the App 1 / App 2 "UrbanCraft" cards?
- Should the backend store the UPI ID, receipt email, app link and repo link, or only use them for the run?

RETURN COMPLETE

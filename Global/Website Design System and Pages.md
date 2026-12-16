---
type: design
project: AfterDev
date: 2026-12-16
status: READY_FOR_HUMAN_REVIEW
---
# Website Design System and Pages

[[Start Here]] · [[Reviewer experience]] · [[Architecture and Limitations Review]] · [[A1 - Import and explain JSON]] · [[A2 - Show history and disputes]] · [[Limitations register]] · [[Task board]] · [[Handoff index]]

Dispatch: [[20261216-003-DESIGN-Claude]] · [[20261216-004-STARTUP3D-Claude]]

Authors:
- **6-Page Functional UI Design & 3D Flagship Startup Redesign:** [[Claude home|Claude]] (`claude-sonnet-5-5`, High for Pages `01`–`06` and XHigh for the 3D scroll-driven startup site `index.html` + `startup.css` + `startup.js`; official `frontend-design` plugin + `emil-design-eng`, `animate`, `web-design-guidelines`, `accessibility` skills)
- **Live Chrome DevTools QA, Visual Critique & Applied Improvements:** [[Antigravity home|Antigravity]] (Gemini 4 Neon, High / XHigh)

> **Prototype & synthetic data notice:** All 6 pages live as runnable static HTML, CSS, and JavaScript under `Project/viewer/design/` (open `Project/viewer/design/index.html` in any browser—no build step, server, or paid API required). All names, digests, and timing metrics shown in the built-in scenarios are clearly labelled **UI Design Prototype · Synthetic Data**. Tasks `C1`, `D1`, and `A1` remain `OPEN` on [[Task board]] until human review.

---

## 1. Visual Design System

Built around a calm, high-trust **"software home inspection"** editorial style (evolved from `Project/reference/AfterDev-Lab.html`) so non-technical founders can read a handover report in five seconds without dark-mode clutter or fake percentage trust scores.

| Token Group | Values | Purpose |
|---|---|---|
| **Canvas & Surfaces** | Paper `#f6f5ef` / `#faf9f5`, Surface `#ffffff`, Hairlines `#dce1dd` / `#c6cfca` | Warm paper backdrop with crisp white report cards so long handover reviews feel calm and legible. |
| **Ink & Brand** | Deep forest-slate ink `#102b2a` / `#143432`, Secondary slate `#4c615e`, Brand anchor `#103735`, Accent lime `#b9f07a` | High-contrast dark ink on light paper; lime is reserved strictly for primary CTAs, dark-surface focus rings, and the "Human-only decision" badge. |
| **Semantic Status** | Pass `#125938` on `#e3f6ea`, Fail/Gap `#9a2c15` on `#fde8e1`, Blocked/Warning `#7d4a08` on `#fef3c7`, Simulation `#334e52` on `#e8eff0` | Status is **never color alone**—every badge combines a glyph, color tint, and explicit text label. |
| **Typography** | Serif (`Newsreader`, `Georgia`) for buyer questions; UI sans (`Inter`, `system-ui`) for explanations; Monospace (`JetBrains Mono`, `ui-monospace`) for IDs, hashes, windows, and timestamps | Immediately separates human questions from technical proof. |
| **Security & Guardrails** | Zero `.innerHTML` / `outerHTML` / `document.write` on dynamic data (`textContent` only); strict client-side JSON parser rejecting BOM, duplicate keys, `NaN`/`Infinity`, unsafe integers, and trailing-newline IDs | Directly mitigates `L20` (unverified/hostile imports) and `L19` (no payment automation, no fraud accusations, never displays an automated `VERIFIED` badge). |

### Flagship 3D Scroll-Driven Startup Site (`Project/viewer/design/index.html`, `startup.css`, `startup.js`)

The homepage was upgraded from a design hub into a **full 60fps startup launch site** built on a dark obsidian-forest cinema palette (`#071413` / `#0b1f1e`) transitioning into warm editorial paper contrast bands (`#f6f5ef`) and seamlessly connecting into all 6 functional app workspaces (`01`–`06`):

1. **4-Chapter Apple-Style Scroll-Scrubbed 3D Cinema Stage (`ScrollFrameEngine`):**
   - **Drop-In Meshy AI / Google Flow Frame Scrubber:** Automatically detects `Project/viewer/design/frames/manifest.json` (generated in one command via `python Tools/extract_frames.py video.mp4`) and scrubs WebP frames smoothly at 60fps synced to scroll progress.
   - **Live Procedural 3D Twin-Vault Engine (Works Immediately Offline):** Until video frames are dropped in, renders a real-time 3D projected twin-vault scene (DPR-capped `<= 2`, `IntersectionObserver`-paused when offscreen, full `prefers-reduced-motion` fallback) across 4 interactive chapters:
     - *Chapter 1 (`01 The demo`):* Unified emerald 3D storefront monolith with smooth payment & receipt rings.
     - *Chapter 2 (`02 Dev leaves`):* Monolith fractures into Copy A (agency connected) vs. Copy B (buyer only) as crimson UPI streams divert to `dev-agency@testupi` and Copy B goes dark.
     - *Chapter 3 (`03 Independent check`):* Floating 3D Verification Prism scans both copies from outside (`CLIENT_GAP` · `PAYEE_MISMATCH` · `0 RECEIPTS`).
     - *Chapter 4 (`04 Proof`):* Buyer credentials reconnect, both towers glow emerald in parity, and an append-only hash chain seals beneath them.

![Chapter 1: 3D Startup Hero — The demo always looks perfect](Design%20Assets/00-startup-beat1-hero.png)
![Chapter 2: 3D Split — Then your developer leaves](Design%20Assets/00-startup-beat2-split.png)
![Chapter 3: 3D Independent Verification Prism](Design%20Assets/00-startup-beat3-prism.png)
![Chapter 4: 3D Parity — Proof before you pay](Design%20Assets/00-startup-beat4-proof.png)

2. **Real Cited Industry Threat Data & 4 Handover Nightmares (`#threat`, `#anatomy`):**
   - High-stakes founder urgency (*"What if you paid before running this?"*) backed strictly by **4 published real-world sources** (with animated counters and an explicit footnote stating these are industry benchmarks, not AfterDev customer metrics):
     - **`$3.04B`** lost in 2025 to BEC / vendor payment redirection across 24,768 cases (~`$123,000` avg; `$20.8B` total cybercrime) — *FBI IC3 2025 Annual Report*.
     - **`69%`** of software projects miss targets (`50%` challenged, `19%` failed) — *Standish Group CHAOS Report*.
     - **`13,516`** reported digital/card & internet payment fraud cases in India in FY 2024–25 (`56.5%` of bank fraud volume, `₹520 crore`) — *Reserve Bank of India (RBI) Annual Report FY 2024–25*.
     - **`45% / 56%`** average large IT build cost overrun / value shortfall, with `17%` threatening survival — *McKinsey & Company*.
   - Followed by the 4-card **Anatomy of a Handover Nightmare** showcase (`PAYEE_MISMATCH`, `CLIENT_GAP`, `FAKE_SUCCESS`, `VOLATILE_STORE`).

![Published Threat Data — What if you paid before running this?](Design%20Assets/00-startup-threat-stats.png)
![Anatomy of a Handover Nightmare — Four traps that pass every demo](Design%20Assets/00-startup-anatomy-traps.png)

3. **Interactive "The Morning After Handover" UPI QR & Trap X-Ray Simulator (`#trap`):**
   - Visitors toggle between **"During agency demo"** (all green) and **"The morning after payment"** across all 4 handover traps (`Hardcoded Dev UPI VPA`, `Hidden Agency Mail Fallback`, `Fake Success Screen`, `RAM-Only Storage`, plus `Clean Handover-Ready Build`).
   - Live AfterDev X-Ray decodes `upi://pay?pa=...`, highlights `dev-agency@testupi` in crimson (`PAYEE_MISMATCH`) against expected `buyer-store@testupi`, compares Copy A vs. Copy B independent sink receipts and restart survival, and links straight into Page 4 (`04-handover-report.html`) and Page 3 (`03-paired-run.html`). Synthetic VPAs only; zero real funds.

![Interactive UPI QR Handover Trap and Live AfterDev X-Ray](Design%20Assets/00-startup-upi-xray.png)

4. **Product Suite Bento Grid (`#suite`):** Interactive overview linking into all 6 functional AfterDev workspaces below, upgraded with a cohesive dark obsidian-forest navigation shell.

![Product Suite Bento linking all 6 functional workspaces](Design%20Assets/00-startup-product-suite.png)

---

## 2. Page-by-Page & Function-by-Function Guide

### Page 1 — Overview & Project Setup (`Project/viewer/design/01-overview-setup.html`)

![Page 1: Overview and Project Setup (Desktop)](Design%20Assets/01-overview-setup-desktop.png)

**Purpose:** The starting room before any test runs. It tells the buyer, agency, and reviewer *what exact software release is being inspected*, *which test environments are authorized*, and *what setup items are still missing*—while also providing a drag-and-drop JSON importer for M1.

**What each section & function does:**
- **Active Project & Release Build Cards (Section A):** Displays the project name, milestone (`M03 · Order confirmations`), named buyer/agency contacts, criteria in scope (`R-01`–`R-04`), whether an independent reviewer is named yet (`! NOT YET NAMED`), and the pinned `sha256` build digest with a one-click **Copy digest** button.
- **Authorized Test Environments Table (Section B):** Lists the exact environments permitted for testing (`rehearsal-copy-a`, `rehearsal-copy-b`, `handover-staging`), who owns each, allowed synthetic data rules, account scope, non-wrapping expiry/deletion dates, and approval status.
- **Interactive Setup Checklist (Section C, Left):** Live checkbox list with a progress bar (`1 of 6 done`), named owner per item, due date, and overdue warning pills (`OVERDUE · 1 DAY`) so missing prerequisites are visible before handover.
- **No-Credentials Guardrail Tester (Section C, Right):** Live text field demonstrating the security rule against pasting secrets—if someone pastes an API key, token, or password-like string, the UI refuses it immediately without echoing the secret back.
- **Drag-and-Drop JSON Pair Importer (Section D):** Accepts one or multiple v1.0 JSON files via drag-and-drop or file picker (plus one-click built-in valid and malformed test samples). Runs the strict client-side validator, displays either a valid summary card with a direct **"Open in Handover Report"** link or a red **Quarantine** card listing exact parser/schema errors.

---

### Page 2 — Acceptance Agreement & Checklist Builder (`Project/viewer/design/02-agreement.html`)

![Page 2: Acceptance Agreement and Checklist Builder (Desktop)](Design%20Assets/02-agreement-desktop.png)

**Purpose:** Solves the *"client doesn't know what a finished app looks like"* problem (`L01`, [[Acceptance agreement]]). Turns a vague one-sentence buyer wish into a signed, measurable, versioned contract that both buyer and agency approve before testing.

**What each section & function does:**
- **Plain-English Request → 8 Clarifying Questions (Section A):** Shows the buyer's original quote (*"Customers should get an email after purchase"*) paired with a summary of the **4 resulting testable criteria** (`R-01`–`R-04`) on the left, and the 8 concrete clarifying questions & agreed answers on the right (qualifying purchases, time window, exact fields, duplicate rule, buyer-owned sender, test inbox, control proof, and blocked-observer rule).
- **Expandable Criteria List `R-01` to `R-04` (Section B):** Interactive `<details>` accordions showing the exact measurement rule and failure/unresolved condition for Persistence (`R-01`), Receipt (`R-02`), Export (`R-03`), and Clean Deployment (`R-04`).
- **Interactive Revision Selector & Live Diff Viewer (Section C):** Lets users switch between `R-02 v1 (120 s pilot criterion)` and `R-02 demo-v1 (5 s demo rehearsal)`—explicitly warning that a 5-second demo pass can *never* satisfy the 120-second milestone rule—and includes an **Inspect diff** toggle showing line-by-line differences.
- **Deliberate Exclusions & Dual Sign-Off (Sections D–E):** Lists what the agreement explicitly does *not* cover (e.g., real production inbox spam placement, subjective email branding) and provides an interactive **Dual Sign-Off** preview (Client + Agency approval toggles that flag revision mismatches) plus a **Request change** dialog that appends new change requests without overwriting the approved version.

---

### Page 3 — Paired Run Monitor & Live Controls (`Project/viewer/design/03-paired-run.html`)

![Page 3: Paired Run Monitor and Live Controls (Desktop)](Design%20Assets/03-paired-run-desktop.png)

**Purpose:** Shows *how* AfterDev proves operational independence in real time: running the **exact same build** across two isolated copies side by side while varying only the resource set.

**What each section & function does:**
- **Synced 6-Scenario Switcher (Top):** Symmetrical 3×2 grid synced across Pages 3, 4, and 5 (`02 CLIENT_GAP`, `01 BOTH_PASS`, `08 INCONCLUSIVE · CLIENT-ONLY FAILED`, `09 INCONCLUSIVE · CLIENT-ONLY PASSED`, `05 BLOCKED / BLOCKED`, and `MALFORMED IMPORT`).
- **Shared Artifact Lock Banner:** Deep-forest banner pinning the identical `sha256` build, plan, and invariant environment digests shared by both copies, with a one-click **Copy digest** button.
- **Interactive Live Controls (Section A):**
  - *Row 1:* Full-width **Application build** selector (`Build A: fallback`, `Build B: client-only`, `Build C: fake success screen without sending`) paired with a **Manifest drift** toggle (simulates uncontrolled mid-run drift).
  - *Row 2:* Three independent toggles—**Client mail sender** (Connected/Disconnected), **Reader · Copy A** (Healthy/Unavailable), and **Reader · Copy B** (Healthy/Unavailable)—so users can trigger genuine one-sided observer failures (`E07`, `06–09`) and fake-success catches (`L03`, `E05`).
  - *Execution Buttons:* **Step ▸**, **Run all**, **Simulate timeout**, **Cancel run**, and **Reset**, updating both lanes and the clock live.
- **Two Isolated Execution Lanes (Section B):** Side-by-side cards for **Copy A (Baseline · Agency access available)** and **Copy B (Client-only · Agency access removed)** showing each copy's separate isolated sink (`sink-A :7101` vs `sink-B :7102`), separate independent reader process, direct positive-control probe status, what the app's screen claimed vs. actual sink receipt count, and step-by-step phase progress.
- **Monotonic Clock, Window `W` / Horizon `H` & Result Panel (Sections C–D):** Visual progress bar tracking elapsed time across `[0, W]` (`5 s`) and late horizon `(W, H]` (`12 s`), step list, and a Result panel that turns completed runs into a direct **"Open in Handover Report"** link (while ensuring timeouts, cancellations, and manifest drift never produce fake paired verdicts).

---

### Page 4 — Milestone Handover Report · M1 Hero (`Project/viewer/design/04-handover-report.html`)

![Page 4: Milestone Handover Report — M1 Hero (Desktop)](Design%20Assets/04-handover-report-desktop.png)

**Purpose:** The centerpiece buyer screen (`A1`). Designed so a non-technical founder understands within five seconds whether the software works without the agency, whether the milestone is ready for handover, and who needs to act next.

**What each section & function does:**
- **Scenario Switcher + Local JSON Importer Bar (Top):** Symmetrical 3×2 switcher with an inline **Import JSON file…** button in the header bar so a reviewer can either demo all 6 built-in states or drop in a real v1.0 JSON file from disk.
- **5-Second Buyer Verdict Hero & "Who Acts Next" Card:** Leads with the core question (*"Will the store still send receipts after the agency leaves?"*), a large editorial serif answer (*"Not in this rehearsal."*), plain-English summary, permissible legal-safe statement, and a dark forest **"Who acts next"** action box naming exact responsibilities for Agency Developer, Client Administrator, and Reviewer.
- **Milestone Readiness Banner:** Immediate visual signal (*Not ready for handover* / *Rehearsal passed — pilot checks still pending* / *Inconclusive — confirmed failure preserved*) paired with explicit non-accusation copy (*"Treat it as a repair request: this report cannot say why, and says nothing about anyone's intent"*).
- **4-Tier Provenance Card & Inline Preview Chips:** Displays the strictly derived provenance tier (`SIMULATION`, `SUMMARY ONLY`, `LEDGER-CONSISTENT`, or `REVIEWED`—never automated `VERIFIED`) across a 4-step visual ladder, with compact inline preview chips (`Derived` · `Ledger-consistent` · `Reviewed`) so reviewers can inspect how higher tiers render while displaying a clear `DESIGN PREVIEW` badge.
- **Side-by-Side Comparison Cards (Section B):** Copy A (Baseline) vs. Copy B (Client-only) with outcome pills, observer health pills, plain-English *"What we saw"*, recorded reason, correlation ID, profile digest, evidence IDs, and **side-specific `INCONCLUSIVE` preservation callouts** so `CLIENT-ONLY FAILED` (`08`) is never buried as neutral.
- **What Remains Untested (Section C) & Technical Proof Drawer (Section D):** Explicitly lists out-of-scope or untested checks (e.g., `R-01`, `R-03`, `R-04`, 120-second pilot window, real production email) with responsible owners, followed by collapsible `<details>` drawers for digests, limitations, and a link to Page 5.
- **Human-Only Acceptance Decision Panel (Section E):** Visually separated by a dashed forest border and lime `HUMAN-ONLY DECISION` pill. Lets the buyer practice recording *Accept*, *Defer*, or *Accept with named exceptions* + reasoning in an append-only demo log—explicitly confirming that a human exception never turns a failed check green and never triggers automated payment.

---

### Page 5 — Evidence Detail & Technical Proof Inspector (`Project/viewer/design/05-evidence-detail.html`)

![Page 5: Evidence Detail and Technical Proof Inspector (Desktop)](Design%20Assets/05-evidence-detail-desktop.png)

**Purpose:** The deep-dive verification screen for developers, QA reviewers, and auditors (`A1` / `L02` / `L04` / `L05` / `L12`). Exposes every raw technical detail behind the buyer's summary and explicitly flags what is missing when viewing a summary-only file.

**What each section & function does:**
- **Identity & Correlation Table (Section A):** Displays the pair-file `correlationId`, 128-bit attempt correlation ID, sink/writer lifecycle ID (`sink-A-7101 · wl-a7d013`), and evidence ID for both copies—highlighting that attribution matches on exact `correlationId` only (so misdirected copies are caught).
- **Anchor, Window `[0, W]` & Late Horizon `H` Timing Axis (Section B):** Visual timeline plotting the acceptance anchor `[A_lo, A_hi]`, clock tolerance `ε`, `perf_counter_ns` clock domain, window `[0, W]`, hatched late horizon `(W, H]`, exact arrival markers (`Δmin`, `Δmax`, `IN_WINDOW` / `LATE` / `BOUNDARY_AMBIGUOUS`), continuous observer coverage bars, and an event-key table (`sinkInstanceId · writerLifecycleId · sequenceNo`).
- **Positive Controls & Observer Health Matrix (Section C):** Breaks down all four health conditions per profile: pre-submission direct control probe, continuous writer sequence, bounded coverage gap, and closing control + final read.
- **Canonical Manifest Diff & Allowed-Diff Verification (Section D):** Shows pre-run vs. post-run manifest parity (`artifact`, `environment`, `profileDigest`) with a terminal-style diff highlighting declared allowed differences vs. unauthorized drift.
- **Sink-Authored Sealed Journal Segments & Record Availability (Section E):** Lists the SHA-256 digests of raw sink-authored files (proving the runner did not self-grade) and a record-availability checklist explaining exactly which missing records prevent a file from reaching `LEDGER-CONSISTENT` or `REVIEWED`.
- **Quarantine Inspector & Copyable Reproduction Commands (Sections F–G):** Renders structured quarantine error lists for malformed imports or manifest drift, plus copyable CLI commands explicitly tagged `EXISTS TODAY` (e.g., `python Project/tests/check_contract.py`) vs. `PROPOSAL · NOT IMPLEMENTED`.

---

### Page 6 — History, Disputes & Resource Control Inventory (`Project/viewer/design/06-history-inventory.html`)

![Page 6: History, Disputes and Resource Control Inventory (Desktop)](Design%20Assets/06-history-inventory-desktop.png)

**Purpose:** Covers M2 auditability and real-world handover governance (`A2`, `L06`, `L19`, `L21`, `L23`). Proves that adverse findings can never be erased and clarifies who *truly* controls and pays for every service behind the app.

**What each section & function does:**
- **Two Accessible ARIA Tabs:** Keyboard-navigable tabs switching cleanly between **History & disputes** and **Resource control inventory**.
- **Offline Checkpoint Custodian Banner & Chain Status Cards (Tab 1, Top):** Shows the named external custodian holding the offline head hash outside the workspace (preventing silent wholesale chain rewrites), alongside live status cards for **Chain integrity**, **Head hash (with Copy button)**, and **Offline checkpoint match**.
- **Interactive Filter Chips, "Verify chain" & "Raise an objection or request a retest" Dialog (Tab 1):**
  - Filter the timeline by `All`, `Runs`, `Clarifications`, `Exceptions`, `Invalidations`, or `Retests`.
  - **Verify chain** recomputes real SHA-256 hashes (via Web Crypto `crypto.subtle`) across every entry and verifies linkage back to `genesis` and the checkpoint head.
  - **Raise an objection or request a retest** opens a native `<dialog>` modal that **appends** a brand-new hash-chained entry referencing the original record—demonstrating live that Entry `#1` (`ORIGINAL ADVERSE RECORD · PRESERVED`) is never edited or overwritten.
- **Resource Control Inventory Table (Tab 2):** Separates 6 distinct governance columns across Email Sender, Primary Database, Domain/DNS, and App Hosting: **Declared Owner**, **Demonstrated Operator**, **Recovery Control**, **Billing Payer**, **Last Review**, and **Unknowns / Gaps**—directly preventing the `L21` trap where a client pays the bill while only the agency can recover the account. Includes an **"Only rows needing attention"** filter toggle and stacks into mobile cards while preserving accessible `<table>` semantics.

---

## 3. Antigravity Visual Critique & Applied Improvements

Claude's initial prototype (`claude-sonnet-5-5`, High) ran with **zero JavaScript console errors**, passed `node --check`, and had zero unsafe DOM sinks (`innerHTML`, `document.write`, inline `style=`). Live headless Chrome rendering at **1440px desktop**, **1260px laptop**, and **narrow mobile** exposed **7 concrete visual and layout defects**, all of which Antigravity fixed and visually re-verified:

| # | Defect Found in Live Chrome Render | Applied Fix | Verified After Re-Render |
|---|---|---|---|
| 1 | **Duplicate `1, 2, 3` numbering** in the `index.html` Rules section (two separate `<ol>` lists both reset the CSS counter). | Merged into a single `<ol class="rules rules--2col">` 2-column grid. | Numbered cleanly `1` through `6` across two balanced columns. |
| 2 | **5+1 and 4+2 orphan cards** in the 6-scenario switcher on Pages 3, 4, and 5, plus an awkwardly floated `Import JSON file…` button on Page 4. | Switched `.switcher .opts` to a symmetrical **3×2 grid** on desktop (`2×3` tablet, 1-col mobile) and moved `Import JSON file…` into a crisp top `.toolbar-head` bar on Page 4. | Balanced 3×2 grid with zero orphan cards on Pages 3–5. |
| 3 | **4+1 orphan control & clipped build dropdown** (`A · Uses whichever mail acco▾`) in Page 3 Live Controls. | Restructured into `.controls-row-top` (wide Application build select + Manifest drift) and `.controls-row-switches` (3 equal toggles). | Full build names visible with zero truncation and zero orphans. |
| 4 | **Bulky tier-preview `<select>` dropdown** inside Page 4's hero Provenance card pushing the Side-by-Side Comparison cards below the fold. | Replaced the dropdown with compact inline preview chips (`Derived` · `Ledger-consistent` · `Reviewed`) inside the Provenance header bar + an explicit `DESIGN PREVIEW` pill when previewing mock tiers. | Reclaimed ~115px of vertical space above the comparison cards while keeping mock previews unmistakable. |
| 5 | **Mid-date wrapping** (`2027-01-` / `22`) in Page 1's Authorized Test Environments table. | Stacked expiry and deletion dates cleanly on two `nowrap` mono lines (`2027-01-15` / `del 2027-01-22`). | Crisp, aligned dates with zero awkward wrapping. |
| 6 | **Large empty vertical void** under the buyer's quote on Page 2 (`02-agreement.html`). | Added a balanced bottom mapping panel (*"Becomes 4 testable criteria"* with `R-01`–`R-04` chips) inside the quote card. | Visually balanced left/right columns with immediate educational value. |
| 7 | **Grid/mobile horizontal overflow risks** (bare `1fr` tracks without `minmax(0, 1fr)`, `<fieldset>` min-inline-size, and wide event labels on narrow screens). | Added `overflow-x: clip` on `body`, `min-inline-size: 0` on `fieldset`, converted all bare `1fr` tracks to `minmax(0, 1fr)`, preserved `.nav-toggle` auto-width on mobile, and constrained Page 5 mobile axis labels. | Re-verified cleanly on narrow mobile (`516px`, `<= 520px` breakpoint) across Pages 4, 5, and 6 with crisp header `Menu` button and zero clipped prose. |
| 8 | **3D startup `[data-reveal]` blank-section risk on direct `#hash` navigation & tall screens** (`threshold: 0.1` + uncapped `100vh` stage height). | Added synchronous bounding-rect reveal + `hashchange` / `scroll` safety pass in `startup.js` (`threshold: 0.01`, `rootMargin: 80px`), capped `--sx-vh` (`min(100svh, 1080px)` desktop / `840px` mobile), and called `measure()` on offscreen `IntersectionObserver` re-entry. | Verified `#threat`, `#anatomy`, `#trap`, `#suite` render immediately on jump and zero overflow (`1425/1440` desktop, `390/390` mobile). |
| 9 | **Dark X-Ray table header white bleed & wrapped UPI badge** (`.sx-xtable thead` inherited light-mode `styles.css` background + `nowrap` causing column collision; red `dev-agency@testupi` badge split across lines). | Explicitly set `.sx-xtable thead th` to dark transparent background with `white-space: normal`, styled `.sx-uri .bad/.good` as `inline-block; white-space: nowrap;`, adjusted mobile 3D `cam.cy` (`0.37` → `0.31`), and tightened Chapter 4 seek target (`0.975` → `0.92`). | Re-verified live in headless Chrome CDP across all 4 3D chapters, the live X-Ray card, and `390×844` mobile hero. |

---

## 4. Files Created & Next Step

- **3D Startup Flagship & Interactive 6-Page Sandbox:** `Project/viewer/design/` (`index.html`, `startup.css`, `startup.js`, `01-overview-setup.html`–`06-history-inventory.html`, `styles.css`, `app.js`)
- **Meshy AI / Google Flow Frame Extractor:** `Tools/extract_frames.py` (drop MP4 → outputs `Project/viewer/design/frames/frame_*.webp` + `manifest.json` auto-loaded by `ScrollFrameEngine`)
- **Target App Handover Contract for Friends 2 & 3:** `TARGET_APPS_SPEC.md` and [[Target App Handover Spec]]
- **Obsidian Visual Snapshots:** `Global/Design Assets/` (`00-startup-beat1-hero.png`–`00-startup-product-suite.png` plus `01-overview-setup-desktop.png`–`06-history-inventory-desktop.png`)
- **Next step:** Friends 1, 2, and 3 can start immediately from the 4 GitHub Issues on `JohanGerold/AfterDev` + `TARGET_APPS_SPEC.md`. Drop your Meshy AI / Google Flow MP4 into `Tools/extract_frames.py` whenever ready, and review the remaining open policy decisions in [[Architecture and Limitations Review]] before starting `C1` / `D1` / `A1`.

---

## 5. Codex Web Design (Video-Driven WebGL2 Alternative)

Following the human project lead's request to explore a darker, hardware-WebGL2 obsidian + molten-orange direction inspired by 4 uploaded reference videos, [[Codex home|Codex]] (`gpt-6.3-astra` High, [[20261216-005-CODEXWEB-Codex]]) built a standalone flagship landing page at `Project/viewer/codex-design/index.html` that links cleanly into Pages `01`–`06` above while leaving `Project/viewer/design/` untouched for comparison.

- **Full documentation, frame-by-frame video analysis, live WebGL2 screenshots, and side-by-side comparison:** [[Codex Web Design]]

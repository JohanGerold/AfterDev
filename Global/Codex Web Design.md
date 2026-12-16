---
type: design
project: AfterDev
date: 2026-12-16
status: READY_FOR_HUMAN_REVIEW
dispatch: 20261216-005-CODEXWEB-Codex
---
# Codex Web Design

[[Start Here]] · [[Website Design System and Pages]] · [[20261216-005-CODEXWEB-Codex]] · [[Target App Handover Spec]] · [[Architecture and Limitations Review]] · [[Task board]] · [[Handoff index]] · [[Decision log]]

> **Status:** `SIMULATION · VISUAL DESIGN PROTOTYPE` — Built by [[Codex home|Codex]] (`gpt-6.3-astra`, `model_reasoning_effort="high"`) from Antigravity's frame-by-frame analysis of 4 user-uploaded reference videos, then visually inspected and polished by [[Antigravity home|Antigravity]] via live hardware-WebGL2 Chrome CDP. All 6 interactive app screens under `Project/viewer/design/` remain untouched for side-by-side comparison. Implementation tasks `C1`–`G1` remain `OPEN` on [[Task board]].

---

## 1. Frame-by-Frame Video Reference Analysis

Before dispatching Codex, Antigravity extracted 48 evenly spaced frames (12 keyframes per video) into 4 labeled 4×3 contact sheets and analyzed every lighting, material, layout, and motion motif across the 4 reference reels:

| Reference Video | Visual DNA Extracted Frame-by-Frame | Direct AfterDev Translation in `Project/viewer/codex-design/` |
|---|---|---|
| **Video 1 — Gcore ("Inference at the Edge", 46.5s)** | Pitch obsidian canvas (`#040406`) + blazing volumetric solar eclipse corona (`#FF5500`–`#FFB36B`); stark pure `#FFFFFF` editorial contrast sections with scroll-darkening kinetic typography; rotating dotted globe inside a volcanic halo; rounded obsidian CTA card lit from below by a curved incandescent orange-white horizon. | Hero solar eclipse & volumetric rays (`#top`), pure-white `#risk` section with scroll-activated kinetic headline and rotating WebGL2 dotted globe (`#earth`), and the bottom `.horizon` molten-light CTA card (`#workspaces`). |
| **Video 2 — RedSun SaaS Scroll Lighting (22.58s)** | Floating translucent obsidian pill navbar with white pill CTA; perspective-tilted dark glass SaaS dashboard rising and flattening smoothly on scroll; diagonal warm-amber cursor spotlight illuminating dark bento glass cards; centered glossy metallic 3D shield encircled by rotating glowing amber rings. | Fixed floating glass pill header, scroll-flattening 3D `Live Handover Dashboard` (`.dashboard`), pointer/scroll-driven amber spotlight cards (`.lit .glass`), and WebGL2 metallic Security Shield inside 4 glowing rings (`#shield`). |
| **Video 3 — A2B Finance 3D Containers (6.0s)** | Heavy corrugated dark-titanium 3D rectangular containers floating in deep space with warm volcanic rim reflections and a glossy reflective chrome/amber orb orbiting through the stack. | Sticky 4-chapter `3D Split` showcase (`#split`, `#stack`): four corrugated titanium service vaults (`UPI`, `MAIL`, `DATA`, `AUTH`) orbited by a reflective chrome orb that visibly shear apart with crimson underglow on `02 Developer leaves`. |
| **Video 4 — Cryptolink Spline 3D (16.3s)** | Crisp geometric sans typography (`Space Grotesk` + `Plus Jakarta Sans` + `JetBrains Mono`); vertical incandescent orange laser-slit beam transforming glossy 3D beveled metallic emblems from cold brushed titanium on the left to molten amber-gold on the right; central glowing beveled 3D amber verification cube sitting over a horizontal scrolling protocol belt. | Hero laser-slit WebGL2 emblem portal (`SQL`, `AUTH`, `PROOF`, `₹ UPI`, `SMTP` on `#solar`) and the beveled glowing amber Verification Cube (`#cube`) over the continuously scrolling protocol belt (`UPI QR · SMTP · SQLite · SHA-256 · R-01 · R-02 · R-05 · PAYEE CHECK`). |

---

## 2. Live Rendered Walkthrough & What Every Section Does

Open `Project/viewer/codex-design/index.html` directly or over a local static server (`python -m http.server`). Every link into the 6 interactive workspaces connects cleanly to `../design/01-overview-setup.html` through `../design/06-history-inventory.html`.

### Section 1 — Hero: Laser Transformation Portal, Solar Eclipse & Rising 3D Dashboard (`#top`)

![Codex Hero: Obsidian Eclipse and Laser Portal](Design%20Assets/codex/01-codex-hero.png)

![Codex Hero Dashboard Rising on Scroll](Design%20Assets/codex/01b-codex-hero-dashboard.png)

- **Floating Pill Navbar:** Fixed translucent obsidian bar (`backdrop-filter: blur(18px)`) with the custom orange slash-mark AfterDev emblem, anchor links (`The Risk`, `3D Split`, `UPI Trap`, `Workspaces`), pure-white `Inspect a Build →` CTA pill, and mobile drawer menu below `820px`.
- **Headline & Value Proposition:** High-impact founder hook (*"Your agency demo passed. Will your app survive tomorrow?"*) explaining paired agency-connected vs. buyer-only execution before the final milestone payment, paired with `Inspect a Build →` (solar-orange CTA) and `Test the UPI Trap ↓` buttons.
- **Google Flow 3D Scroll Cinema (`#flow`) & Native WebGL2 Toggle (`#solar`):** Auto-loads the **96-frame `1280×720` WebP scroll sequence** (`Project/viewer/codex-design/frames/frame_0001.webp`–`frame_0096.webp`, `4.97 MB` total) extracted from our Google Flow (`Veo 3.1 - Lite`, 10 credits) 3D video (`Metallic_cube_splitting_open`). As the user scrolls, the brushed dark-titanium monolith splits via a vertical incandescent amber laser to reveal a suspended glowing core prism, using damped 60fps scroll interpolation and full background preloading with seamless obsidian edge masking. The top-right **`Flow Video Frames`** / **`3D Live Shader`** pill lets you switch anytime between the Google Flow sequence and the native WebGL2 shader.
- **Scroll-Flattening Live Handover Dashboard (`.dashboard`):** Starts tilted in 3D perspective (`rotateX(23deg)`) and smoothly flattens as the user scrolls. Styled in minimalist geometric sans (`Inter` / `Plus Jakarta Sans`, `tabular-nums`) with a wide dual-series SVG telemetry graph that visually explains paired execution at a glance: `Agency` holds at `100%` across the `Dev leaves` cutover while `Buyer` plunges straight to `₹0` (`Diverted to dev`), dynamically syncing live with all 5 builds and both moment toggles in `#upi-trap`. Explicitly badged `Simulation`.

---

### Section 2 — Stark White Risk Contrast Band & Cited Industry Benchmarks (`#risk`)

![Codex Stark White Risk Band and WebGL2 Globe](Design%20Assets/codex/02-codex-risk-white.png)

- **Editorial Contrast Break:** Switches from obsidian `#040406` to pure `#FFFFFF` (Video 1) to arrest attention. Each word of the headline (*"What if you paid the agency—and never checked who controls your app?"*) darkens progressively from light gray to deep charcoal as it enters the viewport.
- **Rotating WebGL2 Volcanic Globe (`#earth`):** Dark obsidian rounded container rendering a live rotating dot-matrix 3D planet encircled by an animated volumetric volcanic corona.
- **4 Verified, Cited Industry Risk Benchmarks (Zero Invented Numbers):**
  1. **`$3.04B+`** — Business email compromise / diverted vendor payments across 24,768 complaints in 2025 (average ~$123,000 each; >$20.8B total IC3 losses) — linked to [FBI IC3 2025 Annual Report](https://www.ic3.gov/AnnualReport/Reports/2025_IC3Report.pdf#page=7).
  2. **`69%`** — Software projects classified as challenged (50%) or failed (19%) vs. 31% successful — linked to [Standish CHAOS 2020 Summary](https://hennyportman.wordpress.com/wp-content/uploads/2021/01/project-success-qrc-standish-group-chaos-report-2020.pdf).
  3. **`13,516`** — Card and internet bank fraud cases in India in FY 2024–25 (56.5% of reported bank fraud cases; ₹520 crore; down from 29,082 cases / ₹1,457 crore in FY 2023–24) — linked to [RBI Annual Report, Table VI.3](https://rbi.org.in/scripts/AnnualReportPublications.aspx?Id=1436).
  4. **`45% / 56%`** — Large IT projects averaging 45% over budget and 56% less value delivered than predicted — linked to [McKinsey & Company](https://www.mckinsey.com/capabilities/tech-and-ai/our-insights/delivering-large-scale-it-projects-on-time-on-budget-and-on-value).
- **Honesty Disclosure Footer:** Explicitly states these studies cover wider industries/timeframes and that AfterDev has no measured pilot savings to report.

---

### Section 3 — Sticky 4-Chapter 3D Split Vault Stack (`#split`)

![Codex 3D Split Vaults — Chapter 01 Demo Passes](Design%20Assets/codex/03-codex-vaults-ch1.png)

![Codex 3D Split Vaults — Chapter 02 Developer Leaves](Design%20Assets/codex/03b-codex-vaults-ch2.png)

- **Sticky Scroll Choreography (`320vh` Track) + Direct Chapter Buttons:** Automatically advances through 4 chapters on scroll, or jumps instantly when clicking any pill (`01 Demo passes`, `02 Developer leaves`, `03 Independent sinks`, `04 Proof locked`) with a glowing vertical solar-orange progress rail.
- **3D Corrugated Titanium Service Vaults & Orbiting Chrome Orb (`#stack`):** Inspired by Video 3, four ribbed metallic containers (`UPI`, `MAIL`, `DATA`, `AUTH`) stack smoothly in Chapter `01` (`COPY A · PASS`), physically shear outward with crimson-orange fault underglow in Chapter `02` (`PAYEE_MISMATCH · CLIENT_GAP`), orbit independently around the reflective chrome orb in Chapter `03` (`PAYMENT · MAIL · PERSISTENCE`), and lock into amber-rimmed alignment in Chapter `04` (`PROOF LOCKED · REVIEW REQUIRED`).

---

### Section 4 — Cursor-Lit Spotlight Bento, 3D Verification Prism & Security Shield (`#integrity`)

![Codex Spotlight Bento — Verification Prism and Metallic Shield](Design%20Assets/codex/04-codex-spotlight-bento.png)

![Codex Verification Prism and 4 Handover Trap Cards](Design%20Assets/codex/05-codex-prism-belt.png)

- **Cursor-Driven & Scroll-Sweeping Volumetric Spotlight:** Every `.glass` card tracks pointer coordinates (or a smooth horizontal sine sweep on touch/idle) to cast a radial molten-amber backlight across the obsidian glass surface and highlight card borders on hover/focus (Video 2).
- **Left Card — Glowing 3D Verification Cube (`#cube`), Protocol Belt & Live 3-Probe Signal Rails:** A floating dark-amber 3D prism with glowing beveled edges cycles through checked protocol faces above a subtle sans-serif marquee belt, paired with a minimalist header (*"Independent checks — Three live probes outside the app."*) and 3 looping animated signal rails (`QR → Payee`, `Mail → Inbox`, `DB → Restart`).
- **Right Card — Brushed Chrome Security Shield (`#shield`) & 4-Stage Human-Gated Proof Rail:** A reflective 3D metallic shield inside 4 glowing concentric orange rings, paired with a minimalist header (*"Human-gated proof — Hash-chained evidence. You approve payout."*) and a glowing 4-node horizontal progression track (`Sim → Summary → Ledger → Human`) plus compact safeguard pills (`No auto-verify`, `Append-only chain`, `Human pays`).
- **4 Minimalist Visual-First Handover Trap Cards (Looping 60fps SVG Motion Stages):** Each card replaces prose paragraphs with a recessed looping animated schematic that explains the trap in under 2 seconds (pausing cleanly with `prefers-reduced-motion` or the hero Pause button) and jumps straight to that trap in `#upi-trap` on click:
  - **`Diverted UPI`** (*"QR still pays dev"*) — glowing amber pulses routing from `QR` into `Dev ₹` while `You ₹0` stays flat and dashed.
  - **`Mail Cutoff`** (*"Stops after exit"*) — `Dev` relay bridge lifting away mid-stream as a crimson `×` breaks delivery to `Inbox`.
  - **`Fake Success`** (*"UI passes, DB empty"*) — glowing green `✓ Paid` UI pill pulsing beside an empty `DB · 0 rows` dashed layer.
  - **`RAM-Only Data`** (*"Wiped on restart"*) — three stored order bars fading instantly as a crimson `↻ Restart sweep` laser passes across memory.

---

### Section 5 — Live Interactive UPI QR Handover Trap X-Ray (`#upi-trap`)

![Codex Live UPI QR and AfterDev X-Ray Simulator](Design%20Assets/codex/06-codex-upi-xray.png)

- **Two-Moment Toggle:** Switches live between **`During Agency Demo (Dev Connected)`** (Copy B pending) and **`The Morning After Payment (Dev Leaves)`** (paired comparison complete).
- **5 Selectable Synthetic Builds (10 Total Interactive States):**
  1. `Trap 1: Hardcoded Dev UPI VPA` → Copy A `Agency VPA` (amber warning, `PASS` under agency demo) vs. Copy B `₹0 to buyer` (crimson `FAIL`, `PAYEE_MISMATCH · CLIENT_GAP`).
  2. `Trap 2: Agency Mail Fallback` → Copy A `1 receipt` (`PASS`) vs. Copy B `0 receipts` (`MAIL_FALLBACK · CLIENT_GAP`).
  3. `Trap 3: Fake Success Screen` → Both copies record `0 events`, `0 receipts`, `Missing` after restart (`FAKE_SUCCESS · BOTH_FAIL`) even while the storefront still displays green `"Payment Confirmed · Receipt Sent!"`.
  4. `Trap 4: RAM-Only Store` → Payment & receipt succeed, but both copies lose the order after restart (`VOLATILE_STORE · BOTH_FAIL`).
  5. `Clean Handover-Ready Build` → Both copies route to `buyer-store@testupi`, deliver receipts, and persist orders across restart (`BOTH_PASS`, explicitly reminding that human review/payment approval is still required).
- **Zero Real Funds Safety Notice:** Generates a deterministic illustrative SVG QR matrix for synthetic test VPAs (`buyer-store@testupi`, `dev-agency@testupi`) with no live UPI payout link and clear simulation disclosure.

---

### Section 6 — Unified Obsidian Frontend (Pages 01–06) & Molten-Horizon CTA (`#workspaces`)

![Codex Handover Workspaces Grid](Design%20Assets/codex/07-codex-workspaces-cta.png)

![Codex Molten Horizon CTA Card](Design%20Assets/codex/08-codex-molten-cta.png)

All 6 interactive SaaS application screens are now themed in the matching obsidian + molten-orange design system (`Project/viewer/codex-design/codex-app.css`) directly inside `Project/viewer/codex-design/` (`01-overview-setup.html`–`06-history-inventory.html`), sharing the zero-dependency JSON-driven `app.js` contract engine while leaving `Project/viewer/design/` untouched for comparison:

![Obsidian Page 1: Overview and Project Setup](Design%20Assets/codex/09-codex-app-01-overview.png)

![Obsidian Page 3: Paired Run Monitor](Design%20Assets/codex/10-codex-app-03-paired-run.png)

![Obsidian Page 4: Handover Report and JSON Import](Design%20Assets/codex/11-codex-app-04-report.png)

![Obsidian Page 6: Append-Only History and Resource Inventory](Design%20Assets/codex/12-codex-app-06-history.png)

- **6 Deep-Linked Obsidian Workspaces:** Clicking any workspace card or CTA opens the matching obsidian-themed `01-overview-setup.html` through `06-history-inventory.html` with full JSON file import, live 6-scenario paired-run monitor, SHA-256 chain verifier, and human-only payment release controls ready for real backend JSON integration.
- **Molten-Horizon CTA Card (`.horizon`):** Rounded obsidian frame illuminated from below by a curved incandescent orange-to-white solar horizon glow (Video 1), closing with `Open Handover Report →` and `Launch Paired Run`.

---

## 3. WebGL2 Architecture, Performance & Meshy AI / Google Flow Integration

- **Zero External Build Step or Runtime Frameworks:** 3 self-contained files (`index.html`, `codex-startup.css`, `codex-startup.js`), zero CDN script dependencies (system sans/mono fallback if Google Fonts is offline), and **zero unsafe DOM sinks** (`innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write` scan: `0` hits).
- **6 Hardware-Accelerated WebGL2 Shaders + Canvas 2D Fallback:** Procedural vertex/normal/UV meshes (`badge`, `vault`, `ball`, `cube`, `shield`, `plane`) with custom GLSL 300 es fragment shaders implementing softbox studio reflections, GGX microfacet specular lighting, procedural bump-mapped canvas atlas labels, volumetric corona noise, and additive ember point clouds. Automatically falls back to a synchronized Canvas 2D renderer (`data-backend="canvas2d"`) if WebGL2 is unavailable.
- **Performance Guardrails:**
  - `IntersectionObserver` suspends every offscreen WebGL2 canvas so only visible scenes render.
  - Pixel ratio capped at `min(2, devicePixelRatio)` with a 1.75M pixel budget guard (`fitCanvas`).
  - Honors `prefers-reduced-motion: reduce`, handles `webglcontextlost` / `webglcontextrestored`, and provides an interactive Pause/Resume control.
- **Drop-In Meshy AI / Google Flow `ScrollFrameEngine`:**
  - Auto-detects `Project/viewer/codex-design/frames/manifest.json` OR `Project/viewer/design/frames/manifest.json` (plus numbered sibling `frame_0001.webp` discovery on `file://` origins).
  - Run `python Tools/extract_frames.py path/to/video.mp4` (or pass `--out Project/viewer/codex-design/frames`) to swap the hero cinema canvas into a 60fps scroll-scrubbed WebP sequence with windowed LRU preloading (`±7` frames).
  - Clicking **`3D Live Shader`** opens a dark obsidian modal allowing instant local selection of `manifest.json` + `.webp` files in-browser without a server.

---

## 4. Antigravity Visual QA, Critique & Side-by-Side Comparison

### Live Chrome CDP Verification (`1440×940` Desktop + `390×844` Mobile)

| Verification Check | Result |
|---|---|
| `node --check Project/viewer/codex-design/codex-startup.js` | **Passed** (exit `0`) |
| Unsafe DOM sink scan (`innerHTML` / `outerHTML` / `insertAdjacentHTML` / `document.write`) | **Passed** (`0` hits) |
| Hardware ANGLE WebGL2 rendering (all 5 3D shaders + ember points) | **Passed** (`0` shader/runtime exceptions) |
| Desktop horizontal overflow (`1440×940`) | **Passed** (`1425 / 1440`, `0px` overflow) |
| Mobile horizontal overflow (`390×844` emulated touch viewport) | **Passed** (`390 / 390`, `0px` overflow) |
| All 5 UPI Trap Simulator builds + 2 moment toggles (10 states) | **Passed** (verified via live DOM evaluation) |
| Meshy AI / Google Flow `<dialog>` open, close & backdrop dismiss | **Passed** (`open: True` → `closed: True`) |

### Targeted Refinements Applied by Antigravity After Visual Critique

1. **UPI Trap 1 Copy A vs. Copy B Payment-Sink Clarity:** Codex's first pass labeled Trap 1 Copy A's payment sink `Agency` in crimson red next to `Result: PASS` and labeled Copy B's payment sink `0 receipts` (conflating UPI payment routing with email receipts right beneath it). Refined to amber warning **`Agency VPA`** (`.warn`) for Copy A and crimson **`₹0 to buyer`** (`.bad`) for Copy B, synced into the Hero `Live Handover Dashboard`, and updated `#profile` to **`Copy B · Buyer only`** / **`Copy A · Agency demo`**.
2. **Trap 3 (`Fake Success Screen`) Payment Sink Accuracy:** Updated Copy A and Copy B `Payment sink` from `Buyer VPA` to crimson **`0 events`** so the table never implies payment succeeded on a fake confirmation screen.
3. **Meshy AI / Google Flow Modal & Frame Extractor Ergonomics:** Added click-outside backdrop dismissal, hover-styled close button, obsidian/amber `Choose Files` pill styling (`::file-selector-button`), and an optional `--out` path flag on `Tools/extract_frames.py` (preserving its default `Project/viewer/design/frames` output while supporting direct extraction to `Project/viewer/codex-design/frames`).
4. **Minimalist Typography & Visual-First Dashboard / Bento / Trap Redesign (Human Lead Feedback Pass):** Replaced boxy monospace blocks inside the hero `.dashboard` and `#integrity` cards with sleek geometric sans (`Inter` / `Plus Jakarta Sans`), turned the hero dashboard into a self-explanatory dual-curve paired execution graph (`Agency` vs. `Buyer` split at `Dev leaves`), replaced the `#integrity` prose paragraphs with animated 3-probe signal rails and a 4-stage `Human`-gated trust stepper, and upgraded all 4 handover trap cards into looping 60fps visual motion schematics (`Diverted UPI`, `Mail Cutoff`, `Fake Success`, `RAM-Only Data`). Re-verified zero console errors and zero overflow (`1425/1440` desktop, `390/390` mobile).

### Side-by-Side Comparison: Claude Design vs. Codex Design

| Dimension | Claude Design (`Project/viewer/design/`) | Codex Design (`Project/viewer/codex-design/`) |
|---|---|---|
| **Visual Language** | Editorial deep forest green (`#08100D`) + warm parchment/brass + Georgia serif display headlines. | Pitch obsidian (`#040406`) + molten volcanic orange (`#FF5500`–`#FFB36B`) + stark `#FFFFFF` contrast band + geometric sans (`Space Grotesk` / `Plus Jakarta Sans`). |
| **3D Engine** | Single Canvas 2D projected wireframe/vault twin-tower diorama. | 5 hardware-accelerated native **WebGL2 GLSL** PBR/GGX metallic scenes (eclipse + laser tokens, dotted volcanic globe, corrugated split vaults + chrome orb, beveled prism + belt, chrome shield + rings) + Canvas 2D fallback. |
| **Reference Video Alignment** | General startup redesign (prior to reference videos). | Built directly from frame-by-frame analysis of all 4 user-uploaded reference reels (Gcore, RedSun, A2B Finance, Cryptolink). |
| **App Workspace Coverage** | Owns `index.html` AND light-editorial Pages `01`–`06`. | Complete unified 7-page obsidian + molten-orange frontend (`index.html` with 96 Google Flow 3D scroll frames + obsidian-themed Pages `01`–`06` via `codex-app.css`). |

---

## 5. Files Created & Next Step

- **Codex 3D Website:** `Project/viewer/codex-design/index.html`, `Project/viewer/codex-design/codex-startup.css`, `Project/viewer/codex-design/codex-startup.js`
- **Frame Extractor (Updated with optional `--out`):** `Tools/extract_frames.py`
- **Live WebGL2 Screenshots:** `Global/Design Assets/codex/01-codex-hero.png` through `08-codex-molten-cta.png`
- **Dispatch Record:** [[20261216-005-CODEXWEB-Codex]]
- **Next step:** Human project lead compares `Project/viewer/codex-design/index.html` vs. `Project/viewer/design/index.html` to choose the primary landing aesthetic (and whether to restyle Pages `01`–`06` in the same obsidian/molten-orange visual system), and drops any Meshy AI / Google Flow MP4 into `Tools/extract_frames.py`.


---

## 6. Version 2 — Monochrome Obsidian Luxury Frontend & Zero-Tech Client Flow (`20261216-006-MONOCHROME-Codex`)

Following the project lead's 5m44s walkthrough review and uploaded OpenMint monochrome obsidian reference image, [[Codex home|Codex]] (`gpt-6.3-astra`, `high` effort, [[20261216-006-MONOCHROME-Codex]]) rebuilt the active frontend inside `Project/viewer/codex-design/` with **zero emojis**, **100% plain English**, **hidden browser scrollbar**, **self-hosted `Inter` + `Plus Jakarta Sans` WOFF2 typography**, and a brand-new **3-step zero-tech client inspection flow** (`check.html`) that removes JSON/GitHub friction from non-technical founders.

### Live Rendered Monochrome Frontend (`1440px` Desktop · Verified by Antigravity)

![Monochrome Hero and Fanned Glass Cards](Design%20Assets/monochrome/01-mono-hero.png)

![Monochrome Category Strip and 4-Column Cited Industry Benchmarks](Design%20Assets/monochrome/02-mono-stats-bars.png)

![Monochrome Bar Telemetry and Illuminated Security Card](Design%20Assets/monochrome/03-mono-features-2-3.png)

![Monochrome Client Dashboard Preview and Isometric Orbital Stack](Design%20Assets/monochrome/04b-mono-orbit-full.png)

![Monochrome Stacked Handover Scenarios and Plain-English FAQ](Design%20Assets/monochrome/04c-mono-scenarios-faq.png)

![Monochrome Wide Dot-Grid CTA Banner and Minimal Footer](Design%20Assets/monochrome/05-mono-faq-cta-footer.png)

### Zero-Tech 3-Step Client Flow (`Project/viewer/codex-design/check.html`) & Monochrome Technical Report

![Zero-Tech Client Check Step 1: Developer Handover Link Form](Design%20Assets/monochrome/06-mono-check-step1.png)

![Zero-Tech Client Check Step 3: Plain-English Verdict Card](Design%20Assets/monochrome/07-mono-check-verdict.png)

![Optional Collapsed Technical Report in Monochrome Obsidian](Design%20Assets/monochrome/08-mono-tech-report.png)

- **Key Files:** `Project/viewer/codex-design/index.html`, `check.html`, `codex-startup.css`, `codex-startup.js`, `codex-app.css`, `fonts.css`, `fonts/*.woff2`, and monochrome-themed technical pages `01-overview-setup.html`–`06-history-inventory.html`.
- **Verified QA:** `node --check` exit `0`, `0` console exceptions, `0` unsafe DOM sinks, `0` emojis, `0` technical jargon leaks on client pages, `0px` horizontal overflow (`1440 / 1440` desktop, `390 / 390` mobile), `scrollbar-width: none`, `Project/viewer/design/` unchanged.


### Widescreen Expansion, Hero Motion & Clockwise 4-Video Orbital Theater (`Google Flow Veo 3.1 - Lite`)

- **Full-Width Widescreen Layout (`min(1760px, 95%)`):** Expanded `.wrap`, hero `.stage`, `.closing`, `.questions`, `.stories`, `check.html`, and monochrome `codex-app.css` pages `01`–`06` to eliminate empty left/right margins on `1440px` and `1920px` monitors while preserving `0px` overflow at `390px` mobile.
- **Animated Hero Fanned Cards:** Added continuous 3D floating motion, diagonal sweeping platinum studio light reflections, pointer tilt, and scroll-driven fan expansion across the 5 razor-sharp fanned cards (rejected a text-to-video fallback that hallucinated garbled text so every card stays 100% vector-sharp).
- **Sticky Clockwise Scroll + Clickable 4-Video Orbital Theater (`#checks`):** Generated 4 dedicated monochrome 3D loops in Google Flow (`Veo 3.1 - Lite`, 10 credits each, cropped & optimized to `246–377 KB` silent fast-start H.264 MP4s under `Project/viewer/codex-design/media/`). Scrolling automatically advances clockwise (`01 · Payments` → `02 · Emails` → `03 · Saved Orders` → `04 · Restart Test`) with a glowing clockwise SVG progress ring before releasing to `#scenarios`, while clicking any node immediately activates and plays that layer's animation and plain-English explanation.

![Orbital Stage 01: Payments Google Flow Animation](Design%20Assets/monochrome/04b-mono-orbit-payments.png)

![Orbital Stage 02: Emails Google Flow Animation](Design%20Assets/monochrome/04b-mono-orbit-emails.png)

![Orbital Stage 03: Saved Orders Google Flow Animation](Design%20Assets/monochrome/04b-mono-orbit-orders.png)

![Orbital Stage 04: Restart Test Google Flow Animation](Design%20Assets/monochrome/04b-mono-orbit-restart.png)


### Full-Width Redesign of Checks, Handover Traps & FAQ (`1920px` Edge-to-Edge Polish)

- **Checks (`#checks`):** Replaced the centered circular orbit with a full-width (`min(1760px, 95%)`) 2-column sticky cinema showcase—left interactive 4-step chapter rail (`01 Payments`, `02 Emails`, `03 Saved Orders`, `04 Restart Test`, supporting both scroll-driven progression and direct clicks) paired with a wide right-hand dark-glass viewport playing the 4 Google Flow monochrome 3D clips (`object-fit: contain` for zero vertical cropping) and live progress HUD.
- **Handover Traps (`#scenarios`):** Replaced the narrow single-card carousel with a full-width 3-column monochrome editorial bento grid (`Diverted UPI Payment`, `Agency Email Cutoff`, `Unsaved Orders`), each featuring a clean vector flow schematic and `Demo day` vs. `After exit` outcome strip.
- **FAQ (`#faq`):** Replaced the narrow centered stack with a full-width 2-column sticky editorial split (sticky left heading + `Check My App` card paired with wide numbered `01`–`05` monochrome accordion rows on the right).

![Redesigned Full-Width Checks Cinema](Design%20Assets/monochrome/04b-mono-layers-emails.png)

![Redesigned Full-Width 3-Column Handover Traps Bento](Design%20Assets/monochrome/04c-mono-traps-bento.png)

![Redesigned Full-Width 2-Column Editorial FAQ](Design%20Assets/monochrome/04d-mono-faq-split.png)

# AfterDev front end · Build brief

## What AfterDev is (product truth, do not contradict)
AfterDev answers one buyer question: **"Can I keep running my app after my developer leaves?"**
Before a small business pays its agency the final invoice, AfterDev runs the *exact same build* as two isolated copies:
- **Copy A, "with your developer":** the agency's accounts are still connected (agency SMTP, agency UPI ID).
- **Copy B, "only you":** the agency's access is removed and only the buyer's own accounts are left.

Independent observers outside the app (a local mail sink, a payment callback sink, and a restart check) record what actually happened. The app's own screen is never trusted. Results are compared per check.

Target apps (built by teammates): **App 1** is a "tricky" agency storefront (UrbanCraft Store, D2C plus UPI QR checkout) with traps. **App 2** is a genuinely clean handover-ready storefront.

The four handover traps AfterDev catches:
1. **Payee hijack:** the UPI QR quietly pays `dev-agency@testupi` instead of `buyer-store@testupi`.
2. **Agency fallback:** emails and payments only work through the agency's accounts. Copy A passes, Copy B fails (CLIENT_GAP).
3. **Fake success:** the screen says "Payment received, email sent!" but nothing was sent or settled.
4. **Forgetful storage:** orders live in RAM and vanish when the app restarts.

Checks (plain-English names first, codes second, in mono):
- Website opens (health) · `/health`
- Orders survive a restart · `R-01`
- Customers get their receipt email · `R-02`
- Payment QR points to *your* UPI ID · `R-05`
- App fails honestly when your email is disconnected · `R-02-fc`
- Someone else can set it up from the README · `R-04` (manual, a named human records it)

Pair outcomes: PASS/PASS = BOTH_PASS · PASS/FAIL = CLIENT_GAP · FAIL/PASS = REVERSE_GAP · FAIL/FAIL = BOTH_FAIL · any BLOCKED = INCONCLUSIVE.

Buyer headline precedence (the only four headlines allowed):
1. Any confirmed failure → **"Fix these issues before paying"**
2. Else anything blocked, stale or incomplete → **"We couldn't finish checking"**
3. Else all automated checks passed but R-04 pending → **"Ready to review, with notes"**
4. Else → **"All agreed checks passed"**

### Hard guardrails (the Opus reviewer will fail the build on any of these)
- Never show the words "Verified", "Safe to pay", "Approved", "Guaranteed", or any trust score or percentage of trust.
- Never accuse anyone. Use phrases like "treat it as a repair request".
- Payment release is always a human decision. The app never moves money.
- Synthetic data only: `buyer-store@testupi`, `dev-agency@testupi`, `buyer-test@receipts.test`. Mark demo data as **"Demo data · synthetic"**.
- Progress states while running are neutral (pending, running, done, could not finish). Never flash a green tick before the result exists.
- No `innerHTML`, `outerHTML`, `insertAdjacentHTML`, `document.write`, `eval`, or inline `on*=` attributes. Build DOM with `AD.el()` from `js/core.js` or `textContent`.
- No emojis. Use SVG icons drawn inline in the HTML, or built with `createElementNS`.
- Status is never colour alone: always a glyph plus a text label (`.stamp` classes).
- Real cited stats only, with sources, labelled "Industry figures, not AfterDev results": FBI IC3 2025 ($3.04B lost to business email compromise and payment redirection), Standish CHAOS (69% of software projects miss targets), RBI FY2024-25 (13,516 card and internet fraud cases), McKinsey (45% average cost overrun on large IT projects).

## Design direction: "THE INSPECTION" (completely new; ignore the repo's old designs)
Cobalt blueprint × forensic x-ray × fashion-campaign poster typography. This should look like an Awwwards Site of the Day, not a SaaS template.

- **Three canvases** alternate by section: `.cv-cobalt` (electric ultramarine #1a2cff), `.cv-bone` (paper #efeadf), and `.cv-ink` (black). Hard cuts between them, no soft gradients between sections.
- **One signal colour:** `--signal` #ff3d1f, used ONLY where a trap is caught and for the primary CTA.
- **Type:** Anton (condensed caps) for poster-scale headlines; Bricolage Grotesque for headings and body; Instrument Serif *italic* for one or two accent words per headline; JetBrains Mono for every label, ID, VPA, digest and spec tag.
- **Motifs:** blueprint grid (`.blueprint`), crop marks (`.crop`), `[ 01 ] — SECTION` spec labels (`.spec`), rubber-stamp status (`.stamp`), a scanning x-ray beam that sweeps across things, technical dimension lines with arrowheads, and huge outlined numerals.
- **Motion:** masked line reveals (`data-split`), clip-path wipes (`data-wipe`), scroll-pinned storytelling with sticky stages, a crosshair cursor with labels (`data-cursor="Scan"`), magnetic buttons (`data-magnetic`), marquees. Everything at 60fps using transforms and opacity only. Full `prefers-reduced-motion` fallback.
- **Layout:** asymmetric editorial grids, bold use of negative space, oversized type bleeding to edges, at least one horizontally scrolling pinned section.

## Shared files (already written; read them first, do not modify)
- `css/base.css`: tokens, canvases, type, buttons, stamps, panels, cursor, reveals, forms.
- `js/core.js`: `window.AD` = `{ el, onFrame, splitLines, refreshReveals, reduced, finePointer }`, plus cursor, nav, reveal and magnetic behaviour.
- `assets/fonts/`, `data/examples/*.json` (nine v1.0 pair files), and `data/pair.schema.json`.

Every HTML page includes, in this order:
```html
<link rel="preconnect" href="https://fonts.googleapis.com"><link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Anton&family=Bricolage+Grotesque:opsz,wght@12..96,300..800&family=Instrument+Serif:ital@0;1&family=JetBrains+Mono:wght@400;500&display=swap">
<link rel="stylesheet" href="css/base.css">
<link rel="stylesheet" href="css/<page>.css">
...
<a class="skip-link" href="#main">Skip to content</a>
<div class="cursor" aria-hidden="true"><div class="cursor-x"></div><div class="cursor-ring"><span class="cursor-label"></span></div></div>
<div class="grain" aria-hidden="true"></div>
<header class="nav" data-nav> brand (inline SVG mark + "AfterDev") · nav-links · CTA </header>
...
<script src="js/core.js" defer></script><script src="js/<page>.js" defer></script>
```
Nav links: How it works (`index.html#how`) · The traps (`index.html#traps`) · Check my app (`check.html`) · Report (`report.html`).

Brand mark: an inline SVG of a square viewfinder (four corner brackets) with a small diagonal slash or dot in the centre, `stroke="currentColor"`.

## Files and owners
- **Builder L (landing):** `index.html`, `css/landing.css`, `js/landing.js`.
- **Builder A (app):** `check.html`, `report.html`, `css/app.css`, `js/api.js`, `js/check.js`, `js/report.js`.

Never edit the other builder's files or the shared files.

---
type: guide
project: AfterDev
---
# Decision log

[[Start Here]] · [[Human decisions]] · [[Dispatch protocol]] · [[Invention research]]

## 2026-12-15 · D-001 · Coordination

The project lead selected Antigravity to invoke Codex and Claude. Shared knowledge lives in Global. Local holds individual work logs. Codex remains technical integration owner under dispatch. This supersedes any old assumption that Codex controls assignment.

## 2026-12-15 · D-002 · Working defaults

Use a trusted local fixture and synthetic artifacts. Start with explicit evidence rules and paired observations. No learned gating model, automatic payment, external repository intake or commercial conclusions are established. These are revisable design choices. See [[Project mandate]] and [[Delivery milestones]].

## 2026-12-16 · D-003 · Pre-implementation cross-agent audit

- **Proposer / Approver:** Human project lead (requested read-only cross-agent audit before implementation); coordinated by [[Antigravity home|Antigravity]].
- **Decision:** Run a 3-round read-only architectural, limitation, loophole, and bug review between [[Claude home|Claude]] (`claude-opus-5-5` High, [[20261216-001-AUDIT-Claude]]) and [[Codex home|Codex]] (`gpt-6.3-astra` High, [[20261216-002-AUDIT-Codex]]) in [[Architecture and Limitations Review]] prior to claiming `C1`, `D1`, or `A1`.
- **Rejected alternative:** Immediately launching `C1`, `D1`, and `A1` implementation against unexamined M0 schema, timing, observer, and tooling loopholes.
- **Rationale:** Surface confirmed starter-kit bugs, cross-language JSON parity gaps, timing/attribution edge cases, and contract boundaries before code diverges across owners.
- **Affected tasks & evidence:** Keeps [[C1 - Write versioned criteria and truth table]], [[D1 - Build independent local runner]], and [[A1 - Import and explain JSON]] `OPEN` on [[Task board]] pending human review of the converged `Solution` in [[Architecture and Limitations Review]]. Audited `Project/` + `Tools/` digest: `sha256:6434d1587b029f2df3bfeeed05f368c6b0d414a46db34be0cc54909029a4231c`.

## 2026-12-16 · D-004 · Private GitHub repository & multi-AI branch workflow

- **Proposer / Approver:** Human project lead (explicitly approved private GitHub repository `JohanGerold/AfterDev`, inclusion of all vault files within the private repo, and Git/PR collaboration scaffolding for teammates' Claude sessions).
- **Decision:** Initialize Git at `C:\WoxHack`, push `main` to private repository `JohanGerold/AfterDev`, add `README.md`, `CONTRIBUTING.md`, `.gitkeep` placeholders for empty `Project/` and `Global/Findings/` work folders, and update `CLAUDE.md` so collaborator Claude sessions work on `afterdev/<name>/<task>` branches and submit PRs for Antigravity review.
- **Rejected alternatives:** Public repository (rejected to protect pre-disclosure notes in Chapters 17–19 and `Project/reference/`); excluding private chapters via `.gitignore` (rejected because trusted teammates need intact Obsidian links and `Tools/check_vault.py` parity inside the private repo).
- **Rationale:** Resolves human decision #6 from [[Architecture and Limitations Review]] (`git init` vs gitless manifests) while enabling safe multi-contributor Claude collaboration alongside Antigravity, Codex, and local Claude.
- **Affected tasks & evidence:** All implementation tasks (`C1`–`G1`) remain `OPEN` on [[Task board]]. Keeps `graphify-out/` and local caches ignored via `.gitignore`.

## 2026-12-16 · D-005 · 4-person real-world handover test (UPI QR target apps) & 3D startup site

- **Proposer / Approver:** Human project lead; coordinated by [[Antigravity home|Antigravity]].
- **Decision:** Split the 4-person team into Pair 1 (AfterDev Core on `JohanGerold/AfterDev`) and Pair 2 (Friends 2 & 3 building App 1 tricky/dummy and App 2 real D2C Storefront + UPI QR Checkout apps under [[Target App Handover Spec]] / `TARGET_APPS_SPEC.md` and GitHub Issues #1–#4). Upgrade `Project/viewer/design/index.html` into a 60fps 3D scroll-driven startup site ([[20261216-004-STARTUP3D-Claude]]) supporting drop-in Meshy AI / Google Flow video frames (`Tools/extract_frames.py`), real published fraud/delivery statistics (FBI IC3 2025, RBI FY 2024–25, Standish Group, McKinsey), and an interactive UPI QR handover trap X-Ray.
- **Safety boundary preserved:** Automated tests use synthetic VPAs (`buyer-store@testupi`, `dev-agency@testupi`) and local test sinks—no real payments or committed personal UPI IDs; real cited industry benchmarks are explicitly distinguished from unmeasured AfterDev pilot outcomes.
- **Affected tasks & evidence:** [[Website Design System and Pages]], [[Target App Handover Spec]], GitHub Issues #1–#4 on `JohanGerold/AfterDev`. Implementation tasks `C1`–`G1` remain `OPEN` on [[Task board]].

## 2026-12-16 · D-006 · Video-driven Codex WebGL2 3D website option

- **Proposer / Approver:** Human project lead (requested a fresh 3D web design by Codex `gpt-6.3-astra` High guided by frame-by-frame analysis of 4 uploaded reference videos); coordinated by [[Antigravity home|Antigravity]].
- **Decision:** Keep Claude's `Project/viewer/design/` prototype untouched and create a parallel, standalone native WebGL2 3D flagship landing page at `Project/viewer/codex-design/` ([[20261216-005-CODEXWEB-Codex]]), documented in a dedicated Obsidian note [[Codex Web Design]], linking cleanly to the existing 6 interactive app workspaces (`01`–`06`).
- **Rejected alternative:** Overwriting `Project/viewer/design/index.html` in place (rejected to preserve side-by-side comparison and audit history).
- **Rationale:** Matches the user's preferred obsidian + molten-orange hardware-WebGL2 aesthetic from the 4 reference reels while preserving all AfterDev evidence guardrails (synthetic VPAs only, real cited stats, 4-tier provenance ladder, human-only payment release, zero unsafe DOM sinks).
- **Affected tasks & evidence:** [[Codex Web Design]], [[Website Design System and Pages]], [[20261216-005-CODEXWEB-Codex]], `Tools/extract_frames.py` (added optional `--out`). Implementation tasks `C1`–`G1` remain `OPEN` on [[Task board]].

## 2026-12-16 · D-007 · Monochrome obsidian luxury frontend & zero-tech 3-step client intake (`check.html`)

- **Proposer / Approver:** Human project lead (5m44s walkthrough review + uploaded OpenMint monochrome obsidian SaaS layout reference); designed jointly by [[Antigravity home|Antigravity]] and [[Codex home|Codex]] (`gpt-6.3-astra`, `medium` planning + `high` build, [[20261216-006-MONOCHROME-Codex]]).
- **Decision:** Remake the active AfterDev frontend under `Project/viewer/codex-design/` in strict monochrome obsidian + silver-platinum minimalism (zero emojis, split-tone white/silver neo-grotesque typography with self-hosted `Inter` / `Plus Jakarta Sans`, hidden scrollbar, 100% plain English) and replace direct jumps into technical JSON pages with a 3-step zero-tech client journey (`check.html`: enter business/UPI/email -> generate private Developer Handover Link -> plain-English verdict card with optional collapsed `View technical report` drawer linking to monochrome-styled Pages `01`–`06`).
- **Rejected alternative:** Exposing JSON uploaders, `Copy A` / `Copy B` terminology, or emoji status badges directly to non-technical buyers.
- **Rationale:** Non-technical business owners cannot be expected to handle JSON files or developer terminology; separating the buyer's plain-English inspection from the developer's collapsed technical report makes AfterDev immediately usable while keeping the full evidence contract intact underneath.
- **Affected tasks & evidence:** [[Codex Web Design]], [[20261216-006-MONOCHROME-Codex]], `Project/viewer/codex-design/` (including `check.html` and `Global/Design Assets/monochrome/`). `Project/viewer/design/` remains untouched; implementation tasks `C1`–`G1` remain `OPEN` on [[Task board]].

## 2026-12-16 · D-008 · Phase 2 implementation architecture & multi-AI build plan (pending human review)

- **Proposer / Approver:** Human project lead (requested read-only Phase 2 planning between Claude and Codex after pausing frontend tweaks); coordinated by [[Antigravity home|Antigravity]] (`PENDING HUMAN APPROVAL` before Wave 1).
- **Decision:** Converge a 2-round read-only implementation architecture and build plan between [[Claude home|Claude]] (`claude-opus-5-5` Medium, [[20261216-007-PLAN-Claude]]) and [[Codex home|Codex]] (`gpt-6.3-astra` Medium, [[20261216-008-PLAN-Codex]]) in [[Implementation Architecture and Build Plan]]. Lock: local-first FastAPI + SQLite + Uvicorn (`http://127.0.0.1:8787`, `/api/v1/checks` canonical endpoints, same-device M1 handover), file-based Runner ↔ Oracle handoff (`runs/<runId>/`) with mandatory `inputDigest` publication gate, strict `AGENTS.md` write-root separation (zero shared code files), WSL2/Docker single-clock-domain isolation for external storefronts in Wave 3, `TARGET_APPS_SPEC` v1.1 pre-build bug fixes, 4-headline buyer verdict precedence, and 4 phased build waves.
- **Rejected alternatives:** Writing runtime code before resolving the `TARGET_APPS_SPEC.md` `:7101` port clash, untrusted `channel` field, and clean-app `BOTH_FAIL` semantics; allowing the runner to publish verdicts without independent oracle verification; adding new top-level `Project/backend/` or `Project/observers/` write roots outside `AGENTS.md`.
- **Rationale:** Guarantees that buyer-facing verdicts in `check.html` and technical evidence in `01`–`06` remain independently verifiable from sealed raw observations while preventing multi-AI write conflicts across Claude, Codex, Antigravity, and Friends 1–3.
- **Affected tasks & evidence:** [[Implementation Architecture and Build Plan]], [[20261216-007-PLAN-Claude]], [[20261216-008-PLAN-Codex]]. All implementation tasks (`C1`–`G1`) remain `OPEN` on [[Task board]] pending human review of the 5 Wave 1 decision items.

## 2026-12-16 · D-009 · Autonomous multi-AI build launch (recommended defaults approved)

- **Proposer / Approver:** Human project lead (explicitly authorized starting the full build-audit-fix loop immediately with `claude-sonnet-5-5` High for Claude, `gpt-6.2-sol` High for Codex, and Antigravity coordinating, auditing, and building the viewer).
- **Decision:** Launch Wave 1 → Wave 2 → Wave 3 implementation sequentially (one AI works exclusively on its active task until audited and fixed) adopting the 5 recommended defaults from [[Implementation Architecture and Build Plan]]:
  1. Publish `TARGET_APPS_SPEC.md` v1.1 (separated ports `7101/7102/7111/7201/7202`, `test-confirm`, `?correlationId=` array, tags-only blind runs) and include `R-02-fc v1` as diagnostic in Wave 2 / promotable to required.
  2. `R-05 v1` checks QR + callback routing only (excluding bank settlement/ownership), exact-case VPA comparison by default, `R-05a/c` in Wave 2 and `R-05b` rendered QR decode in Wave 3.
  3. Support both trusted `R-01 v1` (owned fixture / declared SQLite schema) and honestly labeled behavioural `R-01-restart v1` (external storefronts).
  4. Use supervised local processes + Windows Job Objects for owned fixture (Wave 2) and WSL2/Docker default-deny egress container execution for external storefronts (Wave 3).
  5. Keep App 1 / App 2 in separate private repos outside `C:\WoxHack` and keep [[G1 - Review release and disclosure]] strictly `OPEN` for human sign-off.
- **Safety boundaries preserved:** No real money, no personal UPI IDs, no external publication, no runner-generated fallback verdicts, strict `AGENTS.md` write-root isolation.
- **Affected tasks & evidence:** Unlocks `C1`, `A1`, `C2`, `D1`, `D2`, `A2`, `I1`, `C3`, `D3`/`A3` preparation; `TARGET_APPS_SPEC.md` v1.1. `G1` remains `OPEN`.

## 2026-12-17 · D-010 · Overnight autonomous build-audit-fix completion & CodeRabbit differentiation

- **Proposer / Approver:** Human project lead (directed overnight autonomous build-audit-fix loop with `claude-sonnet-5-5` High and `gpt-6.2-sol` High, plus CodeRabbit competitive analysis and autonomous resolution without pausing for mid-build approval); coordinated and audited by [[Antigravity home|Antigravity]].
- **Decision:** Completed and independently audited `C1`, `A1`, `A2`, `D1`, `D2`, `C2` (auto-resumed at `04:26 IST` after Claude's `04:20 IST` 5-hour limit reset), `I1`, `C3`, `D3` (including both C3-discovered fixes: `chromium.py` `127.0.0.1` host-resolver fix enabling live Chromium screenshot/JS-overlay QR decode, and `planner` coupled `test-confirm` dependencies + freshness time-expiry), and `A3`. Documented [[CodeRabbit Competitive Analysis]] and integrated tabbed raw-evidence inspection (`05-evidence-detail.html`), deterministic `developerFixBrief` handoff (`check.html`), and D2 same-build invalidation controls (`06-history-inventory.html`).
- **Evidence boundary preserved:** All measured test counts (`351` oracle tests, `109+` integration tests, `95/95` post-D3 live-host tests with `0` skips including real headless Chromium screenshot decode, `8/8` zero-mock Real Runner + Real Claude Oracle E2E tests, `79/79` catalog benchmark seeds with `46/46` detections / `0` misses / `0` false alarms, `53/53` Python/JS contract parity, `7/7` headless Chrome live viewer pages) apply strictly to our owned storefront fixture, synthetic catalog, and loopback host. External Friends 2 & 3 App 1/App 2 blind repos, Friend 1 separate-machine `R-04`, live Docker Desktop daemon execution, real mail/UPI, and [[G1 - Review release and disclosure]] remain honestly open for human action.
- **Affected tasks & evidence:** [[Task board]], [[Handoff index]], [[CodeRabbit Competitive Analysis]], `Project/benchmark/C3-benchmark-audit.md`, `Project/runner/CLEAN_SETUP.md`. [[G1 - Review release and disclosure]] remains `OPEN`.

## 2026-12-17 · D-011 · 3-person team realignment, live Docker WSL2 verification & independent QA closure

- **Proposer / Approver:** Human project lead (clarified team is 3 people: Founder solo on AfterDev Core + 2 friends building App 1 & App 2, no 4th teammate; enabled Docker Desktop and directed Antigravity, Claude `claude-sonnet-5-5` High, and Codex `gpt-6.2-sol` High to absorb all tasks formerly set aside for Friend 1).
- **Decision:** Reassign former "Friend 1" responsibilities cleanly across automated tooling and AI verification:
  1. **Docker Desktop WSL2 Sandbox (`sandbox_preflight.py`, [[20261217-016-FRIEND1-Codex]]):** Preloaded `python:3.12-slim` and `node:22-slim` and verified **live containerized `DockerSandboxProvider` execution** (`READY` / `PASS`: offline build, `egressBlocked: true`, `readOnlyRootfs: true`, `containerRecreated: true`, `volumeOnlyPersistence: true`, single Linux `CLOCK_MONOTONIC` domain on WSL2 `6.18.58.1`).
  2. **Clean-Environment `R-04` Rehearsal (`rehearse_clean_env.py`):** Automated isolated venv start/stop/reset/restart rehearsal runner outputting structured `R-04` evidence (`same_host_isolated_rehearsal`) for Founder sign-off.
  3. **3-Person Cryptographic Blind-Test Custodian (`blind_custodian.py`):** Replaced a 4th human custodian with SHA-256 commit-reveal sealing (`sealedUtc` + `pinnedCommit` + nonce bound inside commitment, non-zero exit on tamper/mismatch) so the 2 friends seal `blind-test-v1` expectations before handover.
  4. **Independent QA & `R-05b` QR Provenance (`Project/benchmark/QA-review-3person.md`, [[20261217-017-QA-Claude]]):** Claude upgraded `R-05b` to emit explicit limitations when inline-PNG fallback is used instead of a live browser screenshot (`364/364` oracle tests), audited all 3-person tools, and Codex closed all 3 QA hardening findings (`chromium.py` concurrent capture serialization, `blind_custodian.py` commitment binding, `sandbox_preflight.py` strict `READY` gating).
- **Affected tasks & evidence:** [[Target App Handover Spec]], `TARGET_APPS_SPEC.md`, `Project/runner/CLEAN_SETUP.md`, `Project/benchmark/QA-review-3person.md`, [[20261217-016-FRIEND1-Codex]], [[20261217-017-QA-Claude]]. [[G1 - Review release and disclosure]] remains `OPEN` exclusively for the Founder.

## Pending human decisions

Confirm event rules and constraints, disclosure strategy, allowed accounts, real pilot timing and commitments before they matter. See [[Human decisions]]. No approvals are inferred from silence.

## Append rule

Record ID, date, proposer, human or technical approver, decision, rejected alternative, rationale, affected task links, evidence and any decision it supersedes. Keep old entries.

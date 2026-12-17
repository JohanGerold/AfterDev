---
type: guide
project: AfterDev
date: 2026-12-16
---
# Target App Handover Spec

[[Start Here]] · [[Task board]] · [[Delivery milestones]] · [[Paired execution]] · [[Acceptance agreement]] · [[Architecture and Limitations Review]] · [[Website Design System and Pages]]

This note mirrors `TARGET_APPS_SPEC.md` (**v1.1**, updated for our **3-person team** per [[Decision log]] `D-011`) at the repository root for our real-world handover experiment:

- **AfterDev Core (Project Lead solo + Antigravity, Claude, Codex):** Builds and operates AfterDev on `JohanGerold/AfterDev` (independent runner & sinks, WSL2/Docker sandbox, `C1`–`C3` oracle & benchmarks, 3-person commit-reveal blind custodian, clean-venv `R-04` rehearsal tool, and monochrome startup website + `A1`–`A3` live viewer).
- **"Outsourced Agency" (2 Friends — App 1 & App 2):** Builds two independent D2C Storefront + **UPI QR Checkout** apps in **separate private repositories outside `C:\WoxHack`** against the v1.1 5-rule environment & HTTP contract (dynamic ports with defaults App `:4101/:4102`, Buyer SMTP `:7101/:7102`, Agency SMTP `:7111`, Payment callback HTTP `:7201/:7202`; endpoints `/health`, `POST /api/orders` → `PENDING_PAYMENT`, `GET /api/checkout/:correlationId/qr`, `POST /api/checkout/:correlationId/test-confirm`, `GET /api/orders/:correlationId`, `GET /api/orders?correlationId=`):
  1. **App 1 (Tricky / Dummy Agency App):** Looks polished on screen with 4 Git-tagged handover traps (`trap-upi-dev-hardcoded`, `trap-agency-fallback`, `trap-fake-success`, `trap-volatile-store`) plus one secret blind-test tag (`blind-test-v1`, tags-only—no `TRAP_MODE` env flag; expected outcome sealed via `Project/runner/tools/blind_custodian.py seal-expectation`).
  2. **App 2 (Real Handover-Ready App):** Genuine `DATA_DIR` SQLite persistence, real SMTP strictly via `CLIENT_SMTP_*`, dynamic per-run `CLIENT_UPI_VPA` QR checkout, fail-closed `R-02-fc` when buyer credentials are removed (`BOTH_FAIL` rather than silent agency fallback), and clean setup `README.md` (`R-04`).

> **Payment safety boundary:** Automated paired verification injects **random per-run synthetic VPAs** (e.g., `buyer-<hex>@testupi`, `agency-<hex>@testupi`) and local test sinks—no real funds move, no bank settlement is claimed, and no personal UPI IDs or credentials are committed to GitHub. Any optional live stage QR scan uses a gitignored local `.env` strictly initiated by a human.

See `TARGET_APPS_SPEC.md` at the repository root and the corresponding GitHub Issues on `JohanGerold/AfterDev` for full endpoint payloads and acceptance steps.

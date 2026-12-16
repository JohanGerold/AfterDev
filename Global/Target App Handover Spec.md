---
type: guide
project: AfterDev
date: 2026-12-16
---
# Target App Handover Spec

[[Start Here]] · [[Task board]] · [[Delivery milestones]] · [[Paired execution]] · [[Acceptance agreement]] · [[Architecture and Limitations Review]] · [[Website Design System and Pages]]

This note mirrors `TARGET_APPS_SPEC.md` at the repository root for our 4-person real-world handover experiment:

- **Pair 1 (AfterDev Core — Project Lead + Friend 1):** Builds AfterDev itself on `JohanGerold/AfterDev` (independent runner & sinks, `C1` oracle rules, and the upgraded startup website + `A1` buyer dashboard).
- **Pair 2 ("Outsourced Agency" — Friend 2 + Friend 3):** Builds two independent D2C Storefront + **UPI QR Checkout** apps against a minimal 5-rule environment & HTTP contract (`PORT`, `DATA_DIR`, `CLIENT_SMTP_*` / `AGENCY_SMTP_*`, `CLIENT_UPI_VPA` / `AGENCY_UPI_VPA`, `PAYMENT_SINK_URL`, plus `/health`, `/api/orders`, `/api/orders/:correlationId`, `/api/checkout/:correlationId/qr`):
  1. **App 1 (Friend 2 — Tricky / Dummy Agency App):** Looks polished on screen but includes 4 realistic handover traps (`upi-dev-hardcoded` where payments route to the developer's UPI instead of the buyer's, `agency-fallback`, `fake-success` screen `L03`, and `volatile-store` RAM persistence `L10`) plus one secret blind-test bug tag (`L09` / `L15`).
  2. **App 2 (Friend 3 — Real Handover-Ready App):** Genuine SQLite persistence, real SMTP (`nodemailer` or `smtplib`), clean env-driven `CLIENT_UPI_VPA` QR checkout, and clean setup `README.md` (`R-04`).

> **Payment safety boundary:** Automated paired verification uses synthetic VPAs (`buyer-store@testupi`, `dev-agency@testupi`) and local test sinks—no real funds move and no personal UPI IDs or credentials are committed to GitHub. Any optional live stage QR scan uses a gitignored local `.env` strictly initiated by a human.

See `TARGET_APPS_SPEC.md` at the repository root and the corresponding GitHub Issues on `JohanGerold/AfterDev` for full endpoint payloads and acceptance steps.

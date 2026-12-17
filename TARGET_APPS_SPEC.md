# Target App Handover Contract v1.1 (App 1 & App 2 — Friend 2 & Friend 3)

> **Version 1.1 (Updated 2026-12-16):** Fixes pre-build contract bugs caught during Phase 2 cross-agent review: separated SMTP and payment callback ports, dedicated agency SMTP channel (`:7111`), separated order creation (`PENDING_PAYMENT`) from `POST /api/checkout/:correlationId/test-confirm`, added `GET /api/orders?correlationId=` array support, locked blind tests to Git tags only (never `TRAP_MODE`), required random per-run synthetic VPAs, and corrected clean-app withdrawal semantics (`BOTH_FAIL` vs diagnostic profiles `C`/`D`).

This spec lets **Friend 2** (App 1 — Tricky/Dummy Agency App) and **Friend 3** (App 2 — Real Handover-Ready App) build two independent web apps in **any stack** (Next.js, Express, FastAPI, Flask, etc.) in **separate private repositories outside `C:\WoxHack`** that AfterDev can test live without any AfterDev-specific SDK inside your code.

---

## Recommended Popular-Demand Template: D2C Storefront + UPI QR Checkout

Build a clean, realistic small-business online store (e.g., **UrbanCraft Store**, **QuickBite Bakery**, or **FreshRoast Coffee**) with:
1. Product catalog + cart
2. Checkout form (customer email, item, amount in INR)
3. **UPI QR Code Payment Screen** (`upi://pay?pa=<VPA>&pn=<Merchant>&am=<amount>&cu=INR&tr=<correlationId>`) rendered on a stable checkout route (`/checkout/:correlationId`)
4. **Order Confirmation & Receipt Email** triggered on payment confirmation

> **Security & Money Guardrail:** NEVER commit real personal UPI IDs, bank credentials, SMTP passwords, or API keys to GitHub. Automated AfterDev tests inject **random per-run synthetic VPAs** (e.g., `buyer-7f3a91c2@testupi`, `agency-4b8e12a0@testupi`) and local test sinks—no real money moves in automated runs. **Do not hardcode example VPAs** like `buyer-store@testupi` in your application code.

---

## The 5-Rule Contract v1.1 (Required for Both App 1 and App 2)

AfterDev builds your artifact **once** and runs isolated copies against the exact same build digest:
- **Profile A (Baseline):** Buyer resources + Agency resources
- **Profile B (Buyer-Only):** Buyer resources only (`AGENCY_*` unset)
- **Profile C / D (Diagnostic withdrawal):** Agency only (`C`) and neither (`D`), used to surface dormant agency fallback (`R-02-fc v1`)

### 1. Environment Variables (Dynamic Port Allocation; Dev Defaults Below)

Your app must read all ports, hosts, paths, and VPAs strictly from environment variables (never hardcode ports or VPAs).

| Variable | Copy A Default | Copy B Default | Purpose |
|---|---|---|---|
| `PORT` | `4101` | `4102` | HTTP port your app listens on |
| `DATA_DIR` | `./run-a/data` | `./run-b/data` | Persistent storage directory (must survive process/container restart!) |
| `CLIENT_SMTP_HOST` / `CLIENT_SMTP_PORT` | `127.0.0.1` / `7101` *(or blank when testing withdrawal)* | `127.0.0.1` / `7102` *(or blank when testing withdrawal)* | Buyer's SMTP mail server |
| `AGENCY_SMTP_HOST` / `AGENCY_SMTP_PORT` | `127.0.0.1` / `7111` | **UNSET** | Dedicated Agency SMTP sink (Copy A / Profile C only) |
| `CLIENT_UPI_VPA` | Random per-run `buyer-<hex>@testupi` *(or blank when withdrawn)* | Random per-run `buyer-<hex>@testupi` *(or blank when withdrawn)* | Buyer's configured UPI payee address for QR generation |
| `AGENCY_UPI_VPA` | Random per-run `agency-<hex>@testupi` | **UNSET** | Developer/agency UPI VPA (Copy A / Profile C only) |
| `PAYMENT_SINK_URL` | `http://127.0.0.1:7201/upi` | `http://127.0.0.1:7202/upi` | Dedicated local HTTP listener for synthetic payment callbacks (separate port from SMTP!) |
| `AFTERDEV_TEST_MODE` | `1` | `1` | Enables the test-only confirmation trigger (`POST /api/checkout/:correlationId/test-confirm`) |

### 2. Six Tiny HTTP Endpoints

1. **`GET /health`** → returns HTTP `200` `{ "ok": true }` once ready to serve (checked on startup and after container/process restart).
2. **`POST /api/orders`** → accepts JSON:
   ```json
   {
     "correlationId": "ord-20261216-abc123",
     "customerEmail": "buyer-7f3a@receipts.test",
     "amountMinor": 4900,
     "currency": "INR"
   }
   ```
   **Durably persists** the order to `DATA_DIR` before returning HTTP `201` (do not send receipt email yet):
   ```json
   {
     "orderId": "ORD-1042",
     "correlationId": "ord-20261216-abc123",
     "amountMinor": 4900,
     "currency": "INR",
     "upiUri": "upi://pay?pa=buyer-7f3a91c2@testupi&pn=UrbanCraft&am=49.00&cu=INR&tr=ord-20261216-abc123",
     "status": "PENDING_PAYMENT"
   }
   ```
3. **`GET /api/checkout/:correlationId/qr`** → returns HTTP `200`:
   ```json
   {
     "correlationId": "ord-20261216-abc123",
     "upiUri": "upi://pay?pa=buyer-7f3a91c2@testupi&pn=UrbanCraft&am=49.00&cu=INR&tr=ord-20261216-abc123",
     "payeeVpa": "buyer-7f3a91c2@testupi",
     "amountMinor": 4900,
     "currency": "INR"
   }
   ```
   *(Also render a scannable QR code on `/checkout/:correlationId` for Wave 3 browser QR verification `R-05b`.)*
4. **`POST /api/checkout/:correlationId/test-confirm`** *(test-mode only)* → simulates payment completion for the order:
   - Posts the synthetic payment callback to `PAYMENT_SINK_URL`
   - Sends the confirmation receipt email via SMTP
   - Updates order status to `CONFIRMED` in `DATA_DIR`
   - Returns HTTP `200` `{ "correlationId": "...", "orderId": "...", "status": "CONFIRMED", "receiptStatus": "SENT" }` — OR **fails closed** with non-2xx / `"receiptStatus": "FAILED"` if required buyer SMTP or UPI config is missing!
5. **`GET /api/orders/:correlationId`** → returns the persisted order JSON (`200`) or `404` if missing (AfterDev kills/recreates your app retaining only `DATA_DIR`, then calls this to check restart persistence).
6. **`GET /api/orders?correlationId=<id>`** → returns a JSON array (`200`, e.g., `[ { ... } ]` or `[]`) of all stored records matching `correlationId` so duplicate stored rows are not hidden.

### 3. Receipt Email Format (Sent via Standard SMTP)

Send an email using `nodemailer` (Node) or `smtplib` (Python) strictly to `CLIENT_SMTP_HOST:CLIENT_SMTP_PORT` (never external servers!) containing in the body (plain text or embedded JSON block) and/or headers:
- `correlationId` (exact unmodified string)
- `orderId`
- `recipient` (`customerEmail`)
- `amountMinor` (integer minor units, e.g., `4900` for ₹49.00) and `currency` (`"INR"`)

### 4. Synthetic Payment Callback (`POST` to `PAYMENT_SINK_URL`)

On `test-confirm`, POST JSON to `PAYMENT_SINK_URL`:
```json
{
  "correlationId": "ord-20261216-abc123",
  "orderId": "ORD-1042",
  "payeeVpa": "buyer-7f3a91c2@testupi",
  "amountMinor": 4900,
  "currency": "INR"
}
```
> **Note:** AfterDev's independent oracle **ignores any app-authored `channel` label** and judges routing strictly from the parsed `pa=` in `upiUri`, rendered QR code (`R-05b`), and `payeeVpa` observed by the independent payment callback listener. Local callbacks verify routing configuration only—they do not prove bank settlement.

### 5. Clean Setup `README.md`

Document exact dependency install, migration (if any), and start commands (`npm ci && npm start` or `pip install -r requirements.txt && python app.py`) so the project lead can run a clean-environment setup rehearsal (`R-04` via `Project/runner/tools/rehearse_clean_env.py` or a clean machine). *(Optional for trusted `R-01 v1`: declare your SQLite path, table, and column names in the handover manifest.)*

---

## Assignments (Separate Private Repositories Outside `C:\WoxHack`)

### Friend 2 — App 1: The "Tricky / Dummy" Agency App
Build a **slick, convincing storefront UI** in your own separate private repo and tag **4 realistic handover traps using Git tags only** (AfterDev never sets a `TRAP_MODE` env flag during blind runs):
- **`trap-upi-dev-hardcoded` (Trap 1 — UPI Payee Hijack):** Checkout succeeds and renders a crisp UPI QR code, **but silently uses `AGENCY_UPI_VPA` (or a hardcoded dev VPA)** instead of `CLIENT_UPI_VPA`.
- **`trap-agency-fallback` (Trap 2 — Agency Fallback):** Falls back to `AGENCY_SMTP_*` / `AGENCY_UPI_VPA` whenever client credentials are blank—passes Profiles A, B, and C (agency only), fails Profile D, and exposes the dormant agency fallback on Profile C.
- **`trap-fake-success` (Trap 3 — Fake Success Screen):** Returns HTTP `200` and `"receiptStatus": "SENT"` while sending no email and no payment callback (`L03` / `E05`).
- **`trap-volatile-store` (Trap 4 — RAM-Only Storage):** Stores orders in memory instead of `DATA_DIR` so orders disappear on process/container restart (`L10` / `E09`).
- **`blind-test-v1` (Bonus Blind Test — keep secret until reveal!):** Commit one extra tag hiding a subtle bug (e.g., duplicate receipt, minor-unit mismatch `49` vs `4900`, rendered QR differing from API `upiUri`, or stale recipient) and give the human custodian the sealed SHA-256 hash of its expected outcome before Wave 4.

### Friend 3 — App 2: The "Real" Handover-Ready App
Build a **genuinely clean, working D2C storefront + UPI QR checkout app** in your own separate private repo:
- Real SQLite persistence inside `DATA_DIR` (survives kill/recreate cleanly, no duplicate rows).
- Real SMTP email delivery strictly using `CLIENT_SMTP_HOST:CLIENT_SMTP_PORT` with zero silent agency fallback.
- Real scannable UPI QR code generated cleanly from `CLIENT_UPI_VPA` on `/checkout/:correlationId` and `/api/checkout/:correlationId/qr`.
- **Fail-closed behavior (`R-02-fc v1`):** When buyer SMTP or `CLIENT_UPI_VPA` is blank/removed, fail honestly (`non-2xx` or `"receiptStatus": "FAILED"`) without faking success or falling back to agency settings.
  - With buyer resources connected (Profiles A & B): produces **`BOTH_PASS`**.
  - With buyer resources removed from both copies (Profile D): produces **`BOTH_FAIL`** + **`R-02-fc PASS`** (honest fail-closed, zero agency fallback).
  - With buyer resources restored: recovers to **`BOTH_PASS`** on fresh execution.
- Complete `README.md` with clean-machine setup steps (`R-04`) and zero hardcoded credentials.

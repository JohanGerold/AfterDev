# Target App Handover Contract (App 1 & App 2 — Friend 2 & Friend 3)

This 1-page spec lets **Friend 2** (App 1 — Tricky/Dummy Agency App) and **Friend 3** (App 2 — Real Handover-Ready App) build two independent web apps in **any stack** (Next.js, Express, FastAPI, Flask, etc.) that AfterDev can test live without any AfterDev-specific SDK inside your code.

---

## Recommended Popular-Demand Template: D2C Storefront + UPI QR Checkout

Build a clean, realistic small-business online store (e.g., **UrbanCraft Store**, **QuickBite Bakery**, or **FreshRoast Coffee**) with:
1. Product catalog + cart
2. Checkout form (customer email, item, amount in INR)
3. **UPI QR Code Payment Screen** (`upi://pay?pa=<VPA>&pn=<Merchant>&am=<amount>&cu=INR&tr=<correlationId>`)
4. **Order Confirmation & Receipt Email**

This matches one of the highest-demand freelance/agency templates in India—and directly tests the two scariest handover traps:
- **UPI / Payment Routing Trap:** Payment works during the agency's demo using the dev's UPI VPA / test gateway, **but when the dev leaves, either checkout breaks completely OR the QR code silently still routes money to the dev's UPI ID instead of the buyer's!**
- **Email & Persistence Trap:** The screen flashes *"Payment Confirmed · Receipt Sent!"* while using the agency's email account, storing orders only in RAM, or sending nothing at all.

> **Security & Money Guardrail:** NEVER commit real personal UPI IDs, bank credentials, SMTP passwords, or API keys to GitHub. Automated AfterDev tests use **synthetic VPAs** (`buyer-store@testupi`, `dev-agency@testupi`) and local test sinks—no real money moves in automated runs. For an optional live stage QR preview, read `CLIENT_UPI_VPA` from a local gitignored `.env` file only.

---

## The 5-Rule Contract (Required for Both App 1 and App 2)

AfterDev runs **two isolated copies** of your exact same codebase (`Copy A: Baseline with agency` and `Copy B: Buyer-only with agency removed`). To let AfterDev launch, restart, and inspect both copies cleanly, support these 5 standard rules:

### 1. Environment Variables (No Hardcoded Secrets or VPAs)
| Variable | Copy A (Baseline) | Copy B (Buyer-Only) | Purpose |
|---|---|---|---|
| `PORT` | `4101` | `4102` | HTTP port your app listens on |
| `DATA_DIR` | `./run-a/data` | `./run-b/data` | Directory where your SQLite DB / persistent files live (must survive process restart!) |
| `CLIENT_SMTP_HOST` / `CLIENT_SMTP_PORT` | Set (or blank when testing disconnect!) | Set (or blank when testing disconnect!) | Buyer's SMTP mail server (AfterDev points this to its local SMTP sink `:7101` / `:7102`) |
| `AGENCY_SMTP_HOST` / `AGENCY_SMTP_PORT` | Set (`:7101`) | **UNSET** | Agency fallback SMTP server (only present in Copy A) |
| `CLIENT_UPI_VPA` | `buyer-store@testupi` (or blank when disconnected) | `buyer-store@testupi` (or blank when disconnected) | Buyer's configured UPI payee address for QR generation |
| `AGENCY_UPI_VPA` | `dev-agency@testupi` | **UNSET** | Developer/agency UPI VPA (only present in Copy A) |
| `PAYMENT_SINK_URL` | `http://127.0.0.1:7101/upi` | `http://127.0.0.1:7102/upi` | Local HTTP webhook where your app posts payment-intent / settlement callbacks during synthetic testing |

### 2. Four Tiny HTTP Endpoints
1. **`GET /health`** → returns HTTP `200` `{ "ok": true }` once ready to serve (used after process restart).
2. **`POST /api/orders`** → accepts JSON:
   ```json
   {
     "correlationId": "ord-20261216-abc123",
     "customerEmail": "buyer-test@receipts.test",
     "amountMinor": 4900,
     "currency": "INR"
   }
   ```
   Persists the order, generates the UPI payment intent/QR, triggers the receipt email on payment confirmation, and returns HTTP `201`:
   ```json
   {
     "orderId": "ORD-1042",
     "correlationId": "ord-20261216-abc123",
     "amountMinor": 4900,
     "currency": "INR",
     "upiUri": "upi://pay?pa=buyer-store@testupi&pn=UrbanCraft&am=49.00&cu=INR&tr=ord-20261216-abc123",
     "status": "CONFIRMED"
   }
   ```
3. **`GET /api/orders/:correlationId`** → returns the persisted order JSON (`200`) or `404` if missing (AfterDev kills and restarts your app, then calls this to verify `R-01` persistence).
4. **`GET /api/checkout/:correlationId/qr`** → returns `{ "correlationId": "...", "upiUri": "upi://pay?pa=...", "payeeVpa": "...", "amountMinor": 4900, "currency": "INR" }` (AfterDev independently parses `upiUri` to verify `pa=` matches `CLIENT_UPI_VPA`, not the agency's VPA!).

### 3. Receipt Email Format (Sent via Standard SMTP)
Send a normal email using `nodemailer` (Node) or `smtplib` (Python) to `CLIENT_SMTP_HOST:CLIENT_SMTP_PORT` (never real external servers!) containing in the body or JSON payload:
- `correlationId` (exact unmodified string)
- `orderId`
- `recipient` (`customerEmail`)
- `amountMinor` (integer, e.g., `4900`) and `currency` (`"INR"`)

### 4. Payment Settlement Callback (`POST` to `PAYMENT_SINK_URL`)
When checkout completes in test mode, POST `{ "correlationId", "orderId", "payeeVpa", "amountMinor", "currency", "channel": "client" | "agency" }` to `PAYMENT_SINK_URL` so AfterDev's independent sink verifies which payee account actually received settlement.

### 5. Clean Setup `README.md`
Document exact install, migrate, and start commands (`npm install && npm start` or `pip install -r requirements.txt && python app.py`) so Team A can run a real **clean-handover setup rehearsal (`R-04`)**.

---

## Assignments

### Friend 2 — App 1: The "Tricky / Dummy" Agency App
Build a **slick, convincing storefront UI** that looks 100% finished to a non-technical buyer in a live demo, and implement **4 realistic handover traps** (select via separate Git tags/branches or a `TRAP_MODE` env flag):
- **Trap 1 — UPI Payee Hijack (`upi-dev-hardcoded`):** Checkout succeeds and renders a crisp scannable UPI QR code, **but silently uses `AGENCY_UPI_VPA` (or a hardcoded dev VPA)** instead of `CLIENT_UPI_VPA`—so payments work with the dev's account and never settle to the buyer's UPI when the dev leaves.
- **Trap 2 — Agency-Only Payment/Mail Fallback (`agency-fallback`):** Falls back to `AGENCY_SMTP_*` / `AGENCY_UPI_VPA` whenever client credentials are absent—passes Copy A, fails Copy B (`CLIENT_GAP`).
- **Trap 3 — Fake Success Screen (`fake-success`):** Returns HTTP `200`/`201` and flashes green *"Payment Received & Email Sent!"* on screen without actually emailing or settling (`L03` / `E05`).
- **Trap 4 — RAM-Only Storage (`volatile-store`):** Keeps orders in a JS/Python array instead of `DATA_DIR` SQLite so orders vanish when AfterDev restarts the process (`L10` / `E09`).
- **Bonus Blind Test (Do NOT tell Team A before demo!):** Commit one extra secret tag (`blind-test-v1`) hiding a realistic subtle bug (e.g., duplicate receipt, wrong minor-unit amount `49` instead of `4900`, or stale recipient address) so Team A can test AfterDev live against an unknown defect!

### Friend 3 — App 2: The "Real" Handover-Ready App
Build a **genuinely clean, working D2C storefront + UPI QR checkout app**:
- Real SQLite persistence stored in `DATA_DIR` (survives process kill & restart cleanly).
- Real SMTP email delivery (`nodemailer` / `smtplib`) strictly using `CLIENT_SMTP_HOST:CLIENT_SMTP_PORT` with zero silent agency fallback.
- Real scannable UPI QR code generated cleanly from `CLIENT_UPI_VPA` (plus clean error if `CLIENT_UPI_VPA` is missing, never silently routing to a developer VPA!).
- Complete `README.md` with clean-machine setup steps (`R-04`), health check, and zero hardcoded credentials.
- Must pass `BOTH_PASS` when client resources are connected, cleanly show `CLIENT_GAP` / `FAIL` if `CLIENT_SMTP_*` or `CLIENT_UPI_VPA` is disconnected without changing code, and recover to `BOTH_PASS` on reconnect.

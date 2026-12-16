# UrbanCraft synthetic storefront

Requires Python 3.12. From this directory, prepare a clean environment with
`python -m pip install -r requirements.txt`. SQLite creates the schema on first
start. Run `python -B app.py` after setting these environment variables.

| Variable | Example for a local rehearsal |
| --- | --- |
| PORT | 4101 |
| DATA_DIR | ./data |
| CLIENT_SMTP_HOST | 127.0.0.1 |
| CLIENT_SMTP_PORT | Port of a local test SMTP receiver |
| CLIENT_UPI_VPA | buyer-12345678@testupi |
| AGENCY_SMTP_HOST, AGENCY_SMTP_PORT, AGENCY_UPI_VPA | Optional synthetic agency resources |
| PAYMENT_SINK_URL | http://127.0.0.1:7201/upi |
| AFTERDEV_TEST_MODE | 1 to enable the test confirmation endpoint |
| FIXTURE_FAULT_MODE | healthy |

Use local synthetic listeners and identities. The callback simulates routing.
Keep the same DATA_DIR across a process restart. The optional storage mapping
is `orders.db`, table `orders`, with columns `correlation_id`, `order_id`,
`customer_email`, `amount_minor`, and `currency`.

---
type: chapter
project: AfterDev
chapter: 20
---
# JSON example

[[Knowledge index]]  /  20  ·  [[Shared interface]] · [[Result semantics]]  

If this report is the only file you received, save the following as a synthetic test record. Use it to agree on exact field names before parallel work. It does not represent an executed experiment. The kit's schema is authoritative for v1 interchange.

~~~json
{
  "schemaVersion": "1.0",
  "mode": "simulation",
  "pairId": "pair-2",
  "criterion": "R-02",
  "revision": "demo-v1",
  "artifact": "sha256:ca5c52a3031cb73a4f317471e7e83169d10a97b13785841e62aa8d51e9c0f196",
  "plan": "sha256:c75bccf4839e3bcb90317713e0b7f3062a0e099013ca5f784457bd2b9d8c3354",
  "environment": "sha256:b8ce969d8c5b512c76ae650cfd9d305aca0d27830811e663b787c642fa9652e5",
  "startedUtc": "2026-12-15T10:02:00Z",
  "windowSeconds": 5,
  "baseline": {
    "correlationId": "ord-2-baseline",
    "profileDigest": "sha256:8ba8496a2525ae171ffd104d632dede6ef418d9b95962a9d88e2fcdbc8d48d24",
    "outcome": "PASS",
    "observerHealthy": true,
    "reason": "One matching receipt during the complete five-second simulated window.",
    "evidenceIds": [
      "sim-2-baseline"
    ]
  },
  "clientOnly": {
    "correlationId": "ord-2-client",
    "profileDigest": "sha256:948fe603f61dc036b5c596dc09fe3ce3f3d30dc90f024c85f3c82db2ccab679d",
    "outcome": "FAIL",
    "observerHealthy": true,
    "reason": "No matching receipt during the five-second simulated window with a healthy observer.",
    "evidenceIds": [
      "sim-2-client"
    ]
  },
  "comparison": "CLIENT_GAP",
  "limitations": [
    "Synthetic format example only. Placeholder hashes and evidence IDs. No supporting ledger, real deployment or provider observation."
  ]
}
~~~

All fields shown are required. Reject unexpected properties in v1. IDs and revision strings use 1–100 ASCII letters, digits, underscores, periods or hyphens. Digests use sha256 followed by a colon and 64 lowercase hex digits. Use a valid UTC timestamp ending in Z, a positive integer window and nonempty lists with unique items. Reasons and limitations must contain non-whitespace text, at most 1,024 characters per string. For local execution replace synthetic values with actual runner observations and computed digests. Never relabel this example as an executed run.

---
type: chapter
project: AfterDev
chapter: 5
---
# Acceptance agreement

[[Knowledge index]]  /  05  ·  [[Paired execution]] · [[Result semantics]] · [[Human decisions]]  

A requirement moves from draft to reviewed to approved to superseded. Keep every version, approver, timestamp and scope difference. The two business parties approve the same revision. A new requirement after approval enters change review. Retain old reports under their original criteria. During the hackathon, clearly mark demo identities and approvals.

### A worked acceptance agreement

**Original request** — “Customers should get an email after purchase.”

**Clarification questions** — Which purchases qualify? How soon must the email arrive? What fields identify it? Are resends allowed? Which account must operate after handover? What is the allowed test provider? Who controls it? What happens if the inbox cannot be inspected?

| ID | Agreed example and measurement | Failure or unresolved condition |
|---|---|---|
| R-01 v1 · persistence | Create one synthetic order. Restart the app while retaining its database. From a new session read exactly one matching customer, order, currency and amount | Missing or incorrect record under valid observation fails. Unavailable read channel blocks |
| R-02 v1 · receipt | Within 120 seconds of accepted order, observe exactly one receipt for its unique recipient and reference with the correct amount and currency in the agreed test sink. Count through the full window | Missing, wrong or duplicate receipt fails when observation is healthy. Monitor outage blocks. Delivery after the window is recorded separately |
| R-03 v1 · export | Export the bounded test dataset. Independently parse CSV and compare IDs, currency, row counts and totals against the test fixture | Missing, duplicate or wrong row fails. Unsupported format or unavailable source requires explicit triage |
| R-04 v1 · deployment | From a clean authorized test environment, a reviewer follows the delivered instructions to build, migrate, start and execute the chosen checks | Record each undocumented intervention. Distinguish a missing deliverable from unavailable reviewer access |

Use integer minor currency units. A synthetic ₹49.00 order is AmountMinor 4900 with INR. Use isolated recipients and a unique per-profile correlation ID. The pair shares an input template and random seed. Normalize only the declared identity substitutions. For a short demo define a separate R-02 demo revision with a five-second observation window. Its outcome cannot satisfy the 120-second criterion.

### Human decision points

| Step | Person | Concrete action and record |
|---|---|---|
| Onboarding | Buyer and agency | Name authorized test environments, owners, allowed data, account scopes, expiry and deletion date |
| Scope | Client product owner | Choose expected outcomes, deadlines, priorities, exceptions and subjective design criteria |
| Feasibility | Developer | Review assumptions, mark legitimate mocks, dependencies and unsupported conditions. Agree to the version |
| Test validity | QA or domain reviewer | Check the expected answer independently of implementation. Approve critical tests and known negative cases |
| Resource control | Client administrator | Demonstrate administration, recovery, billing and transfer ability using redacted evidence. Record any dependency on another party |
| Routine repeat | Automation | Execute previously approved checks within scope. Escalate ambiguous, unstable or unavailable observations |
| Dispute | Independent technical reviewer | Reproduce from original artifacts, review objections, publish an appended resolution and invite retest |
| Acceptance | Authorized client | Accept, defer or accept with named exceptions. Record reasoning separately from technical outcomes |
| Security and IP | Qualified professionals | Review isolation before unfamiliar code, contracts before pilots, and disclosure strategy before a public technical reveal |

A human exception never turns a failed execution green. A successful retest creates a new observation linked to the old one. Both sides can inspect the same redacted evidence subject to agreed access controls.

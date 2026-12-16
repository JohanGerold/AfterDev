# AfterDev | Handover rehearsal
**Pilot proposal for a client and their development agency**  
Draft for discussion · One web application · One release · Three agreed workflows

## The decision
Can your team run the agreed parts of this release with the accounts and materials it will keep? We propose a supervised handover rehearsal before final acceptance. Both sides receive the same evidence and an opportunity to correct or challenge the results.

## What we will test
Select three workflows together. The following examples can be replaced before sign-off.

| Workflow | Acceptance condition | Evidence |
|---|---|---|
| Place an order | A new order remains visible to the same customer after the application restarts | Test order ID, redacted database record and second-session observation |
| Send a confirmation | Within two minutes the designated test inbox receives exactly one matching confirmation during the observation window | Inbox record matched to the order and test recipient |
| Export orders | The exported file contains the new order exactly once with the agreed total | Parsed export compared with the test data |

We will also attempt a fresh deployment from the agreed handover package in a client-controlled test environment. We will record any undocumented assistance needed to complete it. No production changes or real transactions are included.

## What each party provides
- **Client** designates an approver, supplies a disposable test environment and test accounts, confirms access to administration and recovery, and approves the expected outcomes.
- **Agency** identifies the release, supplies setup instructions, migrations, synthetic data, a dependency inventory and a technical contact. The agency confirms which services the client intends to retain.
- **AfterDev reviewer** confirms the supported stack and access before quoting, runs the checks, documents limitations and conducts one review meeting. Access is time-limited. Do not send passwords by email or include secrets in the handover package.

## What you receive
A release-specific report, a checklist of missing materials and account transfers, redacted observations for each test, reproduction steps, a named owner for each open item and a follow-up report after one retest. The original report remains available during the agreed review period.

| Finding | Next action |
|---|---|
| Observed pass | Client reviews the scope and evidence |
| Observed failure | Agency reproduces or challenges the finding |
| Blocked or inconsistent | Named owner restores observation or supplies clarification |
| Outside scope | Both parties agree separately on any extra work |

The client decides acceptance and payment. This review does not certify security, legal ownership, production reliability or future maintainability. It covers only agreed conditions and observation windows.

## Proposed commercial terms
**Pilot fee of ₹15,000** for one supported application, three workflows, one fresh deployment attempt, one review call and one retest within seven days of the report. Proposed turnaround is three business days after access and scope are confirmed. Infrastructure charges and out-of-scope work require separate agreement. The fee is independent of the outcome. Confirm confidentiality, evidence retention, deletion dates and authorized environments in writing before work starts.

Client approver __________________  Agency lead __________________  Reviewer __________________

Release __________________  Target date __________________  Evidence deletion date __________________

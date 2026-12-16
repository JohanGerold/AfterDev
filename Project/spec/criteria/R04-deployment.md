---
type: criterion-spec
project: AfterDev
owner: Claude
task: C1
specRevision: "1.0"
status: PROPOSAL_PENDING_HUMAN_QA
---
# R-04 Deployment: `R-04 v1` (human clean-machine setup)

Machine-readable twin: `../truth-tables/criteria-truth-tables.json` (section `R-04 v1`). Reason codes: `../reason-codes.json` (category `R-04`).

> **Evidence boundary.** Proposal. `R-04 v1` is a **human** criterion. It is never run, scored, inferred, or "passed" by a program. The oracle does not evaluate it. The backend only stores a human record and the verdict map reads that record.

## 1. The question

*"Can a person who did not build this app set it up from the delivered instructions on a clean machine, without help from the developer, and get it running?"*

## 2. Who may perform it

An **independent operator**: a named human who

1. did not write or edit the application or its README for this build,
2. is not the person submitting the evidence for this check, and
3. is recorded by name and role in the record (for the 4-person team in this project: Friend 1 for the rehearsal, per the build plan; a different person for any later buyer-side use).

If the operator edited the delivered files, or the developer assisted live, the check is not independent. The record says so and the result is `FAIL` with `R04_OPERATOR_NOT_INDEPENDENT` (not `BLOCKED`, because the setup-independence property was observed to be missing).

Automated installs (containers, CI, scripts the runner executes) **never** count as `R-04`. They may be recorded as supporting notes only.

## 3. Pair mapping

`R-04` has no baseline/clientOnly sides. It is a single human record and has **no** v1.0 pair file. The verdict map consumes it as a row with `comparison: null` and a single status.

## 4. Required evidence checklist

All items are required. A missing item gives `BLOCKED` with `R04_EVIDENCE_INCOMPLETE` (the check was not finished, not failed).

| # | Evidence item | Content |
|---|---|---|
| 1 | Operator identity | Name, role, and a statement of independence (did not write or edit the app or its README for this build) |
| 2 | Machine description | OS and version, whether the machine was clean (no prior installs of the app, its dependencies, or its data), date of last reset or fresh install, and how cleanliness was confirmed |
| 3 | Build identity | The short build fingerprint (first 12 hex characters of the build digest) of the delivered artifact being set up |
| 4 | Delivered inputs | List of exactly the files and documents the operator was given (README, repository tag or archive, environment variable names). Anything obtained elsewhere is listed as an undocumented step |
| 5 | Step log | Every command or action performed, in order, with the exact text of any error and what the operator did next |
| 6 | Undocumented steps | A (possibly empty) list of every step the operator had to do that the README did not state. Each is disclosed individually |
| 7 | Developer contact | An explicit yes or no: was the developer or builder asked anything during setup? If yes, what and when |
| 8 | Timing | Start and finish time (UTC) and total elapsed minutes |
| 9 | Startup evidence | Proof the app started: the `GET /health` result (`200` and `{"ok": true}`) captured by the operator, with time |
| 10 | Result statement | The operator's own statement: `SETUP_SUCCEEDED` or `SETUP_FAILED`, with a reason in the operator's words |
| 11 | Secrets check | Confirmation that no real credentials, real UPI IDs or personal data were used or committed |
| 12 | Record sign-off | Operator confirmation that the record is complete and a UTC timestamp |

## 5. Decision table (inputs are fields of the human record)

| # | Condition | Status | Primary reason |
|---|---|---|---|
| 1 | No record exists for this build | `PENDING` (not a failure, not a pass) | `R04_NOT_RECORDED` |
| 2 | Record exists but its build fingerprint differs from the build under check | `BLOCKED` | `R04_RECORD_STALE` (also sets `stale = true`) |
| 3 | Any required evidence item missing or empty | `BLOCKED` | `R04_EVIDENCE_INCOMPLETE` |
| 4 | Operator not independent (item 1) or developer assisted (item 7 = yes) | `FAIL` | `R04_OPERATOR_NOT_INDEPENDENT` |
| 5 | Result statement is `SETUP_FAILED` | `FAIL` | `R04_SETUP_FAILED` |
| 6 | Result is `SETUP_SUCCEEDED` and the undocumented-steps list is non-empty | `FAIL` | `R04_UNDOCUMENTED_STEPS` |
| 7 | Result is `SETUP_SUCCEEDED`, no undocumented steps, no developer contact, startup evidence present | `PASS` | `R04_SETUP_SUCCEEDED` |

Rules:

- A `PASS` after **disclosed** undocumented steps is not possible: the honest outcome is `FAIL` with the list, so the developer can fix the README. A retest on a **different clean machine or reset machine** with the corrected instructions is a new record.
- A record belongs to one build fingerprint. When the build changes the record becomes stale; it is kept as history, never edited.
- Corrections are new records that supersede, never edits of an old record.

## 6. How it enters the verdict

- `PENDING` leaves the verdict at "Ready to review, with notes" at best (all technical checks may pass, the human check is not recorded).
- `FAIL` is a confirmed required failure ("Fix these issues before paying") because the human observed it.
- `BLOCKED` or stale is "We couldn't finish checking".
- `PASS` allows "All agreed checks passed" only when every other required row also passes with no notes.

## 7. Required limitation text

*"Setup was performed once, by one named person, on one machine. It does not show that setup works on every machine, or that the app stays running."*

## 8. Human decisions that gate this document

1. Named operator for the rehearsal (proposed: Friend 1) and a named alternate.
2. Whether a retest on a reset machine counts as independent (proposed: yes, if the operator and instructions are unchanged apart from the corrections).
3. Whether `R-04` is required for every check or only for the handover tier (proposed: required for the verdict "All agreed checks passed" only; absent record is `PENDING`).

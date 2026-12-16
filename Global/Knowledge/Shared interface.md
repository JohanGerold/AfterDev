---
type: chapter
project: AfterDev
chapter: 9
---
# Shared interface

[[Knowledge index]]  /  09  ·  [[Result semantics]] · [[JSON example]] · [[Evidence invalidation]]  [[Project files]]

For M1 the integration surface is a JSON file, one criterion pair per record. This avoids blocking a viewer on an unfinished HTTP backend. The kit contains contracts/pair.schema.json and sample records. The schema describes the minimum exchange format. The semantic tests also enforce consistency that the schema alone cannot express.

| Field | Required meaning |
|---|---|
| schemaVersion, mode | Literal 1.0. Mode is simulation or local_fixture. All bundled examples are simulation |
| pairId, criterion, revision | Stable pair ID, requirement ID, approved revision |
| artifact, plan, environment | SHA-256 digest strings for the common build, test plan and invariant environment manifest. Exclude deliberate profile differences from the common manifest and record them separately |
| startedUtc, windowSeconds | UTC timestamp and explicit measurement window |
| baseline, clientOnly | Each contains correlationId, profileDigest, outcome, observerHealthy, reason, evidenceIds |
| comparison, limitations | Derived category and a nonempty array of scope limits. No arbitrary confidence score |

Use the exact serialized case in the schema. Evidence IDs point to local redacted records or a viewer’s evidence index. No URLs need to be fetched. Distinct profile and correlation identifiers are mandatory. A PASS or FAIL requires a functioning observation channel for the claim being decided. An unhealthy reader forces BLOCKED for that observation. A healthy observer alone does not rule out other blockers.

**Important boundary.** A self-reported digest is a label until independently computed and checked. The starter format cannot verify provenance, signature, authorization, timing or the truth of an observation. The runner must compare per-profile manifests before emitting a pair. A viewer should label a file without its supporting ledger “summary only”. Expand the contract through a reviewed version change before using it for pilots.

### Full evidence model for later stages

| Record | Minimum persistent fields |
|---|---|
| Project and agreement | Tenant, authorized actors, criterion revisions, signatures or approval records, criticality, scope and retention |
| Release | Commit, build digest, dependencies, recipe, builder identity, configuration versions, test dataset digest |
| Resource | Pseudonymous ID, resource type, control class, evidence source, review date, state version and expiry |
| Experiment | Pair ID, profile manifests, allowed differences, input seed, correlation IDs, observer health, clocks and cleanup |
| Observation | Subject, expected and normalized observed values, interval, origin, reason code and redacted evidence digest |
| Dependency | Source, relation, target, validity interval, source of knowledge and confidence limitations |
| Invalidation | Event ID, changed assumption, affected records, detection time, decision and scheduled checks |
| Human review | Dispute, original finding, proposed interpretation, reviewer, evidence, decision, superseding record |

Generate identifiers per tenant. A retry obtains a new attempt ID with the original job as parent. De-duplicate submission by an idempotency key, never by replacing previous results. Resolve concurrent approvals against an explicit agreement revision. A late job cannot restore fresh status to evidence that was invalidated while it ran.

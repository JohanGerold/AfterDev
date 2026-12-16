---
type: chapter
project: AfterDev
chapter: 6
---
# Paired execution

[[Knowledge index]]  /  06  ·  [[Independent testing]] · [[Result semantics]] · [[Evidence invalidation]]  

**Central hypothesis.** A workflow can change from independently operable to agency-dependent without a source change. A test selector that only sees files cannot distinguish these states. A static account inventory may already solve much of this problem. Measure what experimental observations add above that baseline.

### Proposed minimum architecture

~~~text
Human agreement → versioned test plan → trusted runner → two disposable copies
                                                  ├─ baseline + agency access
                                                  └─ client resources only
Test driver → order service → durable store and test mail transport
Independent reader → restart query and test inbox → per-criterion observations
Observations + environment manifest → paired report → review and retest
Resource change → invalidation log → selective plan → compare with full replay
~~~

For M1 use a local Python service and SQLite database per profile, plus a separate locally controlled mailbox process, a runner and a static browser viewer that imports JSON. A common Python standard-library implementation minimizes setup. This stack is a recommendation for the team’s fixture. The later commercial pilot can support a documented Next.js/Node.js/PostgreSQL application through an adapter. Keep the verifier independent of the stack under test. A hosted queue, graph database and container platform are optional later infrastructure.

**Roles inside the experiment.** The application can submit a message to the test transport. The runner reads independently collected messages. The application must not be the authority for its own result. A separate process in a trusted local demonstration is a useful observation point, but does not create a security boundary for unknown code. A local sink demonstrates test delivery only. It does not establish public email delivery.

### Paired run protocol

1. Freeze the approved criterion, test version, fixture seed, runner, observer type, resource manifest and permitted differences. Compute a digest of the build content. Store source revision separately. With interpreted code, hash the normalized manifest of executable files and locked dependencies. State which generated files are excluded.
2. Prepare isolated copies from equivalent data snapshots. Baseline has client resources plus authorized agency test resources. Client-only has only resources the buyer is expected to retain. Never withdraw live access. Model agency absence by constructing a dedicated environment that lacks those grants.
3. Record the client account’s independent state, agency availability and observer health. Verify the intended difference. Uncontrolled drift in artifact, data, clocks or unrelated settings makes the comparison inconclusive.
4. Confirm observer readiness with a known positive control unrelated to the order. Record bounded health coverage through the observation interval. Separate observation privileges from the capability removed in the experiment.
5. Create one order per profile with unique correlation IDs. Record submission and acceptance, then independently query the persisted order and the inbox. Compare normalized fields. Use elapsed time from a monotonic clock for deadlines and UTC for the audit trail.
6. Observe the complete window before declaring exactly one receipt. Ensure the check can detect duplicates and unexpected fields. Late delivery is evidence about timing. Unavailable observation is not evidence of non-delivery.
7. Emit separate findings for persistence and receipt. Preserve raw observations only where authorized. Export minimal redacted evidence and the reason for each decision.
8. If baseline passes and client-only fails, propose a resource dependency. Restore a candidate test capability in a fresh copy and repeat. Reverse the change and vary run order. Preserve contradictory outcomes and report candidate groups if causes cannot be separated.
9. Tear down disposable resources and record cleanup. A cancelled run, incomplete teardown or observer outage must be visible. Close access grants when the approved work ends.

**Research extension.** Use groups of related resources to narrow the next experiment. For two interchangeable providers, test neither, each alone and both. Do not assume that adding access always improves outcomes. Routing can switch to a broken preferred provider. If exhaustive combinations are too expensive, cap runs and name untested sets. Record which resources were merely used and which changes demonstrably altered outcomes.

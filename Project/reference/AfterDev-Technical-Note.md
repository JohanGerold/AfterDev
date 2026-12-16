# AfterDev | Technical investigation for patent counsel
**Private working draft. Keep out of public pitch materials until disclosure strategy is reviewed.**  
This is an AI-assisted design hypothesis. It is neither a patent application nor a patentability or freedom-to-operate opinion. No claim of novelty, implementation or human inventorship is made.

## Engineering problem
A workflow can retain the same source, executable and visible output while its ability to operate under a different set of resource permissions changes. An account can also be replaced without a repository event. A build-only comparison or a source-based test selector may therefore carry a result across an environment transition it never covered.

## Candidate experiment
Can a measured relationship between a workflow outcome and a resource permission determine which observations must be repeated after a change of account control? Compare with a static resource inventory that already tracks permission changes. If the simpler approach performs just as well, prefer it.

1. Define a requirement version, input generator, expected event relation, observation deadline and permitted owner classes. Require an observer outside the application. For mail, bind a unique test order, synthetic recipient and amount to the inbox observation. Check observer health with a separate positive control before interpreting absence.
2. Build once and deploy the same immutable artifact to isolated, resettable test environments. Align data snapshots, clocks and dependencies. Compare a baseline with authorized test resources against a client-only run. Never remove production access. Separate the observation channel from the resources being withheld.
3. If results differ, restore one resource group at a time in the isolated copy. Re-run with matched synthetic data and separate correlation IDs. Repeat the reversal to check reproducibility. Alternate run order to check time effects. Preserve a candidate set instead of assigning cause where interactions, quotas or non-determinism prevent isolation.
4. Store observed resource use separately from restoration effects. A workflow may call a service it can operate without. Multiple services can substitute for each other. Record the tested permission sets, observed pass/fail/unknown, observer health, observed resource identifiers and intervals. Never infer that all supersets pass. A newly enabled resource can change routing.
5. Index records by artifact digest, criterion version, test and observer versions, normalized environment and policy fingerprints, resource identities, provider configuration versions, validity window and control profile. Store references to credential versions, never raw credentials. Collect state only through authorized interfaces. If a provider cannot expose a reliable change signal, shorten validity or rerun.
6. On a permission, ownership, account, routing or observer event, select affected records and downstream conclusions. Recheck changed assumptions before reusing any result. A prior contrast helps prioritize the tests and select the next resource intervention. It cannot demonstrate the absence of other dependencies. Unknown scope triggers broader execution. Re-run all critical handover checks on the release candidate.
7. Preserve an immutable history. Show the original test release and date for inherited evidence. Bind new conclusions to observation IDs, the exact policy version and the reason for re-execution. A signature authenticates the report source and integrity only.

## Worked case
Baseline can use accounts C and A. Client-only can use C. With C disconnected the baseline passes via A, the client-only run fails, and restoring A repeatedly restores delivery. Record the dependency as conditional on C being unavailable. Connect C without modifying source. Repeat the pair. Both should now pass through C. If C later stops working, do not reuse the two-pass report. If inbox observation fails, invalidate delivery conclusions but preserve independently observed order persistence when its own conditions still hold.

## Comparisons and failure criteria
Compare full paired execution, source-only selection, source plus static resource configuration invalidation, and the measured approach. Use the same independent reference tests on every variant. Include a masked fallback, redundant accounts, observer outage, queue delay, missing event, stale manifest, a resource shared by workflows and a change irrelevant to any workflow. Use known defects and clean controls. Track missed failures, unnecessary executions, stale passes, blocked rate, reviewer minutes and total cost including initial discovery. Record disagreements with full testing and independently adjudicate them. Do not count blocked checks as successful detections. If an unsafe skip appears, remove that optimization until its assumptions are understood.

## Starting references for a professional search
- [WO2024056677A1](https://patents.google.com/patent/WO2024056677A1/en) covers source verification and dependencies available for an escrow build.
- [US20260072811A1](https://patents.google.com/patent/US20260072811A1/en) describes dependency analysis and selective regression testing.
- [US10474521B2](https://patents.google.com/patent/US10474521B2/en) addresses managed service fault injection and dependencies.
- [Metamorphic testing survey](https://idus.us.es/items/a8835a99-987a-4841-8f14-a4a824507ebd) describes checking relations between executions.
- [SLSA verification](https://slsa.dev/spec/v1.2/verifying-artifacts) describes checking build provenance and artifact identity.
- [Escode](https://www.escode.com/products/independent-build-verification/) and [Datadog](https://docs.datadoghq.com/getting_started/test_impact_analysis/) show adjacent commercial capabilities.

Search beyond these references in relevant patent families, claims, citations and non-patent literature. Search terms include differential permission testing, cloud exit testing, IAM policy regression, disaster recovery rehearsal, failure injection, configuration-aware regression selection, causal dependency discovery, delta debugging, minimal cut sets and assurance case evidence invalidation. Check filing and disclosure dates. A publication is not evidence of a currently enforceable right.

## Human records to prepare before counsel review
- Record each contributor's actual technical conception, experiments, dates, versions, alternatives and AI assistance. Do not attribute generated material to a human without a factual basis.
- List any public submissions, repositories, presentations or other disclosures with dates, audiences and confidentiality terms. Review hackathon, employment, sponsor and university agreements.
- Ask counsel to map the specific mechanism against prior art, assess software eligibility for target jurisdictions, advise on filing before disclosure and assess freedom to operate separately. Evaluate confidentiality if filing offers limited value.

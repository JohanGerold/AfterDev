---
type: chapter
project: AfterDev
chapter: 4
---
# Delivery milestones

[[Knowledge index]]  /  04  ·  [[Paired execution]] · [[Team responsibilities]] · [[Evaluation protocol]]  [[Task board]]

| Stage | Deliverable | Exit condition |
|---|---|---|
| M0 · shared vocabulary | Starter schema, examples and tests | All roles can consume the same examples and name their first tasks |
| M1 · real local experiment | Team-owned order service, durable store, separate test inbox, paired runner, evidence viewer | One real pair shows a saved order in both profiles and delivery in only one. A missing observer yields BLOCKED |
| M2 · evidence changes | Account-state change without a rebuild, dependency links, invalidation log, selective plan and full reference replay | Delivery goes stale on change. Persistence remains separately explainable. Full replay catches unsafe omissions |
| M3 · supervised handover | Fresh deploy from documented materials, restart check, CSV export, approval history, dispute and retest | Another person can reproduce the review from a clean setup and identify missing information |
| M4 · controlled pilots | Explicit access agreements, reviewed execution isolation, retention controls, operating cost and support process | A supervised pilot on authorized material with measured effort and client feedback |
| Research | Conditional dependency discovery, scheduling experiments, wider stacks, scientific and patent review | Adoption depends on comparative results, safety and business value |

**Scope trade-off.** If time is short, cut CSV export, live LLM calls, graph visualization, external providers and automated discovery first. Preserve the independent inbox, controlled profile difference, same-build evidence, missing-observer case and reproducible report. A dashboard backed only by mock data is a prototype.

**Deferred** — arbitrary public repository uploads, hosted multi-tenant execution, production credentials, real payments, autonomous remediation, comprehensive security certification, every framework, model training and claims of patent protection. The project can use a simple deterministic demo without any paid API.

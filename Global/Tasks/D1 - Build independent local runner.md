---
type: task
project: AfterDev
owner: Codex
---
# D1 - Build independent local runner

[[Task board]]  /  [[Codex home]]  ·  [[Dispatch protocol]]  ·  [[Handoff template]]

## Deliverable

Build independent local runner. Review [[Shared interface]] and [[Result semantics]] before exchanging results. Work locally on synthetic data only.

## Acceptance

Two stores, separate observer and distinct correlations. Emit actual local_fixture records for pass, gap and blocked cases.

## Prerequisites

No prerequisites.

## Relevant investigations

- [[L02 - Unavailable observer]]
- [[L03 - Simulated success]]
- [[L05 - Environment drift]]
- [[L10 - Volatile persistence]]
- [[L16 - Untrusted code]]
- [[L17 - Delivery scope]]

## Enables

- [[D2 - Implement invalidation in shadow mode]]
- [[I1 - Integrate local fixture and viewer]]

## Evidence

No execution recorded at setup. Antigravity adds links to dispatches, returns and independent review. See [[Decision log]] for changes to scope.

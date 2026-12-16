---
type: task
project: AfterDev
owner: Codex
---
# D2 - Implement invalidation in shadow mode

[[Task board]]  /  [[Codex home]]  ·  [[Dispatch protocol]]  ·  [[Handoff template]]

## Deliverable

Implement invalidation in shadow mode. Review [[Shared interface]] and [[Result semantics]] before exchanging results. Work locally on synthetic data only.

## Acceptance

Change only client availability. Trace affected observations and compare proposed plan with full run. Include one lost event case.

## Prerequisites

- [[D1 - Build independent local runner]]

## Relevant investigations

- [[L06 - Unchanged build]]
- [[L08 - Stale job completion]]
- [[L11 - Lost notifications]]
- [[L13 - Hidden dependencies]]
- [[L14 - Interacting providers]]
- [[L18 - Verification cost]]

## Enables

- [[C3 - Audit benchmark and findings]]
- [[D3 - Run independent setup rehearsal]]

## Evidence

No execution recorded at setup. Antigravity adds links to dispatches, returns and independent review. See [[Decision log]] for changes to scope.

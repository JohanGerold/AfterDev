---
type: limitation
project: AfterDev
owner: Codex
priority: P2
status: OPEN
---
# L11 - Lost notifications

[[Limitations register]]  /  P2  ·  [[Codex home]]  ·  [[D2 - Implement invalidation in shadow mode]]  ·  [[Evidence invalidation]]

## Failure to prevent

Silent provider state changes evade notifications.

## Reproduction or experiment

Drop an event and run reconciliation. Track detection delay and unavailable signals.

## Required result or fallback

Close the gap at the declared freshness boundary or require a new check. Do not promise real-time coverage.

## Investigation record

Open at setup. Before claiming a fix, attach a [[Finding template|finding]] with input, expected and observed behaviour, minimal reproduction, proposed alternative, evidence and residual risk. Antigravity records the reviewed disposition here and links the handoff. A procedural safeguard can mitigate a risk without eliminating it.

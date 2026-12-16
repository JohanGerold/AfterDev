---
type: limitation
project: AfterDev
owner: Codex
priority: P1
status: OPEN
---
# L08 - Stale job completion

[[Limitations register]]  /  P1  ·  [[Codex home]]  ·  [[D2 - Implement invalidation in shadow mode]]  ·  [[Evidence invalidation]]

## Failure to prevent

A state change races a running test.

## Reproduction or experiment

Disconnect the test sender before the prior job publishes. Deliver duplicated and old events.

## Required result or fallback

No late result can restore stale status. Reconcile event versions.

## Investigation record

Open at setup. Before claiming a fix, attach a [[Finding template|finding]] with input, expected and observed behaviour, minimal reproduction, proposed alternative, evidence and residual risk. Antigravity records the reviewed disposition here and links the handoff. A procedural safeguard can mitigate a risk without eliminating it.

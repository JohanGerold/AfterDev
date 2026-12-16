---
type: limitation
project: AfterDev
owner: Codex
priority: P1
status: OPEN
---
# L06 - Unchanged build

[[Limitations register]]  /  P1  ·  [[Codex home]]  ·  [[D2 - Implement invalidation in shadow mode]]  ·  [[Evidence invalidation]]

## Failure to prevent

Git-only invalidation misses account changes.

## Reproduction or experiment

Disconnect client mail without a new build. Replay with the same digest.

## Required result or fallback

Affected evidence becomes stale and a fresh pair reveals the changed outcome.

## Investigation record

Open at setup. Before claiming a fix, attach a [[Finding template|finding]] with input, expected and observed behaviour, minimal reproduction, proposed alternative, evidence and residual risk. Antigravity records the reviewed disposition here and links the handoff. A procedural safeguard can mitigate a risk without eliminating it.

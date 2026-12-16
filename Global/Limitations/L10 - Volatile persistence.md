---
type: limitation
project: AfterDev
owner: Codex
priority: P1
status: OPEN
---
# L10 - Volatile persistence

[[Limitations register]]  /  P1  ·  [[Codex home]]  ·  [[D1 - Build independent local runner]]  ·  [[Independent testing]]

## Failure to prevent

In-memory persistence creates a false pass.

## Reproduction or experiment

Restart the real application process using a retained volume. Query via a new session and compare exact fields.

## Required result or fallback

Durable variant passes and volatile variant fails. Process identity change is recorded.

## Investigation record

Open at setup. Before claiming a fix, attach a [[Finding template|finding]] with input, expected and observed behaviour, minimal reproduction, proposed alternative, evidence and residual risk. Antigravity records the reviewed disposition here and links the handoff. A procedural safeguard can mitigate a risk without eliminating it.

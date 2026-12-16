---
type: limitation
project: AfterDev
owner: Codex
priority: P1
status: OPEN
---
# L05 - Environment drift

[[Limitations register]]  /  P1  ·  [[Codex home]]  ·  [[D1 - Build independent local runner]]  ·  [[Paired execution]]

## Failure to prevent

Client-only comparison contains unrelated drift.

## Reproduction or experiment

Change one non-permitted input between profiles. Capture manifests before execution.

## Required result or fallback

Reject the comparison and name the drift. Rebuild from aligned inputs.

## Investigation record

Open at setup. Before claiming a fix, attach a [[Finding template|finding]] with input, expected and observed behaviour, minimal reproduction, proposed alternative, evidence and residual risk. Antigravity records the reviewed disposition here and links the handoff. A procedural safeguard can mitigate a risk without eliminating it.

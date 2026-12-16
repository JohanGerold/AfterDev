---
type: limitation
project: AfterDev
owner: Codex
priority: P1
status: OPEN
---
# L03 - Simulated success

[[Limitations register]]  /  P1  ·  [[Codex home]]  ·  [[D1 - Build independent local runner]]  ·  [[Independent testing]]

## Failure to prevent

App reports success without a durable side effect.

## Reproduction or experiment

Use build C and a healthy independent sink. Restart the sample application.

## Required result or fallback

No matching receipt fails R-02 even when the screen says sent. R-01 is separate.

## Investigation record

Open at setup. Before claiming a fix, attach a [[Finding template|finding]] with input, expected and observed behaviour, minimal reproduction, proposed alternative, evidence and residual risk. Antigravity records the reviewed disposition here and links the handoff. A procedural safeguard can mitigate a risk without eliminating it.

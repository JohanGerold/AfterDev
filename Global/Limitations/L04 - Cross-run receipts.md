---
type: limitation
project: AfterDev
owner: Claude
priority: P1
status: OPEN
---
# L04 - Cross-run receipts

[[Limitations register]]  /  P1  ·  [[Claude home]]  ·  [[C2 - Prepare independent fault fixtures]]  ·  [[Independent testing]]

## Failure to prevent

A receipt from another profile or previous run satisfies the test.

## Reproduction or experiment

Seed an unrelated receipt matching amount but with an old correlation ID. Send duplicate and wrong-amount variants.

## Required result or fallback

Only the correct run, recipient and order match. Wrong or duplicate evidence cannot pass.

## Investigation record

Open at setup. Before claiming a fix, attach a [[Finding template|finding]] with input, expected and observed behaviour, minimal reproduction, proposed alternative, evidence and residual risk. Antigravity records the reviewed disposition here and links the handoff. A procedural safeguard can mitigate a risk without eliminating it.

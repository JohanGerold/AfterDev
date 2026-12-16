---
type: limitation
project: AfterDev
owner: Claude
priority: P2
status: OPEN
---
# L12 - Timing and retries

[[Limitations register]]  /  P2  ·  [[Claude home]]  ·  [[C1 - Write versioned criteria and truth table]]  ·  [[Acceptance agreement]]

## Failure to prevent

Timing, queue delay and flaky tests distort conclusions.

## Reproduction or experiment

Exercise just before, at and after deadline. Inject duplicates near the end. Repeat in alternating order.

## Required result or fallback

Use an explicit inclusive deadline, record clock uncertainty and preserve instability. No retry-until-green.

## Investigation record

Open at setup. Before claiming a fix, attach a [[Finding template|finding]] with input, expected and observed behaviour, minimal reproduction, proposed alternative, evidence and residual risk. Antigravity records the reviewed disposition here and links the handoff. A procedural safeguard can mitigate a risk without eliminating it.

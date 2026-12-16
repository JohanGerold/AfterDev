---
type: limitation
project: AfterDev
owner: Codex
priority: P2
status: OPEN
---
# L13 - Hidden dependencies

[[Limitations register]]  /  P2  ·  [[Codex home]]  ·  [[D2 - Implement invalidation in shadow mode]]  ·  [[Evidence invalidation]]

## Failure to prevent

Hidden dynamic dependencies make selective reuse unsafe.

## Reproduction or experiment

Remove an edge from the sample graph and introduce a shared configuration change.

## Required result or fallback

Unknown scope expands to broader execution. Disable skipping where shadow runs disagree.

## Investigation record

Open at setup. Before claiming a fix, attach a [[Finding template|finding]] with input, expected and observed behaviour, minimal reproduction, proposed alternative, evidence and residual risk. Antigravity records the reviewed disposition here and links the handoff. A procedural safeguard can mitigate a risk without eliminating it.

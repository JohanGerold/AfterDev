---
type: limitation
project: AfterDev
owner: Claude
priority: P1
status: OPEN
---
# L09 - Faulty reference

[[Limitations register]]  /  P1  ·  [[Claude home]]  ·  [[C3 - Audit benchmark and findings]]  ·  [[Evaluation protocol]]

## Failure to prevent

A broken full-suite reference hides missed defects.

## Reproduction or experiment

Use independently seeded defects and a held-out expected ledger. Include a known defect both selectors miss.

## Required result or fallback

Report absolute detection and planner disagreement separately. Reviewer adjudicates bad expectations.

## Investigation record

Open at setup. Before claiming a fix, attach a [[Finding template|finding]] with input, expected and observed behaviour, minimal reproduction, proposed alternative, evidence and residual risk. Antigravity records the reviewed disposition here and links the handoff. A procedural safeguard can mitigate a risk without eliminating it.

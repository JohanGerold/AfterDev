---
type: chapter
project: AfterDev
chapter: 2
---
# Original materials

[[Knowledge index]]  /  02  ·  [[Project mandate]] · [[Shared interface]] · [[Hackathon demonstration]]  [[Project files]]

**Historical inventory** — the original kit has been reorganized. See [[Project files]] for current paths. Use [[Task board]] and [[Limitations register]] instead of snapshot CSV files.

| Item in companion kit | Observed behaviour or purpose | Limits |
|---|---|---|
| reference/AfterDev-Lab.html | Offline JavaScript runs two in-memory stores, shows paired outcomes and downloads synthetic JSON | Same script plays application and observer. No real processes, database, network, access verification, event-driven selection or durable history |
| tests/lab.cjs | Node test exercises three builds × three conditions and checks status pairs plus basic output | Simulated DOM. No browser rendering, download or production verification |
| reference/AfterDev-Pilot.md | Customer-facing draft for a supervised review | No signed agreement or validated price |
| reference/AfterDev-Technical-Note.md | Private invention hypothesis and search leads | No conclusion about novelty, ownership or freedom to operate |
| contracts/, examples/ and tests/check_contract.py | Starter interchange format, synthetic records and consistency tests | A contract for collaborators. Records are examples, never customer evidence |
| roles/ and coordination/ | Assignment prompts, backlog, open issues and handoff template | Static files. No background synchronization or task execution |

The initial lab maps build A to agency fallback, B to client-only sending and C to a success message without dispatch. With the client disconnected, A returns PASS/FAIL, B returns FAIL/FAIL and C returns FAIL/FAIL. With the client connected, A and B return PASS/PASS and C still fails twice. When the inbox is unavailable all three pairs are BLOCKED/BLOCKED. The lab models the unavailable observer as a third account choice. The real implementation must make delivery access and observer availability independent variables.

The lab always inserts a record, does not restart a process and uses the same order ID across separate in-memory arrays. It reruns both tests every time. Its history disappears on reload. Its strong wording about agency dependence must be softened in the product until replication and restore checks support that conclusion. Keep the lab as a teaching aid. Preserve its synthetic label if used during a presentation.

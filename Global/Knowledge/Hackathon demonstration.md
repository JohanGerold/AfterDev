---
type: chapter
project: AfterDev
chapter: 16
---
# Hackathon demonstration

[[Knowledge index]]  /  16  ·  [[Delivery milestones]] · [[Reviewer experience]] · [[Pilot strategy]]  [[Demo checklist]]

Assuming a 48-hour event for planning only, spend hours 0–4 on shared examples and environment setup, 4–16 on parallel runner, viewer and oracle work, 16–24 on first integration, 24–34 on change detection and hard cases, 34–42 on independent replay and measurements, and the last six hours on defect fixes and rehearsal. Adjust to the actual event and available humans.

**Three-minute story**

- **0:00–0:25.** Show one successful order and the actual receipt. Ask whether the business can keep sending them when the agency leaves.
- **0:25–1:00.** Show both copies with the same artifact. Only agency access differs. Persistence passes twice but only the baseline receives the receipt.
- **1:00–1:40.** Connect the client sender in the test fixture. Run again. Show both independent observations and separate order IDs.
- **1:40–2:15.** Change only account availability. Show identical build digest, stale receipt evidence and the selected retest. If only shadow mode exists, label savings as estimated.
- **2:15–2:40.** Disable the observation channel. The system reports missing proof without blaming the developer.
- **2:40–3:00.** Show the named fix, limitations and review action. Give measured numbers with denominators or state that evaluation remains pending.

If live integration fails, use dated redacted evidence from a real prior run and identify it as a replay. If no real run exists, use the labelled lab simulation. Never present the offline lab as an independent deployment test.

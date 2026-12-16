---
type: chapter
project: AfterDev
chapter: 7
---
# Independent testing

[[Knowledge index]]  /  07  ·  [[Acceptance agreement]] · [[Evaluation protocol]] · [[Execution boundaries]]  

| Technique | Example | Blind spot |
|---|---|---|
| Independent oracle | Compare the exported total to a test ledger prepared before execution | The ledger itself may encode a misunderstood requirement |
| Metamorphic relation | With fixed unit cost and no discounts, doubling quantity doubles the subtotal | Tax rounding and volume pricing require explicit preconditions |
| Generated inputs | Multiple seeds, currencies, product IDs, users and boundary quantities | Random inputs cannot prove exhaustive coverage. Save seeds for replay |
| Restart and session changes | Query the order after a real application restart with the same data volume | Only tested failure modes are covered |
| Cross-layer checks | Browser success, API result, database read and independent test inbox | Shared data sources may make evidence appear more independent than it is |
| Fault-seeded fixtures | Team-owned sample variants omit a write, duplicate a message or return a fixed total | An ineffective detector can pass handpicked easy examples |
| Visual regression | Mask explicitly approved dynamic regions and compare stable viewport captures | Visual similarity cannot establish backend correctness |
| Independent build | A reviewer replays documented setup on a clean machine | A build alone does not establish client control or service continuity |

The accepted expectation comes from the business agreement. Never derive it solely from the code being evaluated. Use short deterministic checks first. Add model-assisted test suggestions only when their incremental benefit can be evaluated.

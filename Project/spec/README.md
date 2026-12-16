# Project/spec index (task C1, spec revision 1.0)

Status: proposal, pending human QA review. Nothing here has been run against a real runner or oracle.

| File | Purpose |
|---|---|
| `criteria/R01-persistence.md` | `R-01 v1` and `R-01-restart v1` |
| `criteria/R02-receipt.md` | `R-02 v1`, `R-02-demo v1`, `R-02-confirm v1`, `R-02-fc v1`, timing, settlement, coverage |
| `criteria/R04-deployment.md` | `R-04 v1` (human clean-machine setup) |
| `criteria/R05-payment.md` | `R-05 v1` (`R-05a`, `R-05b`, `R-05c`) |
| `truth-tables/pair-comparison.json` | the nine ordered outcome pairs and side-preservation rules |
| `truth-tables/criteria-truth-tables.json` | decision tables, golden cases, parameters, revision bindings, diagnostic profile matrix |
| `reason-codes.json` | canonical reason-code registry |
| `verdict-map.v1.json` | buyer verdict precedence and test vectors |
| `viewer-labels.json` | plain-English labels, reason-code copy, developer message templates |
| `observation-interface.v1.md` | file-based runner to oracle handoff |
| `../tests/oracle/malformed-input/` | shared Python and JavaScript malformed-input corpus |

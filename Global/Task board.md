---
type: board
project: AfterDev
---
# Task board

[[Start Here]] · [[Dispatch protocol]] · [[Handoff index]] · [[Limitations register]]

**Writer** — Antigravity. This is the live task status. A task page defines acceptance. Use a unique run ID per attempt. Record the dispatch before calling an agent and link its return here. No task has been dispatched during setup.

| Task | Owner | Depends on | Status | Latest dispatch or evidence |
|---|---|---|---|---|
| [[C1 - Write versioned criteria and truth table]] | [[Claude home]] | None | VERIFIED | [[20261216-009-C1-Claude]] |
| [[D1 - Build independent local runner]] | [[Codex home]] | None | VERIFIED | [[20261216-011-D1-Codex]] |
| [[A1 - Import and explain JSON]] | [[Antigravity home]] | None | VERIFIED | `Project/viewer/codex-design/{afterdev-api.js,live-report.js}` + `Project/tests/viewer/test_parity.mjs` |
| [[C2 - Prepare independent fault fixtures]] | [[Claude home]] | C1 | VERIFIED | [[20261216-010-C2-Claude]] |
| [[D2 - Implement invalidation in shadow mode]] | [[Codex home]] | D1 | VERIFIED | [[20261216-012-D2-Codex]] |
| [[A2 - Show history and disputes]] | [[Antigravity home]] | A1 | VERIFIED | `Project/viewer/codex-design/{check.html,live-report.js}` + `test_viewer_security.mjs` |
| [[I1 - Integrate local fixture and viewer]] | [[Codex home]] | C1 D1 A1 | VERIFIED | [[20261216-013-I1-Codex]] |
| [[C3 - Audit benchmark and findings]] | [[Claude home]] | C2 D2 I1 | VERIFIED | [[20261216-014-C3-Claude]] |
| [[A3 - Run presentation rehearsal]] | [[Antigravity home]] | A2 I1 | VERIFIED | Live FastAPI + real Claude oracle + 7/7 Chrome headless rehearsal verified |
| [[D3 - Run independent setup rehearsal]] | [[Codex home]] | D2 I1 | VERIFIED | [[20261216-015-D3-Codex]] + [[20261217-016-FRIEND1-Codex]] (live Docker WSL2 `READY`/`PASS`, clean-venv `rehearse_clean_env.py`, 3-person `blind_custodian.py`) |
| [[G1 - Review release and disclosure]] | Human project lead | C3 A3 D3 | OPEN | Ready for human review (`C1`–`D3`, `A1`–`A3`, `I1` verified) |

## State rules

OPEN → CLAIMED → IN REVIEW → VERIFIED. Use BLOCKED with a named reason or reopen on contradictory evidence. Start C1, D1 and A1 independently. Only G1 belongs to the human project lead. A passing schema check is never sufficient for product verification.

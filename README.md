# AfterDev

> **Can the buyer keep operating the software when the original developer leaves?**

AfterDev is a paired-execution and independent-verification project designed to test whether a delivered web application remains operable under **client-only** accounts and resources—even when the Git commit / build artifact has not changed.

> **Private repository notice:** This repository is **private** and contains pre-disclosure research and pilot notes (`Global/Knowledge/Pilot strategy.md`, `Global/Knowledge/Invention research.md`, `Global/Knowledge/Human decisions.md`, `Project/reference/AfterDev-Technical-Note.md`, `Project/reference/AfterDev-Pilot.md`). Do not publish contents externally or paste real credentials into the repository.

---

## Start Here

1. Read [`Start Here.md`](Start%20Here.md) for the Obsidian vault map and core concepts.
2. Read [`Global/Architecture and Limitations Review.md`](Global/Architecture%20and%20Limitations%20Review.md) for the converged 3-agent audit (`Claude` + `Codex` + `Antigravity`), confirmed M0 bugs, limitations (`L01`–`L26`), and the agreed `## Solution`.
3. Check [`Global/Task board.md`](Global/Task%20board.md) and [`Global/Dispatch protocol.md`](Global/Dispatch%20protocol.md) for active tasks and rules.
4. **Building App 1 (Tricky/Dummy) or App 2 (Real Storefront + UPI Checkout)?** Read [`TARGET_APPS_SPEC.md`](TARGET_APPS_SPEC.md) and check the GitHub Issues tab for your assignment.
5. **Collaborating with your own Claude / AI session?** Read [`CONTRIBUTING.md`](CONTRIBUTING.md) first before creating a branch or opening a PR.

---

## Repository Layout & Ownership

| Path | Purpose | Primary Owner |
|---|---|---|
| `Global/` | Shared knowledge base (20 chapters), live task board, dispatches, findings, handoffs, decision log, limitations (`L01`–`L26`) | Antigravity (curates indexes); all contributors add unique files in `Global/Findings/` and `Global/Handoffs/<owner>/` |
| `Local/` | Role homes, first assignments, notebooks, session logs | Respective owner only (`Antigravity`, `Claude`, `Codex`) |
| `Project/contracts/` | Shared JSON contracts (`pair.schema.json` v1.0; future `ledger-v0.schema.json`) | Codex implements after Claude semantic + Antigravity compatibility review |
| `Project/examples/` | 9 synthetic v1.0 example pairs (`01-pass-pass.json`–`09-blocked-pass.json`) | Shared starter kit |
| `Project/spec/`, `Project/benchmark/`, `Project/tests/oracle/` | Versioned criteria, independent expected ledgers, fault corpus, oracle tests | Claude (and Claude collaborators via PR) |
| `Project/runner/`, `Project/fixture/`, `Project/planner/`, `Project/tests/integration/` | Local paired runner, team-owned fixture, shadow-mode invalidation planner, integration tests | Codex |
| `Project/viewer/`, `Project/tests/viewer/` | Static import-first JSON evidence viewer and tests | Antigravity |
| `Project/reference/` | Legacy offline simulation (`AfterDev-Lab.html` — frozen reference) & draft notes | Reference only |
| `Tools/` | Vault link validator (`check_vault.py`) and Graphify refresher (`refresh_graph.py`) | Antigravity |

---

## Quick Verification Checks

Requires **Python 3.10+** (with `jsonschema >= 4.18`) and **Node.js 18+**:

```powershell
# 1. Starter contract & synthetic example checks
python Project/tests/check_contract.py

# 2. Legacy lab reference check (run from Project/)
Push-Location Project; node tests/lab.cjs; Pop-Location

# 3. Obsidian vault link integrity check (note: requires graphify-out/ locally if generated)
python Tools/check_vault.py
```

*(Note: `graphify-out/` is gitignored as a generated local artifact. To build it locally if you have `graphifyy` installed, run `Tools/refresh_graph.py`.)*

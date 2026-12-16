# Collaborating on AfterDev (Multi-AI & Teammate Guide)

This repository coordinates **Antigravity** (coordinator & viewer), **Codex** (runner, fixture, planner & integration), **Claude** (spec, independent oracle & benchmarks), and **teammates running their own Claude Code / AI sessions** via GitHub branches and Pull Requests.

---

## 1. Golden Rules (Prevent Merge Conflicts & Drift)

1. **Never push directly to `main`.** Always pull latest `main` and create a dedicated branch:
   ```bash
   git checkout main
   git pull origin main
   git checkout -b afterdev/<your-name>/<task-or-topic>
   ```
   Example: `afterdev/alex/c1-truth-table` or `afterdev/sam/oracle-json-corpus`.
2. **Do not edit coordinator-owned shared indexes directly on feature branches.**
   To avoid merge conflicts across concurrent AIs, leave these files to Antigravity on PR merge:
   - `Global/Task board.md`
   - `Global/Decision log.md`
   - `Global/Handoff index.md`
   - `Global/Dispatches/*` (unless explicitly asked by the project lead)
   - Other owners' `Local/` directories (`Local/Antigravity/`, `Local/Codex/`)
3. **Always create uniquely named files for handoffs & findings:**
   - Handoff return: `Global/Handoffs/Claude/<YYYYMMDD>-<seq>-<task>-<your-name>-return.md` (copy structure from `Global/Templates/Handoff template.md`)
   - Counterexample / finding: `Global/Findings/<YYYYMMDD>-<seq>-<issue-id>-<your-name>.md` (copy structure from `Global/Templates/Finding template.md`)
   - **Unique note filenames rule:** Every `.md` file inside `Global/` and `Local/` MUST have a globally unique filename stem (case-insensitive) so Obsidian links never collide.
4. **Stay inside your assigned write boundary:**
   - **Claude collaborators (Spec / Oracle / Benchmarks / Audits):** `Project/spec/`, `Project/benchmark/`, `Project/tests/oracle/`, plus unique new files in `Global/Findings/` and `Global/Handoffs/Claude/`.
   - **Proposals across boundaries:** If you find a bug in `Project/contracts/`, `Project/runner/`, `Project/viewer/`, or `Tools/`, open a finding or PR proposal rather than silently rewriting another owner's contract.
5. **Distinguish facts from proposals & never commit secrets:**
   - Clearly label **simulation**, **real measurement (`local_fixture`)**, and **proposal**.
   - Never commit `.env` files, API keys, real credentials, customer data, or `graphify-out/`.
   - Never run or publish private research chapters (`17–19` or `Project/reference/AfterDev-Technical-Note.md`) outside this private repository.

---

## 2. How to Onboard Your Claude Code Session

Clone the repository and open Claude Code in the repo root. Claude automatically loads `CLAUDE.md`. Give your Claude session a scoped prompt like:

```text
Read Start Here.md, CONTRIBUTING.md, Global/Dispatch protocol.md, Global/Task board.md, and Global/Architecture and Limitations Review.md.
I am collaborating on branch afterdev/<your-name>/<topic>.
Do not modify main or Antigravity-owned Global index files (Task board, Decision log, Handoff index).
Focus strictly on <task or finding>, run local checks, save a uniquely named handoff under Global/Handoffs/Claude/, and summarize what is ready for PR review.
```

---

## 3. Pre-PR Verification Checklist

Before opening a Pull Request to `main`:

- [ ] Your branch is rebased or merged cleanly against latest `origin/main`.
- [ ] `python Project/tests/check_contract.py` passes (if touching contracts, examples, or oracle validators).
- [ ] Every new `.md` file under `Global/` or `Local/` has a unique filename and valid Obsidian wiki links (avoid raw double-bracket placeholders inside code blocks until `Tools/check_vault.py` is updated to ignore fences).
- [ ] If you ran tests, include the exact commands and observed outputs in your handoff note (`Global/Handoffs/Claude/<run-id>-return.md`).
- [ ] In your PR description, list:
  1. Target task or limitation IDs (e.g., `C1`, `L04`, `L12`)
  2. Link to your handoff note path
  3. Exact checks executed (and any checks you could not run)
  4. Any contract/cross-team questions for Antigravity, Codex, or the project lead

Antigravity will review the PR, verify evidence against the acceptance criteria, reconcile `Global/Task board.md` / `Global/Handoff index.md` / `Global/Decision log.md`, refresh Graphify, and merge to `main`.

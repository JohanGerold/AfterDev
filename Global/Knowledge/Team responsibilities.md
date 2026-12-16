---
type: chapter
project: AfterDev
chapter: 13
---
# Team responsibilities

[[Knowledge index]]  /  13  ·  [[Delivery milestones]] · [[Open research]] · [[Human decisions]]  [[Dispatch protocol]] · [[Task board]]

**Current operating rule** — [[Dispatch protocol]] governs the shared C:\WoxHack workspace. Source paths below are relative to Project except Local and Global. The same-directory workflow is preferred here. Branches are optional if a Git repository is created later.

**Antigravity coordinates both workers and reviews their returns.** They divide files by responsibility and work without direct communication between AI products. The project lead can reassign an owner in writing. The roles are interchangeable if tools differ.

| Assistant | Responsibility | Exclusive working paths | First task |
|---|---|---|---|
| Claude | Specification and independent evaluation | spec/, benchmark/, tests/oracle/, Local/Claude/ | C1 |
| Codex | Runner and integration | runner/, fixture/, planner/, tests/integration/, Local/Codex/ | D1 |
| Antigravity | Evidence viewer and review workflow | viewer/, tests/viewer/, Local/Antigravity/ | A1 |

### Starting messages that also work without the kit

**Claude · C1** — Write the agreed receipt criterion, independent expected results and negative cases. Use the supplied records to challenge the interpretation, then create cases independently of runner code. Do not read predicted outcomes as ground truth. Primary limitation IDs: L01 L04 L07 L09 L12 L15 L22 L25.

**Codex · D1** — Implement an actual local paired run on a team-owned fixture. Save and read an order across restart and observe a separate local inbox. Emit contract-compatible records, preserve blocked states and provide reproducible commands. Keep this separate from the pre-existing lab. Primary limitation IDs: L02 L03 L05 L06 L08 L10 L11 L13 L14 L16 L17 L18 L24.

**Antigravity · A1** — Build the import-first viewer against the synthetic records. Explain both profiles, scope, missing proof and who acts next. Reject invalid imports and show simulation labels. Add accessible text alternatives and empty, error, stale and disputed states. Primary limitation IDs: L19 L20 L21 L23 L26.

### Coordination without shared memory

- **Same repository.** Start all three from the same recorded base revision, use separate branches or isolated working copies, and publish one reviewable change per task. Suggested names are afterdev/claude-spec, afterdev/codex-runner and afterdev/antigravity-viewer. Never reset another person’s work. Record exact paths and base revision.
- **Separate sessions or machines.** Antigravity passes the current task and contract version to each assistant. Each returns its patch or changed files, handoff and test outputs. The lead or designated integrator transfers only relevant deltas and the latest approved decisions. No external chat history is assumed.
- **Without repository access.** Return files with intended paths, sample inputs and runnable test instructions. Say which checks could not be performed. Do not claim to have merged or executed anything.
- **Single writer for shared files.** Antigravity owns dispatch, the shared board, integration sequencing and top-level documentation. Codex owns the technical integration tests and approved contract edits. Claude reviews semantic changes. Antigravity confirms that imports still render. Any role can propose a change in its own handoff. Version incompatible changes and supply migration examples. Do not silently change the meaning of a field.
- **Conflict resolution.** Reproduce the discrepancy on a minimal fixture. Check the latest approved requirement, decision history, contract and test evidence in that order. Split technical defects from unresolved business choices. Preserve competing results until a reviewer resolves the discrepancy. Never settle factual disagreements by AI majority vote.
- **Task state.** Use OPEN → CLAIMED → IN REVIEW → VERIFIED or BLOCKED. Each owner writes under Global/Handoffs/<name>/ with one dated handoff per task and attempt. The live task board is authoritative. Antigravity reconciles the shared board from those records. If a dependency is missing, use a labelled fixture and continue unrelated work.
- **Merge order.** Freeze the shared example format, branch in parallel for C1/D1/A1, integrate I1 with the viewer and actual local output, then evaluate D2 against C2. Merge only reviewed, reproducible work. Record any deferred demonstration claims. A fresh checkout rehearsal precedes a public presentation.

### Backlog and acceptance tests

| Task | Owner | Depends on | Deliverable | Done when |
|---|---|---|---|---|
| C1 | Claude | None | Write versioned criteria and truth table | Cover all nine ordered status pairs, time boundaries, observer failure and duplicate receipt. |
| D1 | Codex | None | Build independent local runner | Two stores, separate observer and distinct correlations. Emit actual local_fixture records for pass, gap and blocked cases. |
| A1 | Antigravity | None | Import and explain JSON | Render every bundled valid example and reject malformed input. Display mode, window, limitations and both reasons. |
| C2 | Claude | C1 | Prepare independent fault fixtures | Separate clean controls, held-out seeds, late events, shared fallback and counterexamples. Record expected decisions without calling runner logic. |
| D2 | Codex | D1 | Implement invalidation in shadow mode | Change only client availability. Trace affected observations and compare proposed plan with full run. Include one lost event case. |
| A2 | Antigravity | A1 | Show history and disputes | Preserve old evidence and visible objections. Show stale before retest and do not overwrite a failure on exception. |
| I1 | Codex | C1 D1 A1 | Integrate local fixture and viewer | Produce actual record, validate and import. Document clean start, stop, reset and supported platform. |
| C3 | Claude | C2 D2 I1 | Audit benchmark and findings | Publish raw case counts, blocked cases, missed changes, costs and discrepancies. Reopen unsafe skip rules. |
| A3 | Antigravity | A2 I1 | Run presentation rehearsal | Test a narrow and wide viewport with keyboard and invalid inputs. Prepare a clearly labelled simulation fallback. |
| D3 | Codex | D2 I1 | Run independent setup rehearsal | A second operator starts clean, records undocumented actions and tests restart, deployment and export scope. |
| G1 | Project lead | C3 A3 D3 | Review release and disclosure | Resolve claims, demo scope, permissions and IP review. Label uncompleted work. |

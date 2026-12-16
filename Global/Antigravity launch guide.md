---
type: guide
project: AfterDev
---
# Antigravity launch guide

[[Start Here]] · [[Antigravity first assignment]] · [[Claude first assignment]] · [[Codex first assignment]] · [[Dispatch protocol]]

## First message for the human to send

> Open C:\WoxHack as the AfterDev workspace. Read Start Here.md and Local/Antigravity/Antigravity first assignment.md. Start the first round under Global/Dispatch protocol.md. Dispatch C1 to Claude and D1 to Codex with separate run IDs. Take A1 yourself. Review the returned evidence and update Global/Task board.md. Keep everything local to the approved project and report real blockers.

## Invocation from Antigravity

Prefer the integration available in the user's Antigravity session. Provide the workspace root, exact new dispatch path, relevant first assignment note and expected return path. Confirm that both workers see the same folder. Use the correct account and existing permission settings. Only send approved project context to model providers.

If a local terminal is the chosen integration, below are **interactive** PowerShell examples for two separate terminals. First create the actual dispatches and replace the example IDs. Never execute both commands serially in a blocked terminal. No login, model run or billing has been tested by workspace setup.

~~~powershell
Set-Location -LiteralPath 'C:\WoxHack'
claude 'Read Local/Claude/Claude first assignment.md and Global/Dispatches/20261215-001-C1.md. Perform only this dispatch. Return the saved handoff path.'
~~~

~~~powershell
Set-Location -LiteralPath 'C:\WoxHack'
codex.cmd 'Read Local/Codex/Codex first assignment.md and Global/Dispatches/20261215-002-D1.md. Perform only this dispatch. Return the saved handoff path.'
~~~

These example dispatches have not been created. Do not bypass access prompts or assume a command succeeded from its launch alone. The app may require a human to confirm access or authenticate. Keep separate logs. Check each expected return and inspect its evidence before merging.

## Follow-up

Use a fresh dispatch for C2, D2 and A2 as their individual prerequisites clear. I1 requires C1, D1 and A1. Use a fresh task-specific prompt instead of the first-round prompt. Do not automatically roll into further paid work outside the user's authorized scope.

---
type: guide
project: AfterDev
---
# Project files

[[Start Here]] · [[Original materials]] · [[Shared interface]] · [[JSON example]]

## Current paths under C:\WoxHack

- Global/Knowledge contains the full working brief in chapters. [[Team responsibilities]] and [[Dispatch protocol]] reflect the current roles.
- Global/Tasks and Global/Limitations contain the 11 work items and 26 risks. [[Task board]] is the live state. The CSV snapshots and standalone role prompts from the old kit have been superseded by these notes.
- Local/<name> contains the role, first assignment, private-by-convention notebook and session log. Shared publications go in Global/Handoffs/<name>.
- Project/contracts/pair.schema.json is the v1 file format. Project/examples contains nine simulated status combinations. Project/tests/check_contract.py checks format and comparison consistency.
- Project/reference/AfterDev-Lab.html is an older offline demonstration with a different export format. Project/tests/lab.cjs checks its decision logic with a simulated DOM. Do not treat the lab's export as a v1 record.
- Project/reference/AfterDev-Pilot.md is a draft offer. Project/reference/AfterDev-Technical-Note.md contains private research leads. Neither is a signed agreement or legal opinion.
- Project/runner, fixture, planner, spec, benchmark and viewer are work locations. Their creation does not mean the product exists.

## Reproduce the starter checks

~~~powershell
Set-Location -LiteralPath 'C:\WoxHack\Project'
node tests/lab.cjs
python tests/check_contract.py
python tests/check_contract.py examples/02-pass-fail.json
~~~

Requires Node 18+ and Python 3.10+ with jsonschema 4.18+. The lab test evaluates the trusted original HTML script. Review changed scripts before running them. The expected starter result is nine lab combinations passing, nine v1 pairs accepted and ten invalid variants rejected. These checks measure different things.

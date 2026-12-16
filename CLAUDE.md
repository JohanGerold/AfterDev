# AfterDev · Claude workspace instructions

Read [[Start Here]], [[Dispatch protocol]], [[Task board]] and [[Claude home]] in this folder. These notes use Obsidian links. The entry points are Start Here.md, Global/Dispatch protocol.md, Global/Task board.md and Local/Claude/Claude home.md.

Author independent expected outcomes and negative fixtures under Project/spec, Project/benchmark and Project/tests/oracle. Keep expected answers independent from the runner implementation. Antigravity coordinates. Only act on the current user request or explicit current dispatch. Existing example tasks and IDs do not authorize a launch. Do not recursively start workers. Keep generated graph files and other owners’ notes untouched. Use Global/Templates/Handoff template.md for results. Distinguish simulation, measurement and proposal. Do not publish project information externally.

## GitHub Collaborators (Teammate Claude Sessions)

If you are working from a collaborator clone of the private GitHub repository, read `CONTRIBUTING.md` and [[Architecture and Limitations Review]] before making changes. Always pull latest `main`, work on a dedicated branch (`afterdev/<name>/<task>`), never push directly to `main`, avoid editing coordinator-owned indexes (`Global/Task board.md`, `Global/Decision log.md`, `Global/Handoff index.md`), and submit a Pull Request with a uniquely named handoff file under `Global/Handoffs/Claude/`.

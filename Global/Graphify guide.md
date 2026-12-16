---
type: guide
project: AfterDev
---
# Graphify guide

[[Start Here]] · [[Knowledge index]] · [[Dispatch protocol]]

## Navigate

The Obsidian graph shows native note links. For the separate interactive Graphify map open [graph.html](../graphify-out/graph.html) in a browser or use the command below. [GRAPH_REPORT.md](../graphify-out/GRAPH_REPORT.md) is the analysis and graph.json is the machine-readable graph. Generated results are snapshots. The live notes are authoritative.

~~~powershell
Set-Location -LiteralPath 'C:\WoxHack'
Start-Process .\graphify-out\graph.html
graphify query "Evidence invalidation"
graphify path "Paired execution" "Task board"
~~~

## Refresh after handoffs

Antigravity runs the following from the project root after the current writers finish.

~~~powershell
Set-Location -LiteralPath 'C:\WoxHack'
& "$env:APPDATA\uv\tools\graphifyy\Scripts\python.exe" .\Tools\refresh_graph.py
~~~

The script uses the installed Graphify Python package and explicit Obsidian links. Each source title must be unique. Use simple filename links with optional aliases. Connect each new dispatch or handoff to at least one existing shared page. Fix any broken links reported before publishing a refresh. Obsidian updates backlinks immediately. Graphify requires the refresh above.

Only Start Here and Global Markdown notes feed the shared graph. Agent home titles act as navigation endpoints. Local notebooks and logs, code, settings, credentials and generated files are excluded. Only explicit links are counted. No semantic model call or remote export is needed. The map describes documentation relationships, not runtime dependency evidence. No separate duplicate Obsidian export is needed. Do not run a broad external indexer over local notes without permission.

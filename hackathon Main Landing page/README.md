# AfterDev website

Static site: `index.html` (landing), `check.html` (Check my app), `report.html` (technical report). No build step.

Run it on its own (browser simulation):

```powershell
python -m http.server 5173 --bind 127.0.0.1
```

Then open http://127.0.0.1:5173/. Add `?mode=live` to `check.html` to talk to the backend on `127.0.0.1:8787`.

Connecting it to the backend in `Project/runner/` is not finished. Read
`Global/Handoffs/Claude/20261217-backend-integration-handoff.md` first. Product rules for the UI are in `BRIEF.md`.

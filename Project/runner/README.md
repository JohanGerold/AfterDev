# AfterDev D1 local runner

Run these commands from the repository root with Python 3.12 and the installed
fixture and runner dependencies.

```powershell
python -B -m Project.runner.api.run_server
python -B -m Project.runner.execution.orchestrator --rehearsal
$env:PYTHONDONTWRITEBYTECODE = '1'
pytest -q Project/tests/integration/
```

The server binds to `127.0.0.1:8787`. It serves the existing viewer files and
the v1 API. Use buyer and developer bearer tokens in the Authorization header.
The handover claim is a one-use capability exchanged in a POST body. Job
progress only describes execution. SQLite stores the result and evidence
together after publication succeeds.

The measurement command collects a sealed input bundle under
`Project/runner/runtime/runs/<runId>`. Use `--fault` to select an owned fixture
seed, `--diagnostics` for Profiles C and D, and `--wave 3` for browser QR capture.
The rehearsal uses the five-second receipt revision. The confirmation test
uses the 120-second revision and observes through the configured late horizon.
The execution supervisor uses one Windows Job Object or POSIX process group
per managed process tree.
The v1 restart census is available on Windows. A POSIX process group handles
cleanup, while restart evidence there requires a container census provider.

The default evaluator is `Project/tests/oracle/evaluate.py`. A missing
evaluator, invalid exit code, changed input digest, or invalid pair leaves
the result unavailable. The synthetic evaluator under
`Project/tests/integration` is selectable only by an explicit test override
when the default evaluator is absent.

The egress tripwire observes and denies the owned Python fixture’s socket
attempts outside its declared local endpoints. Local and Git source
registrations can be supplied to `create_app` through a `Registry`. Execution
of those registrations requires the isolated external storefront provider.

Wave 3 uses Playwright when installed and otherwise uses a local Chrome,
Edge or Chromium executable with the DevTools protocol. The runner also
needs OpenCV and either Playwright or websocket-client for this path.
`AFTERDEV_CHROMIUM` can select an installed executable. Browser or decoder
failure is represented as unavailable observation evidence.

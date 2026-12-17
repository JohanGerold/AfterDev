# AfterDev D1 local runner

Run these commands from the repository root with Python 3.12 and the installed
fixture and runner dependencies. See the [clean setup runbook](CLEAN_SETUP.md)
for installation, verification, and reset steps.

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
The rehearsal uses the five-second receipt revision and retains the 120-second
payment callback window. The full run checks the required 120-second receipt
confirmation as well. Each run observes through its configured late horizon.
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

Wave 3 uses a local Chrome, Edge, or Chromium executable with the DevTools
protocol and decodes the screenshot with OpenCV. `AFTERDEV_CHROMIUM` can select
an installed executable. Playwright's bundled Chromium is also supported when
no system browser is found. If no browser binary is installed, the observer
decodes the fixture's inline checkout PNG and records that source in the decoder
name. Inline PNG decoding measures the image served by the checkout page.
Browser visibility requires a screenshot. A launch or capture failure leaves
the rendered observation unavailable.

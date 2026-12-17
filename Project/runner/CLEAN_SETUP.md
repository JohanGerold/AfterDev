# AfterDev clean setup

Use a fresh local copy of the delivered repository. Run the commands from its root, the directory containing `Project/`.

## 1. Prepare the machine

- Install 64-bit CPython 3.12. Keep `pip`, `venv`, and `sqlite3` available. The first dependency install needs access to PyPI or a configured package mirror.
- Use Windows for the complete local fixture verification, including restart process evidence. The API and owned fixture also run on Linux and macOS. POSIX process groups support cleanup there, and restart process evidence requires a container census provider.
- Install Chrome, Edge, or Chromium for rendered QR verification. To use a browser installed in a different location, set `AFTERDEV_CHROMIUM` to its absolute executable path. Install Node.js for the viewer and reference-lab suites.

Create and activate a virtual environment in Windows PowerShell.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

Use these commands on Linux or macOS.

```sh
python3.12 -m venv .venv
. .venv/bin/activate
```

Check that Python reports version 3.12, then install the runner, fixture, and test dependencies.

```sh
python --version
python -m pip install -r Project/fixture/storefront/requirements.txt aiosmtpd numpy opencv-python-headless websocket-client jsonschema pytest httpx psutil
```

## 2. Start and verify

```sh
python -B -m Project.runner.api.run_server
```

Leave that terminal running. Wait for `Application startup complete` and `Uvicorn running on http://127.0.0.1:8787`. If the address is already in use, identify the listener and free port `8787` before retrying. The runner creates `Project/runner/runtime/jobs.sqlite3` and initializes its schema at startup.

Check for HTTP 200 at each URL in a second terminal or browser.

| URL | Expected response |
| --- | --- |
| `http://127.0.0.1:8787/` | AfterDev home page |
| `http://127.0.0.1:8787/check.html` | Check My App page |
| `http://127.0.0.1:8787/api/v1/spec/verdict-map` | JSON verdict map |

Create a synthetic check from the check page or run `curl -fsS -X POST http://127.0.0.1:8787/api/v1/checks` (`curl.exe` on Windows). Expect HTTP 201 with a check ID, handover ID, and scoped credentials. Keep the credentials out of the rehearsal log.

## 3. Stop, restart, and reset

1. Press **Ctrl+C** once in the server terminal. Wait for `Application shutdown complete` and for the shell prompt to return.
2. Start the server again with the command in step 2. Verify the pages and that the previous check is still available with its buyer credential. Stop the server again before resetting.
3. Preserve any rehearsal evidence you need before resetting. The reset deletes the synthetic check database, credentials, and run artifacts under `Project/runner/runtime/`.

Run the reset from the repository root in Windows PowerShell.

```powershell
if (Test-Path -LiteralPath 'Project/runner/runtime') {
    Remove-Item -LiteralPath 'Project/runner/runtime' -Recurse -Force
}
```

Use this reset command from the repository root on Linux or macOS.

```sh
rm -rf -- Project/runner/runtime/
```

4. Repeat step 2. A fresh database appears, the previous check credential is rejected, and a newly created check has a new ID. Stop the server when the rehearsal is done.

## 4. Run verification suites

From the repository root, run the integration, oracle, and contract suites.

```sh
python -B -m pytest -q Project/tests/integration/
python -B -m pytest -q -p no:cacheprovider Project/tests/oracle/
python -I -B Project/tests/oracle/check_no_runner_imports.py
python -B Project/tests/check_contract.py --corpus
```

The integration suite includes the clean-start smoke test and takes several minutes because it observes the fixture through the receipt and callback windows. The oracle suite can skip private held-out cases when the reveal file is absent.

Run the viewer and reference-lab suites with Node.js.

```sh
node Project/tests/viewer/test_parity.mjs
node Project/tests/viewer/test_viewer_security.mjs
cd Project
node tests/lab.cjs
cd ..
```

To collect a local fixture rehearsal bundle, use `python -B -m Project.runner.execution.orchestrator --rehearsal`. Add `--wave 3` to capture QR evidence with `cv2.QRCodeDetector`. The `qr-render` journal records `OpenCV QRCodeDetector (Chromium screenshot)` and hashes the captured PNG. With no browser binary, the fixture fallback records `OpenCV QRCodeDetector (checkout inline PNG)` and observes the image embedded in the HTML. A browser launch or capture failure leaves rendered evidence unavailable.

## 5. Record the independent Friend 1 rehearsal

Friend 1 must execute `R-04` independently on a separate clean machine and follow the project’s deployment evidence checklist. The automated smoke test exercises a real loopback server, the check API, and reset on the test host.

Record the build identity, delivered inputs, machine and OS, UTC start and finish, commands and errors, each undocumented action, developer contact, and the operator’s result and sign-off. Record restart and deployment behavior and what synthetic data or evidence can be exported. Keep the run and its evidence local. The runner page and API checks document runner startup. Capture the app’s own `GET /health` evidence required by `R-04`. See the [R-04 deployment criterion](../spec/criteria/R04-deployment.md) and [owned storefront setup](../fixture/storefront/README.md).

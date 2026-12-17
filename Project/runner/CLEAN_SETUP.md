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

## 5. Rehearse with the Founder and two app builders

The Founder operates AfterDev Core. The two app builders maintain App 1 and App 2 in separate private repositories. Pin each delivered app to a local Git tag or full commit. Keep the checkouts, private evidence, and rehearsal reports local.

### Run the Founder’s setup and sandbox checks

```powershell
python -B -m Project.runner.tools.rehearse_clean_env --fresh-venv --output Project/runner/runtime/r04-rehearsal.json
python -B -m Project.runner.tools.sandbox_preflight --json
```

The rehearsal defaults to `--reuse-current-python`. Install the dependencies from Section 1 beforehand. `--fresh-venv` creates a disposable virtual environment with `--system-site-packages --without-pip` and records any package directories inherited from the activated setup venv. Both modes run the delivered API on ephemeral loopback ports with a new runtime directory, log request statuses, and verify graceful shutdown, port release, reset, and the old buyer token’s `401`. The JSON records commands, durations, package versions, and setup friction. Its scope is `same_host_isolated_rehearsal` and it is supporting evidence for the human `R-04` review.

For live container evidence, preload approved Linux base images locally and pass their full `sha256:` **image IDs**. Use `docker image inspect --format '{{.Id}}' <local-image-name>` on the local Linux daemon to obtain the IDs. The Python base needs Python, pip, and chmod. The Node base is optional for the self-test.

```powershell
python -B -m Project.runner.tools.sandbox_preflight --json --live-self-test --python-base-image <python-image-id> --node-base-image <node-image-id>
```

You can also set `AFTERDEV_PYTHON_BASE_IMAGE` and `AFTERDEV_NODE_BASE_IMAGE`. `READY` requires a passing live self-test and all requested bases to be verified as preloaded. A reachable Linux daemon with incomplete verification reports `DAEMON_REACHABLE_UNVERIFIED` and exits nonzero. A live pass measures an offline build of a synthetic Python app, the provider’s internal-network egress probe, and a marker surviving container recreation in the sole writable named volume. If Docker Desktop is stopped, follow the remediation steps in the JSON report and rerun the command.

If collecting a human `R-04` record for App 1 or App 2, arrange setup by a human who meets the criterion and record that app’s `GET /health`, operator identity, contact with the developer, undocumented steps, build identity, supplied inputs, timings, and sign-off. The report from the Founder’s AfterDev rehearsal attaches as supporting evidence. [R-04 deployment criterion](../spec/criteria/R04-deployment.md) · [Owned storefront setup](../fixture/storefront/README.md)

### Seal, run, and reveal the blind checks

1. Each app builder writes the expected verdict as a JSON value, such as `"PASS"` or `{"headlineKey":"allPassed"}`, and seals it using an opaque label agreed privately. Pass `--commit` to bind the seal to the full app commit. Version 2 seals authenticate their recorded timestamp. For a new run, create fresh seals if you previously used version 1. Share the seal locally before the run and hold the reveal locally until scoring. Create `Project/private/` for private files and keep its filesystem access restricted to the people holding them. Git ignores the directory.

   ```powershell
   python -B -m Project.runner.tools.blind_custodian seal-expectation --label case-57 --commit <app-1-full-commit> --expected-json Project/private/expected-a.json --out-seal Project/runner/runtime/case-57.seal.json --out-reveal Project/private/case-57.reveal.local.json
   ```

2. On the local machine with both checkouts, one app builder runs `shuffle-register` with the two private labels. Preserve the public handles and seals before the Founder starts scoring. The builder loads the alias-to-checkout inputs into the runner’s local registry using the private mapping and the pinned commits as refs. The Founder gets the public handles and the sealed commitments. The mapping includes local checkout paths and defaults to `Project/private/mapping.local.json`.

   ```powershell
   python -B -m Project.runner.tools.blind_custodian shuffle-register --repo-a <app-1-checkout> --ref-a <app-1-tag-or-commit> --recipe-a node-store-v1 --expectation-label-a case-57 --repo-b <app-2-checkout> --ref-b <app-2-tag-or-commit> --recipe-b python-store-v1 --expectation-label-b case-92 --out-public Project/runner/runtime/public-handles.json
   ```

3. Freeze the observed results before opening the reveals. Build `results.json` with a `subjects` object keyed by `subject-alpha` and `subject-beta`. Each available observation must contain the public `pinnedCommit` and a `verdict` in the same JSON shape used for the expectation. Include the published ledger’s `inputDigest` when available to link the observation to its run. Keep that ledger with the report. Record the results file’s SHA-256 before the reveal with `(Get-FileHash -Algorithm SHA256 -LiteralPath Project/runner/runtime/results.json).Hash.ToLowerInvariant()`.

4. Reveal both private expectation files and the private mapping after results are frozen. `reveal-and-verify` checks the mapping and every supplied seal before printing alias-to-label mappings and raw counts. With a single pre-committed expectation, supply its single seal and reveal. Use `--fail-on-mismatch` to print the counts and exit 2 when an observed verdict disagrees with its expectation. A commitment, pinned commit, or frozen results hash mismatch exits nonzero before printing the reveal.

   ```powershell
   python -B -m Project.runner.tools.blind_custodian reveal-and-verify --public Project/runner/runtime/public-handles.json --secret Project/private/mapping.local.json --seals Project/runner/runtime/case-57.seal.json Project/runner/runtime/case-92.seal.json --reveals Project/private/case-57.reveal.local.json Project/private/case-92.reveal.local.json --results Project/runner/runtime/results.json --results-sha256 <frozen-results-sha256> --fail-on-mismatch
   ```

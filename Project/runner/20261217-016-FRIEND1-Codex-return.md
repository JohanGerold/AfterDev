# 3-Person Team Takeover return

- Run `20261217-016-FRIEND1-Codex` · Codex · 2026-12-17T01:41:55Z
- [Dispatch](../../Global/Dispatches/20261217-016-FRIEND1-Codex.md) · [[Handoff index]]
- Status for review. Runner tooling and integration tests delivered. Live container verification is blocked by Windows access to Docker and WSL.
- Base revision `1355827aa9bdd7945e33974ba120d4a81641ea2f`. Existing runner API and shared contract versions retained.

## Changes

- `Project/runner/tools/sandbox_preflight.py` checks WSL distro status, the provider’s Linux daemon, and approved local base image IDs. Its live path builds a synthetic app with `DockerSandboxProvider`, probes the internal network, and verifies named-volume persistence across two container identities.
- `Project/runner/tools/rehearse_clean_env.py` uses `Project/runner/api/run_server.py` with an isolated runtime and an ephemeral loopback port. It records interpreter and package versions, commands, HTTP statuses, shutdown and reset evidence, and setup friction. Fresh-venv mode inherits existing packages for offline use.
- `Project/runner/tools/blind_custodian.py` seals expectations and a randomized private mapping with 256-bit nonces. It checks pins and commitments before revealing labels and counting observed verdicts. The optional frozen results SHA-256 lets the reveal command verify the observed snapshot.
- `Project/runner/CLEAN_SETUP.md` documents the Founder and two app builders’ workflow. `Project/tests/integration/test_custodian_and_rehearsal.py` covers real loopback startup and real local Git repositories, plus a simulated Docker CLI.

## Verification and evidence

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTEST_ADDOPTS = '-rs'
pytest -q Project/tests/integration/test_custodian_and_rehearsal.py Project/tests/integration/test_clean_setup.py Project/tests/integration/test_invalidation_and_sandbox.py
python -B -m Project.runner.tools.rehearse_clean_env --fresh-venv --output Project/runner/runtime/r04-rehearsal.json
python -B -m Project.runner.tools.sandbox_preflight --json --live-self-test
```

- Pytest collected 38 cases. 35 passed, zero failed, and three existing renderer tests skipped because Windows denied Chromium IPC. The six new cases passed. The Docker test simulates daemon responses while exercising the provider’s build, egress probe, recreate, and cleanup command sequence.
- The fresh-venv measurement reports `same_host_isolated_rehearsal`, verifies `401` for the old buyer token after reset, and shows both servers stopped with released ports and zero surviving PIDs. The evidence supports the human review for `R-04`. [Rehearsal JSON](runtime/r04-rehearsal.json)
- The actual preflight returned `DOCKER_DAEMON_UNAVAILABLE`. Windows denied access to `dockerDesktopLinuxEngine` and WSL distro enumeration. The live container self-test stayed `NOT_RUN`. [Preflight JSON](runtime/sandbox-preflight.json)
- Early failed attempts left three ACL-restricted scratch directories under `Project/runner/runtime/` and two test scratch trees under `Project/tests/integration/.d1-tests/`. Windows denied removal in this session. The final measured rehearsal removed its own workspace.

## Remaining verification

- Run the live preflight in a Docker-authorized session with an approved preloaded Python base ID to measure container egress and restart persistence on that host.
- The Founder can review the automated setup evidence alongside the app’s human `R-04` record when it is available.

RETURN COMPLETE

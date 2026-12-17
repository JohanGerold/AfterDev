# 3-person QA hardening return

- Codex · 2026-12-17 · Direct project-lead request · Base revision `5fe4f59`.
- [QA review](../benchmark/QA-review-3person.md) · [[Handoff index]]
- Ready for review. Shared observation and result contracts retain their existing versions.

## Changes

- `observers/chromium.py` serializes capture and profile cleanup across observer processes and retries browser startup once with a fresh profile. The Playwright path shares the lock. The orchestrator allows additional time for queued QR captures.
- `tools/blind_custodian.py` uses version 2 expectation seals. The timestamp and optional full Git pin are part of the commitment. Verification checks the pin against the registered subject. Version 1 seals require resealing. Commitment and frozen-results digest failures exit before printing the reveal. `--fail-on-mismatch` prints the report and exits 2 for a verdict disagreement.
- `tools/sandbox_preflight.py` reports `DAEMON_REACHABLE_UNVERIFIED` until a live test passes and every requested image is verified as preloaded. `CLEAN_SETUP.md` records the updated CLI behavior.

## Verification

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTEST_ADDOPTS = '-rs'
pytest -q Project/tests/integration/test_custodian_and_rehearsal.py Project/tests/integration/test_clean_setup.py Project/tests/integration/test_invalidation_and_sandbox.py
```

- 44 passed, 0 failed, and 3 skipped. The tests exercised eight processes sharing a real capture lock with simulated browser capture, startup retry and profile removal, seal tampering and verdict disagreement, and the Docker readiness branches with mocked daemon responses.
- Windows denied Chromium IPC in a standalone screenshot attempt. The three live Chromium cases skipped for the same limitation. The concurrent API `qr-render-mismatch` verdict remains unverified in this session.
- The local Docker and WSL preflight returned `DOCKER_DAEMON_UNAVAILABLE` with access-denied diagnostics. Live isolation readiness remains unverified in this session.

RETURN COMPLETE

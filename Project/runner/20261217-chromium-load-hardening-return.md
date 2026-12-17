# Chromium load hardening return

- Codex · 2026-12-17 · Direct project-lead request · Base revision `66c5a2a`.
- Related finding in the [QA review](../benchmark/QA-review-3person.md) · [[Handoff index]]
- Ready for review. The observation and result contracts retain their existing versions.

## Changes

- `observers/chromium.py` allows 20 seconds for Chromium startup, 15 seconds for the DevTools WebSocket, and 15 seconds for checkout readiness. The QR observer RPC allows 300 seconds for queueing, capture attempts, and cleanup.
- The readiness check waits for a completed image with a positive natural width. Chromium scrolls the QR into view when needed, then captures its rectangle with 8 pixels of viewport-clamped padding.
- A transient capture error can trigger one retry with a fresh profile while the same capture slot remains held. HTTP error responses exit immediately. The integration regression exercises retry success, exhaustion, and profile cleanup for both startup and screenshot failures.

## Verification

```powershell
$env:PYTHONDONTWRITEBYTECODE = '1'
$env:PYTEST_ADDOPTS = '-rs'
pytest -q Project/tests/integration/test_invalidation_and_sandbox.py Project/tests/integration/test_custodian_and_rehearsal.py
```

- 45 passed, 0 failed, and 3 skipped. Windows denied Chromium IPC for the live browser cases. The eight-worker Step 7 verdict remains unverified in this session.
- A Node.js VM check ran the production readiness expression against a synthetic DOM and verified delayed image loading, centered padding, viewport-edge clamping, and scrolling an offscreen QR into view.

RETURN COMPLETE

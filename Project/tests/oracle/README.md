# Independent oracle (task C2)

```text
python -I Project/tests/oracle/evaluate.py <runDir>
```

Standard library only (Python 3.12). It reads `<runDir>` as raw bytes and the C1 spec files in `Project/spec/`, and writes only `<runDir>/oracle/`. Exit `0` evaluated, `2` evaluated with a quarantine, `3` invalid input (`oracle-error.json` only, never an `oracle-result.json`). It never imports anything from `Project/runner/`, `fixture`, `planner`, `backend` or `viewer`; `check_no_runner_imports.py` enforces this by AST.

| File | Role |
|---|---|
| `evaluate.py` | CLI entry, assembly of `oracle-result.json`, pair files, composite `R-05`, withdrawal diagnostic. Loads siblings by path so `-I` needs no `sys.path` change. |
| `loader.py` | Run directory validation: plan, spec digests, clock, manifests, actions, journals, seals, `inputDigest`. |
| `strict_json.py`, `schemas.py` | Strict parsing (no BOM, duplicate keys, `NaN`, fractions, unsafe integers, lone surrogates), canonical re-serialization check, closed-object schemas. |
| `evaluators.py` | One evaluator per criterion (`R-01`, `R-01-restart`, `R-02`, `R-02-demo`, `R-02-confirm`, `R-02-fc`, `R-05a`, `R-05b`, `R-05c`). |
| `timing.py` | Timing classes and the result-cannot-change rule (integer nanoseconds only). |
| `upi_parser.py`, `smtp_parser.py`, `http_parser.py` | Independent parsers for the raw bytes the sinks and the proxy saw. |
| `test_oracle.py` | Pytest suite with its own synthetic run builder, the benchmark catalog check and the scorer check. |

## Interpretations the spec left open

Each is a reading, not a fact about the runner. They are the first things the independent reviewer (`C3`) should challenge.

1. **Unsealed last segment is a coverage fault, not an integrity block.** `observation-interface.v1.md` lists `SEAL_MISSING` among integrity findings, but also requires "decisive failure survives partial coverage" and "a sink that died". A killed sink cannot seal. A missing seal on the **last** segment of a channel therefore makes coverage `partial` (note `SEAL_MISSING`); a missing seal on an **earlier** segment is a blocking integrity finding.
2. **Coverage detail codes** (`POSITIVE_CONTROL_MISSING`, `CLOSING_CONTROL_MISSING`, `COVERAGE_GAP_EXCEEDED`, `SEAL_MISSING`) are written to the criterion `notes`; the side `secondaryReasons` carries only `OBS_PARTIAL` or `OBS_UNAVAILABLE`, so the C1 golden case (`FIELD_MISMATCH` with secondaries `DUPLICATE_IN_WINDOW`, `OBS_PARTIAL`) holds byte for byte. A missing positive control is coverage `none`; any other failed coverage condition is `partial`.
3. **Optional `clockDomainId`** (journal lines and actions). The spec says another clock domain gives `CLOCK_DOMAIN_MIXED` but closes every object. The oracle accepts one optional string key with that name and blocks if it differs from `clock.json`. Action times outside `[originNs, endNs]` also give `CLOCK_DOMAIN_MIXED`.
4. **No `SUBMIT_RESPONSE_BRACKET` anchor.** The plan has no field stating that a `2xx` guarantees acceptance, so the fallback anchor is never used. No trusted `commit-bracket` gives `ACCEPTANCE_TIME_UNKNOWN`.
5. **Receipt fields** are read from labelled lines (`correlationId:`, `orderId:`, `recipient:`, `amountMinor:`, `currency:`) in headers and decoded text parts, first occurrence wins, repeated label with a different value is a mismatch, no trimming. A trailing space in `currency: INR ` is a mismatch.
6. **Whole-token rule is literal.** `ord-<hex>.` (trailing dot) is not a token because `.` is inside `[A-Za-z0-9_.-]`.
7. **Sides' `counts`**: receipt family and `R-05c` use the five keys of the spec example; `R-01` and `R-01-restart` use `{"rows": n}`; `R-05a` uses `{"exchanges": 2}`.
8. **Code names.** The dispatch text mentions `PAYEE_AGENCY` and `PAYEE_UNKNOWN`; the registry has `PAYEE_MISMATCH` with secondary `PAYEE_IS_AGENCY_VPA`. The oracle only emits registry codes.
9. **Run-level blocking findings** (`CLOCK_DRIFT_SUSPENDED`, `CLOCK_DOMAIN_MIXED`) block every criterion; `CLOCK_BOUND_UNAVAILABLE` blocks only criteria that use time (`R-02*`, `R-05c`, `R-02-fc`).
10. **Retries.** When several plan attempts name one `(criterion, profile)`, the one that no other attempt names as `parentAttemptId` is evaluated; anything but exactly one such attempt is `INPUT_SCHEMA_INVALID`.
11. **New session (R-01-restart).** A `Cookie` header on the post-recreate request means the session was not new: `BLOCKED OBS_UNAVAILABLE` with note `NEW_SESSION_NOT_FRESH`. Field names of the app's order array are `correlationId`, `amountMinor`, `currency`, and `customerEmail` or `recipient`, plus `orderId` when the order response gave one.
12. **QR decoder provenance (`R-05b`).** The spec builds `limitations` from `pairLimitations` plus the approval-null sentence. The oracle adds a third, deterministic source: when a `qr-render` envelope's `decoder.name` is not positively a browser screenshot (contains `screenshot` plus `chromium`, `chrome`, `edge`, `playwright` or `browser`, and no `inline`, `html` or `fallback`), a limitation naming the weaker provenance is added to the `R-05b` criterion row, its pair file and composite `R-05`. Inline-PNG and unrecognised names never change the outcome; they only record that script-added overlays are not ruled out. Names written by `qr_renderer.py`: `OpenCV QRCodeDetector (Chromium screenshot)` (browser), `(checkout inline PNG)` (inline), `(self-test)` (unrecognised, always with `selftestOk: false`).

# QA review · 3-person team (Founder + 2 App-Builder Friends)

Task `20261217-017-QA-Claude` · Claude (`claude-sonnet-5-5`, high effort) · 2026-12-17 · base revision `0ad5a7b` (working tree: oracle edits listed in section 7) · observation interface v1, pair contract v1.0.

Links: [[C3-benchmark-audit]] · [[Dispatch protocol]] · [[Handoff template]] · [[G1 - Review release and disclosure]]

> **Evidence boundary.** Everything measured here is **synthetic** (owned fixture, synthetic fault catalog, local runs, one local Docker Desktop host). Nothing here measures AfterDev on a real third-party storefront, with a real mail provider or real UPI. No accuracy figure is claimed or proposed. Counts carry their denominators. The author of this review is also the author of the oracle under review, so the oracle-side items are **not independent**; the tool and planner audits are.

Labels: **MEASURED** (I ran it this session), **READ** (code reading only), **REPORTED** (another owner or the project lead stated it; I did not replay it), **PENDING** (nobody has measured it).

---

## 1. Verdicts in one screen

| Question | Answer |
|---|---|
| Is the `R-05b` provenance gap I flagged in C3 closed? | **Yes, in the oracle.** Inline-PNG, unrecognised and missing decoder names now add an explicit limitation to `R-05b` and to composite `R-05`. The verdict itself is unchanged (`PASS` or `QR_RENDER_MISMATCH` still computed from the decoded payload). Section 2. |
| Are the skip rules I reopened in C3 closed? | **Mostly.** `clientVpa`, `clientSmtp`, `agencyVpa`, `agencySmtp` now invalidate `R-02*`, `R-02-fc` and `R-05c` (**MEASURED**). Still open: `storage` coupling (`D2-4`), `R-01` independence (`D2-3`), no exclusion of required checks, outcome-only safety comparison. Planner stays shadow-only. Section 3. |
| Is `freshness_limit_seconds` live? | **Logic is correct, feature is dormant.** The orchestrator freezes `freshnessLimitSeconds: null` in every plan, so no real run can expire. Section 3.3. |
| Does `blind_custodian.py` leak or allow tampering? | **The sealed expectations are sound; the alias shuffle is not a real blind, and three tamper gaps exist** (unauthenticated seal time, seal not bound to the app commit, optional results freeze). Section 4. |
| Is the sandbox preflight proof of isolation? | **No, not by itself.** A default `READY` only proves a reachable Linux daemon (**MEASURED** here: base images `NOT_CONFIGURED`, self-test `NOT_REQUESTED`). Isolation evidence is the separate live self-test, which I did not replay. Section 5. |
| C1/C2/C3 consistency | Section 6: all four checks pass. |
| Is G1 ready? | **No.** The real blind test against App 1 and App 2 and the human sign-off do not exist yet. Section 8. |

---

## 2. `R-05b` provenance upgrade (oracle)

### 2.1 What the producer writes (READ)

`Project/runner/observers/qr_renderer.py` sets `envelope["decoder"]["name"]`:

| Situation | `decoder.name` | `selftestOk` |
|---|---|---|
| Pre-capture / decoder self-test failed / capture raised | `OpenCV QRCodeDetector (self-test)` | `false` |
| Live Chromium capture (`chromium.screenshot`, or Playwright) | `OpenCV QRCodeDetector (Chromium screenshot)` | `true` |
| No browser binary installed (`BrowserUnavailable`) | `OpenCV QRCodeDetector (checkout inline PNG)` | `true` |

Two fixes since C3 are visible in the code: the name is no longer pre-filled with "Chromium screenshot" before anything ran (C3 section 4, item 2), and a browser that exists but fails (`StartupError`, "Checkout did not load") does **not** fall back to the inline path: `render()` catches the `RuntimeError`, leaves `selftestOk: false` and the oracle blocks. The inline fallback runs only when no browser is installed at all.

### 2.2 What the oracle now does

`Project/tests/oracle/evaluators.py` classifies the name (case-insensitive) after the decoder self-test passes:

| Class | Rule | Limitation added to `R-05b` pair, criterion row and composite `R-05` |
|---|---|---|
| `browser` | name contains `screenshot` **and** one of `chromium`, `chrome`, `edge`, `playwright`, `browser`, and no inline marker | none |
| `inline` | name contains `inline`, `html` or `fallback` | decoded payload evaluated: `QR code decoded from inline checkout image, not a live browser screenshot; script-added overlays are not ruled out.` No QR element or no decode: `QR element looked for in the inline checkout image, not a live browser screenshot; script-drawn, hidden or script-added QR codes are not ruled out.` |
| `unrecognised` | anything else, including `(self-test)`, empty, missing, or just `Chromium` | `QR decoder provenance is not recognised as a live browser screenshot; script-added overlays are not ruled out.` |

Design choices to challenge:

- **Fail closed.** Only a name that positively says "browser screenshot" avoids the limitation. A renamed or empty decoder string cannot masquerade as a browser capture.
- **Verdict unchanged.** `PASS` stays `PASS`, `QR_RENDER_MISMATCH` stays `FAIL`. Provenance changes what the buyer is told is *not* ruled out, not the outcome. This is the "downgrade to a limitation" option from C3 decision 2. If the project lead wants inline evidence to **block** a required rendered QR instead, that is a one-line change in `eval_r05b`, but it would make every fixture run without a browser `BLOCKED`.
- **One tainted side taints the pair.** The pair limitations are the union over both sides.
- **Failed self-test adds nothing.** `selftestOk: false` is `BLOCKED OBS_UNAVAILABLE`; no payload was read.
- **Spec deviation, additive.** `observation-interface.v1.md` line 394 defines `limitations` as `pairLimitations` plus the approval-null sentence. The new strings are an additive third source. `Project/spec` is frozen and not edited here; the deviation is recorded in `Project/tests/oracle/README.md` (interpretation 12). `Project/contracts/pair.schema.json` allows any non-empty unique strings up to 1024 characters, so pairs remain valid.
- **Compatibility.** `Project/runner/evidence/publication.py` checks `pair["limitations"] == row["limitations"]`. Both come from the same function, so they cannot diverge. Composite `limitations` are not cross-checked by publication and inherit the union automatically.
- **Synthetic benchmark seeds** use the test builder's `synthetic-decoder`, now `unrecognised`, so their pairs gain the unrecognised limitation. Scoring compares outcomes and reasons, not limitations, and the 82-seed counts are unchanged (section 6).

### 2.3 New tests (`Project/tests/oracle/test_oracle.py`)

Thirteen new test cases (nine functions, one parametrised over five names). Every one goes through `go()`, which validates each emitted pair with `check_contract.py`.

| Test | Asserts |
|---|---|
| browser screenshot, clean | `PASS`, no provenance string in criterion row, pair file or composite |
| inline PNG, clean | `PASS` and `BOTH_PASS` preserved; inline limitation in row, pair, composite; no other provenance string |
| inline PNG, mismatched payee | `FAIL / QR_RENDER_MISMATCH` preserved; limitation present |
| browser, mismatched payee | `QR_RENDER_MISMATCH`, no limitation |
| one inline side, one browser side | pair and composite carry the limitation |
| inline, `present=false` and `decoded=null` | `QR_NOT_RENDERED` / `QR_DECODE_FAILED` with the no-decode limitation; pair carries it |
| unrecognised names (5 parametrised: `synthetic-decoder`, `(self-test)`, bare `OpenCV QRCodeDetector`, empty, bare `Chromium`) | `PASS` preserved; unrecognised limitation present |
| failed self-test with inline name | `BLOCKED OBS_UNAVAILABLE`, no provenance limitation |
| determinism | two independent runs give byte-identical `pair-R-05b.json`; `R-05a` and `R-05c` untouched |

### 2.4 Known limits of the upgrade

- The classifier trusts a **free-text field written by the runner**. An app cannot set it, but a runner bug or a swapped producer could. The limitation reduces silent masquerade; it does not authenticate the observer. `screenshotSha256` is still not cross-checked against any stored image.
- A real Chromium screenshot is **not** proof against every overlay: the C3 canvas probe stayed unresolved (single run, timing or decoder limit) and the selector asymmetry (Chromium path matches `canvas[aria-label*=qr]`, inline path only `<img id=payment-qr>`) is unchanged. Both are runner-owned.
- The oracle has no test that runs the real producer. The integration module `test_fixture_and_observers.py` does (reported 95/95, section 5).

---

## 3. Audit of the C3 planner fixes

Files read in full: `Project/planner/dependencies.py`, `invalidation.py`, `shadow.py`; caller `Project/runner/jobs/store.py` (`freshness_inputs`, `_freeze_prediction`, `result`).

### 3.1 Skip-rule closure, **MEASURED** (throwaway script, planner imported read-only; prior run all `PASS`, one resource generation bumped per row, artifact digest unchanged)

| Resource changed | Criteria the planner now puts in `would_run` | Closed? |
|---|---|---|
| `clientSmtp` | `R-02`, `R-02-confirm`, `R-02-demo`, `R-02-fc`, `R-05c` | **Yes**: `R-05c` and `R-02-fc` added (C3 `D2-1`, `D2-2`) |
| `agencySmtp` | same five | **Yes** (agency fallback under SMTP loss) |
| `clientVpa` | `R-02`, `R-02-confirm`, `R-02-demo`, `R-02-fc`, `R-05a`, `R-05b`, `R-05c` | **Yes**: `R-02-confirm` added |
| `agencyVpa` | same seven | **Yes** |
| `storage` | `R-01`, `R-01-restart` only | **No**, see 3.2 |

`dependencies.py` now declares `CONFIRM_GRANTS = PAYEES | {clientSmtp, agencySmtp}` for `R-02`, `R-02-demo`, `R-02-confirm`, `R-02-fc`, `R-05c`, which matches the fixture's `confirm()` handler coupling found in C3. A missing resource key on either side still counts as changed (`predict` reports "Dependencies unknown"; I removed `clientVpa` from the current generations and all seven payment and receipt criteria moved to `would_run`). Unknown criteria still default to all resources. These are the conservative directions.

One consequence to know: `R-02` and `R-02-demo` are now also invalidated by VPA changes. That is stricter than needed on the owned fixture and correct as a default for unknown apps.

### 3.2 Still open

| ID | Finding | Basis | Severity |
|---|---|---|---|
| `D2-4` | `storage` change does **not** invalidate `R-02`, `R-02-demo`, `R-02-confirm`, `R-02-fc`, `R-05c`. The oracle itself reads storage for these: `precondition_commit` (commit anchor and row count) for `R-02`/`R-02-demo`, `precondition_confirm` (a settled storage row must exist before confirm) for `R-02-confirm`, `R-02-fc`, `R-05c`. A storage change that alters those reads would be predicted as a safe skip. | **READ** in `evaluators.py` + **MEASURED** planner output above. No fixture run reproduces a flip. | Medium. Shadow-only today. |
| `D2-3` | `R-01` is declared dependent on `storage` alone. A real shop that persists the order after sending mail would break that. `R-01` is a **required** criterion. | **READ**, unproven on any non-fixture app | Medium, the most expensive rule to be wrong about |
| `D2-5` | Required, buyer-headline criteria (`R-01`, `R-02-confirm`, `R-05*`) are not excluded from `would_skip`, contrary to `Global/Knowledge/Evidence invalidation.md`. | **MEASURED** (prior outcomes present, no change: ten of ten candidates skip) | Medium before any promotion from shadow |
| `D2-6` | `compare_shadow_vs_replay` compares outcome only. A skip whose primary reason changed but outcome stayed `FAIL` is counted "safe". | **READ** (`shadow.py:52-66`) | Low-medium |
| `E10` | "Authoritative" generation is still a column the runner writes. Out-of-band changes to a real grant are invisible. | **READ**, unchanged from C3 | Medium for any non-fixture app |

**Verdict:** `shadow.py` is still shadow-only (nothing in `Project/runner` reads `would_skip` to omit work, **READ** by grep: only `store.py` freezes and compares it). The skip table is safe to keep as a shadow signal. It is **not** ready to drive real omission until `D2-4`, `D2-3`, `D2-5` are settled and at least one non-fixture app has been probed.

### 3.3 `freshness_limit_seconds`

- `invalidation.evaluate` and `shadow.predict` both treat expiry as a global change input (**MEASURED**: limit 10 s, age 11 s: every one of ten criteria goes stale and `would_skip` is empty; limit 10 s, age 5 s: all ten still skippable). Expiry marks the result stale even if no required criterion is affected (`expired or ...`). Correct and conservative.
- `store.freshness_inputs` computes age from the prior publication's `observedUtc` and the frozen plan limit.
- **Gap, READ:** `orchestrator.py:148` hard-codes `"freshnessLimitSeconds": None`. With a null limit `freshness_inputs` returns `{}`, age is ignored, and nothing ever expires (**MEASURED**: limit `None`, age `10**9`: all ten skippable). Time-based invalidation is therefore implemented but not switched on in any real run. The project lead has to pick a policy value (and approve it) before the credential-expiry scenario in the catalog is covered by anything but unit tests.
- Untested edge, not probed: a stored `observedUtc` that is missing or not timezone-aware when a limit is set.

### 3.4 `chromium.py`

`HOST_RESOLVER_RULES` now ends `EXCLUDE localhost, EXCLUDE 127.0.0.1` and the Playwright branch reuses the same constant (**READ**), which is exactly the fix proposed in C3 section 5.2. External HTTPS is blocked twice (resolver rule maps everything else to `NOTFOUND`, plus a `Network.setBlockedURLs` for `https://*`). The browser binds DevTools to a random loopback port with `--remote-debugging-port=0` and `suppress_origin=True` on the client. I did not re-run the C3 adversarial pages. The reported `95/95, 0 skips` integration run (section 5) is the check that the Chromium path now runs against the fixture.

---

## 4. Audit of the 3-person tools

### 4.1 `blind_custodian.py` (commit-reveal), **READ** plus one **MEASURED** probe

What is sound:

- Seals commit `{label, nonce, expected}` with a 256-bit random nonce, so a sealed expectation cannot be brute-forced from the small verdict space.
- The mapping commitment hashes `{nonce, mapping}` the same way; verification requires both copies of the commitment to equal the recomputed hash (`hmac.compare_digest`), and each pin must match both files.
- Outputs are created with `O_EXCL` (no overwrite), public and private paths must differ, a failed public write removes the private file.
- JSON with duplicate keys, NaN or unencodable strings is rejected; extra seals or duplicate labels fail closed; result pins must equal the mapped commit, so AfterDev cannot silently be run on a different commit than the one registered.
- The private mapping default path `Project/private/mapping.local.json` is git-ignored (`Project/private/` in `.gitignore`), and `heldout-reveal.local.json` is ignored by `Project/benchmark/.gitignore`.

Findings:

| ID | Finding | Basis | Severity | Mitigation (process unless noted) |
|---|---|---|---|---|
| `C-1` | **The alias shuffle is not a blind against whoever runs AfterDev.** The public handles file lists each alias's `pinnedCommit`. Anyone who has both repos runs `git rev-parse HEAD` and recovers the mapping. The founder also supplies the repo paths on the command line and holds the private mapping. What the tool genuinely protects is the **expected results** (sealed by the friends), not the identity of the apps. | **READ** | High for claims, low for risk | Describe the test as "expectations blind, not subject blind". Do not call the mapping a blind in any external text. |
| `C-2` | **`sealedUtc` is not authenticated.** It is outside the commitment hash. **MEASURED:** a seal backdated to `2020-01-01T00:00:00Z` verifies. The tool therefore cannot prove a seal existed before the run. | **MEASURED** | High | Each friend commits their seal file (not the reveal) to a timestamped place the founder cannot rewrite (their own private repo commit, or a dated email to the other friend) **before** the founder receives the app commit. Record that commit/message id in the handoff. |
| `C-3` | **A seal is not bound to the app it describes.** `expected` is free JSON. A friend can change the app after sealing (add or remove a defect) and nothing in the tool notices. | **READ** | High | Each friend puts the exact pinned commit SHA inside `expected`, and the reviewer compares it with `pinnedCommit` in the report. A tool change (owner: Codex) should enforce the equality. |
| `C-4` | **Results freeze is optional.** `--results-sha256` is not required; without it the report prints `frozenResultsDigestVerified: false` and still exits 0. The tool also exits 0 for `mismatched`, `missingResult` and `noSealedExpectation`; the gate is a human reading the counts. | **READ** | Medium | Always pass `--results-sha256`; write the digest in the handoff **before** any reveal file leaves the friends. Treat exit 0 as "files parse and commitments verify", not "test passed". |
| `C-5` | Default `expectationLabel` is the checkout directory name, so sealing with default labels names the app in public seal files. | **READ** | Low | Use opaque labels (`--expectation-label-a/-b` exist; use the same opaque label when sealing). |
| `C-6` | Verdict comparison is exact canonical JSON equality. Any difference in shape, key set or number formatting reads as `mismatched`. | **READ** | Low | Agree a fixed verdict schema before sealing (for example oracle outcome per criterion, using oracle reason codes) and do not compare free text. |
| `C-7` | `0o600` and a `0o777` mkdir are POSIX mode bits; on NTFS they restrict nothing. The private mapping is readable by anyone with the same Windows account. | **READ** | Low (single-user machine) | Treat the mapping as secret by custody, not by file mode. Keep it off shared drives. |
| `C-8` | Only two aliases exist. This matches two subjects but means the founder is **not** a subject and there is no neutral third party: custodian, operator and results owner are the same person. | **READ** | Process | Accept explicitly, or have one friend act as custodian for the *other* friend's mapping only after both seals are anchored (`C-2`). |

No information leak into committed files: the tool writes public handles (commits and a hash) and private files under ignored paths; no held-out benchmark data is involved.

### 4.2 `sandbox_preflight.py`, **READ** plus one **MEASURED** run

- **MEASURED** here, default run (no `--live-self-test`): `status READY`, Docker CLI present, WSL `WSL2_PRESENT` (`docker-desktop`, version 2, `Running`), daemon `LINUX_DAEMON_REACHABLE` on `npipe:////./pipe/dockerDesktopLinuxEngine`, both base images `NOT_CONFIGURED`, live self-test `NOT_REQUESTED`. So a plain `READY` means a reachable Linux daemon and nothing about isolation. This contrasts with C3 section 7.2, where the daemon was down.
- **READ** the live self-test (`live_self_test`): builds an image from a unique synthetic repository, requires the network to be `Internal`, checks `ReadonlyRootfs`, a single named-volume mount at the data directory, writes a marker, recreates the container, expects a new container id and the marker preserved, reads the clock, and removes the image in a `finally`. The egress claim comes from a probe container on the same internal network that attempts a TCP connect to `192.0.2.1:443` and accepts only `ENETUNREACH`, `EHOSTUNREACH`, `EACCES` or `EPERM` (a timeout fails closed). Limits: one address probed, in a separate probe container rather than the app's own container; no DNS-based probe beyond `--dns 127.0.0.1`.
- **REPORTED** by the project lead and the last commit: live Docker Desktop WSL2 self-test `READY` / `PASS` with `egressBlocked: true`, `readOnlyRootfs: true`, `containerRecreated: true`, `volumeOnlyPersistence: true`, Linux `CLOCK_MONOTONIC` clock domain; live headless Chromium screenshot and JavaScript-overlay QR tests `95/95` with `0` skips. **I did not replay these** (the self-test needs a pinned preloaded base image id that is not configured in my environment, and the full integration suite took 871.65 s in I1's report).

### 4.3 `rehearse_clean_env.py`, **READ**

It is honest about its scope: `scope: same_host_isolated_rehearsal`, `evidenceKind: automated_supporting_evidence`. `--fresh-venv` builds a venv with `--system-site-packages` and, when launched from a venv, injects the parent's site-packages through a `.pth` file, so it proves the documented start, stop, runtime reset and restart sequence but **not** a clean dependency install on a clean machine. Port release, old-token `401` after reset, and clean shutdown are checked. `R-04` therefore stays a human review on the Founder's real clean machine; this report is supporting evidence only.

---

## 5. What was verified live, and by whom

| Capability | Status | By |
|---|---|---|
| Docker daemon reachable, WSL2 present, preflight `READY` (no self-test) | **MEASURED** | me, this session |
| Live Docker self-test `PASS` (egress blocked, read-only rootfs, container recreated, volume-only persistence, Linux `CLOCK_MONOTONIC`) | **REPORTED** | project lead / Codex |
| Live headless Chromium screenshot and JavaScript-overlay QR tests, `95/95`, `0` skips | **REPORTED** | project lead / Codex |
| Oracle, benchmark and contract checks (section 6) | **MEASURED** | me |
| Clean-machine `R-04` on a second machine | **PENDING** | nobody |
| Blind test on App 1 and App 2 | **PENDING** | nobody |

---

## 6. C1 / C2 / C3 consistency, **MEASURED** this session

| Check | Result |
|---|---|
| `python -I -B Project/tests/oracle/check_no_runner_imports.py` | `scanned 14 python files, 0 violation(s)` |
| `python -B -m pytest -q Project/tests/oracle/test_oracle.py` | `364 passed` (351 before this task + 13 new), 0 failed, 0 skipped, about 67 s |
| `python -B Project/tests/check_contract.py --corpus` | `9 simulated pairs accepted, 10 deliberately invalid variants rejected.` and `Corpus parity (Python): 3/3 valid accepted, 50/50 invalid rejected.` |
| `python -B Project/benchmark/c3_run_benchmark.py` | 82 seeds, 79 oracle-scored, 164 side checks, **46 of 46** seeded defects detected with the expected reason, **0 of 28** critical misses, **0 of 103** false alarms, 10 clean controls with 0 false alarms and 0 blocked, 0 disagreements, 0 seal violations, 25 held-out seeds scored after verified reveal. Identical to the C3 counts, so the provenance change did not move any outcome. |
| Integration slice (publication gate, API lifecycle and real-oracle fault runs; 25 selected) | **24 passed, 1 failed** (`test_faults_have_independent_oracle_reasons[qr-render-mismatch]`), 3 deselected, 588 s. The failure is **pre-existing**: see section 9a. |

The same limits as C3 section 2.3 apply: one author wrote seeds, expectations and oracle, the held-out set is a regression check for this oracle, and 28 critical defects and 10 clean controls are small denominators. Zero misses out of 28 is compatible with a true miss rate of roughly 11 percent at 95 percent confidence (rule of three). Do not publish rates.

---

## 7. Files changed or added by this task

| File | Change |
|---|---|
| `Project/tests/oracle/evaluators.py` | provenance classifier, three limitation strings, `Side.limitations`, `eval_r05b` hook |
| `Project/tests/oracle/evaluate.py` | `limitations_for(run, criterion, sides)` unions side limitations into pair and criterion rows (composite `R-05` inherits) |
| `Project/tests/oracle/test_oracle.py` | `qr_render(..., decoder_name=...)` kwarg (default unchanged), 13 new test cases |
| `Project/tests/oracle/README.md` | interpretation 12 (additive limitation source) |
| `Project/benchmark/QA-review-3person.md` | this file |

Not touched: `Project/runner`, `Project/planner`, `Project/fixture`, `Project/viewer`, `Project/spec`, `Project/contracts`, `Global`, `Local`, and anything under `Project/tests/oracle/malformed-input/`. No held-out seed id, nonce, recipe or answer is written anywhere; the benchmark driver was run with output to the OS temp directory and its JSON discarded. The oracle remains standard-library only.

---

## 8. 3-Person Blind-Test and G1 Readiness Checklist (1 Founder + 2 App-Builder Friends)

Legend: [x] verified on this host with synthetic material · [ ] not yet done.

### 8.1 Verified locally and on the Docker host (not a blind test)

- [x] Oracle independent of runner imports (14 files, 0 violations) and 364 oracle tests pass.
- [x] 82-seed synthetic catalog: 46 of 46 seeded defects detected, 0 of 28 critical misses, 0 of 103 false alarms (a regression check, same author).
- [x] `R-05b` provenance: inline and unrecognised QR evidence now carries an explicit limitation (this task).
- [x] Planner staleness covers all four grants for the receipt, callback and fallback criteria; planner is shadow-only.
- [x] Docker daemon reachable and preflight `READY` (me). Live self-test `PASS` and `95/95` Chromium tests (reported, not replayed).
- [x] Commit-reveal CLI creates and verifies seals, mapping commitment and result pins.

### 8.2 Before the real blind test (Founder, with the two Friends)

- [ ] Agree the verdict schema for sealing (`C-6`) and the opaque labels (`C-5`).
- [ ] **Friend 1** and **Friend 2** each seal their expectation for their own app, with the exact app commit SHA inside `expected` (`C-3`).
- [ ] Each Friend anchors the seal file **outside the Founder's control** before handing over the commit (`C-2`); the Founder records the anchor id in the handoff. Seal files only; reveal files stay with the Friends.
- [ ] Founder pins both apps with `shuffle-register`, publishes the public handles file, keeps the mapping out of shared storage (`C-7`). State plainly that the test is expectations-blind, not subject-blind (`C-1`).
- [ ] Settle the sandbox base image: set `AFTERDEV_PYTHON_BASE_IMAGE` (and the node one if App 1 or App 2 uses Node) to a pinned preloaded image id, and run `python -B -m Project.runner.tools.sandbox_preflight --json --live-self-test` on the machine that will run the test. `READY` alone is not enough.
- [ ] Choose and approve a `freshnessLimitSeconds` policy, or record that time-based invalidation is off for this test (section 3.3).
- [ ] Keep the planner shadow-only for the test. Any skip is a prediction to compare, not an omission.
- [ ] Decide the evidence rule for `R-05b`: accept the limitation (current) or block inline-sourced evidence for required rendered QR. Confirm a real browser is installed on the test host so the inline path is never taken.
- [ ] Rehearse the full custodian sequence once on synthetic apps, including a deliberately tampered seal and a missing seal.

### 8.3 During and after the run

- [ ] Run AfterDev once per app on the pinned commit; do not tune AfterDev between the two runs or after seeing a result.
- [ ] Freeze the results file and record `--results-sha256` **before** any reveal is requested (`C-4`).
- [ ] Friends send reveal files only after the digest is recorded; run `reveal-and-verify` with the digest.
- [ ] Read the counts, not the exit code: `matched`, `mismatched`, `missingResult`, `noSealedExpectation`, `frozenResultsDigestVerified: true`, and each `inputDigest`.
- [ ] Report every mismatch and every `BLOCKED` side. Report counts with denominators (two subjects). Do not turn two subjects into a rate.
- [ ] Replay the full I1 and D2 suites by someone other than their author (still **REPORTED** only).

### 8.4 G1 human sign-off (Founder)

- [ ] The blind test above completed, results and all raw outputs kept.
- [ ] Skip table decision: `D2-4`, `D2-3`, `D2-5` settled or explicitly accepted as shadow-only.
- [ ] Independent human review of the catalog expectations (`L15`): still not done; I am the same author as the oracle.
- [ ] Clean-machine `R-04` by a human on a second machine.
- [ ] Real mail and real UPI: not measured, so no claim about them.
- [ ] No accuracy percentage or target has been agreed. None may be published.
- [ ] Founder explicitly approves any external disclosure. Nothing in this repository authorizes it.

---

## 9. Remaining findings, ranked

1. **`C-2`, `C-3`, `C-4`** (custodian): seal time unauthenticated, seal not bound to the commit, results freeze optional. Process fixes above; tool enforcement belongs to the runner owner.
2. **`C-1`**: do not claim a subject-blind test.
3. **`D2-4`, `D2-3`, `D2-5`**: skip table must stay shadow-only.
4. **Freshness is dormant** (`freshnessLimitSeconds: null`).
5. **Preflight `READY` is easy to over-read.** Only the live self-test says anything about isolation.
6. **Oracle author is not independent** (`L15`), small denominators (`L22`), no cross-evaluator comparison.
7. **Integration failure** `test_faults_have_independent_oracle_reasons[qr-render-mismatch]` (pre-existing at `HEAD`, section 9a): `R-05b` is `INCONCLUSIVE` through the API under concurrent load.
8. **`R-05b`**: provenance is a runner-written label; canvas capture behaviour and selector asymmetry unresolved (runner-owned).

### 9a. Integration failure found: `qr-render-mismatch` through the API (**pre-existing, not caused by this task**)

- **MEASURED.** `Project/tests/integration/test_real_oracle_e2e.py::test_faults_have_independent_oracle_reasons[qr-render-mismatch]` fails with `R-05b` comparison `INCONCLUSIVE` where `BOTH_FAIL` is expected (`R-05b` has at least one `BLOCKED` side). It failed twice with my changes (about 9.5 minutes each, the module fixture starts every scenario, up to four real runs at once) and **once on a clean `git worktree` of `HEAD` `0ad5a7b` without my changes**, with the identical assertion. So the oracle edits are not the cause. The other 24 selected tests passed, including the publication gate tests that compare `pair["limitations"]` with the criterion row.
- **MEASURED, contrasting.** The same fault run alone through `python -m Project.runner.execution.orchestrator --fault qr-render-mismatch --rehearsal --wave 3`, then the standalone oracle, gave `R-05b` `BOTH_FAIL / QR_RENDER_MISMATCH` on both sides and **no** provenance limitation, which means the real Chromium screenshot path ran and was classified as a browser capture.
- **Cause not established.** Likely candidates, none verified: Chromium startup or timing under four concurrent runs on this host, or a difference in the API worker path. I did not read the blocked side's reason. It is runner-owned and I did not edit it.
- **Consequence.** The reported `95/95, 0 skips` live result does not reproduce for this one test on my host in this session. Treat the Chromium `R-05b` path as **not yet stable under concurrent load** until the owner (Codex) explains it. Run the blind test's `R-05b` runs one at a time and confirm the decoder name in the journal is the Chromium one.

RETURN COMPLETE

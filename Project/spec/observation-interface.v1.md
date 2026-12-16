---
type: interface-spec
project: AfterDev
owner: Claude
task: C1
interfaceVersion: "1"
specRevision: "1.0"
status: PROPOSAL_PENDING_HUMAN_QA
---
# Observation interface v1 (Runner to Oracle file handoff)

This note fixes, byte for byte, what the runner and observers (Codex) write and what the independent oracle (Claude, task C2) reads. Neither side may guess. Where this note and a conversation disagree, this note wins until a recorded change replaces it.

> **Evidence boundary.** This is a **proposal**. No runner, observer or oracle that implements it exists yet. Statements about behaviour describe what the implementations must do.

Related: `criteria/R01-persistence.md`, `criteria/R02-receipt.md`, `criteria/R04-deployment.md`, `criteria/R05-payment.md`, `truth-tables/*.json`, `reason-codes.json`, `verdict-map.v1.json`, `viewer-labels.json`. Frozen contract: `Project/contracts/pair.schema.json` v1.0.

## 1. Trust model

- The **runner** (and its observers) write everything under `runs/<runId>/` except `oracle/`.
- The **oracle** writes **only** inside `runs/<runId>/oracle/`. It runs through a trusted path whose output directory the application under test and the ordinary observer processes cannot write.
- The oracle never imports anything from `Project/runner/` and never reads a verdict, count or parsed observation written by the runner. It reads raw bytes and computes everything itself.
- Journals are written and sealed **by the sinks themselves** (independent observer processes). The runner only requests actions and records them in `actions.jsonl`; `actions.jsonl` never contains counts, outcomes or verdicts.
- Same-host processes still share an operating-system trust boundary. This interface does not remove that limit (limitation `L16`).

## 2. Directory layout

`<runDir>` is `runs/<runId>`. Its directory name must equal `plan.json.runId`.

```text
runs/<runId>/
  plan.json
  plan.sha256
  clock.json
  manifests/
    pre-A.json   post-A.json
    pre-B.json   post-B.json
    pre-C.json   post-C.json      (only if profile C is in the plan)
    pre-D.json   post-D.json      (only if profile D is in the plan)
  actions.jsonl
  journals/
    <profile>/                    A | B | C | D, only profiles in the plan
      <channel>/                  smtp-client | smtp-agency | pay | http-proxy | control | health | egress | storage | qr-render
        segment-0001.jsonl
        segment-0001.seal
        segment-0002.jsonl
        segment-0002.seal
  oracle/                         written only by the oracle
    oracle-result.json
    pair-<criterion>.json         one per evaluated criterion that can be written as a v1.0 pair
    oracle-error.json             only on exit code 3 (diagnostic, never consumed by the publication gate)
```

Rules:

- Segment numbers are four digits, start at `0001`, and are consecutive within one `(profile, channel)`.
- Every `segment-NNNN.jsonl` must have a `segment-NNNN.seal`. A segment without a seal is read, hashed into `inputDigest`, and reported as `SEAL_MISSING`.
- A profile lists exactly the channels it uses in `plan.json.profiles[P].channels`. A channel directory not listed there, a file with another name, or a missing listed channel directory with no explanation is `INPUT_SCHEMA_INVALID` (exit `3`).
- `<criterion>` in `pair-<criterion>.json` is the pair `criterion` string exactly: `R-01`, `R-01-restart`, `R-02`, `R-02-demo`, `R-02-confirm`, `R-02-fc`, `R-05a`, `R-05b`, `R-05c`.

## 3. Canonical serialization (all runner and oracle JSON files)

| Item | Rule |
|---|---|
| Encoding | UTF-8, no BOM, strict (invalid bytes are an error) |
| Python call | `json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")` |
| Single-document files | `plan.json`, `clock.json`, manifests, seals, `oracle-result.json`, pair files, `oracle-error.json`: the canonical bytes with **no** trailing newline |
| JSON Lines files | `actions.jsonl` and every `segment-NNNN.jsonl`: one canonical document per line, each line ended by a single `\n` (LF only, never CRLF), no blank lines, no trailing spaces, last line also ends with `\n` |
| Numbers | Integers only. No fractions, no exponents, no `-0`, no `NaN` or `Infinity` |
| Integer range | Every integer is within +/-(2^53 - 1), **except** the nanosecond fields named in section 5.4, which are within +/-(2^63 - 1) and must be read with a big-integer-safe parser (Python reads them natively; JavaScript consumers must not parse these files with plain `JSON.parse`) |
| Strings | No lone surrogates; no NUL; any other code point allowed |
| Duplicate object keys | Rejected at any depth |
| Digest text | 64 lowercase hexadecimal characters, no `sha256:` prefix, in every file in this note **except** the pair files, which follow the schema pattern `sha256:<64 hex>` |

The oracle reads every file as raw bytes, checks that it is strict JSON, parses it, **re-serializes it with the call above, and requires the bytes to be identical** (`INPUT_NOT_CANONICAL` otherwise, exit `3`). That makes every file hash a hash of a unique representation.

`plan.sha256` is the exception to canonical JSON: it is exactly 65 bytes, 64 lowercase hex characters of `SHA-256(plan.json bytes)` followed by a single `\n`.

## 4. Identifier shapes

| Name | Shape |
|---|---|
| `runId` | `^[A-Za-z0-9_.-]{8,64}$` |
| `runShort` | first 12 hex characters of `SHA-256(UTF-8 of runId)` |
| `attemptId` | `^[A-Za-z0-9_.-]{1,64}$` |
| `correlationId` | `ord-` plus 32 lowercase hex characters (128 random bits), fresh per attempt and per profile |
| `profile` | `A`, `B`, `C` or `D` |
| `sinkInstanceId`, `writerLifecycleId` | `^[A-Za-z0-9_.-]{1,64}$` |
| evidence id | `ev-<runShort>-<criterion>-<profile>-<channel>-<segmentNNNN>-<seq>`, for example `ev-0a1b2c3d4e5f-R-02-confirm-B-smtp-client-0001-17`; always matches `^[A-Za-z0-9_.-]{1,100}$` |
| `pairId` | `pair-<runShort>-<criterion>` |

Evidence ids include the criterion so that two criteria that cite the same journal entry still get **different** ids (the viewer rejects ids shared across records).

## 5. File schemas

All objects are closed: any key not listed is `INPUT_SCHEMA_INVALID`. `v` is always the integer `1`.

### 5.1 `plan.json`

```json
{
  "v": 1,
  "runId": "run-20261216-0001",
  "startedUtc": "2026-12-16T10:00:00Z",
  "wave": 2,
  "build": { "artifactDigest": "<64 hex>", "sourceRef": "tag or commit text, display only" },
  "specDigests": { "reasonCodes": "<64 hex>", "criteriaTruthTables": "<64 hex>", "pairComparison": "<64 hex>", "verdictMap": "<64 hex>" },
  "parameters": {
    "approvalRef": null,
    "horizonSeconds": 300,
    "settlementSeconds": 30,
    "epsMaxNs": 50000000,
    "maxCoverageGapMs": 3000,
    "heartbeatIntervalMs": 1000,
    "restartTimeoutSeconds": 60,
    "vpaCaseMode": "exact",
    "requireRenderedQr": false,
    "freshnessLimitSeconds": null
  },
  "criteria": [
    { "criterion": "R-02-confirm", "revision": "v1", "windowSeconds": 120, "required": true, "sides": { "baseline": "A", "clientOnly": "B" } }
  ],
  "profiles": {
    "A": { "channels": ["smtp-client", "smtp-agency", "pay", "http-proxy", "control", "health", "egress", "storage"], "grants": { "clientSmtp": true, "agencySmtp": true, "clientVpa": true, "agencyVpa": true } },
    "B": { "channels": ["smtp-client", "pay", "http-proxy", "control", "health", "egress", "storage"], "grants": { "clientSmtp": true, "agencySmtp": false, "clientVpa": true, "agencyVpa": false } }
  },
  "sinks": [
    { "profile": "A", "channel": "smtp-client", "sinkInstanceId": "sink-A-smtp-client" }
  ],
  "attempts": [
    {
      "attemptId": "att-A-1",
      "profile": "A",
      "criteria": ["R-02-confirm", "R-05a", "R-05c"],
      "correlationId": "ord-<32 hex>",
      "parentAttemptId": null,
      "recipient": "buyer-<hex>@receipts.test",
      "amountMinor": 4900,
      "currency": "INR",
      "clientVpa": "buyer-<8 to 32 hex>@testupi",
      "agencyVpa": "agency-<8 to 32 hex>@testupi",
      "priorCorrelationIds": []
    }
  ],
  "allowedDiff": [],
  "storage": null,
  "manifestGeneratorSha256": "<64 hex>",
  "exclusionListSha256": "<64 hex>"
}
```

Rules:

- `wave` is `2` or `3`. `requireRenderedQr` must be `true` when `wave` is `3`.
- `specDigests` are the SHA-256 of the spec files' raw bytes as the runner saw them. The oracle compares them with its own copies; a difference is `SPEC_REVISION_MISMATCH` (exit `3`).
- `parameters.approvalRef` is `null` or a non-empty string naming the Decision log entry that agreed the values. `horizonSeconds` must exceed every `windowSeconds`. `epsMaxNs`, `maxCoverageGapMs`, `heartbeatIntervalMs`, `settlementSeconds`, `restartTimeoutSeconds` are positive integers. `freshnessLimitSeconds` is a positive integer or `null`. `vpaCaseMode` is `exact` or `insensitive`.
- `criteria[].windowSeconds` must equal the revision binding in `truth-tables/criteria-truth-tables.json` (`WINDOW_REVISION_MISMATCH` otherwise). `sides` names the profiles used as baseline and clientOnly (`R-02-fc` uses `C` and `D`; all others `A` and `B`).
- `attempts[]`: one per profile and attempt. `agencyVpa` is `null` for profiles without agency resources (B and D). `priorCorrelationIds` lists correlation IDs of earlier attempts for the same profile. `parentAttemptId` is `null` or an earlier `attemptId` (a retry is a new attempt). Identities must satisfy `PLAN_IDENTITY_INVALID` rules: `clientVpa` and `agencyVpa` match `^(buyer|agency)-[0-9a-f]{8,32}@testupi$` respectively, are fresh random values, never equal one another or another attempt's value, and never equal a documented example address; correlation IDs are unique across attempts.
- An attempt that lists `R-01-restart` must not list any `R-02*` criterion or `R-05c`. An attempt that lists `R-02-fc` must be on profile `C` or `D`.
- `sinks[]` lists every journal producer: one `sinkInstanceId` per `(profile, channel)`. Each profile's `channels` entry must have exactly one sink here.
- `storage` is `null` or `{ "dbRelativePath": string, "table": string, "columns": { "correlationId": string, "orderId": string, "customerEmail": string, "amountMinor": string, "currency": string } }`.
- `allowedDiff` is a sorted array of manifest field paths (section 5.3) that may differ between `pre` and `post` manifests.

### 5.2 `clock.json`

```json
{
  "v": 1,
  "clockDomainId": "perf_counter_ns@host1#boot-7f3a",
  "implementation": "QueryPerformanceCounter",
  "resolutionNs": 100,
  "qpcFrequencyHz": 10000000,
  "bootId": "boot-7f3a",
  "runtime": "CPython 3.12.10",
  "originNs": 123456789000000,
  "originUtcMs": 1797415200000,
  "endNs": 123516789000000,
  "endUtcMs": 1797415260000,
  "epsNs": 150000,
  "epsDerivation": { "tickNs": 100, "captureBoundNs": 149900, "method": "text description of how the bound was measured" },
  "suspendToleranceMs": 1000
}
```

- `originNs`, `endNs` are `perf_counter_ns()` readings (nanosecond fields, section 5.4). `originUtcMs`, `endUtcMs` are UTC milliseconds since the Unix epoch read at the same moments.
- Every nanosecond timestamp in every file of the run is a `perf_counter_ns()` reading from the **same** clock domain. A producer that records another `clockDomainId` (in `envelope` or elsewhere) triggers `CLOCK_DOMAIN_MIXED`.
- `epsNs = epsDerivation.tickNs + epsDerivation.captureBoundNs`. The oracle recomputes the sum; a mismatch is `CLOCK_BOUND_UNAVAILABLE`. `epsNs` of `null` is allowed only to express "not measured" and gives `CLOCK_BOUND_UNAVAILABLE`.
- Drift check: `abs((endNs - originNs) / 1e6 - (endUtcMs - originUtcMs)) <= suspendToleranceMs`, else `CLOCK_DRIFT_SUSPENDED`.

### 5.3 Manifest `manifests/{pre,post}-<profile>.json`

```json
{
  "v": 1,
  "phase": "pre",
  "profile": "A",
  "runId": "run-20261216-0001",
  "artifactDigest": "<64 hex>",
  "environmentDigest": "<64 hex>",
  "profileDigest": "<64 hex>",
  "files": [ { "path": "app/server.js", "sha256": "<64 hex>", "size": 1234, "class": "artifact" } ],
  "environment": { "os": "Windows 11 10.0.26300", "runtime": { "name": "node", "version": "22.1.0" }, "installedDependencies": [ { "name": "express", "version": "5.0.0" } ], "initialDatasetSha256": "<64 hex>", "invariantConfig": {}, "observerImplementation": "string", "clockPolicy": "perf_counter_ns" },
  "grants": { "clientSmtp": true, "agencySmtp": true, "clientVpa": true, "agencyVpa": true },
  "endpoints": { "httpPort": 4101, "clientSmtpPort": 7101, "agencySmtpPort": 7111, "paymentSinkPort": 7201 },
  "stateGenerations": { "clientSmtp": 1, "agencySmtp": 1, "clientVpa": 1, "agencyVpa": 1 },
  "declaredSubstitutions": { "recipient": "per-attempt", "clientVpa": "per-attempt", "ports": "per-profile" }
}
```

Digest recipes (the oracle recomputes all three with its own code and compares):

- `artifactDigest = sha256( canonical({"files": [f for f in files if f.class == "artifact"]}) )`, files sorted by `path` (bytewise).
- `environmentDigest = sha256( canonical(environment) )`.
- `profileDigest = sha256( canonical({"artifactDigest": ..., "environmentDigest": ..., "profile": ..., "grants": ..., "endpoints": ..., "stateGenerations": ..., "declaredSubstitutions": ...}) )`.
- `files[].class` is `artifact` or `support`; caches, logs, generated databases, timestamps and secrets are excluded by the exclusion list whose hash is `plan.exclusionListSha256`.

Checks:

- `artifactDigest` must equal `plan.build.artifactDigest` and be identical in every manifest; `environmentDigest` identical in every manifest; `profileDigest` pairwise different between profiles. Violations: `MANIFEST_DRIFT` or `PROFILE_DIGEST_COLLISION` (comparison quarantine).
- `pre-P` versus `post-P`: every field must be equal except the field paths listed in `plan.allowedDiff`. A field path is `/`-joined object keys, for example `stateGenerations/clientSmtp`. Any other difference is `MANIFEST_DRIFT`.

### 5.4 `actions.jsonl`

One line per runner action, in order. The runner records **only** what it did.

```json
{"action":"confirm","attemptId":"att-A-1","detail":{"method":"POST","path":"/api/checkout/ord-.../test-confirm"},"profile":"A","seq":4,"tNs":123460000000000,"utc":"2026-12-16T10:00:04Z","v":1}
```

| Field | Rule |
|---|---|
| `seq` | 1, 2, 3, ... consecutive |
| `tNs` | `perf_counter_ns()` reading taken **immediately before** the action starts (nanosecond field) |
| `utc` | wall clock, `YYYY-MM-DDTHH:MM:SSZ`, display only |
| `action` | one of `run-start`, `submit`, `confirm`, `query-new-session`, `kill`, `recreate`, `control-request`, `storage-read-request`, `run-end` |
| `attemptId`, `profile` | `null` for `run-start` and `run-end`, otherwise the attempt and its profile |
| `detail` | an object limited to `method` and `path` (HTTP actions), `phase` (`pre` or `close`, for `control-request`), `target` (`app` or `container`, for `kill` and `recreate`). **No counts, outcomes, verdicts or parsed observations.** |

Constraints the oracle enforces (`RETRY_IN_ATTEMPT` quarantine): at most one `submit` and one `confirm` per attempt; no `kill` or `recreate` inside an attempt that lists any `R-02*` criterion or `R-05c`; `kill` precedes `recreate` in an `R-01-restart` attempt.

Nanosecond fields (int64 range): `tNs` (actions), `tArrivalNs`, `retrievedAtNs`, `aLoNs`, `aHiNs`, `originNs`, `endNs`, `startedNs`, and the `loNs`/`hiNs` anchor fields of the oracle result.

### 5.5 Journal line `journals/<profile>/<channel>/segment-NNNN.jsonl`

```json
{"envelope":{"mailFrom":"app@store.test","peer":"127.0.0.1:50234","rcptTo":["buyer-7f3a@receipts.test"]},"kind":"smtp-message","rawB64":"UmVjZWlwdC4uLg==","rawSha256":"<64 hex>","seq":17,"sinkInstanceId":"sink-B-smtp-client","tArrivalNs":123461000000000,"v":1,"writerLifecycleId":"life-1"}
```

| Field | Rule |
|---|---|
| `v` | `1` |
| `sinkInstanceId` | the producer named in `plan.sinks` for this `(profile, channel)` |
| `writerLifecycleId` | identifies one start of the writer process; changes on every restart |
| `seq` | integer >= 1, strictly consecutive within `(sinkInstanceId, writerLifecycleId)` across segments |
| `tArrivalNs` | `perf_counter_ns()` reading taken by the writer **at receive time, before any parsing**; non-decreasing within a lifecycle |
| `kind` | from the registry below, matching the channel |
| `rawB64` | standard Base64 (RFC 4648 section 4, with padding, no line breaks) of the **raw received bytes**; `""` when the entry has no payload |
| `rawSha256` | SHA-256 of the decoded `rawB64` bytes, 64 lowercase hex characters (the hash of the empty string for `""`) |
| `envelope` | object of **sink-observed** facts only. Never app-reported labels |

Event identity: `(sinkInstanceId, writerLifecycleId, seq)`. The same key twice is one event. The same key with different `rawSha256` is `JOURNAL_INCONSISTENT`.

Kind registry (envelope keys are exactly these; extra keys are `INPUT_SCHEMA_INVALID`):

| Channel | Kind | `rawB64` holds | `envelope` keys |
|---|---|---|---|
| `smtp-client`, `smtp-agency` | `smtp-message` | the SMTP DATA content | `mailFrom` (string), `rcptTo` (array of strings), `peer` (string) |
| `smtp-client`, `smtp-agency`, `pay` | `control-injection` | the injected control payload | `phase` (`pre` or `close`), `controlId` (string), `retrievedAtNs` (nanosecond field: when the reader read it back; `null` if not read back), `namespace` (`control`) |
| `smtp-client`, `smtp-agency`, `pay`, `http-proxy`, `egress`, `storage`, `health`, `control` | `heartbeat` | `""` | `{}` |
| any sink channel | `sink-lifecycle` | `""` | `event` (`start`, `stop`, `handoff`) |
| `pay` | `pay-callback` | the full raw HTTP request (request line, headers, body) | `peer` (string), `listenerPort` (integer) |
| `http-proxy` | `http-request` | raw request bytes | `exchangeId` (string), `attemptId` (string), `profile` (string), `upstreamPort` (integer) |
| `http-proxy` | `http-response` | raw response bytes | `exchangeId` (string), `timedOut` (`false`) |
| `http-proxy` | `http-timeout` | `""` | `exchangeId` (string), `timedOut` (`true`) |
| `control` | `process-start` | `""` | `processKey` (string), `role` (`app`, `sink`, `proxy`), `pid` (integer), `startedNs` (nanosecond field) |
| `control` | `process-exit` | `""` | `processKey` (string), `exitCode` (integer or `null`) |
| `control` | `process-census` | `""` | `phase` (`after-kill`), `method` (`job-object` or `container-list`), `survivors` (array of `{processKey, pid}`) |
| `health` | `health-probe` | raw response bytes or `""` | `phase` (`startup` or `after-recreate`), `httpStatus` (integer or `null`), `ok` (boolean), `bodyMatches` (boolean) |
| `egress` | `egress-attempt` | `""` | `attemptKind` (`dns` or `connect`), `target` (string), `pid` (integer or `null`) |
| `egress` | `tripwire-selftest` | `""` | `ok` (boolean) |
| `storage` | `commit-bracket` | `""` | `correlationId` (string), `aLoNs`, `aHiNs` (nanosecond fields) |
| `storage` | `storage-read` | `""` | `ok` (boolean), `error` (string or `null`), `dbSha256` (hex or `null`), `rowCount` (integer or `null`), `rows` (array of objects with the plan's column names, string and integer values only) |
| `storage` | `datadir-hash` | `""` | `phase` (`before-order`, `after-order`, `after-recreate`), `treeSha256` (hex), `fileCount` (integer) |
| `storage` | `volume-identity` | `""` | `phase` (`before-kill`, `after-recreate`), `volumeId` (string) |
| `qr-render` | `qr-render` | the screenshot bytes (or `""` if not kept) | `domQrElementPresent` (boolean), `decodedText` (string or `null`), `screenshotSha256` (hex or `null`), `selftestOk` (boolean), `decoder` (`{name, version}`) |

Notes:

- `smtp-client` and `smtp-agency` are separate sinks with separate ports; the oracle takes the channel from the **directory**, never from message content.
- The sink emits a `heartbeat` at least every `plan.parameters.heartbeatIntervalMs`.
- A positive control (`phase: "pre"`) must be injected **directly into the sink**, not sent through the app or the withdrawn sender, and its `retrievedAtNs` must be set before the action it protects. The closing control (`phase: "close"`) must be injected at or after `A_hi + W + eps` and read back.
- Payloads in `rawB64` may contain app-controlled text. The oracle treats them as untrusted data and never executes or renders them.

### 5.6 Seal `segment-NNNN.seal`

Written by the **sink** when it closes the segment.

```json
{"firstSeq":1,"lastSeq":42,"lifecycleId":"life-1","segmentSha256":"<64 hex>","v":1}
```

| Field | Rule |
|---|---|
| `segmentSha256` | SHA-256 of the exact bytes of the matching `segment-NNNN.jsonl` |
| `firstSeq`, `lastSeq` | first and last `seq` in that segment |
| `lifecycleId` | the `writerLifecycleId` of every line in the segment |
| `handoffFrom` | `null`, or on the **first** segment of a new lifecycle `{ "lifecycleId": "...", "lastSeq": n, "segmentSha256": "<64 hex>" }` naming the final sealed segment of the previous lifecycle. A handoff must be consecutive: the new lifecycle's first entry must be a `sink-lifecycle` entry with `event: "handoff"` |

(`handoffFrom` is optional: the key may be absent or `null` when there is no handoff. Whichever form the sink wrote is what gets hashed; the canonical re-serialization check keeps that form.)

Oracle checks: hash equals `segmentSha256` (`SEGMENT_HASH_MISMATCH`), first/last/lifecycle equal the segment content (`SEAL_MISMATCH`), each line's `rawSha256` equals the hash of its decoded `rawB64` (`RAW_HASH_MISMATCH`), `seq` consecutive (`JOURNAL_GAP`), `tArrivalNs` non-decreasing (`JOURNAL_INCONSISTENT`), lifecycle changes linked by a handoff (`WRITER_HANDOFF_UNSEALED`).

### 5.7 `oracle/oracle-result.json`

```json
{
  "composites": [],
  "criteria": [
    {
      "baselineProfile": "A",
      "clientOnlyProfile": "B",
      "comparison": "BOTH_PASS",
      "criterion": "R-02-confirm",
      "limitations": ["..."],
      "notes": [],
      "pairFile": "oracle/pair-R-02-confirm.json",
      "pairOmittedReason": null,
      "pairSha256": "<64 hex>",
      "revision": "v1",
      "sides": {
        "baseline": {
          "anchor": { "hiNs": 123460000000000, "loNs": 123460000000000, "source": "CONFIRM_SEND" },
          "attemptId": "att-A-1",
          "counts": { "ambiguous": 0, "attributedInWindow": 1, "late": 0, "unattributable": 0, "unrelated": 0 },
          "coverage": "full",
          "evidenceIds": ["ev-..."],
          "observerHealthy": true,
          "outcome": "PASS",
          "primaryReason": "SINGLE_MATCH_IN_WINDOW",
          "secondaryReasons": []
        },
        "clientOnly": { }
      },
      "status": "EVALUATED",
      "windowSeconds": 120
    }
  ],
  "diagnostics": { "withdrawalPair": null },
  "exitCode": 0,
  "inputDigest": "<64 hex>",
  "oracleVersion": "1.0.0",
  "quarantine": null,
  "runId": "run-20261216-0001",
  "runLevelNotes": [],
  "specDigests": { "criteriaTruthTables": "<64 hex>", "pairComparison": "<64 hex>", "reasonCodes": "<64 hex>", "verdictMap": "<64 hex>" },
  "v": 1
}
```

Rules:

- `status` is `EVALUATED`, `QUARANTINED` or `NOT_EVALUATED`. A `QUARANTINED` entry has `comparison: null` and `pairFile: null`; its `sides` keep genuine per-side outcomes only for **comparison** quarantines (`MANIFEST_DRIFT`, `ISOLATION_BREACH`) and are `null` for evidence quarantines.
- `pairOmittedReason` is `null` when a pair file exists, otherwise `V1_UNREPRESENTABLE`, `QUARANTINED`, `NOT_OBSERVED` or `NOT_APPLICABLE`.
- `composites` holds the `R-05` composite: `{criterion: "R-05", revision: "v1", status, comparison, notes, limitations, sides: {baseline: {outcome, primaryReason, parts: {a, b, c}}, clientOnly: {...}}}`. No pair file.
- `diagnostics.withdrawalPair` is `null` or `{ "baselineProfile": "C", "clientOnlyProfile": "D", "baseline": {outcome, primaryReason}, "clientOnly": {outcome, primaryReason}, "comparison": "..." }`.
- `quarantine` is `null` or `{ "reasons": [ { "code": "...", "scope": "run|profile|criterion", "profiles": ["A"], "criteria": ["R-02"], "detail": "static registry description" } ] }` sorted by `code`, `scope`, then the lists.
- `exitCode` mirrors the process exit code (`0` or `2`); there is no `oracle-result.json` for exit code `3`.
- All arrays are sorted: `criteria` by `(criterion, revision)`; `secondaryReasons`, `notes`, `evidenceIds` ascending bytewise; `quarantine.reasons` as above.
- **Determinism:** the file contains no wall-clock time, no host name, no path, no random value. Running the oracle twice on the same input yields byte-identical `oracle-result.json` and pair files.
- A pair side's `observerHealthy` is `true` exactly when `coverage` is `full` and there is no integrity finding on any receipt channel of the profile.

### 5.8 `oracle/pair-<criterion>.json` (frozen contract v1.0, authored only by the oracle)

Field derivation (every field comes from sealed evidence, the plan or the spec, never from the runner's summaries):

| Pair field | Value |
|---|---|
| `schemaVersion` | `"1.0"` |
| `mode` | `"local_fixture"` |
| `pairId` | `pair-<runShort>-<criterion>` |
| `criterion`, `revision` | from the revision binding |
| `artifact` | `sha256:` + `plan.build.artifactDigest` |
| `plan` | `sha256:` + contents of `plan.sha256` (without the newline) |
| `environment` | `sha256:` + `environmentDigest` from the pre manifests |
| `startedUtc` | the `utc` of the earliest action whose `attemptId` belongs to this criterion's attempts |
| `windowSeconds` | the revision's value (for criteria with no time window, `1`, see the criteria notes) |
| `baseline.correlationId`, `clientOnly.correlationId` | each side's attempt `correlationId` (distinct) |
| `*.profileDigest` | `sha256:` + the pre manifest `profileDigest` of that profile (distinct) |
| `*.outcome` | the side outcome; only `PASS`, `FAIL`, `BLOCKED` |
| `*.observerHealthy` | rule in section 5.7; **a pair is written only if `observerHealthy` is `true` or the outcome is `BLOCKED` on every side** |
| `*.reason` | primary reason code, a colon, a space, then the registry description of that code (at most 1024 characters, at least one non-space) |
| `*.evidenceIds` | at least one evidence id: for evidence-based sides every attributed event plus the pre and close control entries; for `BLOCKED` sides the health, outage or precondition entry that explains the block. Never a placeholder |
| `comparison` | derived with `truth-tables/pair-comparison.json` |
| `limitations` | the criterion's `pairLimitations` plus, when `plan.parameters.approvalRef` is `null`, `"The window and tolerance values have not yet been formally agreed."`; at least one non-empty string, unique |

The pair file is the canonical serialization (section 3). It must pass `Project/tests/check_contract.py` and the viewer's `validatePair`. Evidence ids must be disjoint across the two sides and across all pair files of a run.

## 6. `inputDigest`

`inputDigest` binds an oracle result to the exact input bytes. The backend recomputes it independently before publishing (publication gate).

Recipe (all hashes are SHA-256, lowercase hex, over **raw file bytes**):

```python
doc = {
  "recipe": "afterdev-input-digest-v1",
  "planSha256":    <contents of plan.sha256 without the trailing newline>,
  "clockSha256":   sha256(bytes of clock.json),
  "actionsSha256": sha256(bytes of actions.jsonl),
  "manifests": sorted([{"path": p, "sha256": sha256(bytes)} for every file under manifests/], key=path),
  "segments":  sorted([{"path": p, "sha256": sha256(bytes)} for every segment-NNNN.jsonl under journals/], key=path),
  "seals":     sorted([{"path": p, "sha256": sha256(bytes)} for every segment-NNNN.seal under journals/], key=path),
}
inputDigest = sha256( json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8") ).hexdigest()
```

- `path` is relative to `<runDir>`, uses `/`, and sorts bytewise on its UTF-8 bytes.
- The inventory is **authoritative**: it lists every file that exists under `manifests/` and `journals/`. A segment with no seal still appears in `segments` and is reported; a stray file is `INPUT_SCHEMA_INVALID` (exit `3`).
- `plan.json` itself is covered through `plan.sha256` (the oracle first checks `sha256(plan.json) == plan.sha256`, else `PLAN_DIGEST_MISMATCH`, exit `3`). `clock.json` is covered explicitly because `eps` governs every timing decision. Including `clockSha256` is **locked in interface version 1**: it was added to the four items named in the build plan (plan, manifests, seals, actions) and agreed by the coordinator (Antigravity). Changing it requires a new interface version (section 9).
- The seals pin each segment's hash, so the segments list additionally pins files that have no seal.
- Nothing under `oracle/` is part of the digest.

Test vector (use to check an implementation): with `plan.json` = the 7 bytes `{"v":1}`, `clock.json` = the same 7 bytes, `actions.jsonl` = the 10 bytes `{"seq":1}` plus LF, `manifests/pre-A.json` = `pre-A`, `manifests/post-A.json` = `post-A`, `journals/A/pay/segment-0001.jsonl` = `line1` plus LF, `journals/A/pay/segment-0001.seal` = `seal1`, and `plan.sha256` = the SHA-256 of `plan.json`:

```text
planSha256    afbf9d0f3560b0fd7795e81c42a0a79ee6b6fc67e064f77826aee642cad28d91
actionsSha256 40fe96e5dc9e9822902a3f343389fa3cd531c145a19eb55881b0be5e9b0962e7
inputDigest   476b59de731c79e4cf3581e8c267e478fe8faa3b0c15e03b7daa2cb549537194
```

(The vector shows the recipe only; those toy files would not pass the schema checks in section 5.)

## 7. Invocation and exit codes

```text
python -I Project/tests/oracle/evaluate.py <runDir>
```

- Exactly one argument: the path to `runs/<runId>`. No options. `-I` is required so a planted module in the run directory or working directory cannot be imported.
- The process reads only `<runDir>` and the spec files it was built against, and writes only inside `<runDir>/oracle/`. It deletes every existing file in `oracle/` first, then writes new files (each by write-to-temporary-name then rename), so the set of pair files always equals the current evaluation.
- No network access.

| Exit code | Meaning | Files written |
|---|---|---|
| `0` | Evaluated. Outcomes may be `PASS`, `FAIL` or `BLOCKED` | `oracle-result.json`, pair files |
| `2` | Evaluated, and at least one quarantine reason exists (`quarantine` is non-null) | `oracle-result.json`, pair files for criteria that could be written |
| `3` | Invalid input (missing file, malformed or non-canonical JSON, schema, digest, identity or revision mismatch) | optional `oracle-error.json` only; **no** `oracle-result.json` |

The backend must treat exit `3` as "no verdict" and must never fall back to a runner-generated result.

## 8. Channels and who writes them

| Channel | Producer | Purpose |
|---|---|---|
| `smtp-client` | per-profile buyer mail sink | receipts delivered to the buyer's configured mail server |
| `smtp-agency` | per-profile agency mail sink (profiles A and C, plus D and B when run as detectors) | receipts delivered to the agency's mail server |
| `pay` | per-profile payment notification listener | local synthetic payment callbacks |
| `http-proxy` | recording HTTP proxy | raw request and response bytes between the runner and the app |
| `control` | process supervisor | process start, exit, census |
| `health` | health prober and sink self-probes | `/health` results |
| `egress` | egress tripwire | outside DNS or connection attempts, tripwire self-test |
| `storage` | read-only storage reader and trusted fixture adapter | database copy reads, commit brackets, data folder hashes, volume identity |
| `qr-render` | browser renderer (Wave 3) | rendered QR decode |

Profiles C and D must run `smtp-client`, `smtp-agency`, `pay` and `egress` sinks so any delivery is observed (needed by `R-02-fc v1`).

## 9. Compatibility and change control

- This is interface version `1`. A change to any field, rule or digest recipe needs a recorded compatibility review by the runner owner, the oracle owner and the viewer owner, and a new interface version note; it is never edited in place.
- The shared malformed-input corpus (`Project/tests/oracle/malformed-input/`) applies to **pair files** and to the strict parsing of every file in this interface.
- Open human decisions that parameterize this interface are listed at the end of each criterion note and summarized in the C1 handoff.

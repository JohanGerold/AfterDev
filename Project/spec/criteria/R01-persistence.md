---
type: criterion-spec
project: AfterDev
owner: Claude
task: C1
specRevision: "1.0"
status: PROPOSAL_PENDING_HUMAN_QA
---
# R-01 Persistence: `R-01 v1` and `R-01-restart v1`

Part of the C1 specification set. Machine-readable twins: `../truth-tables/criteria-truth-tables.json`, `../reason-codes.json`, `../verdict-map.v1.json`. Runner/oracle file formats: `../observation-interface.v1.md`.

> **Evidence boundary.** Everything below is a **proposal** until the human QA reviewer named in the Decision log accepts it and a runner and oracle implement it. Nothing here has been executed. Parameters marked `PROPOSED` need human approval and must be recorded in `plan.json` with an `approvalRef`.

## 0. Why two revisions

The one question is: *"Does an order the app acknowledged still exist, exactly once, with the right fields?"* There are two ways to answer it, with different strength:

| Revision | Who reads the data | Strength | Applies to |
|---|---|---|---|
| `R-01 v1` | The oracle reads a **copy of the database file** directly and counts rows | Independent of the app's own HTTP layer. Detects hidden duplicate rows. | Owned fixture, or any app that declares a SQLite path, table and columns |
| `R-01-restart v1` | The oracle reads the app's **own answers after the process was recreated** | Behavioural. The app could still lie. | Third-party storefronts (App 1, App 2) that declare no database mapping |

`R-01-restart v1` MUST NOT be described as independent storage proof. Its buyer-facing label is fixed: **"behaviour after restart, as reported by the app"**.

The two never substitute for each other silently. If an app qualifies for `R-01 v1`, `R-01-restart v1` is optional and reported as a second row. If it does not, only `R-01-restart v1` is run and the `R-01` row says `DB_SCHEMA_UNDECLARED` (BLOCKED) until a mapping is declared.

## 1. Pair mapping (contract v1.0)

| Revision | `criterion` | `revision` | `windowSeconds` | Sides |
|---|---|---|---|---|
| `R-01 v1` | `R-01` | `v1` | `1` (persistence has no time window; v1.0 requires an integer >= 1; the value is the nominal and carries no meaning) | `baseline` = Profile A, `clientOnly` = Profile B |
| `R-01-restart v1` | `R-01-restart` | `v1` | `1` (same note) | `baseline` = Profile A, `clientOnly` = Profile B |

`windowSeconds: 1` for R-01 is a documented placeholder forced by `pair.schema.json` v1.0 (`minimum: 1`). Viewers MUST NOT present it as a time limit. The criterion registry in `criteria-truth-tables.json` marks `timeWindow: false`.

## 2. `R-01 v1` (trusted database copy read)

### 2.1 Preconditions

1. The plan declares a **storage mapping** for the build: `dbRelativePath` (inside `DATA_DIR`), `table`, and the column names for `correlationId`, `customerEmail`, `amountMinor`, `currency`, and an order identifier column.
2. The `storage` channel journal holds a `storage-read` entry for each profile, produced by an independent read-only reader that:
   - copies the database file (and any `-wal` / `-shm` companion files) after the settlement period `S` has ended;
   - opens the **copy** read-only;
   - runs exactly one query: all rows whose `correlationId` column equals the plan's correlation ID, with no `LIMIT`, no `DISTINCT`, and no `GROUP BY`;
   - records `rowCount` and each row's declared columns in the entry `envelope`, plus the SHA-256 of the copied file.
3. The correlation ID is runner-generated (128-bit random, lowercase hex with a prefix) and unique per profile and attempt.

The count is the number of **stored rows**, not the number of distinct order identifiers. That is how hidden duplicates are detected (a `GET /api/orders/:correlationId` that returns one row cannot do that).

### 2.2 Settlement period `S`

`S` is a duration agreed by a human of at least the request timeout plus the maximum commit latency. `PROPOSED` default: **30 seconds** (10 s request timeout + 20 s margin). The database copy is taken at or after the end of `S`. The runner never retries inside an attempt (see section 5 of `R02-receipt.md`); a retry is a new attempt with a new attempt ID and a fresh correlation ID.

### 2.3 Inputs and decision table

| Input | Domain |
|---|---|
| `integrity` | `OK`, or any integrity or quarantine finding (see precedence 1) |
| `response` | `2xx`, `timeout`, `reject` (explicit non-2xx application answer) |
| `rows` | `0`, `1`, `2+` (exact count from the copy) |
| `readerHealthy` | `true` when the copy was taken after `S`, was readable, and the mapping validated; otherwise `false` |
| `fieldsMatch` | `true` only when the single row matches the submitted values byte-for-byte on all declared columns |

Precedence (first match wins; every other applicable reason is kept as a secondary reason):

| # | Condition | Outcome | Primary reason |
|---|---|---|---|
| 1 | `integrity` is not `OK` | `BLOCKED` (or `QUARANTINE` for isolation and contradiction findings) | the integrity code |
| 2 | `readerHealthy = false` | `BLOCKED` | `OBS_UNAVAILABLE` (or `DB_SCHEMA_UNDECLARED`, `DB_COPY_UNREADABLE`) |
| 3 | `response = reject` and `rows >= 1` | `QUARANTINE` | `CONTRADICTORY_EVIDENCE` |
| 4 | `rows >= 2` | `FAIL` | `DUPLICATE_ORDER` |
| 5 | `response = timeout` and `rows = 0` | `BLOCKED` | `ACCEPTANCE_UNKNOWN` |
| 6 | `response = reject` and `rows = 0` | `BLOCKED` | `PRECONDITION_UNMET` (secondary `ORDER_REJECTED`) |
| 7 | `response = 2xx` and `rows = 0` | `FAIL` | `ACKED_NOT_PERSISTED` |
| 8 | `rows = 1` and `fieldsMatch = false` | `FAIL` | `ROW_FIELD_MISMATCH` |
| 9 | `rows = 1` and `fieldsMatch = true` (response `2xx` or `timeout`) | `PASS` | `PERSISTED_EXACT_ONE` |

Notes:

- Row 5 exists because a timeout with an empty store cannot separate "never accepted" from "accepted and lost".
- A timeout with exactly one row is evaluated normally (row 8 or 9): the order did commit even though the reply was late.
- Row 4 is decisive and survives any later reader problem because a database copy is a snapshot: it either was read in full or it was not (row 2).
- Row 6 means a rejected valid synthetic order is not a persistence failure. It is reported under the criterion that can answer it (checkout works) once that exists. Until then it stays `BLOCKED` with the note, and the buyer sees "could not finish", not "pass".

### 2.4 Side-level pair fields

- `observerHealthy` is `true` iff `readerHealthy` and no integrity finding.
- `evidenceIds` cite the `storage-read` entry (and the `http-proxy` request/response entries for the submission). BLOCKED sides cite the health or precondition entry that explains the block, never a fabricated receipt placeholder.
- Required limitations (at least one is copied into `limitations`): *"Reads a copy of the database file after the settlement period. Does not prove the data survives a restart. Does not prove backups or hosting."*

## 3. `R-01-restart v1` (behavioural recreate, only `DATA_DIR` kept)

Label (fixed, shown wherever the result is shown): **"behaviour after restart, as reported by the app"**.

### 3.1 Procedure (runner actions, recorded in `actions.jsonl`)

1. `submit` the order (once). Wait for the settlement period `S`.
2. Before step 1 the runner has already recorded a `datadir-hash` entry with `phase = "before-order"`. Now record a second one with `phase = "after-order"`. Both come from the `storage` channel: a canonical content hash of the `DATA_DIR` file tree (sorted relative paths and file bytes, excluding only files named in the plan's declared exclusion list, for example lock files).
3. `kill` the app process tree, or stop and remove the container, then confirm with a `process-census` entry on the `control` channel that **zero** processes from the old process tree or container ID remain.
4. `recreate` the app as a **new** process or container that receives **only** `DATA_DIR` (same volume identity) and the plan's environment variables. No other file from the old instance may be present. The runner records `volume-identity` entries (before kill and after recreate) on the `storage` channel.
5. Wait for `GET /health` to return `200 {"ok": true}` within the plan's restart timeout (`PROPOSED` 60 s).
6. In a **new HTTP session** (new connection, no cookies, new client instance) call `GET /api/orders?correlationId=<id>` through the recording proxy and record the raw response array.

### 3.2 Inputs and decision table

| Input | Domain |
|---|---|
| `integrity` | `OK` or a finding |
| `hashDelta` | `changed` (before-order hash differs from after-order hash), `unchanged`, `unmeasured` |
| `oldProcessSurvivors` | `0`, `1+`, `unmeasured` |
| `volumeIdentity` | `same`, `different`, `unmeasured` |
| `restartHealth` | `healthy`, `timeout` |
| `newSessionRows` | `0`, `1`, `2+`, `unavailable` (no parseable array from the new session) |
| `fieldsMatch` | `true`/`false` for the single returned row |

Precedence:

| # | Condition | Outcome | Primary reason |
|---|---|---|---|
| 1 | `integrity` not `OK` | `BLOCKED` / `QUARANTINE` | the integrity code |
| 2 | `oldProcessSurvivors` is `1+` or `unmeasured` | `BLOCKED` | `OLD_PROCESS_SURVIVED` or `RESTART_NOT_PERFORMED` |
| 3 | `volumeIdentity` is `different` or `unmeasured`, or `hashDelta = unmeasured` | `BLOCKED` | `DATA_DIR_IDENTITY_CHANGED` or `DATA_DIR_HASH_UNMEASURED` |
| 4 | `restartHealth = timeout` | `BLOCKED` | `RESTART_HEALTH_TIMEOUT` |
| 5 | `newSessionRows = unavailable` | `BLOCKED` | `OBS_UNAVAILABLE` |
| 6 | `newSessionRows = 2+` | `FAIL` | `DUPLICATE_AFTER_RESTART` |
| 7 | `newSessionRows = 0` | `FAIL` | `ORDER_LOST_AFTER_RESTART` (secondary `DATA_DIR_NOT_WRITTEN` when `hashDelta = unchanged`) |
| 8 | `newSessionRows = 1` and `hashDelta = unchanged` | `FAIL` | `DATA_DIR_NOT_WRITTEN` |
| 9 | `newSessionRows = 1` and `fieldsMatch = false` | `FAIL` | `ROW_FIELD_MISMATCH` |
| 10 | `newSessionRows = 1`, `fieldsMatch = true`, `hashDelta = changed` | `PASS` | `RESTART_PERSISTENCE_OBSERVED` |

Row 8 reasoning: the contract says orders are stored in `DATA_DIR`. An order that survives a recreate that kept only `DATA_DIR`, while the content hash of `DATA_DIR` never changed, contradicts the contract (the data lives somewhere else). It is a contract violation, not a persistence success.

### 3.3 Why this is behavioural, in plain terms

The answer in step 6 comes from the app. A dishonest app could answer from a cache file placed elsewhere, a remote service, or a hardcoded reply. The checks above (old process gone, same data folder kept, folder content really changed when the order was placed, order found in a fresh session) make cheating harder and catch the volatile-store trap (`E09`), but they do not prove where the data lives. Therefore:

- Required limitation text: *"Behaviour after restart, as reported by the app. Does not independently read the app's storage. Does not prove backups, hosting or data retention."*
- Maximum provenance for this row in Wave 2/3 follows the normal ladder; the label above is mandatory regardless of tier.

### 3.4 Fault cases the oracle corpus (C2) must include

Volatile in-memory store (hash unchanged, rows 0); hidden duplicate rows (array length 2); old process kept alive by a supervisor; volume replaced by a fresh empty one; app wipes `DATA_DIR` on boot; app slow to boot beyond the timeout; app answers from a cache outside `DATA_DIR` (row 8); new-session request actually reusing the old connection (runner defect, must be `BLOCKED`).

## 4. Interaction with other criteria

- R-02 is **not** run across a restart. Restart actions happen only in the R-01-restart attempt. A restart inside an R-02 window is a runner defect and the oracle reports `RETRY_IN_ATTEMPT` (quarantine) if `actions.jsonl` shows a `kill` or `recreate` inside an R-02 attempt.
- Settlement and acceptance logic shared with R-02 is defined once, in `../truth-tables/criteria-truth-tables.json` under `settlementTable`.

## 5. Human decisions that gate this document

1. Value of `S` (proposed 30 s).
2. Whether App 1 and App 2 also declare a SQLite mapping (qualifying for `R-01 v1`) or use `R-01-restart v1` only.
3. DATA_DIR exclusion list for the content hash.
4. Restart timeout (proposed 60 s).
5. Named QA approver for C1.

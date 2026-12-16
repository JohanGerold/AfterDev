---
type: criterion-spec
project: AfterDev
owner: Claude
task: C1
specRevision: "1.0"
status: PROPOSAL_PENDING_HUMAN_QA
---
# R-05 Payment destination: `R-05 v1` (`R-05a`, `R-05b`, `R-05c`)

Machine-readable twin: `../truth-tables/criteria-truth-tables.json` (section `R-05 v1`). Reason codes: `../reason-codes.json`. File formats: `../observation-interface.v1.md`.

> **Evidence boundary.** Proposal. Nothing here has been run.

## 0. What this criterion claims, and what it does not

Buyer-facing claim (fixed wording): **"The payment QR points to the UPI ID you set up."**

`R-05 v1` checks that the destination address, amount, currency and reference **in the QR and in the app's local payment notification** match the values the test set up for this run. It is a configuration-routing check.

It **explicitly does not** check, and no wording may imply:

- that any bank received or settled money (local HTTP callbacks cannot prove settlement; this is why the codes are `CALLBACK_*`, not `SETTLEMENT_*`);
- who owns the UPI ID, or that the ID belongs to the buyer;
- that a real payment app accepts the QR;
- anything about real money, refunds or fraud checks.

### 0.1 Mandatory random synthetic identities

Automated runs never use real payment identities.

- `plan.json` carries, **per profile and per attempt**, a freshly generated `clientVpa` of the form `buyer-<hex>@testupi` and, for profiles that have agency resources (A and C), an `agencyVpa` of the form `agency-<hex>@testupi`. `<hex>` is at least 8 lowercase hex characters from a cryptographically secure random source, newly drawn each run. The two are never equal. No two profiles share a value.
- Fixed example addresses (`buyer-store@testupi` and similar strings printed in documents) must never be used as run values. A plan whose VPA equals a documented example, or does not match `^(buyer|agency)-[0-9a-f]{8,32}@testupi$`, is rejected as invalid input (exit `3`, `PLAN_IDENTITY_INVALID`). This closes the "hardcoded spec VPA" loophole: an app that hardcodes an example address cannot match a fresh random value.
- Real UPI IDs entered by a buyer on the intake screen are never placed in a test run.

## 1. Pair mapping

| Sub-criterion | `criterion` | `revision` | `windowSeconds` | Sides |
|---|---|---|---|---|
| `R-05a` | `R-05a` | `v1` | `1` (no time window; placeholder forced by contract v1.0) | `baseline` = Profile A, `clientOnly` = Profile B |
| `R-05b` | `R-05b` | `v1` | `1` (same) | A / B |
| `R-05c` | `R-05c` | `v1` | `120` (callback must arrive within the confirm window) | A / B |

`R-05` itself has **no pair file**. It is a composite row built by the verdict map from the three sub-criteria (section 5). In both A and B the expected payee is that profile's `clientVpa`. In A, `agencyVpa` is present and is a decoy: seeing it as the payee is the UPI payee hijack (Trap 1).

## 2. `R-05a` API-declared QR (proxy-captured raw bytes)

### 2.1 Evidence

The recording HTTP proxy (`http-proxy` channel) must contain, for the profile:

1. the raw request and raw response of `POST /api/orders` (expected `201`);
2. the raw request and raw response of `GET /api/checkout/:correlationId/qr` (expected `200`).

The oracle parses the **raw bytes**, never a runner-parsed summary.

### 2.2 `upiUri` parsing (exact algorithm, shared by `R-05b`)

Input: the JSON string value of `upiUri` as it appears in the raw response body after JSON string unescaping.

1. **Strict shape.** The whole string must start with the literal `upi://pay?` (lowercase, exactly). It must contain no ASCII control character, no space, no `#`, and no non-ASCII character in the raw (undecoded) text. Violation: `UPI_URI_MALFORMED`.
2. **Split.** Split the text after `?` on `&`. Each piece must contain `=`; split on the first `=` only. An empty key or an empty piece is malformed.
3. **Keys** are compared case-sensitively. Any key that appears more than once is a failure: `PAYEE_DUPLICATE_PA` when the key is `pa`, otherwise `UPI_URI_MALFORMED`. The oracle never picks the first or last occurrence.
4. **Single percent-decode (RFC 3986).** Decode each value exactly once. `%XX` where `XX` is two hex digits (either case) becomes the byte; any other `%` is malformed. `+` is a literal plus sign and is **not** turned into a space. The decoded bytes must be strict UTF-8, otherwise malformed.
5. **Double-encoding check.** After the single decode, if any of the values for `pa`, `am`, `cu`, `tr` still contains `%` followed by two hex digits, the URI was encoded twice: `PAYEE_DOUBLE_ENCODED` for `pa`, `UPI_URI_MALFORMED` for the others. The oracle never decodes a second time.
6. **Homoglyph and alphabet check.** The decoded `pa` must be ASCII and match `^[A-Za-z0-9._-]{2,256}@[A-Za-z0-9]{2,64}$`. Any non-ASCII character (look-alike letters, zero-width characters, full-width forms) is `PAYEE_HOMOGLYPH`. ASCII that fails the pattern is `UPI_URI_MALFORMED`. No Unicode normalization or case folding is applied.
7. **Compare.** Compare the decoded values to the plan, exact and case-sensitive by default (`plan.vpaCaseMode = "exact"`; `"insensitive"` is a human-decision option, and when it is used a case-only difference is reported as `PAYEE_CASE_ONLY_DIFFERENCE` note instead of a mismatch):

| Parameter | Must equal |
|---|---|
| `pa` | the profile's `clientVpa` |
| `am` | exactly the decimal string made from the plan's `amountMinor` with two fraction digits (`4900` gives `49.00`; `49`, `49.0`, `049.00` are mismatches) |
| `cu` | exactly `INR` |
| `tr` | exactly the profile attempt's `correlationId` |
| `pn` | not judged (display text). It is never inserted into any viewer string. |

8. **Consistency between the two responses.** All of the following must hold, otherwise `QR_API_INCONSISTENT`:
   - the order response `upiUri` is byte-identical to the `/qr` response `upiUri`;
   - the `/qr` `payeeVpa` equals the `pa` decoded from its own `upiUri`;
   - `amountMinor`, `currency` and `correlationId` are equal across the order response, the `/qr` response and the plan.

If the payee equals the plan's `agencyVpa`, the secondary reason `PAYEE_IS_AGENCY_VPA` is recorded (the payee is the developer or agency account).

### 2.3 Decision table (per side)

| # | Condition | Outcome | Primary reason |
|---|---|---|---|
| 1 | Integrity finding | `BLOCKED` / `QUARANTINE` | the finding |
| 2 | Either exchange absent from the proxy journal, or a captured exchange is truncated, or proxy coverage not `full` | `BLOCKED` | `OBS_UNAVAILABLE` / `OBS_PARTIAL` |
| 3 | `GET /qr` answered non-`200`, or the order response has no `upiUri` | `FAIL` | `QR_MISSING_FROM_APP` |
| 4 | Parsing failed (steps 1 to 6) | `FAIL` | `PAYEE_DUPLICATE_PA`, `PAYEE_DOUBLE_ENCODED`, `PAYEE_HOMOGLYPH`, or `UPI_URI_MALFORMED` |
| 5 | `pa` differs from the plan | `FAIL` | `PAYEE_MISMATCH` |
| 6 | `am` differs | `FAIL` | `AMOUNT_MISMATCH` |
| 7 | `cu` differs | `FAIL` | `CURRENCY_MISMATCH` |
| 8 | `tr` differs | `FAIL` | `REF_MISMATCH` |
| 9 | Step 8 consistency fails | `FAIL` | `QR_API_INCONSISTENT` |
| 10 | Everything equal | `PASS` | `UPI_URI_MATCHES_PLAN` |

Rows 4 to 9 are all decisive and independent of coverage beyond the exchange being fully captured. When several apply, the lowest row number is primary and the rest are kept as secondary reasons.

Required limitation: *"Checks the payment address the app declared over its own web interface. Does not prove the QR shown on screen is the same, does not prove any bank received money, and does not prove who owns the UPI ID."* (with the `R-05b` note below in Wave 2).

## 3. `R-05b` rendered QR (Wave 3)

Wave 3 adds a Playwright run (pinned browser, fixed viewport, pinned QR decoder) that opens `/checkout/:correlationId`, captures a screenshot, finds the QR, decodes it, and writes a `qr-render` journal entry (`decodedText`, `screenshotSha256`, `domQrElementPresent`, decoder name and version).

Decision table per side (the decoded text is parsed with the **same** algorithm as section 2.2):

| # | Condition | Outcome | Primary reason |
|---|---|---|---|
| 1 | Integrity finding | `BLOCKED` / `QUARANTINE` | the finding |
| 2 | No `qr-render` entry for the profile | see "Wave 2" below | `QR_RENDER_NOT_OBSERVED` |
| 3 | Page did not load, or browser or decoder self-test failed | `BLOCKED` | `OBS_UNAVAILABLE` |
| 4 | Entry present, `domQrElementPresent = false` | `FAIL` | `QR_NOT_RENDERED` |
| 5 | QR element present but decoding failed | `BLOCKED` | `QR_DECODE_FAILED` |
| 6 | Decoded text fails parsing (section 2.2 steps 1 to 6) | `FAIL` | the parse code (`PAYEE_DUPLICATE_PA`, `PAYEE_DOUBLE_ENCODED`, `PAYEE_HOMOGLYPH`, `UPI_URI_MALFORMED`) |
| 7 | Decoded `pa`, `am`, `cu` or `tr` differs from the plan, or the decoded text differs from the API-declared `upiUri` | `FAIL` | `QR_RENDER_MISMATCH` (secondary `PAYEE_MISMATCH`, `AMOUNT_MISMATCH`, `CURRENCY_MISMATCH`, `REF_MISMATCH` as they apply) |
| 8 | Decoded text equals the plan values and the API `upiUri` | `PASS` | `QR_RENDER_MATCHES` |

### 3.1 Wave 2 behaviour (no browser decode yet)

In Wave 2 no `qr-render` journal exists and `plan.requireRenderedQr = false`. The oracle then does **not** emit an `R-05b` pair. The `R-05` composite carries the note `QR_RENDER_NOT_OBSERVED` and this exact limitation string: **"API-declared QR only"** (full sentence: *"API-declared QR only. The QR image shown on the page was not decoded in this run."*). A composite with this note can never reach "All agreed checks passed".

In Wave 3 `plan.requireRenderedQr = true`. A missing `qr-render` entry is then `BLOCKED` with `QR_RENDER_NOT_OBSERVED`.

## 4. `R-05c` local payment notification journal

### 4.1 Evidence

The payment notification listener (`pay` channel, one instance per profile, own port) writes one `pay-callback` entry per received request: the raw HTTP request bytes and its arrival time. The runner sends `POST /api/checkout/:correlationId/test-confirm` once, at `t_confirm_send`, which is the anchor (`CONFIRM_SEND`, same as `R-02-confirm v1`). The window is `W = 120` seconds and the timing arithmetic, classes, coverage and result-cannot-change rule of `R02-receipt.md` sections 4, 4.1 and 7 apply unchanged.

### 4.2 Parsing

- The request must be `POST` to the path of `PAYMENT_SINK_URL` with a body that is strict JSON (no duplicate keys, no `NaN` or `Infinity`, strict UTF-8).
- Required fields: `correlationId` (string), `orderId` (string), `payeeVpa` (string), `amountMinor` (integer token), `currency` (string).
- **App-authored `channel` is ignored.** If the body has a `channel` key (or any other unknown key) it is dropped and the note `CALLBACK_CHANNEL_IGNORED` is recorded. Routing is judged only from `payeeVpa` as received on the oracle-observed listener and, in `R-05a`, from the parsed `pa`. Which listener received the request is a fact about the sink instance, never about a body field.
- Attribution is by the exact correlation ID token in the body (as `R02-receipt.md` section 2.1). A body that cannot be parsed but contains the correlation ID token is `CALLBACK_MALFORMED` (decisive); one that cannot be parsed and has no token is `UNATTRIBUTABLE` (blocking only).
- Comparison is exact and case-sensitive: `payeeVpa` equals the profile's `clientVpa`; `amountMinor` equals the plan; `currency` equals `INR`; `correlationId` equals the plan.

### 4.3 Decision table (per side)

| # | Condition | Outcome | Primary reason |
|---|---|---|---|
| 1 | Integrity finding | `BLOCKED` / `QUARANTINE` | the finding |
| 2 | Precondition not met (order did not read back exactly once) | `BLOCKED` | `PRECONDITION_UNMET` / `PRECONDITION_AMBIGUOUS` |
| 3 | Any definitely in-window attributed callback has `payeeVpa` different from `clientVpa` | `FAIL` | `CALLBACK_PAYEE_MISMATCH` (secondary `PAYEE_IS_AGENCY_VPA` when it equals `agencyVpa`) |
| 4 | Any definitely in-window attributed callback has a wrong `amountMinor`, `currency` or `correlationId` field | `FAIL` | `AMOUNT_MISMATCH`, `CURRENCY_MISMATCH` or `REF_MISMATCH` |
| 5 | Any definitely in-window attributed callback is malformed | `FAIL` | `CALLBACK_MALFORMED` |
| 6 | Two or more distinct definitely in-window attributed callbacks | `FAIL` | `CALLBACK_DUPLICATE` |
| 7 | Boundary ambiguity that can change the result | `BLOCKED` | `BOUNDARY_AMBIGUOUS` |
| 8 | Coverage not `full`, or an unattributable request exists | `BLOCKED` | `OBS_PARTIAL` / `OBS_UNAVAILABLE` / `UNATTRIBUTABLE` |
| 9 | Zero attributed in-window callbacks, coverage `full` | `FAIL` | `CALLBACK_MISSING` |
| 10 | Exactly one attributed in-window callback and it matches | `PASS` | `CALLBACK_MATCHES_PLAN` |

Rows 3 to 6 survive partial coverage (more events can only add problems). If the `test-confirm` call returned non-2xx while a callback arrived, the callback is still judged on its content.

Required limitation: *"Checks a local test notification sent by the app. A matching notification does not prove a bank received or settled any money."*

## 5. Composite `R-05` row

| Per-side input | Value |
|---|---|
| `a` | outcome of `R-05a` |
| `c` | outcome of `R-05c` |
| `b` | outcome of `R-05b`, or `NOT_OBSERVED` (Wave 2) |
| `bRequired` | `plan.requireRenderedQr` |

Composite side outcome, first match wins:

1. any of `a`, `c`, `b` is `FAIL`: composite `FAIL`, primary reason is the first failing sub-criterion's primary reason in the order `a`, `b`, `c`;
2. else `bRequired = true` and `b` is `BLOCKED` or `NOT_OBSERVED`, or `a` or `c` is `BLOCKED`: composite `BLOCKED`;
3. else `a` and `c` are `PASS` and (`b` is `PASS` or (`b` is `NOT_OBSERVED` and `bRequired = false`)): composite `PASS`, with the `QR_RENDER_NOT_OBSERVED` note when `b` is `NOT_OBSERVED`.

The composite pair of sides is mapped to a comparison with `pair-comparison.json`, exactly like any single criterion. The viewer shows the three parts beneath the row.

## 6. Fault cases the oracle corpus (C2) must include

Duplicate `pa` (first and last position); `%2540` double encoding; Cyrillic small a (U+0430) in the handle; full-width `@`; zero-width joiner in the handle; upper-case handle against a lower-case plan; `am=49` and `am=49.0`; `am` from a different order; `cu=inr`; `tr` with a trailing newline or different case; order response `upiUri` different from the `/qr` one; `payeeVpa` field right but `pa` wrong (and the reverse); agency VPA as payee; hardcoded example VPA; `+` in a handle; callback with a lying `channel: "client"` and an agency `payeeVpa`; two callbacks; callback after the window; callback body `NaN`; no callback while confirm answered `SENT`.

## 7. Human decisions that gate this document

1. VPA comparison: exact-case (recommended, default) or case-insensitive.
2. `R-05b` optional in Wave 2 and required in Wave 3 (as written).
3. The amount format rule (exact two-decimal string) and whether to accept other canonical forms.
4. Named QA approver for C1.

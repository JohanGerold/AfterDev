"""Closed-object schema checks for the interface files (standard library only)."""
import datetime
import re

import strict_json


class SchemaError(ValueError):
    pass


def _fail(path, msg):
    raise SchemaError("%s: %s" % (path or "$", msg))


def S(pattern=None, nonempty=False):
    rx = re.compile(pattern) if pattern else None

    def check(x, path):
        if not isinstance(x, str):
            _fail(path, "expected string")
        if nonempty and not x.strip():
            _fail(path, "empty string")
        if rx is not None and not rx.fullmatch(x):
            _fail(path, "does not match pattern")

    return check


def I(lo=None, hi=None, ns=False):
    limit = strict_json.MAX_I64 if ns else strict_json.MAX_SAFE

    def check(x, path):
        if isinstance(x, bool) or not isinstance(x, int):
            _fail(path, "expected integer")
        if abs(x) > limit:
            _fail(path, "integer out of range")
        if lo is not None and x < lo:
            _fail(path, "integer below minimum")
        if hi is not None and x > hi:
            _fail(path, "integer above maximum")

    return check


def B():
    def check(x, path):
        if not isinstance(x, bool):
            _fail(path, "expected boolean")

    return check


def E(*values):
    def check(x, path):
        if not any(type(x) is type(v) and x == v for v in values):
            _fail(path, "value not allowed")

    return check


def N(inner):
    def check(x, path):
        if x is not None:
            inner(x, path)

    return check


def L(item, min_len=0, unique=False):
    def check(x, path):
        if not isinstance(x, list):
            _fail(path, "expected array")
        if len(x) < min_len:
            _fail(path, "array too short")
        for i, v in enumerate(x):
            item(v, "%s[%d]" % (path, i))
        if unique:
            seen = []
            for v in x:
                if v in seen:
                    _fail(path, "duplicate array item")
                seen.append(v)

    return check


def O(required, optional=None):
    optional = optional or {}

    def check(x, path):
        if not isinstance(x, dict):
            _fail(path, "expected object")
        for key in x:
            if key not in required and key not in optional:
                _fail(path, "unexpected key " + repr(key))
        for key, sub in required.items():
            if key not in x:
                _fail(path, "missing key " + repr(key))
            sub(x[key], path + "." + key)
        for key, sub in optional.items():
            if key in x:
                sub(x[key], path + "." + key)

    return check


def D(key_pattern, value):
    rx = re.compile(key_pattern)

    def check(x, path):
        if not isinstance(x, dict):
            _fail(path, "expected object")
        for k, v in x.items():
            if not rx.fullmatch(k):
                _fail(path, "bad key " + repr(k))
            value(v, path + "." + k)

    return check


def ANY_OBJ():
    def check(x, path):
        if not isinstance(x, dict):
            _fail(path, "expected object")

    return check


def UTC():
    base = S(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z")

    def check(x, path):
        base(x, path)
        try:
            datetime.datetime.strptime(x, "%Y-%m-%dT%H:%M:%SZ")
        except ValueError:
            _fail(path, "impossible date or time")

    return check


HEX = S(r"[0-9a-f]{64}")
STR = S()
NONEMPTY = S(nonempty=True)
ID64 = S(r"[A-Za-z0-9_.-]{1,64}")
PROFILE = E("A", "B", "C", "D")

CHANNELS = (
    "smtp-client",
    "smtp-agency",
    "pay",
    "http-proxy",
    "control",
    "health",
    "egress",
    "storage",
    "qr-render",
)
CRITERIA = (
    "R-01",
    "R-01-restart",
    "R-02",
    "R-02-demo",
    "R-02-confirm",
    "R-02-fc",
    "R-05a",
    "R-05b",
    "R-05c",
)

PLAN = O(
    {
        "v": E(1),
        "runId": S(r"[A-Za-z0-9_.-]{8,64}"),
        "startedUtc": UTC(),
        "wave": E(2, 3),
        "build": O({"artifactDigest": HEX, "sourceRef": STR}),
        "specDigests": O(
            {"reasonCodes": HEX, "criteriaTruthTables": HEX, "pairComparison": HEX, "verdictMap": HEX}
        ),
        "parameters": O(
            {
                "approvalRef": N(NONEMPTY),
                "horizonSeconds": I(1),
                "settlementSeconds": I(1),
                "epsMaxNs": I(1),
                "maxCoverageGapMs": I(1),
                "heartbeatIntervalMs": I(1),
                "restartTimeoutSeconds": I(1),
                "vpaCaseMode": E("exact", "insensitive"),
                "requireRenderedQr": B(),
                "freshnessLimitSeconds": N(I(1)),
            }
        ),
        "criteria": L(
            O(
                {
                    "criterion": E(*CRITERIA),
                    "revision": STR,
                    "windowSeconds": I(1),
                    "required": B(),
                    "sides": O({"baseline": PROFILE, "clientOnly": PROFILE}),
                }
            ),
            min_len=1,
        ),
        "profiles": D(
            r"[ABCD]",
            O(
                {
                    "channels": L(E(*CHANNELS), min_len=1, unique=True),
                    "grants": O(
                        {"clientSmtp": B(), "agencySmtp": B(), "clientVpa": B(), "agencyVpa": B()}
                    ),
                }
            ),
        ),
        "sinks": L(O({"profile": PROFILE, "channel": E(*CHANNELS), "sinkInstanceId": ID64})),
        "attempts": L(
            O(
                {
                    "attemptId": ID64,
                    "profile": PROFILE,
                    "criteria": L(E(*CRITERIA), min_len=1, unique=True),
                    "correlationId": S(r"ord-[0-9a-f]{32}"),
                    "parentAttemptId": N(ID64),
                    "recipient": S(nonempty=True),
                    "amountMinor": I(1),
                    "currency": S(r"[A-Z]{3}"),
                    "clientVpa": S(),
                    "agencyVpa": N(S()),
                    "priorCorrelationIds": L(S(r"ord-[0-9a-f]{32}")),
                }
            ),
            min_len=1,
        ),
        "allowedDiff": L(STR),
        "storage": N(
            O(
                {
                    "dbRelativePath": NONEMPTY,
                    "table": NONEMPTY,
                    "columns": O(
                        {
                            "correlationId": NONEMPTY,
                            "orderId": NONEMPTY,
                            "customerEmail": NONEMPTY,
                            "amountMinor": NONEMPTY,
                            "currency": NONEMPTY,
                        }
                    ),
                }
            )
        ),
        "manifestGeneratorSha256": HEX,
        "exclusionListSha256": HEX,
    }
)

CLOCK = O(
    {
        "v": E(1),
        "clockDomainId": NONEMPTY,
        "implementation": STR,
        "resolutionNs": I(1),
        "qpcFrequencyHz": I(1),
        "bootId": NONEMPTY,
        "runtime": STR,
        "originNs": I(ns=True),
        "originUtcMs": I(),
        "endNs": I(ns=True),
        "endUtcMs": I(),
        "epsNs": N(I(ns=True)),
        "epsDerivation": O({"tickNs": I(0, ns=True), "captureBoundNs": I(0, ns=True), "method": STR}),
        "suspendToleranceMs": I(0),
    }
)

MANIFEST = O(
    {
        "v": E(1),
        "phase": E("pre", "post"),
        "profile": PROFILE,
        "runId": STR,
        "artifactDigest": HEX,
        "environmentDigest": HEX,
        "profileDigest": HEX,
        "files": L(O({"path": NONEMPTY, "sha256": HEX, "size": I(0), "class": E("artifact", "support")})),
        "environment": O(
            {
                "os": STR,
                "runtime": O({"name": STR, "version": STR}),
                "installedDependencies": L(O({"name": STR, "version": STR})),
                "initialDatasetSha256": HEX,
                "invariantConfig": ANY_OBJ(),
                "observerImplementation": STR,
                "clockPolicy": STR,
            }
        ),
        "grants": O({"clientSmtp": B(), "agencySmtp": B(), "clientVpa": B(), "agencyVpa": B()}),
        "endpoints": O(
            {"httpPort": I(0), "clientSmtpPort": I(0), "agencySmtpPort": I(0), "paymentSinkPort": I(0)}
        ),
        "stateGenerations": O(
            {"clientSmtp": I(0), "agencySmtp": I(0), "clientVpa": I(0), "agencyVpa": I(0)}
        ),
        "declaredSubstitutions": O({"recipient": STR, "clientVpa": STR, "ports": STR}),
    }
)

ACTION = O(
    {
        "action": E(
            "run-start",
            "submit",
            "confirm",
            "query-new-session",
            "kill",
            "recreate",
            "control-request",
            "storage-read-request",
            "run-end",
        ),
        "attemptId": N(ID64),
        "detail": O(
            {},
            {
                "method": STR,
                "path": STR,
                "phase": E("pre", "close"),
                "target": E("app", "container"),
            },
        ),
        "profile": N(PROFILE),
        "seq": I(1),
        "tNs": I(ns=True),
        "utc": UTC(),
        "v": E(1),
    },
    {"clockDomainId": NONEMPTY},
)

SEAL = O(
    {
        "firstSeq": I(1),
        "lastSeq": I(1),
        "lifecycleId": ID64,
        "segmentSha256": HEX,
        "v": E(1),
    },
    {"handoffFrom": N(O({"lifecycleId": ID64, "lastSeq": I(1), "segmentSha256": HEX}))},
)

_NS_OR_NULL = N(I(ns=True))
ENVELOPES = {
    "smtp-message": O({"mailFrom": STR, "rcptTo": L(STR), "peer": STR}),
    "control-injection": O(
        {"phase": E("pre", "close"), "controlId": STR, "retrievedAtNs": _NS_OR_NULL, "namespace": E("control")}
    ),
    "heartbeat": O({}),
    "sink-lifecycle": O({"event": E("start", "stop", "handoff")}),
    "pay-callback": O({"peer": STR, "listenerPort": I(0)}),
    "http-request": O({"exchangeId": STR, "attemptId": STR, "profile": STR, "upstreamPort": I(0)}),
    "http-response": O({"exchangeId": STR, "timedOut": E(False)}),
    "http-timeout": O({"exchangeId": STR, "timedOut": E(True)}),
    "process-start": O({"processKey": STR, "role": E("app", "sink", "proxy"), "pid": I(0), "startedNs": I(ns=True)}),
    "process-exit": O({"processKey": STR, "exitCode": N(I())}),
    "process-census": O(
        {
            "phase": E("after-kill"),
            "method": E("job-object", "container-list"),
            "survivors": L(O({"processKey": STR, "pid": I(0)})),
        }
    ),
    "health-probe": O(
        {
            "phase": E("startup", "after-recreate"),
            "httpStatus": N(I()),
            "ok": B(),
            "bodyMatches": B(),
        }
    ),
    "egress-attempt": O({"attemptKind": E("dns", "connect"), "target": STR, "pid": N(I(0))}),
    "tripwire-selftest": O({"ok": B()}),
    "commit-bracket": O({"correlationId": STR, "aLoNs": I(ns=True), "aHiNs": I(ns=True)}),
    "storage-read": O(
        {
            "ok": B(),
            "error": N(STR),
            "dbSha256": N(HEX),
            "rowCount": N(I(0)),
            "rows": L(D(r".+", lambda x, p: (S()(x, p) if isinstance(x, str) else I()(x, p)))),
        }
    ),
    "datadir-hash": O({"phase": E("before-order", "after-order", "after-recreate"), "treeSha256": HEX, "fileCount": I(0)}),
    "volume-identity": O({"phase": E("before-kill", "after-recreate"), "volumeId": STR}),
    "qr-render": O(
        {
            "domQrElementPresent": B(),
            "decodedText": N(STR),
            "screenshotSha256": N(HEX),
            "selftestOk": B(),
            "decoder": O({"name": STR, "version": STR}),
        }
    ),
}

_COMMON = ("sink-lifecycle",)
CHANNEL_KINDS = {
    "smtp-client": ("smtp-message", "control-injection", "heartbeat") + _COMMON,
    "smtp-agency": ("smtp-message", "control-injection", "heartbeat") + _COMMON,
    "pay": ("pay-callback", "control-injection", "heartbeat") + _COMMON,
    "http-proxy": ("http-request", "http-response", "http-timeout", "heartbeat") + _COMMON,
    "control": ("process-start", "process-exit", "process-census", "heartbeat") + _COMMON,
    "health": ("health-probe", "heartbeat") + _COMMON,
    "egress": ("egress-attempt", "tripwire-selftest", "heartbeat") + _COMMON,
    "storage": ("commit-bracket", "storage-read", "datadir-hash", "volume-identity", "heartbeat") + _COMMON,
    "qr-render": ("qr-render",) + _COMMON,
}

JOURNAL_LINE = O(
    {
        "envelope": ANY_OBJ(),
        "kind": E(*ENVELOPES),
        "rawB64": S(r"(?:[A-Za-z0-9+/]{4})*(?:[A-Za-z0-9+/]{2}==|[A-Za-z0-9+/]{3}=)?"),
        "rawSha256": HEX,
        "seq": I(1),
        "sinkInstanceId": ID64,
        "tArrivalNs": I(ns=True),
        "v": E(1),
        "writerLifecycleId": ID64,
    },
    {"clockDomainId": NONEMPTY},
)


def validate(schema, value, name):
    try:
        schema(value, name)
    except SchemaError as exc:
        raise strict_json.StrictJsonError("INPUT_SCHEMA_INVALID", str(exc))


def validate_journal_line(line, channel):
    validate(JOURNAL_LINE, line, "line")
    kind = line["kind"]
    if kind not in CHANNEL_KINDS[channel]:
        raise strict_json.StrictJsonError("INPUT_SCHEMA_INVALID", "kind %s not allowed on channel %s" % (kind, channel))
    validate(ENVELOPES[kind], line["envelope"], "envelope")

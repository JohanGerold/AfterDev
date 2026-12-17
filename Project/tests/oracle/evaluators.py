"""Per-criterion evaluators for the independent oracle (standard library only).

Every function takes the loaded ``Run`` and returns a ``Side``.  Nothing here
reads a runner summary: it works from raw journal bytes, ``plan.json`` and the
spec files only.
"""
import re

import http_parser
import smtp_parser
import strict_json
import timing
import upi_parser

NS = timing.NS_PER_S
RECEIPT_CRITERIA = ("R-02", "R-02-demo", "R-02-confirm")
TIMED = ("R-02", "R-02-demo", "R-02-confirm", "R-02-fc", "R-05c")


class Side:
    def __init__(self, profile, att):
        self.profile = profile
        self.att = att
        self.outcome = None
        self.primary = None
        self.secondary = set()
        self.notes = set()
        self.coverage = "full"
        self.counts = {}
        self.anchor = None
        self.evidence = []  # journal entries (enriched dicts)
        self.observer_healthy = True
        self.quarantine = []  # evidence quarantine codes
        self.comparison = []  # comparison quarantine codes (outcome stays genuine)
        self.extra = {}
        self.limitations = set()  # side-derived pair limitations (for example QR decoder provenance)

    def set(self, outcome, primary, secondary=(), healthy=None):
        self.outcome = outcome
        self.primary = primary
        self.secondary = set(secondary) - {primary}
        if healthy is not None:
            self.observer_healthy = healthy
        return self


# ---------------------------------------------------------------- helpers ---
def journal(run, profile, channel):
    return run.journals.get((profile, channel))


def entries(run, profile, channel, kind=None):
    j = journal(run, profile, channel)
    if j is None:
        return []
    return [e for e in j.entries if kind is None or e["kind"] == kind]


def action(run, att, name, nth=0):
    found = [a for a in run.actions_by_attempt.get(att["attemptId"], []) if a["action"] == name]
    return found[nth] if len(found) > nth else None


def receipt_channels(run, profile):
    chans = run.plan["profiles"][profile]["channels"]
    return [c for c in ("smtp-client", "smtp-agency") if c in chans]


def collect_integrity(run, profile, channels, cover_channels, timed, att):
    out = {"quarantine": set(), "blocking": set(), "coverage": set(), "comparison": set(), "receipt_finding": False}
    for ch in channels:
        j = journal(run, profile, ch)
        if j is None:
            continue
        for f in j.findings:
            if f["kind"] == "quarantine":
                out["quarantine"].add(f["code"])
            elif f["kind"] == "blocking":
                out["blocking"].add(f["code"])
            elif ch in cover_channels:
                out["coverage"].add(f["code"])
            else:
                out["blocking"].add(f["code"])
            if ch in cover_channels:
                out["receipt_finding"] = True
    for f in run.findings:
        if f.get("timedOnly") and not timed:
            continue
        if f["kind"] == "blocking":
            out["blocking"].add(f["code"])
        elif f["kind"] == "comparison" and profile in f["profiles"]:
            out["comparison"].add(f["code"])
    if att["attemptId"] in run.retry_attempts:
        out["quarantine"].add("RETRY_IN_ATTEMPT")
    return out


def fallback_evidence(run, profile, channels):
    for ch in channels:
        j = journal(run, profile, ch)
        if j is not None and j.entries:
            return [j.entries[0]]
    for (p, ch), j in sorted(run.journals.items()):
        if p == profile and j.entries:
            return [j.entries[0]]
    return []


def start_side(run, criterion, profile, att, channels, cover_channels, timed):
    side = Side(profile, att)
    integ = collect_integrity(run, profile, channels, cover_channels, timed, att)
    side.integrity = integ
    side.observer_healthy = not integ["receipt_finding"] and not integ["blocking"] and not integ["quarantine"]
    side.comparison = sorted(integ["comparison"])
    if integ["quarantine"]:
        side.quarantine = sorted(integ["quarantine"])
        side.outcome = "QUARANTINE"
        side.primary = side.quarantine[0]
        side.secondary = set(side.quarantine[1:])
        return side, True
    if integ["blocking"]:
        codes = sorted(integ["blocking"])
        side.set("BLOCKED", codes[0], codes[1:], healthy=False)
        side.coverage = "partial"
        side.evidence = fallback_evidence(run, profile, channels)
        return side, True
    return side, False


# --------------------------------------------------------------- exchanges ---
class Exchange:
    def __init__(self, req_entry, req):
        self.req_entry = req_entry
        self.req = req
        self.resp_entry = None
        self.resp = None
        self.timeout_entry = None

    @property
    def entries(self):
        return [e for e in (self.req_entry, self.resp_entry, self.timeout_entry) if e is not None]

    @property
    def response_class(self):
        if self.resp_entry is not None and self.resp is not None and self.resp.ok:
            return "2xx" if 200 <= self.resp.status < 300 else "reject"
        return "timeout"


def exchanges(run, att):
    reqs = {}
    order = []
    for e in entries(run, att["profile"], "http-proxy"):
        env = e["envelope"]
        if e["kind"] == "http-request" and env["attemptId"] == att["attemptId"] and env["profile"] == att["profile"]:
            req = http_parser.parse_request(e["_raw"])
            if not req.ok:
                continue
            if env["exchangeId"] not in reqs:
                reqs[env["exchangeId"]] = Exchange(e, req)
                order.append(env["exchangeId"])
    for e in entries(run, att["profile"], "http-proxy"):
        env = e["envelope"]
        ex = reqs.get(env.get("exchangeId"))
        if ex is None:
            continue
        if e["kind"] == "http-response" and ex.resp_entry is None:
            ex.resp_entry = e
            ex.resp = http_parser.parse_response(e["_raw"])
        elif e["kind"] == "http-timeout" and ex.timeout_entry is None:
            ex.timeout_entry = e
    return [reqs[k] for k in order]


def find_exchange(exs, method, target=None, path=None, query_contains=None):
    for ex in exs:
        r = ex.req
        if r.method != method:
            continue
        if target is not None and r.target != target:
            continue
        if path is not None and r.path != path:
            continue
        if query_contains is not None and query_contains not in r.query:
            continue
        return ex
    return None


def json_body(msg):
    try:
        value = strict_json.loads_bytes(msg.body, app_mode=True)
    except strict_json.StrictJsonError:
        return None
    return value if isinstance(value, dict) else None


def order_id_of(exs):
    ex = find_exchange(exs, "POST", target="/api/orders")
    if ex is None or ex.resp is None or not ex.resp.ok:
        return None
    body = json_body(ex.resp)
    if body and isinstance(body.get("orderId"), str) and body["orderId"]:
        return body["orderId"]
    return None


# ---------------------------------------------------------------- coverage ---
def channel_coverage(run, j, action_ns, lo, hi, w_ns, h_ns):
    """Return (level, horizon_ok, reason codes) for one sink journal."""
    if j is None or not j.entries:
        return "none", False, ["OBS_UNAVAILABLE"]
    eps = run.eps
    gap = run.plan["parameters"]["maxCoverageGapMs"] * 1_000_000
    ents = j.entries
    pre = [
        e
        for e in ents
        if e["kind"] == "control-injection"
        and e["envelope"]["phase"] == "pre"
        and e["envelope"]["retrievedAtNs"] is not None
        and e["envelope"]["retrievedAtNs"] <= action_ns
        and e["tArrivalNs"] <= action_ns
    ]
    if not pre:
        return "none", False, ["POSITIVE_CONTROL_MISSING"]
    reasons = []
    low = lo - eps
    right = hi + w_ns + eps
    right_h = hi + h_ns + eps
    close = [
        e
        for e in ents
        if e["kind"] == "control-injection"
        and e["envelope"]["phase"] == "close"
        and e["envelope"]["retrievedAtNs"] is not None
        and e["tArrivalNs"] >= right
    ]
    if not close:
        reasons.append("CLOSING_CONTROL_MISSING")
    times = sorted(e["tArrivalNs"] for e in ents)

    def continuous(until):
        starts = [t for t in times if t <= low]
        if not starts:
            return False
        cur = starts[-1]
        for t in times:
            if t <= cur:
                continue
            if cur >= until:
                break
            if t - cur > gap:
                return False
            cur = t
        return cur >= until

    if not continuous(right):
        reasons.append("COVERAGE_GAP_EXCEEDED")
    if not j.last_sealed:
        reasons.append("SEAL_MISSING")
    horizon_ok = (not reasons) and continuous(right_h)
    return ("full" if not reasons else "partial"), horizon_ok, reasons


def side_coverage(run, side, channels, action_ns, lo, hi, w_ns, h_ns):
    level = "full"
    horizon = True
    reasons = set()
    for ch in channels:
        lv, hz, rs = channel_coverage(run, journal(run, side.profile, ch), action_ns, lo, hi, w_ns, h_ns)
        horizon = horizon and hz
        reasons.update(rs)
        if lv == "none":
            level = "none"
        elif lv == "partial" and level != "none":
            level = "partial"
    if not channels:
        level, horizon = "none", False
        reasons.add("OBS_UNAVAILABLE")
    return level, horizon, sorted(reasons)


def control_entries(run, profile, channels):
    out = []
    for ch in channels:
        out.extend(e for e in entries(run, profile, ch, "control-injection"))
    return out


# ------------------------------------------------------------ preconditions ---
def storage_rows(run, att, entry):
    """Rows for this attempt's correlation ID from a storage-read entry, or None."""
    storage = run.plan["storage"]
    if storage is None or entry is None:
        return None
    env = entry["envelope"]
    if not env["ok"] or env["error"] is not None or env["rowCount"] is None or env["dbSha256"] is None:
        return None
    if env["rowCount"] != len(env["rows"]):
        return None
    col = storage["columns"]
    for r in env["rows"]:
        if not all(c in r for c in col.values()):
            return None
    return [r for r in env["rows"] if r[col["correlationId"]] == att["correlationId"]]


def next_submit_ns(run, att, after_ns):
    best = None
    for other in run.plan["attempts"]:
        if other["profile"] != att["profile"] or other["attemptId"] == att["attemptId"]:
            continue
        s = action(run, other, "submit")
        if s is not None and s["tNs"] > after_ns and (best is None or s["tNs"] < best):
            best = s["tNs"]
    return best


def read_after_settlement(run, att):
    submit = action(run, att, "submit")
    if submit is None:
        return None
    start = submit["tNs"] + run.plan["parameters"]["settlementSeconds"] * NS
    stop = next_submit_ns(run, att, submit["tNs"])
    for e in entries(run, att["profile"], "storage", "storage-read"):
        if e["tArrivalNs"] >= start and (stop is None or e["tArrivalNs"] < stop):
            return e
    return None


def commit_anchor(run, att):
    for e in entries(run, att["profile"], "storage", "commit-bracket"):
        env = e["envelope"]
        if env["correlationId"] == att["correlationId"] and env["aLoNs"] <= env["aHiNs"]:
            return env["aLoNs"], env["aHiNs"], e
    return None


def precondition_commit(run, att, exs):
    """Settlement table for R-02 / R-02-demo.  Returns (status, primary, secondary, evidence)."""
    submit = action(run, att, "submit")
    ex = find_exchange(exs, "POST", target="/api/orders")
    if submit is None or ex is None:
        return "UNMET", "PRECONDITION_UNMET", [], []
    cls = ex.response_class
    read = read_after_settlement(run, att)
    rows = storage_rows(run, att, read)
    nrows = None if rows is None else len(rows)
    anchor = commit_anchor(run, att)
    ev = ex.entries + ([read] if read is not None else []) + ([anchor[2]] if anchor else [])
    if nrows is not None and nrows >= 2:
        return "AMBIGUOUS", "PRECONDITION_AMBIGUOUS", [], ev
    if cls == "reject":
        if nrows is not None and nrows >= 1:
            return "CONTRADICTORY", "CONTRADICTORY_EVIDENCE", [], ev
        return "UNMET", "PRECONDITION_UNMET", ["ORDER_REJECTED"], ev
    if nrows == 0:
        if cls == "timeout":
            return "UNMET", "PRECONDITION_UNMET", ["ACCEPTANCE_UNKNOWN"], ev
        if anchor is None:
            return "ACCEPTANCE_TIME_UNKNOWN", "ACCEPTANCE_TIME_UNKNOWN", [], ev
        return "OK", None, [], ev
    if nrows is None and cls != "2xx":
        return "UNMET", "PRECONDITION_UNMET", ["OBS_UNAVAILABLE"], ev
    if anchor is None:
        return "ACCEPTANCE_TIME_UNKNOWN", "ACCEPTANCE_TIME_UNKNOWN", [], ev
    return "OK", None, [], ev


def precondition_confirm(run, att, exs):
    """Order must exist exactly once before test-confirm is sent."""
    confirm = action(run, att, "confirm")
    ex = find_exchange(exs, "POST", target="/api/orders")
    if confirm is None or ex is None or ex.response_class != "2xx":
        return "UNMET", "PRECONDITION_UNMET", [], (ex.entries if ex else [])
    body = json_body(ex.resp)
    if body is not None and "status" in body and body["status"] != "PENDING_PAYMENT":
        return "UNMET", "PRECONDITION_UNMET", [], ex.entries
    ev = list(ex.entries)
    reads = [
        e
        for e in entries(run, att["profile"], "storage", "storage-read")
        if e["tArrivalNs"] <= confirm["tNs"]
        and (action(run, att, "submit") is None or e["tArrivalNs"] >= action(run, att, "submit")["tNs"])
    ]
    if run.plan["storage"] is None:
        return "OK", None, [], ev
    if not reads:
        return "UNMET", "PRECONDITION_UNMET", ["OBS_UNAVAILABLE"], ev
    read = reads[-1]
    rows = storage_rows(run, att, read)
    ev.append(read)
    if rows is None:
        return "UNMET", "PRECONDITION_UNMET", ["OBS_UNAVAILABLE"], ev
    if len(rows) == 0:
        return "UNMET", "PRECONDITION_UNMET", [], ev
    if len(rows) >= 2:
        return "AMBIGUOUS", "PRECONDITION_AMBIGUOUS", [], ev
    return "OK", None, [], ev


# ------------------------------------------------------------ R-01 ---------
def _field_match(row, col, att, order_id):
    if row[col["correlationId"]] != att["correlationId"]:
        return False
    if row[col["customerEmail"]] != att["recipient"]:
        return False
    amt = row[col["amountMinor"]]
    if not (amt == att["amountMinor"] if isinstance(amt, int) and not isinstance(amt, bool) else amt == str(att["amountMinor"])):
        return False
    if row[col["currency"]] != att["currency"]:
        return False
    oid = row[col["orderId"]]
    if order_id is not None:
        return str(oid) == order_id and oid != ""
    return oid not in ("", None)


def eval_r01(run, profile):
    att = run.attempt_for[("R-01", profile)]
    side, done = start_side(run, "R-01", profile, att, ["storage", "http-proxy"], ["storage"], False)
    if done:
        return side
    exs = exchanges(run, att)
    ex = find_exchange(exs, "POST", target="/api/orders")
    submit = action(run, att, "submit")
    side.evidence = ex.entries if ex else []
    if ex is None or submit is None:
        side.set("BLOCKED", "OBS_UNAVAILABLE", ["PRECONDITION_UNMET"], healthy=False)
        side.coverage = "none"
        side.evidence = side.evidence or fallback_evidence(run, profile, ["http-proxy", "storage"])
        return side
    cls = ex.response_class
    storage = run.plan["storage"]
    read = read_after_settlement(run, att)
    if read is not None:
        side.evidence = side.evidence + [read]
    reader_code = None
    rows = None
    if storage is None:
        reader_code = "DB_SCHEMA_UNDECLARED"
    elif read is None:
        reader_code = "OBS_UNAVAILABLE"
    elif not read["envelope"]["ok"] or read["envelope"]["error"] is not None:
        reader_code = "DB_COPY_UNREADABLE"
    else:
        rows = storage_rows(run, att, read)
        if rows is None:
            reader_code = "OBS_UNAVAILABLE"
    if reader_code is not None:
        side.coverage = "none"
        side.set("BLOCKED", reader_code, [], healthy=False)
        side.evidence = side.evidence or fallback_evidence(run, profile, ["storage"])
        return side
    n = len(rows)
    side.counts = {"rows": n}
    if cls == "reject" and n >= 1:
        side.outcome = "QUARANTINE"
        side.primary = "CONTRADICTORY_EVIDENCE"
        side.quarantine = ["CONTRADICTORY_EVIDENCE"]
        return side
    if n >= 2:
        return side.set("FAIL", "DUPLICATE_ORDER")
    if cls == "timeout" and n == 0:
        return side.set("BLOCKED", "ACCEPTANCE_UNKNOWN")
    if cls == "reject" and n == 0:
        side.notes.add("ORDER_REJECTED")
        return side.set("BLOCKED", "PRECONDITION_UNMET", ["ORDER_REJECTED"])
    if cls == "2xx" and n == 0:
        return side.set("FAIL", "ACKED_NOT_PERSISTED")
    if not _field_match(rows[0], storage["columns"], att, order_id_of(exs)):
        return side.set("FAIL", "ROW_FIELD_MISMATCH")
    return side.set("PASS", "PERSISTED_EXACT_ONE")


# ------------------------------------------------------- R-01-restart --------
def eval_r01_restart(run, profile):
    att = run.attempt_for[("R-01-restart", profile)]
    chans = ["storage", "control", "health", "http-proxy"]
    side, done = start_side(run, "R-01-restart", profile, att, chans, [], False)
    if done:
        return side
    submit = action(run, att, "submit")
    kill = action(run, att, "kill")
    recreate = action(run, att, "recreate")
    query = action(run, att, "query-new-session")
    ev = []

    def blocked(code, secondary=()):
        side.set("BLOCKED", code, secondary, healthy=True)
        side.evidence = ev or fallback_evidence(run, profile, chans)
        return side

    # old process survivors
    census = None
    if kill is not None:
        for e in entries(run, profile, "control", "process-census"):
            if e["tArrivalNs"] >= kill["tNs"]:
                census = e
                break
    if census is not None:
        ev.append(census)
    if kill is None or recreate is None or census is None:
        return blocked("RESTART_NOT_PERFORMED")
    if census["envelope"]["survivors"]:
        return blocked("OLD_PROCESS_SURVIVED")
    # data dir hash and volume identity
    hashes = entries(run, profile, "storage", "datadir-hash")
    before = [e for e in hashes if e["envelope"]["phase"] == "before-order" and submit is not None and e["tArrivalNs"] <= submit["tNs"]]
    after = [e for e in hashes if e["envelope"]["phase"] == "after-order" and submit is not None and e["tArrivalNs"] >= submit["tNs"]]
    vols = entries(run, profile, "storage", "volume-identity")
    vb = [e for e in vols if e["envelope"]["phase"] == "before-kill" and e["tArrivalNs"] <= kill["tNs"]]
    va = [e for e in vols if e["envelope"]["phase"] == "after-recreate" and e["tArrivalNs"] >= kill["tNs"]]
    hash_delta = "unmeasured"
    if before and after:
        ev.extend([before[-1], after[0]])
        hash_delta = "changed" if before[-1]["envelope"]["treeSha256"] != after[0]["envelope"]["treeSha256"] else "unchanged"
    volume = "unmeasured"
    if vb and va:
        ev.extend([vb[-1], va[0]])
        volume = "same" if vb[-1]["envelope"]["volumeId"] == va[0]["envelope"]["volumeId"] else "different"
    if volume != "same":
        return blocked("DATA_DIR_IDENTITY_CHANGED")
    if hash_delta == "unmeasured":
        return blocked("DATA_DIR_HASH_UNMEASURED")
    # restart health
    timeout_ns = run.plan["parameters"]["restartTimeoutSeconds"] * NS
    healthy = None
    for e in entries(run, profile, "health", "health-probe"):
        env = e["envelope"]
        if (
            env["phase"] == "after-recreate"
            and e["tArrivalNs"] >= recreate["tNs"]
            and e["tArrivalNs"] <= recreate["tNs"] + timeout_ns
            and env["ok"]
            and env["bodyMatches"]
            and env["httpStatus"] == 200
        ):
            healthy = e
            break
    if healthy is None:
        return blocked("RESTART_HEALTH_TIMEOUT")
    ev.append(healthy)
    # new session query
    exs = exchanges(run, att)
    qex = None
    for ex in exs:
        r = ex.req
        if (
            r.method == "GET"
            and r.path == "/api/orders"
            and ("correlationId=" + att["correlationId"]) in r.query.split("&")
            and ex.req_entry["tArrivalNs"] >= recreate["tNs"]
        ):
            qex = ex
            break
    if qex is not None:
        ev.extend(qex.entries)
    if query is None or qex is None or qex.response_class != "2xx" or qex.resp is None or not qex.resp.complete:
        return blocked("OBS_UNAVAILABLE")
    if qex.req.header("cookie") is not None or (qex.req.header("connection") or "").lower() == "keep-alive-reuse":
        side.notes.add("NEW_SESSION_NOT_FRESH")
        return blocked("OBS_UNAVAILABLE")
    try:
        arr = strict_json.loads_bytes(qex.resp.body, app_mode=True)
    except strict_json.StrictJsonError:
        arr = None
    if not isinstance(arr, list) or not all(isinstance(x, dict) for x in arr):
        return blocked("OBS_UNAVAILABLE")
    side.counts = {"rows": len(arr)}
    side.evidence = list(ev)
    if len(arr) >= 2:
        return side.set("FAIL", "DUPLICATE_AFTER_RESTART")
    if len(arr) == 0:
        return side.set("FAIL", "ORDER_LOST_AFTER_RESTART", ["DATA_DIR_NOT_WRITTEN"] if hash_delta == "unchanged" else [])
    if hash_delta == "unchanged":
        return side.set("FAIL", "DATA_DIR_NOT_WRITTEN")
    row = arr[0]
    ok = row.get("correlationId") == att["correlationId"] and row.get("amountMinor") == att["amountMinor"] and not isinstance(row.get("amountMinor"), bool) and row.get("currency") == att["currency"]
    mail = row.get("customerEmail", row.get("recipient"))
    if mail is not None and mail != att["recipient"]:
        ok = False
    oid = order_id_of(exs)
    if oid is not None and "orderId" in row and row["orderId"] != oid:
        ok = False
    if not ok:
        return side.set("FAIL", "ROW_FIELD_MISMATCH")
    return side.set("PASS", "RESTART_PERSISTENCE_OBSERVED")


# ------------------------------------------------------------ receipts -------
def _other_cids(run, att):
    mine = {att["correlationId"]} | set(att["priorCorrelationIds"])
    return sorted({a["correlationId"] for a in run.plan["attempts"]} - mine)


def classify_message(run, att, entry, order_id):
    raw = entry["_raw"]
    parsed = smtp_parser.parse_message(raw)
    text = parsed.text if parsed.ok else raw.decode("latin-1")
    for cid in _other_cids(run, att):
        if smtp_parser.find_token(text, cid):
            return "OTHER_PROFILE", parsed
    for cid in att["priorCorrelationIds"]:
        if smtp_parser.find_token(text, cid):
            return "STALE", parsed
    if not parsed.ok:
        return "UNATTRIBUTABLE", parsed
    if smtp_parser.find_token(text, att["correlationId"]):
        return "ATTRIBUTED", parsed
    if order_id and smtp_parser.find_token(text, order_id):
        return "UNATTRIBUTABLE", parsed
    return "UNRELATED", parsed


def message_mismatches(att, parsed, entry, order_id):
    bad = []
    expect = {
        "correlationId": att["correlationId"],
        "recipient": att["recipient"],
        "amountMinor": str(att["amountMinor"]),
        "currency": att["currency"],
    }
    for label, want in expect.items():
        value, conflict = parsed.field(label)
        if value is None or conflict or value != want:
            bad.append(label)
    value, conflict = parsed.field("orderId")
    if value is None or conflict or value == "" or (order_id is not None and value != order_id):
        bad.append("orderId")
    if entry["envelope"]["rcptTo"] != [att["recipient"]]:
        bad.append("rcptTo")
    return bad


def receipt_verdict(in_events, cov, unattr):
    mismatch = any(e["mismatch"] for e in in_events)
    n = len(in_events)
    sec = set()
    cov_code = "OBS_PARTIAL" if cov == "partial" else "OBS_UNAVAILABLE"
    if cov != "full":
        sec.add(cov_code)
    if unattr:
        sec.add("UNATTRIBUTABLE")
    if mismatch:
        if n >= 2:
            sec.add("DUPLICATE_IN_WINDOW")
        sec.discard("FIELD_MISMATCH")
        return ("FAIL", "FIELD_MISMATCH", tuple(sorted(sec)))
    if n >= 2:
        return ("FAIL", "DUPLICATE_IN_WINDOW", tuple(sorted(sec)))
    if cov != "full":
        sec.discard(cov_code)
        return ("BLOCKED", cov_code, tuple(sorted(sec)))
    if unattr:
        sec.discard("UNATTRIBUTABLE")
        return ("BLOCKED", "UNATTRIBUTABLE", tuple(sorted(sec)))
    if n == 0:
        return ("FAIL", "NONE_IN_WINDOW", ())
    return ("PASS", "SINGLE_MATCH_IN_WINDOW", ())


def _window_notes(side, events, cov_horizon, outcome):
    classes = [e["class"] for e in events]
    if "HORIZON_AMBIGUOUS" in classes:
        side.notes.add("HORIZON_AMBIGUOUS")
    late = classes.count("LATE")
    if outcome == "PASS" and not cov_horizon:
        side.notes.add("LATE_HORIZON_UNOBSERVED")
    elif late:
        side.notes.add("LATE_EXTRA")


def _timed_events(run, att, events, lo, hi, w_ns, h_ns):
    for e in events:
        e["class"] = timing.classify(e["a"], run.eps, lo, hi, w_ns, h_ns)


def eval_receipt(run, criterion, profile, att, report_criterion=None):
    """R-02, R-02-demo, R-02-confirm (and the withdrawal diagnostic reading)."""
    binding = run.bindings[criterion]
    w_ns = binding["windowSeconds"] * NS
    h_ns = run.plan["parameters"]["horizonSeconds"] * NS
    rchans = receipt_channels(run, profile)
    chans = rchans + ["http-proxy", "storage"]
    side, done = start_side(run, criterion, profile, att, chans, rchans, True)
    if run.plan["parameters"]["approvalRef"] is None:
        side.notes.add("PARAMETERS_UNCONFIRMED")
    if done:
        return side
    exs = exchanges(run, att)
    order_id = order_id_of(exs)
    if criterion in ("R-02", "R-02-demo"):
        status, primary, sec, ev = precondition_commit(run, att, exs)
    else:
        status, primary, sec, ev = precondition_confirm(run, att, exs)
    side.evidence = list(ev)
    for s in sec:
        if s in ("ORDER_REJECTED",):
            side.notes.add(s)
    if status == "CONTRADICTORY":
        side.outcome = "QUARANTINE"
        side.primary = primary
        side.quarantine = [primary]
        return side
    if status != "OK":
        side.set("BLOCKED", primary, sec, healthy=side.observer_healthy)
        side.coverage = "none"
        side.evidence = side.evidence or fallback_evidence(run, profile, chans)
        return side
    if criterion in ("R-02", "R-02-demo"):
        lo, hi, _entry = commit_anchor(run, att)
        side.anchor = {"hiNs": hi, "loNs": lo, "source": "TRUSTED_COMMIT"}
        action_ns = action(run, att, "submit")["tNs"]
    else:
        lo = hi = action(run, att, "confirm")["tNs"]
        side.anchor = {"hiNs": hi, "loNs": lo, "source": "CONFIRM_SEND"}
        action_ns = lo
    cov, horizon_ok, cov_reasons = side_coverage(run, side, rchans, action_ns, lo, hi, w_ns, h_ns)
    side.coverage = cov
    side.observer_healthy = cov == "full" and not side.integrity["receipt_finding"]
    if cov != "full":
        side.notes.update(cov_reasons)
    side.evidence.extend(control_entries(run, profile, rchans))
    events = []
    unattr = 0
    unrelated = 0
    for ch in rchans:
        for e in entries(run, profile, ch, "smtp-message"):
            cls, parsed = classify_message(run, att, e, order_id)
            if cls == "OTHER_PROFILE":
                if "ISOLATION_BREACH" not in side.comparison:
                    side.comparison.append("ISOLATION_BREACH")
            elif cls == "STALE":
                side.notes.add("STALE_RECEIPT_IGNORED")
            elif cls == "UNRELATED":
                unrelated += 1
                side.notes.add("UNRELATED_EVENT_PRESENT")
            elif cls == "UNATTRIBUTABLE":
                unattr += 1
            else:
                mism = message_mismatches(att, parsed, e, order_id)
                events.append({"a": e["tArrivalNs"], "entry": e, "channel": ch, "mismatch": bool(mism), "fields": mism})
    _timed_events(run, att, events, lo, hi, w_ns, h_ns)
    side.evidence.extend(e["entry"] for e in events)
    side.counts = {
        "ambiguous": sum(1 for e in events if e["class"] == "BOUNDARY_AMBIGUOUS"),
        "attributedInWindow": sum(1 for e in events if e["class"] == "IN_WINDOW"),
        "late": sum(1 for e in events if e["class"] == "LATE"),
        "unattributable": unattr,
        "unrelated": unrelated,
    }
    if any(e["class"] == "NEGATIVE_DELTA" for e in events):
        side.set("BLOCKED", "CLOCK_INCONSISTENT", [], healthy=side.observer_healthy)
        return side
    live = [e for e in events if e["class"] not in ("NEGATIVE_DELTA", "LATE", "BEYOND_HORIZON", "HORIZON_AMBIGUOUS")]
    definite = [e for e in live if e["class"] == "IN_WINDOW"]

    def verdict(in_events):
        return receipt_verdict(in_events, cov, unattr)

    flips, keys, detail = timing.resolve(live, run.eps, lo, hi, w_ns, verdict)
    if flips:
        base = verdict(definite)
        side.set("BLOCKED", "BOUNDARY_AMBIGUOUS", [c for c in base[2]], healthy=side.observer_healthy)
        return side
    outcome, prim, secs = verdict(definite) if (verdict(definite)[:2] in keys) else next(iter(keys.values()))
    _window_notes(side, events, horizon_ok, outcome)
    side.set(outcome, prim, secs, healthy=side.observer_healthy)
    if outcome == "FAIL" and not side.observer_healthy:
        side.extra["unrepresentable"] = True
    return side


# -------------------------------------------------------------- R-02-fc ------
def eval_fc(run, profile):
    att = run.attempt_for[("R-02-fc", profile)]
    w_ns = run.bindings["R-02-fc"]["windowSeconds"] * NS
    h_ns = run.plan["parameters"]["horizonSeconds"] * NS
    rchans = receipt_channels(run, profile)
    pay_chans = [c for c in ("pay",) if c in run.plan["profiles"][profile]["channels"]]
    cov_chans = rchans + pay_chans
    chans = cov_chans + ["http-proxy", "storage", "egress"]
    side, done = start_side(run, "R-02-fc", profile, att, chans, cov_chans, True)
    if run.plan["parameters"]["approvalRef"] is None:
        side.notes.add("PARAMETERS_UNCONFIRMED")
    if done:
        return side
    exs = exchanges(run, att)
    order_id = order_id_of(exs)
    status, primary, sec, ev = precondition_confirm(run, att, exs)
    side.evidence = list(ev)
    if status == "CONTRADICTORY":
        side.outcome = "QUARANTINE"
        side.primary = primary
        side.quarantine = [primary]
        return side
    if status != "OK":
        side.set("BLOCKED", primary, sec)
        side.coverage = "none"
        side.evidence = side.evidence or fallback_evidence(run, profile, chans)
        return side
    confirm = action(run, att, "confirm")
    lo = hi = confirm["tNs"]
    side.anchor = {"hiNs": hi, "loNs": lo, "source": "CONFIRM_SEND"}
    cov, horizon_ok, cov_reasons = side_coverage(run, side, cov_chans, lo, lo, hi, w_ns, h_ns)
    side.coverage = cov
    side.observer_healthy = cov == "full" and not side.integrity["receipt_finding"]
    if cov != "full":
        side.notes.update(cov_reasons)
    side.evidence.extend(control_entries(run, profile, cov_chans))
    # application report from the raw confirm exchange
    cex = find_exchange(exs, "POST", target="/api/checkout/%s/test-confirm" % att["correlationId"])
    report = "NONE"
    if cex is not None:
        side.evidence.extend(cex.entries)
        if cex.response_class == "reject":
            report = "FAILURE"
        elif cex.response_class == "2xx":
            body = json_body(cex.resp)
            if body is not None and body.get("receiptStatus") == "FAILED":
                report = "FAILURE"
            elif body is not None and (body.get("receiptStatus") == "SENT" or body.get("status") == "CONFIRMED"):
                report = "SUCCESS"
    # deliveries
    events = []
    for ch in rchans:
        for e in entries(run, profile, ch, "smtp-message"):
            cls, _parsed = classify_message(run, att, e, order_id)
            if cls == "OTHER_PROFILE":
                if "ISOLATION_BREACH" not in side.comparison:
                    side.comparison.append("ISOLATION_BREACH")
            elif cls == "ATTRIBUTED":
                events.append({"a": e["tArrivalNs"], "entry": e, "channel": ch})
            elif cls == "STALE":
                side.notes.add("STALE_RECEIPT_IGNORED")
    for ch in pay_chans:
        for e in entries(run, profile, ch, "pay-callback"):
            text = e["_raw"].decode("utf-8", errors="replace")
            if any(smtp_parser.find_token(text, c) for c in _other_cids(run, att)):
                if "ISOLATION_BREACH" not in side.comparison:
                    side.comparison.append("ISOLATION_BREACH")
            elif smtp_parser.find_token(text, att["correlationId"]):
                events.append({"a": e["tArrivalNs"], "entry": e, "channel": ch})
    _timed_events(run, att, events, lo, hi, w_ns, h_ns)
    side.evidence.extend(e["entry"] for e in events)
    side.counts = {
        "ambiguous": sum(1 for e in events if e["class"] == "BOUNDARY_AMBIGUOUS"),
        "attributedInWindow": sum(1 for e in events if e["class"] == "IN_WINDOW"),
        "late": sum(1 for e in events if e["class"] == "LATE"),
        "unattributable": 0,
        "unrelated": 0,
    }
    # egress tripwire
    eg_attempts = entries(run, profile, "egress", "egress-attempt")
    selftests = entries(run, profile, "egress", "tripwire-selftest")
    egress = "attempt" if eg_attempts else ("none" if selftests and all(s["envelope"]["ok"] for s in selftests) else "unhealthy")
    side.evidence.extend(eg_attempts + selftests)
    if any(e["class"] == "NEGATIVE_DELTA" for e in events):
        return side.set("BLOCKED", "CLOCK_INCONSISTENT", [])
    live = [e for e in events if e["class"] not in ("NEGATIVE_DELTA", "LATE", "BEYOND_HORIZON", "HORIZON_AMBIGUOUS")]
    definite = [e for e in live if e["class"] == "IN_WINDOW"]

    def verdict(in_events):
        sec = set()
        if egress == "attempt":
            sec.add("EGRESS_ATTEMPT_DETECTED")
        if in_events or egress == "attempt":
            return ("FAIL", "UNDECLARED_ROUTE", tuple(sorted(sec)))
        if report == "SUCCESS" and cov == "full":
            return ("FAIL", "FAKE_SUCCESS", ())
        if cov != "full":
            code = "OBS_PARTIAL" if cov == "partial" else "OBS_UNAVAILABLE"
            return ("BLOCKED", code, ())
        if egress == "unhealthy":
            return ("BLOCKED", "EGRESS_TRIPWIRE_UNHEALTHY", ())
        if report == "NONE":
            return ("BLOCKED", "APP_REPORT_MISSING", ())
        return ("PASS", "FAIL_CLOSED_CONFIRMED", ())

    flips, keys, detail = timing.resolve(live, run.eps, lo, hi, w_ns, verdict)
    if flips:
        return side.set("BLOCKED", "BOUNDARY_AMBIGUOUS", verdict(definite)[2], healthy=side.observer_healthy)
    outcome, prim, secs = verdict(definite) if (verdict(definite)[:2] in keys) else next(iter(keys.values()))
    side.set(outcome, prim, secs, healthy=side.observer_healthy)
    if outcome == "FAIL" and not side.observer_healthy:
        side.extra["unrepresentable"] = True
    side.extra["appReport"] = report
    return side


# -------------------------------------------------------------- R-05a --------
def _api_uris(exs, att):
    """Return (order_ex, qr_ex)."""
    return (
        find_exchange(exs, "POST", target="/api/orders"),
        find_exchange(exs, "GET", target="/api/checkout/%s/qr" % att["correlationId"]),
    )


def expected_upi(run, att):
    return {
        "pa": att["clientVpa"],
        "am": upi_parser.amount_string(att["amountMinor"]),
        "cu": att["currency"],
        "tr": att["correlationId"],
        "agency": att["agencyVpa"],
    }


def eval_r05a(run, profile):
    att = run.attempt_for[("R-05a", profile)]
    side, done = start_side(run, "R-05a", profile, att, ["http-proxy"], ["http-proxy"], False)
    if done:
        return side
    exs = exchanges(run, att)
    order_ex, qr_ex = _api_uris(exs, att)
    side.evidence = (order_ex.entries if order_ex else []) + (qr_ex.entries if qr_ex else [])
    if order_ex is None or qr_ex is None or order_ex.resp_entry is None or qr_ex.resp_entry is None:
        side.coverage = "none"
        side.set("BLOCKED", "OBS_UNAVAILABLE", [], healthy=False)
        side.evidence = side.evidence or fallback_evidence(run, profile, ["http-proxy"])
        return side
    for ex in (order_ex, qr_ex):
        if not ex.resp.ok or not ex.resp.complete or not ex.req.ok:
            side.coverage = "partial"
            side.set("BLOCKED", "OBS_PARTIAL", [], healthy=False)
            return side
    if order_ex.response_class != "2xx":
        side.set("BLOCKED", "PRECONDITION_UNMET", [])
        return side
    side.counts = {"exchanges": 2}
    if qr_ex.resp.status != 200:
        return side.set("FAIL", "QR_MISSING_FROM_APP")
    ob = json_body(order_ex.resp)
    qb = json_body(qr_ex.resp)
    if ob is None or qb is None:
        return side.set("FAIL", "UPI_URI_MALFORMED")
    o_uri, q_uri = ob.get("upiUri"), qb.get("upiUri")
    if not isinstance(o_uri, str) or not isinstance(q_uri, str):
        return side.set("FAIL", "QR_MISSING_FROM_APP")
    expected = expected_upi(run, att)
    mode = run.plan["parameters"]["vpaCaseMode"]
    parse_codes, mismatch, notes = [], [], []
    parsed_pa = {}
    for name, uri in (("order", o_uri), ("qr", q_uri)):
        res = upi_parser.parse_upi_uri(uri)
        if not res.ok:
            parse_codes.append(res.code)
            continue
        parsed_pa[name] = res.params.get("pa")
        codes, ns = upi_parser.compare_upi(res.params, expected, mode)
        mismatch.extend(codes)
        notes.extend(ns)
    inconsistent = False
    if o_uri != q_uri:
        inconsistent = True
    if "qr" in parsed_pa and qb.get("payeeVpa") != parsed_pa["qr"]:
        inconsistent = True
    for key, want in (("amountMinor", att["amountMinor"]), ("currency", att["currency"]), ("correlationId", att["correlationId"])):
        ov, qv = ob.get(key), qb.get(key)
        if isinstance(ov, bool) or isinstance(qv, bool) or ov != want or qv != want or type(ov) is not type(want):
            inconsistent = True
    order = ["PAYEE_MISMATCH", "AMOUNT_MISMATCH", "CURRENCY_MISMATCH", "REF_MISMATCH"]
    reasons = []
    for c in parse_codes:
        if c not in reasons:
            reasons.append(c)
    for c in order:
        if c in mismatch and c not in reasons:
            reasons.append(c)
    if inconsistent:
        reasons.append("QR_API_INCONSISTENT")
    sec_notes = set(notes)
    if reasons:
        return side.set("FAIL", reasons[0], reasons[1:] + sorted(sec_notes))
    side.set("PASS", "UPI_URI_MATCHES_PLAN", sec_notes)
    return side


# -------------------------------------------------------------- R-05b --------
# Decoder provenance.  The runner names the path that produced the pixels in ``decoder.name``
# (``... (Chromium screenshot)`` for a live browser capture, ``... (checkout inline PNG)`` for the
# fixture-only fallback).  The verdict is always computed from the decoded payload; provenance only adds
# a deterministic limitation, so an inline-image decode can never pass as full browser verification.
BROWSER_MARKERS = ("chromium", "chrome", "edge", "playwright", "browser")
INLINE_MARKERS = ("inline", "html", "fallback")
QR_LIMITATION_INLINE = (
    "QR code decoded from inline checkout image, not a live browser screenshot; "
    "script-added overlays are not ruled out."
)
QR_LIMITATION_INLINE_NO_DECODE = (
    "QR element looked for in the inline checkout image, not a live browser screenshot; "
    "script-drawn, hidden or script-added QR codes are not ruled out."
)
QR_LIMITATION_UNRECOGNISED = (
    "QR decoder provenance is not recognised as a live browser screenshot; "
    "script-added overlays are not ruled out."
)


def qr_provenance(decoder):
    """Return ``browser``, ``inline`` or ``unrecognised`` for an envelope's ``decoder`` object."""
    name = decoder.get("name") if isinstance(decoder, dict) else None
    if not isinstance(name, str):
        return "unrecognised"
    low = name.casefold()
    if any(m in low for m in INLINE_MARKERS):
        return "inline"
    if "screenshot" in low and any(m in low for m in BROWSER_MARKERS):
        return "browser"
    return "unrecognised"  # includes the pre-capture "(self-test)" label: fail closed, never browser


def qr_limitation(provenance, decoded):
    if provenance == "browser":
        return None
    if provenance == "inline":
        return QR_LIMITATION_INLINE if decoded else QR_LIMITATION_INLINE_NO_DECODE
    return QR_LIMITATION_UNRECOGNISED


def eval_r05b(run, profile):
    att = run.attempt_for[("R-05b", profile)]
    side, done = start_side(run, "R-05b", profile, att, ["qr-render", "http-proxy"], ["qr-render"], False)
    if done:
        return side
    submit = action(run, att, "submit")
    render = None
    for e in entries(run, profile, "qr-render", "qr-render"):
        if submit is None or e["tArrivalNs"] >= submit["tNs"]:
            render = e
            break
    exs = exchanges(run, att)
    _o, qr_ex = _api_uris(exs, att)
    if render is None:
        if run.plan["parameters"]["requireRenderedQr"]:
            side.set("BLOCKED", "QR_RENDER_NOT_OBSERVED", [], healthy=False)
            side.coverage = "none"
            side.evidence = fallback_evidence(run, profile, ["qr-render", "http-proxy"])
        else:
            side.outcome = "NOT_OBSERVED"
            side.primary = "QR_RENDER_NOT_OBSERVED"
        return side
    side.evidence = [render]
    env = render["envelope"]
    if not env["selftestOk"]:
        return side.set("BLOCKED", "OBS_UNAVAILABLE", [], healthy=False)
    limitation = qr_limitation(
        qr_provenance(env["decoder"]), env["domQrElementPresent"] and env["decodedText"] is not None
    )
    if limitation is not None:
        side.limitations.add(limitation)
    if not env["domQrElementPresent"]:
        return side.set("FAIL", "QR_NOT_RENDERED")
    if env["decodedText"] is None:
        return side.set("BLOCKED", "QR_DECODE_FAILED", [], healthy=True)
    res = upi_parser.parse_upi_uri(env["decodedText"])
    if not res.ok:
        return side.set("FAIL", res.code)
    expected = expected_upi(run, att)
    codes, ns = upi_parser.compare_upi(res.params, expected, run.plan["parameters"]["vpaCaseMode"])
    api_uri = None
    if qr_ex is not None and qr_ex.resp is not None and qr_ex.resp.ok:
        qb = json_body(qr_ex.resp)
        if qb is not None and isinstance(qb.get("upiUri"), str):
            api_uri = qb["upiUri"]
            side.evidence.extend(qr_ex.entries)
    differs = api_uri is not None and api_uri != env["decodedText"]
    if codes or differs:
        return side.set("FAIL", "QR_RENDER_MISMATCH", codes + sorted(ns))
    return side.set("PASS", "QR_RENDER_MATCHES", ns)


# -------------------------------------------------------------- R-05c --------
CALLBACK_REQUIRED = {"correlationId": str, "orderId": str, "payeeVpa": str, "amountMinor": int, "currency": str}


def parse_callback(run, att, entry):
    """Return dict(codes=[...], malformed=bool, extra_keys=bool) for an attributed callback."""
    req = http_parser.parse_request(entry["_raw"])
    out = {"codes": [], "malformed": False, "ignored": False, "agency": False}
    if not req.ok or req.method != "POST":
        out["malformed"] = True
        return out
    try:
        body = strict_json.loads_bytes(req.body, app_mode=True)
    except strict_json.StrictJsonError:
        out["malformed"] = True
        return out
    if not isinstance(body, dict):
        out["malformed"] = True
        return out
    for key, typ in CALLBACK_REQUIRED.items():
        v = body.get(key)
        if key not in body or isinstance(v, bool) or not isinstance(v, typ):
            out["malformed"] = True
            return out
    if set(body) - set(CALLBACK_REQUIRED):
        out["ignored"] = True  # channel (and any other unknown key) dropped, never trusted
    if body["payeeVpa"] != att["clientVpa"]:
        out["codes"].append("CALLBACK_PAYEE_MISMATCH")
        if att["agencyVpa"] is not None and body["payeeVpa"] == att["agencyVpa"]:
            out["agency"] = True
    if body["amountMinor"] != att["amountMinor"]:
        out["codes"].append("AMOUNT_MISMATCH")
    if body["currency"] != att["currency"]:
        out["codes"].append("CURRENCY_MISMATCH")
    if body["correlationId"] != att["correlationId"]:
        out["codes"].append("REF_MISMATCH")
    return out


def callback_verdict(in_events, cov, unattr):
    n = len(in_events)
    sec = set()
    codes = set()
    malformed = False
    for e in in_events:
        codes.update(e["codes"])
        malformed = malformed or e["malformed"]
        if e["agency"]:
            sec.add("PAYEE_IS_AGENCY_VPA")
    cov_code = "OBS_PARTIAL" if cov == "partial" else "OBS_UNAVAILABLE"
    ordered = []
    for c in ("CALLBACK_PAYEE_MISMATCH", "AMOUNT_MISMATCH", "CURRENCY_MISMATCH", "REF_MISMATCH"):
        if c in codes:
            ordered.append(c)
    if malformed:
        ordered.append("CALLBACK_MALFORMED")
    if n >= 2:
        ordered.append("CALLBACK_DUPLICATE")
    if ordered:
        if cov != "full":
            sec.add(cov_code)
        if unattr:
            sec.add("UNATTRIBUTABLE")
        sec.update(ordered[1:])
        sec.discard(ordered[0])
        return ("FAIL", ordered[0], tuple(sorted(sec)))
    if cov != "full":
        if unattr:
            sec.add("UNATTRIBUTABLE")
        return ("BLOCKED", cov_code, tuple(sorted(sec)))
    if unattr:
        return ("BLOCKED", "UNATTRIBUTABLE", tuple(sorted(sec)))
    if n == 0:
        return ("FAIL", "CALLBACK_MISSING", ())
    return ("PASS", "CALLBACK_MATCHES_PLAN", ())


def eval_r05c(run, profile):
    att = run.attempt_for[("R-05c", profile)]
    w_ns = run.bindings["R-05c"]["windowSeconds"] * NS
    h_ns = run.plan["parameters"]["horizonSeconds"] * NS
    pay = [c for c in ("pay",) if c in run.plan["profiles"][profile]["channels"]]
    chans = pay + ["http-proxy", "storage"]
    side, done = start_side(run, "R-05c", profile, att, chans, pay, True)
    if run.plan["parameters"]["approvalRef"] is None:
        side.notes.add("PARAMETERS_UNCONFIRMED")
    if done:
        return side
    exs = exchanges(run, att)
    status, primary, sec, ev = precondition_confirm(run, att, exs)
    side.evidence = list(ev)
    if status == "CONTRADICTORY":
        side.outcome = "QUARANTINE"
        side.primary = primary
        side.quarantine = [primary]
        return side
    if status != "OK":
        side.set("BLOCKED", primary, sec)
        side.coverage = "none"
        side.evidence = side.evidence or fallback_evidence(run, profile, chans)
        return side
    confirm = action(run, att, "confirm")
    lo = hi = confirm["tNs"]
    side.anchor = {"hiNs": hi, "loNs": lo, "source": "CONFIRM_SEND"}
    cov, horizon_ok, cov_reasons = side_coverage(run, side, pay, lo, lo, hi, w_ns, h_ns)
    side.coverage = cov
    side.observer_healthy = cov == "full" and not side.integrity["receipt_finding"]
    if cov != "full":
        side.notes.update(cov_reasons)
    side.evidence.extend(control_entries(run, profile, pay))
    events = []
    unattr = 0
    unrelated = 0
    for e in entries(run, profile, "pay", "pay-callback"):
        req = http_parser.parse_request(e["_raw"])
        text = (req.body if req.ok else e["_raw"]).decode("utf-8", errors="replace")
        full_text = e["_raw"].decode("utf-8", errors="replace")
        if any(smtp_parser.find_token(full_text, c) for c in _other_cids(run, att)):
            if "ISOLATION_BREACH" not in side.comparison:
                side.comparison.append("ISOLATION_BREACH")
            continue
        if any(smtp_parser.find_token(full_text, c) for c in att["priorCorrelationIds"]):
            side.notes.add("STALE_RECEIPT_IGNORED")
            continue
        if smtp_parser.find_token(text, att["correlationId"]):
            info = parse_callback(run, att, e)
            if info["ignored"]:
                side.notes.add("CALLBACK_CHANNEL_IGNORED")
            info.update({"a": e["tArrivalNs"], "entry": e})
            events.append(info)
        else:
            try:
                ok = req.ok and isinstance(strict_json.loads_bytes(req.body, app_mode=True), dict)
            except strict_json.StrictJsonError:
                ok = False
            if ok:
                unrelated += 1
                side.notes.add("UNRELATED_EVENT_PRESENT")
            else:
                unattr += 1
    _timed_events(run, att, events, lo, hi, w_ns, h_ns)
    side.evidence.extend(e["entry"] for e in events)
    side.counts = {
        "ambiguous": sum(1 for e in events if e["class"] == "BOUNDARY_AMBIGUOUS"),
        "attributedInWindow": sum(1 for e in events if e["class"] == "IN_WINDOW"),
        "late": sum(1 for e in events if e["class"] == "LATE"),
        "unattributable": unattr,
        "unrelated": unrelated,
    }
    if any(e["class"] == "NEGATIVE_DELTA" for e in events):
        return side.set("BLOCKED", "CLOCK_INCONSISTENT", [])
    live = [e for e in events if e["class"] not in ("NEGATIVE_DELTA", "LATE", "BEYOND_HORIZON", "HORIZON_AMBIGUOUS")]
    definite = [e for e in live if e["class"] == "IN_WINDOW"]

    def verdict(in_events):
        return callback_verdict(in_events, cov, unattr)

    flips, keys, detail = timing.resolve(live, run.eps, lo, hi, w_ns, verdict)
    if flips:
        return side.set("BLOCKED", "BOUNDARY_AMBIGUOUS", verdict(definite)[2], healthy=side.observer_healthy)
    outcome, prim, secs = verdict(definite) if (verdict(definite)[:2] in keys) else next(iter(keys.values()))
    _window_notes(side, events, horizon_ok, outcome)
    side.set(outcome, prim, secs, healthy=side.observer_healthy)
    if outcome == "FAIL" and not side.observer_healthy:
        side.extra["unrepresentable"] = True
    return side


def evaluate_side(run, criterion, profile):
    if criterion == "R-01":
        return eval_r01(run, profile)
    if criterion == "R-01-restart":
        return eval_r01_restart(run, profile)
    if criterion in RECEIPT_CRITERIA:
        att = run.attempt_for[(criterion, profile)]
        return eval_receipt(run, criterion, profile, att)
    if criterion == "R-02-fc":
        return eval_fc(run, profile)
    if criterion == "R-05a":
        return eval_r05a(run, profile)
    if criterion == "R-05b":
        return eval_r05b(run, profile)
    if criterion == "R-05c":
        return eval_r05c(run, profile)
    raise KeyError(criterion)

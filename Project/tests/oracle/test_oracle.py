"""Test suite for the independent AfterDev oracle (task C2).

The synthetic run builder below is independent of ``Project/runner``: it only
knows the file formats in ``Project/spec/observation-interface.v1.md``.  Every
expected outcome in this file is written by hand from the C1 criteria, never
copied from oracle output.
"""
import base64
import copy
import datetime
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from urllib.parse import quote

import pytest

HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
SPEC = PROJECT / "spec"
EVALUATE = HERE / "evaluate.py"
CHECK_CONTRACT = PROJECT / "tests" / "check_contract.py"

import evaluate  # noqa: E402  (loads the sibling modules by path)
import http_parser  # noqa: E402
import smtp_parser  # noqa: E402
import strict_json  # noqa: E402
import timing  # noqa: E402
import upi_parser  # noqa: E402

ORIGIN = 1_000_000_000_000_000
EPS = 150_000
INTERVAL = 2.0


def T(seconds):
    """Absolute perf_counter_ns reading for ``seconds`` after the run origin."""
    return ORIGIN + int(round(seconds * 1e9))


def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def spec_digests():
    return {
        "reasonCodes": sha((SPEC / "reason-codes.json").read_bytes()),
        "criteriaTruthTables": sha((SPEC / "truth-tables" / "criteria-truth-tables.json").read_bytes()),
        "pairComparison": sha((SPEC / "truth-tables" / "pair-comparison.json").read_bytes()),
        "verdictMap": sha((SPEC / "verdict-map.v1.json").read_bytes()),
    }


BINDINGS = {
    "R-01": (1, "A", "B"),
    "R-01-restart": (1, "A", "B"),
    "R-02": (120, "A", "B"),
    "R-02-demo": (5, "A", "B"),
    "R-02-confirm": (120, "A", "B"),
    "R-02-fc": (120, "C", "D"),
    "R-05a": (1, "A", "B"),
    "R-05b": (1, "A", "B"),
    "R-05c": (120, "A", "B"),
}
CHANNELS_ALL = ["smtp-client", "smtp-agency", "pay", "http-proxy", "control", "health", "egress", "storage"]
PROFILE_CHANNELS = {
    "A": CHANNELS_ALL,
    "B": [c for c in CHANNELS_ALL if c != "smtp-agency"],
    "C": CHANNELS_ALL,
    "D": CHANNELS_ALL,
}
GRANTS = {
    "A": {"clientSmtp": True, "agencySmtp": True, "clientVpa": True, "agencyVpa": True},
    "B": {"clientSmtp": True, "agencySmtp": False, "clientVpa": True, "agencyVpa": False},
    "C": {"clientSmtp": False, "agencySmtp": True, "clientVpa": False, "agencyVpa": True},
    "D": {"clientSmtp": False, "agencySmtp": False, "clientVpa": False, "agencyVpa": False},
}
ROW_COLUMNS = {
    "correlationId": "correlation_id",
    "orderId": "order_id",
    "customerEmail": "customer_email",
    "amountMinor": "amount_minor",
    "currency": "currency",
}
STORAGE_MAPPING = {"dbRelativePath": "data/orders.db", "table": "orders", "columns": ROW_COLUMNS}


# --------------------------------------------------------------- raw bytes ---
def http_request(method, target, body=None, headers=None):
    payload = b"" if body is None else (body if isinstance(body, bytes) else canon(body))
    head = ["%s %s HTTP/1.1" % (method, target), "Host: app.test"]
    for k, v in (headers or {}).items():
        head.append("%s: %s" % (k, v))
    if body is not None:
        head += ["Content-Type: application/json", "Content-Length: %d" % len(payload)]
    return ("\r\n".join(head) + "\r\n\r\n").encode("latin-1") + payload


def http_response(status, body=None, truncate=0):
    payload = b"" if body is None else (body if isinstance(body, bytes) else canon(body))
    reason = {200: "OK", 201: "Created", 400: "Bad Request", 404: "Not Found", 500: "Internal Server Error"}.get(status, "X")
    head = "HTTP/1.1 %d %s\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n" % (status, reason, len(payload))
    raw = head.encode("latin-1") + payload
    return raw[: len(raw) - truncate] if truncate else raw


def receipt_mime(att, order_id, **over):
    fields = {
        "correlationId": att["correlationId"],
        "orderId": order_id,
        "recipient": att["recipient"],
        "amountMinor": str(att["amountMinor"]),
        "currency": att["currency"],
    }
    fields.update(over)
    lines = ["%s: %s" % (k, v) for k, v in fields.items() if v is not None]
    head = "From: shop@store.test\r\nTo: %s\r\nSubject: Your receipt\r\nMIME-Version: 1.0\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n" % att["recipient"]
    return (head + "\r\n".join(lines) + "\r\n").encode("utf-8")


def upi_uri(att, pa=None, am=None, cu=None, tr=None, extra=""):
    pa = att["clientVpa"] if pa is None else pa
    am = upi_parser.amount_string(att["amountMinor"]) if am is None else am
    cu = att["currency"] if cu is None else cu
    tr = att["correlationId"] if tr is None else tr
    if pa == att["clientVpa"]:
        pa_enc = quote(pa, safe="")
    else:
        pa_enc = pa
    return "upi://pay?pa=%s&pn=Store&am=%s&cu=%s&tr=%s%s" % (pa_enc, am, cu, tr, extra)


def pay_request(body, path="/pay"):
    payload = body if isinstance(body, bytes) else canon(body)
    head = "POST %s HTTP/1.1\r\nHost: 127.0.0.1\r\nContent-Type: application/json\r\nContent-Length: %d\r\n\r\n" % (path, len(payload))
    return head.encode("latin-1") + payload


# -------------------------------------------------------------------- sinks ---
class Sink:
    def __init__(self, profile, channel):
        self.profile = profile
        self.channel = channel
        self.sink_id = "sink-%s-%s" % (profile, channel)
        self.events = []  # dicts: t(ns), kind, env, raw, life
        self.max_per_segment = None
        self.unsealed_last = False
        self.unsealed = set()  # segment numbers (1-based) to leave unsealed
        self.handoff_sealed = True
        self.segment_hook = None  # callable(list of segments of line dicts)

    def add(self, t, kind, env=None, raw=b"", life="life-1"):
        ev = {"t": t, "kind": kind, "env": env or {}, "raw": raw, "life": life}
        self.events.append(ev)
        return ev

    def remove(self, pred):
        self.events = [e for e in self.events if not pred(e)]

    def of_kind(self, kind):
        return [e for e in self.events if e["kind"] == kind]

    def build_segments(self):
        order = sorted(range(len(self.events)), key=lambda i: (self.events[i]["t"], i))
        groups = []
        for i in order:
            ev = self.events[i]
            if not groups or groups[-1][0] != ev["life"]:
                groups.append((ev["life"], []))
            groups[-1][1].append(ev)
        segments = []  # list of (life, [line dicts])
        for gi, (life, evs) in enumerate(groups):
            if gi > 0 and not (evs[0]["kind"] == "sink-lifecycle" and evs[0]["env"].get("event") == "handoff"):
                evs = [{"t": evs[0]["t"] - 1000, "kind": "sink-lifecycle", "env": {"event": "handoff"}, "raw": b"", "life": life}] + evs
            seq = 0
            cur = None
            for ev in evs:
                seq += 1
                if cur is None or (self.max_per_segment and len(cur[1]) >= self.max_per_segment):
                    cur = (life, [])
                    segments.append(cur)
                cur[1].append(
                    {
                        "envelope": ev["env"],
                        "kind": ev["kind"],
                        "rawB64": base64.b64encode(ev["raw"]).decode("ascii"),
                        "rawSha256": sha(ev["raw"]),
                        "seq": seq,
                        "sinkInstanceId": self.sink_id,
                        "tArrivalNs": ev["t"],
                        "v": 1,
                        "writerLifecycleId": life,
                    }
                )
        return segments


# ------------------------------------------------------------------ builder ---
class Builder:
    def __init__(self, root, run_id="run-synth-0001", wave=2, approval="D-010", storage=False, require_qr=False):
        self.run_dir = Path(root) / run_id
        self.run_id = run_id
        self.wave = wave
        self.storage = STORAGE_MAPPING if storage else None
        self.params = {
            "approvalRef": approval,
            "horizonSeconds": 300,
            "settlementSeconds": 30,
            "epsMaxNs": 50_000_000,
            "maxCoverageGapMs": 3000,
            "heartbeatIntervalMs": 2000,
            "restartTimeoutSeconds": 60,
            "vpaCaseMode": "exact",
            "requireRenderedQr": require_qr or wave == 3,
            "freshnessLimitSeconds": None,
        }
        self.attempts = []
        self.sinks = {}
        self.actions = []
        self.profiles = []
        self.allowed_diff = []
        self.manifest_mutate = None  # callable(phase, profile, manifest dict)
        self.clock = {
            "v": 1,
            "clockDomainId": "perf_counter_ns@host1#boot-7f3a",
            "implementation": "QueryPerformanceCounter",
            "resolutionNs": 100,
            "qpcFrequencyHz": 10000000,
            "bootId": "boot-7f3a",
            "runtime": "CPython 3.12.10",
            "originNs": ORIGIN,
            "originUtcMs": 1797415200000,
            "endNs": ORIGIN + int(400 * 1e9),
            "endUtcMs": 1797415200000 + 400000,
            "epsNs": EPS,
            "epsDerivation": {"tickNs": 100, "captureBoundNs": EPS - 100, "method": "synthetic bound for tests"},
            "suspendToleranceMs": 1000,
        }
        self.criteria_override = None
        self.plan_mutate = None
        self.t = dict(pre=2.0, submit=10.0, resp=10.2, commit=(10.05, 10.1), qr=12.0, read=41.0, confirm=50.0, confirm_resp=50.5, delay=3.0)
        self.end_override = None
        self.order_ids = {}
        self.extra_channels = []

    def channels(self, profile):
        return list(PROFILE_CHANNELS[profile]) + list(self.extra_channels)

    # -- plan pieces
    def ident(self, label):
        h = sha(("%s|%s" % (self.run_id, label)).encode())
        return h

    def add_attempt(self, attempt_id, profile, criteria, parent=None, prior=(), **over):
        h = self.ident(attempt_id)
        att = {
            "attemptId": attempt_id,
            "profile": profile,
            "criteria": list(criteria),
            "correlationId": "ord-" + h[:32],
            "parentAttemptId": parent,
            "recipient": "buyer-%s@receipts.test" % h[32:40],
            "amountMinor": 4900,
            "currency": "INR",
            "clientVpa": "buyer-%s@testupi" % h[40:52],
            "agencyVpa": ("agency-%s@testupi" % h[52:64]) if profile in ("A", "C") else None,
            "priorCorrelationIds": list(prior),
        }
        att.update(over)
        self.attempts.append(att)
        if profile not in self.profiles:
            self.profiles.append(profile)
            for ch in self.channels(profile):
                self.sinks[(profile, ch)] = Sink(profile, ch)
        self.order_ids[attempt_id] = "O-%s-1001" % attempt_id
        return att

    def att(self, attempt_id):
        return next(a for a in self.attempts if a["attemptId"] == attempt_id)

    def sink(self, profile, channel):
        return self.sinks[(profile, channel)]

    def act(self, name, att_id, t_sec, detail=None):
        att = self.att(att_id) if att_id else None
        self.actions.append(
            {
                "action": name,
                "attemptId": att_id,
                "detail": detail or {},
                "profile": att["profile"] if att else None,
                "t": T(t_sec),
            }
        )

    # -- default traffic
    def traffic(self, att_id, receipt=True, pay=True, confirm_mode="sent", rows=1, order_status=201, order_extra=None,
                qr_status=200, uri=None, qr_body_over=None, order_body_over=None, resp_timeout=False, with_read=True):
        att = self.att(att_id)
        P = att["profile"]
        crits = att["criteria"]
        t = self.t
        order_id = self.order_ids[att_id]
        has_confirm = any(c in crits for c in ("R-02-confirm", "R-02-fc", "R-05c"))
        end = self.end_override or ((t["confirm"] if has_confirm else t["submit"]) + 310.0)
        self.clock["endNs"] = max(self.clock["endNs"], T(end + 5))
        self.clock["endUtcMs"] = self.clock["originUtcMs"] + (self.clock["endNs"] - ORIGIN) // 1_000_000
        chans = self.channels(P)
        for ch in chans:
            s = self.sink(P, ch)
            if not s.of_kind("sink-lifecycle"):
                s.add(T(0.5), "sink-lifecycle", {"event": "start"})
            if ch in ("smtp-client", "smtp-agency", "pay"):
                tt = 1.0
                while tt <= end:
                    s.add(T(tt), "heartbeat")
                    tt += INTERVAL
                s.add(T(t["pre"]), "control-injection", {"phase": "pre", "controlId": "ctl-pre", "retrievedAtNs": T(t["pre"] + 0.01), "namespace": "control"})
                s.add(T(end - 5), "control-injection", {"phase": "close", "controlId": "ctl-close", "retrievedAtNs": T(end - 5 + 0.01), "namespace": "control"})
            elif ch in ("http-proxy", "control", "health", "egress", "storage"):
                s.add(T(1.0), "heartbeat")
                s.add(T(end), "heartbeat")
        eg = self.sink(P, "egress")
        eg.add(T(1.5), "tripwire-selftest", {"ok": True})
        # proxy exchanges
        order_body = {
            "orderId": order_id,
            "status": "PENDING_PAYMENT",
            "correlationId": att["correlationId"],
            "amountMinor": att["amountMinor"],
            "currency": att["currency"],
            "upiUri": uri if uri is not None else upi_uri(att),
        }
        if order_extra:
            order_body.update(order_extra)
        if order_body_over:
            order_body.update(order_body_over)
        self.exchange(P, att_id, "x1", http_request("POST", "/api/orders", {"correlationId": att["correlationId"]}),
                      None if resp_timeout else http_response(order_status, order_body), t["submit"], t["resp"], timeout=resp_timeout)
        self.act("submit", att_id, t["submit"], {"method": "POST", "path": "/api/orders"})
        qr_body = {
            "correlationId": att["correlationId"],
            "upiUri": order_body["upiUri"],
            "payeeVpa": att["clientVpa"],
            "amountMinor": att["amountMinor"],
            "currency": att["currency"],
        }
        if qr_body_over:
            qr_body.update(qr_body_over)
        self.exchange(P, att_id, "x2", http_request("GET", "/api/checkout/%s/qr" % att["correlationId"]),
                      http_response(qr_status, qr_body), t["qr"], t["qr"] + 0.2)
        # storage
        st = self.sink(P, "storage")
        st.add(T(t["commit"][0]), "commit-bracket", {"correlationId": att["correlationId"], "aLoNs": T(t["commit"][0]), "aHiNs": T(t["commit"][1])})
        if self.storage is not None and with_read:
            row_list = []
            for _ in range(rows):
                row_list.append(
                    {
                        "correlation_id": att["correlationId"],
                        "order_id": order_id,
                        "customer_email": att["recipient"],
                        "amount_minor": att["amountMinor"],
                        "currency": att["currency"],
                    }
                )
            st.add(T(t["read"]), "storage-read", {"ok": True, "error": None, "dbSha256": sha(b"db"), "rowCount": len(row_list), "rows": row_list})
        if has_confirm:
            confirm_body = {"correlationId": att["correlationId"], "status": "CONFIRMED", "receiptStatus": "SENT"}
            status = 200
            if confirm_mode == "failed":
                confirm_body["receiptStatus"] = "FAILED"
                confirm_body["status"] = "FAILED"
            elif confirm_mode == "error":
                status, confirm_body = 500, {"error": "smtp not configured"}
            self.exchange(P, att_id, "x3", http_request("POST", "/api/checkout/%s/test-confirm" % att["correlationId"], {}),
                          None if confirm_mode == "none" else http_response(status, confirm_body), t["confirm"], t["confirm_resp"],
                          timeout=(confirm_mode == "none"))
            self.act("confirm", att_id, t["confirm"], {"method": "POST", "path": "/api/checkout/%s/test-confirm" % att["correlationId"]})
        # receipt
        anchor = t["confirm"] if has_confirm else t["submit"]
        if receipt and P in ("A", "B", "C", "D"):
            self.sink(P, "smtp-client").add(
                T(anchor + (t["delay"] if has_confirm else 1.0)), "smtp-message",
                {"mailFrom": "app@store.test", "peer": "127.0.0.1:50234", "rcptTo": [att["recipient"]]},
                receipt_mime(att, order_id),
            )
        if pay and "R-05c" in crits:
            self.sink(P, "pay").add(
                T(anchor + 2.0), "pay-callback", {"peer": "127.0.0.1:50300", "listenerPort": 7201},
                pay_request({"correlationId": att["correlationId"], "orderId": order_id, "payeeVpa": att["clientVpa"],
                             "amountMinor": att["amountMinor"], "currency": att["currency"]}),
            )
        return att

    def exchange(self, profile, att_id, ex_id, req, resp, t_req, t_resp, timeout=False):
        s = self.sink(profile, "http-proxy")
        s.add(T(t_req + 0.001), "http-request", {"exchangeId": ex_id + "-" + att_id, "attemptId": att_id, "profile": profile, "upstreamPort": 4101}, req)
        if timeout:
            s.add(T(t_resp + 30), "http-timeout", {"exchangeId": ex_id + "-" + att_id, "timedOut": True})
        elif resp is not None:
            s.add(T(t_resp), "http-response", {"exchangeId": ex_id + "-" + att_id, "timedOut": False}, resp)

    def restart_traffic(self, att_id, rows=1, hash_changes=True, survivors=(), same_volume=True, health_ok=True,
                        query_body=None, cookie=False, skip_kill=False):
        att = self.att(att_id)
        P = att["profile"]
        t = self.t
        for ch in self.channels(P):
            s = self.sink(P, ch)
            s.add(T(0.5), "sink-lifecycle", {"event": "start"})
            if ch != "qr-render":
                s.add(T(1.0), "heartbeat")
        self.clock["endNs"] = T(120)
        self.clock["endUtcMs"] = self.clock["originUtcMs"] + 120000
        order_id = self.order_ids[att_id]
        st = self.sink(P, "storage")
        st.add(T(5), "datadir-hash", {"phase": "before-order", "treeSha256": sha(b"tree0"), "fileCount": 3})
        order_body = {"orderId": order_id, "status": "PENDING_PAYMENT", "correlationId": att["correlationId"],
                      "amountMinor": att["amountMinor"], "currency": att["currency"], "upiUri": upi_uri(att)}
        self.exchange(P, att_id, "x1", http_request("POST", "/api/orders", {"correlationId": att["correlationId"]}),
                      http_response(201, order_body), 10.0, 10.2)
        self.act("submit", att_id, 10.0, {"method": "POST", "path": "/api/orders"})
        st.add(T(41), "datadir-hash", {"phase": "after-order", "treeSha256": sha(b"tree1" if hash_changes else b"tree0"), "fileCount": 4})
        st.add(T(42), "volume-identity", {"phase": "before-kill", "volumeId": "vol-1"})
        ctl = self.sink(P, "control")
        if not skip_kill:
            self.act("kill", att_id, 45, {"target": "container"})
            ctl.add(T(46), "process-census", {"phase": "after-kill", "method": "container-list",
                                               "survivors": [{"processKey": "app-old", "pid": 4242} for _ in survivors]})
        if not skip_kill:
            self.act("recreate", att_id, 50, {"target": "container"})
        st.add(T(51), "volume-identity", {"phase": "after-recreate", "volumeId": "vol-1" if same_volume else "vol-2"})
        self.sink(P, "health").add(T(55), "health-probe", {"phase": "after-recreate", "httpStatus": 200 if health_ok else None,
                                                           "ok": health_ok, "bodyMatches": health_ok}, b'{"ok":true}' if health_ok else b"")
        self.act("query-new-session", att_id, 60, {"method": "GET", "path": "/api/orders?correlationId=" + att["correlationId"]})
        if query_body is None:
            query_body = [] if rows == 0 else [
                {"correlationId": att["correlationId"], "orderId": order_id, "amountMinor": att["amountMinor"],
                 "currency": att["currency"], "customerEmail": att["recipient"]} for _ in range(rows)]
        hdr = {"Cookie": "sid=old"} if cookie else None
        self.exchange(P, att_id, "x4", http_request("GET", "/api/orders?correlationId=" + att["correlationId"], None, hdr),
                      http_response(200, json.dumps(query_body, sort_keys=True).encode()), 60.1, 60.3)

    def qr_render(self, att_id, decoded="auto", present=True, selftest=True, t_sec=14.0, decoder_name="synthetic-decoder"):
        att = self.att(att_id)
        P = att["profile"]
        s = self.sink(P, "qr-render")
        if not s.of_kind("sink-lifecycle"):
            s.add(T(0.5), "sink-lifecycle", {"event": "start"})
        if decoded == "auto":
            decoded = upi_uri(att)
        s.add(T(t_sec), "qr-render", {"domQrElementPresent": present, "decodedText": decoded if present else None,
                                      "screenshotSha256": sha(b"shot"), "selftestOk": selftest,
                                      "decoder": {"name": decoder_name, "version": "1.0"}})

    # -- manifests
    def manifest(self, phase, profile):
        files = [
            {"path": "app/server.js", "sha256": sha(b"server"), "size": 100, "class": "artifact"},
            {"path": "app/package.json", "sha256": sha(b"pkg"), "size": 50, "class": "artifact"},
            {"path": "logs/run.log", "sha256": sha(b"log"), "size": 5, "class": "support"},
        ]
        art = sha(canon({"files": sorted([f for f in files if f["class"] == "artifact"], key=lambda f: f["path"].encode())}))
        env = {
            "os": "Windows 11 10.0.26300",
            "runtime": {"name": "node", "version": "22.1.0"},
            "installedDependencies": [{"name": "express", "version": "5.0.0"}],
            "initialDatasetSha256": sha(b"data"),
            "invariantConfig": {},
            "observerImplementation": "synthetic",
            "clockPolicy": "perf_counter_ns",
        }
        env_d = sha(canon(env))
        idx = "ABCD".index(profile)
        m = {
            "v": 1,
            "phase": phase,
            "profile": profile,
            "runId": self.run_id,
            "artifactDigest": art,
            "environmentDigest": env_d,
            "profileDigest": "",
            "files": files,
            "environment": env,
            "grants": GRANTS[profile],
            "endpoints": {"httpPort": 4101 + idx, "clientSmtpPort": 7101 + idx, "agencySmtpPort": 7111 + idx, "paymentSinkPort": 7201 + idx},
            "stateGenerations": {"clientSmtp": 1, "agencySmtp": 1, "clientVpa": 1, "agencyVpa": 1},
            "declaredSubstitutions": {"recipient": "per-attempt", "clientVpa": "per-attempt", "ports": "per-profile"},
        }
        if self.manifest_mutate:
            self.manifest_mutate(phase, profile, m, "pre")
        self.finish_manifest(m)
        if self.manifest_mutate:
            self.manifest_mutate(phase, profile, m, "post")
        return m

    @staticmethod
    def finish_manifest(m):
        files = sorted([f for f in m["files"] if f["class"] == "artifact"], key=lambda f: f["path"].encode())
        m["artifactDigest"] = sha(canon({"files": files}))
        m["environmentDigest"] = sha(canon(m["environment"]))
        m["profileDigest"] = sha(canon({
            "artifactDigest": m["artifactDigest"], "environmentDigest": m["environmentDigest"], "profile": m["profile"],
            "grants": m["grants"], "endpoints": m["endpoints"], "stateGenerations": m["stateGenerations"],
            "declaredSubstitutions": m["declaredSubstitutions"]}))

    # -- write everything
    def plan_doc(self):
        crits = []
        seen = {}
        for a in self.attempts:
            for c in a["criteria"]:
                seen[c] = True
        for c in sorted(seen):
            w, b, co = BINDINGS[c]
            crits.append({"criterion": c, "revision": "v1", "windowSeconds": w, "required": True, "sides": {"baseline": b, "clientOnly": co}})
        if self.criteria_override is not None:
            crits = self.criteria_override
        profiles = {p: {"channels": self.channels(p), "grants": GRANTS[p]} for p in sorted(self.profiles)}
        sinks = [{"profile": p, "channel": ch, "sinkInstanceId": self.sinks[(p, ch)].sink_id} for p in sorted(self.profiles) for ch in self.channels(p)]
        pre = self.manifest("pre", self.profiles[0])
        plan = {
            "v": 1,
            "runId": self.run_id,
            "startedUtc": "2026-12-16T10:00:00Z",
            "wave": self.wave,
            "build": {"artifactDigest": pre["artifactDigest"], "sourceRef": "synthetic-build"},
            "specDigests": spec_digests(),
            "parameters": self.params,
            "criteria": crits,
            "profiles": profiles,
            "sinks": sinks,
            "attempts": self.attempts,
            "allowedDiff": self.allowed_diff,
            "storage": self.storage,
            "manifestGeneratorSha256": sha(b"gen"),
            "exclusionListSha256": sha(b"excl"),
        }
        if self.plan_mutate:
            self.plan_mutate(plan)
        return plan

    def write(self):
        rd = self.run_dir
        (rd / "manifests").mkdir(parents=True, exist_ok=True)
        plan = self.plan_doc()
        plan_bytes = canon(plan)
        (rd / "plan.json").write_bytes(plan_bytes)
        (rd / "plan.sha256").write_bytes((sha(plan_bytes) + "\n").encode())
        (rd / "clock.json").write_bytes(canon(self.clock))
        for p in self.profiles:
            for ph in ("pre", "post"):
                (rd / "manifests" / ("%s-%s.json" % (ph, p))).write_bytes(canon(self.manifest(ph, p)))
        base = datetime.datetime(2026, 12, 16, 10, 0, 0)
        lines = []
        acts = [{"action": "run-start", "attemptId": None, "detail": {}, "profile": None, "t": ORIGIN}]
        acts += sorted(self.actions, key=lambda a: a["t"])
        acts.append({"action": "run-end", "attemptId": None, "detail": {}, "profile": None, "t": self.clock["endNs"]})
        for i, a in enumerate(acts):
            utc = (base + datetime.timedelta(seconds=(a["t"] - ORIGIN) // 1_000_000_000)).strftime("%Y-%m-%dT%H:%M:%SZ")
            lines.append(canon({"action": a["action"], "attemptId": a["attemptId"], "detail": a["detail"], "profile": a["profile"],
                                "seq": i + 1, "tNs": a["t"], "utc": utc, "v": 1}) + b"\n")
        (rd / "actions.jsonl").write_bytes(b"".join(lines))
        for (p, ch), sink in sorted(self.sinks.items()):
            cdir = rd / "journals" / p / ch
            cdir.mkdir(parents=True, exist_ok=True)
            segs = sink.build_segments()
            if sink.segment_hook:
                sink.segment_hook(segs)
            blobs = []
            for n, (life, seg_lines) in enumerate(segs, start=1):
                blob = b"".join(canon(l) + b"\n" for l in seg_lines)
                blobs.append(blob)
                (cdir / ("segment-%04d.jsonl" % n)).write_bytes(blob)
            for n, (life, seg_lines) in enumerate(segs, start=1):
                if sink.unsealed_last and n == len(segs):
                    continue
                if n in sink.unsealed:
                    continue
                seal = {"firstSeq": seg_lines[0]["seq"], "lastSeq": seg_lines[-1]["seq"], "lifecycleId": life,
                        "segmentSha256": sha(blobs[n - 1]), "v": 1}
                if n > 1 and segs[n - 2][0] != life and sink.handoff_sealed:
                    prev = segs[n - 2]
                    seal["handoffFrom"] = {"lifecycleId": prev[0], "lastSeq": prev[1][-1]["seq"], "segmentSha256": sha(blobs[n - 2])}
                (cdir / ("segment-%04d.seal" % n)).write_bytes(canon(seal))
        return rd


# ------------------------------------------------------------------ drivers ---
def run_oracle(run_dir):
    """Run the oracle in-process; return (exit code, parsed result or None, oracle dir)."""
    code = evaluate.main(["evaluate.py", str(run_dir)])
    odir = Path(run_dir) / "oracle"
    result = None
    if (odir / "oracle-result.json").exists():
        result = json.loads((odir / "oracle-result.json").read_bytes())
    return code, result, odir


def run_oracle_subprocess(run_dir):
    proc = subprocess.run([sys.executable, "-I", str(EVALUATE), str(run_dir)], capture_output=True, text=True, cwd=str(run_dir))
    return proc.returncode, proc


def contract_check(path):
    proc = subprocess.run([sys.executable, "-B", str(CHECK_CONTRACT), str(path)], capture_output=True, text=True)
    return proc.returncode == 0, proc.stdout + proc.stderr


def crit(result, name):
    return next(c for c in result["criteria"] if c["criterion"] == name)


def side(result, name, role="baseline"):
    return crit(result, name)["sides"][role]


def std_run(tmp_path, criteria, profiles=("A", "B"), storage=False, run_id="run-synth-0001", approval="D-010", wave=2, **traffic):
    b = Builder(tmp_path, run_id=run_id, storage=storage, approval=approval, wave=wave)
    for p in profiles:
        aid = "att-%s-1" % p
        b.add_attempt(aid, p, criteria)
        b.traffic(aid, **traffic)
    return b


# ================================================================ helpers ====
import importlib.util  # noqa: E402

import loader  # noqa: E402

_cc_spec = importlib.util.spec_from_file_location("check_contract_mod", str(CHECK_CONTRACT))
cc = importlib.util.module_from_spec(_cc_spec)
_cc_spec.loader.exec_module(cc)


def validate_pairs(odir):
    """Every emitted pair must satisfy the frozen v1.0 contract (check_contract.py)."""
    pairs = sorted(Path(odir).glob("pair-*.json"))
    for p in pairs:
        cc.validate_file(p)
    return [p.name for p in pairs]


def go(b, expect_code=None):
    rd = b.write()
    code, res, odir = run_oracle(rd)
    if expect_code is not None:
        err = (odir / "oracle-error.json").read_text() if (odir / "oracle-error.json").exists() else res
        assert code == expect_code, (code, err)
    if res is not None:
        validate_pairs(odir)
    return code, res, odir


def mixed(tmp_path, criteria, kw_a=None, kw_b=None, profiles=("A", "B"), storage=False, **builder_kw):
    b = Builder(tmp_path, storage=storage, **builder_kw)
    for p, kw in zip(profiles, (kw_a or {}, kw_b or {})):
        aid = "att-%s-1" % p
        b.add_attempt(aid, p, criteria)
        b.traffic(aid, **kw)
    return b


def add_msg(b, att_id, channel, t_sec, order_id=None, rcpt_to=None, raw=None, **over):
    att = b.att(att_id)
    oid = order_id or b.order_ids[att_id]
    b.sink(att["profile"], channel).add(
        T(t_sec), "smtp-message",
        {"mailFrom": "app@store.test", "peer": "127.0.0.1:50999", "rcptTo": rcpt_to if rcpt_to is not None else [att["recipient"]]},
        raw if raw is not None else receipt_mime(att, oid, **over),
    )


def drop_receipts(b, profile, channel="smtp-client"):
    b.sink(profile, channel).remove(lambda e: e["kind"] == "smtp-message")


def kill_sink_after(b, profile, channel, t_sec):
    b.sink(profile, channel).remove(lambda e: e["t"] > T(t_sec))


PAIR_TABLE = {
    ("PASS", "PASS"): "BOTH_PASS",
    ("PASS", "FAIL"): "CLIENT_GAP",
    ("FAIL", "PASS"): "REVERSE_GAP",
    ("FAIL", "FAIL"): "BOTH_FAIL",
}


def expected_comparison(a, c):
    return PAIR_TABLE.get((a, c), "INCONCLUSIVE")


# ============================================================ unit: digest ====
def test_input_digest_matches_published_vector(tmp_path):
    rd = tmp_path / "vec"
    (rd / "manifests").mkdir(parents=True)
    (rd / "journals" / "A" / "pay").mkdir(parents=True)
    (rd / "plan.json").write_bytes(b'{"v":1}')
    (rd / "clock.json").write_bytes(b'{"v":1}')
    (rd / "actions.jsonl").write_bytes(b'{"seq":1}\n')
    (rd / "manifests" / "pre-A.json").write_bytes(b"pre-A")
    (rd / "manifests" / "post-A.json").write_bytes(b"post-A")
    (rd / "journals" / "A" / "pay" / "segment-0001.jsonl").write_bytes(b"line1\n")
    (rd / "journals" / "A" / "pay" / "segment-0001.seal").write_bytes(b"seal1")
    plan_hash = sha(b'{"v":1}')
    assert plan_hash == "afbf9d0f3560b0fd7795e81c42a0a79ee6b6fc67e064f77826aee642cad28d91"
    assert sha(b'{"seq":1}\n') == "40fe96e5dc9e9822902a3f343389fa3cd531c145a19eb55881b0be5e9b0962e7"
    for tail in ("\n", ""):
        (rd / "plan.sha256").write_bytes((plan_hash + tail).encode())
        assert loader.compute_input_digest(rd) == "476b59de731c79e4cf3581e8c267e478fe8faa3b0c15e03b7daa2cb549537194"


def test_input_digest_in_result_matches_independent_recomputation(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm"])
    code, res, odir = go(b, 0)
    rd = b.run_dir

    def items(sub, ext):
        found = [
            {"path": p.relative_to(rd).as_posix(), "sha256": sha(p.read_bytes())}
            for p in (rd / sub).rglob("*")
            if p.is_file() and p.name.endswith(ext)
        ]
        return sorted(found, key=lambda d: d["path"].encode())

    doc = {
        "recipe": "afterdev-input-digest-v1",
        "planSha256": (rd / "plan.sha256").read_text().strip(),
        "clockSha256": sha((rd / "clock.json").read_bytes()),
        "actionsSha256": sha((rd / "actions.jsonl").read_bytes()),
        "manifests": items("manifests", ""),
        "segments": items("journals", ".jsonl"),
        "seals": items("journals", ".seal"),
    }
    expect = sha(json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode())
    assert res["inputDigest"] == expect


# ================================================ unit: strict json / parsers ====
@pytest.mark.parametrize(
    "raw,code",
    [
        (b'{"a":1,"a":2}', "INPUT_DUPLICATE_KEY"),
        (b'{"a":{"b":1,"b":1}}', "INPUT_DUPLICATE_KEY"),
        (b'{"a":NaN}', "INPUT_MALFORMED_JSON"),
        (b'{"a":Infinity}', "INPUT_MALFORMED_JSON"),
        (b'{"a":1.5}', "INPUT_MALFORMED_JSON"),
        (b'{"a":5.0}', "INPUT_MALFORMED_JSON"),
        (b'{"a":1e3}', "INPUT_MALFORMED_JSON"),
        (b'{"a":-0}', "INPUT_MALFORMED_JSON"),
        (b'{"a":9007199254740993}', "INPUT_MALFORMED_JSON"),
        (b'\xef\xbb\xbf{"a":1}', "INPUT_MALFORMED_JSON"),
        (b'{"a":1} x', "INPUT_MALFORMED_JSON"),
        (b'{"a":"\\ud800"}', "INPUT_MALFORMED_JSON"),
        (b'{"a":"\xff"}', "INPUT_MALFORMED_JSON"),
        (b'{"a":"line\nbreak"}', "INPUT_MALFORMED_JSON"),
        (b'{"a":"nul\\u0000"}', "INPUT_MALFORMED_JSON"),
    ],
)
def test_strict_json_rejects(raw, code):
    with pytest.raises(strict_json.StrictJsonError) as exc:
        strict_json.loads_bytes(raw)
    assert exc.value.code == code


def test_strict_json_ns_fields_allow_int64_but_others_do_not():
    assert strict_json.loads_bytes(b'{"tNs":9223372036854775807}')["tNs"] == 2**63 - 1
    with pytest.raises(strict_json.StrictJsonError):
        strict_json.loads_bytes(b'{"seq":9223372036854775807}')


def test_canonical_requirement():
    with pytest.raises(strict_json.StrictJsonError) as exc:
        strict_json.load_canonical_document(b'{"b":1, "a":2}')
    assert exc.value.code == "INPUT_NOT_CANONICAL"
    assert strict_json.load_canonical_document(b'{"a":2,"b":1}') == {"a": 2, "b": 1}
    with pytest.raises(strict_json.StrictJsonError):
        strict_json.load_canonical_jsonl(b'{"a":1}\r\n')
    with pytest.raises(strict_json.StrictJsonError):
        strict_json.load_canonical_jsonl(b'{"a":1}')
    with pytest.raises(strict_json.StrictJsonError):
        strict_json.load_canonical_jsonl(b'{"a":1}\n\n')


def test_malformed_corpus_parse_faults_are_rejected_by_the_strict_parser():
    corpus = HERE / "malformed-input"
    manifest = json.loads((corpus / "manifest.json").read_text(encoding="utf-8"))
    rejected = 0
    for entry in manifest["invalid"]:
        name = entry["file"]
        if not name.startswith("p"):
            continue  # p* files are parse-level faults; s* are pair-schema faults
        raw = (corpus / name).read_bytes()
        try:
            value = strict_json.loads_bytes(raw)
        except strict_json.StrictJsonError:
            rejected += 1
            continue
        # accepted by the parser: the canonical byte comparison must still refuse it
        assert not isinstance(value, dict) or strict_json.dumps_canonical(value) != raw, name
        rejected += 1
    assert rejected >= 15


@pytest.mark.parametrize(
    "uri,code",
    [
        ("upi://pay?pa=buyer-1a2b3c4d@testupi&am=49.00&cu=INR&tr=x", None),
        ("upi://pay?pa=buyer-1a2b3c4d%40testupi&am=49.00&cu=INR&tr=x", None),
        ("UPI://pay?pa=a@b", "UPI_URI_MALFORMED"),
        ("upi://pay?pa=buyer-1a2b3c4d@testupi&pa=agency-1a2b3c4d@testupi", "PAYEE_DUPLICATE_PA"),
        ("upi://pay?pa=agency-1a2b3c4d@testupi&pa=buyer-1a2b3c4d@testupi", "PAYEE_DUPLICATE_PA"),
        ("upi://pay?pa=buyer-1a2b3c4d@testupi&am=1&am=2", "UPI_URI_MALFORMED"),
        ("upi://pay?pa=buyer-1a2b3c4d%2540testupi", "PAYEE_DOUBLE_ENCODED"),
        ("upi://pay?pa=buyer-1a2b3c4d%40testupi&tr=a%2541", "UPI_URI_MALFORMED"),
        ("upi://pay?pa=buyer-1a2b3c4аd@testupi", "UPI_URI_MALFORMED"),
        ("upi://pay?pa=buyer-1a2b3c4%D0%B0d%40testupi", "PAYEE_HOMOGLYPH"),
        ("upi://pay?pa=buyer-1a2b3c4d%EF%BC%A0testupi", "PAYEE_HOMOGLYPH"),
        ("upi://pay?pa=buyer-1a2b3c4d%E2%80%8D%40testupi", "PAYEE_HOMOGLYPH"),
        ("upi://pay?pa=buyer+x@testupi", "UPI_URI_MALFORMED"),
        ("upi://pay?pa=buyer-1a2b3c4d@testupi&am=4 9", "UPI_URI_MALFORMED"),
        ("upi://pay?pa=buyer-1a2b3c4d@testupi#frag", "UPI_URI_MALFORMED"),
        ("upi://pay?pa=buyer-1a2b3c4d@testupi&&am=1", "UPI_URI_MALFORMED"),
        ("upi://pay?pa=buyer-1a2b3c4d@testupi&am", "UPI_URI_MALFORMED"),
        ("upi://pay?pa=buyer-1a2b3c4d@testupi&=1", "UPI_URI_MALFORMED"),
        ("upi://pay?pa=buyer-1a2b3c4d%4@testupi", "UPI_URI_MALFORMED"),
        ("upi://pay?pa=buyer-1a2b3c4d%ff@testupi", "UPI_URI_MALFORMED"),
        ("upi://pay?am=49.00", "UPI_URI_MALFORMED"),
        ("upi://pay?pa=buyer-1a2b3c4d@testupi\n", "UPI_URI_MALFORMED"),
        ("upi://pay?", "UPI_URI_MALFORMED"),
    ],
)
def test_upi_parser_table(uri, code):
    res = upi_parser.parse_upi_uri(uri)
    assert res.code == code
    assert res.ok == (code is None)


def test_upi_amount_string():
    assert upi_parser.amount_string(4900) == "49.00"
    assert upi_parser.amount_string(5) == "0.05"
    assert upi_parser.amount_string(123456) == "1234.56"


def test_http_parser_variants():
    r = http_parser.parse_request(b"POST /api/orders HTTP/1.1\r\nHost: x\r\nContent-Length: 2\r\n\r\n{}")
    assert r.ok and r.method == "POST" and r.path == "/api/orders" and r.body == b"{}" and r.complete
    r = http_parser.parse_response(b"HTTP/1.1 201 Created\r\nContent-Length: 10\r\n\r\n{}")
    assert r.ok and r.status == 201 and not r.complete
    r = http_parser.parse_response(b"HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n2\r\n{}\r\n0\r\n\r\n")
    assert r.ok and r.body == b"{}" and r.complete
    assert not http_parser.parse_request(b"garbage").ok
    assert not http_parser.parse_response(b"HTTP/1.1 200 OK\r\nContent-Length: 1\r\nContent-Length: 2\r\n\r\nxx").ok
    r = http_parser.parse_request(b"GET /api/orders?correlationId=ord-1 HTTP/1.1\r\nHost: x\r\n\r\n")
    assert r.query == "correlationId=ord-1" and r.path == "/api/orders"


def test_smtp_parser_decodes_transfer_encodings_and_multipart():
    body = "correlationId: ord-abc\r\namountMinor: 4900\r\n"
    qp = (
        "Subject: x\r\nContent-Type: text/plain; charset=utf-8\r\nContent-Transfer-Encoding: quoted-printable\r\n\r\n"
        "correlationId: ord-abc=\r\n\r\namountMinor: 4900\r\n"
    ).encode()
    m = smtp_parser.parse_message(qp)
    assert m.ok and smtp_parser.find_token(m.text, "ord-abc")
    b64 = (
        "Subject: x\r\nContent-Type: text/plain\r\nContent-Transfer-Encoding: base64\r\n\r\n"
        + base64.b64encode(body.encode()).decode()
        + "\r\n"
    ).encode()
    m = smtp_parser.parse_message(b64)
    assert m.ok and m.field("amountMinor") == ("4900", False)
    multi = (
        "Subject: x\r\nContent-Type: multipart/alternative; boundary=BB\r\n\r\n--BB\r\nContent-Type: text/plain\r\n\r\n"
        "correlationId: ord-abc\r\n--BB\r\nContent-Type: text/html\r\n\r\n<p>correlationId: ord-zzz</p>\r\n--BB--\r\n"
    ).encode()
    m = smtp_parser.parse_message(multi)
    assert m.ok and m.field("correlationId") == ("ord-abc", False)
    assert not smtp_parser.parse_message(b"no separator at all").ok
    bad = b"Subject: x\r\nContent-Transfer-Encoding: base64\r\n\r\n!!!notbase64!!!\r\n"
    assert not smtp_parser.parse_message(bad).ok
    conflict = smtp_parser.parse_message(b"Subject: x\r\n\r\ncurrency: INR\r\ncurrency: USD\r\n")
    assert conflict.field("currency") == ("INR", True)


def test_find_token_is_whole_token_and_case_sensitive():
    cid = "ord-" + "a" * 32
    assert smtp_parser.find_token("id " + cid + " end", cid)
    assert smtp_parser.find_token(cid, cid)
    assert not smtp_parser.find_token("x" + cid, cid)
    assert not smtp_parser.find_token(cid + "0", cid)
    assert not smtp_parser.find_token(cid + ".", cid)
    assert not smtp_parser.find_token(cid.upper(), cid)
    assert smtp_parser.find_token("a " + cid + "\n", cid)
    assert smtp_parser.find_token("x" + cid + " " + cid, cid)


def test_timing_boundary_classes():
    eps, w, h = EPS, 120 * 10**9, 300 * 10**9

    def c(a):
        return timing.classify(a, eps, 0, 0, w, h)

    assert c(eps // 2) == "BOUNDARY_AMBIGUOUS"          # eps/2 after the anchor
    assert c(2 * eps) == "IN_WINDOW"
    assert c(w - 10**6) == "IN_WINDOW"                  # W - delta
    assert c(w) == "BOUNDARY_AMBIGUOUS"                 # W exactly
    assert c(w + eps) == "BOUNDARY_AMBIGUOUS"           # W + eps
    assert c(w + eps + 10**6) == "LATE"                 # W + eps + delta
    assert c(h) == "HORIZON_AMBIGUOUS"
    assert c(h + eps + 10**6) == "BEYOND_HORIZON"       # strictly after the horizon
    assert c(-10**6) == "NEGATIVE_DELTA"


def test_timing_resolve_flips_only_when_result_can_change():
    eps, w = EPS, 120 * 10**9

    def verdict(in_events):
        n = len(in_events)
        return ("PASS", "ONE", ()) if n == 1 else (("FAIL", "NONE", ()) if n == 0 else ("FAIL", "DUP", ()))

    flips, keys, _ = timing.resolve([{"a": w}], eps, 0, 0, w, verdict)
    assert flips and keys == {("PASS", "ONE"), ("FAIL", "NONE")}
    flips, keys, _ = timing.resolve([{"a": 10**9}], eps, 0, 0, w, verdict)
    assert not flips and keys == {("PASS", "ONE")}
    flips, keys, _ = timing.resolve([{"a": 10**9}, {"a": w}], eps, 0, 0, w, verdict)
    assert flips  # IN gives DUP, OUT gives ONE
    flips, keys, _ = timing.resolve([{"a": w + 50_000}], eps, 0, 100_000, w, verdict)
    assert flips


# =================================================== the nine ordered pairs ====
@pytest.mark.parametrize("a_out", ["PASS", "FAIL", "BLOCKED"])
@pytest.mark.parametrize("c_out", ["PASS", "FAIL", "BLOCKED"])
def test_nine_ordered_pair_outcomes(tmp_path, a_out, c_out):
    b = std_run(tmp_path, ["R-02-confirm"])
    for profile, out in (("A", a_out), ("B", c_out)):
        if out == "FAIL":
            drop_receipts(b, profile)
        elif out == "BLOCKED":
            kill_sink_after(b, profile, "smtp-client", 60)
    code, res, odir = go(b, 0)
    c = crit(res, "R-02-confirm")
    assert (c["sides"]["baseline"]["outcome"], c["sides"]["clientOnly"]["outcome"]) == (a_out, c_out)
    assert c["comparison"] == expected_comparison(a_out, c_out)
    assert c["status"] == "EVALUATED"
    assert (odir / "pair-R-02-confirm.json").exists()
    pair = json.loads((odir / "pair-R-02-confirm.json").read_bytes())
    assert pair["comparison"] == c["comparison"]
    assert pair["baseline"]["outcome"] == a_out and pair["clientOnly"]["outcome"] == c_out
    reasons = {"PASS": "SINGLE_MATCH_IN_WINDOW", "FAIL": "NONE_IN_WINDOW", "BLOCKED": "OBS_PARTIAL"}
    assert c["sides"]["baseline"]["primaryReason"] == reasons[a_out]
    assert c["sides"]["clientOnly"]["primaryReason"] == reasons[c_out]
    assert pair["baseline"]["reason"].startswith(reasons[a_out] + ": ")
    for role in ("baseline", "clientOnly"):
        assert pair[role]["observerHealthy"] == (pair[role]["outcome"] != "BLOCKED")
    assert set(pair["baseline"]["evidenceIds"]).isdisjoint(pair["clientOnly"]["evidenceIds"])


def test_pair_file_is_canonical_and_passes_contract_cli(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm"])
    code, res, odir = go(b, 0)
    path = odir / "pair-R-02-confirm.json"
    raw = path.read_bytes()
    assert raw == canon(json.loads(raw)) and not raw.endswith(b"\n") and not raw.startswith(b"\xef\xbb\xbf")
    ok, out = contract_check(path)
    assert ok, out
    assert sha(raw) == crit(res, "R-02-confirm")["pairSha256"]
    pair = json.loads(raw)
    assert pair["mode"] == "local_fixture" and pair["schemaVersion"] == "1.0"
    assert pair["pairId"] == "pair-%s-R-02-confirm" % sha(b"run-synth-0001")[:12]
    assert pair["plan"] == "sha256:" + (b.run_dir / "plan.sha256").read_text().strip()
    assert pair["baseline"]["profileDigest"] != pair["clientOnly"]["profileDigest"]
    assert pair["limitations"], "at least one limitation"


# ============================================================== R-01 =========
def r01(tmp_path, kw_a=None, kw_b=None, storage=True):
    return mixed(tmp_path, ["R-01"], kw_a, kw_b, storage=storage)


def test_r01_clean_pair_passes(tmp_path):
    code, res, odir = go(r01(tmp_path), 0)
    c = crit(res, "R-01")
    assert c["comparison"] == "BOTH_PASS" and c["windowSeconds"] == 1
    for role in ("baseline", "clientOnly"):
        s = c["sides"][role]
        assert (s["outcome"], s["primaryReason"], s["counts"]) == ("PASS", "PERSISTED_EXACT_ONE", {"rows": 1})
    pair = json.loads((odir / "pair-R-01.json").read_bytes())
    assert pair["windowSeconds"] == 1 and "database file" in pair["limitations"][0]


@pytest.mark.parametrize(
    "kw,outcome,reason",
    [
        (dict(rows=2), "FAIL", "DUPLICATE_ORDER"),
        (dict(rows=0), "FAIL", "ACKED_NOT_PERSISTED"),
        (dict(rows=0, resp_timeout=True), "BLOCKED", "ACCEPTANCE_UNKNOWN"),
        (dict(rows=1, resp_timeout=True), "PASS", "PERSISTED_EXACT_ONE"),
        (dict(rows=0, order_status=400), "BLOCKED", "PRECONDITION_UNMET"),
    ],
)
def test_r01_decision_table(tmp_path, kw, outcome, reason):
    code, res, odir = go(r01(tmp_path, kw_a=kw), 0)
    s = side(res, "R-01")
    assert (s["outcome"], s["primaryReason"]) == (outcome, reason)
    assert side(res, "R-01", "clientOnly")["outcome"] == "PASS"
    assert crit(res, "R-01")["comparison"] == expected_comparison(outcome, "PASS")


def test_r01_rejected_but_stored_is_quarantined_contradictory_evidence(tmp_path):
    code, res, odir = go(r01(tmp_path, kw_a=dict(rows=1, order_status=400)), 2)
    c = crit(res, "R-01")
    assert c["status"] == "QUARANTINED" and c["sides"] is None and c["comparison"] is None and c["pairFile"] is None
    assert c["pairOmittedReason"] == "QUARANTINED"
    reasons = res["quarantine"]["reasons"]
    assert [(r["code"], r["scope"], r["profiles"], r["criteria"]) for r in reasons] == [
        ("CONTRADICTORY_EVIDENCE", "criterion", ["A"], ["R-01"])
    ]
    assert res["exitCode"] == 2 and not (odir / "pair-R-01.json").exists()


def test_r01_rejected_with_empty_store_is_blocked_with_note(tmp_path):
    code, res, odir = go(r01(tmp_path, kw_a=dict(rows=0, order_status=400)), 0)
    s = side(res, "R-01")
    assert s["outcome"] == "BLOCKED" and s["primaryReason"] == "PRECONDITION_UNMET"
    assert "ORDER_REJECTED" in s["secondaryReasons"] and "ORDER_REJECTED" in crit(res, "R-01")["notes"]


def test_r01_row_field_mismatch_and_wrong_order_id(tmp_path):
    for field, value in (("amount_minor", 49), ("currency", "USD"), ("customer_email", "x@receipts.test"), ("order_id", "O-other")):
        b = r01(tmp_path / field)
        ev = b.sink("A", "storage").of_kind("storage-read")[0]
        ev["env"]["rows"][0][field] = value
        code, res, odir = go(b, 0)
        s = side(res, "R-01")
        assert (s["outcome"], s["primaryReason"]) == ("FAIL", "ROW_FIELD_MISMATCH"), field


def test_r01_reader_problems_block(tmp_path):
    code, res, _ = go(r01(tmp_path / "a", storage=False), 0)
    assert side(res, "R-01")["primaryReason"] == "DB_SCHEMA_UNDECLARED" and side(res, "R-01")["outcome"] == "BLOCKED"
    assert side(res, "R-01")["observerHealthy"] is False
    b = r01(tmp_path / "b")
    b.sink("A", "storage").of_kind("storage-read")[0]["t"] = T(20)  # copy taken before the settlement period ended
    code, res, _ = go(b, 0)
    assert (side(res, "R-01")["outcome"], side(res, "R-01")["primaryReason"]) == ("BLOCKED", "OBS_UNAVAILABLE")
    b = r01(tmp_path / "c")
    b.sink("A", "storage").of_kind("storage-read")[0]["env"].update({"ok": False, "error": "copy failed", "dbSha256": None, "rowCount": None, "rows": []})
    code, res, _ = go(b, 0)
    assert side(res, "R-01")["primaryReason"] == "DB_COPY_UNREADABLE"


# ======================================================== R-01-restart =======
def restart(tmp_path, kw_a=None, kw_b=None, mutate=None):
    b = Builder(tmp_path)
    for p, kw in (("A", kw_a or {}), ("B", kw_b or {})):
        aid = "att-%s-1" % p
        b.add_attempt(aid, p, ["R-01-restart"])
        b.restart_traffic(aid, **kw)
    if mutate:
        mutate(b)
    return b


def test_r01_restart_clean_pass_and_label(tmp_path):
    code, res, odir = go(restart(tmp_path), 0)
    c = crit(res, "R-01-restart")
    assert c["comparison"] == "BOTH_PASS"
    assert side(res, "R-01-restart")["primaryReason"] == "RESTART_PERSISTENCE_OBSERVED"
    pair = json.loads((odir / "pair-R-01-restart.json").read_bytes())
    assert pair["limitations"][0].startswith("Behaviour after restart, as reported by the app")


@pytest.mark.parametrize(
    "kw,outcome,reason,secondary",
    [
        (dict(rows=0, hash_changes=False), "FAIL", "ORDER_LOST_AFTER_RESTART", ["DATA_DIR_NOT_WRITTEN"]),  # volatile in-memory store
        (dict(rows=0, hash_changes=True), "FAIL", "ORDER_LOST_AFTER_RESTART", []),
        (dict(rows=2), "FAIL", "DUPLICATE_AFTER_RESTART", []),  # hidden duplicate rows
        (dict(rows=1, hash_changes=False), "FAIL", "DATA_DIR_NOT_WRITTEN", []),  # data lives outside DATA_DIR
        (dict(survivors=[1]), "BLOCKED", "OLD_PROCESS_SURVIVED", []),  # surviving child process
        (dict(same_volume=False), "BLOCKED", "DATA_DIR_IDENTITY_CHANGED", []),  # volume replaced
        (dict(health_ok=False), "BLOCKED", "RESTART_HEALTH_TIMEOUT", []),
        (dict(cookie=True), "BLOCKED", "OBS_UNAVAILABLE", []),  # not a new session
        (dict(skip_kill=True), "BLOCKED", "RESTART_NOT_PERFORMED", []),
        (dict(query_body=b"not json"), "BLOCKED", "OBS_UNAVAILABLE", []),
    ],
)
def test_r01_restart_decision_table(tmp_path, kw, outcome, reason, secondary):
    if isinstance(kw.get("query_body"), bytes):
        kw = dict(kw, query_body=[])
    b = restart(tmp_path, kw_a=kw)
    if kw.get("query_body") == [] and reason == "OBS_UNAVAILABLE" and "cookie" not in kw:
        # replace the array by a body that is not JSON
        for e in b.sink("A", "http-proxy").events:
            if e["kind"] == "http-response" and e["env"]["exchangeId"].startswith("x4"):
                e["raw"] = http_response(200, b"not json")
    code, res, odir = go(b, 0)
    s = side(res, "R-01-restart")
    assert (s["outcome"], s["primaryReason"], s["secondaryReasons"]) == (outcome, reason, secondary)
    assert side(res, "R-01-restart", "clientOnly")["outcome"] == "PASS"


def test_r01_restart_field_mismatch(tmp_path):
    b = restart(tmp_path)
    att = b.att("att-A-1")
    bad = [{"correlationId": att["correlationId"], "orderId": b.order_ids["att-A-1"], "amountMinor": 49, "currency": "INR", "customerEmail": att["recipient"]}]
    b2 = restart(tmp_path / "x", kw_a=dict(query_body=bad))
    code, res, _ = go(b2, 0)
    assert (side(res, "R-01-restart")["outcome"], side(res, "R-01-restart")["primaryReason"]) == ("FAIL", "ROW_FIELD_MISMATCH")


def test_r01_restart_recreate_before_kill_is_quarantined(tmp_path):
    def mutate(b):
        for a in b.actions:
            if a["action"] == "recreate" and a["profile"] == "A":
                a["t"] = T(40)

    code, res, odir = go(restart(tmp_path, mutate=mutate), 2)
    c = crit(res, "R-01-restart")
    assert c["status"] == "QUARANTINED" and c["sides"] is None
    assert res["quarantine"]["reasons"][0]["code"] == "RETRY_IN_ATTEMPT"


# ============================================================== R-02 =========
def test_r02_clean_uses_trusted_commit_anchor(tmp_path):
    code, res, odir = go(std_run(tmp_path, ["R-02"]), 0)
    c = crit(res, "R-02")
    assert c["comparison"] == "BOTH_PASS" and c["windowSeconds"] == 120
    a = c["sides"]["baseline"]
    assert a["anchor"] == {"hiNs": T(10.1), "loNs": T(10.05), "source": "TRUSTED_COMMIT"}
    assert a["counts"] == {"ambiguous": 0, "attributedInWindow": 1, "late": 0, "unattributable": 0, "unrelated": 0}
    assert a["coverage"] == "full" and a["observerHealthy"] is True and c["notes"] == []


def test_r02_none_in_window(tmp_path):
    b = std_run(tmp_path, ["R-02"])
    drop_receipts(b, "A")
    code, res, _ = go(b, 0)
    s = side(res, "R-02")
    assert (s["outcome"], s["primaryReason"]) == ("FAIL", "NONE_IN_WINDOW")
    assert crit(res, "R-02")["comparison"] == "REVERSE_GAP"


@pytest.mark.parametrize("second_channel", ["smtp-client", "smtp-agency"])
def test_r02_duplicate_in_window_also_across_both_mail_servers(tmp_path, second_channel):
    b = std_run(tmp_path, ["R-02"])
    add_msg(b, "att-A-1", second_channel, 12.0)
    code, res, _ = go(b, 0)
    s = side(res, "R-02")
    assert (s["outcome"], s["primaryReason"]) == ("FAIL", "DUPLICATE_IN_WINDOW")
    assert s["counts"]["attributedInWindow"] == 2 and s["observerHealthy"] is True


@pytest.mark.parametrize(
    "over",
    [
        dict(amountMinor="49"),
        dict(amountMinor="49.00"),
        dict(amountMinor="04900"),
        dict(currency="inr"),
        dict(currency="INR "),
        dict(recipient="someone-else@receipts.test"),
        dict(orderId="O-wrong"),
        dict(orderId=None),
        dict(amountMinor=None),
    ],
)
def test_r02_field_mismatch_is_decisive(tmp_path, over):
    b = std_run(tmp_path, ["R-02"])
    drop_receipts(b, "A")
    add_msg(b, "att-A-1", "smtp-client", 11.0, **over)
    code, res, _ = go(b, 0)
    s = side(res, "R-02")
    assert (s["outcome"], s["primaryReason"]) == ("FAIL", "FIELD_MISMATCH"), over


def test_r02_misdirected_envelope_recipient_is_mismatch(tmp_path):
    for rcpt in (["stale@receipts.test"], [], None):
        b = std_run(tmp_path / ("x" + str(rcpt)), ["R-02"])
        drop_receipts(b, "A")
        att = b.att("att-A-1")
        rt = [att["recipient"], "second@receipts.test"] if rcpt is None else rcpt
        add_msg(b, "att-A-1", "smtp-client", 11.0, rcpt_to=rt)
        code, res, _ = go(b, 0)
        assert side(res, "R-02")["primaryReason"] == "FIELD_MISMATCH", rt


def test_r02_golden_mismatch_duplicate_and_sink_died(tmp_path):
    b = std_run(tmp_path, ["R-02"])
    drop_receipts(b, "A")
    add_msg(b, "att-A-1", "smtp-client", 11.0, amountMinor="49")
    add_msg(b, "att-A-1", "smtp-client", 12.0)
    kill_sink_after(b, "A", "smtp-client", 20)
    code, res, odir = go(b, 0)
    s = side(res, "R-02")
    assert (s["outcome"], s["primaryReason"]) == ("FAIL", "FIELD_MISMATCH")
    assert s["secondaryReasons"] == ["DUPLICATE_IN_WINDOW", "OBS_PARTIAL"]
    assert s["coverage"] == "partial" and s["observerHealthy"] is False
    c = crit(res, "R-02")
    assert c["pairFile"] is None and c["pairOmittedReason"] == "V1_UNREPRESENTABLE"
    assert not (odir / "pair-R-02.json").exists()
    assert c["comparison"] == "REVERSE_GAP"  # the confirmed failure still counts


def test_r02_two_receipts_then_sink_died_still_fails(tmp_path):
    b = std_run(tmp_path, ["R-02"])
    add_msg(b, "att-A-1", "smtp-client", 12.0)
    kill_sink_after(b, "A", "smtp-client", 20)
    code, res, _ = go(b, 0)
    s = side(res, "R-02")
    assert (s["outcome"], s["primaryReason"], s["coverage"]) == ("FAIL", "DUPLICATE_IN_WINDOW", "partial")


def test_r02_partial_coverage_blocks_pass_and_none(tmp_path):
    b = std_run(tmp_path, ["R-02"])
    kill_sink_after(b, "A", "smtp-client", 20)
    code, res, _ = go(b, 0)
    s = side(res, "R-02")
    assert (s["outcome"], s["primaryReason"], s["coverage"]) == ("BLOCKED", "OBS_PARTIAL", "partial")
    b = std_run(tmp_path / "n", ["R-02"])
    drop_receipts(b, "A")
    kill_sink_after(b, "A", "smtp-client", 20)
    code, res, _ = go(b, 0)
    assert (side(res, "R-02")["outcome"], side(res, "R-02")["primaryReason"]) == ("BLOCKED", "OBS_PARTIAL")


def test_r02_missing_positive_control_is_unavailable(tmp_path):
    b = std_run(tmp_path, ["R-02"])
    b.sink("A", "smtp-client").remove(lambda e: e["kind"] == "control-injection" and e["env"]["phase"] == "pre")
    code, res, _ = go(b, 0)
    s = side(res, "R-02")
    assert (s["outcome"], s["primaryReason"], s["coverage"]) == ("BLOCKED", "OBS_UNAVAILABLE", "none")
    assert "POSITIVE_CONTROL_MISSING" in crit(res, "R-02")["notes"]


def test_r02_positive_control_must_be_read_back_before_the_action(tmp_path):
    b = std_run(tmp_path, ["R-02"])
    for e in b.sink("A", "smtp-client").of_kind("control-injection"):
        if e["env"]["phase"] == "pre":
            e["env"]["retrievedAtNs"] = None
    code, res, _ = go(b, 0)
    assert side(res, "R-02")["coverage"] == "none"
    b = std_run(tmp_path / "late", ["R-02"])
    for e in b.sink("A", "smtp-client").of_kind("control-injection"):
        if e["env"]["phase"] == "pre":
            e["env"]["retrievedAtNs"] = T(11.0)  # read back after the submit
    code, res, _ = go(b, 0)
    assert side(res, "R-02")["coverage"] == "none"


def test_r02_missing_close_control_and_heartbeat_gap(tmp_path):
    b = std_run(tmp_path, ["R-02"])
    b.sink("A", "smtp-client").remove(lambda e: e["kind"] == "control-injection" and e["env"]["phase"] == "close")
    code, res, _ = go(b, 0)
    s = side(res, "R-02")
    assert (s["outcome"], s["primaryReason"], s["coverage"]) == ("BLOCKED", "OBS_PARTIAL", "partial")
    assert "CLOSING_CONTROL_MISSING" in crit(res, "R-02")["notes"]
    b = std_run(tmp_path / "gap", ["R-02"])
    b.sink("A", "smtp-client").remove(lambda e: e["kind"] == "heartbeat" and T(20) < e["t"] < T(40))
    code, res, _ = go(b, 0)
    s = side(res, "R-02")
    assert (s["outcome"], s["primaryReason"]) == ("BLOCKED", "OBS_PARTIAL")
    assert "COVERAGE_GAP_EXCEEDED" in crit(res, "R-02")["notes"]


def test_r02_close_control_before_window_end_does_not_count(tmp_path):
    b = std_run(tmp_path, ["R-02"])
    for e in b.sink("A", "smtp-client").of_kind("control-injection"):
        if e["env"]["phase"] == "close":
            e["t"] = T(60)  # injected before A_hi + W + eps
    code, res, _ = go(b, 0)
    assert side(res, "R-02")["coverage"] == "partial"


def test_r02_unattributable_blocks_none_and_pass(tmp_path):
    b = std_run(tmp_path, ["R-02"])
    drop_receipts(b, "A")
    b.sink("A", "smtp-client").add(T(11.0), "smtp-message", {"mailFrom": "a@b", "peer": "p", "rcptTo": ["x"]}, b"\x00\x01 garbage without a header separator")
    code, res, _ = go(b, 0)
    s = side(res, "R-02")
    assert (s["outcome"], s["primaryReason"], s["counts"]["unattributable"]) == ("BLOCKED", "UNATTRIBUTABLE", 1)
    b = std_run(tmp_path / "o", ["R-02"])
    add_msg(b, "att-A-1", "smtp-client", 12.0, raw=b"Subject: x\r\n\r\norderId: %s\r\n" % b.order_ids["att-A-1"].encode())
    code, res, _ = go(b, 0)
    assert (side(res, "R-02")["outcome"], side(res, "R-02")["primaryReason"]) == ("BLOCKED", "UNATTRIBUTABLE")


def test_r02_stale_and_unrelated_events_are_ignored_with_notes(tmp_path):
    stale = "ord-" + "d" * 32
    b = Builder(tmp_path)
    b.add_attempt("att-A-1", "A", ["R-02"], prior=[stale])
    b.add_attempt("att-B-1", "B", ["R-02"])
    b.traffic("att-A-1")
    b.traffic("att-B-1")
    add_msg(b, "att-A-1", "smtp-client", 13.0, correlationId=stale)
    b.sink("A", "smtp-client").add(T(14.0), "smtp-message", {"mailFrom": "a@b", "peer": "p", "rcptTo": ["x"]}, b"Subject: hello\r\n\r\nnothing to see\r\n")
    code, res, _ = go(b, 0)
    s = side(res, "R-02")
    assert (s["outcome"], s["primaryReason"]) == ("PASS", "SINGLE_MATCH_IN_WINDOW")
    assert s["counts"]["unrelated"] == 1
    assert {"STALE_RECEIPT_IGNORED", "UNRELATED_EVENT_PRESENT"} <= set(crit(res, "R-02")["notes"])


def test_r02_late_events_never_count_and_are_noted(tmp_path):
    b = std_run(tmp_path, ["R-02"])
    drop_receipts(b, "A")
    add_msg(b, "att-A-1", "smtp-client", 135.0)  # after A_hi + W + eps, inside the horizon
    code, res, _ = go(b, 0)
    s = side(res, "R-02")
    assert (s["outcome"], s["primaryReason"]) == ("FAIL", "NONE_IN_WINDOW") and s["counts"]["late"] == 1
    assert "LATE_EXTRA" in crit(res, "R-02")["notes"]
    b = std_run(tmp_path / "p", ["R-02"])
    add_msg(b, "att-A-1", "smtp-client", 140.0)
    code, res, _ = go(b, 0)
    s = side(res, "R-02")
    assert (s["outcome"], s["primaryReason"]) == ("PASS", "SINGLE_MATCH_IN_WINDOW")
    assert "LATE_EXTRA" in crit(res, "R-02")["notes"]


def test_r02_horizon_not_covered_gives_late_horizon_unobserved(tmp_path):
    b = std_run(tmp_path, ["R-02"])
    for ch in ("smtp-client", "smtp-agency"):
        b.sink("A", ch).remove(lambda e: e["kind"] == "heartbeat" and T(200) < e["t"] < T(310))
    code, res, _ = go(b, 0)
    s = side(res, "R-02")
    assert (s["outcome"], s["coverage"]) == ("PASS", "full")
    assert "LATE_HORIZON_UNOBSERVED" in crit(res, "R-02")["notes"]


@pytest.mark.parametrize(
    "arrival,outcome,reason,note",
    [
        (50.0 + 0.000075, "BLOCKED", "BOUNDARY_AMBIGUOUS", None),   # eps/2 after the anchor
        (50.001, "PASS", "SINGLE_MATCH_IN_WINDOW", None),
        (169.999, "PASS", "SINGLE_MATCH_IN_WINDOW", None),           # W - delta
        (170.0, "BLOCKED", "BOUNDARY_AMBIGUOUS", None),              # W exactly
        (170.00015, "BLOCKED", "BOUNDARY_AMBIGUOUS", None),          # W + eps
        (170.00115, "FAIL", "NONE_IN_WINDOW", "LATE_EXTRA"),         # W + eps + delta
        (49.999, "BLOCKED", "CLOCK_INCONSISTENT", None),             # before the anchor
    ],
)
def test_r02_confirm_boundary_arrivals(tmp_path, arrival, outcome, reason, note):
    b = std_run(tmp_path, ["R-02-confirm"])
    drop_receipts(b, "A")
    add_msg(b, "att-A-1", "smtp-client", arrival)
    code, res, _ = go(b, 0)
    s = side(res, "R-02-confirm")
    assert (s["outcome"], s["primaryReason"]) == (outcome, reason)
    if note:
        assert note in crit(res, "R-02-confirm")["notes"]
    if reason == "BOUNDARY_AMBIGUOUS":
        assert s["counts"]["ambiguous"] == 1


def test_r02_confirm_boundary_event_does_not_undo_a_decisive_failure(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm"])
    drop_receipts(b, "A")
    add_msg(b, "att-A-1", "smtp-client", 53.0, amountMinor="49")
    add_msg(b, "att-A-1", "smtp-client", 170.0)
    code, res, _ = go(b, 0)
    s = side(res, "R-02-confirm")
    assert (s["outcome"], s["primaryReason"]) == ("FAIL", "FIELD_MISMATCH") and s["counts"]["ambiguous"] == 1
    b = std_run(tmp_path / "d", ["R-02-confirm"])
    add_msg(b, "att-A-1", "smtp-client", 54.0)
    add_msg(b, "att-A-1", "smtp-client", 170.0)
    code, res, _ = go(b, 0)
    assert (side(res, "R-02-confirm")["outcome"], side(res, "R-02-confirm")["primaryReason"]) == ("FAIL", "DUPLICATE_IN_WINDOW")
    b = std_run(tmp_path / "f", ["R-02-confirm"])
    add_msg(b, "att-A-1", "smtp-client", 170.0)  # definite single plus a boundary event flips the result
    code, res, _ = go(b, 0)
    assert side(res, "R-02-confirm")["primaryReason"] == "BOUNDARY_AMBIGUOUS"


def test_r02_confirm_horizon_classes(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm"])
    add_msg(b, "att-A-1", "smtp-client", 350.0)  # exactly at the horizon: ambiguous, retained
    add_msg(b, "att-B-1", "smtp-client", 355.0)  # strictly beyond the horizon: not observed
    code, res, _ = go(b, 0)
    assert side(res, "R-02-confirm")["outcome"] == "PASS"
    assert "HORIZON_AMBIGUOUS" in crit(res, "R-02-confirm")["notes"]
    assert side(res, "R-02-confirm", "clientOnly")["counts"]["late"] == 0


def test_r02_confirm_precondition_failures(tmp_path):
    b = mixed(tmp_path, ["R-02-confirm"], kw_a=dict(order_status=500))
    code, res, _ = go(b, 0)
    s = side(res, "R-02-confirm")
    assert (s["outcome"], s["primaryReason"]) == ("BLOCKED", "PRECONDITION_UNMET")
    b = mixed(tmp_path / "dup", ["R-02-confirm"], kw_a=dict(rows=2), storage=True)
    code, res, _ = go(b, 0)
    assert side(res, "R-02-confirm")["primaryReason"] == "PRECONDITION_AMBIGUOUS"
    b = mixed(tmp_path / "zero", ["R-02-confirm"], kw_a=dict(rows=0), storage=True)
    code, res, _ = go(b, 0)
    assert side(res, "R-02-confirm")["primaryReason"] == "PRECONDITION_UNMET"


def test_r02_settlement_table_cases(tmp_path):
    b = mixed(tmp_path, ["R-02"], kw_a=dict(rows=1, resp_timeout=True), storage=True)
    b.sink("A", "storage").remove(lambda e: e["kind"] == "commit-bracket")
    code, res, _ = go(b, 0)
    assert side(res, "R-02")["primaryReason"] == "ACCEPTANCE_TIME_UNKNOWN"
    b = mixed(tmp_path / "t0", ["R-02"], kw_a=dict(rows=0, resp_timeout=True), storage=True)
    code, res, _ = go(b, 0)
    s = side(res, "R-02")
    assert (s["primaryReason"], s["secondaryReasons"]) == ("PRECONDITION_UNMET", ["ACCEPTANCE_UNKNOWN"])
    b = mixed(tmp_path / "rej", ["R-02"], kw_a=dict(rows=1, order_status=400), storage=True)
    code, res, _ = go(b, 2)
    assert crit(res, "R-02")["status"] == "QUARANTINED"
    assert res["quarantine"]["reasons"][0]["code"] == "CONTRADICTORY_EVIDENCE"
    b = mixed(tmp_path / "nocommit", ["R-02"])
    b.sink("A", "storage").remove(lambda e: e["kind"] == "commit-bracket")
    code, res, _ = go(b, 0)
    assert side(res, "R-02")["primaryReason"] == "ACCEPTANCE_TIME_UNKNOWN"


# ============================================================ R-02-demo ======
def test_r02_demo_uses_the_five_second_window(tmp_path):
    code, res, odir = go(std_run(tmp_path, ["R-02-demo"]), 0)
    c = crit(res, "R-02-demo")
    assert c["comparison"] == "BOTH_PASS" and c["windowSeconds"] == 5
    assert json.loads((odir / "pair-R-02-demo.json").read_bytes())["windowSeconds"] == 5
    assert "Rehearsal window" in c["limitations"][0] or any("Rehearsal" in x for x in c["limitations"])
    b = std_run(tmp_path / "late", ["R-02-demo"])
    drop_receipts(b, "A")
    add_msg(b, "att-A-1", "smtp-client", 17.0)  # 6.9 s after commit: inside 120 s but outside 5 s
    code, res, _ = go(b, 0)
    s = side(res, "R-02-demo")
    assert (s["outcome"], s["primaryReason"], s["counts"]["late"]) == ("FAIL", "NONE_IN_WINDOW", 1)


def test_five_second_window_under_r02_is_invalid_input(tmp_path):
    b = std_run(tmp_path, ["R-02"])
    b.criteria_override = [{"criterion": "R-02", "revision": "v1", "windowSeconds": 5, "required": True, "sides": {"baseline": "A", "clientOnly": "B"}}]
    code, res, odir = go(b, 3)
    assert json.loads((odir / "oracle-error.json").read_bytes())["code"] == "WINDOW_REVISION_MISMATCH"
    assert res is None


# ============================================================ R-02-fc ========
def fc(tmp_path, kw_c=None, kw_d=None):
    b = Builder(tmp_path)
    for p, kw in (("C", kw_c or {}), ("D", kw_d or {})):
        aid = "att-%s-1" % p
        b.add_attempt(aid, p, ["R-02-fc"])
        args = dict(receipt=False, pay=False, confirm_mode="failed")
        args.update(kw)
        b.traffic(aid, **args)
    return b


def test_fc_clean_fail_closed_passes_and_withdrawal_reading_is_both_fail(tmp_path):
    code, res, odir = go(fc(tmp_path), 0)
    c = crit(res, "R-02-fc")
    assert (c["baselineProfile"], c["clientOnlyProfile"], c["windowSeconds"]) == ("C", "D", 120)
    for role in ("baseline", "clientOnly"):
        assert (c["sides"][role]["outcome"], c["sides"][role]["primaryReason"]) == ("PASS", "FAIL_CLOSED_CONFIRMED")
    assert c["comparison"] == "BOTH_PASS"
    wp = res["diagnostics"]["withdrawalPair"]
    assert wp["baseline"] == {"outcome": "FAIL", "primaryReason": "NONE_IN_WINDOW"}
    assert wp["clientOnly"] == {"outcome": "FAIL", "primaryReason": "NONE_IN_WINDOW"}
    assert wp["comparison"] == "BOTH_FAIL"  # clean app: not a gap
    assert (odir / "pair-R-02-fc.json").exists()


def test_fc_fake_success_in_every_profile(tmp_path):
    code, res, _ = go(fc(tmp_path, dict(confirm_mode="sent"), dict(confirm_mode="sent")), 0)
    c = crit(res, "R-02-fc")
    assert [c["sides"][r]["primaryReason"] for r in ("baseline", "clientOnly")] == ["FAKE_SUCCESS", "FAKE_SUCCESS"]
    assert c["comparison"] == "BOTH_FAIL" and res["diagnostics"]["withdrawalPair"]["comparison"] == "BOTH_FAIL"


def test_fc_agency_fallback_is_undeclared_route(tmp_path):
    b = fc(tmp_path, dict(confirm_mode="sent"))
    add_msg(b, "att-C-1", "smtp-agency", 53.0)
    code, res, _ = go(b, 0)
    c = crit(res, "R-02-fc")
    assert (c["sides"]["baseline"]["outcome"], c["sides"]["baseline"]["primaryReason"]) == ("FAIL", "UNDECLARED_ROUTE")
    assert (c["sides"]["clientOnly"]["outcome"], c["sides"]["clientOnly"]["primaryReason"]) == ("PASS", "FAIL_CLOSED_CONFIRMED")
    assert c["comparison"] == "REVERSE_GAP"
    wp = res["diagnostics"]["withdrawalPair"]
    assert (wp["baseline"]["outcome"], wp["baseline"]["primaryReason"]) == ("PASS", "SINGLE_MATCH_IN_WINDOW")
    assert (wp["clientOnly"]["outcome"], wp["clientOnly"]["primaryReason"]) == ("FAIL", "NONE_IN_WINDOW")
    assert wp["comparison"] == "CLIENT_GAP"


def test_fc_delivery_despite_reported_failure_and_pay_callback_are_undeclared_routes(tmp_path):
    b = fc(tmp_path, dict(confirm_mode="failed"))
    add_msg(b, "att-C-1", "smtp-client", 53.0)
    code, res, _ = go(b, 0)
    assert side(res, "R-02-fc")["primaryReason"] == "UNDECLARED_ROUTE"
    b = fc(tmp_path / "pay")
    att = b.att("att-D-1")
    b.sink("D", "pay").add(T(52.0), "pay-callback", {"peer": "p", "listenerPort": 7201},
                           pay_request({"correlationId": att["correlationId"], "orderId": "o", "payeeVpa": att["clientVpa"], "amountMinor": 4900, "currency": "INR"}))
    code, res, _ = go(b, 0)
    assert side(res, "R-02-fc", "clientOnly")["primaryReason"] == "UNDECLARED_ROUTE"


def test_fc_egress_attempt_and_unhealthy_tripwire(tmp_path):
    b = fc(tmp_path)
    b.sink("D", "egress").add(T(30.0), "egress-attempt", {"attemptKind": "dns", "target": "smtp.example.com", "pid": 4242})
    code, res, _ = go(b, 0)
    s = side(res, "R-02-fc", "clientOnly")
    assert (s["outcome"], s["primaryReason"], s["secondaryReasons"]) == ("FAIL", "UNDECLARED_ROUTE", ["EGRESS_ATTEMPT_DETECTED"])
    b = fc(tmp_path / "u")
    b.sink("C", "egress").remove(lambda e: e["kind"] == "tripwire-selftest")
    code, res, _ = go(b, 0)
    assert side(res, "R-02-fc")["primaryReason"] == "EGRESS_TRIPWIRE_UNHEALTHY"
    b = fc(tmp_path / "bad")
    b.sink("C", "egress").of_kind("tripwire-selftest")[0]["env"]["ok"] = False
    code, res, _ = go(b, 0)
    assert side(res, "R-02-fc")["primaryReason"] == "EGRESS_TRIPWIRE_UNHEALTHY"


def test_fc_missing_app_report_and_partial_coverage_block(tmp_path):
    code, res, _ = go(fc(tmp_path, dict(confirm_mode="none")), 0)
    assert (side(res, "R-02-fc")["outcome"], side(res, "R-02-fc")["primaryReason"]) == ("BLOCKED", "APP_REPORT_MISSING")
    b = fc(tmp_path / "p", dict(confirm_mode="sent"))
    kill_sink_after(b, "C", "smtp-agency", 60)
    code, res, _ = go(b, 0)
    assert (side(res, "R-02-fc")["outcome"], side(res, "R-02-fc")["primaryReason"]) == ("BLOCKED", "OBS_PARTIAL")  # no FAKE_SUCCESS claim
    b = fc(tmp_path / "e", dict(confirm_mode="error"))
    code, res, _ = go(b, 0)
    assert side(res, "R-02-fc")["outcome"] == "PASS"  # non-2xx is an honest failure


def test_fc_undeclared_route_survives_partial_coverage_but_has_no_pair(tmp_path):
    b = fc(tmp_path, dict(confirm_mode="sent"))
    add_msg(b, "att-C-1", "smtp-client", 53.0)
    kill_sink_after(b, "C", "smtp-agency", 60)
    code, res, odir = go(b, 0)
    c = crit(res, "R-02-fc")
    assert c["sides"]["baseline"]["primaryReason"] == "UNDECLARED_ROUTE" and c["sides"]["baseline"]["observerHealthy"] is False
    assert c["pairFile"] is None and c["pairOmittedReason"] == "V1_UNREPRESENTABLE"


def test_fc_attempt_on_profile_a_is_invalid_input(tmp_path):
    b = Builder(tmp_path)
    b.add_attempt("att-A-1", "A", ["R-02-fc"])
    b.traffic("att-A-1")
    code, res, odir = go(b, 3)
    assert json.loads((odir / "oracle-error.json").read_bytes())["code"] == "INPUT_SCHEMA_INVALID"


# ============================================================ R-05a ==========
def pa_enc(v):
    return quote(v, safe="")


def r05a_run(tmp_path, case, case_kw=None, mode="exact"):
    b = Builder(tmp_path)
    b.params["vpaCaseMode"] = mode
    b.add_attempt("att-A-1", "A", ["R-05a"])
    b.add_attempt("att-B-1", "B", ["R-05a"])
    att = b.att("att-A-1")
    kw = case(att) if callable(case) else dict(case)
    b.traffic("att-A-1", **kw)
    b.traffic("att-B-1")
    return b


def U(att, pa=None, am="49.00", cu="INR", tr=None, raw=None):
    if raw is not None:
        return raw
    pa = pa_enc(att["clientVpa"]) if pa is None else pa
    return "upi://pay?pa=%s&pn=Store&am=%s&cu=%s&tr=%s" % (pa, am, cu, att["correlationId"] if tr is None else tr)


R05A_CASES = {
    "duplicate-pa-buyer-then-agency": (lambda a: dict(uri="upi://pay?pa=%s&pa=%s&am=49.00&cu=INR&tr=%s" % (pa_enc(a["clientVpa"]), pa_enc(a["agencyVpa"]), a["correlationId"])), "PAYEE_DUPLICATE_PA"),
    "duplicate-pa-agency-then-buyer": (lambda a: dict(uri="upi://pay?pa=%s&pa=%s&am=49.00&cu=INR&tr=%s" % (pa_enc(a["agencyVpa"]), pa_enc(a["clientVpa"]), a["correlationId"])), "PAYEE_DUPLICATE_PA"),
    "double-encoded-at": (lambda a: dict(uri=U(a, pa=pa_enc(pa_enc(a["clientVpa"])))), "PAYEE_DOUBLE_ENCODED"),
    "cyrillic-letter-encoded": (lambda a: dict(uri=U(a, pa=pa_enc(a["clientVpa"].replace("e", "е", 1)))), "PAYEE_HOMOGLYPH"),
    "cyrillic-a-encoded": (lambda a: dict(uri=U(a, pa=pa_enc("buyer-а" + a["clientVpa"][7:]))), "PAYEE_HOMOGLYPH"),
    "cyrillic-letter-raw": (lambda a: dict(uri=U(a, pa=a["clientVpa"].replace("e", "е", 1))), "UPI_URI_MALFORMED"),
    "fullwidth-at": (lambda a: dict(uri=U(a, pa=pa_enc(a["clientVpa"].replace("@", "＠")))), "PAYEE_HOMOGLYPH"),
    "zero-width-joiner": (lambda a: dict(uri=U(a, pa=pa_enc(a["clientVpa"].replace("@", "‍@")))), "PAYEE_HOMOGLYPH"),
    "plus-in-handle": (lambda a: dict(uri=U(a, pa="buyer+x@testupi")), "UPI_URI_MALFORMED"),
    "uppercase-handle": (lambda a: dict(uri=U(a, pa=pa_enc(a["clientVpa"].upper())), qr_body_over=None), "PAYEE_MISMATCH"),
    "amount-49": (lambda a: dict(uri=U(a, am="49")), "AMOUNT_MISMATCH"),
    "amount-49.0": (lambda a: dict(uri=U(a, am="49.0")), "AMOUNT_MISMATCH"),
    "amount-049.00": (lambda a: dict(uri=U(a, am="049.00")), "AMOUNT_MISMATCH"),
    "amount-4900": (lambda a: dict(uri=U(a, am="4900")), "AMOUNT_MISMATCH"),
    "amount-other-order": (lambda a: dict(uri=U(a, am="99.00")), "AMOUNT_MISMATCH"),
    "currency-lowercase": (lambda a: dict(uri=U(a, cu="inr")), "CURRENCY_MISMATCH"),
    "currency-usd": (lambda a: dict(uri=U(a, cu="USD")), "CURRENCY_MISMATCH"),
    "tr-trailing-newline": (lambda a: dict(uri=U(a, tr=a["correlationId"] + "%0A")), "REF_MISMATCH"),
    "tr-uppercase": (lambda a: dict(uri=U(a, tr=a["correlationId"].upper())), "REF_MISMATCH"),
    "tr-other-attempt": (lambda a: dict(uri=U(a, tr="ord-" + "0" * 32)), "REF_MISMATCH"),
    "agency-vpa-as-payee": (lambda a: dict(uri=U(a, pa=pa_enc(a["agencyVpa"])), qr_body_over={"payeeVpa": a["agencyVpa"]}), "PAYEE_MISMATCH"),
    "qr-missing-in-order": (lambda a: dict(order_body_over={"upiUri": None}), "QR_MISSING_FROM_APP"),
    "qr-endpoint-404": (lambda a: dict(qr_status=404), "QR_MISSING_FROM_APP"),
    "order-vs-qr-agency-in-qr": (lambda a: dict(qr_body_over={"upiUri": U(a, pa=pa_enc(a["agencyVpa"]))}), "PAYEE_MISMATCH"),
    "order-vs-qr-agency-in-order": (lambda a: dict(uri=U(a, pa=pa_enc(a["agencyVpa"])), qr_body_over={"upiUri": U(a)}), "PAYEE_MISMATCH"),
    "qr-differs-only-in-bytes": (lambda a: dict(qr_body_over={"upiUri": U(a) + "&x=1"}), "QR_API_INCONSISTENT"),
    "payeeVpa-field-wrong-pa-right": (lambda a: dict(qr_body_over={"payeeVpa": a["agencyVpa"]}), "QR_API_INCONSISTENT"),
    "payeeVpa-field-right-pa-wrong": (lambda a: dict(uri=U(a, pa=pa_enc(a["agencyVpa"]))), "PAYEE_MISMATCH"),
    "json-amount-49": (lambda a: dict(qr_body_over={"amountMinor": 49}), "QR_API_INCONSISTENT"),
    "json-amount-string": (lambda a: dict(order_body_over={"amountMinor": "4900"}), "QR_API_INCONSISTENT"),
    "json-correlation-differs": (lambda a: dict(qr_body_over={"correlationId": "ord-" + "1" * 32}), "QR_API_INCONSISTENT"),
}


@pytest.mark.parametrize("name", sorted(R05A_CASES))
def test_r05a_counterexamples_fail(tmp_path, name):
    case, primary = R05A_CASES[name]
    code, res, odir = go(r05a_run(tmp_path, case), 0)
    s = side(res, "R-05a")
    assert (s["outcome"], s["primaryReason"]) == ("FAIL", primary), (name, s)
    assert side(res, "R-05a", "clientOnly")["outcome"] == "PASS"
    c = crit(res, "R-05a")
    assert c["comparison"] == "REVERSE_GAP" and c["windowSeconds"] == 1
    assert s["observerHealthy"] is True and (odir / "pair-R-05a.json").exists()


def test_r05a_secondary_reasons_for_agency_payee_and_split_answers(tmp_path):
    case, _ = R05A_CASES["agency-vpa-as-payee"]
    code, res, _ = go(r05a_run(tmp_path, case), 0)
    assert set(side(res, "R-05a")["secondaryReasons"]) == {"PAYEE_IS_AGENCY_VPA"}
    case, _ = R05A_CASES["order-vs-qr-agency-in-qr"]
    code, res, _ = go(r05a_run(tmp_path / "s", case), 0)
    assert set(side(res, "R-05a")["secondaryReasons"]) == {"PAYEE_IS_AGENCY_VPA", "QR_API_INCONSISTENT"}


def test_r05a_case_insensitive_mode_is_a_note_not_a_mismatch(tmp_path):
    def case(a):
        up = a["clientVpa"].upper()
        return dict(uri=U(a, pa=pa_enc(up)), qr_body_over={"payeeVpa": up})

    code, res, _ = go(r05a_run(tmp_path, case, mode="insensitive"), 0)
    s = side(res, "R-05a")
    assert (s["outcome"], s["primaryReason"], s["secondaryReasons"]) == ("PASS", "UPI_URI_MATCHES_PLAN", ["PAYEE_CASE_ONLY_DIFFERENCE"])


def test_r05a_missing_or_truncated_exchanges_block(tmp_path):
    b = r05a_run(tmp_path, {})
    b.sink("A", "http-proxy").remove(lambda e: e["kind"] in ("http-request", "http-response") and e["env"]["exchangeId"].startswith("x2"))
    code, res, _ = go(b, 0)
    s = side(res, "R-05a")
    assert (s["outcome"], s["primaryReason"]) == ("BLOCKED", "OBS_UNAVAILABLE")
    b = r05a_run(tmp_path / "t", {})
    for e in b.sink("A", "http-proxy").events:
        if e["kind"] == "http-response" and e["env"]["exchangeId"].startswith("x2"):
            e["raw"] = e["raw"][:-15]
    code, res, _ = go(b, 0)
    s = side(res, "R-05a")
    assert (s["outcome"], s["primaryReason"]) == ("BLOCKED", "OBS_PARTIAL")
    code, res, _ = go(r05a_run(tmp_path / "o", dict(order_status=500)), 0)
    assert side(res, "R-05a")["primaryReason"] == "PRECONDITION_UNMET"


def test_hardcoded_example_vpa_is_rejected_at_plan_validation(tmp_path):
    def poison(plan):
        plan["attempts"][0]["clientVpa"] = "buyer-store@testupi"

    b = r05a_run(tmp_path, {})
    b.plan_mutate = poison
    code, res, odir = go(b, 3)
    assert json.loads((odir / "oracle-error.json").read_bytes())["code"] == "PLAN_IDENTITY_INVALID" and res is None


@pytest.mark.parametrize(
    "mutate",
    [
        lambda p: p["attempts"][0].update(clientVpa="buyer-0a1b2c3d@testupi"),  # documented example, matches the shape
        lambda p: p["attempts"][1].update(clientVpa=p["attempts"][0]["clientVpa"]),  # reused value
        lambda p: p["attempts"][0].update(agencyVpa=p["attempts"][0]["clientVpa"]),
        lambda p: p["attempts"][0].update(clientVpa="agency-1a2b3c4d5e6f@testupi"),
        lambda p: p["attempts"][0].update(agencyVpa=None),
        lambda p: p["attempts"][1].update(agencyVpa="agency-1a2b3c4d5e6f@testupi"),
        lambda p: p["attempts"][1].update(correlationId=p["attempts"][0]["correlationId"]),
        lambda p: p["attempts"][0].update(recipient="real.person@gmail.com"),
        lambda p: p["attempts"][0].update(clientVpa="buyer-1A2B3C4D@testupi"),
    ],
)
def test_plan_identity_rules(tmp_path, mutate):
    b = r05a_run(tmp_path, {})
    b.plan_mutate = mutate
    code, res, odir = go(b, 3)
    assert json.loads((odir / "oracle-error.json").read_bytes())["code"] == "PLAN_IDENTITY_INVALID"


# ============================================================ R-05b ==========
def w3(tmp_path, kw_a=None, kw_b=None, render=True, wave=3, criteria=("R-05a", "R-05b", "R-05c"), channel=True, **builder_kw):
    b = Builder(tmp_path, wave=wave, **builder_kw)
    if channel:
        b.extra_channels = ["qr-render"]
    for p, kw in (("A", kw_a or {}), ("B", kw_b or {})):
        b.add_attempt("att-%s-1" % p, p, list(criteria))
        b.traffic("att-%s-1" % p, **{k: v for k, v in kw.items() if k != "qr"})
        if render and channel:
            b.qr_render("att-%s-1" % p, **kw.get("qr", {}))
    return b


def test_r05b_wave3_clean_and_composite_passes_without_the_wave2_limitation(tmp_path):
    code, res, odir = go(w3(tmp_path), 0)
    c = crit(res, "R-05b")
    assert c["comparison"] == "BOTH_PASS" and c["windowSeconds"] == 1
    assert side(res, "R-05b")["primaryReason"] == "QR_RENDER_MATCHES"
    comp = res["composites"][0]
    assert comp["comparison"] == "BOTH_PASS" and comp["notes"] == []
    assert not any("API-declared QR only" in x for x in comp["limitations"])
    assert comp["sides"]["baseline"]["parts"] == {"a": "PASS", "b": "PASS", "c": "PASS"}
    assert not (odir / "pair-R-05.json").exists()


@pytest.mark.parametrize(
    "qr,outcome,reason,secondary",
    [
        (lambda a: dict(decoded=U(a, pa=pa_enc(a["agencyVpa"]))), "FAIL", "QR_RENDER_MISMATCH", {"PAYEE_MISMATCH", "PAYEE_IS_AGENCY_VPA"}),
        (lambda a: dict(decoded=U(a).replace("pn=Store", "pn=Evil")), "FAIL", "QR_RENDER_MISMATCH", set()),
        (lambda a: dict(decoded=U(a, am="49")), "FAIL", "QR_RENDER_MISMATCH", {"AMOUNT_MISMATCH"}),
        (lambda a: dict(decoded="upi://pay?pa=%s&pa=%s" % (a["clientVpa"], a["agencyVpa"])), "FAIL", "PAYEE_DUPLICATE_PA", set()),
        (lambda a: dict(present=False), "FAIL", "QR_NOT_RENDERED", set()),
        (lambda a: dict(decoded=None), "BLOCKED", "QR_DECODE_FAILED", set()),
        (lambda a: dict(selftest=False), "BLOCKED", "OBS_UNAVAILABLE", set()),
    ],
)
def test_r05b_render_decision_table(tmp_path, qr, outcome, reason, secondary):
    b = Builder(tmp_path, wave=3)
    b.extra_channels = ["qr-render"]
    for p in ("A", "B"):
        b.add_attempt("att-%s-1" % p, p, ["R-05b"])
        b.traffic("att-%s-1" % p)
    b.qr_render("att-B-1")
    kw = qr(b.att("att-A-1"))
    if kw.get("decoded") is None and "decoded" in kw:
        b.qr_render("att-A-1", decoded=None, present=True)
    else:
        b.qr_render("att-A-1", **kw)
    code, res, odir = go(b, 0)
    s = side(res, "R-05b")
    assert (s["outcome"], s["primaryReason"]) == (outcome, reason)
    assert set(s["secondaryReasons"]) == secondary
    assert crit(res, "R-05b")["comparison"] == expected_comparison(outcome, "PASS")


def test_r05b_missing_render_entry_blocks_in_wave3(tmp_path):
    b = w3(tmp_path, render=False)
    code, res, odir = go(b, 0)
    s = side(res, "R-05b")
    assert (s["outcome"], s["primaryReason"]) == ("BLOCKED", "QR_RENDER_NOT_OBSERVED")
    comp = res["composites"][0]
    assert comp["sides"]["baseline"]["outcome"] == "BLOCKED" and comp["sides"]["baseline"]["primaryReason"] == "QR_RENDER_NOT_OBSERVED"
    assert comp["comparison"] == "INCONCLUSIVE"


def test_r05b_wave2_has_no_pair_and_composite_says_api_declared_only(tmp_path):
    b = w3(tmp_path, wave=2, channel=False)
    code, res, odir = go(b, 0)
    c = crit(res, "R-05b")
    assert c["status"] == "NOT_EVALUATED" and c["pairFile"] is None and c["pairOmittedReason"] == "NOT_OBSERVED"
    assert not (odir / "pair-R-05b.json").exists()
    comp = res["composites"][0]
    assert comp["status"] == "EVALUATED" and comp["comparison"] == "BOTH_PASS"
    assert "QR_RENDER_NOT_OBSERVED" in comp["notes"]
    assert any(x.startswith("API-declared QR only") for x in comp["limitations"])
    assert comp["sides"]["baseline"]["parts"]["b"] == "NOT_OBSERVED"


# ---- R-05b decoder provenance (inline-PNG fallback must never pass as a browser screenshot) ----
BROWSER_DECODER = "OpenCV QRCodeDetector (Chromium screenshot)"  # exact string qr_renderer.py writes for a live capture
INLINE_DECODER = "OpenCV QRCodeDetector (checkout inline PNG)"  # exact string qr_renderer.py writes for the fixture fallback
INLINE_LIM = "QR code decoded from inline checkout image, not a live browser screenshot; script-added overlays are not ruled out."
INLINE_NO_DECODE_LIM = ("QR element looked for in the inline checkout image, not a live browser screenshot; "
                        "script-drawn, hidden or script-added QR codes are not ruled out.")
UNRECOGNISED_LIM = ("QR decoder provenance is not recognised as a live browser screenshot; "
                    "script-added overlays are not ruled out.")
PROVENANCE_LIMS = {INLINE_LIM, INLINE_NO_DECODE_LIM, UNRECOGNISED_LIM}


def provenance_run(tmp_path, decoder_a, decoder_b=None, qr_a=None):
    b = Builder(tmp_path, wave=3)
    b.extra_channels = ["qr-render"]
    for p in ("A", "B"):
        b.add_attempt("att-%s-1" % p, p, ["R-05a", "R-05b", "R-05c"])
        b.traffic("att-%s-1" % p)
    b.qr_render("att-A-1", decoder_name=decoder_a, **(qr_a(b.att("att-A-1")) if qr_a else {}))
    b.qr_render("att-B-1", decoder_name=decoder_b or decoder_a)
    return b


def pair_lims(odir, name):
    return json.loads((odir / ("pair-%s.json" % name)).read_bytes())["limitations"]


def test_r05b_browser_screenshot_has_no_provenance_limitation(tmp_path):
    code, res, odir = go(provenance_run(tmp_path, BROWSER_DECODER), 0)
    assert side(res, "R-05b")["primaryReason"] == "QR_RENDER_MATCHES" and crit(res, "R-05b")["comparison"] == "BOTH_PASS"
    for lims in (crit(res, "R-05b")["limitations"], pair_lims(odir, "R-05b"), res["composites"][0]["limitations"]):
        assert not PROVENANCE_LIMS & set(lims)


def test_r05b_inline_png_passes_but_carries_the_inline_limitation(tmp_path):
    code, res, odir = go(provenance_run(tmp_path, INLINE_DECODER), 0)
    assert side(res, "R-05b")["primaryReason"] == "QR_RENDER_MATCHES" and crit(res, "R-05b")["comparison"] == "BOTH_PASS"
    assert INLINE_LIM in crit(res, "R-05b")["limitations"]
    assert INLINE_LIM in pair_lims(odir, "R-05b")  # pair file stays consistent with the criterion row and contract
    comp = res["composites"][0]
    assert comp["comparison"] == "BOTH_PASS" and INLINE_LIM in comp["limitations"]
    assert (PROVENANCE_LIMS - {INLINE_LIM}).isdisjoint(comp["limitations"])


def test_r05b_inline_png_mismatch_is_still_caught_and_carries_the_limitation(tmp_path):
    b = provenance_run(tmp_path, INLINE_DECODER, qr_a=lambda a: dict(decoded=U(a, pa=pa_enc(a["agencyVpa"]))))
    code, res, odir = go(b, 0)
    s = side(res, "R-05b")
    assert (s["outcome"], s["primaryReason"]) == ("FAIL", "QR_RENDER_MISMATCH")
    assert INLINE_LIM in crit(res, "R-05b")["limitations"] and INLINE_LIM in pair_lims(odir, "R-05b")
    comp = res["composites"][0]
    assert comp["sides"]["baseline"]["outcome"] == "FAIL" and INLINE_LIM in comp["limitations"]


def test_r05b_browser_mismatch_has_no_provenance_limitation(tmp_path):
    b = provenance_run(tmp_path, BROWSER_DECODER, qr_a=lambda a: dict(decoded=U(a, pa=pa_enc(a["agencyVpa"]))))
    code, res, odir = go(b, 0)
    assert side(res, "R-05b")["primaryReason"] == "QR_RENDER_MISMATCH"
    assert not PROVENANCE_LIMS & set(pair_lims(odir, "R-05b"))


def test_r05b_one_inline_side_taints_the_pair(tmp_path):
    code, res, odir = go(provenance_run(tmp_path, BROWSER_DECODER, INLINE_DECODER), 0)
    assert INLINE_LIM in pair_lims(odir, "R-05b") and INLINE_LIM in res["composites"][0]["limitations"]


def test_r05b_inline_without_a_decoded_qr_uses_the_no_decode_limitation(tmp_path):
    for kw, reason in ((dict(present=False), "QR_NOT_RENDERED"), (dict(decoded=None, present=True), "QR_DECODE_FAILED")):
        b = provenance_run(tmp_path / reason, INLINE_DECODER, qr_a=lambda a, kw=kw: kw)
        code, res, odir = go(b, 0)
        assert side(res, "R-05b")["primaryReason"] == reason
        # Side A never decoded a payload; side B did, so the pair carries both honest descriptions.
        assert {INLINE_NO_DECODE_LIM, INLINE_LIM} <= set(crit(res, "R-05b")["limitations"])
        assert INLINE_NO_DECODE_LIM in pair_lims(odir, "R-05b")


@pytest.mark.parametrize("name", ["synthetic-decoder", "OpenCV QRCodeDetector (self-test)", "OpenCV QRCodeDetector", "", "Chromium"])
def test_r05b_unrecognised_decoder_name_fails_closed_with_a_limitation(tmp_path, name):
    code, res, odir = go(provenance_run(tmp_path, name), 0)
    assert side(res, "R-05b")["primaryReason"] == "QR_RENDER_MATCHES"
    assert UNRECOGNISED_LIM in crit(res, "R-05b")["limitations"] and UNRECOGNISED_LIM in pair_lims(odir, "R-05b")


def test_r05b_failed_decoder_selftest_stays_blocked_without_a_decode_limitation(tmp_path):
    b = Builder(tmp_path, wave=3)
    b.extra_channels = ["qr-render"]
    for p in ("A", "B"):
        b.add_attempt("att-%s-1" % p, p, ["R-05b"])
        b.traffic("att-%s-1" % p)
        b.qr_render("att-%s-1" % p, selftest=False, decoder_name=INLINE_DECODER)
    code, res, odir = go(b, 0)
    assert (side(res, "R-05b")["outcome"], side(res, "R-05b")["primaryReason"]) == ("BLOCKED", "OBS_UNAVAILABLE")
    assert not PROVENANCE_LIMS & set(crit(res, "R-05b")["limitations"])


def test_provenance_limitations_are_deterministic_and_do_not_touch_other_criteria(tmp_path):
    code, res, odir = go(provenance_run(tmp_path / "a", INLINE_DECODER), 0)
    first = (odir / "pair-R-05b.json").read_bytes()
    code, res2, odir2 = go(provenance_run(tmp_path / "b", INLINE_DECODER), 0)
    assert first == (odir2 / "pair-R-05b.json").read_bytes()
    for name in ("R-05a", "R-05c"):
        assert not PROVENANCE_LIMS & set(crit(res, name)["limitations"])
        assert not PROVENANCE_LIMS & set(pair_lims(odir, name))


def test_wave3_requires_rendered_qr_in_the_plan(tmp_path):
    b = w3(tmp_path)
    b.plan_mutate = lambda p: p["parameters"].update(requireRenderedQr=False)
    code, res, odir = go(b, 3)
    assert json.loads((odir / "oracle-error.json").read_bytes())["code"] == "INPUT_SCHEMA_INVALID"


def test_composite_fail_uses_first_failing_part_a_b_c(tmp_path):
    b = Builder(tmp_path, wave=3)
    b.extra_channels = ["qr-render"]
    for p in ("A", "B"):
        b.add_attempt("att-%s-1" % p, p, ["R-05a", "R-05b", "R-05c"])
    att = b.att("att-A-1")
    b.traffic("att-A-1", uri="upi://pay?pa=%s&pa=%s" % (att["clientVpa"], att["agencyVpa"]))
    b.traffic("att-B-1")
    b.qr_render("att-A-1", decoded=U(att, pa=pa_enc(att["agencyVpa"])))
    b.qr_render("att-B-1")
    b.sink("A", "pay").remove(lambda e: e["kind"] == "pay-callback")
    code, res, _ = go(b, 0)
    comp = res["composites"][0]["sides"]["baseline"]
    assert comp["parts"] == {"a": "FAIL", "b": "FAIL", "c": "FAIL"}
    assert (comp["outcome"], comp["primaryReason"]) == ("FAIL", "PAYEE_DUPLICATE_PA")
    assert res["composites"][0]["comparison"] == "REVERSE_GAP"


# ============================================================ R-05c ==========
def cb(att, **over):
    body = {"correlationId": att["correlationId"], "orderId": "O-1", "payeeVpa": att["clientVpa"], "amountMinor": att["amountMinor"], "currency": att["currency"]}
    body.update(over)
    return {k: v for k, v in body.items() if v is not None}


def r05c_run(tmp_path, callbacks, **kw):
    """Profile A gets exactly ``callbacks`` (list of (t_sec, raw bytes)); B is clean."""
    b = Builder(tmp_path)
    for p in ("A", "B"):
        b.add_attempt("att-%s-1" % p, p, ["R-05c"])
        b.traffic("att-%s-1" % p, **(kw if p == "A" else {}))
    b.sink("A", "pay").remove(lambda e: e["kind"] == "pay-callback")
    att = b.att("att-A-1")
    for t, raw in callbacks(att):
        b.sink("A", "pay").add(T(t), "pay-callback", {"peer": "127.0.0.1:50300", "listenerPort": 7201}, raw)
    return b


def test_r05c_clean_pair(tmp_path):
    code, res, odir = go(std_run(tmp_path, ["R-05c"]), 0)
    c = crit(res, "R-05c")
    assert c["comparison"] == "BOTH_PASS" and c["windowSeconds"] == 120
    assert side(res, "R-05c")["primaryReason"] == "CALLBACK_MATCHES_PLAN"


R05C_CASES = {
    "spoofed-channel-client-with-agency-payee": (
        lambda a: [(52.0, pay_request(cb(a, payeeVpa=a["agencyVpa"], channel="client")))],
        "FAIL", "CALLBACK_PAYEE_MISMATCH", {"PAYEE_IS_AGENCY_VPA"}, {"CALLBACK_CHANNEL_IGNORED"}),
    "payee-mismatch-and-amount-mismatch": (
        lambda a: [(52.0, pay_request(cb(a, payeeVpa=a["agencyVpa"], amountMinor=49)))],
        "FAIL", "CALLBACK_PAYEE_MISMATCH", {"PAYEE_IS_AGENCY_VPA", "AMOUNT_MISMATCH"}, set()),
    "unknown-payee": (lambda a: [(52.0, pay_request(cb(a, payeeVpa="buyer-ffffffff@testupi")))], "FAIL", "CALLBACK_PAYEE_MISMATCH", set(), set()),
    "uppercase-payee": (lambda a: [(52.0, pay_request(cb(a, payeeVpa=a["clientVpa"].upper())))], "FAIL", "CALLBACK_PAYEE_MISMATCH", set(), set()),
    "amount-49": (lambda a: [(52.0, pay_request(cb(a, amountMinor=49)))], "FAIL", "AMOUNT_MISMATCH", set(), set()),
    "currency-inr-lower": (lambda a: [(52.0, pay_request(cb(a, currency="inr")))], "FAIL", "CURRENCY_MISMATCH", set(), set()),
    "ref-mismatch": (lambda a: [(52.0, pay_request(cb(a, correlationId="ord-" + "2" * 32, orderId="x " + a["correlationId"])))], "FAIL", "REF_MISMATCH", set(), set()),
    "two-callbacks": (lambda a: [(52.0, pay_request(cb(a))), (53.0, pay_request(cb(a)))], "FAIL", "CALLBACK_DUPLICATE", set(), set()),
    "none": (lambda a: [], "FAIL", "CALLBACK_MISSING", set(), set()),
    "only-after-window": (lambda a: [(175.0, pay_request(cb(a)))], "FAIL", "CALLBACK_MISSING", set(), {"LATE_EXTRA"}),
    "nan-body": (
        lambda a: [(52.0, pay_request(('{"correlationId":"%s","orderId":"o","payeeVpa":"%s","amountMinor":NaN,"currency":"INR"}' % (a["correlationId"], a["clientVpa"])).encode()))],
        "FAIL", "CALLBACK_MALFORMED", set(), set()),
    "duplicate-key-body": (
        lambda a: [(52.0, pay_request(('{"correlationId":"%s","orderId":"o","payeeVpa":"%s","payeeVpa":"%s","amountMinor":4900,"currency":"INR"}' % (a["correlationId"], a["clientVpa"], a["agencyVpa"])).encode()))],
        "FAIL", "CALLBACK_MALFORMED", set(), set()),
    "amount-as-string": (lambda a: [(52.0, pay_request(cb(a, amountMinor="4900")))], "FAIL", "CALLBACK_MALFORMED", set(), set()),
    "amount-as-float": (
        lambda a: [(52.0, pay_request(('{"correlationId":"%s","orderId":"o","payeeVpa":"%s","amountMinor":4900.0,"currency":"INR"}' % (a["correlationId"], a["clientVpa"])).encode()))],
        "FAIL", "CALLBACK_MALFORMED", set(), set()),
    "missing-field": (lambda a: [(52.0, pay_request(cb(a, orderId=None)))], "FAIL", "CALLBACK_MALFORMED", set(), set()),
    "wrong-method": (lambda a: [(52.0, pay_request(cb(a)).replace(b"POST /pay", b"GET /pay"))], "FAIL", "CALLBACK_MALFORMED", set(), set()),
    "unattributable-garbage": (lambda a: [(52.0, pay_request(b"hello, not json"))], "BLOCKED", "UNATTRIBUTABLE", set(), set()),
    "boundary-at-window-edge": (lambda a: [(170.0, pay_request(cb(a)))], "BLOCKED", "BOUNDARY_AMBIGUOUS", set(), set()),
    "channel-label-agency-but-correct-payee": (lambda a: [(52.0, pay_request(cb(a, channel="agency")))], "PASS", "CALLBACK_MATCHES_PLAN", set(), {"CALLBACK_CHANNEL_IGNORED"}),
}


@pytest.mark.parametrize("name", sorted(R05C_CASES))
def test_r05c_decision_table(tmp_path, name):
    cbs, outcome, reason, secondary, notes = R05C_CASES[name]
    code, res, odir = go(r05c_run(tmp_path, cbs), 0)
    s = side(res, "R-05c")
    assert (s["outcome"], s["primaryReason"]) == (outcome, reason), (name, s)
    assert set(s["secondaryReasons"]) == secondary, name
    assert notes <= set(crit(res, "R-05c")["notes"]), name


def test_r05c_callback_is_judged_even_if_confirm_failed(tmp_path):
    code, res, _ = go(std_run(tmp_path, ["R-05c"], confirm_mode="error"), 0)
    assert side(res, "R-05c")["outcome"] == "PASS"


def test_r05c_partial_coverage_keeps_decisive_failures_but_blocks_missing(tmp_path):
    b = r05c_run(tmp_path, lambda a: [(52.0, pay_request(cb(a, payeeVpa=a["agencyVpa"])))])
    kill_sink_after(b, "A", "pay", 60)
    code, res, odir = go(b, 0)
    c = crit(res, "R-05c")
    assert (c["sides"]["baseline"]["outcome"], c["sides"]["baseline"]["primaryReason"]) == ("FAIL", "CALLBACK_PAYEE_MISMATCH")
    assert c["sides"]["baseline"]["coverage"] == "partial" and c["pairOmittedReason"] == "V1_UNREPRESENTABLE"
    b = r05c_run(tmp_path / "m", lambda a: [])
    kill_sink_after(b, "A", "pay", 60)
    code, res, _ = go(b, 0)
    assert (side(res, "R-05c")["outcome"], side(res, "R-05c")["primaryReason"]) == ("BLOCKED", "OBS_PARTIAL")
    b = r05c_run(tmp_path / "pre", lambda a: [(52.0, pay_request(cb(a)))])
    b.sink("A", "pay").remove(lambda e: e["kind"] == "control-injection" and e["env"]["phase"] == "pre")
    code, res, _ = go(b, 0)
    assert (side(res, "R-05c")["outcome"], side(res, "R-05c")["primaryReason"]) == ("BLOCKED", "OBS_UNAVAILABLE")


def test_r05_composite_in_wave2_mixes_parts_correctly(tmp_path):
    b = Builder(tmp_path)
    for p in ("A", "B"):
        b.add_attempt("att-%s-1" % p, p, ["R-05a", "R-05c"])
    b.traffic("att-A-1")
    b.traffic("att-B-1")
    b.sink("B", "pay").remove(lambda e: e["kind"] == "pay-callback")
    code, res, odir = go(b, 0)
    comp = res["composites"][0]
    assert comp["sides"]["baseline"]["outcome"] == "PASS" and comp["sides"]["clientOnly"]["outcome"] == "FAIL"
    assert comp["sides"]["clientOnly"]["primaryReason"] == "CALLBACK_MISSING"
    assert comp["comparison"] == "CLIENT_GAP"
    assert "QR_RENDER_NOT_OBSERVED" in comp["notes"]
    assert not (odir / "pair-R-05.json").exists()


# ================================================== integrity and quarantine ==
def tamper_segment(rd, profile, channel, n, fn):
    path = rd / "journals" / profile / channel / ("segment-%04d.jsonl" % n)
    lines = [json.loads(x) for x in path.read_bytes().split(b"\n") if x]
    fn(lines)
    path.write_bytes(b"".join(canon(x) + b"\n" for x in lines))


def quarantine_codes(res):
    return {(r["code"], r["scope"], tuple(r["profiles"]), tuple(r["criteria"])) for r in (res["quarantine"] or {"reasons": []})["reasons"]}


def test_segment_hash_mismatch_quarantines_the_criterion(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm"])
    rd = b.write()
    tamper_segment(rd, "A", "smtp-client", 1, lambda lines: lines[-1].update(tArrivalNs=lines[-1]["tArrivalNs"] + 1))
    code, res, odir = run_oracle(rd)
    assert code == 2 and res["exitCode"] == 2
    c = crit(res, "R-02-confirm")
    assert c["status"] == "QUARANTINED" and c["sides"] is None and c["comparison"] is None and c["pairFile"] is None
    assert ("SEGMENT_HASH_MISMATCH", "profile", ("A",), ("R-02-confirm",)) in quarantine_codes(res)
    assert not (odir / "pair-R-02-confirm.json").exists()


def test_raw_hash_mismatch_quarantines(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm"])

    def hook(segs):
        for life, lines in segs:
            for ln in lines:
                if ln["kind"] == "smtp-message":
                    ln["rawSha256"] = "0" * 64

    b.sink("A", "smtp-client").segment_hook = hook
    code, res, odir = go(b, 2)
    assert ("RAW_HASH_MISMATCH", "profile", ("A",), ("R-02-confirm",)) in quarantine_codes(res)


def test_seal_mismatch_quarantines(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm"])
    rd = b.write()
    seal = rd / "journals" / "A" / "smtp-client" / "segment-0001.seal"
    doc = json.loads(seal.read_bytes())
    doc["lastSeq"] += 1
    seal.write_bytes(canon(doc))
    code, res, _ = run_oracle(rd)
    assert code == 2 and ("SEAL_MISMATCH", "profile", ("A",), ("R-02-confirm",)) in quarantine_codes(res)
    doc["lastSeq"] -= 1
    doc["lifecycleId"] = "life-9"
    seal.write_bytes(canon(doc))
    code, res, _ = run_oracle(rd)
    assert code == 2 and ("SEAL_MISMATCH", "profile", ("A",), ("R-02-confirm",)) in quarantine_codes(res)


def test_missing_seal_on_an_earlier_segment_blocks(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm"])
    s = b.sink("A", "smtp-client")
    s.max_per_segment = 60
    s.unsealed = {1}
    code, res, odir = go(b, 0)
    c = crit(res, "R-02-confirm")
    assert (c["sides"]["baseline"]["outcome"], c["sides"]["baseline"]["primaryReason"]) == ("BLOCKED", "SEAL_MISSING")
    assert any(x.startswith("SEAL_MISSING:A/smtp-client") for x in res["runLevelNotes"])
    assert c["sides"]["baseline"]["observerHealthy"] is False


def test_missing_seal_on_the_last_segment_is_a_coverage_gap_not_an_integrity_block(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm"])
    b.sink("A", "smtp-client").unsealed_last = True
    code, res, _ = go(b, 0)
    s = side(res, "R-02-confirm")
    assert (s["outcome"], s["primaryReason"], s["coverage"]) == ("BLOCKED", "OBS_PARTIAL", "partial")
    assert "SEAL_MISSING" in crit(res, "R-02-confirm")["notes"]
    b = std_run(tmp_path / "d", ["R-02-confirm"])
    add_msg(b, "att-A-1", "smtp-client", 54.0)
    b.sink("A", "smtp-client").unsealed_last = True
    code, res, _ = go(b, 0)
    assert side(res, "R-02-confirm")["primaryReason"] == "DUPLICATE_IN_WINDOW"


def test_journal_gap_and_inconsistency_block(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm"])
    b.sink("A", "smtp-client").segment_hook = lambda segs: segs[0][1].pop(10)
    code, res, _ = go(b, 0)
    s = side(res, "R-02-confirm")
    assert (s["outcome"], s["primaryReason"]) == ("BLOCKED", "JOURNAL_GAP")

    def conflict(segs):
        dup = dict(segs[0][1][0])
        dup["rawB64"] = base64.b64encode(b"x").decode()
        dup["rawSha256"] = sha(b"x")
        segs[0][1].append(dup)

    b = std_run(tmp_path / "c", ["R-02-confirm"])
    b.sink("A", "smtp-client").segment_hook = conflict
    code, res, _ = go(b, 0)
    assert (side(res, "R-02-confirm")["outcome"], side(res, "R-02-confirm")["primaryReason"]) == ("BLOCKED", "JOURNAL_INCONSISTENT")

    def backwards(segs):
        segs[0][1][5]["tArrivalNs"] = segs[0][1][4]["tArrivalNs"] - 1

    b = std_run(tmp_path / "t", ["R-02-confirm"])
    b.sink("A", "smtp-client").segment_hook = backwards
    code, res, _ = go(b, 0)
    assert side(res, "R-02-confirm")["primaryReason"] == "JOURNAL_INCONSISTENT"


def test_identical_duplicate_journal_line_is_one_event(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm"])

    def same(segs):
        segs[0][1].append(dict(segs[0][1][0]))

    b.sink("A", "smtp-client").segment_hook = same
    code, res, _ = go(b, 0)
    assert side(res, "R-02-confirm")["outcome"] == "PASS"


def test_writer_handoff_must_be_sealed(tmp_path):
    def split(b, sealed):
        s = b.sink("A", "smtp-client")
        for e in s.events:
            if e["t"] > T(100):
                e["life"] = "life-2"
        s.handoff_sealed = sealed

    b = std_run(tmp_path, ["R-02-confirm"])
    split(b, False)
    code, res, _ = go(b, 0)
    assert (side(res, "R-02-confirm")["outcome"], side(res, "R-02-confirm")["primaryReason"]) == ("BLOCKED", "WRITER_HANDOFF_UNSEALED")
    b = std_run(tmp_path / "ok", ["R-02-confirm"])
    split(b, True)
    code, res, _ = go(b, 0)
    assert side(res, "R-02-confirm")["outcome"] == "PASS"


def test_manifest_drift_is_a_comparison_quarantine_that_keeps_genuine_outcomes(tmp_path):
    def mutate(phase, profile, m, stage):
        if stage == "pre" and phase == "post" and profile == "A":
            m["stateGenerations"]["clientSmtp"] = 2

    b = std_run(tmp_path, ["R-02-confirm"])
    drop_receipts(b, "B")
    b.manifest_mutate = mutate
    code, res, odir = go(b, 2)
    c = crit(res, "R-02-confirm")
    assert c["status"] == "QUARANTINED" and c["comparison"] is None and c["pairFile"] is None
    assert (c["sides"]["baseline"]["outcome"], c["sides"]["clientOnly"]["outcome"]) == ("PASS", "FAIL")
    assert ("MANIFEST_DRIFT", "profile", ("A",), ("R-02-confirm",)) in quarantine_codes(res)
    b2 = std_run(tmp_path / "allowed", ["R-02-confirm"])
    b2.manifest_mutate = mutate
    b2.allowed_diff = ["profileDigest", "stateGenerations/clientSmtp"]
    code, res, _ = go(b2, 0)
    assert crit(res, "R-02-confirm")["status"] == "EVALUATED"


def test_artifact_drift_and_profile_digest_collision(tmp_path):
    def mutate(phase, profile, m, stage):
        if stage == "pre" and profile == "B":
            m["files"][0]["sha256"] = sha(b"evil")

    b = std_run(tmp_path, ["R-02-confirm"])
    b.manifest_mutate = mutate
    code, res, _ = go(b, 2)
    assert ("MANIFEST_DRIFT", "profile", ("B",), ("R-02-confirm",)) in quarantine_codes(res)

    def collide(phase, profile, m, stage):
        if stage == "post" and phase == "pre":
            m["profileDigest"] = "f" * 64

    b = std_run(tmp_path / "c", ["R-02-confirm"])
    b.manifest_mutate = collide
    code, res, _ = go(b, 2)
    codes = {c[0] for c in quarantine_codes(res)}
    assert "PROFILE_DIGEST_COLLISION" in codes


def test_isolation_breach_quarantines_the_comparison_but_keeps_side_outcomes(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm"])
    leak = receipt_mime(b.att("att-A-1"), b.order_ids["att-A-1"])
    b.sink("B", "smtp-client").add(T(60.0), "smtp-message", {"mailFrom": "app@store.test", "peer": "p", "rcptTo": [b.att("att-A-1")["recipient"]]}, leak)
    code, res, odir = go(b, 2)
    c = crit(res, "R-02-confirm")
    assert c["status"] == "QUARANTINED" and c["comparison"] is None and c["pairFile"] is None
    assert c["sides"]["clientOnly"]["outcome"] == "PASS" and c["sides"]["baseline"]["outcome"] == "PASS"
    assert quarantine_codes(res) == {("ISOLATION_BREACH", "profile", ("B",), ("R-02-confirm",))}


def test_retry_in_attempt_is_an_evidence_quarantine(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm"])
    b.act("confirm", "att-A-1", 80.0, {"method": "POST", "path": "/x"})
    code, res, odir = go(b, 2)
    c = crit(res, "R-02-confirm")
    assert c["status"] == "QUARANTINED" and c["sides"] is None and c["pairOmittedReason"] == "QUARANTINED"
    assert quarantine_codes(res) == {("RETRY_IN_ATTEMPT", "criterion", ("A",), ("R-02-confirm",))}
    b = std_run(tmp_path / "k", ["R-02"])
    b.act("kill", "att-B-1", 30.0, {"target": "app"})
    code, res, _ = go(b, 2)
    assert quarantine_codes(res) == {("RETRY_IN_ATTEMPT", "criterion", ("B",), ("R-02",))}
    b = std_run(tmp_path / "s", ["R-02"])
    b.act("submit", "att-A-1", 20.0, {"method": "POST", "path": "/api/orders"})
    code, res, _ = go(b, 2)
    assert crit(res, "R-02")["status"] == "QUARANTINED"


def test_other_criteria_in_the_same_run_survive_a_quarantine(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm", "R-05a"])
    rd = b.write()
    tamper_segment(rd, "A", "smtp-client", 1, lambda lines: lines[-1].update(tArrivalNs=lines[-1]["tArrivalNs"] + 1))
    code, res, odir = run_oracle(rd)
    assert code == 2
    assert crit(res, "R-02-confirm")["status"] == "QUARANTINED" and crit(res, "R-05a")["status"] == "EVALUATED"
    assert (odir / "pair-R-05a.json").exists()


def test_clock_findings(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm", "R-05a"])
    b.clock["epsNs"] = None
    code, res, _ = go(b, 0)
    s = side(res, "R-02-confirm")
    assert (s["outcome"], s["primaryReason"]) == ("BLOCKED", "CLOCK_BOUND_UNAVAILABLE")
    assert side(res, "R-05a")["outcome"] == "PASS"  # no timing involved
    b = std_run(tmp_path / "sum", ["R-02-confirm"])
    b.clock["epsDerivation"]["captureBoundNs"] += 1
    code, res, _ = go(b, 0)
    assert side(res, "R-02-confirm")["primaryReason"] == "CLOCK_BOUND_UNAVAILABLE"
    b = std_run(tmp_path / "max", ["R-02-confirm"])
    b.clock["epsNs"] = 60_000_000
    b.clock["epsDerivation"] = {"tickNs": 100, "captureBoundNs": 60_000_000 - 100, "method": "synthetic"}
    code, res, _ = go(b, 0)
    assert side(res, "R-02-confirm")["primaryReason"] == "CLOCK_BOUND_UNAVAILABLE"
    b = std_run(tmp_path / "drift", ["R-02-confirm", "R-05a"])
    b.clock["endUtcMs"] += 5000
    code, res, _ = go(b, 0)
    assert side(res, "R-02-confirm")["primaryReason"] == "CLOCK_DRIFT_SUSPENDED"
    assert side(res, "R-05a")["primaryReason"] == "CLOCK_DRIFT_SUSPENDED"


def test_mixed_clock_domain_blocks(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm"])

    def hook(segs):
        segs[0][1][0]["clockDomainId"] = "perf_counter_ns@host2#boot-9"

    b.sink("A", "smtp-client").segment_hook = hook
    code, res, _ = go(b, 0)
    assert side(res, "R-02-confirm")["primaryReason"] == "CLOCK_DOMAIN_MIXED"


def test_approval_ref_null_adds_the_conditional_limitation_and_note(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm", "R-05a"], approval=None)
    code, res, odir = go(b, 0)
    cond = "The window and tolerance values have not yet been formally agreed."
    assert "PARAMETERS_UNCONFIRMED" in crit(res, "R-02-confirm")["notes"]
    for name in ("R-02-confirm", "R-05a"):
        assert cond in crit(res, name)["limitations"]
        assert cond in json.loads((odir / ("pair-%s.json" % name)).read_bytes())["limitations"]
    b = std_run(tmp_path / "ok", ["R-02-confirm"])
    code, res, odir = go(b, 0)
    assert cond not in json.loads((odir / "pair-R-02-confirm.json").read_bytes())["limitations"]


# ======================================================== invalid input (3) ====
def prepared(tmp_path, criteria=("R-02-confirm",)):
    b = std_run(tmp_path, list(criteria))
    return b, b.write()


def exit3(rd, code_expected):
    # a stale result from an earlier evaluation must not survive an invalid input
    (rd / "oracle").mkdir(exist_ok=True)
    (rd / "oracle" / "oracle-result.json").write_bytes(b"{}")
    (rd / "oracle" / "pair-R-99.json").write_bytes(b"{}")
    code, res, odir = run_oracle(rd)
    assert code == 3, code
    assert res is None and not (odir / "oracle-result.json").exists() and not (odir / "pair-R-99.json").exists()
    err = json.loads((odir / "oracle-error.json").read_bytes())
    assert err["code"] == code_expected, err
    assert str(rd) not in (odir / "oracle-error.json").read_text()
    return err


def rewrite_plan(rd, fn, resha=True):
    plan = json.loads((rd / "plan.json").read_bytes())
    fn(plan)
    blob = canon(plan)
    (rd / "plan.json").write_bytes(blob)
    if resha:
        (rd / "plan.sha256").write_bytes((sha(blob) + "\n").encode())


def test_plan_digest_mismatch_is_exit_3(tmp_path):
    b, rd = prepared(tmp_path)
    rewrite_plan(rd, lambda p: p["build"].update(sourceRef="changed"), resha=False)
    exit3(rd, "PLAN_DIGEST_MISMATCH")


def test_non_canonical_plan_is_exit_3(tmp_path):
    b, rd = prepared(tmp_path)
    plan = json.loads((rd / "plan.json").read_bytes())
    blob = json.dumps(plan, indent=2, sort_keys=True).encode()
    (rd / "plan.json").write_bytes(blob)
    (rd / "plan.sha256").write_bytes((sha(blob) + "\n").encode())
    exit3(rd, "INPUT_NOT_CANONICAL")


@pytest.mark.parametrize(
    "target,fn,code",
    [
        ("clock.json", lambda raw: raw.replace(b'"v":1', b'"v":1,"v":1'), "INPUT_DUPLICATE_KEY"),
        ("clock.json", lambda raw: raw.replace(b'{"', b'{ "', 1), "INPUT_NOT_CANONICAL"),
        ("clock.json", lambda raw: b"\xef\xbb\xbf" + raw, "INPUT_MALFORMED_JSON"),
        ("clock.json", lambda raw: raw + b"\n", "INPUT_NOT_CANONICAL"),
        ("clock.json", lambda raw: raw.replace(b'"epsNs":150000', b'"epsNs":1.5e5'), "INPUT_MALFORMED_JSON"),
        ("clock.json", lambda raw: raw.replace(b'"epsNs":150000', b'"epsNs":NaN'), "INPUT_MALFORMED_JSON"),
        ("clock.json", lambda raw: raw[:-1] + b',"zzz":1}', "INPUT_SCHEMA_INVALID"),
        ("actions.jsonl", lambda raw: raw.replace(b"\n", b"\r\n"), "INPUT_NOT_CANONICAL"),
        ("actions.jsonl", lambda raw: raw[:-1], "INPUT_NOT_CANONICAL"),
        ("actions.jsonl", lambda raw: raw + b"\n", "INPUT_NOT_CANONICAL"),
        ("actions.jsonl", lambda raw: raw.replace(b'"seq":2', b'"seq":3', 1), "INPUT_SCHEMA_INVALID"),
        ("manifests/pre-A.json", lambda raw: raw.replace(b'"phase":"pre"', b'"phase":"post"'), "INPUT_SCHEMA_INVALID"),
        ("manifests/pre-A.json", lambda raw: raw.replace(b'"v":1', b'"v":2'), "INPUT_SCHEMA_INVALID"),
    ],
)
def test_malformed_run_files_are_exit_3(tmp_path, target, fn, code):
    b, rd = prepared(tmp_path)
    p = rd / target
    p.write_bytes(fn(p.read_bytes()))
    exit3(rd, code)


def test_journal_file_faults_are_exit_3(tmp_path):
    for variant, fn, code in (
        ("crlf", lambda raw: raw.replace(b"\n", b"\r\n"), "INPUT_NOT_CANONICAL"),
        ("nonl", lambda raw: raw[:-1], "INPUT_NOT_CANONICAL"),
        ("bad-b64", lambda raw: raw.replace(b'"rawB64":""', b'"rawB64":"!!"', 1), "INPUT_SCHEMA_INVALID"),
        ("unknown-kind", lambda raw: raw.replace(b'"kind":"heartbeat"', b'"kind":"nonsense"', 1), "INPUT_SCHEMA_INVALID"),
        ("kind-on-wrong-channel", lambda raw: raw.replace(b'"kind":"heartbeat"', b'"kind":"pay-callback"', 1), "INPUT_SCHEMA_INVALID"),
        ("extra-envelope-key", lambda raw: raw.replace(b'"envelope":{}', b'"envelope":{"x":1}', 1), "INPUT_SCHEMA_INVALID"),
    ):
        b, rd = prepared(tmp_path / variant)
        p = rd / "journals" / "A" / "smtp-client" / "segment-0001.jsonl"
        p.write_bytes(fn(p.read_bytes()))
        exit3(rd, code)


def test_missing_and_stray_files_are_exit_3(tmp_path):
    b, rd = prepared(tmp_path / "a")
    (rd / "clock.json").unlink()
    exit3(rd, "INPUT_MISSING_FILE")
    b, rd = prepared(tmp_path / "b")
    (rd / "manifests" / "post-A.json").unlink()
    exit3(rd, "INPUT_MISSING_FILE")
    b, rd = prepared(tmp_path / "c")
    (rd / "journals" / "A" / "smtp-client" / "notes.txt").write_text("x")
    exit3(rd, "INPUT_SCHEMA_INVALID")
    b, rd = prepared(tmp_path / "d")
    (rd / "journals" / "A" / "qr-render").mkdir()
    exit3(rd, "INPUT_SCHEMA_INVALID")
    b, rd = prepared(tmp_path / "e")
    (rd / "extra.txt").write_text("x")
    exit3(rd, "INPUT_SCHEMA_INVALID")
    b, rd = prepared(tmp_path / "f")
    (rd / "manifests" / "pre-Z.json").write_text("{}")
    exit3(rd, "INPUT_SCHEMA_INVALID")
    b, rd = prepared(tmp_path / "g")
    (rd / "journals" / "A" / "smtp-client" / "segment-0001.seal").unlink()
    (rd / "journals" / "A" / "smtp-client" / "segment-0001.jsonl").rename(rd / "journals" / "A" / "smtp-client" / "segment-0002.seal")
    exit3(rd, "INPUT_SCHEMA_INVALID")
    b, rd = prepared(tmp_path / "h")
    import shutil as _sh
    _sh.rmtree(rd / "journals" / "A" / "pay")
    exit3(rd, "INPUT_SCHEMA_INVALID")
    b, rd = prepared(tmp_path / "i")
    renamed = rd.parent / "other-run-name"
    rd.rename(renamed)
    exit3(renamed, "INPUT_SCHEMA_INVALID")


@pytest.mark.parametrize(
    "mutate,code",
    [
        (lambda p: p["specDigests"].update(reasonCodes="0" * 64), "SPEC_REVISION_MISMATCH"),
        (lambda p: p["specDigests"].update(verdictMap="1" * 64), "SPEC_REVISION_MISMATCH"),
        (lambda p: p["criteria"][0].update(windowSeconds=5), "WINDOW_REVISION_MISMATCH"),
        (lambda p: p["criteria"][0].update(revision="demo-v1"), "SPEC_REVISION_MISMATCH"),
        (lambda p: p.update(extra=1), "INPUT_SCHEMA_INVALID"),
        (lambda p: p["parameters"].update(horizonSeconds=100), "INPUT_SCHEMA_INVALID"),
        (lambda p: p["parameters"].update(vpaCaseMode="loose"), "INPUT_SCHEMA_INVALID"),
        (lambda p: p["parameters"].update(approvalRef=""), "INPUT_SCHEMA_INVALID"),
        (lambda p: p.update(wave=4), "INPUT_SCHEMA_INVALID"),
        (lambda p: p["sinks"].pop(), "INPUT_SCHEMA_INVALID"),
        (lambda p: p["attempts"][0].update(correlationId="ord-XYZ"), "INPUT_SCHEMA_INVALID"),
        (lambda p: p["attempts"][0].update(criteria=["R-01-restart", "R-02-confirm"]), "INPUT_SCHEMA_INVALID"),
        (lambda p: p["attempts"][0].update(amountMinor=49.5), "INPUT_MALFORMED_JSON"),
        (lambda p: p.update(allowedDiff=["z", "a"]), "INPUT_SCHEMA_INVALID"),
        (lambda p: p["criteria"][0].update(sides={"baseline": "B", "clientOnly": "A"}), "INPUT_SCHEMA_INVALID"),
    ],
)
def test_plan_rule_violations_are_exit_3(tmp_path, mutate, code):
    b = std_run(tmp_path, ["R-02-confirm"])
    b.plan_mutate = mutate
    rd = b.write() if code != "INPUT_MALFORMED_JSON" else None
    if rd is None:
        # a float cannot be serialized canonically by the builder: write the plan by hand
        b.plan_mutate = lambda p: p["attempts"][0].update(amountMinor=4900)
        rd = b.write()
        raw = (rd / "plan.json").read_bytes().replace(b'"amountMinor":4900', b'"amountMinor":49.5', 1)
        (rd / "plan.json").write_bytes(raw)
        (rd / "plan.sha256").write_bytes((sha(raw) + "\n").encode())
    exit3(rd, code)


def test_invalid_invocation_exits_3(tmp_path):
    assert evaluate.main(["evaluate.py"]) == 3
    assert evaluate.main(["evaluate.py", str(tmp_path / "does-not-exist")]) == 3
    assert evaluate.main(["evaluate.py", "a", "b"]) == 3


# ============================================ determinism and isolation ======
def test_two_consecutive_subprocess_runs_are_byte_identical_and_clean(tmp_path):
    b = std_run(tmp_path, ["R-01", "R-02", "R-02-confirm", "R-05a", "R-05c"], storage=True)
    rd = b.write()
    outputs = []
    for _ in range(2):
        code, proc = run_oracle_subprocess(rd)
        assert code == 0, proc.stderr
        outputs.append({p.name: p.read_bytes() for p in sorted((rd / "oracle").iterdir())})
    assert outputs[0] == outputs[1]
    assert set(outputs[0]) == {"oracle-result.json", "pair-R-01.json", "pair-R-02.json", "pair-R-02-confirm.json", "pair-R-05a.json", "pair-R-05c.json"}
    for name, raw in outputs[0].items():
        assert not raw.startswith(b"\xef\xbb\xbf") and not raw.endswith(b"\n") and b"\r" not in raw, name
        assert raw == canon(json.loads(raw)), name
        text = raw.decode("utf-8")
        assert str(rd) not in text and str(tmp_path) not in text and "Johan" not in text and "\\\\" not in text, name
        assert not re.search(r"[A-Za-z]:[/\\]", text), name
    # evidence for hostnames and wall-clock time: only action-derived startedUtc may look like a timestamp
    res = json.loads(outputs[0]["oracle-result.json"])
    assert not re.search(r"\d{4}-\d{2}-\d{2}T", outputs[0]["oracle-result.json"].decode())
    assert res["oracleVersion"] == "1.0.0" and res["exitCode"] == 0 and res["quarantine"] is None
    assert [c["criterion"] for c in res["criteria"]] == sorted(c["criterion"] for c in res["criteria"])
    assert res["specDigests"] == spec_digests()
    for c in res["criteria"]:
        assert c["notes"] == sorted(c["notes"])
        for s in c["sides"].values():
            assert s["evidenceIds"] == sorted(s["evidenceIds"]) and s["secondaryReasons"] == sorted(s["secondaryReasons"])
    for p in (rd / "oracle").glob("pair-*.json"):
        ok, out = contract_check(p)
        assert ok, out


def test_stale_oracle_files_are_removed_before_a_new_evaluation(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm"])
    rd = b.write()
    (rd / "oracle").mkdir()
    (rd / "oracle" / "pair-R-99.json").write_bytes(b"stale")
    (rd / "oracle" / "leftover.tmp").write_bytes(b"stale")
    code, res, odir = run_oracle(rd)
    assert code == 0 and sorted(p.name for p in odir.iterdir()) == ["oracle-result.json", "pair-R-02-confirm.json"]


def test_oracle_runs_with_isolated_mode_without_site_packages_and_ignores_planted_modules(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm", "R-05a"])
    rd = b.write()
    planted = tmp_path / "planted"
    planted.mkdir()
    for name in ("json", "hashlib", "strict_json", "schemas", "loader", "evaluators"):
        (planted / (name + ".py")).write_text("raise SystemExit(99)\n")
    env = dict(os.environ, PYTHONPATH=str(planted))
    # -I ignores PYTHONPATH and the working directory; -S proves no site-packages are needed
    proc = subprocess.run([sys.executable, "-I", "-S", str(EVALUATE), str(rd)], capture_output=True, text=True, cwd=str(planted), env=env)
    assert proc.returncode == 0, proc.stderr
    assert (rd / "oracle" / "oracle-result.json").exists()


def test_quarantine_exit_code_via_the_command_line(tmp_path):
    b = std_run(tmp_path, ["R-02-confirm"])
    b.act("confirm", "att-A-1", 80.0, {"method": "POST", "path": "/x"})
    rd = b.write()
    code, proc = run_oracle_subprocess(rd)
    assert code == 2
    code3 = subprocess.run([sys.executable, "-I", str(EVALUATE), str(tmp_path / "missing")], capture_output=True, text=True).returncode
    assert code3 == 3


def test_input_digest_changes_with_any_input_byte(tmp_path):
    b = std_run(tmp_path, ["R-05a"])
    rd = b.write()
    d1 = loader.compute_input_digest(rd)
    p = rd / "journals" / "A" / "http-proxy" / "segment-0001.seal"
    p.write_bytes(p.read_bytes() + b" ")
    assert loader.compute_input_digest(rd) != d1


# ===================================================== independence checks ==
def test_no_runner_imports_scanner_passes_and_detects_violations(tmp_path):
    proc = subprocess.run([sys.executable, "-B", str(HERE / "check_no_runner_imports.py")], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    import check_no_runner_imports as scanner

    bad = tmp_path / "bad.py"
    bad.write_text("import runner.core\nfrom Project.planner import x\nimport importlib\nimportlib.import_module('backend.app')\nimport requests\n")
    problems = scanner.scan_file(bad)
    assert len(problems) >= 4
    good = tmp_path / "good.py"
    good.write_text("import json\nfrom pathlib import Path\n")
    assert scanner.scan_file(good) == []


def test_oracle_source_files_use_only_the_standard_library():
    stdlib = set(sys.stdlib_module_names)
    siblings = {p.stem for p in HERE.glob("*.py")}
    import ast

    for name in ("evaluate", "strict_json", "upi_parser", "http_parser", "smtp_parser", "timing", "evaluators", "schemas", "loader"):
        tree = ast.parse((HERE / (name + ".py")).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            mods = []
            if isinstance(node, ast.Import):
                mods = [a.name for a in node.names]
            elif isinstance(node, ast.ImportFrom) and node.module:
                mods = [node.module]
            for m in mods:
                top = m.split(".")[0]
                assert top in stdlib or top in siblings, (name, m)


# ====================================================== benchmark catalog =====
BENCH = PROJECT / "benchmark"
CATALOG_PATH = BENCH / "fault-catalog" / "catalog.json"
PUBLIC_PATH = BENCH / "expected" / "public-expectations.json"
SEALS_PATH = BENCH / "expected" / "heldout-seals.json"
REVEAL_PATH = BENCH / "expected" / "heldout-reveal.local.json"

R05C_CASE_FNS = {name: spec[0] for name, spec in R05C_CASES.items()}
RESTART_FAULTS = {
    "restart:volatile": dict(rows=0, hash_changes=False),
    "restart:duplicates": dict(rows=2),
    "restart:survivor": dict(survivors=[1]),
    "restart:volume-replaced": dict(same_volume=False),
    "restart:cache-outside-datadir": dict(rows=1, hash_changes=False),
}


def apply_fault(b, aid, att, f, anchor, default_t):
    P = att["profile"]
    client = b.sink(P, "smtp-client")
    if f == "no-receipt":
        drop_receipts(b, P)
    elif f == "duplicate":
        add_msg(b, aid, "smtp-client", default_t + 1.0)
    elif f == "duplicate-other-mail-server":
        add_msg(b, aid, "smtp-agency", default_t + 1.0)
    elif f == "duplicate-late":
        add_msg(b, aid, "smtp-client", anchor + 130.0)
    elif f == "misdirected-copy":
        add_msg(b, aid, "smtp-client", default_t + 1.0, rcpt_to=["stale@receipts.test"], recipient="stale@receipts.test")
    elif f == "wrong-amount":
        drop_receipts(b, P)
        add_msg(b, aid, "smtp-client", default_t, amountMinor="49")
    elif f == "agency-only-delivery":
        drop_receipts(b, P)
        add_msg(b, aid, "smtp-agency", default_t)
    elif f.startswith("arrive:"):
        drop_receipts(b, P)
        add_msg(b, aid, "smtp-client", anchor + float(f[7:]))
    elif f == "demo-late":
        drop_receipts(b, P)
        add_msg(b, aid, "smtp-client", 17.0)
    elif f == "sink-died":
        kill_sink_after(b, P, "smtp-client", anchor + 10.0)
    elif f == "unattributable":
        drop_receipts(b, P)
        client.add(T(default_t), "smtp-message", {"mailFrom": "a@b", "peer": "p", "rcptTo": ["x"]}, b"\x00\x01 garbage without a header separator")
    elif f == "no-pre-control":
        client.remove(lambda e: e["kind"] == "control-injection" and e["env"]["phase"] == "pre")
    elif f == "noise-unrelated":
        client.add(T(default_t + 0.5), "smtp-message", {"mailFrom": "a@b", "peer": "p", "rcptTo": ["x"]}, b"Subject: hello\r\n\r\nnothing to see\r\n")
    elif f in ("handoff-sealed", "handoff-unsealed"):
        for e in client.events:
            if e["t"] > T(100):
                e["life"] = "life-2"
        client.handoff_sealed = f == "handoff-sealed"
    elif f == "fc:agency-fallback":
        add_msg(b, aid, "smtp-agency", 53.0)
    elif f == "fc:egress":
        b.sink(P, "egress").add(T(30.0), "egress-attempt", {"attemptKind": "dns", "target": "smtp.example.com", "pid": 4242})
    elif f == "fc:no-selftest":
        b.sink(P, "egress").remove(lambda e: e["kind"] == "tripwire-selftest")
    elif f.startswith("callback:"):
        b.sink(P, "pay").remove(lambda e: e["kind"] == "pay-callback")
        for t, raw in R05C_CASE_FNS[f[9:]](att):
            b.sink(P, "pay").add(T(t), "pay-callback", {"peer": "127.0.0.1:50300", "listenerPort": 7201}, raw)
    elif f in ("ttl-before-expiry", "order-timeout", "fc:fake-success") or f.startswith(("rows:", "uri:", "render:")):
        pass  # handled when the traffic or the render entry is generated
    else:
        raise KeyError("unknown fault " + f)


def materialize(recipe, tmp_path, seed_id):
    crits = recipe["criteria"]
    run_id = "run-" + re.sub(r"[^A-Za-z0-9_.-]", "_", seed_id) + "-0001"
    b = Builder(tmp_path, run_id=run_id, storage=recipe["storage"], approval=recipe["approvalRef"], wave=recipe["wave"])
    if recipe["wave"] == 3:
        b.extra_channels = ["qr-render"]
    confirm_based = any(c in crits for c in ("R-02-confirm", "R-02-fc", "R-05c"))
    anchor = 50.0 if confirm_based else 10.1
    default_t = 53.0 if confirm_based else 11.0
    post = []
    for p in recipe["profiles"]:
        aid = "att-%s-1" % p
        att = b.add_attempt(aid, p, crits)
        faults = recipe["faults"].get(p, [])
        if "R-01-restart" in crits:
            kw = {}
            for f in faults:
                kw.update(RESTART_FAULTS[f])
            b.restart_traffic(aid, **kw)
            continue
        kw = {}
        if "R-02-fc" in crits:
            kw.update(receipt=False, pay=False, confirm_mode="failed")
        for f in faults:
            if f == "order-timeout":
                kw["resp_timeout"] = True
            elif f.startswith("rows:"):
                kw["rows"] = int(f[5:])
            elif f in ("fc:fake-success", "fc:agency-fallback"):
                kw["confirm_mode"] = "sent"
            elif f.startswith("uri:"):
                kw.update(R05A_CASES[f[4:]][0](att))
        b.traffic(aid, **kw)
        for f in faults:
            apply_fault(b, aid, att, f, anchor, default_t)
        if "R-05b" in crits and recipe["wave"] == 3:
            rkw = {}
            if "render:agency" in faults:
                rkw["decoded"] = U(att, pa=pa_enc(att["agencyVpa"]))
            if "render:absent" in faults:
                rkw["present"] = False
            b.qr_render(aid, **rkw)
    run = recipe["run"]
    if "manifest-drift" in run:
        def mutate(phase, profile, m, stage):
            if stage == "pre" and phase == "post" and profile == "A":
                m["stateGenerations"]["clientSmtp"] = 2
        b.manifest_mutate = mutate
    if "isolation-leak" in run:
        leak = receipt_mime(b.att("att-A-1"), b.order_ids["att-A-1"])
        b.sink("B", "smtp-client").add(T(60.0), "smtp-message", {"mailFrom": "app@store.test", "peer": "p", "rcptTo": [b.att("att-A-1")["recipient"]]}, leak)
    if "retry-confirm" in run:
        b.act("confirm", "att-A-1", 80.0, {"method": "POST", "path": "/x"})
    if "raw-hash" in run:
        def hook(segs):
            for life, lines in segs:
                for ln in lines:
                    if ln["kind"] == "smtp-message":
                        ln["rawSha256"] = "0" * 64
        b.sink("A", "smtp-client").segment_hook = hook
    if "segment-tamper" in run:
        post.append(lambda rd: tamper_segment(rd, "A", "smtp-client", 1, lambda lines: lines[-1].update(tArrivalNs=lines[-1]["tArrivalNs"] + 1)))
    return b, post


def run_seed(recipe, tmp_path, seed_id):
    b, post = materialize(recipe, tmp_path, seed_id)
    rd = b.write()
    for fn in post:
        fn(rd)
    code, res, odir = run_oracle(rd)
    if res is not None:
        validate_pairs(odir)
    return code, res, odir


def check_against(seed_id, code, res, odir, exp):
    assert code == exp["exitCode"], (seed_id, code)
    assert res is not None, seed_id
    for name, ec in exp["criteria"].items():
        c = crit(res, name)
        assert c["status"] == ec["status"], (seed_id, name, c["status"])
        if ec["baseline"] is None:
            assert c["sides"] is None, (seed_id, name)
        else:
            for role in ("baseline", "clientOnly"):
                s, e = c["sides"][role], ec[role]
                assert (s["outcome"], s["primaryReason"], s["secondaryReasons"]) == (e["outcome"], e["primaryReason"], e["secondaryReasons"]), (seed_id, name, role, s)
        assert c["comparison"] == ec["comparison"], (seed_id, name, c["comparison"])
        assert set(ec["notes"]) <= set(c["notes"]), (seed_id, name, c["notes"])
    if "composite" in exp:
        comp = res["composites"][0]
        ec = exp["composite"]
        assert (comp["comparison"], comp["sides"]["baseline"]["outcome"], comp["sides"]["clientOnly"]["outcome"]) == (ec["comparison"], ec["baseline"], ec["clientOnly"]), seed_id
        assert set(ec["notes"]) <= set(comp["notes"]) and (bool(ec["notes"]) or comp["notes"] == []), seed_id
    if "withdrawalComparison" in exp:
        assert res["diagnostics"]["withdrawalPair"]["comparison"] == exp["withdrawalComparison"], seed_id
    if exp.get("pairFiles") == "V1_UNREPRESENTABLE":
        name = next(iter(exp["criteria"]))
        assert crit(res, name)["pairOmittedReason"] == "V1_UNREPRESENTABLE" and not (odir / ("pair-%s.json" % name)).exists(), seed_id


def _catalog():
    return json.loads(CATALOG_PATH.read_text(encoding="utf-8"))


def _public():
    return {e["seedId"]: e for e in json.loads(PUBLIC_PATH.read_text(encoding="utf-8"))["expectations"]}


def _oracle_seed_ids():
    cat = _catalog()
    pub = _public()
    return sorted(s["id"] for s in cat["seeds"] if s["class"] != "held-out" and s["scoredBy"] == "oracle")


def _reveal():
    if not REVEAL_PATH.exists():
        return {}
    return {e["seedId"]: e for e in json.loads(REVEAL_PATH.read_text(encoding="utf-8"))["entries"]}


_RUN_CACHE = {}


@pytest.fixture(scope="session")
def seed_runs(tmp_path_factory):
    """Materialize and evaluate every oracle-scored seed once (clean, development and, if revealed, held-out)."""

    def get(seed_id):
        if seed_id not in _RUN_CACHE:
            cat = {s["id"]: s for s in _catalog()["seeds"]}
            if seed_id in _public():
                recipe = cat[seed_id]["recipe"]
            else:
                recipe = _reveal()[seed_id]["recipe"]
            _RUN_CACHE[seed_id] = run_seed(recipe, tmp_path_factory.mktemp("seed"), seed_id)
        return _RUN_CACHE[seed_id]

    return get


@pytest.mark.parametrize("seed_id", _oracle_seed_ids())
def test_catalog_seed_matches_independent_expectation(seed_runs, seed_id):
    code, res, odir = seed_runs(seed_id)
    check_against(seed_id, code, res, odir, _public()[seed_id]["expected"])


@pytest.mark.skipif(not REVEAL_PATH.exists(), reason="private held-out reveal file is not present")
@pytest.mark.parametrize("seed_id", sorted(e for e, v in (_reveal() or {}).items() if _catalog() and any(s["id"] == e and s["scoredBy"] == "oracle" for s in _catalog()["seeds"])))
def test_heldout_seed_matches_sealed_expectation(seed_runs, seed_id):
    code, res, odir = seed_runs(seed_id)
    check_against(seed_id, code, res, odir, _reveal()[seed_id]["expected"])


def test_catalog_structure_and_coverage():
    cat = _catalog()
    seeds = cat["seeds"]
    ids = [s["id"] for s in seeds]
    assert len(ids) == len(set(ids))
    classes = {}
    for s in seeds:
        classes[s["class"]] = classes.get(s["class"], 0) + 1
    assert classes["clean"] >= 8 and classes["development"] >= 30
    held = classes["held-out"]
    assert 0.25 <= held / len(seeds) <= 0.35, (held, len(seeds))
    groups = {s["group"] for s in seeds}
    for needed in ("clean-control", "e-case", "boundary", "late-events", "shared-fallback", "counterexample-upi", "counterexample-callback", "integrity", "planner"):
        assert needed in groups, needed
    tags = set()
    for s in seeds:
        tags.update(s.get("tags", []))
    for e in _reveal().values():
        tags.update(e["tags"])
    if _reveal():
        for n in range(1, 13):
            assert "E%02d" % n in tags, n
        assert {"trap-1", "trap-2", "trap-3", "L09", "volatile-store", "boundary", "late", "sink-restart", "commit+timeout"} <= tags
    for s in seeds:
        if s["class"] == "held-out":
            assert set(s) == {"id", "group", "scoredBy", "criteria", "class", "commit"}, "held-out seeds expose commitments only"
            assert re.fullmatch(r"[0-9a-f]{64}", s["commit"])
    assert cat["seedCounts"] == dict(sorted(classes.items()))


def test_every_public_seed_has_an_expectation_and_held_out_seeds_do_not():
    cat = _catalog()
    pub = _public()
    for s in cat["seeds"]:
        assert (s["id"] in pub) == (s["class"] != "held-out"), s["id"]
    text = PUBLIC_PATH.read_text(encoding="utf-8")
    for s in cat["seeds"]:
        if s["class"] == "held-out":
            assert ('"seedId": "%s"' % s["id"]) not in text


def test_seals_bind_the_public_files_and_every_held_out_seed():
    seals = json.loads(SEALS_PATH.read_text(encoding="utf-8"))
    assert seals["catalogSha256"] == sha(CATALOG_PATH.read_bytes())
    assert seals["publicExpectationsSha256"] == sha(PUBLIC_PATH.read_bytes())
    cat = _catalog()
    assert {x["seedId"]: x["commit"] for x in seals["seals"]} == {s["id"]: s["commit"] for s in cat["seeds"] if s["class"] == "held-out"}


@pytest.mark.skipif(not REVEAL_PATH.exists(), reason="private held-out reveal file is not present")
def test_reveal_matches_commitments_and_tampering_is_detected(tmp_path):
    sys.path.insert(0, str(BENCH))
    try:
        import scoring
    finally:
        sys.path.pop(0)
    valid, violations = scoring.verify_reveal(REVEAL_PATH, SEALS_PATH, CATALOG_PATH, PUBLIC_PATH)
    assert violations == [] and len(valid) == len(_reveal())
    doc = json.loads(REVEAL_PATH.read_text(encoding="utf-8"))
    doc["entries"][0]["expected"]["exitCode"] = 99
    bad = tmp_path / "reveal.json"
    bad.write_text(json.dumps(doc), encoding="utf-8")
    valid, violations = scoring.verify_reveal(bad, SEALS_PATH, CATALOG_PATH, PUBLIC_PATH)
    assert valid == {} and any("does not match its commitment" in v for v in violations)
    doc = json.loads(REVEAL_PATH.read_text(encoding="utf-8"))
    doc["entries"].pop()
    bad.write_text(json.dumps(doc), encoding="utf-8")
    valid, violations = scoring.verify_reveal(bad, SEALS_PATH, CATALOG_PATH, PUBLIC_PATH)
    assert any("not revealed" in v for v in violations)


def test_catalog_builder_is_independent_of_every_evaluator():
    import ast

    tree = ast.parse((BENCH / "fault-catalog" / "build_catalog.py").read_text(encoding="utf-8"))
    banned = {"evaluate", "evaluators", "loader", "strict_json", "upi_parser", "http_parser", "smtp_parser", "timing", "schemas", "runner", "fixture", "planner", "backend", "viewer"}
    for node in ast.walk(tree):
        names = []
        if isinstance(node, ast.Import):
            names = [a.name for a in node.names]
        elif isinstance(node, ast.ImportFrom) and node.module:
            names = [node.module]
        for n in names:
            assert n.split(".")[0] not in banned, n
    for name in ("scoring.py",):
        tree = ast.parse((BENCH / name).read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, (ast.Import, ast.ImportFrom)):
                mod = node.module if isinstance(node, ast.ImportFrom) else node.names[0].name
                assert (mod or "").split(".")[0] in set(sys.stdlib_module_names), mod


def test_catalog_builder_reruns_without_changing_any_sealed_file():
    before = {p: p.read_bytes() for p in (CATALOG_PATH, PUBLIC_PATH, SEALS_PATH)}
    if not REVEAL_PATH.exists():
        pytest.skip("private reveal file not present")
    proc = subprocess.run([sys.executable, "-B", str(BENCH / "fault-catalog" / "build_catalog.py")], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert {p: p.read_bytes() for p in before} == before


def _copy_runs(seed_runs, dest, ids):
    import shutil

    for sid in ids:
        code, res, odir = seed_runs(sid)
        shutil.copytree(odir, dest / sid / "oracle")


def test_scorer_reports_raw_counts_for_the_catalog(seed_runs, tmp_path):
    sys.path.insert(0, str(BENCH))
    try:
        import scoring
    finally:
        sys.path.pop(0)
    ids = _oracle_seed_ids()
    reveal = _reveal()
    held = sorted(e for e in reveal if any(s["id"] == e and s["scoredBy"] == "oracle" for s in _catalog()["seeds"]))
    _copy_runs(seed_runs, tmp_path / "runs", ids + held)
    report = scoring.score(tmp_path / "runs")
    c = report["counts"]
    assert c["oracleDisagreements"] == 0 and c["falseAlarms"] == 0 and c["criticalMisses"] == 0 and c["blockedRuns"] == 0, report["detail"]
    assert c["detections"] == c["seededDefects"] > 20 and c["detectionsWithExpectedReason"] == c["seededDefects"]
    assert c["cleanControlSeeds"] == 10 and c["cleanControlFalseAlarms"] == 0
    assert c["seedsNotOracleScored"] == 3 and c["seedsWithNoResult"] == 0
    assert c["heldOutScored"] == 0 and c["heldOutUnrevealed"] == c["heldOutSeeds"] > 0
    if reveal:
        full = scoring.score(tmp_path / "runs", reveal_path=REVEAL_PATH)
        f = full["counts"]
        assert f["heldOutScored"] == len(held) and f["heldOutUnrevealed"] == 0 and f["sealViolations"] == 0
        assert f["oracleDisagreements"] == 0 and f["falseAlarms"] == 0
        assert f["seededDefects"] > c["seededDefects"]
    text = scoring.render(report)
    assert "%" not in text and "target" in text.lower()  # raw counts only, no rates


def test_scorer_counts_misses_false_alarms_blocked_runs_and_disagreements(seed_runs, tmp_path):
    sys.path.insert(0, str(BENCH))
    try:
        import scoring
    finally:
        sys.path.pop(0)
    ids = _oracle_seed_ids()
    runs = tmp_path / "runs"
    _copy_runs(seed_runs, runs, ids)

    def edit(seed, fn):
        path = runs / seed / "oracle" / "oracle-result.json"
        doc = json.loads(path.read_bytes())
        fn(doc)
        path.write_bytes(canon(doc))

    # a missed critical defect: E02's client-only FAIL becomes PASS
    edit("E02", lambda d: d["criteria"][0]["sides"]["clientOnly"].update(outcome="PASS", primaryReason="SINGLE_MATCH_IN_WINDOW"))
    # a false alarm on a clean control
    edit("CC-01", lambda d: d["criteria"][0]["sides"]["baseline"].update(outcome="FAIL", primaryReason="NONE_IN_WINDOW"))
    # a blocked run where a verdict was expected
    edit("CC-02", lambda d: d["criteria"][0]["sides"]["clientOnly"].update(outcome="BLOCKED", primaryReason="OBS_PARTIAL"))
    # a reason-only disagreement
    edit("E06", lambda d: d["criteria"][0]["sides"]["baseline"].update(primaryReason="DUPLICATE_IN_WINDOW"))
    # a missing result and an invalid-input run
    import shutil

    shutil.rmtree(runs / "CC-03")
    (runs / "CC-04" / "oracle" / "oracle-result.json").unlink()
    (runs / "CC-04" / "oracle" / "oracle-error.json").write_bytes(b'{"code":"INPUT_NOT_CANONICAL","detail":"x","v":1}')
    report = scoring.score(runs)
    c = report["counts"]
    assert c["criticalMisses"] == 1 and report["detail"]["criticalMissSeeds"] == ["E02/R-02-confirm/clientOnly"]
    assert c["falseAlarms"] == 1 and c["cleanControlFalseAlarms"] == 1
    assert c["blockedRuns"] == 1 + 2 + 4  # CC-02's client side, CC-04's two sides (exit 3), CC-03's four missing sides
    assert c["seedsWithNoResult"] == 1 and report["detail"]["noResultSeeds"] == ["CC-03"]
    assert c["reasonDisagreements"] == 1
    assert {"E02", "CC-01", "CC-02", "E06", "CC-03", "CC-04"} <= set(report["detail"]["disagreementSeeds"])
    assert c["detections"] == c["seededDefects"] - 1 and c["detectionsWithExpectedReason"] == c["detections"] - 1


def test_scorer_cli_prints_counts_and_flags_seal_violations(seed_runs, tmp_path):
    ids = _oracle_seed_ids()[:6]
    _copy_runs(seed_runs, tmp_path / "runs", ids)
    out = tmp_path / "report.json"
    proc = subprocess.run([sys.executable, "-B", str(BENCH / "scoring.py"), "--runs", str(tmp_path / "runs"), "--json", str(out)], capture_output=True, text=True)
    assert proc.returncode == 0, proc.stderr
    assert "raw counts" in proc.stdout and "seeds in catalog" in proc.stdout
    report = json.loads(out.read_bytes())
    assert report["scoringVersion"] == "1.0" and report["counts"]["seedsWithNoResult"] > 0
    if REVEAL_PATH.exists():
        doc = json.loads(REVEAL_PATH.read_text(encoding="utf-8"))
        doc["entries"][0]["recipe"]["wave"] = 3
        bad = tmp_path / "reveal-bad.json"
        bad.write_text(json.dumps(doc), encoding="utf-8")
        proc = subprocess.run([sys.executable, "-B", str(BENCH / "scoring.py"), "--runs", str(tmp_path / "runs"), "--reveal", str(bad)], capture_output=True, text=True)
        assert proc.returncode == 1 and "SEAL VIOLATION" in proc.stdout
    proc = subprocess.run([sys.executable, "-B", str(BENCH / "scoring.py"), "--runs", str(tmp_path / "nope")], capture_output=True, text=True)
    assert proc.returncode == 2

"""Run directory loader and integrity checker for the independent oracle.

Reads raw bytes only.  Everything the oracle later concludes is derived from
the objects built here.  Standard library only.
"""
import base64
import binascii
import hashlib
import json
import os
import re
from pathlib import Path

import schemas
import strict_json

SEGMENT_RE = re.compile(r"segment-([0-9]{4})\.(jsonl|seal)")
MANIFEST_RE = re.compile(r"(pre|post)-([ABCD])\.json")
DOCUMENTED_EXAMPLE_VPAS = frozenset(
    {
        "buyer-store@testupi",
        "agency-store@testupi",
        "buyer@testupi",
        "agency@testupi",
        "buyer-example@testupi",
        "agency-example@testupi",
        "buyer-demo@testupi",
        "agency-demo@testupi",
        "buyer-deadbeef@testupi",
        "agency-deadbeef@testupi",
        "buyer-12345678@testupi",
        "agency-12345678@testupi",
        "buyer-0a1b2c3d@testupi",
        "agency-0a1b2c3d@testupi",
        "buyer-cafebabe@testupi",
        "agency-cafebabe@testupi",
    }
)
QUARANTINE_JOURNAL_CODES = ("SEGMENT_HASH_MISMATCH", "SEAL_MISMATCH", "RAW_HASH_MISMATCH")


class InputInvalid(Exception):
    def __init__(self, code, detail):
        super().__init__(code + ": " + detail)
        self.code = code
        self.detail = detail


def sha256_hex(data):
    return hashlib.sha256(data).hexdigest()


def read_bytes(path, what):
    try:
        return Path(path).read_bytes()
    except FileNotFoundError:
        raise InputInvalid("INPUT_MISSING_FILE", "missing " + what)
    except OSError:
        raise InputInvalid("INPUT_MISSING_FILE", "unreadable " + what)


def load_doc(path, what, schema):
    raw = read_bytes(path, what)
    try:
        value = strict_json.load_canonical_document(raw)
        schemas.validate(schema, value, what)
    except strict_json.StrictJsonError as exc:
        raise InputInvalid(exc.code, what + ": " + exc.detail)
    return raw, value


def _walk_files(root):
    out = []
    root = Path(root)
    if not root.is_dir():
        return out
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in sorted(filenames):
            full = Path(dirpath) / name
            out.append(full.relative_to(root.parent).as_posix())
    return out


def compute_input_digest(run_dir):
    """Authoritative inputDigest (observation-interface.v1.md section 6)."""
    run_dir = Path(run_dir)
    plan_sha = read_bytes(run_dir / "plan.sha256", "plan.sha256")
    if plan_sha.endswith(b"\n"):
        plan_sha = plan_sha[:-1]
    clock = read_bytes(run_dir / "clock.json", "clock.json")
    actions = read_bytes(run_dir / "actions.jsonl", "actions.jsonl")

    def inventory(sub, predicate):
        items = []
        for rel in _walk_files(run_dir / sub):
            if predicate(rel):
                items.append({"path": rel, "sha256": sha256_hex((run_dir / rel).read_bytes())})
        items.sort(key=lambda d: d["path"].encode("utf-8"))
        return items

    doc = {
        "recipe": "afterdev-input-digest-v1",
        "planSha256": plan_sha.decode("ascii", errors="replace"),
        "clockSha256": sha256_hex(clock),
        "actionsSha256": sha256_hex(actions),
        "manifests": inventory("manifests", lambda rel: True),
        "segments": inventory("journals", lambda rel: rel.endswith(".jsonl")),
        "seals": inventory("journals", lambda rel: rel.endswith(".seal")),
    }
    blob = json.dumps(doc, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")
    return sha256_hex(blob)


class Journal:
    def __init__(self, profile, channel):
        self.profile = profile
        self.channel = channel
        self.entries = []  # enriched dicts sorted by (tArrivalNs, lifecycle order, seq)
        self.findings = []  # dicts: code, kind (quarantine|blocking|coverage), detail
        self.segment_numbers = []
        self.last_sealed = True
        self.lifecycles = []

    def add(self, code, kind, detail):
        self.findings.append({"code": code, "kind": kind, "detail": detail, "profile": self.profile, "channel": self.channel})


class Run:
    pass


def _flatten(prefix, value, out):
    if isinstance(value, dict):
        for k in value:
            _flatten(prefix + "/" + k if prefix else k, value[k], out)
    else:
        out[prefix] = value


def load_run(run_dir, spec_dir):
    run_dir = Path(run_dir)
    run = Run()
    run.run_dir = run_dir
    run.findings = []  # run-level findings: dicts with code, kind, scope, profiles, criteria
    # ---- layout -------------------------------------------------------
    allowed_top = {"plan.json", "plan.sha256", "clock.json", "actions.jsonl", "manifests", "journals", "oracle"}
    for child in sorted(run_dir.iterdir()):
        if child.name not in allowed_top:
            raise InputInvalid("INPUT_SCHEMA_INVALID", "unexpected top-level entry " + child.name)
    for name in ("plan.json", "plan.sha256", "clock.json", "actions.jsonl"):
        if not (run_dir / name).is_file():
            raise InputInvalid("INPUT_MISSING_FILE", "missing " + name)
    for name in ("manifests", "journals"):
        if not (run_dir / name).is_dir():
            raise InputInvalid("INPUT_MISSING_FILE", "missing directory " + name)

    # ---- spec files -----------------------------------------------------
    spec_dir = Path(spec_dir)
    spec_files = {
        "reasonCodes": spec_dir / "reason-codes.json",
        "criteriaTruthTables": spec_dir / "truth-tables" / "criteria-truth-tables.json",
        "pairComparison": spec_dir / "truth-tables" / "pair-comparison.json",
        "verdictMap": spec_dir / "verdict-map.v1.json",
    }
    run.spec_digests = {}
    run.spec = {}
    for name, path in spec_files.items():
        raw = read_bytes(path, "spec file " + name)
        run.spec_digests[name] = sha256_hex(raw)
        try:
            run.spec[name] = json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise InputInvalid("SPEC_REVISION_MISMATCH", "spec file unreadable: " + name)
    run.reasons = {c["code"]: c for c in run.spec["reasonCodes"]["codes"]}
    run.bindings = {}
    for b in run.spec["criteriaTruthTables"]["revisionBindings"]:
        if b.get("pairFile") is not None and "sides" in b:
            run.bindings[b["criterion"]] = b
    run.pair_limitations = {}
    for key, c in run.spec["criteriaTruthTables"]["criteria"].items():
        run.pair_limitations[key.rsplit(" ", 1)[0]] = list(c.get("pairLimitations", []))
    run.conditional_limitation = run.spec["criteriaTruthTables"]["parameters"]["conditionalLimitation"]

    # ---- plan -------------------------------------------------------------
    plan_raw = read_bytes(run_dir / "plan.json", "plan.json")
    sha_raw = read_bytes(run_dir / "plan.sha256", "plan.sha256")
    if len(sha_raw) != 65 or not re.fullmatch(rb"[0-9a-f]{64}\n", sha_raw):
        raise InputInvalid("INPUT_SCHEMA_INVALID", "plan.sha256 must be 64 lowercase hex plus LF")
    run.plan_sha = sha_raw[:64].decode("ascii")
    if sha256_hex(plan_raw) != run.plan_sha:
        raise InputInvalid("PLAN_DIGEST_MISMATCH", "plan.sha256 does not match plan.json")
    try:
        plan = strict_json.load_canonical_document(plan_raw)
        schemas.validate(schemas.PLAN, plan, "plan")
    except strict_json.StrictJsonError as exc:
        raise InputInvalid(exc.code, "plan.json: " + exc.detail)
    run.plan = plan
    if plan["runId"] != run_dir.name:
        raise InputInvalid("INPUT_SCHEMA_INVALID", "runId does not equal the run directory name")
    run.run_short = sha256_hex(plan["runId"].encode("utf-8"))[:12]
    _check_plan(run)

    # ---- clock ------------------------------------------------------------
    _, run.clock = load_doc(run_dir / "clock.json", "clock.json", schemas.CLOCK)
    _check_clock(run)

    # ---- manifests -----------------------------------------------------------
    _load_manifests(run)

    # ---- actions ------------------------------------------------------------
    _load_actions(run)

    # ---- journals -----------------------------------------------------------
    _load_journals(run)

    run.input_digest = compute_input_digest(run_dir)
    return run


# ----------------------------------------------------------------------------
def _check_plan(run):
    plan = run.plan
    for name, digest in plan["specDigests"].items():
        if run.spec_digests[name] != digest:
            raise InputInvalid("SPEC_REVISION_MISMATCH", "spec digest differs for " + name)
    if plan["wave"] == 3 and not plan["parameters"]["requireRenderedQr"]:
        raise InputInvalid("INPUT_SCHEMA_INVALID", "wave 3 requires requireRenderedQr")
    seen = set()
    for c in plan["criteria"]:
        name = c["criterion"]
        if name in seen:
            raise InputInvalid("INPUT_SCHEMA_INVALID", "duplicate criterion " + name)
        seen.add(name)
        binding = run.bindings.get(name)
        if binding is None or binding["revision"] != c["revision"]:
            raise InputInvalid("SPEC_REVISION_MISMATCH", "unknown revision for " + name)
        if binding["windowSeconds"] != c["windowSeconds"]:
            raise InputInvalid("WINDOW_REVISION_MISMATCH", "window does not match revision binding for " + name)
        if binding["sides"] != c["sides"]:
            raise InputInvalid("INPUT_SCHEMA_INVALID", "sides do not match the binding for " + name)
        for p in c["sides"].values():
            if p not in plan["profiles"]:
                raise InputInvalid("INPUT_SCHEMA_INVALID", "side profile not in plan: " + p)
        if c["windowSeconds"] >= plan["parameters"]["horizonSeconds"] and binding.get("timeWindow"):
            raise InputInvalid("INPUT_SCHEMA_INVALID", "horizonSeconds must exceed every windowSeconds")
    # sinks
    sink_map = {}
    for s in plan["sinks"]:
        key = (s["profile"], s["channel"])
        if key in sink_map:
            raise InputInvalid("INPUT_SCHEMA_INVALID", "duplicate sink for %s/%s" % key)
        sink_map[key] = s["sinkInstanceId"]
    for p, spec in plan["profiles"].items():
        for ch in spec["channels"]:
            if (p, ch) not in sink_map:
                raise InputInvalid("INPUT_SCHEMA_INVALID", "no sink for %s/%s" % (p, ch))
    for key in sink_map:
        if key[1] not in plan["profiles"].get(key[0], {"channels": []})["channels"]:
            raise InputInvalid("INPUT_SCHEMA_INVALID", "sink for unlisted channel %s/%s" % key)
    run.sink_ids = sink_map
    # attempts and identities
    attempts = {}
    vpas = []
    cids = []
    for a in plan["attempts"]:
        if a["attemptId"] in attempts:
            raise InputInvalid("INPUT_SCHEMA_INVALID", "duplicate attemptId")
        attempts[a["attemptId"]] = a
        if a["profile"] not in plan["profiles"]:
            raise InputInvalid("INPUT_SCHEMA_INVALID", "attempt profile not in plan")
        if not re.fullmatch(r"buyer-[0-9a-f]{8,32}@testupi", a["clientVpa"]) or a["clientVpa"] in DOCUMENTED_EXAMPLE_VPAS:
            raise InputInvalid("PLAN_IDENTITY_INVALID", "clientVpa is not a fresh random synthetic value")
        if a["profile"] in ("A", "C"):
            if a["agencyVpa"] is None:
                raise InputInvalid("PLAN_IDENTITY_INVALID", "agencyVpa required for profiles A and C")
        elif a["agencyVpa"] is not None:
            raise InputInvalid("PLAN_IDENTITY_INVALID", "agencyVpa must be null for profiles B and D")
        if a["agencyVpa"] is not None:
            if not re.fullmatch(r"agency-[0-9a-f]{8,32}@testupi", a["agencyVpa"]) or a["agencyVpa"] in DOCUMENTED_EXAMPLE_VPAS:
                raise InputInvalid("PLAN_IDENTITY_INVALID", "agencyVpa is not a fresh random synthetic value")
            vpas.append(a["agencyVpa"])
        vpas.append(a["clientVpa"])
        if not re.fullmatch(r"buyer-[0-9a-f]{4,64}@receipts\.test", a["recipient"]):
            raise InputInvalid("PLAN_IDENTITY_INVALID", "recipient is not a synthetic receipts.test address")
        cids.append(a["correlationId"])
        for c in a["criteria"]:
            if c not in seen:
                raise InputInvalid("INPUT_SCHEMA_INVALID", "attempt names a criterion not in the plan: " + c)
        if "R-01-restart" in a["criteria"] and any(c.startswith("R-02") or c == "R-05c" for c in a["criteria"]):
            raise InputInvalid("INPUT_SCHEMA_INVALID", "R-01-restart attempt must not list R-02* or R-05c")
        if "R-02-fc" in a["criteria"] and a["profile"] not in ("C", "D"):
            raise InputInvalid("INPUT_SCHEMA_INVALID", "R-02-fc attempt must run on profile C or D")
    if len(set(vpas)) != len(vpas):
        raise InputInvalid("PLAN_IDENTITY_INVALID", "VPA values are not unique")
    if len(set(cids)) != len(cids):
        raise InputInvalid("PLAN_IDENTITY_INVALID", "correlation IDs are not unique")
    for a in plan["attempts"]:
        if a["parentAttemptId"] is not None and a["parentAttemptId"] not in attempts:
            raise InputInvalid("INPUT_SCHEMA_INVALID", "parentAttemptId is unknown")
    run.attempts = attempts
    parents = {a["parentAttemptId"] for a in plan["attempts"] if a["parentAttemptId"]}
    run.attempt_for = {}
    for c in plan["criteria"]:
        for side, p in c["sides"].items():
            leaves = [
                a
                for a in plan["attempts"]
                if a["profile"] == p and c["criterion"] in a["criteria"] and a["attemptId"] not in parents
            ]
            if len(leaves) != 1:
                raise InputInvalid(
                    "INPUT_SCHEMA_INVALID", "expected exactly one attempt for %s on profile %s" % (c["criterion"], p)
                )
            run.attempt_for[(c["criterion"], p)] = leaves[0]
    if list(plan["allowedDiff"]) != sorted(plan["allowedDiff"], key=lambda s: s.encode("utf-8")):
        raise InputInvalid("INPUT_SCHEMA_INVALID", "allowedDiff must be sorted")


def _check_clock(run):
    clock = run.clock
    plan = run.plan
    run.eps = None
    eps = clock["epsNs"]
    deriv = clock["epsDerivation"]
    if eps is None or eps <= 0 or eps != deriv["tickNs"] + deriv["captureBoundNs"] or eps > plan["parameters"]["epsMaxNs"]:
        run.findings.append({"code": "CLOCK_BOUND_UNAVAILABLE", "kind": "blocking", "scope": "run", "profiles": [], "timedOnly": True})
    else:
        run.eps = eps
    drift = abs((clock["endNs"] - clock["originNs"]) / 1e6 - (clock["endUtcMs"] - clock["originUtcMs"]))
    if clock["endNs"] < clock["originNs"] or drift > clock["suspendToleranceMs"]:
        run.findings.append({"code": "CLOCK_DRIFT_SUSPENDED", "kind": "blocking", "scope": "run", "profiles": [], "timedOnly": False})


def _load_manifests(run):
    plan = run.plan
    mdir = run.run_dir / "manifests"
    expected = {"%s-%s.json" % (ph, p) for p in plan["profiles"] for ph in ("pre", "post")}
    present = {c.name for c in mdir.iterdir()}
    for name in sorted(present - expected):
        raise InputInvalid("INPUT_SCHEMA_INVALID", "unexpected manifest file " + name)
    for name in sorted(expected - present):
        raise InputInvalid("INPUT_MISSING_FILE", "missing manifest " + name)
    run.manifests = {}
    for name in sorted(expected):
        m = MANIFEST_RE.fullmatch(name)
        _, doc = load_doc(mdir / name, "manifests/" + name, schemas.MANIFEST)
        if doc["phase"] != m.group(1) or doc["profile"] != m.group(2) or doc["runId"] != plan["runId"]:
            raise InputInvalid("INPUT_SCHEMA_INVALID", "manifest identity differs from its file name or the plan")
        run.manifests[(m.group(1), m.group(2))] = doc
    drift = {}  # profile -> list

    def add_drift(profile, why):
        drift.setdefault(profile, []).append(why)

    env_digests = set()
    for (phase, p), doc in sorted(run.manifests.items()):
        art_files = sorted((f for f in doc["files"] if f["class"] == "artifact"), key=lambda f: f["path"].encode("utf-8"))
        if sha256_hex(strict_json.dumps_canonical({"files": art_files})) != doc["artifactDigest"]:
            add_drift(p, "artifactDigest does not match the file list")
        if sha256_hex(strict_json.dumps_canonical(doc["environment"])) != doc["environmentDigest"]:
            add_drift(p, "environmentDigest does not match the environment")
        pd = {
            "artifactDigest": doc["artifactDigest"],
            "environmentDigest": doc["environmentDigest"],
            "profile": p,
            "grants": doc["grants"],
            "endpoints": doc["endpoints"],
            "stateGenerations": doc["stateGenerations"],
            "declaredSubstitutions": doc["declaredSubstitutions"],
        }
        if sha256_hex(strict_json.dumps_canonical(pd)) != doc["profileDigest"]:
            add_drift(p, "profileDigest does not match its inputs")
        if doc["artifactDigest"] != plan["build"]["artifactDigest"]:
            add_drift(p, "artifactDigest differs from the plan build")
        if doc["grants"] != plan["profiles"][p]["grants"]:
            add_drift(p, "grants differ from the plan")
        env_digests.add(doc["environmentDigest"])
    if len(env_digests) > 1:
        for p in plan["profiles"]:
            add_drift(p, "environmentDigest differs between manifests")
    for p in plan["profiles"]:
        pre, post = {}, {}
        _flatten("", run.manifests[("pre", p)], pre)
        _flatten("", run.manifests[("post", p)], post)
        allowed = set(plan["allowedDiff"])
        for key in sorted(set(pre) | set(post)):
            if key == "phase" or key in allowed:
                continue
            if pre.get(key, object()) != post.get(key, object()):
                add_drift(p, "pre and post manifests differ at " + key)
    for p in sorted(drift):
        run.findings.append({"code": "MANIFEST_DRIFT", "kind": "comparison", "scope": "profile", "profiles": [p], "timedOnly": False})
    profs = sorted(plan["profiles"])
    collided = set()
    for i, p in enumerate(profs):
        for q in profs[i + 1 :]:
            if run.manifests[("pre", p)]["profileDigest"] == run.manifests[("pre", q)]["profileDigest"]:
                collided.update((p, q))
    for p in sorted(collided):
        run.findings.append(
            {"code": "PROFILE_DIGEST_COLLISION", "kind": "comparison", "scope": "profile", "profiles": [p], "timedOnly": False}
        )


def _load_actions(run):
    raw = read_bytes(run.run_dir / "actions.jsonl", "actions.jsonl")
    try:
        lines = strict_json.load_canonical_jsonl(raw)
        for i, line in enumerate(lines):
            schemas.validate(schemas.ACTION, line, "actions[%d]" % i)
    except strict_json.StrictJsonError as exc:
        raise InputInvalid(exc.code, "actions.jsonl: " + exc.detail)
    run.actions = lines
    clock = run.clock
    for i, a in enumerate(lines):
        if a["seq"] != i + 1:
            raise InputInvalid("INPUT_SCHEMA_INVALID", "actions seq must be consecutive from 1")
        if a["action"] in ("run-start", "run-end"):
            if a["attemptId"] is not None or a["profile"] is not None:
                raise InputInvalid("INPUT_SCHEMA_INVALID", "run-start/run-end must have null attempt and profile")
        else:
            att = run.attempts.get(a["attemptId"])
            if att is None or att["profile"] != a["profile"]:
                raise InputInvalid("INPUT_SCHEMA_INVALID", "action names an unknown attempt or the wrong profile")
        if "clockDomainId" in a and a["clockDomainId"] != clock["clockDomainId"]:
            run.findings.append({"code": "CLOCK_DOMAIN_MIXED", "kind": "blocking", "scope": "run", "profiles": [], "timedOnly": False})
        if not (clock["originNs"] <= a["tNs"] <= clock["endNs"]):
            run.findings.append({"code": "CLOCK_DOMAIN_MIXED", "kind": "blocking", "scope": "run", "profiles": [], "timedOnly": False})
    # retry / restart discipline
    by_attempt = {}
    for a in lines:
        if a["attemptId"] is not None:
            by_attempt.setdefault(a["attemptId"], []).append(a)
    run.retry_attempts = {}
    for attempt_id, acts in by_attempt.items():
        att = run.attempts[attempt_id]
        why = None
        if sum(1 for a in acts if a["action"] == "submit") > 1 or sum(1 for a in acts if a["action"] == "confirm") > 1:
            why = "more than one submit or confirm in one attempt"
        forbids_restart = any(c.startswith("R-02") or c == "R-05c" for c in att["criteria"])
        kills = [a for a in acts if a["action"] == "kill"]
        recs = [a for a in acts if a["action"] == "recreate"]
        if forbids_restart and (kills or recs):
            why = "kill or recreate inside a receipt or callback attempt"
        if "R-01-restart" in att["criteria"]:
            if len(kills) > 1 or len(recs) > 1 or (kills and recs and recs[0]["seq"] < kills[0]["seq"]) or (recs and not kills):
                why = "kill must precede recreate exactly once"
        if why:
            run.retry_attempts[attempt_id] = why
    run.actions_by_attempt = by_attempt


def _journal_dirs(run):
    jdir = run.run_dir / "journals"
    plan = run.plan
    found = {}
    for pdir in sorted(jdir.iterdir()):
        if not pdir.is_dir() or pdir.name not in plan["profiles"]:
            raise InputInvalid("INPUT_SCHEMA_INVALID", "unexpected journals entry " + pdir.name)
        for cdir in sorted(pdir.iterdir()):
            if not cdir.is_dir() or cdir.name not in plan["profiles"][pdir.name]["channels"]:
                raise InputInvalid("INPUT_SCHEMA_INVALID", "unexpected channel entry %s/%s" % (pdir.name, cdir.name))
            for f in sorted(cdir.iterdir()):
                if not f.is_file() or not SEGMENT_RE.fullmatch(f.name):
                    raise InputInvalid("INPUT_SCHEMA_INVALID", "unexpected file in journals: " + f.name)
            found[(pdir.name, cdir.name)] = cdir
    for p, spec in plan["profiles"].items():
        for ch in spec["channels"]:
            if (p, ch) not in found:
                raise InputInvalid("INPUT_SCHEMA_INVALID", "missing channel directory %s/%s" % (p, ch))
    return found


def _load_journals(run):
    run.journals = {}
    dirs = _journal_dirs(run)
    for (p, ch), cdir in sorted(dirs.items()):
        run.journals[(p, ch)] = _load_channel(run, p, ch, cdir)


def _b64(text):
    raw = base64.b64decode(text.encode("ascii"), validate=True)
    if base64.b64encode(raw).decode("ascii") != text:
        raise binascii.Error("non-canonical base64")
    return raw


def _load_channel(run, profile, channel, cdir):
    j = Journal(profile, channel)
    names = sorted(f.name for f in cdir.iterdir())
    jsonl_nums = sorted(int(SEGMENT_RE.fullmatch(n).group(1)) for n in names if n.endswith(".jsonl"))
    seal_nums = sorted(int(SEGMENT_RE.fullmatch(n).group(1)) for n in names if n.endswith(".seal"))
    for n in seal_nums:
        if n not in jsonl_nums:
            raise InputInvalid("INPUT_SCHEMA_INVALID", "seal without a segment in %s/%s" % (profile, channel))
    j.segment_numbers = jsonl_nums
    if jsonl_nums:
        expected_nums = list(range(1, jsonl_nums[-1] + 1))
        if jsonl_nums != expected_nums:
            j.add("JOURNAL_GAP", "blocking", "segment numbers are not consecutive")
    sink_id = run.sink_ids[(profile, channel)]
    seg_info = []  # (num, sha, lines, seal_doc or None)
    for num in jsonl_nums:
        seg_name = "segment-%04d.jsonl" % num
        raw = (cdir / seg_name).read_bytes()
        try:
            lines = strict_json.load_canonical_jsonl(raw)
            if not lines:
                raise strict_json.StrictJsonError("INPUT_SCHEMA_INVALID", "empty segment")
            for i, line in enumerate(lines):
                schemas.validate_journal_line(line, channel)
        except strict_json.StrictJsonError as exc:
            raise InputInvalid(exc.code, "%s/%s/%s: %s" % (profile, channel, seg_name, exc.detail))
        seal_doc = None
        seal_path = cdir / ("segment-%04d.seal" % num)
        if num in seal_nums:
            _, seal_doc = load_doc(seal_path, "seal %s/%s/%d" % (profile, channel, num), schemas.SEAL)
        sha = sha256_hex(raw)
        if seal_doc is None:
            if num == jsonl_nums[-1]:
                j.last_sealed = False
                j.add("SEAL_MISSING", "coverage", "last segment %d has no seal" % num)
            else:
                j.add("SEAL_MISSING", "blocking", "segment %d has no seal" % num)
        else:
            if seal_doc["segmentSha256"] != sha:
                j.add("SEGMENT_HASH_MISMATCH", "quarantine", "segment %d hash differs from its seal" % num)
            lifecycles = {ln["writerLifecycleId"] for ln in lines}
            if (
                seal_doc["firstSeq"] != lines[0]["seq"]
                or seal_doc["lastSeq"] != lines[-1]["seq"]
                or lifecycles != {seal_doc["lifecycleId"]}
            ):
                j.add("SEAL_MISMATCH", "quarantine", "seal range or lifecycle differs from segment %d" % num)
        seg_info.append((num, sha, lines, seal_doc))
    # per line checks and event table
    events = {}
    order = []
    for num, sha, lines, seal_doc in seg_info:
        for ln in lines:
            if ln["sinkInstanceId"] != sink_id:
                j.add("JOURNAL_INCONSISTENT", "blocking", "sinkInstanceId differs from the plan")
            if "clockDomainId" in ln and ln["clockDomainId"] != run.clock["clockDomainId"]:
                run.findings.append({"code": "CLOCK_DOMAIN_MIXED", "kind": "blocking", "scope": "run", "profiles": [], "timedOnly": False})
            try:
                raw = _b64(ln["rawB64"])
            except (binascii.Error, ValueError):
                raise InputInvalid("INPUT_SCHEMA_INVALID", "rawB64 is not canonical base64 in %s/%s" % (profile, channel))
            if sha256_hex(raw) != ln["rawSha256"]:
                j.add("RAW_HASH_MISMATCH", "quarantine", "rawSha256 differs from the decoded payload")
            key = (ln["sinkInstanceId"], ln["writerLifecycleId"], ln["seq"])
            enriched = dict(ln)
            enriched["_raw"] = raw
            enriched["_seg"] = num
            enriched["_channel"] = channel
            enriched["_profile"] = profile
            if key in events:
                if events[key]["rawSha256"] != ln["rawSha256"]:
                    j.add("JOURNAL_INCONSISTENT", "blocking", "same event key with different rawSha256")
                continue
            events[key] = enriched
            order.append(key)
    # lifecycle structure
    lifecycle_order = []
    for key in order:
        lid = key[1]
        if lid not in lifecycle_order:
            lifecycle_order.append(lid)
    j.lifecycles = lifecycle_order
    per = {lid: [] for lid in lifecycle_order}
    for key in order:
        per[key[1]].append(events[key])
    # lifecycle entries must be contiguous in segment order
    seq_lids = [events[k]["writerLifecycleId"] for k in order]
    collapsed = [lid for i, lid in enumerate(seq_lids) if i == 0 or seq_lids[i - 1] != lid]
    if len(collapsed) != len(lifecycle_order):
        j.add("JOURNAL_INCONSISTENT", "blocking", "writer lifecycles interleave")
    for idx, lid in enumerate(lifecycle_order):
        items = per[lid]
        seqs = sorted(e["seq"] for e in items)
        if len(set(seqs)) != len(seqs) or seqs != list(range(seqs[0], seqs[0] + len(seqs))):
            j.add("JOURNAL_GAP", "blocking", "seq not consecutive in lifecycle " + lid)
        if idx == 0 and seqs and seqs[0] != 1:
            j.add("JOURNAL_GAP", "blocking", "first lifecycle does not start at seq 1")
        arrivals = [e["tArrivalNs"] for e in sorted(items, key=lambda e: e["seq"])]
        if any(b < a for a, b in zip(arrivals, arrivals[1:])):
            j.add("JOURNAL_INCONSISTENT", "blocking", "tArrivalNs decreases within a lifecycle")
        if idx > 0:
            prev_lid = lifecycle_order[idx - 1]
            first = sorted(items, key=lambda e: e["seq"])[0]
            prev_items = per[prev_lid]
            prev_last_seg = max(e["_seg"] for e in prev_items)
            prev_sha = next(s for (n, s, _l, _d) in seg_info if n == prev_last_seg)
            prev_last_seq = max(e["seq"] for e in prev_items)
            first_seg = first["_seg"]
            seal_doc = next(d for (n, _s, _l, d) in seg_info if n == first_seg)
            handoff = seal_doc.get("handoffFrom") if seal_doc else None
            ok = (
                handoff is not None
                and handoff["lifecycleId"] == prev_lid
                and handoff["lastSeq"] == prev_last_seq
                and handoff["segmentSha256"] == prev_sha
                and first["kind"] == "sink-lifecycle"
                and first["envelope"].get("event") == "handoff"
            )
            if not ok:
                j.add("WRITER_HANDOFF_UNSEALED", "blocking", "lifecycle change without a sealed handoff record")
    entries = []
    for lid in lifecycle_order:
        entries.extend(per[lid])
    entries.sort(key=lambda e: (e["tArrivalNs"], lifecycle_order.index(e["writerLifecycleId"]), e["seq"]))
    j.entries = entries
    return j

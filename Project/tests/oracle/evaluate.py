"""AfterDev independent oracle (task C2).

    python -I Project/tests/oracle/evaluate.py <runDir>

Standard library only.  Reads ``<runDir>`` (raw bytes) and the C1 spec files,
writes only ``<runDir>/oracle/``.  Exit codes: 0 evaluated, 2 evaluated with a
quarantine, 3 invalid input (no oracle-result.json).
"""
import importlib.util
import os
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPEC_DIR = HERE.parents[1] / "spec"
ORACLE_VERSION = "1.0.0"

_MODULES = (
    "strict_json",
    "upi_parser",
    "http_parser",
    "smtp_parser",
    "timing",
    "schemas",
    "loader",
    "evaluators",
)


def _load_siblings():
    """Load sibling modules by file path (``-I`` removes the script directory from sys.path)."""
    for name in _MODULES:
        existing = sys.modules.get(name)
        if existing is not None and getattr(existing, "__file__", None) and Path(existing.__file__).resolve() == HERE / (name + ".py"):
            continue
        spec = importlib.util.spec_from_file_location(name, str(HERE / (name + ".py")))
        module = importlib.util.module_from_spec(spec)
        sys.modules[name] = module
        spec.loader.exec_module(module)
    return tuple(sys.modules[n] for n in _MODULES)


(strict_json, upi_parser, http_parser, smtp_parser, timing, schemas, loader, evaluators) = _load_siblings()

NS = timing.NS_PER_S


# ---------------------------------------------------------------- outputs ----
def comparison_for(baseline, client_only, _unused=None):
    """Derive the pair comparison from the two side outcomes (pair-comparison.json)."""
    domain = ("PASS", "FAIL", "BLOCKED")
    if baseline not in domain or client_only not in domain:
        return None
    table = {
        ("PASS", "PASS"): "BOTH_PASS",
        ("PASS", "FAIL"): "CLIENT_GAP",
        ("FAIL", "PASS"): "REVERSE_GAP",
        ("FAIL", "FAIL"): "BOTH_FAIL",
    }
    return table.get((baseline, client_only), "INCONCLUSIVE")


def evidence_id(run, criterion, entry):
    return "ev-%s-%s-%s-%s-%04d-%d" % (run.run_short, criterion, entry["_profile"], entry["_channel"], entry["_seg"], entry["seq"])


def evidence_ids(run, criterion, side):
    seen = {}
    for e in side.evidence:
        seen[evidence_id(run, criterion, e)] = True
    return sorted(seen, key=lambda s: s.encode("utf-8"))


def reason_text(run, code):
    return "%s: %s" % (code, run.reasons[code]["description"])


def side_json(run, criterion, side):
    return {
        "anchor": side.anchor,
        "attemptId": side.att["attemptId"],
        "counts": side.counts,
        "coverage": side.coverage,
        "evidenceIds": evidence_ids(run, criterion, side),
        "observerHealthy": bool(side.observer_healthy),
        "outcome": side.outcome,
        "primaryReason": side.primary,
        "secondaryReasons": sorted(side.secondary, key=lambda s: s.encode("utf-8")),
    }


def limitations_for(run, criterion, sides=()):
    lim = list(run.pair_limitations.get(criterion, []))
    for s in sides:
        lim.extend(s.limitations)
    if run.plan["parameters"]["approvalRef"] is None:
        lim.append(run.conditional_limitation)
    return sorted(set(lim), key=lambda s: s.encode("utf-8"))


def build_pair(run, criterion, binding, sides, comparison):
    plan = run.plan
    roles = {"baseline": binding["sides"]["baseline"], "clientOnly": binding["sides"]["clientOnly"]}
    started = []
    for role, p in roles.items():
        att = sides[role].att
        started += [a["utc"] for a in run.actions_by_attempt.get(att["attemptId"], [])]
    pair = {
        "schemaVersion": "1.0",
        "mode": "local_fixture",
        "pairId": "pair-%s-%s" % (run.run_short, criterion),
        "criterion": criterion,
        "revision": binding["revision"],
        "artifact": "sha256:" + plan["build"]["artifactDigest"],
        "plan": "sha256:" + run.plan_sha,
        "environment": "sha256:" + run.manifests[("pre", roles["baseline"])]["environmentDigest"],
        "startedUtc": min(started),
        "windowSeconds": binding["windowSeconds"],
        "comparison": comparison,
        "limitations": limitations_for(run, criterion, sides.values()),
    }
    for role, p in roles.items():
        s = sides[role]
        pair[role] = {
            "correlationId": s.att["correlationId"],
            "profileDigest": "sha256:" + run.manifests[("pre", p)]["profileDigest"],
            "outcome": s.outcome,
            "observerHealthy": bool(s.observer_healthy),
            "reason": reason_text(run, s.primary),
            "evidenceIds": evidence_ids(run, criterion, s),
        }
    return pair


def pair_omission(run, criterion, sides):
    for s in sides.values():
        if s.outcome not in ("PASS", "FAIL", "BLOCKED"):
            return "NOT_APPLICABLE"
    for s in sides.values():
        if s.outcome != "BLOCKED" and not s.observer_healthy:
            return "V1_UNREPRESENTABLE"
    for s in sides.values():
        if not evidence_ids(run, criterion, s):
            return "NOT_OBSERVED"
    return None


def assemble(run, spec_c, sides, quarantine_records, pair_files):
    criterion = spec_c["criterion"]
    binding = run.bindings[criterion]
    roles = {"baseline": binding["sides"]["baseline"], "clientOnly": binding["sides"]["clientOnly"]}
    entry = {
        "baselineProfile": roles["baseline"],
        "clientOnlyProfile": roles["clientOnly"],
        "comparison": None,
        "criterion": criterion,
        "limitations": limitations_for(run, criterion, sides.values()),
        "notes": [],
        "pairFile": None,
        "pairOmittedReason": None,
        "pairSha256": None,
        "revision": binding["revision"],
        "sides": None,
        "status": "EVALUATED",
        "windowSeconds": binding["windowSeconds"],
    }
    notes = set()
    for s in sides.values():
        notes |= s.notes
    # R-05b with no rendered QR in this run
    unobserved = [s for s in sides.values() if s.outcome == "NOT_OBSERVED"]
    if len(unobserved) == len(sides):
        entry["status"] = "NOT_EVALUATED"
        entry["pairOmittedReason"] = "NOT_OBSERVED"
        entry["notes"] = ["QR_RENDER_NOT_OBSERVED"]
        return entry
    for s in unobserved:
        s.set("BLOCKED", "QR_RENDER_NOT_OBSERVED", [], healthy=False)
        s.evidence = evaluators.fallback_evidence(run, s.profile, ["qr-render", "http-proxy"])
    entry["notes"] = sorted(notes, key=lambda x: x.encode("utf-8"))
    evidence_q = any(s.outcome == "QUARANTINE" for s in sides.values())
    comparison_q = any(s.comparison for s in sides.values())
    for role, s in sides.items():
        for code in s.quarantine:
            scope = "criterion" if code in ("CONTRADICTORY_EVIDENCE", "RETRY_IN_ATTEMPT") else "profile"
            quarantine_records.append((code, scope, (s.profile,), (criterion,)))
        for code in s.comparison:
            quarantine_records.append((code, "profile", (s.profile,), (criterion,)))
    if evidence_q:
        entry["status"] = "QUARANTINED"
        entry["pairOmittedReason"] = "QUARANTINED"
        return entry
    entry["sides"] = {role: side_json(run, criterion, s) for role, s in sides.items()}
    if comparison_q:
        entry["status"] = "QUARANTINED"
        entry["pairOmittedReason"] = "QUARANTINED"
        return entry
    comparison = comparison_for(sides["baseline"].outcome, sides["clientOnly"].outcome, None)
    entry["comparison"] = comparison
    omitted = pair_omission(run, criterion, sides)
    if omitted is not None:
        entry["pairOmittedReason"] = omitted
        return entry
    pair = build_pair(run, criterion, binding, sides, comparison)
    blob = strict_json.dumps_canonical(pair)
    name = "pair-%s.json" % criterion
    pair_files[name] = blob
    entry["pairFile"] = "oracle/" + name
    entry["pairSha256"] = loader.sha256_hex(blob)
    return entry


def composite(run, entries, sides_by_crit):
    plan_crits = {c["criterion"] for c in run.plan["criteria"]}
    if not ({"R-05a", "R-05c"} <= plan_crits):
        return []
    parts_entries = {k: entries.get(k) for k in ("R-05a", "R-05b", "R-05c")}
    out = {
        "criterion": "R-05",
        "revision": "v1",
        "status": "EVALUATED",
        "comparison": None,
        "notes": [],
        "limitations": [],
        "sides": None,
    }
    if any(e is not None and e["status"] == "QUARANTINED" for e in parts_entries.values()):
        out["status"] = "QUARANTINED"
        return [out]
    b_entry = parts_entries["R-05b"]
    b_observed = b_entry is not None and b_entry["status"] == "EVALUATED"
    b_required = run.plan["parameters"]["requireRenderedQr"]
    notes = set()
    lims = set()
    for k, e in parts_entries.items():
        if e is not None and e["status"] == "EVALUATED":
            lims.update(e["limitations"])
    if not b_observed:
        notes.add("QR_RENDER_NOT_OBSERVED")
        lims.add("API-declared QR only. The QR image shown on the page was not decoded in this run.")
    sides_out = {}
    for role in ("baseline", "clientOnly"):
        def part(key):
            e = parts_entries[key]
            if e is None or e["status"] != "EVALUATED":
                return None
            return e["sides"][role]

        a, b, c = part("R-05a"), part("R-05b"), part("R-05c")
        a_out, c_out = a["outcome"], c["outcome"]
        b_out = b["outcome"] if b is not None else "NOT_OBSERVED"
        parts = {"a": a_out, "b": b_out, "c": c_out}
        failing = [(k, v) for k, v in (("a", a), ("b", b), ("c", c)) if v is not None and v["outcome"] == "FAIL"]
        if failing:
            outcome, primary = "FAIL", failing[0][1]["primaryReason"]
        elif (b_required and b_out in ("BLOCKED", "NOT_OBSERVED")) or a_out == "BLOCKED" or c_out == "BLOCKED":
            outcome = "BLOCKED"
            if a_out == "BLOCKED":
                primary = a["primaryReason"]
            elif b_required and b_out == "NOT_OBSERVED":
                primary = "QR_RENDER_NOT_OBSERVED"
            elif b_required and b_out == "BLOCKED":
                primary = b["primaryReason"]
            else:
                primary = c["primaryReason"]
        else:
            outcome, primary = "PASS", a["primaryReason"]
        sides_out[role] = {"outcome": outcome, "parts": parts, "primaryReason": primary}
    out["sides"] = sides_out
    out["comparison"] = comparison_for(sides_out["baseline"]["outcome"], sides_out["clientOnly"]["outcome"], None)
    out["notes"] = sorted(notes)
    out["limitations"] = sorted(lims, key=lambda s: s.encode("utf-8"))
    return [out]


def withdrawal_pair(run):
    fc = [c for c in run.plan["criteria"] if c["criterion"] == "R-02-fc"]
    if not fc:
        return None
    pb, pc = fc[0]["sides"]["baseline"], fc[0]["sides"]["clientOnly"]
    res = {}
    for role, p in (("baseline", pb), ("clientOnly", pc)):
        att = run.attempt_for[("R-02-fc", p)]
        s = evaluators.eval_receipt(run, "R-02-confirm", p, att)
        res[role] = {"outcome": s.outcome, "primaryReason": s.primary}
    return {
        "baseline": res["baseline"],
        "baselineProfile": pb,
        "clientOnly": res["clientOnly"],
        "clientOnlyProfile": pc,
        "comparison": comparison_for(res["baseline"]["outcome"], res["clientOnly"]["outcome"], None),
    }


def run_level_notes(run):
    notes = set()
    for (p, ch), j in run.journals.items():
        for f in j.findings:
            notes.add("%s:%s/%s" % (f["code"], p, ch))
    for f in run.findings:
        notes.add("%s:%s" % (f["code"], ",".join(f["profiles"]) or "run"))
    for attempt_id in run.retry_attempts:
        notes.add("RETRY_IN_ATTEMPT:%s" % attempt_id)
    return sorted(notes, key=lambda s: s.encode("utf-8"))


def evaluate(run):
    pair_files = {}
    quarantine_records = []
    entries = {}
    sides_by_crit = {}
    for spec_c in sorted(run.plan["criteria"], key=lambda c: c["criterion"]):
        criterion = spec_c["criterion"]
        sides = {role: evaluators.evaluate_side(run, criterion, p) for role, p in spec_c["sides"].items()}
        sides_by_crit[criterion] = sides
        entries[criterion] = assemble(run, spec_c, sides, quarantine_records, pair_files)
    result_entries = [entries[k] for k in sorted(entries)]
    comps = composite(run, entries, sides_by_crit)
    merged = {}
    for code, scope, profiles, crits in quarantine_records:
        key = (code, scope, profiles)
        merged.setdefault(key, set()).update(crits)
    reasons = []
    for (code, scope, profiles), crits in merged.items():
        reasons.append(
            {
                "code": code,
                "criteria": sorted(crits),
                "detail": run.reasons[code]["description"],
                "profiles": list(profiles),
                "scope": scope,
            }
        )
    reasons.sort(key=lambda r: (r["code"], r["scope"], r["profiles"], r["criteria"]))
    quarantine = {"reasons": reasons} if reasons else None
    result = {
        "composites": comps,
        "criteria": result_entries,
        "diagnostics": {"withdrawalPair": withdrawal_pair(run)},
        "exitCode": 2 if quarantine else 0,
        "inputDigest": run.input_digest,
        "oracleVersion": ORACLE_VERSION,
        "quarantine": quarantine,
        "runId": run.plan["runId"],
        "runLevelNotes": run_level_notes(run),
        "specDigests": dict(run.spec_digests),
        "v": 1,
    }
    return result, pair_files


# ------------------------------------------------------------------- main ----
def _clear(oracle_dir):
    for child in list(oracle_dir.iterdir()):
        if child.is_dir() and not child.is_symlink():
            shutil.rmtree(child)
        else:
            child.unlink()


def _atomic_write(directory, name, data):
    tmp = directory / ("." + name + ".tmp")
    with open(tmp, "wb") as fh:
        fh.write(data)
    os.replace(tmp, directory / name)


def main(argv):
    if len(argv) != 2:
        sys.stderr.write("usage: python -I evaluate.py <runDir>\n")
        return 3
    run_dir = Path(argv[1])
    if not run_dir.is_dir():
        sys.stderr.write("runDir is not a directory\n")
        return 3
    oracle_dir = run_dir / "oracle"
    oracle_dir.mkdir(exist_ok=True)
    _clear(oracle_dir)
    try:
        run = loader.load_run(run_dir, SPEC_DIR)
        result, pair_files = evaluate(run)
    except loader.InputInvalid as exc:
        _atomic_write(
            oracle_dir,
            "oracle-error.json",
            strict_json.dumps_canonical({"code": exc.code, "detail": exc.detail, "v": 1}),
        )
        sys.stderr.write("%s\n" % exc.code)
        return 3
    for name in sorted(pair_files):
        _atomic_write(oracle_dir, name, pair_files[name])
    _atomic_write(oracle_dir, "oracle-result.json", strict_json.dumps_canonical(result))
    return result["exitCode"]


if __name__ == "__main__":
    sys.exit(main(sys.argv))

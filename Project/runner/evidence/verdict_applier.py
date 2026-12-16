"""Apply the frozen verdict ladder to oracle and recorded human rows."""
from ..execution.canonical import spec

VERDICT = spec("verdict-map.v1.json")
REASONS = {item["code"]: item for item in spec("reason-codes.json")["codes"]}
RULES = {rule["key"]: rule for rule in VERDICT["rules"]}


def required_rows(rows):
    criteria = {row["criterion"] for row in rows}
    persistence = "R-01" if "R-01" in criteria or "R-01-restart" not in criteria else "R-01-restart"
    receipt = "R-02" if "R-02" in criteria and "R-02-confirm" not in criteria else "R-02-confirm"
    return {persistence, receipt, "R-05", "R-04"} | {
        row["criterion"] for row in rows if row.get("required") and row["criterion"] in VERDICT["criterionRequirements"]
    }


def status(row):
    if any(row.get(key) for key in ("stale", "disputed", "evidenceQuarantined", "superseded")):
        return "UNFINISHED"
    human = row["criterion"] == "R-04"
    sides = (row.get("humanStatus"),) if human else (row.get("baselineOutcome"), row.get("clientOnlyOutcome"))
    if row["criterion"] == "R-02-fc" and row.get("required"):
        sides = (row.get("clientOnlyOutcome"),)
    if "FAIL" in sides:
        return "FAILED"
    if "BLOCKED" in sides or None in sides or row.get("comparisonQuarantined"):
        return "UNFINISHED"
    if human and sides == ("PENDING",):
        return "PENDING_HUMAN"
    if all(outcome == "PASS" for outcome in sides):
        note = any(REASONS.get(code, {}).get("severity") == "note" for code in row.get("notes", []))
        return "PASSED_WITH_NOTES" if note or row.get("limitationsRequireNote") else "PASSED"
    return "UNFINISHED"


def headline_key(rows, *, mode="live", provenance="LEDGER-CONSISTENT", incomplete=False, minor_note=False):
    required = required_rows(rows)
    statuses = {row["criterion"]: status(row) for row in rows}
    if any(statuses.get(key) == "FAILED" for key in required):
        return "needs_fixing"
    if incomplete or any(statuses.get(key, "UNFINISHED") == "UNFINISHED" for key in required):
        return "could_not_finish"
    advisory = any(
        key not in required and val == "FAILED" and key in VERDICT["criterionRequirements"]
        and not VERDICT["criterionRequirements"][key].get("excludedFromVerdict")
        for key, val in statuses.items()
    )
    tiers = VERDICT["provenanceTiers"]
    minimum = VERDICT["provenanceMinimumForAllPassed"]
    below = mode in minimum["appliesIn"] and tiers.index(provenance) < tiers.index(minimum["minimumTier"])
    if minor_note or advisory or below or any(statuses[key] in ("PASSED_WITH_NOTES", "PENDING_HUMAN") for key in required):
        return "ready_with_notes"
    return "all_passed"


def explanation(row):
    if row.get("comparisonQuarantined") and row["status"] == "FAILED":
        key = "notRepresentative"
    elif row["criterion"] == "R-04" and row["status"] == "FAILED":
        key = "humanCheckFailed"
    elif row["criterion"] == "R-02-fc" and row["status"] == "FAILED" and not row.get("required"):
        key = "advisoryFailure"
    else:
        key = {
            ("PASS", "FAIL"): "clientOnlyFailed", ("FAIL", "PASS"): "baselineOnlyFailed", ("FAIL", "FAIL"): "bothFailed",
            ("FAIL", "BLOCKED"): "baselineFailedClientUnknown", ("BLOCKED", "FAIL"): "clientOnlyFailedBaselineUnobserved",
        }.get((row.get("baselineOutcome"), row.get("clientOnlyOutcome"))) if row["status"] == "FAILED" else None
    return VERDICT["explanations"][key]["meaning"] if key else None


def build_view(oracle, plan, observed_utc, *, human=None, stale=False, stale_criteria=None, disputes=()):
    metadata = {"observedUtc": observed_utc, "buildDigestShort": plan["build"]["artifactDigest"][:12],
                "provenanceTier": "LEDGER-CONSISTENT", "stale": stale}
    quarantine_reasons = (oracle["quarantine"] or {}).get("reasons", [])
    planned = {item["criterion"]: item for item in plan["criteria"]}
    rows = []
    for criterion in [*oracle["criteria"], *oracle["composites"]]:
        name, revision = criterion["criterion"], criterion["revision"]
        sides = criterion.get("sides") or {}
        baseline, buyer = (sides.get(key) or {} for key in ("baseline", "clientOnly"))
        preserved = bool(baseline.get("outcome") or buyer.get("outcome"))
        quarantined = criterion["status"] == "QUARANTINED"
        reasons = [side.get("primaryReason") for side in (baseline, buyer)]
        for side in (baseline, buyer):
            reasons.extend(side.get("secondaryReasons", []))
        if quarantined:
            reasons.extend(item["code"] for item in quarantine_reasons if not item["criteria"] or name in item["criteria"])
        rows.append({
            **metadata, "stale": stale if stale_criteria is None else name in stale_criteria,
            "criterion": name, "revision": revision, "criterionRevision": f"{name} {revision}",
            "kind": "composite" if name == "R-05" else "pair",
            "comparison": criterion["comparison"], "baselineOutcome": baseline.get("outcome"),
            "clientOnlyOutcome": buyer.get("outcome"), "humanStatus": None,
            "reasonCodes": list(dict.fromkeys(reason for reason in reasons if reason)),
            "notes": criterion["notes"], "limitations": criterion["limitations"], "superseded": False,
            "disputed": name in disputes or "*" in disputes, "evidenceQuarantined": quarantined and not preserved,
            "comparisonQuarantined": quarantined and preserved, "required": planned.get(name, {}).get("required", False),
        })
    rows.append({
        **metadata, "stale": stale if stale_criteria is None else "R-04" in stale_criteria,
        "criterion": "R-04", "revision": "v1", "criterionRevision": "R-04 v1", "kind": "human",
        "comparison": None, "baselineOutcome": None, "clientOnlyOutcome": None,
        "humanStatus": human["status"] if human else "PENDING", "humanReview": human,
        "reasonCodes": [], "notes": [], "limitations": ["Records a named clean-machine setup review."],
        "disputed": "R-04" in disputes or "*" in disputes, "evidenceQuarantined": False, "comparisonQuarantined": False,
        "superseded": False,
    })
    limitations = sorted({item for row in rows for item in row["limitations"]})
    key = headline_key(rows, incomplete=oracle["exitCode"] == 2, minor_note=plan["parameters"]["approvalRef"] is None)
    rule = RULES[key]
    required = required_rows(rows)
    fixes = []
    for row in rows:
        row["required"] = row["criterion"] in required
        row["status"] = status(row)
        row["explanation"] = explanation(row)
        if row["status"] == "FAILED":
            fixes.append({"criterion": row["criterion"], "reasonCodes": row["reasonCodes"], "summary": row["explanation"]})
        label = VERDICT["criterionRequirements"].get(row["criterion"], {})
        if "mandatoryLabel" in label or label.get("rehearsalOnly"):
            row["label"] = label.get("mandatoryLabel", "Rehearsal only")
    return {
        **metadata, "headline": rule["headline"], "headlineKey": key, "subline": rule["subline"],
        "rows": sorted(rows, key=lambda row: row["criterion"]), "limitations": limitations,
        "criterionRevision": sorted(row["criterionRevision"] for row in rows),
        "developerFixBrief": fixes,
    }

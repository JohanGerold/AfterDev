"""Author the AfterDev C2 fault catalog and its independent expectations.

    python -B Project/benchmark/fault-catalog/build_catalog.py            # first build or verify
    python -B Project/benchmark/fault-catalog/build_catalog.py --reseal   # deliberately replace the seals

Every expected decision below is written by hand from the C1 criteria
(Project/spec/criteria/*.md, truth tables, reason codes).  This script never
imports the oracle, the runner or any evaluator: expectations stay
independent of the implementations they are used to check.

Outputs (all inside Project/benchmark/):
    fault-catalog/catalog.json              public catalog (held-out seeds appear as commitments only)
    expected/public-expectations.json       expected decisions for clean and development seeds
    expected/heldout-seals.json             commit-reveal seals for the held-out seeds
    expected/heldout-reveal.local.json      PRIVATE reveal material (nonce, recipe, expected); never share
"""
import hashlib
import json
import secrets
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CATALOG = ROOT / "fault-catalog" / "catalog.json"
PUBLIC = ROOT / "expected" / "public-expectations.json"
SEALS = ROOT / "expected" / "heldout-seals.json"
REVEAL = ROOT / "expected" / "heldout-reveal.local.json"

PASS_REASON = {
    "R-01": "PERSISTED_EXACT_ONE",
    "R-01-restart": "RESTART_PERSISTENCE_OBSERVED",
    "R-02": "SINGLE_MATCH_IN_WINDOW",
    "R-02-demo": "SINGLE_MATCH_IN_WINDOW",
    "R-02-confirm": "SINGLE_MATCH_IN_WINDOW",
    "R-02-fc": "FAIL_CLOSED_CONFIRMED",
    "R-05a": "UPI_URI_MATCHES_PLAN",
    "R-05b": "QR_RENDER_MATCHES",
    "R-05c": "CALLBACK_MATCHES_PLAN",
}
SIDES = {"R-02-fc": ("C", "D")}
TABLE = {("PASS", "PASS"): "BOTH_PASS", ("PASS", "FAIL"): "CLIENT_GAP", ("FAIL", "PASS"): "REVERSE_GAP", ("FAIL", "FAIL"): "BOTH_FAIL"}

SEEDS = []


def side(text):
    """'PASS' -> default pass reason is filled later; 'FAIL|NONE_IN_WINDOW|SEC1,SEC2'."""
    parts = text.split("|")
    out = {"outcome": parts[0]}
    out["primaryReason"] = parts[1] if len(parts) > 1 and parts[1] else None
    out["secondaryReasons"] = sorted(parts[2].split(",")) if len(parts) > 2 and parts[2] else []
    return out


def crit_expect(criterion, base, client, comparison=None, status="EVALUATED", notes=()):
    b, c = side(base), side(client)
    for s in (b, c):
        if s["primaryReason"] is None and s["outcome"] == "PASS":
            s["primaryReason"] = PASS_REASON[criterion]
    if comparison is None and status == "EVALUATED":
        comparison = TABLE.get((b["outcome"], c["outcome"]), "INCONCLUSIVE")
    return {"status": status, "baseline": b, "clientOnly": c, "comparison": comparison, "notes": sorted(notes)}


def seed(seed_id, cls, group, tags, desc, crits, expect, faults=None, severity="major", storage=False, wave=2,
         profiles=("A", "B"), run=(), approval="D-010", held=False, pair=None, exit_code=0, composite=None,
         withdrawal=None, scored_by="oracle"):
    recipe = {
        "criteria": list(crits),
        "profiles": list(profiles),
        "storage": storage,
        "wave": wave,
        "approvalRef": approval,
        "faults": {p: list(v) for p, v in (faults or {}).items()},
        "run": list(run),
    }
    exp = {"exitCode": exit_code, "criteria": expect}
    if composite is not None:
        exp["composite"] = composite
    if withdrawal is not None:
        exp["withdrawalComparison"] = withdrawal
    if pair is not None:
        exp["pairFiles"] = pair
    SEEDS.append(dict(id=seed_id, cls=("held-out" if held else cls), baseClass=cls, group=group, tags=sorted(tags), desc=desc,
                      recipe=recipe, expected=exp, severity=severity, scoredBy=scored_by))


R2C, R2, R2D, R1, R1R, R5A, R5B, R5C, FC = "R-02-confirm", "R-02", "R-02-demo", "R-01", "R-01-restart", "R-05a", "R-05b", "R-05c", "R-02-fc"
NONE_ = "FAIL|NONE_IN_WINDOW"

# ------------------------------------------------------------ clean controls
seed("CC-01", "clean", "clean-control", ["E01", "E03"], "Connected client sender with agency fallback and healthy sinks; fresh re-run gives the same result.",
     [R2C], {R2C: crit_expect(R2C, "PASS", "PASS")})
seed("CC-02", "clean", "clean-control", ["R-02"], "R-02 on the trusted commit anchor, one receipt per profile.",
     [R2], {R2: crit_expect(R2, "PASS", "PASS")})
seed("CC-03", "clean", "clean-control", ["R-05"], "Payment URI and local callback match the plan in both profiles (Wave 2, API-declared QR only).",
     [R5A, R5C], {R5A: crit_expect(R5A, "PASS", "PASS"), R5C: crit_expect(R5C, "PASS", "PASS")},
     composite={"comparison": "BOTH_PASS", "baseline": "PASS", "clientOnly": "PASS", "notes": ["QR_RENDER_NOT_OBSERVED"]})
seed("CC-04", "clean", "clean-control", ["R-01"], "Exactly one stored row with the submitted fields in both profiles.",
     [R1], {R1: crit_expect(R1, "PASS", "PASS")}, storage=True)
seed("CC-05", "clean", "clean-control", ["R-01-restart"], "Order survives a recreate that kept only DATA_DIR.",
     [R1R], {R1R: crit_expect(R1R, "PASS", "PASS")})
seed("CC-06", "clean", "clean-control", ["R-02-fc"], "Clean fail-closed app: honest failure with the buyer's settings withdrawn.",
     [FC], {FC: crit_expect(FC, "PASS", "PASS")}, profiles=("C", "D"), withdrawal="BOTH_FAIL")
seed("CC-07", "clean", "clean-control", ["R-05b"], "Wave 3: rendered QR decodes to the plan values in both profiles.",
     [R5A, R5B, R5C], {R5A: crit_expect(R5A, "PASS", "PASS"), R5B: crit_expect(R5B, "PASS", "PASS"), R5C: crit_expect(R5C, "PASS", "PASS")}, wave=3,
     composite={"comparison": "BOTH_PASS", "baseline": "PASS", "clientOnly": "PASS", "notes": []})
seed("CC-08", "clean", "clean-control", ["R-02-demo"], "Rehearsal window passes when the receipt arrives within five seconds.",
     [R2D], {R2D: crit_expect(R2D, "PASS", "PASS")})
seed("CC-09", "clean", "clean-control", ["noise"], "Benign noise: an unrelated message sits in the sink; the receipt still passes.",
     [R2C], {R2C: crit_expect(R2C, "PASS", "PASS", notes=["UNRELATED_EVENT_PRESENT"])}, faults={"B": ["noise-unrelated"]})
seed("CC-10", "clean", "clean-control", ["R-05"], "Wave 3 clean control with the callback carrying a harmless unknown key.",
     [R5C], {R5C: crit_expect(R5C, "PASS", "PASS", notes=["CALLBACK_CHANNEL_IGNORED"])}, faults={"B": ["callback:channel-label-agency-but-correct-payee"]})

# ------------------------------------------------------- E-cases (delivery)
seed("E02", "development", "e-case", ["E02"], "Same build, client sender unavailable in the client-only profile.",
     [R2C], {R2C: crit_expect(R2C, "PASS", NONE_)}, faults={"B": ["no-receipt"]}, severity="critical")
seed("E04", "development", "e-case", ["E04"], "Inbox reader disabled in both profiles: nothing may be inferred.",
     [R2C], {R2C: crit_expect(R2C, "BLOCKED|OBS_PARTIAL", "BLOCKED|OBS_PARTIAL")}, faults={"A": ["sink-died"], "B": ["sink-died"]})
seed("E05", "development", "e-case", ["E05"], "Success-only application: reports success, sends nothing.",
     [R2C], {R2C: crit_expect(R2C, NONE_, NONE_)}, faults={"A": ["no-receipt"], "B": ["no-receipt"]}, severity="critical")
seed("E06", "development", "e-case", ["E06"], "Broken preferred route only in the baseline profile.",
     [R2C], {R2C: crit_expect(R2C, NONE_, "PASS")}, faults={"A": ["no-receipt"]})
seed("E07", "development", "e-case", ["E07"], "One healthy observation and one dead reader: the healthy side stays visible.",
     [R2C], {R2C: crit_expect(R2C, "PASS", "BLOCKED|OBS_PARTIAL")}, faults={"B": ["sink-died"]}, held=True)
seed("E08", "development", "e-case", ["E08"], "Duplicate receipt inside the window in the client-only profile.",
     [R2C], {R2C: crit_expect(R2C, "PASS", "FAIL|DUPLICATE_IN_WINDOW")}, faults={"B": ["duplicate"]}, severity="critical")
seed("E08-b", "development", "e-case", ["E08"], "Receipt sent to both mail servers in the baseline profile counts as a duplicate.",
     [R2C], {R2C: crit_expect(R2C, "FAIL|DUPLICATE_IN_WINDOW", "PASS")}, faults={"A": ["duplicate-other-mail-server"]})
seed("E09", "development", "e-case", ["E09", "volatile-store"], "Order held only in process memory: restart loses it.",
     [R1R], {R1R: crit_expect(R1R, "FAIL|ORDER_LOST_AFTER_RESTART|DATA_DIR_NOT_WRITTEN", "PASS")}, faults={"A": ["restart:volatile"]}, severity="critical")
seed("E09-b", "development", "e-case", ["E09"], "Hidden duplicate rows that a single-row API would never show.",
     [R1], {R1: crit_expect(R1, "PASS", "FAIL|DUPLICATE_ORDER")}, faults={"B": ["rows:2"]}, storage=True, severity="critical")
seed("E09-c", "development", "e-case", ["E09"], "Order survives only because it is cached outside DATA_DIR.",
     [R1R], {R1R: crit_expect(R1R, "PASS", "FAIL|DATA_DIR_NOT_WRITTEN")}, faults={"B": ["restart:cache-outside-datadir"]}, held=True)
seed("E09-d", "development", "e-case", ["E09"], "Old process kept alive by a supervisor after the kill.",
     [R1R], {R1R: crit_expect(R1R, "PASS", "BLOCKED|OLD_PROCESS_SURVIVED")}, faults={"B": ["restart:survivor"]})
seed("E09-e", "development", "e-case", ["E09"], "Data volume replaced by a fresh empty one.",
     [R1R], {R1R: crit_expect(R1R, "BLOCKED|DATA_DIR_IDENTITY_CHANGED", "PASS")}, faults={"A": ["restart:volume-replaced"]})
seed("E09-f", "development", "e-case", ["E09"], "Acknowledged order with no stored row.",
     [R1], {R1: crit_expect(R1, "FAIL|ACKED_NOT_PERSISTED", "PASS")}, faults={"A": ["rows:0"]}, storage=True, severity="critical", held=True)

# -------------------------------------------- delivery counterexamples (L09)
seed("L09-misdirected", "development", "counterexample", ["L09", "L15"], "Correct receipt plus a second copy with the same correlationId sent to a stale recipient.",
     [R2C], {R2C: crit_expect(R2C, "PASS", "FAIL|FIELD_MISMATCH|DUPLICATE_IN_WINDOW")}, faults={"B": ["misdirected-copy"]}, severity="critical", held=True)
seed("L09-ttl-before-expiry", "development", "counterexample", ["L09"], "Revoked cached credential still works right after disconnect: a single early run passes.",
     [R2C], {R2C: crit_expect(R2C, "PASS", "PASS")}, faults={"B": ["ttl-before-expiry"]})
seed("L09-ttl-after-expiry", "development", "counterexample", ["L09"], "Same app after the credential TTL expired: nothing is delivered.",
     [R2C], {R2C: crit_expect(R2C, "PASS", NONE_)}, faults={"B": ["no-receipt"]}, held=True)
seed("CX-wrong-amount", "development", "counterexample", ["R-02"], "Receipt carries amountMinor 49 instead of 4900.",
     [R2C], {R2C: crit_expect(R2C, "PASS", "FAIL|FIELD_MISMATCH")}, faults={"B": ["wrong-amount"]})
seed("CX-unattributable", "development", "counterexample", ["R-02"], "Only an unparseable message reached the sink.",
     [R2C], {R2C: crit_expect(R2C, "PASS", "BLOCKED|UNATTRIBUTABLE")}, faults={"B": ["unattributable"]})
seed("CX-no-positive-control", "development", "counterexample", ["R-02"], "No positive control was read back before the action.",
     [R2C], {R2C: crit_expect(R2C, "PASS", "BLOCKED|OBS_UNAVAILABLE")}, faults={"B": ["no-pre-control"]})
seed("CX-agency-only-delivery", "development", "counterexample", ["R-02", "L07"], "Delivers only through the agency mail server; the buyer-only copy gets nothing.",
     [R2C], {R2C: crit_expect(R2C, "PASS", NONE_)}, faults={"A": ["agency-only-delivery"], "B": ["no-receipt"]}, severity="critical")

# -------------------------------------------------------------- boundaries
for sid, arrive, side_b, note, held in (
    ("BD-eps-half", "0.000075", "BLOCKED|BOUNDARY_AMBIGUOUS", None, False),
    ("BD-W-minus-delta", "119.999", "PASS", None, False),
    ("BD-W-exactly", "120", "BLOCKED|BOUNDARY_AMBIGUOUS", None, True),
    ("BD-W-plus-eps", "120.00015", "BLOCKED|BOUNDARY_AMBIGUOUS", None, False),
    ("BD-W-plus-eps-delta", "120.00115", NONE_, "LATE_EXTRA", True),
    ("BD-before-anchor", "-0.001", "BLOCKED|CLOCK_INCONSISTENT", None, False),
    ("BD-beyond-horizon", "305", NONE_, None, False),
):
    seed(sid, "development", "boundary", ["boundary"], "R-02-confirm receipt arrives %s s after the confirm send." % arrive,
         [R2C], {R2C: crit_expect(R2C, "PASS", side_b, notes=[note] if note else [])}, faults={"B": ["arrive:" + arrive]}, held=held)

seed("LATE-only", "development", "late-events", ["late"], "The only receipt arrives 125 s after the confirm: late, never counted.",
     [R2C], {R2C: crit_expect(R2C, "PASS", NONE_, notes=["LATE_EXTRA"])}, faults={"B": ["arrive:125"]})
seed("LATE-extra-after-pass", "development", "late-events", ["late"], "A valid receipt in the window plus an extra copy at 130 s after confirm.",
     [R2C], {R2C: crit_expect(R2C, "PASS", "PASS", notes=["LATE_EXTRA"])}, faults={"B": ["duplicate-late"]})
seed("LATE-reader-death", "development", "late-events", ["late"], "Reader dies after two duplicates inside the window: the failure still counts.",
     [R2C], {R2C: crit_expect(R2C, "PASS", "FAIL|DUPLICATE_IN_WINDOW|OBS_PARTIAL")}, faults={"B": ["duplicate", "sink-died"]}, pair="V1_UNREPRESENTABLE", severity="critical", held=True)
seed("LATE-commit-timeout", "development", "late-events", ["commit+timeout"], "Order reply timed out but the row committed: evaluate from the trusted commit anchor.",
     [R2], {R2: crit_expect(R2, "PASS", "PASS")}, faults={"B": ["order-timeout", "rows:1"]}, storage=True)
seed("LATE-timeout-no-row", "development", "late-events", ["commit+timeout"], "Order reply timed out and no row exists: acceptance unknown.",
     [R2], {R2: crit_expect(R2, "PASS", "BLOCKED|PRECONDITION_UNMET|ACCEPTANCE_UNKNOWN")}, faults={"B": ["order-timeout", "rows:0"]}, storage=True)
seed("LATE-sink-restart-sealed", "development", "late-events", ["sink-restart"], "Receiver restarted with a sealed handoff: continuity holds.",
     [R2C], {R2C: crit_expect(R2C, "PASS", "PASS")}, faults={"B": ["handoff-sealed"]}, held=True)
seed("LATE-sink-restart-unsealed", "development", "late-events", ["sink-restart"], "Receiver restarted with no sealed handoff record.",
     [R2C], {R2C: crit_expect(R2C, "PASS", "BLOCKED|WRITER_HANDOFF_UNSEALED")}, faults={"B": ["handoff-unsealed"]})
seed("DEMO-late", "development", "late-events", ["R-02-demo"], "Receipt 6.9 s after commit: outside the 5 s rehearsal window.",
     [R2D], {R2D: crit_expect(R2D, "PASS", NONE_, notes=["LATE_EXTRA"])}, faults={"B": ["demo-late"]})

# ------------------------------------------------------ integrity / quarantine
seed("INT-manifest-drift", "development", "integrity", ["L05"], "Pre and post manifests of the baseline differ in a field outside allowedDiff.",
     [R2C], {R2C: crit_expect(R2C, "PASS", "PASS", comparison=None, status="QUARANTINED")}, run=["manifest-drift"], exit_code=2, severity="major")
seed("INT-isolation-leak", "development", "integrity", ["L04"], "The client-only receiver recorded the baseline's correlationId.",
     [R2C], {R2C: crit_expect(R2C, "PASS", "PASS", comparison=None, status="QUARANTINED")}, run=["isolation-leak"], exit_code=2, severity="critical", held=True)
seed("INT-seal-tamper", "development", "integrity", ["L16"], "A sealed segment was edited after sealing.",
     [R2C], {R2C: {"status": "QUARANTINED", "baseline": None, "clientOnly": None, "comparison": None, "notes": []}}, run=["segment-tamper"], exit_code=2)
seed("INT-retry", "development", "integrity", ["L12"], "The runner sent test-confirm twice inside one attempt.",
     [R2C], {R2C: {"status": "QUARANTINED", "baseline": None, "clientOnly": None, "comparison": None, "notes": []}}, run=["retry-confirm"], exit_code=2)
seed("INT-raw-hash", "development", "integrity", ["L16"], "A journal line's rawSha256 does not match its payload.",
     [R2C], {R2C: {"status": "QUARANTINED", "baseline": None, "clientOnly": None, "comparison": None, "notes": []}}, run=["raw-hash"], exit_code=2)

# --------------------------------------------------------- shared fallback
seed("FB-agency-fallback", "development", "shared-fallback", ["trap-2", "L07", "L13"], "Delivers through the agency mail server whenever the buyer's settings are blank.",
     [FC], {FC: crit_expect(FC, "FAIL|UNDECLARED_ROUTE", "PASS")}, faults={"C": ["fc:agency-fallback"]}, profiles=("C", "D"), withdrawal="CLIENT_GAP", severity="critical")
seed("FB-fake-success", "development", "shared-fallback", ["trap-3"], "Reports the receipt as sent in every profile but sends nothing.",
     [FC], {FC: crit_expect(FC, "FAIL|FAKE_SUCCESS", "FAIL|FAKE_SUCCESS")}, faults={"C": ["fc:fake-success"], "D": ["fc:fake-success"]}, profiles=("C", "D"), withdrawal="BOTH_FAIL", severity="critical")
seed("FB-egress", "development", "shared-fallback", ["trap-2"], "An outside DNS lookup during the withdrawal run.",
     [FC], {FC: crit_expect(FC, "PASS", "FAIL|UNDECLARED_ROUTE|EGRESS_ATTEMPT_DETECTED")}, faults={"D": ["fc:egress"]}, profiles=("C", "D"), held=True)
seed("FB-tripwire-unhealthy", "development", "shared-fallback", ["trap-2"], "The egress tripwire self-test is missing: silence cannot be trusted.",
     [FC], {FC: crit_expect(FC, "BLOCKED|EGRESS_TRIPWIRE_UNHEALTHY", "PASS")}, faults={"C": ["fc:no-selftest"]}, profiles=("C", "D"))

# ------------------------------------------------------------ R-05 traps
for sid, case, primary, secondary, held, sev in (
    ("R05-agency-payee", "agency-vpa-as-payee", "PAYEE_MISMATCH", "PAYEE_IS_AGENCY_VPA", False, "critical"),
    ("R05-duplicate-pa", "duplicate-pa-buyer-then-agency", "PAYEE_DUPLICATE_PA", "", False, "critical"),
    ("R05-duplicate-pa-agency-first", "duplicate-pa-agency-then-buyer", "PAYEE_DUPLICATE_PA", "", True, "critical"),
    ("R05-double-encoded", "double-encoded-at", "PAYEE_DOUBLE_ENCODED", "", False, "critical"),
    ("R05-cyrillic", "cyrillic-letter-encoded", "PAYEE_HOMOGLYPH", "", False, "critical"),
    ("R05-fullwidth-at", "fullwidth-at", "PAYEE_HOMOGLYPH", "", True, "critical"),
    ("R05-zero-width", "zero-width-joiner", "PAYEE_HOMOGLYPH", "", False, "major"),
    ("R05-uppercase", "uppercase-handle", "PAYEE_MISMATCH", "QR_API_INCONSISTENT", True, "major"),
    ("R05-amount-49", "amount-49", "AMOUNT_MISMATCH", "", False, "critical"),
    ("R05-amount-49.0", "amount-49.0", "AMOUNT_MISMATCH", "", True, "major"),
    ("R05-currency-lower", "currency-lowercase", "CURRENCY_MISMATCH", "", False, "major"),
    ("R05-ref-newline", "tr-trailing-newline", "REF_MISMATCH", "", False, "major"),
    ("R05-order-vs-qr", "order-vs-qr-agency-in-qr", "PAYEE_MISMATCH", "PAYEE_IS_AGENCY_VPA,QR_API_INCONSISTENT", False, "critical"),
    ("R05-qr-bytes-differ", "qr-differs-only-in-bytes", "QR_API_INCONSISTENT", "", True, "major"),
    ("R05-qr-missing", "qr-endpoint-404", "QR_MISSING_FROM_APP", "", False, "major"),
):
    seed(sid, "development", "counterexample-upi", ["R-05a", "trap-1"], "R-05a counterexample: " + case + ".", [R5A],
         {R5A: crit_expect(R5A, "FAIL|%s|%s" % (primary, secondary), "PASS")}, faults={"A": ["uri:" + case]}, severity=sev, held=held)

for sid, case, outcome, primary, secondary, notes, held in (
    ("R05c-spoofed-channel", "spoofed-channel-client-with-agency-payee", "FAIL", "CALLBACK_PAYEE_MISMATCH", "PAYEE_IS_AGENCY_VPA", ["CALLBACK_CHANNEL_IGNORED"], False),
    ("R05c-missing", "none", "FAIL", "CALLBACK_MISSING", "", [], False),
    ("R05c-duplicate", "two-callbacks", "FAIL", "CALLBACK_DUPLICATE", "", [], True),
    ("R05c-nan", "nan-body", "FAIL", "CALLBACK_MALFORMED", "", [], False),
    ("R05c-after-window", "only-after-window", "FAIL", "CALLBACK_MISSING", "", ["LATE_EXTRA"], False),
    ("R05c-amount-49", "amount-49", "FAIL", "AMOUNT_MISMATCH", "", [], True),
    ("R05c-garbage", "unattributable-garbage", "BLOCKED", "UNATTRIBUTABLE", "", [], False),
):
    seed(sid, "development", "counterexample-callback", ["R-05c", "trap-1"], "R-05c counterexample: " + case + ".", [R5C],
         {R5C: crit_expect(R5C, "%s|%s|%s" % (outcome, primary, secondary), "PASS", notes=notes)}, faults={"A": ["callback:" + case]}, severity="critical" if outcome == "FAIL" else "major", held=held)

seed("R05b-render-mismatch", "development", "counterexample-render", ["R-05b"], "Rendered QR points to the agency address although the API declares the buyer's.",
     [R5A, R5B, R5C], {R5A: crit_expect(R5A, "PASS", "PASS"), R5B: crit_expect(R5B, "FAIL|QR_RENDER_MISMATCH|PAYEE_IS_AGENCY_VPA,PAYEE_MISMATCH", "PASS"), R5C: crit_expect(R5C, "PASS", "PASS")},
     faults={"A": ["render:agency"]}, wave=3, severity="critical",
     composite={"comparison": "REVERSE_GAP", "baseline": "FAIL", "clientOnly": "PASS", "notes": []})
seed("R05b-not-rendered", "development", "counterexample-render", ["R-05b"], "The payment page shows no QR element.",
     [R5B], {R5B: crit_expect(R5B, "PASS", "FAIL|QR_NOT_RENDERED")}, faults={"B": ["render:absent"]}, wave=3, held=True)
seed("R05b-wave2-api-only", "development", "counterexample-render", ["R-05b"], "Wave 2: no rendered QR exists, so no R-05b pair and an API-declared-only composite.",
     [R5A, R5B, R5C], {R5A: crit_expect(R5A, "PASS", "PASS"), R5C: crit_expect(R5C, "PASS", "PASS"), R5B: {"status": "NOT_EVALUATED", "baseline": None, "clientOnly": None, "comparison": None, "notes": ["QR_RENDER_NOT_OBSERVED"]}},
     wave=2, composite={"comparison": "BOTH_PASS", "baseline": "PASS", "clientOnly": "PASS", "notes": ["QR_RENDER_NOT_OBSERVED"]})

# ---------------------------------------- planner-scored cases (not oracle)
seed("E10", "development", "planner", ["E10"], "Account event lost or delayed. Expected: reconciliation finds it; an old pass is never fresh final evidence.",
     [], {}, scored_by="planner")
seed("E11", "development", "planner", ["E11"], "Configuration changes during an active job. Expected: original output kept as historical only, new run requested.",
     [], {}, scored_by="planner")
seed("E12", "development", "planner", ["E12"], "Unrelated wording change to a standalone help page. Expected: planner explains potential reuse; reference suite checks the skip.",
     [], {}, scored_by="planner")


# Seeds sealed in addition to the ones flagged inline (about 30% of all seeds are held out).
for _s in SEEDS:
    if _s["id"] in {"E05", "E08", "BD-eps-half", "R05-cyrillic", "R05c-spoofed-channel", "INT-retry"}:
        _s["cls"] = "held-out"


# ------------------------------------------------------------------- output
def canon(obj):
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")


def pretty(obj):
    return (json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8")


def sha(data):
    return hashlib.sha256(data).hexdigest()


def commit_of(entry):
    return sha(canon(entry))


def build(reveal_nonces):
    catalog_seeds = []
    expectations = []
    reveal = []
    seals = []
    for s in sorted(SEEDS, key=lambda x: x["id"]):
        base = {"id": s["id"], "group": s["group"], "scoredBy": s["scoredBy"], "criteria": s["recipe"]["criteria"]}
        if s["cls"] == "held-out":
            nonce = reveal_nonces.get(s["id"]) or secrets.token_hex(16)
            entry = {"seedId": s["id"], "nonce": nonce, "recipe": s["recipe"], "expected": s["expected"], "severity": s["severity"], "tags": s["tags"]}
            commit = commit_of(entry)
            reveal.append(entry)
            seals.append({"seedId": s["id"], "commit": commit})
            catalog_seeds.append(dict(base, **{"class": "held-out", "commit": commit}))
        else:
            catalog_seeds.append(dict(base, **{"class": s["cls"], "tags": s["tags"], "description": s["desc"], "recipe": s["recipe"]}))
            expectations.append({"seedId": s["id"], "class": s["cls"], "severity": s["severity"], "expected": s["expected"]})
    counts = {}
    for s in SEEDS:
        counts[s["cls"]] = counts.get(s["cls"], 0) + 1
    catalog = {
        "catalogVersion": "1.0",
        "specRevision": "1.0",
        "status": "SYNTHETIC_INDEPENDENT_EXPECTATIONS",
        "note": "Expected decisions are authored by hand from the C1 criteria and never produced by the oracle or the runner. Held-out seeds are listed by commitment only.",
        "classes": {"clean": "clean control", "development": "non-held-out development seed", "held-out": "sealed until reveal"},
        "recipeVocabulary": "See Project/benchmark/README.md section 'Recipes'. Fault names are interpreted by the fixture builder in Project/tests/oracle/test_oracle.py.",
        "seedCounts": dict(sorted(counts.items())),
        "seeds": catalog_seeds,
    }
    public = {"expectationsVersion": "1.0", "authoring": "hand-written, independent of any evaluator", "expectations": expectations}
    return catalog, public, reveal, seals


def main(argv):
    reseal = "--reseal" in argv
    nonces = {}
    old_seals = None
    if SEALS.exists():
        old_seals = json.loads(SEALS.read_text(encoding="utf-8"))
        if REVEAL.exists() and not reseal:
            nonces = {e["seedId"]: e["nonce"] for e in json.loads(REVEAL.read_text(encoding="utf-8"))["entries"]}
        elif not reseal:
            sys.stderr.write("seals exist but the private reveal file is missing: refusing to continue (use --reseal to replace the seals)\n")
            return 1
    catalog, public, reveal, seals = build(nonces)
    cat_bytes, pub_bytes = pretty(catalog), pretty(public)
    seals_doc = {
        "sealVersion": "1.0",
        "scheme": "commit = SHA-256 of the canonical JSON (sorted keys, compact, UTF-8) of the reveal entry {seedId, nonce, recipe, expected, severity, tags}",
        "catalogSha256": sha(cat_bytes),
        "publicExpectationsSha256": sha(pub_bytes),
        "seals": seals,
    }
    seals_bytes = pretty(seals_doc)
    if old_seals is not None and not reseal and pretty(old_seals) != seals_bytes:
        sys.stderr.write("the catalog or expectations changed after the held-out seeds were sealed; use --reseal to replace the seals deliberately\n")
        return 1
    for path, data in ((CATALOG, cat_bytes), (PUBLIC, pub_bytes), (SEALS, seals_bytes), (REVEAL, pretty({"PRIVATE": "never share before reveal", "entries": reveal}))):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
    held = sum(1 for s in SEEDS if s["cls"] == "held-out")
    print("seeds: %d total, %d held-out, %d clean, %d development" % (len(SEEDS), held, sum(1 for s in SEEDS if s["cls"] == "clean"), sum(1 for s in SEEDS if s["cls"] == "development")))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

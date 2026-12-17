"""The only path from standalone evaluation to a published buyer result."""
import base64
import re
from pathlib import Path

from ..execution.canonical import (
    canonical, compute_input_digest, input_inventory, parse_canonical, read_lines, sha256, spec, spec_digests,
)
from ..execution.manifests import PROFILE_FIELDS, artifact_digest
from ..execution.orchestrator import BINDINGS
from ..integration.oracle_adapter import invoke
from ...tests.check_contract import validate
from .ledger import build_ledger
from .verdict_applier import REASONS, build_view

VERDICT_FIELDS = {
    "v", "oracleVersion", "runId", "specDigests", "inputDigest", "exitCode", "criteria", "composites",
    "diagnostics", "quarantine", "runLevelNotes",
}
RESULT_ROW_FIELDS = {
    "criterion", "revision", "windowSeconds", "baselineProfile", "clientOnlyProfile", "status", "comparison",
    "limitations", "notes", "pairFile", "pairSha256", "pairOmittedReason", "sides",
}
COMPOSITE_FIELDS = {"criterion", "revision", "status", "comparison", "notes", "limitations", "sides"}
ROLES = ("baseline", "clientOnly")
COMPARISONS = {(row["baseline"], row["clientOnly"]): row["comparison"]
               for row in spec("truth-tables/pair-comparison.json")["table"]}
EVENT_FIELDS = {"v", "sinkInstanceId", "writerLifecycleId", "seq", "tArrivalNs", "kind", "rawB64", "rawSha256", "envelope"}


class PublicationRefused(RuntimeError):
    pass


def require(condition, reason):
    if not condition:
        raise PublicationRefused(reason)


def immutable_read(path, digest):
    require(path.is_file() and not path.is_symlink(), "Expected a regular evidence file")
    raw = path.read_bytes()
    require(sha256(raw) == digest, "Evidence bytes changed while preparing publication")
    return raw


def verify_summary(result, planned, rows):
    require(isinstance(result["runLevelNotes"], list) and all(
        isinstance(note, str) for note in result["runLevelNotes"]
    ), "Invalid evaluator run notes")
    diagnostics = result["diagnostics"]
    require(diagnostics.keys() == {"withdrawalPair"}, "Unexpected evaluator diagnostics")
    withdrawal = diagnostics["withdrawalPair"]
    if "R-02-fc" in planned:
        require(withdrawal.keys() == {"baselineProfile", "clientOnlyProfile", "comparison", *ROLES}
                and (withdrawal["baselineProfile"], withdrawal["clientOnlyProfile"]) == ("C", "D"),
                "Invalid withdrawal diagnostic identity")
        for role in ROLES:
            side = withdrawal[role]
            require(side.keys() == {"outcome", "primaryReason"} and side["primaryReason"] in REASONS
                    and side["outcome"] in {"PASS", "FAIL", "BLOCKED", "QUARANTINE"},
                    "Invalid withdrawal diagnostic side")
        require(withdrawal["comparison"] == COMPARISONS.get(tuple(withdrawal[role]["outcome"] for role in ROLES)),
                "Invalid withdrawal diagnostic comparison")
    else:
        require(withdrawal is None, "Unplanned withdrawal diagnostic")

    composites = result["composites"]
    has_payment = {"R-05a", "R-05c"} <= planned.keys()
    require(isinstance(composites, list) and len(composites) == int(has_payment), "Unexpected payment composite")
    if not has_payment:
        return
    composite = composites[0]
    require(composite.keys() == COMPOSITE_FIELDS and composite["criterion"] == "R-05"
            and composite["revision"] == BINDINGS["R-05"]["revision"], "Invalid payment composite identity")
    parts = {part: rows.get(f"R-05{part}") for part in ("a", "b", "c")}
    if any(row and row["status"] == "QUARANTINED" for row in parts.values()):
        require(composite["status"] == "QUARANTINED" and composite["comparison"] is None
                and composite["sides"] is None, "Invalid quarantined payment composite")
        return
    require(composite["status"] == "EVALUATED" and composite["sides"].keys() == set(ROLES),
            "Invalid evaluated payment composite")
    for role in ROLES:
        side = composite["sides"][role]
        expected = {part: row["sides"][role]["outcome"] if row and row["status"] == "EVALUATED" else "NOT_OBSERVED"
                    for part, row in parts.items()}
        require(side.keys() == {"outcome", "primaryReason", "parts"} and side["primaryReason"] in REASONS
                and side["parts"] == expected, "Payment composite parts disagree with their criteria")
    outcomes = tuple(composite["sides"][role]["outcome"] for role in ROLES)
    require(outcomes in COMPARISONS and composite["comparison"] == COMPARISONS[outcomes],
            "Invalid payment composite comparison")


def inspect_inputs(run_dir, plan, inventory):
    evidence = {"seals": {}, "segments": {}, "events": {}, "manifests": {}, "generations": {}}
    channel_seals = {item["path"]: item["sha256"] for item in inventory["seals"]}
    require(len(channel_seals) == len(inventory["segments"]), "Segment seal inventory is incomplete")
    profile_dirs = run_dir / "journals"
    require({item.name for item in profile_dirs.iterdir()} == set(plan["profiles"]), "Unexpected journal profiles")
    for profile, entry in plan["profiles"].items():
        require({item.name for item in (profile_dirs / profile).iterdir()} == set(entry["channels"]),
                "Unexpected journal channels")
    sinks = {(item["profile"], item["channel"]): item["sinkInstanceId"] for item in plan["sinks"]}
    state = {}
    for item in inventory["segments"]:
        path, digest = item["path"], item["sha256"]
        _, profile, channel, filename = path.split("/")
        number = int(filename[8:12])
        key = (profile, channel)
        prior = state.get(key)
        require(number == (prior["number"] + 1 if prior else 1), "Nonconsecutive journal segments")
        raw = immutable_read(run_dir / path, digest)
        seal_path = path.removesuffix(".jsonl") + ".seal"
        require(seal_path in channel_seals, "Missing journal seal")
        seal_raw = immutable_read(run_dir / seal_path, channel_seals[seal_path])
        seal = parse_canonical(seal_raw)
        events = read_lines(raw)
        lifecycle = seal["lifecycleId"]
        require(set(seal) - {"handoffFrom"} == {"v", "segmentSha256", "lifecycleId", "firstSeq", "lastSeq"}
                and type(seal["v"]) is int and seal["v"] == 1
                and seal["segmentSha256"] == digest and seal["firstSeq"] == events[0]["seq"]
                and seal["lastSeq"] == events[-1]["seq"], "Journal seal does not match segment")
        continuing = prior and prior["lifecycleId"] == lifecycle
        expected_handoff = {field: prior[field] for field in ("lifecycleId", "lastSeq", "segmentSha256")} if prior and not continuing else None
        require(seal.get("handoffFrom") == expected_handoff, "Invalid journal lifecycle handoff")
        if not continuing:
            require(events[0]["kind"] == "sink-lifecycle" and events[0]["envelope"] == {
                "event": "handoff" if prior else "start",
            }, "Journal lifecycle has no start")
        expected_seq = prior["lastSeq"] + 1 if continuing else 1
        last_arrival = prior["arrival"] if continuing else -1
        for seq, event in enumerate(events, expected_seq):
            require(set(event) == EVENT_FIELDS and type(event["v"]) is int and event["v"] == 1
                    and type(event["seq"]) is int and event["seq"] == seq
                    and event["sinkInstanceId"] == sinks[key] and event["writerLifecycleId"] == lifecycle,
                    "Invalid journal event identity")
            stamp = event["tArrivalNs"]
            require(type(stamp) is int and stamp >= last_arrival, "Invalid journal timestamp")
            last_arrival = stamp
            payload = base64.b64decode(event["rawB64"], validate=True)
            require(base64.b64encode(payload).decode("ascii") == event["rawB64"] and sha256(payload) == event["rawSha256"],
                    "Journal payload hash mismatch")
            evidence["events"][(profile, channel, number, seq)] = event
        state[key] = {**seal, "number": number, "arrival": last_arrival}
        evidence["segments"][digest] = raw
        evidence["seals"][path] = (channel_seals[seal_path], seal)
    require(state.keys() == sinks.keys(), "Missing journal channels")
    expected_manifests = {f"manifests/{phase}-{profile}.json" for profile in plan["profiles"] for phase in ("pre", "post")}
    require({item["path"] for item in inventory["manifests"]} == expected_manifests, "Invalid manifest inventory")
    post_generations = {}
    for item in inventory["manifests"]:
        path = item["path"]
        manifest = parse_canonical(immutable_read(run_dir / path, item["sha256"]))
        phase, profile = Path(path).stem.split("-")
        require((manifest["phase"], manifest["profile"], manifest["runId"]) == (phase, profile, plan["runId"]),
                "Manifest identity mismatch")
        require(manifest["artifactDigest"] == artifact_digest(manifest["files"])
                and manifest["environmentDigest"] == sha256(canonical(manifest["environment"]))
                and manifest["profileDigest"] == sha256(canonical({key: manifest[key] for key in PROFILE_FIELDS})),
                "Manifest digest mismatch")
        require(manifest["artifactDigest"] == plan["build"]["artifactDigest"]
                and manifest["grants"] == plan["profiles"][profile]["grants"],
                "Manifest does not match the sealed build or profile grants")
        if phase == "pre":
            evidence["manifests"][profile] = manifest
            evidence["generations"][profile] = manifest["stateGenerations"]
        else:
            post_generations[profile] = manifest["stateGenerations"]
    require(evidence["generations"] == post_generations, "Resource generations differ between profile manifests")
    return evidence


def validate_pair(pair, row, plan, inventory, evidence, actions):
    validate(pair)
    name = row["criterion"]
    short = sha256(plan["runId"].encode())[:12]
    require(pair["criterion"] == name and pair["revision"] == row["revision"]
            and pair["windowSeconds"] == row["windowSeconds"] and pair["pairId"] == f"pair-{short}-{name}"
            and pair["mode"] == "local_fixture" and pair["comparison"] == row["comparison"]
            and pair["artifact"] == "sha256:" + plan["build"]["artifactDigest"]
            and pair["plan"] == "sha256:" + inventory["planSha256"]
            and pair["limitations"] == row["limitations"], "Pair does not match its evaluation")
    attempts = {item["attemptId"]: item for item in plan["attempts"]}
    for side, role in (("baseline", "baselineProfile"), ("clientOnly", "clientOnlyProfile")):
        profile = row[role]
        manifest = evidence["manifests"][profile]
        record = pair[side]
        side_result = row["sides"][side]
        attempt = attempts[side_result["attemptId"]]
        code = side_result["primaryReason"]
        require(pair["environment"] == "sha256:" + manifest["environmentDigest"]
                and record["profileDigest"] == "sha256:" + manifest["profileDigest"]
                and attempt["profile"] == profile and name in attempt["criteria"]
                and attempt["correlationId"] == record["correlationId"]
                and record["reason"] == f"{code}: {REASONS[code]['description']}"
                and record["outcome"] == side_result["outcome"]
                and record["observerHealthy"] == side_result["observerHealthy"]
                and record["evidenceIds"] == side_result["evidenceIds"], "Pair side does not match its observation")
        pattern = re.compile(rf"ev-{short}-{re.escape(name)}-{profile}-([a-z-]+)-([0-9]{{4}})-([0-9]+)")
        for identifier in record["evidenceIds"]:
            match = pattern.fullmatch(identifier)
            require(match and (profile, match[1], int(match[2]), int(match[3])) in evidence["events"],
                    "Pair cites an unknown journal event")
    relevant = {item["attemptId"] for item in attempts.values() if name in item["criteria"]}
    earliest = next((item["utc"] for item in actions if item["attemptId"] in relevant), None)
    require(pair["startedUtc"] == earliest, "Pair timestamp does not match the attempt")


def collect(run_dir, invocation):
    """Prepare a transaction's immutable evidence bytes or raise PublicationRefused."""
    run_dir = Path(run_dir)
    try:
        require(type(invocation.exit_code) is int and invocation.exit_code in (0, 2), "Standalone evaluator returned no result")
        digest = compute_input_digest(run_dir)
        inventory = input_inventory(run_dir)
        require(digest == sha256(canonical(inventory)), "Evidence changed while computing input digest")
        plan = parse_canonical(immutable_read(run_dir / "plan.json", inventory["planSha256"]))
        require(plan["runId"] == run_dir.name, "Run identity mismatch")
        oracle_dir = run_dir / "oracle"
        require(not oracle_dir.is_symlink() and not oracle_dir.is_junction(), "Linked evaluator directory")
        result_path = oracle_dir / "oracle-result.json"
        require(result_path.is_file() and not result_path.is_symlink(), "Standalone evaluator result is missing")
        result = parse_canonical(result_path.read_bytes())
        require(result.keys() == VERDICT_FIELDS and type(result["v"]) is int and result["v"] == 1
                and re.fullmatch(r"1\.[0-9]+\.[0-9]+", result["oracleVersion"]), "Invalid evaluator result version")
        require(type(result["exitCode"]) is int and result["exitCode"] == invocation.exit_code
                and ((result["exitCode"] == 0 and result["quarantine"] is None)
                     or (result["exitCode"] == 2 and result["quarantine"]["reasons"])),
                "Evaluator exit code mismatch")
        require(result["inputDigest"] == digest and plan["specDigests"] == result["specDigests"] == spec_digests()
                and result["runId"] == plan["runId"], "Evaluator result does not match sealed input")
        evidence = inspect_inputs(run_dir, plan, inventory)
        actions = read_lines(immutable_read(run_dir / "actions.jsonl", inventory["actionsSha256"]))
        pairs, used, seen = {}, set(), {}
        planned = {row["criterion"]: row for row in plan["criteria"]}
        for row in result["criteria"]:
            name = row["criterion"]
            binding = BINDINGS[name]
            require(row.keys() == RESULT_ROW_FIELDS and name not in seen
                    and row["revision"] == binding["revision"] and row["windowSeconds"] == binding["windowSeconds"]
                    and (row["baselineProfile"], row["clientOnlyProfile"]) == tuple(binding["sides"][k] for k in ("baseline", "clientOnly"))
                    and (name in planned or name == "R-05b" and plan["wave"] == 2 and row["status"] == "NOT_EVALUATED"),
                    "Evaluator criterion disagrees with plan")
            require(row["status"] in {"EVALUATED", "QUARANTINED", "NOT_EVALUATED"}, "Invalid evaluation status")
            seen[name] = row
            if row["pairFile"] is None:
                require(row["pairSha256"] is None and row["pairOmittedReason"] in {
                    "V1_UNREPRESENTABLE", "QUARANTINED", "NOT_OBSERVED", "NOT_APPLICABLE",
                }, "Invalid omitted pair metadata")
                continue
            require(row["status"] == "EVALUATED" and row["pairOmittedReason"] is None
                    and row["pairFile"] == f"oracle/pair-{name}.json", "Unexpected pair path")
            raw = immutable_read(run_dir / row["pairFile"], row["pairSha256"])
            pair = parse_canonical(raw)
            validate_pair(pair, row, plan, inventory, evidence, actions)
            relevant = set(pair["baseline"]["evidenceIds"]) | set(pair["clientOnly"]["evidenceIds"])
            require(used.isdisjoint(relevant), "Pair evidence IDs must be disjoint")
            used.update(relevant)
            pairs[name] = (row["pairSha256"], raw)
        require(planned.keys() <= seen.keys(), "An evaluator criterion is missing")
        verify_summary(result, planned, seen)
        require({path.name for path in oracle_dir.iterdir()} == {"oracle-result.json", *(f"pair-{key}.json" for key in pairs)},
                "Unexpected evaluator output")
        require(compute_input_digest(run_dir) == digest, "Inputs changed after evaluation")
        ledger = build_ledger(plan, inventory, digest, pairs, evidence)
        return plan, result, ledger, pairs, evidence["segments"]
    except PublicationRefused:
        raise
    except Exception as exc:
        raise PublicationRefused("Invalid evidence or standalone evaluator output") from exc


def publish(store, run_id, lease, run_dir, *, test_evaluator=None):
    before = compute_input_digest(run_dir)
    invocation = invoke(run_dir, test_evaluator=test_evaluator)
    plan, oracle, ledger, pairs, segments = collect(run_dir, invocation)
    require(before == ledger["inputDigest"], "Inputs changed during standalone evaluation")
    actions = read_lines(immutable_read(Path(run_dir) / "actions.jsonl", ledger["actionsSha256"]))
    require(actions[-1]["action"] == "run-end", "Run did not seal a final action")
    observed = actions[-1]["utc"]
    view = build_view(oracle, plan, observed)
    store.publish(run_id, lease, view, plan, oracle, ledger, pairs, segments)
    return view

"""Ledger links oracle outputs to the sealed evidence stored with the publication."""


def build_ledger(plan, inventory, digest, pairs, evidence):
    return {
        "schemaVersion": "ledger-v0", "runId": plan["runId"], "inputDigest": digest,
        "planSha256": inventory["planSha256"], "clockSha256": inventory["clockSha256"],
        "actionsSha256": inventory["actionsSha256"], "manifests": inventory["manifests"],
        "segments": [{**item, "sealSha256": evidence["seals"][item["path"]][0]} for item in inventory["segments"]],
        "pairDigests": {criterion: pair[0] for criterion, pair in sorted(pairs.items())},
        "resourceGenerations": evidence["generations"],
        "diagnosticProfiles": [profile for profile in ("C", "D") if profile in plan["profiles"]],
    }

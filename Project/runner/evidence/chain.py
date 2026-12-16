"""Append-only history hash chain, scoped to a buyer check."""
from uuid import uuid4

from ..execution.canonical import canonical, parse_canonical, sha256, utc_now

GENESIS = "0" * 64


def append_entry(db, check_id, event_type, actor_id, subject_id, payload):
    prior = db.execute(
        "SELECT sequence, entry_hash FROM history_entries WHERE check_id=? ORDER BY sequence DESC LIMIT 1", (check_id,),
    ).fetchone()
    entry = {
        "sequence": prior["sequence"] + 1 if prior else 1, "eventId": uuid4().hex,
        "eventType": event_type, "occurredUtc": utc_now(), "actorId": actor_id, "subjectId": subject_id,
        "payloadDigest": sha256(canonical(payload)), "previousHash": prior["entry_hash"] if prior else GENESIS,
    }
    entry["entryHash"] = sha256(canonical(entry))
    db.execute("INSERT INTO history_entries VALUES (?, ?, ?, ?, ?)",
               (check_id, entry["sequence"], entry["entryHash"], canonical(entry), canonical(payload)))
    return entry


def history(db, check_id):
    return [
        {"entry": parse_canonical(row["entry"]), "payload": parse_canonical(row["payload"])}
        for row in db.execute("SELECT entry, payload FROM history_entries WHERE check_id=? ORDER BY sequence", (check_id,))
    ]


def verify_chain(records):
    previous = GENESIS
    try:
        for sequence, record in enumerate(records, 1):
            entry = dict(record["entry"])
            digest = entry.pop("entryHash")
            if (
                type(entry["sequence"]) is not int or entry["sequence"] != sequence
                or entry["previousHash"] != previous or entry["payloadDigest"] != sha256(canonical(record["payload"]))
                or sha256(canonical(entry)) != digest
            ):
                return False
            previous = digest
    except (KeyError, TypeError, ValueError):
        return False
    return True

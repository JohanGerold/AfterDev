"""SQLite job state, scoped capabilities, lease fencing and atomic publication."""
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from pathlib import Path

from ..evidence.chain import append_entry, history
from ..evidence.verdict_applier import VERDICT, build_view
from ..execution.canonical import canonical, parse_canonical, sha256, utc_now
from ..execution.orchestrator import PROGRESS_STEPS

SCHEMA = """
CREATE TABLE IF NOT EXISTS checks (
    id TEXT PRIMARY KEY, buyer_token TEXT NOT NULL UNIQUE, created TEXT NOT NULL, generation INTEGER NOT NULL,
    business_name TEXT
);
CREATE TABLE IF NOT EXISTS handovers (
    id TEXT PRIMARY KEY, check_id TEXT NOT NULL UNIQUE REFERENCES checks(id),
    capability TEXT UNIQUE, expires INTEGER NOT NULL, developer_token TEXT NOT NULL UNIQUE,
    submission BLOB
);
CREATE TABLE IF NOT EXISTS sources (id TEXT PRIMARY KEY, body BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS runs (
    id TEXT PRIMARY KEY, check_id TEXT NOT NULL REFERENCES checks(id), parent TEXT REFERENCES runs(id),
    idempotency TEXT, created TEXT NOT NULL, updated TEXT NOT NULL, state TEXT NOT NULL, generation INTEGER NOT NULL,
    source BLOB NOT NULL, parameters BLOB NOT NULL, lease TEXT, lease_until INTEGER, cancel INTEGER NOT NULL DEFAULT 0,
    UNIQUE(check_id,idempotency)
);
CREATE TABLE IF NOT EXISTS run_events (
    id INTEGER PRIMARY KEY, run_id TEXT NOT NULL REFERENCES runs(id), stage TEXT NOT NULL,
    state TEXT NOT NULL, created TEXT NOT NULL, step TEXT
);
CREATE TABLE IF NOT EXISTS published_results (
    run_id TEXT PRIMARY KEY REFERENCES runs(id), view BLOB NOT NULL, plan BLOB NOT NULL,
    oracle BLOB NOT NULL, ledger BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS pairs (
    run_id TEXT NOT NULL REFERENCES published_results(run_id), criterion TEXT NOT NULL,
    digest TEXT NOT NULL, raw BLOB NOT NULL, PRIMARY KEY(run_id,criterion)
);
CREATE TABLE IF NOT EXISTS segments (
    run_id TEXT NOT NULL REFERENCES published_results(run_id), digest TEXT NOT NULL, raw BLOB NOT NULL,
    PRIMARY KEY(run_id,digest)
);
CREATE TABLE IF NOT EXISTS decisions (
    id TEXT PRIMARY KEY, check_id TEXT NOT NULL REFERENCES checks(id), body BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS disputes (
    id TEXT PRIMARY KEY, check_id TEXT NOT NULL REFERENCES checks(id), run_id TEXT NOT NULL REFERENCES runs(id), body BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS r04_reviews (
    id TEXT PRIMARY KEY, check_id TEXT NOT NULL REFERENCES checks(id), run_id TEXT NOT NULL REFERENCES runs(id), body BLOB NOT NULL
);
CREATE TABLE IF NOT EXISTS history_entries (
    check_id TEXT NOT NULL REFERENCES checks(id), sequence INTEGER NOT NULL, entry_hash TEXT NOT NULL,
    entry BLOB NOT NULL, payload BLOB NOT NULL, PRIMARY KEY(check_id,sequence)
);
CREATE TABLE IF NOT EXISTS resource_generations (
    check_id TEXT NOT NULL REFERENCES checks(id), generation INTEGER NOT NULL, created TEXT NOT NULL,
    PRIMARY KEY(check_id,generation)
);
CREATE INDEX IF NOT EXISTS events_run_id ON run_events(run_id,id);
CREATE INDEX IF NOT EXISTS runs_state ON runs(state,created);
"""
STAGES = {"QUEUED": "pending", "RUNNING": "running", "COMPLETED": "done", "ABORTED": "could_not_finish", "ERRORED": "could_not_finish"}
TERMINAL = frozenset({"COMPLETED", "ABORTED", "ERRORED"})
PROGRESS_STATES = frozenset(VERDICT["progressStates"])


class Conflict(RuntimeError):
    pass


def identity(prefix):
    return f"{prefix}-{secrets.token_hex(16)}"


def token_digest(value):
    return sha256(value.encode("utf-8"))


def as_doc(raw):
    return parse_canonical(raw) if raw is not None else None


class Store:
    def __init__(self, path, registry):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=10, isolation_level=None)) as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)
        with self.connection(write=True) as db:
            if "business_name" not in {row["name"] for row in db.execute("PRAGMA table_info(checks)")}:
                db.execute("ALTER TABLE checks ADD COLUMN business_name TEXT")
            if "step" not in {row["name"] for row in db.execute("PRAGMA table_info(run_events)")}:
                db.execute("ALTER TABLE run_events ADD COLUMN step TEXT")
            db.execute("DELETE FROM sources")
            db.executemany("INSERT INTO sources VALUES (?, ?)",
                           [(source.handle, canonical(source.public())) for source in registry.sources.values()])

    @contextmanager
    def connection(self, write=False):
        db = sqlite3.connect(self.path, timeout=10, isolation_level=None)
        db.row_factory = sqlite3.Row
        try:
            db.execute("PRAGMA foreign_keys=ON")
            db.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            yield db
            db.commit()
        except BaseException:
            db.rollback()
            raise
        finally:
            db.close()

    def create_check(self, *, business_name=None):
        check, handover = identity("check"), identity("handover")
        buyer, developer, capability = (secrets.token_urlsafe(32) for _ in range(3))
        expires = int(time.time()) + 3600
        with self.connection(write=True) as db:
            db.execute("INSERT INTO checks (id,buyer_token,created,generation,business_name) VALUES (?, ?, ?, 1, ?)",
                       (check, token_digest(buyer), utc_now(), business_name))
            db.execute("INSERT INTO resource_generations VALUES (?, 1, ?)", (check, utc_now()))
            db.execute("INSERT INTO handovers VALUES (?, ?, ?, ?, ?, NULL)",
                       (handover, check, token_digest(capability), expires, token_digest(developer)))
            append_entry(db, check, "check-created", "buyer", check, {"handoverId": handover})
        return {"id": check, "checkId": check, "handoverId": handover, "buyerToken": buyer, "developerToken": developer,
                "handoverCapability": capability, "handoverFragment": capability, "expiresAtEpoch": expires,
                "businessName": business_name}

    def exchange(self, capability):
        with self.connection(write=True) as db:
            row = db.execute("SELECT * FROM handovers WHERE capability=? AND expires>?",
                             (token_digest(capability), int(time.time()))).fetchone()
            if row is None:
                return None
            # A rotated token invalidates any prior developer session.
            token = secrets.token_urlsafe(32)
            db.execute("UPDATE handovers SET capability=NULL,developer_token=? WHERE id=?", (token_digest(token), row["id"]))
            append_entry(db, row["check_id"], "handover-exchanged", "developer", row["id"], {})
            return {"id": row["id"], "handoverId": row["id"], "checkId": row["check_id"], "developerToken": token}

    def principal(self, token):
        digest = token_digest(token)
        with self.connection() as db:
            check = db.execute("SELECT id FROM checks WHERE buyer_token=?", (digest,)).fetchone()
            if check:
                return check["id"], "buyer"
            handover = db.execute("SELECT check_id FROM handovers WHERE developer_token=?", (digest,)).fetchone()
            return (handover["check_id"], "developer") if handover else None

    def home(self, check_id):
        with self.connection() as db:
            row = db.execute("SELECT id,created,generation,business_name FROM checks WHERE id=?", (check_id,)).fetchone()
            handover = db.execute("SELECT id,submission FROM handovers WHERE check_id=?", (check_id,)).fetchone()
            runs = db.execute("SELECT id,state FROM runs WHERE check_id=? ORDER BY rowid DESC", (check_id,))
            return {"id": row["id"], "createdUtc": row["created"], "generation": row["generation"],
                    "businessName": row["business_name"],
                    "handoverId": handover["id"], "handoverSubmitted": handover["submission"] is not None,
                    "runs": [{"id": item["id"], "state": item["state"]} for item in runs]}

    def handover(self, handover_id):
        with self.connection() as db:
            row = db.execute("SELECT id,check_id,submission FROM handovers WHERE id=?", (handover_id,)).fetchone()
            return (row["check_id"], as_doc(row["submission"])) if row else None

    def _new_generation(self, db, check_id):
        row = db.execute("UPDATE checks SET generation=generation+1 WHERE id=? RETURNING generation", (check_id,)).fetchone()
        db.execute("INSERT INTO resource_generations VALUES (?, ?, ?)", (check_id, row["generation"], utc_now()))
        return row["generation"]

    def submit(self, check_id, handover_id, source):
        raw = canonical(source)
        with self.connection(write=True) as db:
            old = db.execute("SELECT submission FROM handovers WHERE id=? AND check_id=?", (handover_id, check_id)).fetchone()
            if old["submission"] != raw:
                self._new_generation(db, check_id)
                db.execute("UPDATE handovers SET submission=? WHERE id=?", (raw, handover_id))
                append_entry(db, check_id, "handover-submitted", "developer", handover_id, source)

    def _event(self, db, run_id, state, *, step=None, stage=None):
        db.execute("INSERT INTO run_events (run_id,stage,state,created,step) VALUES (?, ?, ?, ?, ?)",
                   (run_id, STAGES[state] if stage is None else stage, state, utc_now(), step))

    def _step_states(self, db, run_id):
        steps = dict.fromkeys(PROGRESS_STEPS, "pending")
        steps.update(db.execute("SELECT step,stage FROM run_events WHERE run_id=? AND step IS NOT NULL ORDER BY id",
                                (run_id,)))
        return steps

    def record_step(self, run_id, lease, step, state):
        if step not in PROGRESS_STEPS or state not in PROGRESS_STATES:
            raise ValueError("Unknown progress step or state")
        with self.connection(write=True) as db:
            active = db.execute("""SELECT 1 FROM runs WHERE id=? AND lease=? AND lease_until>?
                                   AND state='RUNNING' AND cancel=0""", (run_id, lease, int(time.time()))).fetchone()
            if active is None:
                return False
            if self._step_states(db, run_id)[step] != state:
                self._event(db, run_id, "RUNNING", step=step, stage=state)
                db.execute("UPDATE runs SET updated=? WHERE id=?", (utc_now(), run_id))
            return True

    def queue(self, check_id, parameters, idempotency=None, parent=None):
        with self.connection(write=True) as db:
            if idempotency:
                prior = db.execute("SELECT id,parent,parameters FROM runs WHERE check_id=? AND idempotency=?",
                                   (check_id, idempotency)).fetchone()
                if prior:
                    if prior["parent"] != parent or parameters is not None and prior["parameters"] != canonical(parameters):
                        raise Conflict("Idempotency key is bound to a different request")
                    return prior["id"]
            handover = db.execute("SELECT submission FROM handovers WHERE check_id=?", (check_id,)).fetchone()
            if not handover["submission"]:
                raise Conflict("Developer handover is required")
            if parent:
                source_run = db.execute("SELECT state,parameters FROM runs WHERE id=? AND check_id=?", (parent, check_id)).fetchone()
                if not source_run or source_run["state"] not in TERMINAL:
                    raise Conflict("Retest requires a finished run")
                parameters = as_doc(source_run["parameters"]) if parameters is None else parameters
            generation = self._new_generation(db, check_id) if parent else db.execute(
                "SELECT generation FROM checks WHERE id=?", (check_id,)).fetchone()["generation"]
            run_id, utc = identity("run"), utc_now()
            db.execute("""INSERT INTO runs (id,check_id,parent,idempotency,created,updated,state,generation,source,parameters)
                          VALUES (?, ?, ?, ?, ?, ?, 'QUEUED', ?, ?, ?)""",
                       (run_id, check_id, parent, idempotency, utc, utc, generation, handover["submission"], canonical(parameters)))
            self._event(db, run_id, "QUEUED")
            for step in PROGRESS_STEPS:
                self._event(db, run_id, "QUEUED", step=step, stage="pending")
            append_entry(db, check_id, "run-queued", "buyer", run_id, {"parentRunId": parent, "generation": generation})
            return run_id

    def _finish(self, db, run, state):
        steps = self._step_states(db, run["id"])
        if state == "COMPLETED":
            if steps["evaluate"] == "running":
                self._event(db, run["id"], state, step="evaluate", stage="done")
        else:
            for step, stage in steps.items():
                if stage == "running":
                    self._event(db, run["id"], state, step=step, stage="could_not_finish")
        db.execute("UPDATE runs SET state=?,updated=?,lease=NULL,lease_until=NULL WHERE id=?", (state, utc_now(), run["id"]))
        self._event(db, run["id"], state)
        append_entry(db, run["check_id"], "run-" + state.lower(), "runner", run["id"], {})

    def claim(self, ttl=15):
        now = int(time.time())
        with self.connection(write=True) as db:
            expired = db.execute("SELECT * FROM runs WHERE state='RUNNING' AND lease_until<=?", (now,)).fetchall()
            for run in expired:
                if run["cancel"]:
                    self._finish(db, run, "ABORTED")
                else:
                    db.execute("UPDATE runs SET state='QUEUED',updated=?,lease=NULL,lease_until=NULL WHERE id=?",
                               (utc_now(), run["id"]))
                    self._event(db, run["id"], "QUEUED")
                    for step, stage in self._step_states(db, run["id"]).items():
                        if stage != "pending":
                            self._event(db, run["id"], "QUEUED", step=step, stage="pending")
                    append_entry(db, run["check_id"], "run-recovered", "runner", run["id"], {})
            run = db.execute("SELECT * FROM runs WHERE state='QUEUED' ORDER BY rowid LIMIT 1").fetchone()
            if run is None:
                return None
            lease = secrets.token_hex(16)
            db.execute("UPDATE runs SET state='RUNNING',updated=?,lease=?,lease_until=? WHERE id=?",
                       (utc_now(), lease, now + ttl, run["id"]))
            self._event(db, run["id"], "RUNNING")
            return {**dict(run), "lease": lease, "source": as_doc(run["source"]), "parameters": as_doc(run["parameters"])}

    def renew(self, run_id, lease, ttl=15):
        now = int(time.time())
        with self.connection(write=True) as db:
            result = db.execute("""UPDATE runs SET lease_until=? WHERE id=? AND lease=? AND lease_until>?
                                   AND state='RUNNING' AND cancel=0""", (now + ttl, run_id, lease, now))
            return result.rowcount == 1

    def run(self, run_id):
        with self.connection() as db:
            row = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
            if row:
                steps = self._step_states(db, run_id)
                return {"id": row["id"], "runId": row["id"], "checkId": row["check_id"], "parentRunId": row["parent"],
                        "state": row["state"], "progress": STAGES[row["state"]], "createdUtc": row["created"],
                        "updatedUtc": row["updated"], "cancelRequested": bool(row["cancel"]),
                        "steps": [{"step": step, "state": state} for step, state in steps.items()]}

    def events(self, run_id, cursor):
        with self.connection() as db:
            return [{"id": row["id"], "step": row["step"], "state": row["stage"], "occurredUtc": row["created"]}
                    for row in db.execute("SELECT * FROM run_events WHERE run_id=? AND id>? ORDER BY id", (run_id, cursor))]

    def cancel(self, run_id):
        with self.connection(write=True) as db:
            row = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
            if row["state"] == "QUEUED":
                self._finish(db, row, "ABORTED")
            elif row["state"] == "RUNNING" and not row["cancel"]:
                db.execute("UPDATE runs SET cancel=1 WHERE id=?", (run_id,))
                append_entry(db, row["check_id"], "run-cancel-requested", "buyer", run_id, {})

    def fail(self, run_id, lease, cancelled=False):
        with self.connection(write=True) as db:
            row = db.execute("SELECT * FROM runs WHERE id=? AND lease=? AND state='RUNNING'", (run_id, lease)).fetchone()
            if row:
                self._finish(db, row, "ABORTED" if row["cancel"] or cancelled else "ERRORED")

    def publish(self, run_id, lease, view, plan, oracle, ledger, pairs, segments):
        with self.connection(write=True) as db:
            row = db.execute("""SELECT runs.*, checks.generation AS current_generation FROM runs
                JOIN checks ON checks.id=runs.check_id WHERE runs.id=? AND lease=? AND lease_until>?
                AND state='RUNNING' AND cancel=0""", (run_id, lease, int(time.time()))).fetchone()
            if row is None or row["generation"] != row["current_generation"] or plan["runId"] != run_id:
                raise Conflict("Publication lease or resource generation changed")
            if any(set(grants.values()) != {row["generation"]} for grants in ledger["resourceGenerations"].values()):
                raise Conflict("Evidence resource generations do not match the run")
            db.execute("INSERT INTO published_results VALUES (?, ?, ?, ?, ?)",
                       (run_id, canonical(view), canonical(plan), canonical(oracle), canonical(ledger)))
            db.executemany("INSERT INTO pairs VALUES (?, ?, ?, ?)", [(run_id, name, *pair) for name, pair in pairs.items()])
            db.executemany("INSERT INTO segments VALUES (?, ?, ?)", [(run_id, key, raw) for key, raw in segments.items()])
            append_entry(db, row["check_id"], "result-published", "oracle", run_id,
                         {"inputDigest": ledger["inputDigest"], "ledgerDigest": sha256(canonical(ledger))})
            self._finish(db, row, "COMPLETED")

    def result(self, run_id):
        with self.connection() as db:
            row = db.execute("""SELECT p.*, runs.generation, runs.check_id, checks.generation AS current_generation
                FROM published_results p JOIN runs ON runs.id=p.run_id JOIN checks ON checks.id=runs.check_id
                WHERE p.run_id=?""", (run_id,)).fetchone()
            if not row:
                return None
            issues = [as_doc(issue["body"])["criterion"] for issue in db.execute("SELECT body FROM disputes WHERE run_id=?", (run_id,))]
            review = db.execute("SELECT body FROM r04_reviews WHERE run_id=? ORDER BY rowid DESC LIMIT 1", (run_id,)).fetchone()
            latest = db.execute("""SELECT p.plan FROM published_results p JOIN runs ON runs.id=p.run_id
                                   WHERE runs.check_id=? ORDER BY p.rowid DESC LIMIT 1""", (row["check_id"],)).fetchone()
            view = as_doc(row["view"])
            plan = as_doc(row["plan"])
            build_changed = plan["build"]["artifactDigest"] != as_doc(latest["plan"])["build"]["artifactDigest"]
            return build_view(as_doc(row["oracle"]), plan, view["observedUtc"],
                              human=as_doc(review["body"]) if review else None, disputes=issues,
                              stale=build_changed or row["generation"] != row["current_generation"])

    def evidence(self, run_id, kind, key=None):
        query = {
            "ledger": "SELECT ledger FROM published_results WHERE run_id=?",
            "pair": "SELECT raw FROM pairs WHERE run_id=? AND criterion=?",
            "segment": "SELECT raw FROM segments WHERE run_id=? AND digest=?",
        }[kind]
        with self.connection() as db:
            row = db.execute(query, (run_id,) if key is None else (run_id, key)).fetchone()
            return row[0] if row else None

    def history(self, check_id):
        with self.connection() as db:
            return history(db, check_id)

    def record_human(self, check_id, kind, body):
        record_id = identity(kind)
        record = {"id": record_id, "recordedUtc": utc_now(), **body}
        table = {"decision": "decisions", "dispute": "disputes", "r04": "r04_reviews"}[kind]
        with self.connection(write=True) as db:
            if kind == "decision":
                db.execute("INSERT INTO decisions VALUES (?, ?, ?)", (record_id, check_id, canonical(record)))
            else:
                db.execute(f"INSERT INTO {table} VALUES (?, ?, ?, ?)", (record_id, check_id, record["runId"], canonical(record)))
            append_entry(db, check_id, kind + "-recorded", "buyer", record_id, record)
        return record

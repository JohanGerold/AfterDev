"""SQLite job state, scoped capabilities, lease fencing and atomic publication."""
import secrets
import sqlite3
import time
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from ...planner import invalidation, reconciliation, shadow
from ...planner.dependencies import RESOURCES, affected_criteria
from ...planner.generations import ResourceState, generation_numbers, initial_generations
from ..evidence.chain import append_entry, history
from ..evidence.verdict_applier import VERDICT, build_view
from ..execution.canonical import canonical, parse_canonical, sha256, utc_now
from ..execution.manifests import RESOURCES as MANIFEST_RESOURCES
from ..execution.orchestrator import PROGRESS_STEPS


def freshness_inputs(plan, view):
    """Age the published evidence using the freshness limit frozen in its plan."""
    limit = plan.get("parameters", {}).get("freshnessLimitSeconds")
    if limit is None:
        return {}
    observed = datetime.fromisoformat(view["observedUtc"])
    return {"freshness_limit_seconds": limit, "age_seconds": (datetime.now(UTC) - observed).total_seconds()}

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
CREATE TABLE IF NOT EXISTS resource_states (
    check_id TEXT NOT NULL REFERENCES checks(id), resource TEXT NOT NULL,
    connected INTEGER NOT NULL CHECK(connected IN (0,1)), generation INTEGER NOT NULL CHECK(generation >= 1),
    updated TEXT NOT NULL, authoritative_connected INTEGER NOT NULL CHECK(authoritative_connected IN (0,1)),
    authoritative_generation INTEGER NOT NULL CHECK(authoritative_generation >= generation),
    PRIMARY KEY(check_id,resource)
);
CREATE TABLE IF NOT EXISTS run_assumptions (
    run_id TEXT PRIMARY KEY REFERENCES runs(id), resources BLOB NOT NULL, plan_digest TEXT, artifact_digest TEXT,
    runtime_digest TEXT, prior_run_id TEXT REFERENCES published_results(run_id), prediction BLOB
);
CREATE TABLE IF NOT EXISTS shadow_comparisons (
    run_id TEXT PRIMARY KEY REFERENCES published_results(run_id), check_id TEXT NOT NULL REFERENCES checks(id),
    trace BLOB NOT NULL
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


def observed_outcomes(oracle):
    return {row["criterion"]: {side: value["outcome"] for side, value in row["sides"].items()}
            for row in oracle["criteria"] + oracle["composites"] if row["status"] == "EVALUATED" and row.get("sides")}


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
            db.executemany("""INSERT OR IGNORE INTO resource_states
                SELECT id, ?, 1, 1, ?, 1, 1 FROM checks""", [(name, utc_now()) for name in RESOURCES])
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
            db.executemany("INSERT INTO resource_states VALUES (?, ?, 1, 1, ?, 1, 1)",
                           [(check, name, utc_now()) for name in RESOURCES])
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

    def _resources(self, db, check_id):
        rows = db.execute("SELECT * FROM resource_states WHERE check_id=?", (check_id,)).fetchall()
        if not rows:
            raise ValueError("Unknown check")
        observed = {row["resource"]: ResourceState(bool(row["connected"]), row["generation"]) for row in rows}
        authoritative = {row["resource"]: ResourceState(bool(row["authoritative_connected"]), row["authoritative_generation"])
                         for row in rows}
        return observed, authoritative

    def resource_states(self, check_id):
        with self.connection() as db:
            observed, authoritative = self._resources(db, check_id)
            return {"resources": {name: state.document() for name, state in observed.items()},
                    "authoritativeDrift": observed != authoritative}

    def _record_invalidations(self, db, check_id, changes, *, reconciled):
        for change in changes:
            db.execute("""UPDATE resource_states SET connected=?,generation=?,updated=?
                WHERE check_id=? AND resource=?""",
                       (change.after.connected, change.after.generation, utc_now(), check_id, change.resource))
            payload = change.document()
            if not reconciled:
                append_entry(db, check_id, "resource-changed", "buyer", change.resource, payload)
            payload["invalidatedCriteria"] = sorted(affected_criteria({change.resource}, False))
            append_entry(db, check_id, "reconciliation-invalidation" if reconciled else "invalidation-recorded",
                         "runner", change.resource, payload)

    def _reconcile(self, db, check_id):
        observed, authoritative = self._resources(db, check_id)
        changes = reconciliation.reconcile(observed, authoritative)
        self._record_invalidations(db, check_id, changes, reconciled=True)
        return authoritative, changes

    def reconcile(self, check_id):
        with self.connection(write=True) as db:
            states, changes = self._reconcile(db, check_id)
            return {"changes": [change.document() for change in changes],
                    "resources": {name: state.document() for name, state in states.items()}, "authoritativeDrift": False}

    def set_resource_state(self, check_id, resource, connected, *, notify=True):
        if resource not in RESOURCES or type(notify) is not bool:
            raise ValueError("Invalid resource update")
        with self.connection(write=True) as db:
            if notify:
                states, _ = self._reconcile(db, check_id)
            else:
                _, states = self._resources(db, check_id)
            before = states[resource]
            after = before.transition(connected)
            if before != after:
                db.execute("""UPDATE resource_states SET authoritative_connected=?,authoritative_generation=?
                    WHERE check_id=? AND resource=?""", (after.connected, after.generation, check_id, resource))
                if notify:
                    self._record_invalidations(db, check_id, [reconciliation.ResourceChange(resource, before, after)],
                                               reconciled=False)
            return after.document()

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
            states, _ = self._reconcile(db, run["check_id"])
            snapshot = {name: state.document() for name, state in states.items()}
            db.execute("DELETE FROM run_assumptions WHERE run_id=?", (run["id"],))
            db.execute("INSERT INTO run_assumptions (run_id,resources) VALUES (?, ?)", (run["id"], canonical(snapshot)))
            db.execute("UPDATE runs SET state='RUNNING',updated=?,lease=?,lease_until=? WHERE id=?",
                       (utc_now(), lease, now + ttl, run["id"]))
            self._event(db, run["id"], "RUNNING")
            return {**dict(run), "lease": lease, "source": as_doc(run["source"]), "parameters": as_doc(run["parameters"]),
                    "resourceStates": snapshot}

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

    def _active(self, db, run_id, lease):
        return db.execute("""SELECT runs.*, checks.generation AS current_generation FROM runs
            JOIN checks ON checks.id=runs.check_id WHERE runs.id=? AND lease=? AND lease_until>?
            AND state='RUNNING' AND cancel=0""", (run_id, lease, int(time.time()))).fetchone()

    def _latest_result(self, db, check_id):
        return db.execute("""SELECT p.*, a.resources, a.runtime_digest FROM published_results p
            JOIN runs r ON r.id=p.run_id LEFT JOIN run_assumptions a ON a.run_id=r.id
            WHERE r.check_id=? ORDER BY p.rowid DESC LIMIT 1""", (check_id,)).fetchone()

    def _active_build(self, db, check_id):
        return db.execute("""SELECT a.artifact_digest FROM run_assumptions a JOIN runs r ON r.id=a.run_id
            JOIN handovers h ON h.check_id=r.check_id AND h.submission=r.source
            WHERE r.check_id=? AND a.artifact_digest IS NOT NULL ORDER BY r.rowid DESC LIMIT 1""", (check_id,)).fetchone()

    def _captured_generations(self, snapshot):
        return {name: state["generation"] for name, state in as_doc(snapshot).items()} if snapshot else initial_generations()

    def _generation_conflict(self, db, run, snapshot, states):
        captured = self._captured_generations(snapshot["resources"] if snapshot else None)
        changed = invalidation.changed_generations(captured, generation_numbers(states))
        return captured, sorted(changed), run["generation"] != run["current_generation"] or bool(changed)

    def prepare_replay(self, run_id, lease, plan, environment):
        """Record the prediction before the first replay action."""
        with self.connection(write=True) as db:
            run = self._active(db, run_id, lease)
            if not run or plan["runId"] != run_id:
                raise Conflict("Replay lease or plan changed before measurement")
            snapshot = db.execute("SELECT * FROM run_assumptions WHERE run_id=?", (run_id,)).fetchone()
            states, _ = self._reconcile(db, run["check_id"])
            captured, changed, conflict = self._generation_conflict(db, run, snapshot, states)
            if snapshot["prediction"] is not None:
                raise Conflict("Replay already prepared")
            if conflict:
                append_entry(db, run["check_id"], "replay-conflict", "runner", run_id, {"changedResources": changed})
                self._finish(db, run, "ERRORED")
            else:
                self._freeze_prediction(db, run, plan, environment, captured)
        if conflict:
            raise Conflict("Replay check or resource generation changed before measurement")

    def _freeze_prediction(self, db, run, plan, environment, captured):
        run_id, check_id = run["id"], run["check_id"]
        prior = self._latest_result(db, check_id)
        artifact = plan["build"]["artifactDigest"]
        runtime = sha256(canonical({
            "environment": environment, "source": as_doc(run["source"]), "wave": plan["wave"],
            **{key: plan[key] for key in ("specDigests", "parameters", "criteria", "manifestGeneratorSha256")},
        }))
        previous = None
        freshness = {}
        if prior:
            prior_plan = as_doc(prior["plan"])
            freshness = freshness_inputs(prior_plan, as_doc(prior["view"]))
            previous = {"artifactDigest": prior_plan["build"]["artifactDigest"],
                        "resourceGenerations": self._captured_generations(prior["resources"]),
                        "outcomes": observed_outcomes(as_doc(prior["oracle"]))}
        prediction = shadow.predict(
            previous, captured, artifact, [row["criterion"] for row in plan["criteria"]],
            runtime_changed=prior is not None and prior["runtime_digest"] != runtime,
            **freshness,
        )
        active = self._active_build(db, check_id)
        previous_artifact = active["artifact_digest"] if active else previous["artifactDigest"] if previous else artifact
        db.execute("""UPDATE run_assumptions SET plan_digest=?,artifact_digest=?,runtime_digest=?,prior_run_id=?,prediction=?
                      WHERE run_id=?""", (sha256(canonical(plan)), artifact, runtime, prior["run_id"] if prior else None,
                                          canonical(prediction.document()), run_id))
        if previous_artifact != artifact and self._active_build(db, check_id)["artifact_digest"] == artifact:
            append_entry(db, check_id, "invalidation-recorded", "runner", run_id,
                         {"buildChanged": True, "previousArtifactDigest": previous_artifact, "artifactDigest": artifact,
                          "invalidatedCriteria": sorted(affected_criteria((), True))})

    def _record_shadow_comparison(self, db, run, snapshot, oracle, latest):
        if not snapshot["prediction"] or not latest:
            return
        prior_id = snapshot["prior_run_id"]
        prior = db.execute("SELECT oracle FROM published_results WHERE run_id=?", (prior_id,)).fetchone() if prior_id else None
        prediction = shadow.ShadowPlan(**as_doc(snapshot["prediction"]))
        expected = observed_outcomes(as_doc(prior["oracle"])) if prior else {}
        actual = {row["criterion"]: {"status": row["status"]} for row in oracle["criteria"] + oracle["composites"]}
        actual.update(observed_outcomes(oracle))
        comparison = shadow.compare_shadow_vs_replay(prediction, expected, actual)
        claims = prediction.would_run + prediction.would_skip
        trace = {"runId": run["id"], "priorRunId": prior_id, "plan": prediction.document(),
                 "artifactDigest": snapshot["artifact_digest"], "resourceGenerations": self._captured_generations(snapshot["resources"]),
                 "priorOutcomes": {name: expected[name] for name in claims if name in expected},
                 "actualOutcomes": {name: actual[name] for name in claims if name in actual}, **comparison}
        db.execute("INSERT INTO shadow_comparisons VALUES (?, ?, ?)", (run["id"], run["check_id"], canonical(trace)))
        append_entry(db, run["check_id"], "shadow-compared", "runner", run["id"],
                     {"traceDigest": sha256(canonical(trace)), "unsafeOmissions": comparison["unsafeOmissions"]})

    def shadow_report(self, check_id):
        with self.connection() as db:
            traces = [as_doc(row["trace"]) for row in db.execute(
                "SELECT trace FROM shadow_comparisons WHERE check_id=? ORDER BY rowid", (check_id,))]
        return {"totalRuns": len(traces), **{name: sum(trace[name] for trace in traces)
                for name in ("predictedSkips", "confirmedSafeSkips", "unsafeOmissions")}, "traces": traces}

    def publish(self, run_id, lease, view, plan, oracle, ledger, pairs, segments):
        with self.connection(write=True) as db:
            row = self._active(db, run_id, lease)
            if row is None:
                raise Conflict("Publication lease changed")
            states, _ = self._reconcile(db, row["check_id"])
            snapshot = db.execute("SELECT * FROM run_assumptions WHERE run_id=?", (run_id,)).fetchone()
            captured, changed, generation_conflict = self._generation_conflict(db, row, snapshot, states)
            active_build = self._active_build(db, row["check_id"])
            conflict = None
            if generation_conflict:
                conflict = "Publication check or resource generation changed"
            elif active_build and plan.get("build", {}).get("artifactDigest") != active_build["artifact_digest"]:
                conflict = "Publication build artifact changed"
            else:
                expected = dict.fromkeys(plan.get("profiles", {}), {name: captured[name] for name in MANIFEST_RESOURCES})
                if (plan.get("runId") != run_id or not expected or canonical(ledger.get("resourceGenerations")) != canonical(expected)
                        or snapshot is None or snapshot["plan_digest"] != sha256(canonical(plan))):
                    conflict = "Evidence plan or resource generations do not match the run"
            if conflict:
                append_entry(db, row["check_id"], "publication-conflict", "runner", run_id,
                             {"reason": conflict, "changedResources": changed})
                self._finish(db, row, "ERRORED")
            else:
                latest = self._latest_result(db, row["check_id"])
                db.execute("INSERT INTO published_results VALUES (?, ?, ?, ?, ?)",
                           (run_id, canonical(view), canonical(plan), canonical(oracle), canonical(ledger)))
                db.executemany("INSERT INTO pairs VALUES (?, ?, ?, ?)", [(run_id, name, *pair) for name, pair in pairs.items()])
                db.executemany("INSERT INTO segments VALUES (?, ?, ?)", [(run_id, key, raw) for key, raw in segments.items()])
                append_entry(db, row["check_id"], "result-published", "oracle", run_id,
                             {"inputDigest": ledger["inputDigest"], "ledgerDigest": sha256(canonical(ledger))})
                self._record_shadow_comparison(db, row, snapshot, oracle, latest)
                self._finish(db, row, "COMPLETED")
        if conflict:
            raise Conflict(conflict)

    def result(self, run_id):
        with self.connection(write=True) as db:
            run = db.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
            if run is None:
                return None
            states, _ = self._reconcile(db, run["check_id"])
            row = db.execute("""SELECT p.*, a.resources FROM published_results p
                LEFT JOIN run_assumptions a ON a.run_id=p.run_id WHERE p.run_id=?""", (run_id,)).fetchone()
            if row is None:
                return None
            issues = [as_doc(issue["body"])["criterion"] for issue in db.execute("SELECT body FROM disputes WHERE run_id=?", (run_id,))]
            review = db.execute("SELECT body FROM r04_reviews WHERE run_id=? ORDER BY rowid DESC LIMIT 1", (run_id,)).fetchone()
            latest = self._latest_result(db, run["check_id"])
            active = self._active_build(db, run["check_id"])
            current_source = db.execute("SELECT submission FROM handovers WHERE check_id=?", (run["check_id"],)).fetchone()
            view = as_doc(row["view"])
            plan = as_doc(row["plan"])
            captured, current = self._captured_generations(row["resources"]), generation_numbers(states)
            freshness = invalidation.evaluate(
                captured, current, plan["build"]["artifactDigest"],
                active["artifact_digest"] if active else as_doc(latest["plan"])["build"]["artifactDigest"],
                [item["criterion"] for item in view["rows"]], {item["criterion"] for item in view["rows"] if item["required"]},
                runtime_changed=run["source"] != current_source["submission"],
                **freshness_inputs(plan, view),
            )
            return {**build_view(as_doc(row["oracle"]), plan, view["observedUtc"],
                                 human=as_doc(review["body"]) if review else None, disputes=issues,
                                 stale=freshness.stale, stale_criteria=freshness.stale_criteria),
                    "resourceGenerations": captured, "currentResourceGenerations": current,
                    "invalidatedCriteria": sorted(freshness.stale_criteria)}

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
                self._reconcile(db, check_id)
                db.execute("INSERT INTO decisions VALUES (?, ?, ?)", (record_id, check_id, canonical(record)))
            else:
                db.execute(f"INSERT INTO {table} VALUES (?, ?, ?, ?)", (record_id, check_id, record["runId"], canonical(record)))
            append_entry(db, check_id, kind + "-recorded", "buyer", record_id, record)
        return record

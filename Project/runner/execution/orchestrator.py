"""Perform paired local measurements and seal a v1 input directory."""
import http.client
import json
import os
import re
import secrets
import shutil
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from dataclasses import dataclass, field
from pathlib import Path

from . import manifests
from .canonical import PROJECT, canonical, sha256, spec, spec_digests, utc_now, write_doc
from .clock import RunClock
from .ports import DEFAULTS, claim_app_port
from .supervisor import Process, census, exited, started
from ..observers.chromium import CAPTURE_RPC_TIMEOUT
from ..observers.storage_reader import STORAGE

NETWORK_SINKS = ("smtp-client", "smtp-agency", "pay")
CORE_CHANNELS = ("smtp-client", "pay", "http-proxy", "control", "health", "egress", "storage")
FULL_CRITERIA = ("R-01", "R-01-restart", "R-02-confirm", "R-05a", "R-05c")
DEMO_CRITERIA = ("R-01", "R-01-restart", "R-02-demo", "R-05a", "R-05c")
# R-05c retains its 120-second confirmation window in a rehearsal.
DEMO_HORIZON_SECONDS = 121
PROGRESS_STEPS = ("health", "order", "payment", "restart", "client_only", "evaluate")
RUN_ID = re.compile(r"[A-Za-z0-9_.-]{8,64}")
BINDINGS = {row["criterion"]: row for row in spec("truth-tables/criteria-truth-tables.json")["revisionBindings"]}


class Cancelled(RuntimeError):
    pass


@dataclass(frozen=True)
class RunOptions:
    criteria: tuple[str, ...] = FULL_CRITERIA
    diagnostics: bool = False
    wave: int = 2
    horizon_seconds: int = 300
    settlement_seconds: int = 30
    heartbeat_ms: int = 1000
    coverage_gap_ms: int = 3000
    restart_timeout: int = 60
    request_timeout: int = 10
    withdraw_profiles: frozenset[str] = frozenset()
    withdraw_smtp_profiles: frozenset[str] = frozenset()
    reader_outages: dict[str, tuple[str, ...]] = field(default_factory=dict)
    generation: int = 1
    resource_states: dict = field(default_factory=dict)

    def connected(self, resource):
        return self.resource_states.get(resource, {}).get("connected", True)

    def resource_generation(self, resource):
        return self.resource_states.get(resource, {}).get("generation", self.generation)


def observes_payment(criteria):
    return any(name.startswith(("R-02", "R-05")) for name in criteria)


class MeasurementProgress:
    """Collect progress across the concurrent profiles of one measurement."""

    def __init__(self, plan, callback):
        attempts = plan["attempts"]
        profiles = {attempt["profile"] for attempt in attempts}
        self.remaining = {
            "health": len(profiles), "order": len(profiles),
            "payment": sum(observes_payment(attempt["criteria"]) for attempt in attempts),
            "restart": sum("R-01-restart" in attempt["criteria"] for attempt in attempts),
            "client_only": int("B" in profiles),
        }
        self.callback = callback
        self.lock = threading.Lock()
        self.started = set()
        self.incomplete = set()

    def start(self, step):
        if self.callback is not None:
            with self.lock:
                if step not in self.started:
                    self.started.add(step)
                    self.callback(step, "running")

    def finish(self, step, *, complete=True):
        if self.callback is not None:
            with self.lock:
                if not complete:
                    self.incomplete.add(step)
                self.remaining[step] -= 1
                if self.remaining[step] == 0:
                    self.callback(step, "could_not_finish" if step in self.incomplete else "done")

    def interrupt(self):
        if self.callback is not None:
            for step, remaining in self.remaining.items():
                if remaining and step in self.started:
                    self.callback(step, "could_not_finish")


class Actions:
    def __init__(self, file):
        self.file = file.open("xb")
        self.sequence = 0
        self.lock = threading.Lock()

    def emit(self, name, attempt=None, **detail):
        with self.lock:
            stamp = time.perf_counter_ns()
            self.sequence += 1
            self.file.write(canonical({
                "v": 1, "seq": self.sequence, "tNs": stamp, "utc": utc_now(), "action": name,
                "attemptId": attempt["attemptId"] if attempt else None,
                "profile": attempt["profile"] if attempt else None, "detail": detail,
            }) + b"\n")
            self.file.flush()
            return stamp

    def close(self):
        self.file.close()


def _plan(run_id, options, files, source_ref):
    if options.wave not in (2, 3):
        raise ValueError("Wave must be 2 or 3")
    names = set(options.criteria)
    if names - set(BINDINGS) or names.intersection({"R-04", "R-05"}):
        raise ValueError("Unknown runnable criterion")
    if options.diagnostics:
        names.add("R-02-fc")
    if options.wave == 3:
        names.add("R-05b")
    if not names or "R-05b" in names and options.wave != 3:
        raise ValueError("Invalid wave criteria")
    criteria = []
    for name in sorted(names):
        row = BINDINGS[name]
        criteria.append({**{key: row[key] for key in ("criterion", "revision", "windowSeconds", "sides")},
                         "required": name not in {"R-01-restart", "R-02-demo", "R-02-fc"}})
    parameters = {
        "approvalRef": None, "horizonSeconds": options.horizon_seconds, "settlementSeconds": options.settlement_seconds,
        "epsMaxNs": 50_000_000, "maxCoverageGapMs": options.coverage_gap_ms, "heartbeatIntervalMs": options.heartbeat_ms,
        "restartTimeoutSeconds": options.restart_timeout, "vpaCaseMode": "exact",
        "requireRenderedQr": options.wave == 3, "freshnessLimitSeconds": None,
    }
    if options.horizon_seconds <= max(row["windowSeconds"] for row in criteria):
        raise ValueError("Horizon must exceed every window")
    if min(options.settlement_seconds, options.heartbeat_ms, options.coverage_gap_ms,
           options.restart_timeout, options.request_timeout) <= 0:
        raise ValueError("Run timing must be positive")
    profiles, attempts, sinks = {}, [], []
    for profile in ("ABCD" if "R-02-fc" in names else "AB"):
        buyer = profile in "AB" and profile not in options.withdraw_profiles
        agency = profile in "AC"
        channels = list(CORE_CHANNELS)
        if agency or profile == "D":
            channels.append("smtp-agency")
        if "R-05b" in names and profile in "AB":
            channels.append("qr-render")
        permitted = (buyer and profile not in options.withdraw_smtp_profiles, agency, buyer, agency)
        profiles[profile] = {"channels": sorted(channels), "grants": {
            resource: allowed and options.connected(resource) for resource, allowed in zip(manifests.RESOURCES, permitted)
        }}
        for channel in sorted(channels):
            sinks.append({"profile": profile, "channel": channel, "sinkInstanceId": f"sink-{profile}-{channel}"})
        applicable = [row["criterion"] for row in criteria if profile in row["sides"].values()]
        groups = [[name for name in applicable if name != "R-01-restart"]]
        if "R-01-restart" in applicable:
            groups.append(["R-01-restart"])
        prior = []
        for index, group in enumerate(filter(None, groups), 1):
            correlation = "ord-" + secrets.token_hex(16)
            attempts.append({
                "attemptId": f"att-{profile}-{index}", "profile": profile, "criteria": group,
                "correlationId": correlation, "parentAttemptId": None, "priorCorrelationIds": list(prior),
                "recipient": f"buyer-{secrets.token_hex(8)}@receipts.test", "amountMinor": 4900, "currency": "INR",
                "clientVpa": f"buyer-{secrets.token_hex(12)}@testupi",
                "agencyVpa": f"agency-{secrets.token_hex(12)}@testupi" if agency else None,
            })
            prior.append(correlation)
    return {
        "v": 1, "runId": run_id, "startedUtc": utc_now(), "wave": options.wave,
        "build": {"artifactDigest": manifests.artifact_digest(files), "sourceRef": source_ref},
        "specDigests": spec_digests(), "parameters": parameters, "criteria": criteria, "profiles": profiles,
        "sinks": sinks, "attempts": attempts, "allowedDiff": ["phase"], "storage": STORAGE,
        "manifestGeneratorSha256": sha256(Path(manifests.__file__).read_bytes()),
        "exclusionListSha256": manifests.EXCLUSION_DIGEST,
    }


class ProfileExecution:
    def __init__(self, profile, plan, options, fault, run_dir, work, artifact, actions, clock, stop, progress):
        self.profile, self.plan, self.options, self.fault = profile, plan, options, fault
        self.run_dir, self.work, self.artifact, self.actions, self.clock = run_dir, work, artifact, actions, clock
        self.stop = stop
        self.progress = progress
        self.grants = plan["profiles"][profile]["grants"]
        self.channels = plan["profiles"][profile]["channels"]
        self.attempts = [attempt for attempt in plan["attempts"] if attempt["profile"] == profile]
        self.observers = {}
        self.ports = {}
        self.tokens = {}
        self.app = None
        self.app_index = 0
        self.data = work / "data"
        self.data.mkdir(parents=True)

    def check(self):
        if self.stop():
            raise Cancelled("Run cancelled")

    def wait_until(self, stamp):
        while (remaining := (stamp - time.perf_counter_ns()) / 1_000_000_000) > 0:
            self.check()
            time.sleep(min(remaining, 0.1))

    def spawn_observer(self, channel, stack):
        self.check()
        port = DEFAULTS.get(self.profile, {}).get(channel, 0)
        self.tokens[channel] = secrets.token_hex(24)
        scratch = self.work / channel
        scratch.mkdir()
        observer = Process("Project.runner.observers.service", f"{self.profile}-{channel}", rpc=True,
                           log=self.work / f"{channel}.log")
        stack.callback(self.stop_observer, channel, observer)
        observer.send({
            "directory": str(self.run_dir / "journals" / self.profile / channel), "scratch": str(scratch),
            "sink": f"sink-{self.profile}-{channel}", "channel": channel, "interval": self.options.heartbeat_ms,
            "port": port, "profile": self.profile, "attempts": [a["attemptId"] for a in self.attempts],
            "upstream": self.ports["app"], "timeout": self.options.request_timeout,
            "token": self.tokens[channel], "reject": channel == "smtp-agency" and self.fault == "broken-agency-route",
        })
        self.ports[channel] = observer.receive()["port"]
        self.observers[channel] = observer
        if channel != "control":
            started(self.observers["control"], observer, "proxy" if channel == "http-proxy" else "sink")
        return observer

    def stop_observer(self, channel, observer):
        if not observer.tree:
            return
        observer.stop_observer()
        if channel != "control" and channel in self.observers:
            exited(self.observers["control"], observer)

    def ask(self, channel, operation, *args):
        return self.observers[channel].ask(operation, *args)

    def storage(self, operation, *args):
        return self.ask("storage", operation, str(self.data), *args)

    def control(self, attempt, phase):
        self.actions.emit("control-request", attempt, phase=phase)
        with ThreadPoolExecutor(max_workers=len(NETWORK_SINKS)) as pool:
            requests = [
                pool.submit(self.ask, channel, "positive", phase)
                for channel in NETWORK_SINKS if channel in self.observers and self.observers[channel].tree
            ]
            for request in requests:
                request.result()

    def app_start(self, attempt):
        self.check()
        self.app_index += 1
        if not self.options.connected("storage"):
            self.data = self.work / f"disposable-data-{self.app_index}"
            self.data.mkdir()
        environment = {
            "PORT": str(self.ports["app"]), "DATA_DIR": str(self.data), "AFTERDEV_TEST_MODE": "1",
            "PAYMENT_SINK_URL": f"http://127.0.0.1:{self.ports['pay']}/upi", "FIXTURE_FAULT_MODE": self.fault,
        }
        for label, prefix in (("client", "CLIENT"), ("agency", "AGENCY")):
            if self.grants[f"{label}Smtp"]:
                environment[f"{prefix}_SMTP_HOST"] = "127.0.0.1"
                environment[f"{prefix}_SMTP_PORT"] = str(self.ports[f"smtp-{label}"])
            if self.grants[f"{label}Vpa"]:
                environment[f"{prefix}_UPI_VPA"] = attempt[f"{label}Vpa"]
        settings = {
            "artifact": str(self.artifact), "storagePort": self.ports["storage"], "storageToken": self.tokens["storage"],
            "egressPort": self.ports["egress"], "egressToken": self.tokens["egress"],
            "allowedPorts": [port for channel, port in self.ports.items() if port and channel in NETWORK_SINKS],
        }
        cwd = self.work / f"instance-{self.app_index}"
        cwd.mkdir()
        self.app = Process("Project.runner.execution.fixture_entry", f"{self.profile}-app-{self.app_index}",
                           env=environment, cwd=cwd, args=(json.dumps(settings),), log=cwd / "app.log")
        started(self.observers["control"], self.app, "app")

    def app_stop(self, measure=False):
        if self.app is None:
            return
        app, self.app = self.app, None
        survivors = app.kill()
        exited(self.observers["control"], app)
        if measure and os.name == "nt":
            census(self.observers["control"], app, survivors)
        if survivors:
            raise RuntimeError("Application process tree did not terminate")

    def health(self, phase):
        deadline = time.monotonic() + self.options.restart_timeout
        while time.monotonic() < deadline:
            self.check()
            if self.ask("health", "probe", self.ports["app"], phase):
                return True
            if self.app.child.poll() is not None:
                break
            time.sleep(0.15)
        return False

    def request(self, attempt, action, method, path, body=None):
        self.check()
        connection = http.client.HTTPConnection("127.0.0.1", self.ports["http-proxy"], timeout=self.options.request_timeout + 2)
        headers = {"X-AfterDev-Attempt": attempt["attemptId"], "Connection": "close", "Accept-Encoding": "identity"}
        if body is not None:
            headers["Content-Type"] = "application/json"
        stamp = self.actions.emit(action, attempt, method=method, path=path)
        try:
            connection.request(method, path, body=canonical(body) if body is not None else None, headers=headers)
            connection.getresponse().read()
        except (OSError, http.client.HTTPException):
            pass  # An exchange's observed bytes or absence belong to the proxy journal.
        finally:
            connection.close()
        return stamp

    def run_attempt(self, attempt):
        criteria = set(attempt["criteria"])
        restart = criteria == {"R-01-restart"}
        first_attempt = self.app_index == 0
        payment = observes_payment(criteria)
        correlation = attempt["correlationId"]
        checkout = f"/api/checkout/{correlation}"
        if first_attempt:
            self.progress.start("health")
        if restart:
            self.progress.start("restart")
        self.app_start(attempt)
        try:
            ready_at_start = self.health("startup")
            if first_attempt:
                self.progress.finish("health", complete=ready_at_start)
            self.ask("egress", "selftest")
            if restart:
                self.storage("hash", "before-order", list(manifests.DATA_EXCLUDES))
            else:
                self.control(attempt, "pre")
                for channel in self.options.reader_outages.get(self.profile, ()):
                    self.stop_observer(channel, self.observers[channel])
            if first_attempt:
                self.progress.start("order")
            submit = self.request(attempt, "submit", "POST", "/api/orders", {
                "correlationId": correlation, "customerEmail": attempt["recipient"],
                "amountMinor": attempt["amountMinor"], "currency": attempt["currency"],
            })
            anchor_bound = time.perf_counter_ns()
            if first_attempt:
                self.progress.finish("order")
            if payment:
                self.progress.start("payment")
            if criteria & {"R-05a", "R-05b"}:
                self.request(attempt, "query-new-session", "GET", f"{checkout}/qr")
            confirm_receipt = bool(criteria & {"R-02-confirm", "R-02-fc"})
            before_confirm = confirm_receipt or "R-05c" in criteria
            rehearsal_receipt = "R-02-demo" in criteria
            settlement = submit + self.options.settlement_seconds * 1_000_000_000
            ready = True
            if before_confirm:
                # The demo receipt window starts at commit. Check the pending
                # order immediately, then take the settled snapshot separately.
                if not rehearsal_receipt:
                    self.wait_until(settlement)
                self.actions.emit("storage-read-request", attempt)
                ready = self.storage("read", self.plan["storage"], correlation)
            can_confirm = ready or (rehearsal_receipt and not confirm_receipt)
            if can_confirm and any(name.startswith("R-02") or name == "R-05c" for name in criteria):
                anchor_bound = max(anchor_bound, self.request(attempt, "confirm", "POST", f"{checkout}/test-confirm"))
            if "R-05b" in criteria:
                self.request(attempt, "query-new-session", "GET", f"/checkout/{correlation}")
                url = f"http://127.0.0.1:{self.ports['app']}/checkout/{correlation}"
                self.observers["qr-render"].ask("render", url, timeout=CAPTURE_RPC_TIMEOUT)
            needs_read = rehearsal_receipt or (not before_confirm and bool(criteria & {"R-01", "R-02"}))
            if restart or needs_read:
                self.wait_until(settlement)
            if restart:
                self.storage("hash", "after-order", list(manifests.DATA_EXCLUDES))
                self.storage("volume", "before-kill")
                self.actions.emit("kill", attempt, target="app")
                self.app_stop(measure=True)
                self.actions.emit("recreate", attempt, target="app")
                self.app_start(attempt)
                ready_after_restart = self.health("after-recreate")
                self.storage("volume", "after-recreate")
                self.storage("hash", "after-recreate", list(manifests.DATA_EXCLUDES))
                self.request(attempt, "query-new-session", "GET", f"/api/orders?correlationId={correlation}")
                self.progress.finish("restart", complete=ready_after_restart)
                return
            if needs_read:
                self.actions.emit("storage-read-request", attempt)
                self.storage("read", self.plan["storage"], correlation)
            if any(BINDINGS[name].get("timeWindow") for name in criteria):
                self.wait_until(anchor_bound + self.options.horizon_seconds * 1_000_000_000 + self.clock.eps)
            self.control(attempt, "close")
            if payment:
                self.progress.finish("payment")
        finally:
            self.app_stop()

    def run(self, files, invariant):
        with ExitStack() as stack:
            default = DEFAULTS.get(self.profile, {}).get("app", 0)
            self.ports["app"] = stack.enter_context(claim_app_port(default))
            self.spawn_observer("control", stack)
            for channel in self.channels:
                if channel != "control":
                    self.spawn_observer(channel, stack)
            endpoints = {
                "httpPort": self.ports["app"], "clientSmtpPort": self.ports["smtp-client"],
                "agencySmtpPort": self.ports.get("smtp-agency", 0), "paymentSinkPort": self.ports["pay"],
            }
            args = dict(profile=self.profile, run_id=self.plan["runId"], invariant=invariant,
                        grants=self.grants, endpoints=endpoints,
                        generations={resource: self.options.resource_generation(resource) for resource in manifests.RESOURCES})
            write_doc(self.run_dir / "manifests" / f"pre-{self.profile}.json", manifests.manifest(phase="pre", files=files, **args))
            for attempt in self.attempts:
                self.run_attempt(attempt)
            write_doc(self.run_dir / "manifests" / f"post-{self.profile}.json",
                      manifests.manifest(phase="post", files=manifests.artifact_files(self.artifact),
                                         **{**args, "invariant": manifests.environment(self.fault)}))


def measure(runs_dir, run_id, fault="healthy", *, source_ref=None, options=None, cancelled=lambda: False,
            on_step=None, on_plan=None):
    """Return a sealed observation directory. Evaluation is a separate handoff."""
    from Project.fixture.storefront.faults import MODES
    if not RUN_ID.fullmatch(run_id) or run_id in (".", "..") or fault not in MODES:
        raise ValueError("Invalid run ID or fixture")
    options = options or RunOptions()
    runs_dir = Path(runs_dir).resolve()
    run_dir = runs_dir / run_id
    work = runs_dir.parent / "work" / run_id
    work.mkdir(parents=True, exist_ok=False)
    fixture = PROJECT / "fixture" / "storefront"
    artifact = work / "artifact"
    ignore = shutil.ignore_patterns(*manifests.EXCLUDED_NAMES, *("*" + suffix for suffix in manifests.EXCLUDED_SUFFIXES))

    def ignore_fixture_metadata(directory, names):
        ignored = ignore(directory, names)
        if Path(directory) == fixture:
            ignored.update(name for name in names if name.casefold() in manifests.FIXTURE_ROOT_METADATA)
        return ignored

    shutil.copytree(fixture, artifact, ignore=ignore_fixture_metadata)
    files = manifests.artifact_files(artifact)
    plan = _plan(run_id, options, files, source_ref or f"fixture:{fault}")
    progress = MeasurementProgress(plan, on_step)
    (run_dir / "manifests").mkdir(parents=True, exist_ok=False)
    write_doc(run_dir / "plan.json", plan)
    (run_dir / "plan.sha256").write_bytes(sha256((run_dir / "plan.json").read_bytes()).encode() + b"\n")
    invariant = manifests.environment(fault)
    if on_plan is not None:
        on_plan(plan, invariant)
    clock = RunClock()
    actions = Actions(run_dir / "actions.jsonl")
    failed = threading.Event()
    try:
        actions.emit("run-start")
        def run_profile(profile):
            try:
                execution = ProfileExecution(profile, plan, options, fault, run_dir, work / profile, artifact,
                                             actions, clock, lambda: failed.is_set() or cancelled(), progress)
                client_only = profile == "B" and bool(execution.attempts)
                if client_only:
                    progress.start("client_only")
                execution.run(files, invariant)
                if client_only:
                    progress.finish("client_only")
            except BaseException:
                failed.set()
                raise

        with ThreadPoolExecutor(max_workers=len(plan["profiles"])) as pool:
            futures = [pool.submit(run_profile, profile) for profile in plan["profiles"]]
            failures = [error for result in futures if (error := result.exception()) is not None]
        if failures:
            raise next((error for error in failures if not isinstance(error, Cancelled)), failures[0])
    except BaseException:
        progress.interrupt()
        raise
    finally:
        actions.emit("run-end")
        actions.close()
        clock.finish(run_dir)
    return run_dir


def main():
    import argparse
    from Project.fixture.storefront.faults import MODES

    parser = argparse.ArgumentParser(description="Collect sealed observations from the owned storefront.")
    parser.add_argument("--runs-dir", type=Path, default=PROJECT / "runner" / "runtime" / "runs")
    parser.add_argument("--run-id", default="run-" + secrets.token_hex(16))
    parser.add_argument("--fault", choices=sorted(MODES), default="healthy")
    parser.add_argument("--diagnostics", action="store_true")
    parser.add_argument("--rehearsal", action="store_true")
    parser.add_argument("--wave", type=int, choices=(2, 3), default=2)
    args = parser.parse_args()
    options = RunOptions(criteria=DEMO_CRITERIA if args.rehearsal else FULL_CRITERIA, wave=args.wave,
                         diagnostics=args.diagnostics,
                         horizon_seconds=DEMO_HORIZON_SECONDS if args.rehearsal else 300,
                         settlement_seconds=10 if args.rehearsal else 30,
                         request_timeout=5 if args.rehearsal else 10)
    print(measure(args.runs_dir, args.run_id, args.fault, options=options))


if __name__ == "__main__":
    main()

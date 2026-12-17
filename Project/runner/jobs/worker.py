"""Background lease owner. Progress events contain only execution state."""
import logging
import threading
from dataclasses import replace
from pathlib import Path

from ..evidence.publication import publish
from ..execution.orchestrator import Cancelled, DEMO_CRITERIA, DEMO_HORIZON_SECONDS, RunOptions, measure

LOGGER = logging.getLogger(__name__)


class Worker:
    def __init__(self, store, registry, root, *, test_evaluator=None, measure_run=measure):
        self.store, self.registry, self.root = store, registry, Path(root)
        self.test_evaluator = test_evaluator
        self.measure_run = measure_run
        self.stopped = threading.Event()
        self.wakeup = threading.Event()
        self.thread = threading.Thread(target=self.loop, name="afterdev-worker", daemon=True)

    def start(self):
        self.thread.start()

    def close(self):
        self.stopped.set()
        self.wakeup.set()
        self.thread.join()

    def loop(self):
        while not self.stopped.is_set():
            try:
                run = self.store.claim()
                if run:
                    self.execute(run)
                    continue
            except Exception:
                LOGGER.exception("AfterDev job store operation failed")
            self.wakeup.wait(0.5)
            self.wakeup.clear()

    def execute(self, run):
        run_id, lease = run["id"], run["lease"]
        done, aborted = threading.Event(), threading.Event()

        def renew():
            while not done.wait(1):
                try:
                    if self.stopped.is_set() or not self.store.renew(run_id, lease):
                        aborted.set()
                        return
                except Exception:
                    LOGGER.exception("Could not extend execution lease")
                    aborted.set()
                    return

        def on_step(step, state):
            if not self.store.record_step(run_id, lease, step, state):
                aborted.set()

        keeper = threading.Thread(target=renew, name="afterdev-lease", daemon=True)
        keeper.start()
        try:
            source = self.registry.validate(run["source"])
            if source.kind != "fixture":
                raise RuntimeError("Registered external storefront requires the isolated execution provider")
            parameters = run["parameters"]
            options = RunOptions(diagnostics=parameters["diagnostics"], wave=parameters["wave"],
                                 generation=run["generation"], resource_states=run["resourceStates"])
            if parameters["rehearsal"]:
                options = replace(options, criteria=DEMO_CRITERIA,
                                  horizon_seconds=DEMO_HORIZON_SECONDS, settlement_seconds=10,
                                  request_timeout=5)
            run_dir = self.measure_run(
                self.root / lease / "runs", run_id, source.fault, source_ref=f"{source.handle}@{source.ref}",
                options=options, cancelled=lambda: aborted.is_set() or self.stopped.is_set(), on_step=on_step,
                on_plan=lambda plan, environment: self.store.prepare_replay(run_id, lease, plan, environment),
            )
            if aborted.is_set() or self.stopped.is_set():
                raise Cancelled("Run cancelled")
            on_step("evaluate", "running")
            if aborted.is_set():
                raise Cancelled("Run cancelled")
            publish(self.store, run_id, lease, run_dir, test_evaluator=self.test_evaluator)
        except Cancelled:
            self.store.fail(run_id, lease, cancelled=True)
        except Exception:
            LOGGER.exception("Execution %s ended without publication", run_id)
            self.store.fail(run_id, lease, cancelled=aborted.is_set())
        finally:
            done.set()
            keeper.join()

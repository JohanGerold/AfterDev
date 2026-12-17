"""Record reuse predictions for comparison with a full replay."""
from dataclasses import asdict, dataclass
from time import perf_counter_ns

from .dependencies import DEPENDENCIES
from .invalidation import changed_generations, freshness_expired


@dataclass(frozen=True)
class ShadowPlan:
    would_run: list[str]
    would_skip: list[str]
    reasons: dict[str, str]
    planning_ns: int

    def document(self):
        return asdict(self)


def predict(prior_run, current_generations, current_artifact_digest, candidate_criteria, *, runtime_changed=False,
            freshness_limit_seconds=None, age_seconds=0):
    started = perf_counter_ns()
    would_run, would_skip, reasons = [], [], {}
    changed = changed_generations(prior_run["resourceGenerations"], current_generations) if prior_run else set()
    expired = freshness_expired(freshness_limit_seconds, age_seconds)
    for name in sorted(set(candidate_criteria)):
        dependencies = DEPENDENCIES.get(name)
        affected = changed.intersection(dependencies or ())
        if prior_run is None:
            reason = "No prior publication"
        elif prior_run["artifactDigest"] != current_artifact_digest:
            reason = "Build artifact changed"
        elif runtime_changed:
            reason = "Execution inputs changed"
        elif expired:
            reason = "Prior evidence expired"
        elif dependencies is None or dependencies - (prior_run["resourceGenerations"].keys() & current_generations.keys()):
            reason = "Dependencies unknown"
        elif affected:
            reason = "Resource generations changed: " + ", ".join(sorted(affected))
        elif name not in prior_run["outcomes"]:
            reason = "No comparable prior outcome"
        else:
            would_skip.append(name)
            reasons[name] = "Build and dependency generations match"
            continue
        would_run.append(name)
        reasons[name] = reason
    return ShadowPlan(would_run, would_skip, reasons, perf_counter_ns() - started)


def compare_shadow_vs_replay(shadow_plan, prior_outcomes, actual_outcomes):
    started = perf_counter_ns()
    safe, unsafe, unavailable = [], [], []
    for name in shadow_plan.would_skip:
        if name not in prior_outcomes or name not in actual_outcomes:
            unavailable.append(name)
        elif prior_outcomes[name] == actual_outcomes[name]:
            safe.append(name)
        else:
            unsafe.append(name)
    elapsed = perf_counter_ns() - started
    return {"predictedSkips": len(shadow_plan.would_skip), "confirmedSafeSkips": len(safe),
            "unsafeOmissions": len(unsafe), "confirmedSafeCriteria": safe, "unsafeCriteria": unsafe,
            "unverifiedSkips": unavailable, "comparisonNs": elapsed,
            "overheadNs": shadow_plan.planning_ns + elapsed}

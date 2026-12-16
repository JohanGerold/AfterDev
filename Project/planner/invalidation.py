"""Derive freshness without modifying a previously published observation."""
from dataclasses import dataclass

from .dependencies import affected_criteria


def changed_generations(captured, current):
    return {resource for resource in captured.keys() | current.keys() if captured.get(resource) != current.get(resource)}


@dataclass(frozen=True)
class Invalidation:
    changed_resources: frozenset[str]
    build_changed: bool
    stale_criteria: frozenset[str]
    stale: bool

    def document(self):
        return {"changedResources": sorted(self.changed_resources), "buildChanged": self.build_changed,
                "invalidatedCriteria": sorted(self.stale_criteria), "stale": self.stale}


def evaluate(captured, current, prior_digest, current_digest, criteria, required, *, runtime_changed=False):
    changed = changed_generations(captured, current)
    build_changed = prior_digest != current_digest
    stale = affected_criteria(changed, build_changed or runtime_changed, criteria)
    return Invalidation(frozenset(changed), build_changed, frozenset(stale), bool(stale.intersection(required)))

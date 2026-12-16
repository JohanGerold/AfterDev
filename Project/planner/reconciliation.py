"""Detect missed notifications by comparing the observed and authoritative epochs."""
from dataclasses import dataclass

from .generations import ResourceState


@dataclass(frozen=True)
class ResourceChange:
    resource: str
    before: ResourceState
    after: ResourceState

    def document(self):
        return {"resource": self.resource, "before": self.before.document(), "after": self.after.document()}


def reconcile(observed, authoritative):
    changes = []
    for resource, before in sorted(observed.items()):
        after = authoritative[resource]
        if after == before:
            continue
        if after.generation <= before.generation:
            raise ValueError("Authoritative resource generation must advance")
        changes.append(ResourceChange(resource, before, after))
    return changes

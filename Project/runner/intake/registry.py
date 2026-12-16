"""Operator-registered source handles and fixed recipes."""
import re
from dataclasses import dataclass
from pathlib import Path

from ...fixture.storefront.faults import MODES

RECIPES = {"owned-storefront-v1": "fixture", "isolated-storefront-v1": "external"}
NAME = re.compile(r"[a-z0-9][a-z0-9_.-]{0,63}")
PIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,127}")
ENV_NAME = re.compile(r"AGENCY_[A-Z][A-Z0-9_]{0,55}")
RESOURCE_NAMES = ("AGENCY_SMTP_HOST", "AGENCY_SMTP_PORT", "AGENCY_UPI_VPA")
SECRET = re.compile(r"(?i)^(?:gh[pousr]_|github_pat_|sk[-_]|xox[baprs]-|akia[0-9a-z]{16}$|bearer[ _-])")


@dataclass(frozen=True)
class Source:
    handle: str
    kind: str
    ref: str
    recipe: str
    fault: str | None = None
    location: str | None = None

    def public(self):
        return {"sourceHandle": self.handle, "kind": self.kind, "sourceRef": self.ref, "recipeId": self.recipe}


class Registry:
    def __init__(self, sources=()):
        self.sources = {
            f"fixture-{mode}": Source(f"fixture-{mode}", "fixture", "v1.1", "owned-storefront-v1", mode)
            for mode in sorted(MODES)
        }
        self.sources["fixture-upi-hijack"] = Source("fixture-upi-hijack", "fixture", "v1.1",
                                                  "owned-storefront-v1", "upi-dev-hardcoded")
        for source in sources:
            self.register(source)

    def register(self, source):
        if not NAME.fullmatch(source.handle) or source.handle in self.sources:
            raise ValueError("Invalid or existing source handle")
        if (source.kind not in {"local", "git"} or RECIPES.get(source.recipe) != "external" or source.fault is not None
                or not PIN.fullmatch(source.ref) or ".." in source.ref or not source.location):
            raise ValueError("Invalid operator source recipe")
        location = Path(source.location)
        if not location.is_absolute() or not location.is_dir():
            raise ValueError("Register an existing absolute local checkout")
        self.sources[source.handle] = source

    def validate(self, submission):
        handle, ref, recipe = (submission[field] for field in ("sourceHandle", "sourceRef", "recipeId"))
        if any(SECRET.search(value) for value in (handle, ref, recipe)):
            raise ValueError("Secret-like values are not accepted")
        source = self.sources.get(handle)
        if source is None or ref != source.ref or recipe != source.recipe:
            raise ValueError("Select a registered source, pinned ref and recipe")
        names = submission["agencyResourceNames"]
        if len(set(names)) != len(names) or any(not ENV_NAME.fullmatch(name) or name not in RESOURCE_NAMES for name in names):
            raise ValueError("Submit supported agency resource names only")
        return source

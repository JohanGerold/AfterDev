"""Operator-registered source handles and fixed recipes."""
import os
import re
import subprocess
from dataclasses import dataclass, replace
from pathlib import Path

from ...fixture.storefront.faults import MODES

SANDBOX_RECIPES = frozenset({"node-store-v1", "python-store-v1"})
RECIPES = {"owned-storefront-v1": "fixture", "isolated-storefront-v1": "external",
           **dict.fromkeys(SANDBOX_RECIPES, "external")}
NAME = re.compile(r"[a-z0-9][a-z0-9_.-]{0,63}")
PIN = re.compile(r"[A-Za-z0-9][A-Za-z0-9._/-]{0,127}")
COMMIT = re.compile(r"[0-9a-f]{40}|[0-9a-f]{64}")
ENV_NAME = re.compile(r"AGENCY_[A-Z][A-Z0-9_]{0,55}")
RESOURCE_NAMES = ("AGENCY_SMTP_HOST", "AGENCY_SMTP_PORT", "AGENCY_UPI_VPA")
SECRET = re.compile(r"(?i)^(?:gh[pousr]_|github_pat_|sk[-_]|xox[baprs]-|akia[0-9a-z]{16}$|bearer[ _-])")
COMMAND_ENV = frozenset({"path", "systemroot", "windir", "temp", "tmp", "tmpdir"})


def local_git(location, *args, command=subprocess.run):
    env = {key: value for key, value in os.environ.items() if key.casefold() in COMMAND_ENV}
    env.update(GIT_CONFIG_NOSYSTEM="1", GIT_CONFIG_GLOBAL=os.devnull, GIT_TERMINAL_PROMPT="0",
               GIT_NO_LAZY_FETCH="1", GIT_ALLOW_PROTOCOL="", GIT_OPTIONAL_LOCKS="0")
    return command(["git", "--no-replace-objects", "-C", location, *args], cwd=location, env=env,
                   capture_output=True, text=True, encoding="utf-8", check=True, timeout=60).stdout.strip()


@dataclass(frozen=True)
class Source:
    handle: str
    kind: str
    ref: str
    recipe: str
    fault: str | None = None
    location: str | None = None
    pinned_commit: str | None = None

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
        if source.recipe in SANDBOX_RECIPES:
            exact_commit = COMMIT.fullmatch(source.ref)
            ref = source.ref if exact_commit else f"refs/tags/{source.ref}"
            try:
                commit = local_git(str(location), "rev-parse", "--verify", "--end-of-options", f"{ref}^{{commit}}")
            except (OSError, subprocess.SubprocessError) as exc:
                raise ValueError("Register a pinned local Git commit or tag") from exc
            if not COMMIT.fullmatch(commit) or exact_commit and source.ref != commit:
                raise ValueError("Register a pinned local Git commit or tag")
            source = replace(source, location=str(location), pinned_commit=commit)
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

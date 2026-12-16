"""Build registered storefronts offline and run them on an isolated Linux daemon."""
import json
import os
import re
import shutil
import subprocess
import tarfile
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path, PurePosixPath, PureWindowsPath
from uuid import uuid4

from ..intake.registry import COMMAND_ENV, COMMIT, SANDBOX_RECIPES, local_git

IMAGE_ID = re.compile(r"sha256:[0-9a-f]{64}")
DATA_DIR = "/afterdev-data"
RUNTIME_ENV = frozenset({
    "PORT", "AFTERDEV_TEST_MODE", "PAYMENT_SINK_URL", "CLIENT_SMTP_HOST", "CLIENT_SMTP_PORT",
    "AGENCY_SMTP_HOST", "AGENCY_SMTP_PORT", "CLIENT_UPI_VPA", "AGENCY_UPI_VPA",
})
RECIPES = {
    "node-store-v1": (("package.json", "package-lock.json", "server.js"),
                      "npm ci --offline --ignore-scripts --no-audit --no-fund --cache=/app/.npm-cache",
                      ["node", "server.js"]),
    "python-store-v1": (("requirements.lock", "app.py"),
                        "python -m pip install --no-index --only-binary=:all: --require-hashes "
                        "--find-links=/app/wheelhouse -r requirements.lock",
                        ["python", "app.py"]),
}
LIMITS = ("--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--memory", "512m",
          "--cpus", "1", "--pids-limit", "128", "--read-only")

PROBE = """import errno, json, socket, time
from pathlib import Path

with socket.socket() as probe:
    probe.settimeout(2)
    route = probe.connect_ex(("192.0.2.1", 443))
if route not in (errno.ENETUNREACH, errno.EHOSTUNREACH, errno.EACCES, errno.EPERM):
    raise SystemExit("Sandbox egress was not blocked at the route")

boot = Path("/proc/sys/kernel/random/boot_id").read_text().strip()
kernel = Path("/proc/sys/kernel/osrelease").read_text().strip()
print(json.dumps({
    "clockDomainId": "linux:CLOCK_MONOTONIC:" + boot,
    "bootId": boot,
    "kernel": kernel,
    "implementation": "clock_gettime(CLOCK_MONOTONIC)",
    "monotonicNs": time.clock_gettime_ns(time.CLOCK_MONOTONIC),
    "egressBlocked": True,
}))
"""


class SandboxUnavailable(RuntimeError):
    def __init__(self, code):
        super().__init__(code)
        self.code = code


@dataclass(frozen=True)
class SandboxImage:
    digest: str
    commit: str
    recipe: str


class DockerProfile:
    def __init__(self, provider, image, network, volume, environment, clock):
        self._provider = provider
        self.image, self.network, self.volume = image, network, volume
        self.name = network + "-app"
        self._environment = environment.copy()
        self.clock = clock

    def _start(self):
        arguments = [*LIMITS, "--detach", "--name", self.name, "--network", self.network,
                     "--user", "65532:65532", "--dns", "127.0.0.1",
                     "--mount", self._provider._mount(self.volume), "--env", f"DATA_DIR={DATA_DIR}"]
        for key, value in sorted(self._environment.items()):
            arguments.extend(("--env", f"{key}={value}"))
        self._provider._docker("run", *arguments, "--pull=never", self.image.digest)

    def recreate(self):
        self._provider._docker("rm", "-f", "-v", self.name)
        self._start()

    def finish_clock(self):
        end = self._provider._probe(self.network)
        if end["clockDomainId"] != self.clock["clockDomainId"] or end["monotonicNs"] < self.clock["monotonicNs"]:
            raise SandboxUnavailable("LINUX_CLOCK_DOMAIN_CHANGED")
        return {"clockDomainId": end["clockDomainId"], "originNs": self.clock["monotonicNs"],
                "endNs": end["monotonicNs"], "kernel": end["kernel"], "implementation": end["implementation"]}


class DockerSandboxProvider:
    """Use operator-registered local Git sources and preloaded base image IDs."""

    def __init__(self, registry, base_images, *, work_root=None, command=subprocess.run):
        self.registry = registry
        if base_images.keys() - SANDBOX_RECIPES or any(not IMAGE_ID.fullmatch(value) for value in base_images.values()):
            raise ValueError("Sandbox bases must be preloaded, immutable Docker image IDs")
        self.base_images = base_images.copy()
        self._built_images = set()
        self.root = Path(work_root or Path(__file__).resolve().parents[1] / "runtime" / "sandbox").resolve()
        self.command = command
        self.host = "npipe:////./pipe/dockerDesktopLinuxEngine" if os.name == "nt" else "unix:///var/run/docker.sock"
        self.env = {key: value for key, value in os.environ.items() if key.casefold() in COMMAND_ENV}

    def _docker(self, *args, timeout=30, build=False):
        with self._temporary_workspace("docker-config") as directory:
            environ = {**self.env, "DOCKER_BUILDKIT": "0"} if build else self.env
            return self.command(["docker", "--config", str(directory), "--host", self.host, *args],
                                cwd=self.root, env=environ, capture_output=True, text=True,
                                encoding="utf-8", check=True, timeout=timeout).stdout.strip()

    @contextmanager
    def _temporary_workspace(self, prefix):
        self.root.mkdir(parents=True, exist_ok=True)
        directory = self.root / f"{prefix}-{uuid4().hex}"
        directory.mkdir(mode=0o777 if os.name == "nt" else 0o700)
        try:
            yield directory
        finally:
            if directory.resolve() != directory or directory.is_junction():
                raise ValueError("Sandbox workspace changed identity")
            shutil.rmtree(directory)

    def check_available(self):
        try:
            operating_system = self._docker("info", "--format", "{{.OSType}}", timeout=10)
        except (OSError, subprocess.SubprocessError) as exc:
            raise SandboxUnavailable("DOCKER_DAEMON_UNAVAILABLE") from exc
        if operating_system != "linux":
            raise SandboxUnavailable("DOCKER_LINUX_DAEMON_REQUIRED")

    def _base(self, recipe):
        base = self.base_images.get(recipe)
        if base is None:
            raise SandboxUnavailable("SANDBOX_BASE_NOT_PRELOADED")
        try:
            image = json.loads(self._docker("image", "inspect", base))[0]
        except subprocess.CalledProcessError as exc:
            raise SandboxUnavailable("SANDBOX_BASE_NOT_PRELOADED") from exc
        config = image["Config"]
        if image["Id"] != base or image["Os"] != "linux" or config.get("Volumes") or config.get("OnBuild"):
            raise SandboxUnavailable("SANDBOX_BASE_POLICY_VIOLATION")
        return base

    def _checkout(self, source, root):
        """Materialize the pinned Git tree without checkout hooks or workspace files."""
        commit = source.pinned_commit
        if not commit or not COMMIT.fullmatch(commit):
            raise ValueError("Source must be registered at a pinned Git commit")
        archive = root / "source.tar"
        local_git(source.location, "archive", "--format=tar", f"--output={archive}", commit, command=self.command)
        context = root / "context"
        context.mkdir()
        with tarfile.open(archive) as tar:
            entries = tar.getmembers()
            for member in entries:
                name = PurePosixPath(member.name)
                if (name.is_absolute() or not name.parts or "\\" in member.name
                        or any(part.casefold() in {"..", ".git"} or ":" in part or PureWindowsPath(part).is_reserved()
                               or part.endswith((".", " ")) for part in name.parts)
                        or not (member.isfile() or member.isdir())):
                    raise ValueError("Sandbox source contains an unsafe archive entry")
            tar.extractall(context, members=entries, filter="data")
        return commit, context

    def build(self, source_handle):
        source = self.registry.sources.get(source_handle)
        if source is None or source.recipe not in RECIPES or source.kind not in {"local", "git"}:
            raise ValueError("Select a registered sandbox source and recipe")
        self.check_available()
        base = self._base(source.recipe)
        files, install, entrypoint = RECIPES[source.recipe]
        with self._temporary_workspace("storefront") as root:
            commit, context = self._checkout(source, root)
            if not all((context / name).is_file() for name in files):
                raise ValueError("Recipe entry point or dependency lockfile is missing")
            # Git may contain a Dockerfile, but the builder runs only this fixed recipe.
            recipe = root / "Dockerfile"
            recipe.write_text(
                f"FROM {base}\nUSER 0\nWORKDIR /app\nCOPY . .\nRUN {install}\n"
                f"ENV DATA_DIR={DATA_DIR} PYTHONDONTWRITEBYTECODE=1\n"
                f"HEALTHCHECK NONE\nUSER 65532:65532\nENTRYPOINT {json.dumps(entrypoint)}\nCMD []\n",
                encoding="utf-8",
            )
            iid = root / "image.id"
            self._docker("build", "--no-cache=false", "--pull=false", "--network=none", "--force-rm",
                         "--file", str(recipe), "--iidfile", str(iid), str(context), timeout=900, build=True)
            image_id = iid.read_text(encoding="ascii").strip()
            if not IMAGE_ID.fullmatch(image_id):
                raise SandboxUnavailable("SANDBOX_IMAGE_ID_INVALID")
            image = SandboxImage(image_id, commit, source.recipe)
            self._built_images.add(image)
            return image

    @staticmethod
    def _mount(volume):
        return f"type=volume,src={volume},dst={DATA_DIR},volume-nocopy"

    def _probe(self, network):
        base = self._base("python-store-v1")
        try:
            metadata = json.loads(self._docker("run", "--rm", *LIMITS, "--network", network, "--dns", "127.0.0.1",
                                               "--user", "65532:65532", "--pull=never", "--entrypoint", "python",
                                               base, "-I", "-c", PROBE))
            if (metadata["egressBlocked"] is not True or type(metadata["monotonicNs"]) is not int
                    or metadata["clockDomainId"] != "linux:CLOCK_MONOTONIC:" + metadata["bootId"]):
                raise ValueError("Invalid probe metadata")
            return metadata
        except (KeyError, TypeError, ValueError, subprocess.SubprocessError) as exc:
            raise SandboxUnavailable("SANDBOX_PROBE_FAILED") from exc

    def _remove_app(self, name):
        try:
            self._docker("rm", "-f", "-v", name)
        except subprocess.CalledProcessError as exc:
            if "No such container:" not in (exc.stderr or ""):
                raise

    @contextmanager
    def profile(self, image, *, environment=None):
        environment = dict(environment or {})
        if (not isinstance(image, SandboxImage) or image not in self._built_images
                or environment.keys() - RUNTIME_ENV or not all(isinstance(value, str) and "\0" not in value
                                                               for value in environment.values())):
            raise ValueError("Invalid sandbox image or runtime environment")
        self.check_available()
        network = "afterdev-" + uuid4().hex
        volume = network + "-data"
        with ExitStack() as cleanup:
            self._docker("network", "create", "--driver", "bridge", "--internal", "--ipv6=false", "--opt",
                         "com.docker.network.bridge.gateway_mode_ipv4=isolated", network)
            cleanup.callback(self._docker, "network", "rm", network)
            clock = self._probe(network)
            self._docker("volume", "create", "--driver", "local", volume)
            cleanup.callback(self._docker, "volume", "rm", volume)
            # Initialize permissions with a trusted base and no source tree or network.
            self._docker("run", "--rm", *LIMITS, "--network", "none", "--mount", self._mount(volume),
                         "--pull=never", "--user", "0:0", "--entrypoint", "chmod", self._base("python-store-v1"),
                         "0777", DATA_DIR)
            profile = DockerProfile(self, image, network, volume, environment, clock)
            cleanup.callback(self._remove_app, profile.name)
            profile._start()
            yield profile

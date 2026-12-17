"""Check the local Linux Docker sandbox, optionally with a synthetic container run."""

import argparse
import json
import os
import shutil
import subprocess
import sys
from uuid import uuid4

from ..execution.sandbox import DATA_DIR, IMAGE_ID, DockerSandboxProvider, SandboxUnavailable
from ..intake.registry import Registry, Source, local_git
from ._workspace import WORK_ROOT, scratch_directory

BASE_ENV = {"node-store-v1": "AFTERDEV_NODE_BASE_IMAGE", "python-store-v1": "AFTERDEV_PYTHON_BASE_IMAGE"}
ERRORS = (OSError, subprocess.SubprocessError, ValueError, KeyError, IndexError, TypeError)
WRITE_MARKER = """
import errno, sys
from pathlib import Path

try:
    Path('/tmp/afterdev-preflight-' + sys.argv[2]).write_text(sys.argv[2])
except OSError as exc:
    if exc.errno != errno.EROFS:
        raise
else:
    raise SystemExit('Unexpected writable root filesystem')
Path(sys.argv[1]).write_text(sys.argv[2], encoding='ascii')
"""
READ_MARKER = "from pathlib import Path; import sys; print(Path(sys.argv[1]).read_text(encoding='ascii'))"


def wsl_text(raw):
    if raw.startswith((b"\xff\xfe", b"\xfe\xff")):
        return raw.decode("utf-16", errors="replace")
    if b"\0" in raw:
        return raw.decode("utf-16-le", errors="replace")
    return raw.decode("utf-8-sig", errors="replace")


def wsl_status():
    if sys.platform != "win32":
        return {"status": "NOT_APPLICABLE", "distros": []}
    executable = shutil.which("wsl")
    if executable is None:
        return {"status": "WSL_CLI_MISSING", "distros": []}
    distros = []
    for mode in ("--quiet", "--verbose"):
        try:
            completed = subprocess.run([executable, "--list", mode], capture_output=True, timeout=10, check=True)
        except (OSError, subprocess.SubprocessError) as exc:
            report = {"status": "WSL_LIST_UNAVAILABLE", "distros": distros, "failedCommand": ["wsl", "--list", mode],
                      "error": type(exc).__name__}
            if isinstance(exc, subprocess.CalledProcessError):
                report["exitCode"] = exc.returncode
                report["detail"] = wsl_text(exc.stderr or exc.stdout or b"").strip()[:1000]
            return report
        lines = wsl_text(completed.stdout).splitlines()
        if mode == "--quiet":
            distros = [{"name": line.strip()} for line in lines if line.strip()]
        else:
            for distro in distros:
                for line in lines:
                    entry = line.lstrip(" *")
                    name = distro["name"]
                    if entry.startswith(name) and entry[len(name):len(name) + 1].isspace():
                        fields = entry[len(name):].strip().rsplit(maxsplit=1)
                        if len(fields) == 2 and fields[1] in {"1", "2"}:
                            distro.update(state=fields[0], version=int(fields[1]))
                            break
    if any(distro.get("version") == 2 for distro in distros):
        status = "WSL2_PRESENT"
    elif any("version" not in distro for distro in distros):
        status = "WSL_VERSION_UNCONFIRMED"
    else:
        status = "NO_WSL2_DISTRO"
    return {"status": status, "distros": distros}


def startup_steps(host):
    verify = f'docker --host "{host}" info --format "{{{{.OSType}}}}"'
    if sys.platform == "win32":
        return [
            "Open Docker Desktop from the Windows Start menu. Install Docker Desktop first if it is absent.",
            "In Settings > General, enable Use the WSL 2 based engine and apply changes. Use Switch to Linux containers from the Docker tray menu if offered.",
            "Wait until Docker Desktop shows the engine is running. If Docker reports a WSL update is needed, run `wsl --update` in PowerShell and restart Docker Desktop.",
            f"Run `{verify}` in PowerShell and confirm it prints `linux`.",
            "Rerun `python -B -m Project.runner.tools.sandbox_preflight --json`.",
        ]
    return [
        "Install Docker Engine if it is absent. On a systemd host start it with `sudo systemctl start docker`.",
        f"Run `{verify}` with an account authorized for the local Docker socket and confirm it prints `linux`.",
        "Rerun `python -B -m Project.runner.tools.sandbox_preflight --json`.",
    ]


def container_state(provider, profile):
    state, = json.loads(provider._docker("container", "inspect", profile.name))
    mount, = state["Mounts"]
    if (state["HostConfig"]["ReadonlyRootfs"] is not True or mount["Type"] != "volume"
            or mount["Name"] != profile.volume or mount["Destination"] != DATA_DIR or mount["RW"] is not True):
        raise SandboxUnavailable("SELF_TEST_VOLUME_POLICY_FAILED")
    return state["Id"]


def live_self_test(provider, root):
    source = root / "source"
    source.mkdir()
    marker = uuid4().hex
    # Unique contents give this rehearsal its own image ID for targeted cleanup.
    (source / "app.py").write_text(f"# Preflight {marker}\nimport threading\nthreading.Event().wait()\n", encoding="utf-8")
    (source / "requirements.lock").touch()
    local_git(str(source), "init", "--template=")
    local_git(str(source), "add", "--", "app.py", "requirements.lock")
    local_git(str(source), "-c", "user.name=AfterDev Preflight", "-c", "user.email=preflight@example.test",
              "-c", "commit.gpgsign=false", "commit", "-m", "Synthetic sandbox preflight")
    commit = local_git(str(source), "rev-parse", "HEAD")
    subject = Source("preflight", "git", commit, "python-store-v1", location=str(source))
    provider.registry.register(subject)
    image = provider.build(subject.handle)
    try:
        with provider.profile(image) as profile:
            network, = json.loads(provider._docker("network", "inspect", profile.network))
            if network["Internal"] is not True or profile.clock["egressBlocked"] is not True:
                raise SandboxUnavailable("SELF_TEST_EGRESS_POLICY_FAILED")
            old_id = container_state(provider, profile)
            path = DATA_DIR + "/preflight-marker"
            provider._docker("exec", profile.name, "python", "-I", "-B", "-c", WRITE_MARKER, path, marker)
            profile.recreate()
            new_id = container_state(provider, profile)
            observed = provider._docker("exec", profile.name, "python", "-I", "-B", "-c", READ_MARKER, path)
            if old_id == new_id or observed != marker:
                raise SandboxUnavailable("SELF_TEST_RECREATE_FAILED")
            clock = profile.finish_clock()
    finally:
        provider._docker("image", "rm", image.digest)
    return {"status": "PASS", "buildImageId": image.digest, "sourceCommit": image.commit,
            "internalNetwork": True, "egressBlocked": True, "containerRecreated": True,
            "readOnlyRootfs": True, "volumeOnlyPersistence": True, "clock": clock}


def check_sandbox(base_ids, *, live=False, docker_command=subprocess.run):
    docker = shutil.which("docker")
    report = {"version": 1, "dockerCli": {"present": docker is not None}, "wsl": wsl_status(),
              "baseImages": {recipe: {"imageId": base_ids.get(recipe),
                                      "status": "NOT_CHECKED" if recipe in base_ids else "NOT_CONFIGURED"}
                             for recipe in BASE_ENV},
              "liveSelfTest": {"status": "NOT_RUN" if live else "NOT_REQUESTED"}, "remediation": []}
    stage = "PREFLIGHT_WORKSPACE_FAILED"
    try:
        with scratch_directory(WORK_ROOT, "sandbox-preflight") as root:
            valid = {recipe: image_id for recipe, image_id in base_ids.items() if IMAGE_ID.fullmatch(image_id)}
            provider = DockerSandboxProvider(Registry(), valid, work_root=root / "sandbox", command=docker_command)
            report["daemon"] = {"host": provider.host, "status": "NOT_CHECKED"}
            try:
                if docker is None:
                    raise SandboxUnavailable("DOCKER_DAEMON_UNAVAILABLE")
                provider.check_available()
            except SandboxUnavailable as exc:
                report["status"] = report["daemon"]["status"] = exc.code
                report["remediation"] = startup_steps(provider.host)
                cause = exc.__cause__
                if cause is not None:
                    detail = (getattr(cause, "stderr", None) or str(cause)).strip()[-2000:]
                    report["daemon"].update(error=type(cause).__name__, detail=detail)
                    if "access is denied" in detail.casefold() or "permission denied" in detail.casefold():
                        report["remediation"].insert(0, "The current session was denied access to the Docker endpoint. Run the same preflight from your authorized Docker operator session.")
                return report
            report["daemon"]["status"] = "LINUX_DAEMON_REACHABLE"
            stage = "SANDBOX_BASE_INSPECTION_FAILED"
            for recipe in base_ids:
                status = "INVALID_IMAGE_ID"
                if recipe in valid:
                    try:
                        provider._base(recipe)
                        status = "PRELOADED"
                    except SandboxUnavailable as exc:
                        status = exc.code
                report["baseImages"][recipe]["status"] = status
            report["status"] = "READY"
            if live:
                base = report["baseImages"]["python-store-v1"]
                if base["status"] != "PRELOADED":
                    report["status"] = "LIVE_SELF_TEST_BLOCKED"
                    report["liveSelfTest"] = {"status": "BLOCKED", "reason": base["status"]}
                    report["remediation"] = ["Set AFTERDEV_PYTHON_BASE_IMAGE or --python-base-image to the full sha256 image ID of an approved preloaded Linux Python base with pip."]
                else:
                    stage = "LIVE_SELF_TEST_FAILED"
                    report["liveSelfTest"] = live_self_test(provider, root)
            if report["status"] == "READY" and any(check["status"] not in {"PRELOADED", "NOT_CONFIGURED"}
                                                   for check in report["baseImages"].values()):
                report["status"] = "BASE_IMAGE_CHECK_FAILED"
            stage = "PREFLIGHT_WORKSPACE_CLEANUP_FAILED"
    except (SandboxUnavailable, *ERRORS) as exc:
        report["status"] = stage
        details = {"status": "FAILED", "reason": getattr(exc, "code", type(exc).__name__)}
        if isinstance(exc, subprocess.CalledProcessError):
            details["exitCode"] = exc.returncode
            details["stderr"] = (exc.stderr or "").strip()[-2000:]
        if stage == "LIVE_SELF_TEST_FAILED":
            report["liveSelfTest"] = details
        else:
            report["error"] = details
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--json", action="store_true")
    parser.add_argument("--live-self-test", action="store_true")
    parser.add_argument("--node-base-image", default=os.getenv(BASE_ENV["node-store-v1"]))
    parser.add_argument("--python-base-image", default=os.getenv(BASE_ENV["python-store-v1"]))
    args = parser.parse_args(argv)
    bases = {recipe: image_id for recipe, image_id in (("node-store-v1", args.node_base_image),
                                                      ("python-store-v1", args.python_base_image))
             if image_id is not None}
    report = check_sandbox(bases, live=args.live_self_test)
    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(f'Docker sandbox preflight {report["status"]}')
        print(f'Docker CLI {"present" if report["dockerCli"]["present"] else "missing"}. WSL {report["wsl"]["status"]}.')
        for recipe, check in report["baseImages"].items():
            print(f'{recipe} {check["status"]}')
        print(f'Live self-test {report["liveSelfTest"]["status"]}')
        for number, step in enumerate(report["remediation"], 1):
            print(f"{number}. {step}")
    return 0 if report["status"] == "READY" else 1


if __name__ == "__main__":
    sys.exit(main())

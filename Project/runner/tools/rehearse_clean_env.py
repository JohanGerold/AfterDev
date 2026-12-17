"""Record a same-host R-04 startup, stop, reset, and restart rehearsal."""

import argparse
import http.client
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import sys
import sysconfig
import time
from contextlib import contextmanager
from pathlib import Path

from ..execution.canonical import PROJECT, utc_now
from ._workspace import WORK_ROOT, scratch_directory

HOST = "127.0.0.1"
REPO = PROJECT.parent
INVENTORY = """
import importlib.metadata as metadata, json, re, sys

names = {re.sub(r'[-_.]+', '-', dist.metadata['Name']).lower()
         for dist in metadata.distributions() if dist.metadata['Name']}
print(json.dumps({'version': sys.version.split()[0], 'executable': sys.executable,
                  'prefix': sys.prefix, 'basePrefix': sys.base_prefix,
                  'packages': {name: metadata.version(name) for name in sorted(names)}}))
"""


class RehearsalError(RuntimeError):
    pass


def require(condition, message):
    if not condition:
        raise RehearsalError(message)


@contextmanager
def command_record(report, argv, phase):
    record = {"phase": phase, "argv": argv, "cwd": str(REPO), "startedUtc": utc_now(), "returnCode": None}
    report["commands"].append(record)
    started = time.monotonic()
    try:
        yield record
    finally:
        record["durationSeconds"] = round(time.monotonic() - started, 4)


def run_command(report, argv, phase, env, timeout):
    with command_record(report, argv, phase) as record:
        completed = subprocess.run(argv, cwd=REPO, env=env, capture_output=True, encoding="utf-8",
                                   errors="replace", timeout=timeout)
        record["returnCode"] = completed.returncode
        if completed.returncode != 0:
            raise RehearsalError(f"{phase} exited with {completed.returncode}. {completed.stderr.strip()[-2000:]}")
        return completed.stdout


def select_python(report, root, env, fresh_venv):
    executable = sys.executable
    if fresh_venv:
        venv = root / "venv"
        run_command(report, [executable, "-B", "-m", "venv", "--system-site-packages", "--without-pip", str(venv)],
                    "create-venv", env, 120)
        executable = str(venv / ("Scripts/python.exe" if os.name == "nt" else "bin/python"))
        if sys.prefix != sys.base_prefix:
            # venv uses the base interpreter. Make the documented setup's installed packages visible as well.
            sites = sorted({sysconfig.get_path(kind) for kind in ("purelib", "platlib")})
            child_site = run_command(report, [executable, "-B", "-c", "import sysconfig; print(sysconfig.get_path('purelib'))"],
                                     "locate-venv-site-packages", env, 30).strip()
            site = Path(child_site).resolve()
            require(site.is_relative_to(venv.resolve()), "The new interpreter's package directory is outside the fresh venv")
            (site / "afterdev-rehearsal.pth").write_text("\n".join(sites) + "\n", encoding="utf-8")
            report.update(dependencySource="current_venv_and_system_site_packages", inheritedPackageDirectories=sites)
    inventory = run_command(report, [executable, "-B", "-c", INVENTORY], "inventory", env, 30)
    info = json.loads(inventory)
    report["installedPackages"] = info.pop("packages")
    report["python"] = info
    if fresh_venv:
        require(Path(info["prefix"]) == venv and info["prefix"] != info["basePrefix"], "Fresh venv was not active")
    return executable


def port_released(port, psutil):
    try:
        connections = psutil.net_connections(kind="tcp4")
    except psutil.AccessDenied:
        # Some platforms restrict a system-wide census. Check loopback directly before rebinding.
        with socket.socket() as probe:
            probe.settimeout(0.25)
            if probe.connect_ex((HOST, port)) == 0:
                return False
    else:
        if any(conn.status == psutil.CONN_LISTEN and conn.laddr.port == port and conn.laddr.ip in {HOST, "0.0.0.0"}
               for conn in connections):
            return False
    try:
        with socket.socket() as listener:
            listener.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            listener.bind((HOST, port))
    except OSError:
        return False
    return True


@contextmanager
def serve(report, executable, runtime, env, phase):
    import psutil

    argv = [executable, "-B", "-m", "Project.runner.api.run_server", "--runtime-dir", str(runtime),
            "--port", "0", "--stop-on-stdin-eof"]
    log = runtime.parent / f"{phase}.log"
    instance = {"phase": phase, "host": HOST, "port": None, "cleanStop": False}
    report["servers"].append(instance)
    with command_record(report, argv, phase) as command, log.open("wb") as output:
        server = subprocess.Popen(argv, cwd=REPO, env=env, stdin=subprocess.PIPE, stdout=output,
                                  stderr=subprocess.STDOUT)
        instance["pid"] = server.pid
        tracked = set()
        port = None
        forced = False

        def census():
            if server.poll() is None:
                try:
                    tracked.update(psutil.Process(server.pid).children(recursive=True))
                except psutil.NoSuchProcess:
                    pass

        try:
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline and server.poll() is None:
                census()
                for pid in {server.pid, *(child.pid for child in tracked if child.is_running())}:
                    try:
                        connections = psutil.Process(pid).net_connections(kind="tcp4")
                    except psutil.NoSuchProcess:
                        continue
                    listeners = [item.laddr.port for item in connections
                                 if item.status == psutil.CONN_LISTEN and item.laddr.ip == HOST]
                    if listeners:
                        port, = listeners
                        break
                if port is not None:
                    instance["port"] = port
                    break
                time.sleep(0.05)
            require(port is not None, f"{phase} failed to start on loopback. "
                    + log.read_text(encoding="utf-8", errors="replace")[-2000:])
            yield port
        finally:
            try:
                census()
            finally:
                server.stdin.close()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    forced = True
                    server.kill()
                    server.wait(timeout=5)
            leaked = [child for child in tracked if child.is_running()]
            for child in leaked:
                try:
                    child.kill()
                except psutil.NoSuchProcess:
                    pass
            _, survivors = psutil.wait_procs(leaked, timeout=5)
            command["returnCode"] = server.returncode
            instance.update(forcedStop=forced, exitCode=server.returncode,
                            descendants=[child.pid for child in sorted(tracked, key=lambda child: child.pid)],
                            leakedPids=sorted(child.pid for child in leaked),
                            survivingPids=sorted(child.pid for child in survivors),
                            portReleased=port is not None and port_released(port, psutil))
            graceful = "Application shutdown complete" in log.read_text(encoding="utf-8", errors="replace")
            instance["cleanStop"] = (not forced and not leaked and server.returncode == 0
                                     and instance["portReleased"] and graceful)
            if not instance["cleanStop"]:
                report["friction"].append(f"{phase} did not demonstrate clean shutdown and port release")


def request(report, port, phase, method, path, expected_status, bearer=None):
    event = {"phase": phase, "method": method, "path": path, "expectedStatus": expected_status, "status": None}
    report["httpChecks"].append(event)
    started = time.monotonic()
    connection = http.client.HTTPConnection(HOST, port, timeout=5)
    try:
        headers = {"Authorization": f"Bearer {bearer}"} if bearer else {}
        connection.request(method, path, headers=headers)
        response = connection.getresponse()
        event["status"] = response.status
        require(response.status == expected_status, f"{phase} {method} {path} returned {response.status}")
        return response.read()
    finally:
        connection.close()
        event["durationSeconds"] = round(time.monotonic() - started, 4)


def check_pages_and_create(report, port, phase):
    for path in ("/", "/check.html"):
        page = request(report, port, phase, "GET", path, 200)
        require(re.search(rb"<title>[^<]*AfterDev[^<]*</title>", page) is not None, f"Unexpected AfterDev page at {path}")
    rules = request(report, port, phase, "GET", "/api/v1/spec/verdict-map", 200)
    require(rules == (PROJECT / "spec" / "verdict-map.v1.json").read_bytes(), "Verdict map differs from the delivered file")
    check = json.loads(request(report, port, phase, "POST", "/api/v1/checks", 201))
    require(all(isinstance(check.get(field), str) and check[field] for field in ("id", "handoverId", "buyerToken")),
            "Check creation did not return the required synthetic identifiers and credential")
    return check


def exercise(report, root, fresh_venv):
    env = {key: value for key, value in os.environ.items() if not key.upper().startswith("PYTHON")}
    env["PYTHONUTF8"] = "1"
    executable = select_python(report, root, env, fresh_venv)
    runtime = root / "runtime"
    runtime.mkdir()
    require(not any(runtime.iterdir()), "Initial runtime directory is not empty")
    with serve(report, executable, runtime, env, "initial") as port:
        first = check_pages_and_create(report, port, "initial")
        old_check_path = f"/api/v1/checks/{first['id']}"
        request(report, port, "initial", "GET", old_check_path, 200, first["buyerToken"])
    require(report["servers"][-1]["cleanStop"], "Initial server stop did not pass")
    require((runtime / "jobs.sqlite3").is_file(), "Initial startup produced no runtime database")
    started = time.monotonic()
    shutil.rmtree(runtime)
    report["runtimeReset"]["removed"] = not runtime.exists()
    runtime.mkdir()
    report["runtimeReset"].update(emptyBeforeRestart=not any(runtime.iterdir()),
                                  durationSeconds=round(time.monotonic() - started, 4))
    require(report["runtimeReset"]["removed"] and report["runtimeReset"]["emptyBeforeRestart"], "Runtime reset failed")
    with serve(report, executable, runtime, env, "after-reset") as port:
        request(report, port, "after-reset", "GET", old_check_path, 401, first["buyerToken"])
        report["oldTokenStatusAfterReset"] = 401
        second = check_pages_and_create(report, port, "after-reset")
        require(second["id"] != first["id"], "Runtime reset reused the previous check ID")
    require(report["servers"][-1]["cleanStop"], "Restarted server stop did not pass")
    require((runtime / "jobs.sqlite3").is_file(), "Restart produced no fresh runtime database")


def rehearse(fresh_venv=False):
    started = time.monotonic()
    report = {
        "version": 1, "criterion": "R-04", "scope": "same_host_isolated_rehearsal",
        "evidenceKind": "automated_supporting_evidence", "status": "FAILED", "startedUtc": utc_now(),
        "platform": {"description": platform.platform(), "system": platform.system(), "machine": platform.machine()},
        "pythonMode": "fresh_venv" if fresh_venv else "reuse_current_python",
        "dependencySource": "system_site_packages" if fresh_venv else "current_interpreter",
        "python": None, "installedPackages": {}, "commands": [], "httpChecks": [], "servers": [], "friction": [],
        "runtimeReset": {"removed": False, "emptyBeforeRestart": False}, "oldTokenStatusAfterReset": None,
        "workspaceRemoved": False,
    }
    root = None
    try:
        with scratch_directory(WORK_ROOT, "r04-rehearsal") as root:
            exercise(report, root, fresh_venv)
        report["status"] = "REHEARSAL_SUCCEEDED"
    except (ImportError, OSError, subprocess.SubprocessError, http.client.HTTPException, ValueError, RehearsalError) as exc:
        report["friction"].append(f"{type(exc).__name__}: {exc}")
    report["workspaceRemoved"] = root is not None and not root.exists()
    report["finishedUtc"] = utc_now()
    report["durationSeconds"] = round(time.monotonic() - started, 4)
    return report


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    environments = parser.add_mutually_exclusive_group()
    environments.add_argument("--reuse-current-python", action="store_true", help="Use the current Python (default).")
    environments.add_argument("--fresh-venv", action="store_true", help="Create a fresh venv with system packages.")
    parser.add_argument("--output", type=Path, help="Write JSON evidence to this path, or to stdout by default.")
    args = parser.parse_args(argv)
    report = rehearse(args.fresh_venv)
    if args.output:
        try:
            args.output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        except OSError as exc:
            report["status"] = "FAILED"
            report["friction"].append(f"Unable to write evidence: {exc}")
            print(json.dumps(report, indent=2))
    else:
        print(json.dumps(report, indent=2))
    return 0 if report["status"] == "REHEARSAL_SUCCEEDED" else 1


if __name__ == "__main__":
    sys.exit(main())

import http.client
import json
import shutil
import socket
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import psutil


REPO = Path(__file__).resolve().parents[3]
HOST = "127.0.0.1"

# EOF lets the parent request a graceful Uvicorn shutdown on Windows and POSIX.
SERVE = """
import sys
import threading

import uvicorn

from Project.runner.api.app import create_app

server = uvicorn.Server(uvicorn.Config(create_app(sys.argv[1]), host='127.0.0.1', port=0, access_log=False))

def stop_on_eof():
    sys.stdin.read()
    server.should_exit = True

threading.Thread(target=stop_on_eof, daemon=True).start()
server.run()
"""


@contextmanager
def serve(runtime, log):
    with log.open("wb") as output:
        with subprocess.Popen([sys.executable, "-B", "-c", SERVE, str(runtime)], cwd=REPO,
                              stdin=subprocess.PIPE, stdout=output, stderr=subprocess.STDOUT) as server:
            process = psutil.Process(server.pid)
            port = None
            descendants = []
            try:
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline and server.poll() is None:
                    listeners = [conn.laddr.port for conn in process.net_connections(kind="tcp4")
                                 if conn.status == psutil.CONN_LISTEN and conn.laddr.ip == HOST]
                    if listeners:
                        port, = listeners
                        break
                    time.sleep(0.05)
                assert port is not None, log.read_text(encoding="utf-8", errors="replace")
                yield port
            finally:
                if server.poll() is None:
                    descendants = process.children(recursive=True)
                server.stdin.close()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)
                    raise
                finally:
                    leaked = [child for child in descendants if child.is_running()]
                    for child in leaked:
                        child.kill()
                    psutil.wait_procs(leaked, timeout=5)
                assert not leaked, f"Surviving server descendants: {[child.pid for child in leaked]}"
                assert not process.is_running()
                diagnostics = log.read_text(encoding="utf-8", errors="replace")
                assert server.returncode == 0 and "Application shutdown complete" in diagnostics, diagnostics
                if port is not None:
                    with socket.socket() as connection:
                        connection.settimeout(1)
                        assert connection.connect_ex((HOST, port)) != 0


def request(port, method, path, status, headers=None):
    connection = http.client.HTTPConnection(HOST, port, timeout=5)
    try:
        connection.request(method, path, headers=headers or {})
        response = connection.getresponse()
        assert response.status == status, (path, response.status)
        return response.read()
    finally:
        connection.close()


def verify_pages_and_create_check(port):
    assert b"<title>AfterDev" in request(port, "GET", "/", 200)
    assert b"AfterDev</title>" in request(port, "GET", "/check.html", 200)
    verdict_map = REPO / "Project" / "spec" / "verdict-map.v1.json"
    assert request(port, "GET", "/api/v1/spec/verdict-map", 200) == verdict_map.read_bytes()
    check = json.loads(request(port, "POST", "/api/v1/checks", 201))
    assert check["id"] and check["handoverId"] and check["buyerToken"]
    return check


def test_clean_start_stop_reset_and_restart(evidence_root):
    runtime = evidence_root / "clean-setup" / "runtime"
    runtime.mkdir(parents=True)
    assert not list(runtime.iterdir())
    with serve(runtime, runtime.parent / "first.log") as port:
        first = verify_pages_and_create_check(port)
        first_url = f"/api/v1/checks/{first['id']}"
        first_bearer = {"Authorization": f"Bearer {first['buyerToken']}"}
        request(port, "GET", first_url, 200, first_bearer)
    assert (runtime / "jobs.sqlite3").is_file()

    shutil.rmtree(runtime)
    assert not runtime.exists()
    with serve(runtime, runtime.parent / "restart.log") as port:
        request(port, "GET", first_url, 401, first_bearer)
        second = verify_pages_and_create_check(port)
        assert second["id"] != first["id"]
    assert (runtime / "jobs.sqlite3").is_file()

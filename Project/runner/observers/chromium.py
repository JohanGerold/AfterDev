"""Chromium DevTools screenshot path for hosts with a local browser."""
import base64
import errno
import json
import os
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

import websocket

from ..execution.canonical import PROJECT
from .storage_reader import scratch_directory

HOST_RESOLVER_RULES = "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1"
CAPTURE_LOCK = PROJECT / "runner" / "runtime" / "chromium-capture.lock"
CAPTURE_QUEUE_TIMEOUT = 120
CAPTURE_RPC_TIMEOUT = 220

if os.name == "nt":
    import msvcrt
else:
    import fcntl


class StartupError(RuntimeError):
    """The browser did not open a DevTools endpoint."""


@contextmanager
def capture_slot():
    # Keep the lock file in place so all observers lock the same file across runs.
    CAPTURE_LOCK.parent.mkdir(parents=True, exist_ok=True)
    deadline = time.monotonic() + CAPTURE_QUEUE_TIMEOUT
    with CAPTURE_LOCK.open("a+b", buffering=0) as lock:
        lock.seek(0)
        while True:
            try:
                if os.name == "nt":
                    msvcrt.locking(lock.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except OSError as exc:
                if exc.errno not in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                    raise
                if time.monotonic() >= deadline:
                    raise TimeoutError("Timed out waiting for the Chromium capture slot") from exc
                time.sleep(0.05)
        try:
            yield
        finally:
            if os.name == "nt":
                msvcrt.locking(lock.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(lock, fcntl.LOCK_UN)


def remove_profile(profile):
    deadline = time.monotonic() + 3
    while True:
        try:
            shutil.rmtree(profile)
            return
        except (PermissionError, FileNotFoundError):
            # Windows Chromium helpers can finish closing profile handles after the browser exits.
            if not profile.exists():
                return
            if os.name != "nt" or time.monotonic() >= deadline:
                raise
            time.sleep(0.05)


def executable():
    configured = os.environ.get("AFTERDEV_CHROMIUM")
    if configured:
        if not Path(configured).is_file():
            raise RuntimeError("AFTERDEV_CHROMIUM does not point to a browser executable")
        return configured
    candidates = [shutil.which(name) for name in (
        "chromium", "chromium-browser", "google-chrome", "chrome", "microsoft-edge", "msedge",
    )]
    if sys.platform == "win32":
        for location in ("ProgramFiles", "ProgramFiles(x86)", "LOCALAPPDATA"):
            if directory := os.environ.get(location):
                candidates.extend(Path(directory) / path for path in (
                    "Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe",
                    "Chromium/Application/chrome.exe",
                ))
    elif sys.platform == "darwin":
        candidates.extend(f"/Applications/{name}.app/Contents/MacOS/{name}"
                          for name in ("Google Chrome", "Microsoft Edge", "Chromium"))
    return next((path for path in candidates if path and Path(path).is_file()), None)


class DevTools:
    def __init__(self, address):
        self.socket = websocket.create_connection(address, suppress_origin=True, timeout=5, http_proxy_host=None)
        self.sequence = 0

    def send(self, method, params=None, session=None):
        self.sequence += 1
        message = {"id": self.sequence, "method": method, "params": params or {}}
        if session:
            message["sessionId"] = session
        self.socket.send(json.dumps(message))
        while True:
            reply = json.loads(self.socket.recv())
            if reply.get("id") == self.sequence:
                if "error" in reply:
                    raise RuntimeError(reply["error"]["message"])
                return reply["result"]


def screenshot(url, scratch, *, binary=None):
    binary = binary or executable()
    if not binary:
        raise RuntimeError("Chromium unavailable")
    with capture_slot():
        try:
            return capture(url, scratch, binary)
        except StartupError:
            # A fresh profile avoids reusing partial Chromium startup state.
            return capture(url, scratch, binary)


def capture(url, scratch, binary):
    with (scratch_directory(scratch, cleanup=remove_profile) as profile,
          (profile / "browser-stderr.log").open("w+b") as stderr):
        browser = subprocess.Popen(
            [binary, "--headless=new", "--disable-gpu", "--disable-background-networking",
             "--disable-component-update", "--disable-default-apps", "--disable-extensions", "--disable-sync",
             "--no-first-run", "--no-default-browser-check", "--no-proxy-server",
             HOST_RESOLVER_RULES,
             "--remote-debugging-port=0", "--window-size=800,700", f"--user-data-dir={profile}", "about:blank"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=stderr,
        )
        tools = None
        ready = False
        try:
            active_port = Path(profile) / "DevToolsActivePort"
            deadline = time.monotonic() + 8
            while True:
                try:
                    endpoint_lines = active_port.read_text(encoding="ascii").splitlines()
                except FileNotFoundError:
                    endpoint_lines = []
                if (len(endpoint_lines) >= 2 and endpoint_lines[0].isdigit()
                        and endpoint_lines[1].startswith("/devtools/browser/")):
                    break
                if browser.poll() is not None or time.monotonic() >= deadline:
                    stderr.seek(0)
                    diagnostic = stderr.read(4096).decode(errors="replace").strip()
                    raise StartupError(f"Chromium did not start (exit {browser.returncode}): {diagnostic}")
                time.sleep(0.05)
            port, endpoint = endpoint_lines[:2]
            tools = DevTools(f"ws://127.0.0.1:{port}{endpoint}")
            target = tools.send("Target.createTarget", {"url": "about:blank"})["targetId"]
            session = tools.send("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
            tools.send("Emulation.setDeviceMetricsOverride", {
                "width": 800, "height": 700, "deviceScaleFactor": 1, "mobile": False,
            }, session)
            tools.send("Network.enable", session=session)
            tools.send("Network.setBlockedURLs", {"urls": ["https://*"]}, session)
            ready = True
            loading = tools.send("Page.navigate", {"url": url}, session)
            if loading.get("errorText"):
                raise RuntimeError(f"Checkout did not load: {loading['errorText']}")
            expression = """(() => {
              if (document.readyState !== 'complete' || location.href === 'about:blank') return null;
              const status = performance.getEntriesByType('navigation')[0]?.responseStatus;
              if (status >= 400) return {httpError: true};
              const node = document.querySelector('#payment-qr, img[alt*="qr" i], canvas[aria-label*="qr" i]');
              if (!node) return {};
              const r = node.getBoundingClientRect();
              return {x:r.x + scrollX,y:r.y + scrollY,width:r.width,height:r.height,scale:1};
            })()"""
            deadline = time.monotonic() + 8
            while True:
                clip = tools.send("Runtime.evaluate", {"expression": expression, "returnByValue": True}, session)["result"].get("value")
                if clip is not None:
                    break
                if time.monotonic() >= deadline:
                    raise RuntimeError("Checkout did not finish loading")
                time.sleep(0.05)
            if clip.get("httpError"):
                raise RuntimeError("Checkout returned an HTTP error")
            present = bool(clip and clip["width"] > 0 and clip["height"] > 0)
            params = {"format": "png", "clip": clip} if present else {"format": "png"}
            data = tools.send("Page.captureScreenshot", params, session)["data"]
            return base64.b64decode(data), present
        except (websocket.WebSocketException, ConnectionError, TimeoutError) as exc:
            if not ready:
                raise StartupError("Chromium DevTools connection failed during startup") from exc
            raise RuntimeError("Chromium screenshot failed") from exc
        finally:
            try:
                if tools:
                    tools.send("Browser.close")
            except (OSError, websocket.WebSocketException, RuntimeError):
                pass
            finally:
                if tools:
                    tools.socket.close()
                try:
                    browser.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    browser.kill()
                    browser.wait(timeout=3)

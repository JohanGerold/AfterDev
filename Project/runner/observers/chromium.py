"""Chromium DevTools screenshot path for hosts with a local browser."""
import base64
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

import websocket

from .storage_reader import scratch_directory

HOST_RESOLVER_RULES = "--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1"


class StartupError(RuntimeError):
    """The browser did not open a DevTools endpoint."""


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
    with scratch_directory(scratch) as profile, (profile / "browser-stderr.log").open("w+b") as stderr:
        browser = subprocess.Popen(
            [binary, "--headless=new", "--disable-gpu", "--disable-background-networking",
             "--disable-component-update", "--disable-default-apps", "--disable-extensions", "--disable-sync",
             "--no-first-run", "--no-default-browser-check", "--no-proxy-server",
             HOST_RESOLVER_RULES,
             "--remote-debugging-port=0", "--window-size=800,700", f"--user-data-dir={profile}", "about:blank"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=stderr,
        )
        tools = None
        try:
            active_port = Path(profile) / "DevToolsActivePort"
            deadline = time.monotonic() + 8
            while not active_port.is_file():
                if browser.poll() is not None or time.monotonic() >= deadline:
                    stderr.seek(0)
                    diagnostic = stderr.read(4096).decode(errors="replace").strip()
                    raise StartupError(f"Chromium did not start (exit {browser.returncode}): {diagnostic}")
                time.sleep(0.05)
            port, endpoint = active_port.read_text(encoding="ascii").splitlines()[:2]
            tools = DevTools(f"ws://127.0.0.1:{port}{endpoint}")
            target = tools.send("Target.createTarget", {"url": "about:blank"})["targetId"]
            session = tools.send("Target.attachToTarget", {"targetId": target, "flatten": True})["sessionId"]
            tools.send("Emulation.setDeviceMetricsOverride", {
                "width": 800, "height": 700, "deviceScaleFactor": 1, "mobile": False,
            }, session)
            tools.send("Network.enable", session=session)
            tools.send("Network.setBlockedURLs", {"urls": ["https://*"]}, session)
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
        except websocket.WebSocketException as exc:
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

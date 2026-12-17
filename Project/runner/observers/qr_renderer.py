"""Decode the checkout QR from Chromium or the fixture's inline PNG."""
import base64
import http.client
import io
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urlsplit

from ..execution.canonical import sha256
from . import chromium


class BrowserUnavailable(RuntimeError):
    """No installed Chromium executable was found."""


class CheckoutImage(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sources = []

    def handle_starttag(self, tag, attrs):
        fields = dict(attrs)
        if tag == "img" and fields.get("id") == "payment-qr":
            self.sources.append(fields.get("src"))


def checkout_png(url):
    target = urlsplit(url)
    if (target.scheme != "http" or target.hostname != "127.0.0.1" or not target.port
            or not target.path.startswith("/checkout/") or target.query or target.fragment or target.username is not None):
        raise ValueError("Expected a loopback fixture checkout page")
    connection = http.client.HTTPConnection(target.hostname, target.port, timeout=5)
    try:
        connection.request("GET", target.path)
        response = connection.getresponse()
        if response.status != 200 or response.headers.get_content_type() != "text/html":
            raise RuntimeError("Checkout page unavailable")
        limit = 512 * 1024
        raw = response.read(limit + 1)
        if len(raw) > limit:
            raise ValueError("Checkout page exceeded the observation limit")
    finally:
        connection.close()
    parser = CheckoutImage()
    parser.feed(raw.decode("utf-8"))
    parser.close()
    if not parser.sources:
        return b"", False
    if len(parser.sources) != 1 or not (source := parser.sources[0]) or not source.startswith("data:image/png;base64,"):
        raise ValueError("Expected one inline checkout QR PNG")
    png = base64.b64decode(source.partition(",")[2], validate=True)
    if not png.startswith(b"\x89PNG\r\n\x1a\n"):
        raise ValueError("Invalid checkout PNG")
    return png, True


def render(journal, url, scratch):
    import cv2
    import numpy as np
    import qrcode

    decoder = cv2.QRCodeDetector()

    def decode(png):
        image = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
        return (decoder.detectAndDecode(image)[0] or None) if image is not None else None

    sample = io.BytesIO()
    marker = "afterdev-qr-decoder-selftest"
    qrcode.make(marker).save(sample, format="PNG")
    selftest = decode(sample.getvalue()) == marker
    envelope = {
        "decoder": {"name": "OpenCV QRCodeDetector (self-test)", "version": cv2.__version__},
        "decodedText": None, "domQrElementPresent": False, "screenshotSha256": None,
        "selftestOk": False,
    }
    png = b""
    if selftest:
        try:
            try:
                png, present = screenshot(url, scratch)
                source = "Chromium screenshot"
            except BrowserUnavailable:
                # Fixture-only fallback when no browser binary is installed.
                png, present = checkout_png(url)
                source = "checkout inline PNG"
            envelope["decoder"]["name"] = f"OpenCV QRCodeDetector ({source})"
            envelope.update(
                domQrElementPresent=present, decodedText=decode(png) if present else None,
                screenshotSha256=sha256(png) if png else None, selftestOk=True,
            )
        except (http.client.HTTPException, RuntimeError, ValueError, OSError, NotImplementedError, cv2.error):
            png = b""
    journal.emit("qr-render", envelope, png)


def screenshot(url, scratch):
    if binary := chromium.executable():
        return chromium.screenshot(url, scratch, binary=binary)
    try:
        from playwright.sync_api import Error, sync_playwright
    except ModuleNotFoundError as exc:
        if exc.name not in {"playwright", "playwright.sync_api"}:
            raise RuntimeError("Playwright could not be imported") from exc
        raise BrowserUnavailable("No Chromium executable is installed") from exc
    try:
        with chromium.capture_slot(), sync_playwright() as playwright:
            args = [chromium.HOST_RESOLVER_RULES, "--no-proxy-server"]
            try:
                browser = playwright.chromium.launch(args=args, timeout=8_000)
            except Error as exc:
                # The default launch uses the bundled headless shell. Full Chromium can be installed on its own.
                if "Executable doesn't exist at " not in str(exc):
                    raise
                executable = playwright.chromium.executable_path
                if not Path(executable).is_file():
                    raise BrowserUnavailable("No Chromium executable is installed") from exc
                browser = playwright.chromium.launch(executable_path=executable, args=args, timeout=8_000)
            with browser:
                page = browser.new_page(viewport={"width": 800, "height": 700})
                page.route("https://**/*", lambda route: route.abort())
                response = page.goto(url, timeout=8_000, wait_until="load")
                if not response or not response.ok:
                    raise RuntimeError("Checkout did not load")
                qr = page.locator('#payment-qr, img[alt*="qr" i], canvas[aria-label*="qr" i]').first
                present = qr.is_visible()
                return (qr.screenshot(timeout=5_000) if present else page.screenshot(timeout=5_000)), present
    except Error as exc:
        raise RuntimeError("Browser observation unavailable") from exc

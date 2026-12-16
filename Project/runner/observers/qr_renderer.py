"""Real Chromium DOM and screenshot sampling via supported Playwright APIs."""
import os

from ..execution.canonical import sha256


def render(journal, url, scratch):
    import cv2
    import numpy as np
    import qrcode

    decoder = cv2.QRCodeDetector()

    def decode(png):
        image = cv2.imdecode(np.frombuffer(png, np.uint8), cv2.IMREAD_GRAYSCALE)
        return (decoder.detectAndDecode(image)[0] or None) if image is not None else None

    import io
    sample = io.BytesIO()
    marker = "afterdev-qr-decoder-selftest"
    qrcode.make(marker).save(sample, format="PNG")
    selftest = decode(sample.getvalue()) == marker
    envelope = {
        "decoder": {"name": "OpenCV QRCodeDetector", "version": cv2.__version__},
        "decodedText": None, "domQrElementPresent": False, "screenshotSha256": None,
        "selftestOk": False,
    }
    png = b""
    if selftest:
        try:
            png, present = screenshot(url, scratch)
            envelope.update(
                domQrElementPresent=present, decodedText=decode(png) if present else None,
                screenshotSha256=sha256(png), selftestOk=True,
            )
        except (ImportError, RuntimeError, ValueError, OSError):
            png = b""
    journal.emit("qr-render", envelope, png)


def screenshot(url, scratch):
    try:
        from playwright.sync_api import Error, sync_playwright
    except ImportError:
        from .chromium import screenshot as native_screenshot
        return native_screenshot(url, scratch)
    try:
        with sync_playwright() as playwright:
            executable = os.environ.get("AFTERDEV_CHROMIUM")
            with playwright.chromium.launch(executable_path=executable) as browser:
                page = browser.new_page(viewport={"width": 800, "height": 700})
                response = page.goto(url, timeout=8_000, wait_until="load")
                if not response or not response.ok:
                    raise RuntimeError("Checkout did not load")
                qr = page.locator('#payment-qr, img[alt*="qr" i], canvas[aria-label*="qr" i]').first
                present = qr.is_visible()
                return (qr.screenshot(timeout=5_000) if present else page.screenshot()), present
    except Error as exc:
        raise RuntimeError("Browser observation unavailable") from exc

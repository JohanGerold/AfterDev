import shutil
import sys
from pathlib import Path
from uuid import uuid4

import pytest


@pytest.fixture(scope="session")
def evidence_root():
    root = Path(__file__).resolve().parent / ".d1-tests" / uuid4().hex
    root.mkdir(parents=True)
    try:
        yield root
    finally:
        shutil.rmtree(root)
        try:
            root.parent.rmdir()
        except OSError:
            pass


@pytest.fixture(scope="session")
def chromium_startup_limitation(evidence_root):
    from Project.runner.observers import chromium

    if sys.platform == "win32" and chromium.executable():
        # Check Windows IPC startup separately from loopback navigation and QR decoding.
        try:
            chromium.screenshot("data:text/html,<title>Browser startup</title>", evidence_root)
        except chromium.StartupError as exc:
            if "Access is denied" in str(exc) and ("platform_channel.cc" in str(exc) or "crashpad" in str(exc)):
                return "Windows denied Chromium IPC during browser startup"
            raise
    return None

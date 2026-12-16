import shutil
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

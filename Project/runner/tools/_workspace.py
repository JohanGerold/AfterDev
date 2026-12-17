"""Disposable work directories that inherit the runner's Windows ACL."""

import os
import shutil
import stat
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

from ..execution.canonical import PROJECT

WORK_ROOT = PROJECT / "runner" / "runtime"


def remove_readonly(function, path, exc):
    if os.name != "nt" or function is not os.unlink or not isinstance(exc, PermissionError):
        raise exc
    Path(path).chmod(stat.S_IREAD | stat.S_IWRITE)
    function(path)


@contextmanager
def scratch_directory(parent, prefix):
    parent.mkdir(parents=True, exist_ok=True)
    root = parent.resolve() / f"{prefix}-{uuid4().hex[:16]}"
    root.mkdir(mode=0o777 if os.name == "nt" else 0o700)
    try:
        yield root
    finally:
        if root.resolve() != root or root.is_symlink() or root.is_junction():
            raise ValueError("Operator workspace changed identity")
        shutil.rmtree(root, onexc=remove_readonly)

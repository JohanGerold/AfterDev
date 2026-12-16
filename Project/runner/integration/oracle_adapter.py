"""Invoke only the trusted standalone evaluator, with a test-only explicit override."""
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from ..execution.canonical import PROJECT
from ..execution.supervisor import isolated_env

DEFAULT_EVALUATOR = PROJECT / "tests" / "oracle" / "evaluate.py"


class OracleUnavailable(RuntimeError):
    pass


@dataclass(frozen=True)
class Invocation:
    exit_code: int


def invoke(run_dir, *, test_evaluator=None):
    evaluator = DEFAULT_EVALUATOR
    if not evaluator.is_file() and test_evaluator is not None:
        evaluator = Path(test_evaluator).resolve()
        if not evaluator.is_relative_to(PROJECT / "tests" / "integration") or not evaluator.is_file():
            raise OracleUnavailable("Test evaluator must be an integration test file")
    if not evaluator.is_file() or evaluator.is_symlink():
        raise OracleUnavailable("The standalone evaluator is unavailable")
    output = Path(run_dir) / "oracle"
    if output.is_symlink() or output.is_junction():
        raise OracleUnavailable("Unsafe evaluator output directory")
    output.mkdir(mode=0o777 if os.name == "nt" else 0o700, exist_ok=True)
    if any(output.iterdir()):
        raise OracleUnavailable("Expected a fresh evaluator output directory")
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(evaluator), str(Path(run_dir).resolve())],
            cwd=PROJECT.parent, env=isolated_env(), stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=90, check=False,
        )
    except (OSError, subprocess.TimeoutExpired) as exc:
        raise OracleUnavailable("Standalone evaluator did not finish") from exc
    return Invocation(result.returncode)

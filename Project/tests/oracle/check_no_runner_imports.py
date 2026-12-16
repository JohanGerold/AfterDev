"""AST scanner: the oracle and benchmark must stay independent of the runner side.

    python -B Project/tests/oracle/check_no_runner_imports.py

Exit 0 when clean, 1 on any violation.  Standard library only.

Checks every ``*.py`` under ``Project/tests/oracle`` and ``Project/benchmark``:

* no import (or dynamic import with a literal name) of ``runner``, ``fixture``,
  ``planner``, ``backend`` or ``viewer`` at any dotted level;
* non-test modules import only the standard library or sibling modules of
  their own directory (so ``python -I evaluate.py`` needs nothing else).
"""
import ast
import sys
from pathlib import Path

FORBIDDEN = {"runner", "fixture", "planner", "backend", "viewer"}
HERE = Path(__file__).resolve().parent
PROJECT = HERE.parents[1]
SCAN_DIRS = (HERE, PROJECT / "benchmark")
STDLIB = set(sys.stdlib_module_names)
THIRD_PARTY_ALLOWED_IN_TESTS = {"pytest", "jsonschema", "_pytest", "scoring"}


def _is_test_file(path):
    return path.name.startswith("test_") or path.name == "conftest.py"


def _names_from_node(node):
    if isinstance(node, ast.Import):
        return [a.name for a in node.names]
    if isinstance(node, ast.ImportFrom):
        base = node.module or ""
        if node.level:
            base = "." * node.level + base
        return [base] + [(base + "." + a.name) if base else a.name for a in node.names]
    return []


def scan_file(path):
    problems = []
    siblings = {p.stem for p in path.parent.glob("*.py")}
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
    except SyntaxError as exc:
        return ["%s: syntax error %s" % (path, exc)]
    for node in ast.walk(tree):
        for name in _names_from_node(node):
            parts = [p for p in name.lstrip(".").split(".") if p]
            if any(p in FORBIDDEN for p in parts):
                problems.append("%s:%d imports forbidden module %r" % (path, node.lineno, name))
            if not _is_test_file(path) and parts:
                top = parts[0]
                if not name.startswith(".") and top not in STDLIB and top not in siblings:
                    problems.append("%s:%d imports non-stdlib module %r" % (path, node.lineno, name))
            elif _is_test_file(path) and parts and not name.startswith("."):
                top = parts[0]
                if top not in STDLIB and top not in siblings and top not in THIRD_PARTY_ALLOWED_IN_TESTS:
                    problems.append("%s:%d test imports unexpected module %r" % (path, node.lineno, name))
        if isinstance(node, ast.Call):
            func = node.func
            fname = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if fname in ("import_module", "__import__") and node.args:
                arg = node.args[0]
                if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                    if any(p in FORBIDDEN for p in arg.value.split(".")):
                        problems.append("%s:%d dynamic import of %r" % (path, node.lineno, arg.value))
            if fname == "spec_from_file_location":
                for arg in node.args:
                    if isinstance(arg, ast.Constant) and isinstance(arg.value, str):
                        low = arg.value.replace("\\", "/").lower()
                        if any(("/" + f + "/") in low or low.startswith(f + "/") for f in FORBIDDEN):
                            problems.append("%s:%d loads a module from a forbidden directory" % (path, node.lineno))
    return problems


def main():
    problems = []
    scanned = 0
    for base in SCAN_DIRS:
        if not base.exists():
            continue
        for path in sorted(base.rglob("*.py")):
            if "__pycache__" in path.parts or "malformed-input" in path.parts:
                continue
            scanned += 1
            problems.extend(scan_file(path))
    for p in problems:
        print("VIOLATION:", p)
    print("scanned %d python files, %d violation(s)" % (scanned, len(problems)))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

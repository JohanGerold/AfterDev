"""Run with Python 3.10+ and jsonschema 4.18+ from the kit root. No network calls.

Hardened strict JSON + v1.0 pair contract validator (parity with viewer JS strictParse/validatePair).
"""
from pathlib import Path
from datetime import datetime
import copy
import json
import re
import sys
from jsonschema import Draft202012Validator, FormatChecker, ValidationError

root = Path(__file__).resolve().parents[1]

MAX_SAFE_INT = (1 << 53) - 1
RE_ID_FULL = re.compile(r"\A[A-Za-z0-9_.-]{1,100}\Z")
RE_SHA_FULL = re.compile(r"\Asha256:[0-9a-f]{64}\Z")
RE_UTC_FULL = re.compile(r"\A(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})(?:\.\d+)?Z\Z")
RE_INT_TOKEN = re.compile(r"\A-?(?:0|[1-9]\d*)\Z")

WINDOW_BINDINGS = {
    ("R-01", "v1"): 1,
    ("R-01-restart", "v1"): 1,
    ("R-02", "v1"): 120,
    ("R-02", "demo-v1"): 5,
    ("R-02-demo", "v1"): 5,
    ("R-02-confirm", "v1"): 120,
    ("R-02-fc", "v1"): 120,
    ("R-05a", "v1"): 1,
    ("R-05b", "v1"): 1,
    ("R-05c", "v1"): 120,
}

# Also load any additional bindings declared in Project/spec/truth-tables/criteria-truth-tables.json
_tt_path = root / "spec" / "truth-tables" / "criteria-truth-tables.json"
if _tt_path.exists():
    try:
        _tt_doc = json.loads(_tt_path.read_text(encoding="utf-8"))
        for _b in _tt_doc.get("revisionBindings", []):
            if isinstance(_b.get("windowSeconds"), int) and _b.get("criterion") and _b.get("revision"):
                WINDOW_BINDINGS[(_b["criterion"], _b["revision"])] = _b["windowSeconds"]
    except Exception:
        pass


def strict_parse_bytes(raw: bytes):
    """Strict UTF-8 (no BOM), no dup keys, no NaN/Inf, no trailing data, no lone surrogates, safe int tokens."""
    if raw.startswith(b"\xef\xbb\xbf"):
        raise ValueError("UTF-8 BOM is not allowed")
    try:
        src = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError as exc:
        raise ValueError(f"Invalid UTF-8: {exc}") from exc

    # Reject any non-JSON token / lone surrogate escapes / float tokens where integers are required.
    n = len(src)
    i = 0
    num_tokens = {}
    num_re = re.compile(r"-?(?:0|[1-9]\d*)(?:\.\d+)?(?:[eE][+-]?\d+)?")
    esc_map = {'"': '"', "\\": "\\", "/": "/", "b": "\b", "f": "\f", "n": "\n", "r": "\r", "t": "\t"}

    def ws():
        nonlocal i
        while i < n and src[i] in (" ", "\t", "\n", "\r"):
            i += 1

    def parse_str():
        nonlocal i
        i += 1  # opening quote
        out = []
        while True:
            if i >= n:
                raise ValueError("Unterminated string")
            ch = src[i]
            code = ord(ch)
            if ch == '"':
                i += 1
                return "".join(out)
            if code < 0x20:
                raise ValueError("Unescaped control character in string")
            if 0xD800 <= code <= 0xDFFF:
                raise ValueError("Lone surrogate in string")
            if ch == "\\":
                i += 1
                if i >= n:
                    raise ValueError("Truncated escape sequence")
                e = src[i]
                if e == "u":
                    hex4 = src[i + 1 : i + 5]
                    if len(hex4) != 4 or not all(c in "0123456789abcdefABCDEF" for c in hex4):
                        raise ValueError("Invalid \\u escape")
                    cp = int(hex4, 16)
                    i += 5
                    if 0xD800 <= cp <= 0xDBFF:
                        # Must be followed immediately by low surrogate \uDC00-\uDFFF
                        if src[i : i + 2] != "\\u":
                            raise ValueError("Lone high UTF-16 surrogate")
                        hex_lo = src[i + 2 : i + 6]
                        if len(hex_lo) != 4 or not all(c in "0123456789abcdefABCDEF" for c in hex_lo):
                            raise ValueError("Invalid low surrogate escape")
                        cp_lo = int(hex_lo, 16)
                        if not (0xDC00 <= cp_lo <= 0xDFFF):
                            raise ValueError("High surrogate not followed by low surrogate")
                        i += 6
                        full_cp = 0x10000 + ((cp - 0xD800) << 10) + (cp_lo - 0xDC00)
                        out.append(chr(full_cp))
                    elif 0xDC00 <= cp <= 0xDFFF:
                        raise ValueError("Lone low UTF-16 surrogate")
                    else:
                        out.append(chr(cp))
                elif e in esc_map:
                    out.append(esc_map[e])
                    i += 1
                else:
                    raise ValueError(f"Invalid escape \\{e}")
            else:
                out.append(ch)
                i += 1

    def parse_num(path):
        nonlocal i
        m = num_re.match(src, i)
        if not m:
            raise ValueError("Invalid number")
        tok = m.group(0)
        i = m.end()
        num_tokens[path] = tok
        if tok == "-0":
            raise ValueError("Negative zero is not allowed")
        if RE_INT_TOKEN.match(tok):
            val = int(tok)
            if abs(val) > MAX_SAFE_INT:
                raise ValueError(f"Integer {tok} exceeds +/- (2^53 - 1)")
            return val
        return float(tok)

    def parse_val(path, depth):
        nonlocal i
        if depth > 32:
            raise ValueError("Nesting too deep")
        ws()
        if i >= n:
            raise ValueError("Unexpected end of JSON")
        c = src[i]
        if c == "{":
            i += 1
            obj = {}
            ws()
            if i < n and src[i] == "}":
                i += 1
                return obj
            while True:
                ws()
                if i >= n or src[i] != '"':
                    raise ValueError("Expected object key string")
                key = parse_str()
                if key in obj:
                    raise ValueError(f"Duplicate object key: {key}")
                ws()
                if i >= n or src[i] != ":":
                    raise ValueError("Expected ':' after key")
                i += 1
                obj[key] = parse_val(f"{path}.{key}", depth + 1)
                ws()
                if i < n and src[i] == ",":
                    i += 1
                    continue
                if i < n and src[i] == "}":
                    i += 1
                    return obj
                raise ValueError("Expected ',' or '}' in object")
        if c == "[":
            i += 1
            arr = []
            ws()
            if i < n and src[i] == "]":
                i += 1
                return arr
            while True:
                arr.append(parse_val(f"{path}[{len(arr)}]", depth + 1))
                ws()
                if i < n and src[i] == ",":
                    i += 1
                    continue
                if i < n and src[i] == "]":
                    i += 1
                    return arr
                raise ValueError("Expected ',' or ']' in array")
        if c == '"':
            return parse_str()
        if src.startswith(("NaN", "Infinity", "-Infinity", "-NaN"), i):
            raise ValueError("Non-finite JSON constant is not allowed")
        if c == "-" or ("0" <= c <= "9"):
            return parse_num(path)
        if src.startswith("true", i):
            i += 4
            return True
        if src.startswith("false", i):
            i += 5
            return False
        if src.startswith("null", i):
            i += 4
            return None
        raise ValueError(f"Unexpected character {c!r}")

    ws()
    val = parse_val("$", 0)
    ws()
    if i != n:
        raise ValueError("Unexpected trailing data after JSON document")
    return val, num_tokens


def read_with_tokens(path: Path):
    return strict_parse_bytes(path.read_bytes())


def read(path: Path):
    val, _ = read_with_tokens(path)
    return val


schema = json.loads((root / "contracts/pair.schema.json").read_text(encoding="utf-8-sig"))
Draft202012Validator.check_schema(schema)
validator = Draft202012Validator(schema, format_checker=FormatChecker())


def require(ok, why):
    if not ok:
        raise ValueError(why)


def validate(record, num_tokens=None):
    require(isinstance(record, dict), "Top level must be a JSON object")
    validator.validate(record)

    # Whole-string checks (Python regex '$' matches before trailing newline, so enforce \A...\Z)
    for k in ("pairId", "criterion", "revision"):
        require(bool(RE_ID_FULL.match(record[k])), f"Invalid {k}")
    for k in ("artifact", "plan", "environment"):
        require(bool(RE_SHA_FULL.match(record[k])), f"Invalid digest {k}")

    # Exact RFC 3339 UTC timestamp with real calendar date
    m_utc = RE_UTC_FULL.match(record["startedUtc"])
    require(bool(m_utc), "Invalid startedUtc format")
    y, mo, d, hh, mm, ss = (int(x) for x in m_utc.groups())
    require(0 <= hh <= 23 and 0 <= mm <= 59 and 0 <= ss <= 59, "Invalid startedUtc time")
    datetime(y, mo, d, hh, mm, ss)

    # Strict integer token check for windowSeconds
    w = record["windowSeconds"]
    require(type(w) is int and 1 <= w <= MAX_SAFE_INT, "windowSeconds must be a safe positive integer")
    if num_tokens is not None:
        tok = num_tokens.get("$.windowSeconds")
        require(tok is not None and bool(re.match(r"\A[1-9]\d*\Z", tok)), f"windowSeconds token must be plain integer, got {tok!r}")

    # Registry window binding check
    bind_key = (record["criterion"], record["revision"])
    if bind_key in WINDOW_BINDINGS:
        require(w == WINDOW_BINDINGS[bind_key], f"windowSeconds {w} does not match {bind_key} binding {WINDOW_BINDINGS[bind_key]}")

    a, b = record["baseline"], record["clientOnly"]
    for side_name, side in (("baseline", a), ("clientOnly", b)):
        require(bool(RE_ID_FULL.match(side["correlationId"])), f"Invalid {side_name}.correlationId")
        require(bool(RE_SHA_FULL.match(side["profileDigest"])), f"Invalid {side_name}.profileDigest")
        for ev in side["evidenceIds"]:
            require(bool(RE_ID_FULL.match(ev)), f"Invalid {side_name}.evidenceId")
        require(side["observerHealthy"] or side["outcome"] == "BLOCKED", "Unavailable observer must block the check")

    for key in ("correlationId", "profileDigest"):
        require(a[key] != b[key], f"Profiles must have distinct {key}")
    require(set(a["evidenceIds"]).isdisjoint(b["evidenceIds"]), "Sides must have disjoint evidenceIds")

    outcomes = (a["outcome"], b["outcome"])
    expected = {
        ("PASS", "PASS"): "BOTH_PASS",
        ("PASS", "FAIL"): "CLIENT_GAP",
        ("FAIL", "PASS"): "REVERSE_GAP",
        ("FAIL", "FAIL"): "BOTH_FAIL",
    }.get(outcomes, "INCONCLUSIVE")
    require(expected == record["comparison"], f"Expected {expected}")
    return outcomes


def validate_file(path: Path):
    rec, toks = read_with_tokens(path)
    return validate(rec, toks)


def test_examples():
    cases = [read_with_tokens(p) for p in sorted((root / "examples").glob("*.json"))]
    require(len(cases) == 9 and len({validate(r, t) for r, t in cases}) == 9, "Need all nine ordered pairs")
    require(all(r["mode"] == "simulation" for r, _ in cases), "Examples must be synthetic")

    def mutate(field, value):
        m = copy.deepcopy(cases[0][0])
        node = m
        for key in field[:-1]:
            node = node[key]
        node[field[-1]] = value
        try:
            validate(m)
        except (ValidationError, ValueError):
            return
        raise ValueError("Invalid example accepted " + str(field))

    mutations = [
        (["schemaVersion"], "2.0"),
        (["comparison"], "CLIENT_GAP"),
        (["baseline", "observerHealthy"], False),
        (["windowSeconds"], 0),
        (["baseline", "evidenceIds"], []),
        (["clientOnly", "correlationId"], cases[0][0]["baseline"]["correlationId"]),
        (["clientOnly", "profileDigest"], cases[0][0]["baseline"]["profileDigest"]),
        (["extra"], True),
        (["startedUtc"], "badZ"),
        (["artifact"], "not-a-digest"),
    ]
    for field, value in mutations:
        mutate(field, value)
    print("9 simulated pairs accepted, 10 deliberately invalid variants rejected.")


def test_corpus():
    corpus_dir = root / "tests" / "oracle" / "malformed-input"
    manifest = json.loads((corpus_dir / "manifest.json").read_text(encoding="utf-8"))
    valid_ok = 0
    for entry in manifest["valid"]:
        p = corpus_dir / entry["file"]
        validate_file(p)
        valid_ok += 1
    invalid_rej = 0
    for entry in manifest["invalid"]:
        p = corpus_dir / entry["file"]
        try:
            validate_file(p)
        except (ValidationError, ValueError):
            invalid_rej += 1
            continue
        raise ValueError(f"Corpus invalid file accepted by Python: {entry['file']}")
    print(f"Corpus parity (Python): {valid_ok}/{len(manifest['valid'])} valid accepted, {invalid_rej}/{len(manifest['invalid'])} invalid rejected.")


if __name__ == "__main__":
    if len(sys.argv) == 1:
        test_examples()
    elif sys.argv[1] == "--corpus":
        test_examples()
        test_corpus()
    else:
        for item in sys.argv[1:]:
            print(item, validate_file(Path(item)), "Format and decision consistency only.")

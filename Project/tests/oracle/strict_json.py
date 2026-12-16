"""Strict JSON helpers for the independent oracle (Python standard library only).

Two modes:

* interface mode (default): every file the runner and sinks write.  Integers
  only, safe-integer range (nanosecond fields get the int64 range), no BOM,
  no duplicate keys, no NaN/Infinity, no lone surrogates, no NUL.  The bytes
  must also equal the canonical serialization (see ``require_canonical``).
* app mode: bodies the application under test produced.  Same strictness for
  keys, constants, UTF-8 and trailing data, but floats are accepted (the
  caller decides whether a float is acceptable for a given field).
"""
import json

MAX_SAFE = (1 << 53) - 1
MAX_I64 = (1 << 63) - 1

NS_KEYS = frozenset(
    {
        "tNs",
        "tArrivalNs",
        "retrievedAtNs",
        "aLoNs",
        "aHiNs",
        "originNs",
        "endNs",
        "startedNs",
        "loNs",
        "hiNs",
    }
)


class StrictJsonError(ValueError):
    """Raised for any strict-parse violation.  ``code`` is a registry code."""

    def __init__(self, code, detail):
        super().__init__(detail)
        self.code = code
        self.detail = detail


def _pairs_hook(pairs):
    out = {}
    for key, value in pairs:
        if key in out:
            raise StrictJsonError("INPUT_DUPLICATE_KEY", "duplicate object key")
        out[key] = value
    return out


def _bad_constant(name):
    raise StrictJsonError("INPUT_MALFORMED_JSON", "non-finite number token " + name)


def _bad_float(text):
    raise StrictJsonError("INPUT_MALFORMED_JSON", "fraction or exponent number token")


def _int_token(text):
    if text == "-0":
        raise StrictJsonError("INPUT_MALFORMED_JSON", "negative zero")
    value = int(text)
    if abs(value) > MAX_I64:
        raise StrictJsonError("INPUT_MALFORMED_JSON", "integer outside int64 range")
    return value


def _app_int(text):
    return int(text)


def _check_strings_and_ints(value, key=None, interface=True):
    if isinstance(value, str):
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            raise StrictJsonError("INPUT_MALFORMED_JSON", "lone surrogate in string")
        if "\x00" in value:
            raise StrictJsonError("INPUT_MALFORMED_JSON", "NUL in string")
    elif isinstance(value, bool):
        return
    elif isinstance(value, int):
        if interface:
            limit = MAX_I64 if key in NS_KEYS else MAX_SAFE
            if abs(value) > limit:
                raise StrictJsonError("INPUT_MALFORMED_JSON", "integer outside the allowed range")
    elif isinstance(value, dict):
        for k, v in value.items():
            _check_strings_and_ints(k, None, interface)
            _check_strings_and_ints(v, k, interface)
    elif isinstance(value, list):
        for v in value:
            _check_strings_and_ints(v, key, interface)


def loads_bytes(raw, app_mode=False):
    """Strictly parse ``raw`` bytes into a Python value."""
    if not isinstance(raw, (bytes, bytearray)):
        raise StrictJsonError("INPUT_MALFORMED_JSON", "not bytes")
    raw = bytes(raw)
    if raw.startswith(b"\xef\xbb\xbf"):
        raise StrictJsonError("INPUT_MALFORMED_JSON", "UTF-8 BOM")
    try:
        text = raw.decode("utf-8", errors="strict")
    except UnicodeDecodeError:
        raise StrictJsonError("INPUT_MALFORMED_JSON", "invalid UTF-8")
    kwargs = dict(object_pairs_hook=_pairs_hook, parse_constant=_bad_constant)
    if app_mode:
        kwargs["parse_int"] = _app_int
    else:
        kwargs["parse_float"] = _bad_float
        kwargs["parse_int"] = _int_token
    try:
        value = json.loads(text, **kwargs)
    except StrictJsonError:
        raise
    except (ValueError, RecursionError):
        raise StrictJsonError("INPUT_MALFORMED_JSON", "not valid JSON")
    _check_strings_and_ints(value, None, interface=not app_mode)
    return value


def dumps_canonical(value):
    """Canonical bytes: sorted keys, compact, UTF-8, no trailing newline."""
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    ).encode("utf-8")


def load_canonical_document(raw, require_object=True):
    """Parse a single-document interface file and require canonical bytes."""
    value = loads_bytes(raw)
    if require_object and not isinstance(value, dict):
        raise StrictJsonError("INPUT_SCHEMA_INVALID", "root must be an object")
    if dumps_canonical(value) != bytes(raw):
        raise StrictJsonError("INPUT_NOT_CANONICAL", "bytes differ from canonical serialization")
    return value


def load_canonical_jsonl(raw):
    """Parse a JSON Lines interface file; each line canonical, LF-terminated."""
    raw = bytes(raw)
    if raw == b"":
        return []
    if not raw.endswith(b"\n"):
        raise StrictJsonError("INPUT_NOT_CANONICAL", "last line is not LF-terminated")
    lines = raw.split(b"\n")
    lines.pop()  # trailing empty piece after the final LF
    out = []
    for line in lines:
        if line == b"":
            raise StrictJsonError("INPUT_NOT_CANONICAL", "blank line")
        value = loads_bytes(line)
        if not isinstance(value, dict):
            raise StrictJsonError("INPUT_SCHEMA_INVALID", "line root must be an object")
        if dumps_canonical(value) != line:
            raise StrictJsonError("INPUT_NOT_CANONICAL", "line differs from canonical serialization")
        out.append(value)
    return out

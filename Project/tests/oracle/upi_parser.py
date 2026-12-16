"""Independent UPI URI parser (R-05a / R-05b), standard library only.

Implements Project/spec/criteria/R05-payment.md section 2.2 steps 1 to 7.
It never decodes more than once, never normalizes Unicode and never folds case
unless the plan says ``vpaCaseMode = insensitive``.
"""
import re

PREFIX = "upi://pay?"
_HEX2 = re.compile(r"%[0-9A-Fa-f]{2}")
_PA_RE = re.compile(r"[A-Za-z0-9._-]{2,256}@[A-Za-z0-9]{2,64}")


class UpiResult:
    def __init__(self, ok, code=None, params=None):
        self.ok = ok
        self.code = code
        self.params = params or {}


def amount_string(amount_minor):
    """4900 -> '49.00' (exact two fraction digits)."""
    return "%d.%02d" % (amount_minor // 100, amount_minor % 100)


def _percent_decode_once(value):
    out = bytearray()
    i = 0
    n = len(value)
    while i < n:
        ch = value[i]
        if ch == "%":
            hexpart = value[i + 1 : i + 3]
            if len(hexpart) != 2 or not re.fullmatch(r"[0-9A-Fa-f]{2}", hexpart):
                raise ValueError("bad percent escape")
            out.append(int(hexpart, 16))
            i += 3
        else:
            out.extend(ch.encode("ascii"))  # '+' stays a literal plus
            i += 1
    return bytes(out).decode("utf-8", errors="strict")


def parse_upi_uri(text):
    """Return UpiResult(ok, code, params).  ``code`` is a registry reason code."""
    if not isinstance(text, str):
        return UpiResult(False, "UPI_URI_MALFORMED")
    # step 1: strict shape on the raw (undecoded) text
    if not text.startswith(PREFIX):
        return UpiResult(False, "UPI_URI_MALFORMED")
    for ch in text:
        o = ord(ch)
        if o < 0x20 or o == 0x7F or ch == " " or ch == "#" or o > 0x7E:
            return UpiResult(False, "UPI_URI_MALFORMED")
    query = text[len(PREFIX) :]
    # step 2: split
    if query == "":
        return UpiResult(False, "UPI_URI_MALFORMED")
    raw_pairs = []
    for piece in query.split("&"):
        if piece == "" or "=" not in piece:
            return UpiResult(False, "UPI_URI_MALFORMED")
        key, _, value = piece.partition("=")
        if key == "":
            return UpiResult(False, "UPI_URI_MALFORMED")
        raw_pairs.append((key, value))
    # step 3: keys case-sensitive; any repeat is a failure
    seen = set()
    for key, _ in raw_pairs:
        if key in seen:
            return UpiResult(False, "PAYEE_DUPLICATE_PA" if key == "pa" else "UPI_URI_MALFORMED")
        seen.add(key)
    # step 4: single percent-decode
    decoded = {}
    for key, value in raw_pairs:
        try:
            decoded[key] = _percent_decode_once(value)
        except (ValueError, UnicodeDecodeError):
            return UpiResult(False, "UPI_URI_MALFORMED")
    # step 5: double-encoding check
    for key in ("pa", "am", "cu", "tr"):
        if key in decoded and _HEX2.search(decoded[key]):
            return UpiResult(False, "PAYEE_DOUBLE_ENCODED" if key == "pa" else "UPI_URI_MALFORMED")
    # step 6: homoglyph / alphabet check on pa
    if "pa" not in decoded:
        return UpiResult(False, "UPI_URI_MALFORMED")
    pa = decoded["pa"]
    if any(ord(c) > 0x7F for c in pa):
        return UpiResult(False, "PAYEE_HOMOGLYPH")
    if not _PA_RE.fullmatch(pa):
        return UpiResult(False, "UPI_URI_MALFORMED")
    return UpiResult(True, None, decoded)


def compare_upi(params, expected, case_mode="exact"):
    """Compare decoded params with the plan.

    ``expected`` has keys pa, am, cu, tr and optionally agency.
    Returns (codes, notes): ``codes`` are decisive mismatch codes in the
    table order (PAYEE_MISMATCH, AMOUNT_MISMATCH, CURRENCY_MISMATCH,
    REF_MISMATCH); ``notes`` are PAYEE_IS_AGENCY_VPA / PAYEE_CASE_ONLY_DIFFERENCE.
    """
    codes = []
    notes = []
    pa = params.get("pa")
    if pa != expected["pa"]:
        if (
            case_mode == "insensitive"
            and pa is not None
            and pa.lower() == expected["pa"].lower()
        ):
            notes.append("PAYEE_CASE_ONLY_DIFFERENCE")
        else:
            codes.append("PAYEE_MISMATCH")
            if expected.get("agency") is not None and pa == expected["agency"]:
                notes.append("PAYEE_IS_AGENCY_VPA")
    if params.get("am") != expected["am"]:
        codes.append("AMOUNT_MISMATCH")
    if params.get("cu") != expected["cu"]:
        codes.append("CURRENCY_MISMATCH")
    if params.get("tr") != expected["tr"]:
        codes.append("REF_MISMATCH")
    return codes, notes

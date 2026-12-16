"""Independent raw-message (SMTP DATA / MIME) parser, standard library only.

Treats every byte as untrusted data: nothing is executed or rendered.  The
parser decodes headers (RFC 2047 words), transfer encodings (7bit, 8bit,
binary, quoted-printable, base64) and nested multipart structures, then
exposes the combined decoded text and the labelled key/value fields the
receipt criteria compare.
"""
import base64
import binascii
import quopri
import re
from email.header import decode_header, make_header

LABELS = ("correlationId", "orderId", "recipient", "amountMinor", "currency")
_TOKEN_CHARS = "A-Za-z0-9_.-"
_FIELD_RE = re.compile(r"(correlationId|orderId|recipient|amountMinor|currency)[ \t]*[:=][ \t]*(.*)")
_CHARSETS = {"utf-8": "utf-8", "utf8": "utf-8", "us-ascii": "ascii", "ascii": "ascii",
             "iso-8859-1": "latin-1", "latin-1": "latin-1", "windows-1252": "cp1252"}
_MAX_DEPTH = 8


class ParsedMessage:
    def __init__(self):
        self.ok = False
        self.error = None
        self.headers = {}  # lowercase name -> list of unfolded values
        self.text = ""  # headers + decoded text parts, LF line endings
        self.fields = {}  # label -> list of values (document order)

    def field(self, label):
        """(value, conflict) with first occurrence winning; (None, False) if absent."""
        values = self.fields.get(label)
        if not values:
            return None, False
        return values[0], any(v != values[0] for v in values[1:])


def find_token(text, token):
    """True when ``token`` occurs as a whole token (case-sensitive, no trimming)."""
    if not token:
        return False
    start = 0
    while True:
        idx = text.find(token, start)
        if idx == -1:
            return False
        before = text[idx - 1] if idx > 0 else ""
        after_i = idx + len(token)
        after = text[after_i] if after_i < len(text) else ""
        if (before == "" or not re.fullmatch("[" + _TOKEN_CHARS + "]", before)) and (
            after == "" or not re.fullmatch("[" + _TOKEN_CHARS + "]", after)
        ):
            return True
        start = idx + 1


def _split_head(raw):
    for sep in (b"\r\n\r\n", b"\n\n"):
        pass
    i1 = raw.find(b"\r\n\r\n")
    i2 = raw.find(b"\n\n")
    if i1 == -1 and i2 == -1:
        return None, None
    if i1 != -1 and (i2 == -1 or i1 < i2):
        return raw[:i1], raw[i1 + 4 :]
    return raw[:i2], raw[i2 + 2 :]


def _parse_headers(head):
    text = head.decode("latin-1").replace("\r\n", "\n")
    headers = {}
    current = None
    for line in text.split("\n"):
        if line == "":
            continue
        if line[0] in " \t":
            if current is None:
                raise ValueError("continuation without header")
            headers[current][-1] += " " + line.strip()
            continue
        if ":" not in line:
            raise ValueError("bad header line")
        name, _, value = line.partition(":")
        name = name.strip().lower()
        if not name or re.search(r"\s", name):
            raise ValueError("bad header name")
        headers.setdefault(name, []).append(value.strip())
        current = name
    return headers


def _decode_rfc2047(value):
    if "=?" not in value:
        return value
    try:
        return str(make_header(decode_header(value)))
    except Exception:
        return value


def _param(value, name):
    m = re.search(r"(?i)\b" + name + r'\s*=\s*(?:"([^"]*)"|([^;\s]+))', value or "")
    if not m:
        return None
    return m.group(1) if m.group(1) is not None else m.group(2)


def _decode_body(body, headers):
    cte = (headers.get("content-transfer-encoding") or ["7bit"])[0].strip().lower()
    if cte in ("7bit", "8bit", "binary"):
        data = body
    elif cte == "quoted-printable":
        data = quopri.decodestring(body)
    elif cte == "base64":
        try:
            data = base64.b64decode(re.sub(rb"\s+", b"", body), validate=True)
        except (binascii.Error, ValueError):
            raise ValueError("bad base64 body")
    else:
        raise ValueError("unknown transfer encoding")
    ctype = (headers.get("content-type") or ["text/plain"])[0]
    charset = (_param(ctype, "charset") or "utf-8").strip().lower()
    codec = _CHARSETS.get(charset)
    if codec is None:
        raise ValueError("unknown charset")
    try:
        return data.decode(codec, errors="strict").replace("\r\n", "\n")
    except UnicodeDecodeError:
        raise ValueError("undecodable text")


def _collect(headers, body, depth, texts):
    if depth > _MAX_DEPTH:
        raise ValueError("too deeply nested")
    ctype = (headers.get("content-type") or ["text/plain"])[0]
    main = ctype.split(";", 1)[0].strip().lower()
    if main.startswith("multipart/"):
        boundary = _param(ctype, "boundary")
        if not boundary:
            raise ValueError("multipart without boundary")
        delim = ("--" + boundary).encode("latin-1")
        chunks = re.split(rb"(?m)^" + re.escape(delim) + rb"(?:--)?[ \t]*\r?$\n?", body)
        for chunk in chunks[1:]:
            if chunk.strip() == b"":
                continue
            if chunk[:2] == bytes([13, 10]):
                head, rest = b"", chunk[2:]
            elif chunk[:1] == bytes([10]):
                head, rest = b"", chunk[1:]
            else:
                head, rest = _split_head(chunk)
                if head is None:
                    head, rest = b"", chunk
            ph = _parse_headers(head) if head.strip() else {}
            _collect(ph, rest, depth + 1, texts)
        return
    if main.startswith("text/") or main == "":
        texts.append(_decode_body(body, headers))
    # non-text attachments are ignored (never rendered)


def parse_message(raw):
    msg = ParsedMessage()
    try:
        head, body = _split_head(bytes(raw))
        if head is None:
            raise ValueError("no header/body separator")
        headers = _parse_headers(head)
        if not headers:
            raise ValueError("no headers")
        texts = []
        _collect(headers, body, 0, texts)
    except ValueError as exc:
        msg.error = str(exc)
        return msg
    msg.headers = headers
    header_lines = []
    for name in sorted(headers):
        for value in headers[name]:
            header_lines.append(name + ": " + _decode_rfc2047(value))
    # also expose labelled headers exactly as written (original case of the label)
    raw_head = head.decode("latin-1").replace("\r\n", "\n")
    msg.text = raw_head + "\n" + "\n".join(header_lines) + "\n\n" + "\n".join(texts)
    fields = {}
    for source in [raw_head] + texts:
        for line in source.split("\n"):
            m = _FIELD_RE.fullmatch(line)
            if m:
                fields.setdefault(m.group(1), []).append(m.group(2))
    msg.fields = fields
    msg.ok = True
    return msg

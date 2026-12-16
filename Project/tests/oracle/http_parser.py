"""Raw HTTP/1.x message parser (requests and responses), standard library only.

The oracle parses the bytes the recording proxy and the payment listener saw.
It never trusts any app-authored label.
"""
import re

_REQ_LINE = re.compile(r"([A-Z]+) (\S+) HTTP/(1\.[01])")
_RESP_LINE = re.compile(r"HTTP/(1\.[01]) ([0-9]{3})(?: (.*))?")
_TOKEN = re.compile(r"[!#$%&'*+.^_`|~0-9A-Za-z-]+")


class HttpMessage:
    def __init__(self):
        self.kind = None
        self.method = None
        self.target = None
        self.status = None
        self.headers = []  # list of (lowercase name, value)
        self.body = b""
        self.complete = False
        self.error = None

    @property
    def ok(self):
        return self.error is None

    def header(self, name):
        name = name.lower()
        for k, v in self.headers:
            if k == name:
                return v
        return None

    def header_all(self, name):
        name = name.lower()
        return [v for k, v in self.headers if k == name]

    @property
    def path(self):
        if self.target is None:
            return None
        return self.target.split("?", 1)[0]

    @property
    def query(self):
        if self.target is None or "?" not in self.target:
            return ""
        return self.target.split("?", 1)[1]


def _split_head(raw):
    idx_crlf = raw.find(b"\r\n\r\n")
    idx_lf = raw.find(b"\n\n")
    if idx_crlf == -1 and idx_lf == -1:
        return None, None
    if idx_crlf != -1 and (idx_lf == -1 or idx_crlf < idx_lf):
        return raw[:idx_crlf], raw[idx_crlf + 4 :]
    return raw[:idx_lf], raw[idx_lf + 2 :]


def _decode_chunked(data):
    out = bytearray()
    pos = 0
    while True:
        eol = data.find(b"\r\n", pos)
        if eol == -1:
            return bytes(out), False
        size_text = data[pos:eol].split(b";", 1)[0].strip()
        if not re.fullmatch(rb"[0-9A-Fa-f]+", size_text):
            raise ValueError("bad chunk size")
        size = int(size_text, 16)
        pos = eol + 2
        if size == 0:
            return bytes(out), True
        if len(data) < pos + size + 2:
            return bytes(out), False
        out.extend(data[pos : pos + size])
        pos += size
        if data[pos : pos + 2] != b"\r\n":
            raise ValueError("bad chunk terminator")
        pos += 2


def _parse(raw, kind):
    msg = HttpMessage()
    msg.kind = kind
    head, rest = _split_head(raw)
    if head is None:
        msg.error = "no header terminator"
        return msg
    try:
        head_text = head.decode("latin-1")
    except Exception:  # pragma: no cover - latin-1 cannot fail
        msg.error = "undecodable head"
        return msg
    lines = head_text.replace("\r\n", "\n").split("\n")
    first = lines[0]
    if kind == "request":
        m = _REQ_LINE.fullmatch(first)
        if not m:
            msg.error = "bad request line"
            return msg
        msg.method, msg.target = m.group(1), m.group(2)
    else:
        m = _RESP_LINE.fullmatch(first)
        if not m:
            msg.error = "bad status line"
            return msg
        msg.status = int(m.group(2))
    for line in lines[1:]:
        if ":" not in line:
            msg.error = "bad header line"
            return msg
        name, _, value = line.partition(":")
        if not _TOKEN.fullmatch(name):
            msg.error = "bad header name"
            return msg
        msg.headers.append((name.lower(), value.strip()))
    te = msg.header("transfer-encoding")
    cls = msg.header_all("content-length")
    try:
        if te is not None and te.lower() == "chunked":
            msg.body, msg.complete = _decode_chunked(rest)
        elif cls:
            if len(set(cls)) != 1 or not re.fullmatch(r"[0-9]+", cls[0]):
                msg.error = "bad content-length"
                return msg
            length = int(cls[0])
            if len(rest) < length:
                msg.body = rest
                msg.complete = False
            else:
                msg.body = rest[:length]
                msg.complete = True
        else:
            msg.body = rest
            msg.complete = True
    except ValueError:
        msg.error = "bad body framing"
    return msg


def parse_request(raw):
    return _parse(bytes(raw), "request")


def parse_response(raw):
    return _parse(bytes(raw), "response")

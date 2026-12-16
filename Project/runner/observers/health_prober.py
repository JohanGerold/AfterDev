import json
import socket

from .recording_proxy import read_http


def health_probe(journal, port, phase):
    status = None
    raw = b""
    body_matches = False
    try:
        with socket.create_connection(("127.0.0.1", port), 0.5) as conn:
            conn.sendall(b"GET /health HTTP/1.1\r\nHost: 127.0.0.1\r\nConnection: close\r\n\r\n")
            with conn.makefile("rb") as stream:
                raw, _, status = read_http(stream, response=True)
        body = json.loads(raw.split(b"\r\n\r\n", 1)[1])
        body_matches = type(body) is dict and body.keys() == {"ok"} and body["ok"] is True
    except (OSError, ValueError):
        pass
    ok = status == 200 and body_matches
    journal.emit("health-probe", {"phase": phase, "httpStatus": status, "ok": ok, "bodyMatches": body_matches}, raw)
    return ok

import re
import os
import socket
import socketserver
from threading import Thread
from uuid import uuid4

MAX_BODY = 8 * 1024 * 1024
MAX_LINE = 16 * 1024


def line_from(stream):
    line = stream.readline(MAX_LINE + 1)
    if not line.endswith(b"\r\n") or len(line) > MAX_LINE:
        raise ValueError("Invalid HTTP line")
    return line


def exact(stream, length):
    data = stream.read(length)
    if len(data) != length:
        raise ValueError("Truncated HTTP body")
    return data


def read_http(stream, *, response=False, head=False):
    """Frame one HTTP/1.x message without decoding or rewriting its bytes."""
    first = line_from(stream)
    lines = [first]
    headers = {}
    for _ in range(128):
        line = line_from(stream)
        lines.append(line)
        if line == b"\r\n":
            break
        name, value = line[:-2].split(b":", 1)
        headers.setdefault(name.lower(), []).append(value.strip())
    else:
        raise ValueError("Too many HTTP headers")
    status = int(first.split(b" ", 2)[1]) if response else None
    length = headers.get(b"content-length", [])
    transfer = headers.get(b"transfer-encoding", [])
    if length and transfer:
        raise ValueError("Conflicting HTTP framing")
    if response and (head or status in (204, 304) or 100 <= status < 200):
        pass
    elif transfer == [b"chunked"]:
        total = 0
        while True:
            line = line_from(stream)
            lines.append(line)
            size_text = line[:-2].split(b";", 1)[0]
            if not re.fullmatch(rb"[0-9A-Fa-f]+", size_text):
                raise ValueError("Invalid chunk length")
            size = int(size_text, 16)
            total += size + len(line) + 2
            if total > MAX_BODY:
                raise ValueError("HTTP body too large")
            if not size:
                for _ in range(128):
                    trailer = line_from(stream)
                    lines.append(trailer)
                    if trailer == b"\r\n":
                        break
                else:
                    raise ValueError("Too many trailers")
                break
            chunk = exact(stream, size + 2)
            if not chunk.endswith(b"\r\n"):
                raise ValueError("Invalid chunk terminator")
            lines.append(chunk)
    elif transfer:
        raise ValueError("Unsupported transfer encoding")
    elif length:
        if len(length) != 1 or not length[0].isdigit() or len(length[0]) > 10 or int(length[0]) > MAX_BODY:
            raise ValueError("Invalid HTTP content length")
        lines.append(exact(stream, int(length[0])))
    elif response:
        body = stream.read(MAX_BODY + 1)
        if len(body) > MAX_BODY:
            raise ValueError("HTTP body too large")
        lines.append(body)
    return b"".join(lines), headers, status


class Listener(socketserver.ThreadingTCPServer):
    daemon_threads = False
    allow_reuse_address = os.name != "nt"

    def __init__(self, port, receive):
        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                self.request.settimeout(10)
                try:
                    receive(self)
                except (OSError, ValueError):
                    return

        try:
            super().__init__(("127.0.0.1", port), Handler)
        except OSError:
            if not port:
                raise
            super().__init__(("127.0.0.1", 0), Handler)
        self.port = self.server_address[1]
        self.thread = Thread(target=self.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        self.thread.start()

    def server_bind(self):
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        super().server_bind()

    def close(self):
        self.shutdown()
        self.server_close()
        self.thread.join()


def recording_proxy(journal, port, upstream_port, profile, attempt_ids, timeout):
    def receive(handler):
        raw, headers, _ = read_http(handler.rfile)
        attempt = headers.get(b"x-afterdev-attempt", [b""])[0].decode("ascii")
        if attempt not in attempt_ids:
            handler.wfile.write(b"HTTP/1.1 403 Forbidden\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            return
        exchange = "exchange-" + uuid4().hex
        journal.emit("http-request", {
            "exchangeId": exchange, "attemptId": attempt, "profile": profile, "upstreamPort": upstream_port,
        }, raw)
        try:
            with socket.create_connection(("127.0.0.1", upstream_port), timeout) as upstream:
                upstream.sendall(raw)
                with upstream.makefile("rb") as stream:
                    chunks = []
                    for _ in range(8):
                        chunk, _, status = read_http(stream, response=True, head=raw.startswith(b"HEAD "))
                        chunks.append(chunk)
                        if status >= 200:
                            break
                    else:
                        raise ValueError("No final HTTP response")
                    reply = b"".join(chunks)
        except (OSError, ValueError):
            journal.emit("http-timeout", {"exchangeId": exchange, "timedOut": True})
            handler.wfile.write(b"HTTP/1.1 504 Gateway Timeout\r\nContent-Length: 0\r\nConnection: close\r\n\r\n")
            return
        journal.emit("http-response", {"exchangeId": exchange, "timedOut": False}, reply)
        handler.wfile.write(reply)

    return Listener(port, receive)

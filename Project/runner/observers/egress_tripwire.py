"""Cooperative CPython fixture tripwire. Denies network outside the profile allowlist."""
import ipaddress
import json
import os
import socket
import sys
from threading import Event, Thread

from ..execution.canonical import canonical


class LocalEvents:
    def __init__(self, journal, token):
        self.journal = journal
        self.token = token
        self.socket = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.socket.bind(("127.0.0.1", 0))
        self.socket.settimeout(0.2)
        self.port = self.socket.getsockname()[1]
        self.stopped = Event()
        self.selftested = Event()
        self.thread = Thread(target=self.receive, daemon=True)
        self.thread.start()

    def receive(self):
        while not self.stopped.is_set():
            try:
                raw, _ = self.socket.recvfrom(16384)
            except TimeoutError:
                continue
            try:
                event = json.loads(raw)
                if event["token"] != self.token:
                    continue
                kind = event["kind"]
                envelope = event["envelope"]
                if self.journal.directory.name == "egress" and kind == "tripwire-selftest":
                    self.selftested.set()
                elif self.journal.directory.name == "egress" and kind == "egress-attempt":
                    self.journal.emit(kind, envelope)
                elif self.journal.directory.name == "storage" and kind == "commit-bracket":
                    self.journal.emit(kind, envelope)
            except (KeyError, TypeError, ValueError):
                continue

    def close(self):
        self.stopped.set()
        self.thread.join()
        self.socket.close()


def reporter(port, token):
    channel = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    channel.connect(("127.0.0.1", port))

    def report(kind, envelope):
        channel.send(canonical({"token": token, "kind": kind, "envelope": envelope}))

    return report


def install_tripwire(port, token, allowed_ports):
    report = reporter(port, token)
    probing = True

    def audit(event, arguments):
        if event in ("socket.connect", "socket.sendto"):
            address = arguments[1]
            if isinstance(address, tuple):
                host, target_port = address[:2]
                if host == "127.0.0.1" and target_port in allowed_ports:
                    return
            kind, target = "connect", str(address)
        elif event in ("socket.getaddrinfo", "socket.gethostbyname", "socket.gethostbyname_ex"):
            host = arguments[0]
            try:
                ipaddress.ip_address(host)
                return
            except ValueError:
                kind, target = "dns", str(host)
        elif event in ("socket.gethostbyaddr", "socket.getnameinfo"):
            kind, target = "dns", str(arguments[0])
        else:
            return
        if not probing:
            report("egress-attempt", {"attemptKind": kind, "target": target[:1024], "pid": os.getpid()})
        raise PermissionError("Synthetic fixture egress denied")

    sys.addaudithook(audit)
    checks = 0
    with socket.socket() as probe:
        try:
            probe.connect(("192.0.2.1", 9))
        except PermissionError:
            checks += 1
    try:
        socket.getaddrinfo("afterdev-selftest.invalid", 9)
    except PermissionError:
        checks += 1
    probing = False
    if checks == 2:
        report("tripwire-selftest", {})

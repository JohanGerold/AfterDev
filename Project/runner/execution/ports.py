import socket
from contextlib import contextmanager
from threading import Lock

_lock = Lock()
_claimed = set()


@contextmanager
def claim_app_port(preferred=0):
    """Keep other executions in this worker from reusing the app's recreate port."""
    with _lock:
        candidate = preferred if preferred not in _claimed else 0
        while True:
            with reserve_port(candidate) as port:
                if port not in _claimed:
                    _claimed.add(port)
                    break
            candidate = 0
    try:
        yield port
    finally:
        with _lock:
            _claimed.remove(port)


@contextmanager
def reserve_port(preferred=0):
    with socket.socket() as reservation:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            reservation.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            reservation.bind(("127.0.0.1", preferred))
        except OSError:
            if not preferred:
                raise
            reservation.bind(("127.0.0.1", 0))
        yield reservation.getsockname()[1]


DEFAULTS = {
    "A": {"app": 4101, "smtp-client": 7101, "smtp-agency": 7111, "pay": 7201},
    "B": {"app": 4102, "smtp-client": 7102, "pay": 7202},
}

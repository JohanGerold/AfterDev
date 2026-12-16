import ctypes
import math
import os
import platform
import socket
import time
from pathlib import Path

from .canonical import sha256, write_doc


def stamp():
    before = time.perf_counter_ns()
    utc = time.time_ns() // 1_000_000
    after = time.perf_counter_ns()
    return before, utc, after - before


class RunClock:
    def __init__(self):
        info = time.get_clock_info("perf_counter")
        tick = max(1, math.ceil(info.resolution * 1_000_000_000))
        frequency = None
        if os.name == "nt":
            measured = ctypes.c_longlong()
            kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            if not kernel.QueryPerformanceFrequency(ctypes.byref(measured)):
                raise ctypes.WinError(ctypes.get_last_error())
            frequency = measured.value
            uptime = kernel.GetTickCount64
            uptime.restype = ctypes.c_ulonglong
            boot = str((time.time_ns() // 1_000_000 - uptime()) // 1000)
        else:
            boot_file = Path("/proc/sys/kernel/random/boot_id")
            boot = boot_file.read_text().strip() if boot_file.is_file() else str(int(time.time() - time.monotonic()))
        boot_id = sha256(boot.encode())[:16]
        origin, utc, first = stamp()
        capture = max(first, *(stamp()[2] for _ in range(1024)))
        self.document = {
            "v": 1, "clockDomainId": f"perf_counter_ns@{socket.gethostname()}#{boot_id}", "bootId": boot_id,
            "implementation": info.implementation, "runtime": f"{platform.python_implementation()} {platform.python_version()}",
            "resolutionNs": tick, "qpcFrequencyHz": frequency, "originNs": origin, "originUtcMs": utc,
            "epsNs": tick + capture, "epsDerivation": {
                "tickNs": tick, "captureBoundNs": capture,
                "method": "Maximum elapsed perf-counter span around 1025 UTC capture samples at run start.",
            },
            "suspendToleranceMs": 1000,
        }

    @property
    def eps(self):
        return self.document["epsNs"]

    def finish(self, directory):
        end, utc, _ = stamp()
        write_doc(directory / "clock.json", {**self.document, "endNs": end, "endUtcMs": utc})

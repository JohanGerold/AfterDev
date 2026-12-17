"""Process-tree supervision for owned local subprocesses."""
import ctypes
import json
import os
import queue
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path
from uuid import uuid4

from .canonical import PROJECT

BOOTSTRAP = """import sys
if sys.stdin.buffer.readline() != b'launch\\n':
    raise SystemExit(125)
root, module = sys.argv[1:3]
sys.argv = [module, *sys.argv[4:]]
sys.path.insert(0, root)
import runpy
runpy.run_module(module, run_name='__main__')
"""


def isolated_env():
    approved = {"systemroot", "windir", "systemdrive", "temp", "tmp", "path", "lang", "lc_all",
                "localappdata", "programfiles", "programfiles(x86)", "afterdev_chromium"}
    return {key: value for key, value in os.environ.items() if key.lower() in approved}


if os.name == "nt":
    from ctypes import wintypes as wt

    class BasicLimits(ctypes.Structure):
        _fields_ = [
            ("PerProcessUserTimeLimit", ctypes.c_longlong), ("PerJobUserTimeLimit", ctypes.c_longlong),
            ("LimitFlags", wt.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
            ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wt.DWORD),
            ("Affinity", ctypes.c_size_t), ("PriorityClass", wt.DWORD), ("SchedulingClass", wt.DWORD),
        ]

    class ExtendedLimits(ctypes.Structure):
        _fields_ = [
            ("BasicLimitInformation", BasicLimits), ("IoInfo", ctypes.c_ulonglong * 6),
            ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t),
            ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t),
        ]

    kernel = ctypes.WinDLL("kernel32", use_last_error=True)

    def winfunc(name, result, *args):
        function = getattr(kernel, name)
        function.restype, function.argtypes = result, args
        return function

    create_job = winfunc("CreateJobObjectW", wt.HANDLE, ctypes.c_void_p, wt.LPCWSTR)
    set_information = winfunc("SetInformationJobObject", wt.BOOL, wt.HANDLE, ctypes.c_int, ctypes.c_void_p, wt.DWORD)
    assign = winfunc("AssignProcessToJobObject", wt.BOOL, wt.HANDLE, wt.HANDLE)
    terminate_job = winfunc("TerminateJobObject", wt.BOOL, wt.HANDLE, wt.UINT)
    query_job = winfunc("QueryInformationJobObject", wt.BOOL, wt.HANDLE, ctypes.c_int,
                        ctypes.c_void_p, wt.DWORD, ctypes.c_void_p)
    open_process = winfunc("OpenProcess", wt.HANDLE, wt.DWORD, wt.BOOL, wt.DWORD)
    close_handle = winfunc("CloseHandle", wt.BOOL, wt.HANDLE)


class WindowsJob:
    def __init__(self, pid):
        self.handle = create_job(None, None)
        if not self.handle:
            raise ctypes.WinError(ctypes.get_last_error())
        try:
            limits = ExtendedLimits()
            limits.BasicLimitInformation.LimitFlags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
            if not set_information(self.handle, 9, ctypes.byref(limits), ctypes.sizeof(limits)):
                raise ctypes.WinError(ctypes.get_last_error())
            process = open_process(0x0101, False, pid)  # PROCESS_SET_QUOTA | PROCESS_TERMINATE
            if not process:
                raise ctypes.WinError(ctypes.get_last_error())
            try:
                if not assign(self.handle, process):
                    raise ctypes.WinError(ctypes.get_last_error())
            finally:
                close_handle(process)
        except BaseException:
            self.close()
            raise

    def pids(self):
        size = 4096
        while True:
            buffer = ctypes.create_string_buffer(size)
            if query_job(self.handle, 3, buffer, size, None):
                _, count = (ctypes.c_uint32 * 2).from_buffer(buffer)
                pids = (ctypes.c_size_t * count).from_buffer(buffer, 8)
                return list(pids)
            error = ctypes.get_last_error()
            if error not in (122, 234) or size >= 1024 * 1024:
                raise ctypes.WinError(error)
            size *= 2

    def kill(self):
        if not terminate_job(self.handle, 1):
            raise ctypes.WinError(ctypes.get_last_error())

    def close(self):
        if self.handle:
            close_handle(self.handle)
            self.handle = None


class Group:
    def __init__(self, pid):
        self.pid = pid

    def pids(self):
        process_list = subprocess.run(["ps", "-A", "-o", "pid=,pgid=,stat="],
                                      check=True, capture_output=True, text=True, timeout=5)
        return [int(pid) for pid, group, state in map(str.split, process_list.stdout.splitlines())
                if int(group) == self.pid and not state.startswith("Z")]

    def kill(self):
        try:
            os.killpg(self.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    def close(self):
        pass


class Process:
    def __init__(self, module, key, *, env=None, cwd=None, args=(), rpc=False, log=None):
        self.key = f"{key}-{uuid4().hex[:12]}"
        self.started = time.perf_counter_ns()
        self.tree = None
        self.reads = queue.Queue()
        self.rpc_lock = threading.Lock()
        with Path(log).open("ab") if log else open(os.devnull, "wb") as error_log:
            self.child = subprocess.Popen(
                [sys.executable, "-I", "-B", "-c", BOOTSTRAP, str(PROJECT.parent), module, self.key, *args],
                cwd=cwd or PROJECT.parent, env={**isolated_env(), **(env or {})},
                stdin=subprocess.PIPE, stdout=subprocess.PIPE if rpc else error_log, stderr=error_log,
                start_new_session=os.name != "nt", bufsize=0,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == "nt" else 0,
            )
        try:
            self.tree = WindowsJob(self.child.pid) if os.name == "nt" else Group(self.child.pid)
            self.child.stdin.write(b"launch\n")
            self.child.stdin.flush()
        except BaseException:
            self.kill()
            raise
        if rpc:
            threading.Thread(target=self.read_output, daemon=True).start()

    def read_output(self):
        with self.child.stdout:
            for line in self.child.stdout:
                self.reads.put(line)
        self.reads.put(None)

    def send(self, value):
        self.child.stdin.write(json.dumps(value, ensure_ascii=True).encode() + b"\n")
        self.child.stdin.flush()

    def receive(self, timeout=35):
        try:
            raw = self.reads.get(timeout=timeout)
        except queue.Empty as exc:
            raise RuntimeError(f"Observer {self.key} timed out") from exc
        if raw is None:
            raise RuntimeError(f"Observer {self.key} exited ({self.child.poll()})")
        return json.loads(raw)

    def ask(self, operation, *args, timeout=35):
        with self.rpc_lock:
            self.send([operation, *args])
            return self.receive(timeout=timeout)["result"]

    def kill(self):
        if not self.tree:
            if self.child.poll() is None:
                self.child.kill()
            self.child.wait(timeout=10)
            self.child.stdin.close()
            return []
        try:
            self.tree.kill()
            self.child.wait(timeout=10)
            deadline = time.monotonic() + 5
            survivors = self.tree.pids()
            while survivors and time.monotonic() < deadline:
                time.sleep(0.025)
                survivors = self.tree.pids()
            return survivors
        finally:
            self.tree.close()
            self.tree = None
            self.child.stdin.close()

    def stop_observer(self):
        try:
            if self.child.poll() is None:
                self.send(["end"])
                self.child.wait(timeout=15)
        finally:
            self.kill()


def started(control, process, role):
    control.ask("process", "process-start", {
        "processKey": process.key, "role": role, "pid": process.child.pid, "startedNs": process.started,
    })


def exited(control, process):
    control.ask("process", "process-exit", {"processKey": process.key, "exitCode": process.child.poll()})


def census(control, process, pids):
    control.ask("process", "process-census", {
        "phase": "after-kill", "method": "job-object",
        "survivors": [{"processKey": process.key, "pid": pid} for pid in pids],
    })

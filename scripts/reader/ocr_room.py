"""How many OCR pages may be read at once on this machine, decided again before each page.

OCR_WORKERS pages run whatever else the machine does. Past them a page starts only while OCR_ROOM_IDLE of
the cores stand idle, up to the cores this process may use, and one at a time, so that the load of the last one shows
before the next is let in. With too little free memory a page waits, even under OCR_WORKERS, until another ends; one page
always runs.
"""
import os
import sys
import threading
import time

from . import limits


def _first(path: str) -> str:
    try:
        with open(path, encoding="ascii", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def cores() -> int:
    """The logical cores this process may use: its affinity, and a container's quota (cgroup v2)."""
    try:
        n = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        n = os.cpu_count() or 1
    quota = _first("/sys/fs/cgroup/cpu.max").split()
    if len(quota) == 2 and quota[0].isdigit() and quota[1].isdigit() and int(quota[1]):
        n = min(n, max(1, int(quota[0]) // int(quota[1])))
    return max(1, n)


def _windows_memory():
    import ctypes

    class Status(ctypes.Structure):  # MEMORYSTATUSEX
        _fields_ = [("length", ctypes.c_uint32), ("load", ctypes.c_uint32)] + [
            (n, ctypes.c_uint64) for n in ("total", "free", "page_total", "page_free", "virtual", "virtual_free", "extended")]
    s = Status()
    s.length = ctypes.sizeof(s)
    return s.free if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(s)) else None


def free_memory() -> int | None:
    """Bytes a new process could take without pushing another out; None where the system does not say."""
    if sys.platform == "win32":
        return _windows_memory()
    free = next((int(ln.split()[1]) * 1024 for ln in _first("/proc/meminfo").splitlines() if ln.startswith("MemAvailable:")), None)
    most, used = _first("/sys/fs/cgroup/memory.max").strip(), _first("/sys/fs/cgroup/memory.current").strip()
    if free is not None and most.isdigit() and used.isdigit():
        free = min(free, max(0, int(most) - int(used)))
    return free


def cpu_times() -> tuple[float, float] | None:
    """(idle, all) core time of the machine since it started, in one unit; None where the system does not say."""
    if sys.platform == "win32":
        import ctypes
        idle, kernel, user = ctypes.c_uint64(), ctypes.c_uint64(), ctypes.c_uint64()
        if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(idle), ctypes.byref(kernel), ctypes.byref(user)):
            return None
        return idle.value, kernel.value + user.value  # the kernel time holds the idle time
    head = _first("/proc/stat").split("\n", 1)[0].split()
    if head[:1] != ["cpu"]:
        return None
    ticks = [int(x) for x in head[1:9]]
    return ticks[3] + ticks[4], sum(ticks)


class Room:
    """The gate a page passes before it is read (`enter`) and leaves after (`leave`). `size` is the most pages it lets
    in at once."""

    def __init__(self):
        self._cores = cores()
        self._least = max(1, min(limits.OCR_WORKERS, self._cores))
        self.size = max(self._least, min(limits.OCR_WORKERS_MAX, self._cores))
        self._cond = threading.Condition()
        self._running = 0
        self._mark = self._times()

    @staticmethod
    def _times():
        return time.monotonic(), cpu_times()

    def _idle(self) -> bool:
        """Whether OCR_ROOM_IDLE of the cores stood idle since the last page was let in, seen over OCR_ROOM_SECONDS at least."""
        at, before = self._mark
        if time.monotonic() - at < limits.OCR_ROOM_SECONDS:
            return False
        self._mark = self._times()
        now, count = self._mark[1], os.cpu_count() or 1
        least = max(1, limits.OCR_ROOM_IDLE * count)
        if before is None or now is None:
            try:
                return count - os.getloadavg()[0] >= least
            except (AttributeError, OSError):
                return False
        spent = now[1] - before[1]
        return spent > 0 and (now[0] - before[0]) / spent * count >= least

    def _fits(self) -> bool:
        if self._running == 0:
            return True
        free = free_memory()
        if free is not None and free < limits.OCR_ROOM_FREE:
            return False
        if self._running < self._least:
            return True
        return self._running < self.size and (free is None or free >= 2 * limits.OCR_ROOM_FREE) and self._idle()

    def enter(self) -> None:
        with self._cond:
            while not self._fits():
                self._cond.wait(limits.OCR_ROOM_SECONDS)
            self._running += 1
            self._mark = self._times()

    def leave(self) -> None:
        with self._cond:
            self._running -= 1
            self._cond.notify()

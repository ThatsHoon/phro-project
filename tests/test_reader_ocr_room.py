"""How many OCR pages run at once: the floor on a busy machine, more while cores stand idle, fewer when memory is short,
and systems that say nothing of their load.

Run: python -I -X utf8 tests/test_reader_ocr_room.py
"""
import sys
import threading
import time
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from reader import limits, ocr_room  # noqa: E402

GB = 2**30


@contextmanager
def machine(cores=8, free=8 * GB, idle=0.0):
    """A machine of `cores` cores with `free` bytes and `idle` cores standing idle; each a value or a function."""
    ask = lambda v: v() if callable(v) else v  # noqa: E731
    spent = [0.0, 0.0]

    def times():
        if ask(idle) is None:
            return None
        spent[0] += ask(idle)
        spent[1] += cores
        return tuple(spent)
    old = ocr_room.cores, ocr_room.free_memory, ocr_room.cpu_times, ocr_room.os.cpu_count, limits.OCR_ROOM_SECONDS
    ocr_room.cores, ocr_room.free_memory, ocr_room.cpu_times = lambda: cores, lambda: ask(free), times
    ocr_room.os.cpu_count, limits.OCR_ROOM_SECONDS = lambda: cores, 0.01
    try:
        yield
    finally:
        ocr_room.cores, ocr_room.free_memory, ocr_room.cpu_times, ocr_room.os.cpu_count, limits.OCR_ROOM_SECONDS = old


def fill(room, pages=40, secs=0.4):
    """How many of `pages` get in within `secs` when none leaves; then all are let through."""
    got = []

    def page():
        room.enter()
        got.append(1)
    ts = [threading.Thread(target=page, daemon=True) for _ in range(pages)]
    for t in ts:
        t.start()
    time.sleep(secs)
    n = len(got)
    end = time.monotonic() + 20
    while any(t.is_alive() for t in ts) and time.monotonic() < end:
        if room._running:
            room.leave()
        time.sleep(0.002)
    assert not any(t.is_alive() for t in ts), "a page never got in"
    return n


def test_busy_machine_keeps_the_floor():
    for idle in (0.3, 2.5):
        with machine(cores=14, idle=idle):
            assert fill(ocr_room.Room()) == limits.OCR_WORKERS


def test_idle_cores_are_filled():
    with machine(cores=12, idle=5):
        assert fill(ocr_room.Room()) == 12
    with machine(cores=64, idle=60):
        assert fill(ocr_room.Room()) == limits.OCR_WORKERS_MAX


def test_stops_when_too_few_cores_are_idle():
    left = {"room": None}
    with machine(cores=12, idle=lambda: 7 - left["room"]._running if left["room"] else 7):
        left["room"] = ocr_room.Room()
        assert fill(left["room"]) == 5


def test_small_machine_runs_no_more_than_its_cores():
    with machine(cores=2, idle=2):
        assert fill(ocr_room.Room()) == 2
    with machine(cores=1, idle=1):
        assert fill(ocr_room.Room()) == 1


def test_short_memory_runs_one_page_at_a_time():
    with machine(cores=8, idle=8, free=limits.OCR_ROOM_FREE - 1):
        assert fill(ocr_room.Room()) == 1


def test_memory_for_the_floor_only_keeps_the_floor():
    with machine(cores=12, idle=12, free=limits.OCR_ROOM_FREE * 1.5):
        assert fill(ocr_room.Room()) == limits.OCR_WORKERS


def test_memory_that_runs_short_stops_the_next_page():
    box = {"room": None}
    with machine(cores=8, idle=8, free=lambda: limits.OCR_ROOM_FREE + (2 - (box["room"]._running if box["room"] else 0)) * 2**20):
        box["room"] = ocr_room.Room()
        assert fill(box["room"]) == 3


def test_unknown_load_and_memory_keep_the_floor():
    had = getattr(ocr_room.os, "getloadavg", None)
    if had:
        del ocr_room.os.getloadavg
    try:
        with machine(cores=8, idle=None, free=None):
            assert fill(ocr_room.Room()) == limits.OCR_WORKERS
    finally:
        if had:
            ocr_room.os.getloadavg = had


def test_load_average_stands_in_for_core_times():
    had = getattr(ocr_room.os, "getloadavg", None)
    ocr_room.os.getloadavg = lambda: (2.0, 2.0, 2.0)
    try:
        with machine(cores=8, idle=None):
            assert fill(ocr_room.Room()) == 8
    finally:
        if had:
            ocr_room.os.getloadavg = had
        else:
            del ocr_room.os.getloadavg


def test_container_limits():
    files = {"/sys/fs/cgroup/cpu.max": "250000 100000\n", "/proc/meminfo": "MemTotal: 9 kB\nMemAvailable: 8000000 kB\n",
             "/sys/fs/cgroup/memory.max": "2000000000\n", "/sys/fs/cgroup/memory.current": "500000000\n",
             "/proc/stat": "cpu  10 1 5 70 4 1 1 0 0 0\ncpu0 1 1 1 1\n"}
    old = ocr_room._first, ocr_room.sys.platform, ocr_room.os.cpu_count
    had = getattr(ocr_room.os, "sched_getaffinity", None)
    ocr_room._first, ocr_room.sys.platform = lambda p: files.get(p, ""), "linux"
    ocr_room.os.cpu_count, ocr_room.os.sched_getaffinity = lambda: 16, lambda pid: set(range(6))
    try:
        assert ocr_room.cores() == 2
        assert ocr_room.free_memory() == 1_500_000_000
        assert ocr_room.cpu_times() == (74, 92)
        files.update({"/sys/fs/cgroup/cpu.max": "max 100000\n", "/sys/fs/cgroup/memory.max": "max\n"})
        assert ocr_room.cores() == 6
        assert ocr_room.free_memory() == 8_192_000_000
        files.clear()
        assert ocr_room.free_memory() is None and ocr_room.cpu_times() is None
    finally:
        ocr_room._first, ocr_room.sys.platform, ocr_room.os.cpu_count = old
        if had:
            ocr_room.os.sched_getaffinity = had
        else:
            del ocr_room.os.sched_getaffinity


def test_this_machine_answers():
    assert ocr_room.cores() >= 1
    if sys.platform != "win32" and not sys.platform.startswith("linux"):
        return
    assert ocr_room.free_memory() > 0
    a = ocr_room.cpu_times()
    time.sleep(0.2)
    b = ocr_room.cpu_times()
    assert 0 <= b[0] - a[0] <= b[1] - a[1] and b[1] > a[1], (a, b)


def main():
    tests = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for t in tests:
        t()
        print(f"PASS {t.__name__}")
    print(f"\n{len(tests)}/{len(tests)} passed")


if __name__ == "__main__":
    main()

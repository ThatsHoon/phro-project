"""run_tests.py: each failing test named on its own line, a file that does not load reported, a skip shown,
the test thread pinned and the processes it starts left free.

Run: python -I -X utf8 tests/test_run_tests.py
"""
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import run_tests  # noqa: E402

PROBE = '''
import sys


def test_ok():
    pass


def test_bad():
    raise ValueError("boom  two")


def test_pinned():
    sys.path.insert(0, sys.argv[0].rsplit("run_tests", 1)[0])
    import ctypes
    import run_tests
    mask = run_tests.fast_cores()
    if mask:
        k32 = ctypes.WinDLL("kernel32")
        k32.GetCurrentProcess.restype = k32.GetCurrentThread.restype = ctypes.c_void_p
        k32.GetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p]
        k32.SetThreadAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
        k32.SetThreadAffinityMask.restype = ctypes.c_size_t
        mine, system = ctypes.c_size_t(), ctypes.c_size_t()
        assert k32.GetProcessAffinityMask(k32.GetCurrentProcess(), ctypes.byref(mine), ctypes.byref(system))
        assert mine.value == system.value, (mine.value, system.value)
        thread = k32.SetThreadAffinityMask(k32.GetCurrentThread(), mask)
        assert thread == mask, (thread, mask)
'''


def run_one(src: str):
    with tempfile.TemporaryDirectory() as d:
        f = Path(d) / "test_probe.py"
        f.write_text(src, encoding="utf-8")
        return subprocess.run([sys.executable, "-I", "-X", "utf8", str(HERE / "run_tests.py"), "--file", str(f)],
                              capture_output=True, text=True, encoding="utf-8")


def test_each_failure_named_and_counted():
    out = run_one(PROBE)
    fails = [ln for ln in out.stdout.splitlines() if ln.startswith("FAIL")]
    assert fails == ["FAIL tests/test_probe.py::test_bad ValueError boom two"], out.stdout + out.stderr
    assert out.stdout.splitlines()[-1] == "RAN 3 1" and out.returncode == 1, (out.stdout, out.returncode)


def test_a_long_file_does_not_run_a_later_conversion_out_of_time():
    out = run_one(f"import sys\nsys.path.append({str(HERE.parent / 'scripts')!r})\nimport reader\n\n\n"
                  "def test_a_long_one():\n    reader.STARTED -= 1000\n\n\n"
                  "def test_b_starts_afresh():\n    import time\n    assert time.monotonic() - reader.STARTED < 100\n")
    assert "RAN 2 0" in out.stdout, out.stdout + out.stderr

def test_a_file_that_does_not_load_has_no_count():
    out = run_one("raise ImportError('gone')\n")
    assert out.returncode != 0 and "RAN " not in out.stdout and "gone" in out.stderr, (out.stdout, out.stderr)


def test_skip_reason_runs_nothing():
    out = run_one("SKIP = 'no tool'\n\n\ndef test_x():\n    raise ValueError\n")
    assert out.stdout.splitlines() == ["SKIP tests/test_probe.py: no tool", "RAN 0 0"], (out.stdout, out.stderr)
    assert out.returncode == 0, out.returncode


def test_fast_cores_is_a_proper_subset_or_none():
    mask = run_tests.fast_cores()
    assert mask is None or 0 < bin(mask).count("1") < (run_tests.os.cpu_count() or 1), mask


def test_venvs_found_through_the_users_cache_reach_each_file():
    old = {k: run_tests.os.environ.pop(k, None) for k in ("PHRO_READER_CACHE", "PHRO_READER_PYENV",
                                                          "PHRO_READER_IMAGEENV", "CLAUDE_PLUGIN_DATA")}
    try:
        with tempfile.TemporaryDirectory() as d:
            run_tests.os.environ["PHRO_READER_CACHE"] = d
            (Path(d) / "pdf-venv.json").write_text('{"venv": "C:/somewhere/pdf-venv"}', encoding="utf-8")
            env = run_tests.venv_env()
            assert Path(env["PHRO_READER_PYENV"]) == Path("C:/somewhere/pdf-venv"), env
            run_tests.os.environ["PHRO_READER_PYENV"] = "off"
            assert "PHRO_READER_PYENV" not in run_tests.venv_env()
    finally:
        for k, v in old.items():
            run_tests.os.environ.pop(k, None)
            if v is not None:
                run_tests.os.environ[k] = v


def test_listing_counts_tests_without_running_them():
    import contextlib
    import io
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        run_tests.listing([Path(__file__)])
    line = buf.getvalue().strip()
    assert line.startswith("test_run_tests.py") and " 7  run_tests.py: each failing" in line, line


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("ok")


if __name__ == "__main__":
    main()

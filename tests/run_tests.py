"""Every test of this repository, each test function on its own, so a fix is checked against every other feature.

Run: python -I -X utf8 tests/run_tests.py [-k part ...] [-j jobs] [-v] [--list]

Each test file runs in its own process: each `test_` function and unittest method, or the file as a script when it has none. A failing
test prints as `FAIL tests/<file>::<test>` with its error, a file that does not load prints as `FAIL tests/<file>` with
the end of its output, and the run exits 1 when anything failed. A file whose module sets `SKIP` to a reason runs
nothing and prints as `SKIP tests/<file>: <reason>`. Timing tests compare CPU time with ceilings measured on a
performance core, so on a CPU whose cores differ in speed each file pins the thread that runs its tests to the fastest
class before it loads anything; the processes a test starts keep every core. Files run one at a time, each with its
own reader cache, a reader clock that starts again at each test (a conversion's deadline counts from the start of its
process, which a file of many tests outlives), and the pdf and image venvs the user's cache names: tests that wait on OCR workers against the
clock assume an otherwise idle machine, so -j N runs N files at once only when speed matters more. -k keeps the
files whose name holds any of the parts; --list prints each file's first docstring line and its number of tests
("main" for a script), without running them.
"""
import argparse
import ast
import importlib.util
import os
import runpy
import shutil
import subprocess
import sys
import tempfile
import time
import traceback
import unittest
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

HERE = Path(__file__).resolve().parent


def fast_cores() -> int | None:
    """The affinity mask of the fastest class of logical processors in group 0, on Windows when the classes differ;
    None otherwise. Layout of SYSTEM_CPU_SET_INFORMATION: learn.microsoft.com/windows/win32/api/winnt/
    ns-winnt-system_cpu_set_information (Size at 0, Group at 12, LogicalProcessorIndex at 14, EfficiencyClass at 18)."""
    if sys.platform != "win32":
        return None
    import ctypes
    k32 = ctypes.WinDLL("kernel32")
    need = ctypes.c_ulong()
    k32.GetSystemCpuSetInformation(None, 0, ctypes.byref(need), None, 0)
    buf = ctypes.create_string_buffer(need.value)
    if not need.value or not k32.GetSystemCpuSetInformation(buf, need, ctypes.byref(need), None, 0):
        return None
    raw, pos, classes = buf.raw, 0, {}
    while pos + 19 <= need.value:
        size = int.from_bytes(raw[pos:pos + 4], "little")
        if size < 19:
            break
        if int.from_bytes(raw[pos + 12:pos + 14], "little") == 0 and raw[pos + 14] < 64:
            classes[raw[pos + 18]] = classes.get(raw[pos + 18], 0) | 1 << raw[pos + 14]
        pos += size
    return classes[max(classes)] if len(classes) > 1 else None


def pin(mask: int) -> bool:
    """Keep the calling thread, which runs the tests, on the logical processors of `mask`. The processes a test starts
    inherit the process's mask, not the thread's, so a worker a test waits on keeps the whole machine."""
    import ctypes
    k32 = ctypes.WinDLL("kernel32")
    k32.GetCurrentThread.restype = ctypes.c_void_p
    k32.SetThreadAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    k32.SetThreadAffinityMask.restype = ctypes.c_size_t
    return bool(k32.SetThreadAffinityMask(k32.GetCurrentThread(), mask))


def venv_env() -> dict:
    """The optional venvs as the user's own cache names them, as env vars for a test file whose reader cache is a
    temp folder (the venv pointers live in the cache); a kind whose variable is already set keeps it."""
    sys.path.insert(0, str(HERE.parent / "scripts"))
    from reader import pyenv
    return {pyenv._ENV[k]: str(pyenv.venv_dir(k)) for k in pyenv.KINDS if pyenv._ENV[k] not in os.environ}


def run_case(case, method) -> None:
    """One method of a unittest class, setUp and cleanups included; its first failure is raised."""
    result = unittest.TestResult()
    case(method).run(result)
    for _, text in result.errors + result.failures:
        raise AssertionError(text.strip().splitlines()[-1])


def run_file(path: Path, verbose: bool) -> int:
    """Run each test function of one file in name order; print a FAIL line for each that raises. Returns the count."""
    sys.path.insert(0, str(path.parent))
    spec = importlib.util.spec_from_file_location(path.stem, path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[path.stem] = mod
    spec.loader.exec_module(mod)
    if getattr(mod, "SKIP", None):
        print(f"SKIP tests/{path.name}: {mod.SKIP}", flush=True)
        print("RAN 0 0", flush=True)
        return 0
    names = sorted(n for n in vars(mod) if n.startswith("test_") and callable(getattr(mod, n)))
    cases = {f"{k}.{m}": (c, m) for k, c in sorted(vars(mod).items()) if isinstance(c, type) and issubclass(c, unittest.TestCase)
             and c.__module__ == mod.__name__ for m in unittest.TestLoader().getTestCaseNames(c)}
    names += cases
    if not names:
        names = ["__main__"]
    bad = 0
    for name in names:
        if "reader" in sys.modules:
            sys.modules["reader"].STARTED = time.monotonic()
        try:
            if name == "__main__":
                runpy.run_path(str(path), run_name="__main__")
            elif name in cases:
                run_case(*cases[name])
            else:
                getattr(mod, name)()
        except SystemExit as e:
            if e.code not in (None, 0):
                bad += 1
                print(f"FAIL tests/{path.name}::{name} exit {e.code}", flush=True)
        except Exception as e:  # noqa: BLE001
            bad += 1
            print(f"FAIL tests/{path.name}::{name} {type(e).__name__} {' '.join(str(e).split())[:400]}", flush=True)
            if verbose:
                traceback.print_exc(file=sys.stdout)
    print(f"RAN {len(names)} {bad}", flush=True)
    return bad


def listing(files: list[Path]) -> None:
    for f in files:
        tree = ast.parse(f.read_text(encoding="utf-8"))
        doc = (ast.get_docstring(tree) or "").strip().split("\n")[0]
        n = sum(isinstance(x, ast.FunctionDef) and x.name.startswith("test_") for top in tree.body
                for x in (top.body if isinstance(top, ast.ClassDef) else [top]))
        print(f"{f.name:40} {n or 'main':>4}  {doc}")


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("-k", nargs="*", default=[])
    ap.add_argument("-j", type=int, default=1)
    ap.add_argument("-v", action="store_true")
    ap.add_argument("--list", action="store_true")
    ap.add_argument("--file")
    a = ap.parse_args()
    mask = fast_cores()
    if a.file:
        if mask:
            pin(mask)
        return 1 if run_file(Path(a.file).resolve(), a.v) else 0
    files = [f for f in sorted(HERE.glob("test_*.py")) if not a.k or any(k in f.name for k in a.k)]
    if a.list:
        listing(files)
        return 0
    venvs = venv_env()
    cache = tempfile.mkdtemp(prefix="reader-cache-")

    def one(f: Path):
        cmd = [sys.executable, "-I", "-X", "utf8", str(Path(__file__).resolve()), "--file", str(f)]
        env = dict(os.environ, **venvs, PHRO_READER_CACHE=str(Path(cache) / f.stem))
        out = subprocess.run(cmd + (["-v"] if a.v else []), cwd=HERE.parent, env=env, capture_output=True,
                             text=True, encoding="utf-8", errors="replace")
        return f, out

    ran = failed = broken = skipped = 0
    try:
        with ThreadPoolExecutor(a.j) as pool:
            for fut in as_completed([pool.submit(one, f) for f in files]):
                f, out = fut.result()
                lines = out.stdout.splitlines()
                skips = [ln for ln in lines if ln.startswith("SKIP ")]
                if skips:
                    skipped += 1
                    print(skips[0])
                tail = [ln for ln in lines if ln.startswith("RAN ")]
                if not tail:
                    broken += 1
                    print(f"FAIL tests/{f.name} exit {out.returncode}")
                    print("\n".join((out.stdout + out.stderr).strip().splitlines()[-8:]))
                    continue
                n, bad = map(int, tail[-1].split()[1:])
                ran, failed = ran + n, failed + bad
                if bad:
                    print("\n".join(ln for ln in lines if a.v and not ln.startswith("RAN ") or ln.startswith("FAIL")))
    finally:
        shutil.rmtree(cache, ignore_errors=True)
    print(f"{len(files)} files, {ran} tests, {failed} failed, {skipped} files skipped, {broken} files did not run")
    return 1 if failed or broken else 0


if __name__ == "__main__":
    sys.exit(main())

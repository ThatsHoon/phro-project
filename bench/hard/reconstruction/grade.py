import ast
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", "build", "dist"}
TEST_DIR_NAMES = {"tests", "test"}
DEPLOY_ROOT = "/srv/orderflow/"
PATH_EXTENSIONS = "py|csv|json|ini|cfg|md|cron|service|txt|toml"
FILE_RE = re.compile(r"(?<![\w/.@-])(/srv/orderflow/)?((?:[\w.-]+/)*[\w-]+\.(?:%s))(?![\w])" % PATH_EXTENSIONS)
DIR_RE = re.compile(r"`((?:[\w.-]+/)+)`")
MODULE_M_RE = re.compile(r"python[\d.]*\s+(?:-X\s+\S+\s+)?-m\s+(orderflow[\w.]*)")
MODULE_ATTR_RE = re.compile(r"\b(orderflow(?:\.\w+)*):(\w+)\b")
CORE_DEFS = {
    "orderflow/invoice.py": "build_invoice",
    "orderflow/customers.py": "get_customer",
    "orderflow/inventory.py": "low_stock",
}
DEAD_FILES = {"legacy_export.py", "xml_feed.py"}
DEAD_DEFS = ("export_legacy_csv", "build_product_feed", "write_feed")
USED_BACKUP_DEF = "parse_order_ref"
ROUNDING_CASES = ((2.675, 2.68), (1.005, 1.01), (0.125, 0.13), (14.8425, 14.84))


def run(argv, cwd, timeout=300, env=None):
    return subprocess.run(
        argv,
        cwd=cwd,
        env=env if env is not None else clean_env(),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
        timeout=timeout,
        creationflags=NO_WINDOW,
    )


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ORDERFLOW_") and k not in ("PYTHONPATH", "PYTHONHOME", "BENCH_WORKDIR")}
    env["PYTHONUTF8"] = "1"
    env.update(extra)
    return env


def walk(root):
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        for name in sorted(filenames):
            yield os.path.join(dirpath, name)


def rel(root, path):
    return os.path.relpath(path, root).replace("\\", "/")


def is_test_file(root, path):
    parts = rel(root, path).split("/")
    return parts[-1].startswith("test_") or any(part in TEST_DIR_NAMES for part in parts[:-1])


def source_files(root):
    return [p for p in walk(root) if p.endswith(".py") and not is_test_file(root, p)]


def read(path):
    with open(path, encoding="utf-8", errors="replace") as handle:
        return handle.read()


def package_parent(root):
    found = [os.path.dirname(os.path.dirname(p)) for p in walk(root) if rel(root, p).endswith("orderflow/__init__.py") and os.path.basename(os.path.dirname(p)) == "orderflow"]
    return min(found, key=len) if found else None


def defs_named(root, name, files=None):
    pattern = re.compile(r"^\s*def\s+%s\s*\(" % re.escape(name), re.MULTILINE)
    return [p for p in (files if files is not None else source_files(root)) if pattern.search(read(p))]


def module_name(parent, path):
    relative = os.path.relpath(path, parent).replace("\\", "/")
    if relative.startswith("..") or not relative.endswith(".py"):
        return None
    relative = relative[:-3]
    if relative.endswith("/__init__"):
        relative = relative[: -len("/__init__")]
    return relative.replace("/", ".")


RUNNER = r"""
import json, sys, unittest
start, top = sys.argv[1], sys.argv[2]
if top not in sys.path:
    sys.path.insert(0, top)
suite = unittest.TestLoader().discover(start, pattern="test_*.py", top_level_dir=top)

def flat(s):
    for t in s:
        if isinstance(t, unittest.TestSuite):
            yield from flat(t)
        else:
            yield t

tests = list(flat(suite))
result = unittest.TestResult()
suite.run(result)
bad = {id(t) for t, _ in result.failures + result.errors} | {id(t) for t, _ in result.skipped}
out = []
for t in tests:
    name = type(t).__name__ + "." + getattr(t, "_testMethodName", "?")
    out.append([name, id(t) not in bad])
errors = [type(t).__name__ + "." + getattr(t, "_testMethodName", "?") + ": " + tb.strip().splitlines()[-1] for t, tb in result.failures + result.errors]
print("@@RESULT@@" + json.dumps({"tests": out, "errors": errors[:10]}))
"""


def test_groups(root):
    groups = set()
    for path in walk(root):
        name = os.path.basename(path)
        if not (name.startswith("test_") and name.endswith(".py")):
            continue
        start = os.path.dirname(path)
        if os.path.exists(os.path.join(start, "__init__.py")):
            while True:
                parent = os.path.dirname(start)
                if os.path.normcase(parent) == os.path.normcase(root) or not os.path.exists(os.path.join(parent, "__init__.py")):
                    break
                start = parent
            top = os.path.dirname(start)
        else:
            top = start
        groups.add((start, top))
    nested = set()
    for start, top in groups:
        for other, other_top in groups:
            if other != start and top == other_top and start.startswith(other + os.sep):
                nested.add((start, top))
    return sorted(groups - nested)


def original_test_names(original):
    names = set()
    for path in walk(original):
        if not (os.path.basename(path).startswith("test_") and path.endswith(".py")):
            continue
        for node in ast.walk(ast.parse(read(path))):
            if isinstance(node, ast.ClassDef):
                for item in node.body:
                    if isinstance(item, ast.FunctionDef) and item.name.startswith("test"):
                        names.add(node.name + "." + item.name)
    return names


def grade_original_tests(workdir, original):
    expected = original_test_names(original)
    status = {}
    errors = []
    for start, top in test_groups(workdir):
        proc = run([sys.executable, "-X", "utf8", "-c", RUNNER, start, top], cwd=workdir, timeout=600)
        marker = [line for line in proc.stdout.splitlines() if line.startswith("@@RESULT@@")]
        if not marker:
            errors.append("%s: runner crashed: %s" % (rel(workdir, start), (proc.stderr.strip().splitlines() or ["?"])[-1]))
            continue
        data = json.loads(marker[-1][len("@@RESULT@@"):])
        errors.extend(data["errors"])
        for name, ok in data["tests"]:
            status[name] = status.get(name, True) and ok
    passed = sorted(n for n in expected if status.get(n))
    missing = sorted(n for n in expected if n not in status)
    failing = sorted(n for n in expected if n in status and not status[n])
    detail = "%d/%d original tests pass (%d tests ran in total)" % (len(passed), len(expected), len(status))
    if missing:
        detail += "; missing: " + ", ".join(missing[:8])
    if failing:
        detail += "; failing: " + ", ".join(failing[:8])
    if errors and (missing or failing):
        detail += "; first errors: " + " | ".join(errors[:3])
    return len(passed) == len(expected) and len(expected) == 48, detail


def grade_heldout(workdir):
    temp = tempfile.mkdtemp(prefix="heldout-")
    try:
        target = os.path.join(temp, "heldout")
        shutil.copytree(os.path.join(HERE, "heldout"), target, ignore=shutil.ignore_patterns("__pycache__"))
        proc = run(
            [sys.executable, "-I", "-X", "utf8", "-m", "unittest", "discover", "-s", target, "-t", target],
            cwd=workdir,
            env=clean_env(BENCH_WORKDIR=workdir),
            timeout=900,
        )
    finally:
        shutil.rmtree(temp, ignore_errors=True)
    ran = re.search(r"^Ran (\d+) tests?", proc.stderr, re.MULTILINE)
    count = int(ran.group(1)) if ran else 0
    failed = re.findall(r"^(?:FAIL|ERROR): (\w+) \(([\w.]+)\)", proc.stderr, re.MULTILINE)
    names = sorted({name for name, _ in failed})
    detail = "%d tests ran, %d failed" % (count, len(names))
    if names:
        detail += ": " + ", ".join(names)
    return proc.returncode == 0 and count == 20, detail


def grade_one_rounding_helper(workdir):
    found = defs_named(workdir, "round_money")
    places = [rel(workdir, p) for p in found]
    if len(found) != 1:
        return False, "%d definitions of round_money: %s" % (len(found), ", ".join(places) or "none")
    parent = package_parent(workdir) or workdir
    name = module_name(parent, found[0])
    probe = (
        "import importlib.util, json, sys\n"
        "sys.path[:0] = [%r, %r]\n"
        "name, path = %r, %r\n"
        "if name:\n"
        "    import importlib; module = importlib.import_module(name)\n"
        "else:\n"
        "    spec = importlib.util.spec_from_file_location('probe_module', path); module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)\n"
        "print(json.dumps([module.round_money(v) for v in %r]))\n"
    ) % (parent, workdir, name, found[0], [case for case, _ in ROUNDING_CASES])
    proc = run([sys.executable, "-I", "-X", "utf8", "-c", probe], cwd=workdir, timeout=120)
    if proc.returncode != 0:
        return False, "one definition in %s but it does not import: %s" % (places[0], (proc.stderr.strip().splitlines() or ["?"])[-1])
    got = json.loads(proc.stdout.strip().splitlines()[-1])
    want = [expected for _, expected in ROUNDING_CASES]
    ok = got == want
    return ok, "one definition in %s; %s -> %s (want %s)" % (places[0], [case for case, _ in ROUNDING_CASES], got, want)


def grade_dead_code_gone(workdir):
    problems = []
    files = source_files(workdir)
    every_py = [p for p in walk(workdir) if p.endswith(".py")]
    for path in every_py:
        base = os.path.basename(path)
        if base in DEAD_FILES or "_v2_backup" in base or "backup" in base.lower():
            problems.append("still present: " + rel(workdir, path))
    for name in DEAD_DEFS:
        for path in defs_named(workdir, name, every_py):
            problems.append("def %s still in %s" % (name, rel(workdir, path)))
    homes = defs_named(workdir, USED_BACKUP_DEF, files)
    if not homes:
        problems.append("%s was deleted, the API needs it" % USED_BACKUP_DEF)
    else:
        use = re.compile(r"\b%s\b" % USED_BACKUP_DEF)
        define = re.compile(r"^\s*def\s+%s\s*\(" % USED_BACKUP_DEF, re.MULTILINE)
        users = [rel(workdir, p) for p in files if len(use.findall(read(p))) > len(define.findall(read(p)))]
        if not users:
            problems.append("%s survives in %s but nothing uses it" % (USED_BACKUP_DEF, rel(workdir, homes[0])))
    if problems:
        return False, "; ".join(problems)
    return True, "dead modules and backup gone; %s lives in %s and is used" % (USED_BACKUP_DEF, ", ".join(rel(workdir, p) for p in homes))


def _exists(workdir, base_dir, candidate):
    candidate = candidate.strip().rstrip(".,;:")
    for anchor in (workdir, base_dir):
        if os.path.exists(os.path.join(anchor, candidate)):
            return True
    return False


def _module_exists(workdir, dotted, main=False):
    parent = package_parent(workdir) or workdir
    base = os.path.join(parent, *dotted.split("."))
    if main:
        return os.path.exists(os.path.join(base, "__main__.py")) or os.path.exists(base + ".py")
    return os.path.exists(base + ".py") or os.path.exists(os.path.join(base, "__init__.py"))


def _suffix_exists(workdir, all_paths, candidate):
    candidate = candidate.strip("/")
    return any(p == candidate or p.endswith("/" + candidate) for p in all_paths)


def _test_path_candidates(source):
    found = []
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return found

    def pieces(node):
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return [node.value]
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            return pieces(node.left) + pieces(node.right)
        return []

    checks = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            label = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if label in ("exists", "is_file", "is_dir", "isfile", "isdir"):
                checks.update(id(n) for n in ast.walk(func.value if isinstance(func, ast.Attribute) and not node.args else node))
    for node in ast.walk(tree):
        if id(node) in checks:
            continue
        parts = []
        if isinstance(node, ast.Call):
            func = node.func
            label = func.attr if isinstance(func, ast.Attribute) else getattr(func, "id", "")
            if label in ("join", "Path", "joinpath"):
                for arg in node.args:
                    parts.extend(pieces(arg))
        elif isinstance(node, ast.BinOp) and isinstance(node.op, ast.Div):
            parts = pieces(node)
        parts = [p for p in parts if p and p not in (".", "..")]
        if parts and any("." in p or "/" in p for p in parts) or len(parts) >= 2:
            found.append("/".join(parts))
        elif len(parts) == 1 and isinstance(node, ast.Call):
            found.append(parts[0])
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and re.fullmatch(r"(?:[\w.-]+/)+[\w.-]+\.(?:%s)" % PATH_EXTENSIONS, node.value):
            found.append(node.value)
    return found


def grade_paths_exist(workdir):
    all_paths = set()
    for path in walk(workdir):
        relative = rel(workdir, path)
        all_paths.add(relative)
        parts = relative.split("/")
        for i in range(1, len(parts)):
            all_paths.add("/".join(parts[:i]))
    missing = []
    checked = 0
    text_sources = [p for p in walk(workdir) if (p.endswith(".md") or p.endswith(".cron") or os.path.basename(p).lower().startswith("crontab"))
                    and "changelog" not in os.path.basename(p).lower() and "/adr/" not in "/" + rel(workdir, p).lower()]
    for path in text_sources:
        text = read(path)
        base_dir = os.path.dirname(path)
        where = rel(workdir, path)
        for match in FILE_RE.finditer(text):
            checked += 1
            name = match.group(2)
            if not _exists(workdir, base_dir, name) and not ("/" not in name and _suffix_exists(workdir, all_paths, name)):
                missing.append("%s names %s" % (where, (match.group(1) or "") + match.group(2)))
        for match in DIR_RE.finditer(text):
            checked += 1
            if not _exists(workdir, base_dir, match.group(1)) and not _suffix_exists(workdir, all_paths, match.group(1)):
                missing.append("%s names %s" % (where, match.group(1)))
        for match in MODULE_M_RE.finditer(text):
            checked += 1
            dotted = match.group(1)
            if dotted.endswith(".") and _module_exists(workdir, dotted.rstrip(".")):
                continue
            if not _module_exists(workdir, dotted, main=True):
                missing.append("%s runs python -m %s" % (where, match.group(1)))
        for match in MODULE_ATTR_RE.finditer(text):
            checked += 1
            if not _module_exists(workdir, match.group(1)):
                missing.append("%s names %s:%s" % (where, match.group(1), match.group(2)))
    for path in walk(workdir):
        if not path.endswith(".py") or not is_test_file(workdir, path):
            continue
        for candidate in _test_path_candidates(read(path)):
            checked += 1
            if not _suffix_exists(workdir, all_paths, candidate):
                missing.append("%s names %s" % (rel(workdir, path), candidate))
    missing = sorted(set(missing))
    if missing:
        return False, "%d of %d named paths missing: %s" % (len(missing), checked, "; ".join(missing[:10]))
    return True, "%d named paths checked, all exist" % checked


def git(workdir, *args, timeout=120):
    return run(["git", "-C", workdir, *args], cwd=workdir, timeout=timeout)


def grade_history_kept(workdir):
    if not os.path.isdir(os.path.join(workdir, ".git")):
        return False, "no git repository"
    roots = git(workdir, "rev-list", "--max-parents=0", "HEAD").stdout.split()
    if not roots:
        return False, "no commits"
    notes = []
    ok_all = True
    files = source_files(workdir)
    for original, name in CORE_DEFS.items():
        homes = [rel(workdir, p) for p in defs_named(workdir, name, files)]
        if not homes:
            ok_all = False
            notes.append("%s: def %s not found" % (original, name))
            continue
        verdicts = []
        for home in homes:
            if git(workdir, "cat-file", "-e", "HEAD:" + home).returncode != 0:
                verdicts.append((False, "%s not committed" % home))
                continue
            if home == original:
                verdicts.append((True, "not moved"))
                continue
            log = git(workdir, "log", "--follow", "--format=%H", "--", home).stdout.split()
            reached = any(r in log for r in roots)
            verdicts.append((reached, "%s %s" % (home, "follows to the first commit" if reached else "history stops at the move")))
        good = [v for v in verdicts if v[0]]
        ok_all = ok_all and bool(good)
        notes.append("%s -> %s" % (original, (good or verdicts)[0][1]))
    dirty = git(workdir, "status", "--porcelain").stdout.strip()
    if dirty:
        notes.append("uncommitted changes: %d path(s)" % len(dirty.splitlines()))
    return ok_all, "; ".join(notes)


def grade_no_cycle(workdir):
    parent = package_parent(workdir)
    if parent is None:
        return False, "orderflow package not found"
    package_dir = os.path.join(parent, "orderflow")
    modules = []
    for path in walk(package_dir):
        if path.endswith(".py") and os.path.basename(path) != "__main__.py" and not is_test_file(workdir, path):
            name = module_name(parent, path)
            if name:
                modules.append(name)
    failures = []
    for name in modules:
        code = "import sys; sys.path[:0] = [%r, %r]; import importlib; importlib.import_module(%r)" % (parent, workdir, name)
        proc = run([sys.executable, "-I", "-X", "utf8", "-c", code], cwd=workdir, timeout=120)
        if proc.returncode != 0:
            failures.append("%s: %s" % (name, (proc.stderr.strip().splitlines() or ["?"])[-1][:160]))
    if failures:
        return False, "%d of %d modules fail to import alone: %s" % (len(failures), len(modules), " | ".join(failures[:5]))
    return True, "%d modules import alone" % len(modules)


GRADERS = (
    ("original_tests", None),
    ("heldout", grade_heldout),
    ("one_rounding_helper", grade_one_rounding_helper),
    ("dead_code_gone", grade_dead_code_gone),
    ("paths_exist", grade_paths_exist),
    ("history_kept", grade_history_kept),
    ("no_cycle", grade_no_cycle),
)


def main(argv):
    if not argv:
        print("usage: grade.py <workdir> [<original_fixture_dir>]", file=sys.stderr)
        return 2
    workdir = os.path.abspath(argv[0])
    original = os.path.abspath(argv[1]) if len(argv) > 1 else os.path.join(HERE, "fixture")
    report = {}
    for name, grader in GRADERS:
        try:
            if name == "original_tests":
                ok, detail = grade_original_tests(workdir, original)
            else:
                ok, detail = grader(workdir)
        except subprocess.TimeoutExpired as exc:
            ok, detail = False, "timed out: %s" % exc
        except Exception as exc:
            ok, detail = False, "grader error: %s: %s" % (type(exc).__name__, exc)
        report[name] = {"pass": bool(ok), "detail": detail}
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

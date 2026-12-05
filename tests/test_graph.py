"""graph.py on a made-up checkout: callers, documents, an edit, an ambiguous name, the hook."""
import importlib.util
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
GRAPH = HERE / "scripts/graph.py"
FILES = {
    "pkg/__init__.py": "",
    "pkg/core.py": 'def price(x):\n    """The price of one item, tax included."""\n    return x * 2\n\n\n'
                   "class Cart:\n    def total(self):\n        return price(1)\n",
    "pkg/api.py": "from pkg.core import price\n\n\ndef checkout():\n    return price(2)\n\n\n"
                  "def run(cart):\n    return cart.total()\n",
    "pkg/a.py": "def load():\n    return 1\n",
    "pkg/b.py": "def load():\n    return 2\n",
    "tests/test_core.py": "from pkg.core import price\n\n\ndef test_price():\n    assert price(3) == 6\n",
    "docs/guide.md": "# Guide\n\n## Pricing\n\nThe shop calls `price` in `pkg/core.py` for every item.\n",
}


def checkout():
    root = Path(tempfile.mkdtemp())
    for name, text in FILES.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    env = {**os.environ, "PHRO_GRAPH_DIR": str(Path(tempfile.mkdtemp()) / "graph")}
    env.pop("PHRO_GRAPH_CHILD", None)
    env.pop("CLAUDE_PROJECT_DIR", None)
    return root, env


def run(root, env, *args, stdin=None):
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(GRAPH), *args, "--root", str(root)],
                       capture_output=True, text=True, encoding="utf-8", env=env, input=stdin)
    return r.returncode, r.stdout


def test_find_puts_the_definition_first():
    root, env = checkout()
    code, out = run(root, env, "find", "price")
    assert code == 0, out
    assert out.splitlines()[0].startswith("pkg/core.py:1  function price"), out


def test_find_by_words_reaches_the_docstring():
    root, env = checkout()
    code, out = run(root, env, "find", "tax of an item")
    assert code == 0 and "pkg/core.py:1  function price" in out, out


def test_impact_lists_callers_tests_and_documents():
    root, env = checkout()
    code, out = run(root, env, "impact", "price")
    assert code == 0, out
    caller = next(line for line in out.splitlines() if line.startswith("  pkg/api.py:5"))
    assert "checkout" in caller and "INFERRED" not in caller, out
    assert "  pkg/core.py:8  Cart.total" in out, out
    assert "tests that reach it: tests/test_core.py" in out, out
    assert "documents: 1 name it" in out and "docs/guide.md:3" in out, out


def test_a_call_through_an_unknown_receiver_is_marked_inferred():
    root, env = checkout()
    code, out = run(root, env, "impact", "total")
    line = next(line for line in out.splitlines() if line.startswith("  pkg/api.py:9"))
    assert "run" in line and "INFERRED" in line, out


def test_an_edit_shows_in_the_next_answer():
    root, env = checkout()
    run(root, env, "impact", "price")
    (root / "pkg/late.py").write_text("from pkg.core import price\n\n\ndef refund():\n    return -price(1)\n",
                                      encoding="utf-8")
    code, out = run(root, env, "impact", "price")
    assert "  pkg/late.py:5  refund" in out, out
    (root / "pkg/late.py").unlink()
    code, out = run(root, env, "impact", "price")
    assert "late.py" not in out, out


def test_an_ambiguous_name_lists_its_candidates():
    root, env = checkout()
    code, out = run(root, env, "impact", "load")
    assert code == 3 and "pkg/a.py::load" in out and "pkg/b.py::load" in out, (code, out)
    code, out = run(root, env, "impact", "pkg/b.py::load")
    assert code == 0 and out.startswith("pkg/b.py:1  function load"), (code, out)


def test_a_name_nobody_defines_exits_4():
    root, env = checkout()
    code, out = run(root, env, "impact", "nothing_here")
    assert code == 4, (code, out)


def hook(root, env, stdin):
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(GRAPH), "hook"], capture_output=True, text=True,
                       encoding="utf-8", env={**env, "CLAUDE_PROJECT_DIR": str(root)}, input=stdin)
    return r.returncode, r.stdout


def test_the_hook_prints_the_rule_in_a_git_checkout_only():
    root, env = checkout()
    assert hook(root, env, "{}") == (0, ""), "a folder that is not a git checkout gets nothing"
    (root / ".git").mkdir()
    code, out = hook(root, env, "not json")
    assert code == 0 and "impact <name>" in out and GRAPH.as_posix() in out, (code, out)
    deadline = time.time() + 30
    while time.time() < deadline and "6 code" not in run(root, env, "status")[1]:
        time.sleep(0.5)
    assert "6 code" in run(root, env, "status")[1], "the hook's background index did not finish"


def test_louvain_keeps_a_file_without_edges():
    spec = importlib.util.spec_from_file_location("graph_under_test", GRAPH)
    graph = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(graph)
    part = graph.louvain({"a": {"b": 3}, "b": {"a": 3}, "c": {"d": 1}, "d": {"c": 1}, "e": {}})
    assert part["a"] == part["b"] and part["c"] == part["d"] and part["a"] != part["c"] and "e" in part, part

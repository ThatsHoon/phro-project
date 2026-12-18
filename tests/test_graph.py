"""graph.py on a made-up checkout: callers, documents, an edit, an ambiguous name, the hook."""
import importlib.util
import json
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
KOTLIN = """package app

class Shop(val tax: Int) {
    fun priceOf(x: Int): Int {
        return x * tax
    }

    fun total(): Int = priceOf(1)
}

fun checkout(shop: Shop): Int {
    val till = Till()
    return shop.priceOf(2)
}

object Till {
    fun open() = 1
}
"""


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


def test_the_hook_prints_the_rule_at_once_in_a_git_checkout():
    root, env = checkout()
    (root / ".git").mkdir()
    code, out = hook(root, env, "not json")
    assert code == 0 and "impact <name>" in out and GRAPH.as_posix() in out, (code, out)
    deadline = time.time() + 30
    while time.time() < deadline and "6 code" not in run(root, env, "status")[1]:
        time.sleep(0.5)
    assert "6 code" in run(root, env, "status")[1], "the hook's background index did not finish"


def test_the_hook_waits_for_an_index_with_code_in_a_plain_folder():
    root, env = checkout()
    assert hook(root, env, "{}") == (0, ""), "a folder that is not a git checkout gets nothing before it is indexed"
    deadline = time.time() + 30
    while time.time() < deadline and "6 code" not in run(root, env, "status")[1]:
        time.sleep(0.5)
    code, out = hook(root, env, "{}")
    assert code == 0 and "impact <name>" in out, (code, out)


def test_a_plain_folder_reads_its_gitignore_and_the_checkouts_inside_it():
    root, env = checkout()
    (root / ".gitignore").write_text("old/\n", encoding="utf-8")
    for name in ("old/core.py", "app/shop.py"):
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text("def price_of_app():\n    return 1\n", encoding="utf-8")
    subprocess.run(["git", "init", "-q", str(root / "app")], check=True, capture_output=True)
    code, out = run(root, env, "find", "price_of_app")
    assert code == 0 and "app/shop.py:1  function price_of_app" in out and "old/" not in out, (code, out)


def test_find_reaches_korean_words_with_a_particle_attached():
    root, env = checkout()
    (root / "pkg/ko.py").write_text('def gross(x):\n    """세금을 포함한 값을 돌려준다."""\n    return x\n', encoding="utf-8")
    code, out = run(root, env, "find", "세금 포함")
    assert code == 0 and out.startswith("pkg/ko.py:1  function gross"), (code, out)


def test_a_document_waiting_to_be_converted_does_not_rebuild_the_index_on_each_query():
    import sqlite3
    root, env = checkout()
    (root / "docs/scan.pdf").write_bytes(b"not a pdf")
    run(root, env, "find", "price")
    db = next(Path(env["PHRO_GRAPH_DIR"]).glob("*.sqlite"))
    stamp = lambda: sqlite3.connect(str(db)).execute("select value from meta where key='indexed_at'").fetchone()
    first = stamp()
    time.sleep(1.1)
    code, out = run(root, env, "find", "price")
    assert code == 0 and first is not None and stamp() == first, (first, stamp())


def test_the_index_gives_back_the_space_of_files_that_left():
    import sqlite3
    root, env = checkout()
    for n in range(60):
        (root / f"pkg/big{n}.py").write_text(f'def big{n}():\n    """{"word%d " % n * 400}"""\n', encoding="utf-8")
    run(root, env, "index")
    for n in range(60):
        (root / f"pkg/big{n}.py").unlink()
    code, out = run(root, env, "index")
    db = sqlite3.connect(str(next(Path(env["PHRO_GRAPH_DIR"]).glob("*.sqlite"))))
    free, pages = (db.execute(f"pragma {k}").fetchone()[0] for k in ("freelist_count", "page_count"))
    assert code == 0 and free * 4 <= pages, (free, pages)
    assert run(root, env, "find", "big7")[0] == 4 and run(root, env, "find", "price")[0] == 0


def test_a_minified_file_gives_no_symbols():
    root, env = checkout()
    (root / "pkg/packed.py").write_text("def packed(): return 1\n" + "x = 1; " * 2000, encoding="utf-8")
    code, out = run(root, env, "impact", "packed")
    assert code == 4, (code, out)


def test_a_name_match_alone_does_not_put_two_files_in_one_subsystem():
    root, env = checkout()
    (root / "pkg/far.py").write_text("def go(x):\n    return x.load_far()\n", encoding="utf-8")
    (root / "pkg/farlib.py").write_text("def load_far():\n    return 1\n", encoding="utf-8")
    code, out = run(root, env, "impact", "load_far")
    assert code == 0 and "INFERRED" in out and "[subsystem:" not in out.splitlines()[0], (code, out)


def test_a_plain_folder_with_more_files_than_a_project_is_refused():
    spec = importlib.util.spec_from_file_location("graph_under_test_loose", GRAPH)
    graph = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(graph)
    root, env = checkout()
    os.environ["PHRO_GRAPH_DIR"] = env["PHRO_GRAPH_DIR"]
    try:
        assert len(graph.listing(root)) == len(FILES)
        graph.LOOSE_FILES = 3
        assert graph.listing(root) is None
        (root / ".git").mkdir()
        assert len(graph.listing(root)) == len(FILES), "a git checkout has no ceiling"
    finally:
        del os.environ["PHRO_GRAPH_DIR"]


def with_grammars(files):
    """ask(*args) on a checkout that also holds `files`, run by the venv that has tree-sitter; None without it."""
    spec = importlib.util.spec_from_file_location("graph_under_test_kt", GRAPH)
    graph = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(graph)
    kept = {k: os.environ.pop(k) for k in ("PHRO_GRAPH_DIR", "PHRO_READER_CACHE") if k in os.environ}
    try:
        python = graph.venv_python()
    finally:
        os.environ.update(kept)
    if not python.is_file():
        return None
    root, env = checkout()
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")

    def ask(*args):
        r = subprocess.run([str(python), "-I", "-X", "utf8", str(GRAPH), *args, "--root", str(root)],
                           capture_output=True, text=True, encoding="utf-8", env=env)
        return r.returncode, r.stdout

    return ask


def test_a_rust_call_on_self_and_a_java_interface_are_stated_not_guessed():
    ask = with_grammars({
        "rs/shop.rs": "pub struct Shop { tax: i32 }\nimpl Shop {\n    fn price_of(&self, x: i32) -> i32 { x * self.tax }\n"
                      "    pub fn total(&self) -> i32 { self.price_of(1) }\n}\n",
        "java/Shop.java": "interface Priced { int cost(int x); }\nclass Base {}\n"
                          "class Shop extends Base implements Priced {\n    public int cost(int x) { return x; }\n}\n"})
    if ask is None:
        return
    code, out = ask("impact", "price_of")
    assert code == 0 and "  rs/shop.rs:4  Shop.total" in out and "INFERRED" not in out, (code, out)
    code, out = ask("impact", "Priced")
    assert code == 0 and "  java/Shop.java:3  Shop [inherits]" in out, (code, out)
    code, out = ask("impact", "Base")
    assert code == 0 and "  java/Shop.java:3  Shop [inherits]" in out, (code, out)


def test_kotlin_callers_when_the_grammars_are_installed():
    ask = with_grammars({"app/Shop.kt": KOTLIN})
    if ask is None:
        return
    code, out = ask("impact", "priceOf")
    assert code == 0 and out.startswith("app/Shop.kt:4  method Shop.priceOf"), (code, out)
    assert "  app/Shop.kt:8  Shop.total" in out and "  app/Shop.kt:13  checkout" in out, out
    code, out = ask("find", "Till")
    assert code == 0 and "app/Shop.kt:16  class Till" in out, (code, out)


def test_before_an_edit_the_hook_names_the_callers_once_a_session():
    import json
    root, env = checkout()
    run(root, env, "index")

    def edit(old, session="s1"):
        return hook(root, env, json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Edit", "session_id": session,
                                           "tool_input": {"file_path": str(root / "pkg/core.py"), "old_string": old}}))

    code, out = edit("return x * 2")
    said = json.loads(out)["hookSpecificOutput"]
    assert said["hookEventName"] == "PreToolUse" and "permissionDecision" not in said, said
    assert "price" in said["additionalContext"] and "pkg/api.py:5  checkout" in said["additionalContext"], said
    assert edit("return x * 2") == (0, ""), "the same symbol is named once a session"
    assert "pkg/api.py:5" in edit("return x * 2", "s2")[1]
    assert edit("return price(1)", "s3")[1].count("pkg/api.py:9") == 1
    assert edit("not in the file", "s4") == (0, "")
    assert hook(root, env, json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Edit", "session_id": "s5",
                                       "tool_input": {"file_path": str(root / "pkg/a.py"), "old_string": "return 1"}})) == (0, "")


def test_find_opens_with_the_core_document_section_that_covers_the_words():
    root, env = checkout()
    (root / "docs/core/features").mkdir(parents=True)
    (root / "docs/core/features/shop.md").write_text(
        "# Shop\n\n## Checkout flow\n\n- entry: `pkg/api.py`, the code is in `pkg`, notes in `docs/guide.md`\n", encoding="utf-8")
    code, out = run(root, env, "find", "checkout flow")
    first = out.splitlines()[0]
    assert code == 0 and first.startswith("area: Shop > Checkout flow  (docs/core/features/shop.md:3)"), (code, out)
    assert "pkg/api.py" in first and "pkg/ (5 code files)" in first and "docs/guide.md" in first, first
    code, out = run(root, env, "find", "price")
    assert code == 0 and "area:" not in out, out
    code, out = run(root, env, "find", "checkout refund")
    assert "area:" not in out, "a section that holds only some of the words is not the area"


def test_a_full_rebuild_does_not_count_a_document_it_already_read_as_waiting():
    spec = importlib.util.spec_from_file_location("graph_under_test_full", GRAPH)
    graph = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(graph)
    root, env = checkout()
    (root / "docs/scan.pdf").write_bytes(b"not a pdf")
    os.environ["PHRO_GRAPH_DIR"] = env["PHRO_GRAPH_DIR"]
    try:
        graph.refresh(root, slow=True)[0].close()
        graph.CONVERT_BUDGET = -1
        db, state = graph.refresh(root, full=True, slow=True)
        waiting = db.execute("select value from meta where key='pending'").fetchone()
        db.close()
        assert state == "ok" and waiting == ("0",), waiting
    finally:
        del os.environ["PHRO_GRAPH_DIR"]


def test_louvain_keeps_a_file_without_edges():
    spec = importlib.util.spec_from_file_location("graph_under_test", GRAPH)
    graph = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(graph)
    part = graph.louvain({"a": {"b": 3}, "b": {"a": 3}, "c": {"d": 1}, "d": {"c": 1}, "e": {}})
    assert part["a"] == part["b"] and part["c"] == part["d"] and part["a"] != part["c"] and "e" in part, part


def test_status_says_the_first_index_is_still_being_built():
    spec = importlib.util.spec_from_file_location("graph_under_test_status", GRAPH)
    graph = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(graph)
    root, env = checkout()
    os.environ["PHRO_GRAPH_DIR"] = env["PHRO_GRAPH_DIR"]
    try:
        graph.connect(root).close()
        lock = graph.db_path(root).with_suffix(".lock")
        lock.touch()
        code, out = run(root, env, "status")
        assert code == 2 and "building" in out, out
        lock.unlink()
        code, out = run(root, env, "status")
        assert code == 2 and "not built yet" in out, out
        run(root, env, "find", "price")
        code, out = run(root, env, "status")
        assert code == 0 and "6 code" in out, out
    finally:
        del os.environ["PHRO_GRAPH_DIR"]


def test_a_subagent_with_a_shell_gets_the_rule_once_the_index_holds_code():
    root, env = checkout()
    config = Path(tempfile.mkdtemp())
    env = {**env, "CLAUDE_CONFIG_DIR": str(config)}
    event = lambda kind: json.dumps({"hook_event_name": "SubagentStart", "agent_type": kind, "cwd": str(root)})
    assert hook(root, env, event("general-purpose")) == (0, ""), "nothing before the index exists"
    run(root, env, "find", "price")
    code, out = hook(root, env, event("general-purpose"))
    said = json.loads(out)["hookSpecificOutput"]
    assert said["hookEventName"] == "SubagentStart" and "impact <name>" in said["additionalContext"], out
    assert "impact <name>" in hook(root, env, event("Explore"))[1], "a read-only agent with a shell can query the graph"
    (root / ".claude/agents").mkdir(parents=True)
    (root / ".claude/agents/scout.md").write_text("---\nname: scout\ntools: WebSearch, WebFetch\n---\n", encoding="utf-8")
    assert hook(root, env, event("scout")) == (0, ""), "an agent without a shell cannot run the graph"

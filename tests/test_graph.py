"""graph.py on a made-up checkout: callers, documents, an edit, an ambiguous name, the hook."""
import importlib.util
import json
import os
import re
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


def test_a_python_call_that_cannot_be_the_projects_own_is_no_caller():
    root, env = checkout()
    (root / "pkg/tools.py").write_text("def sorted_rows():\n    pass\n\n\ndef round(x):\n    return x\n\n\ndef sleep():\n    pass\n\n\n"
                                       "class Shelf:\n    def items(self):\n        return []\n\n    def restock(self):\n        return 1\n",
                                       encoding="utf-8")
    (root / "pkg/user.py").write_text("import time\nfrom os.path import join as sorted_rows\n\n\ndef go(d, s):\n    round(1)\n"
                                      "    time.sleep(1)\n    sorted_rows()\n    d.items()\n    s.restock()\n", encoding="utf-8")
    (root / "pkg/star.py").write_text("from pkg.tools import *\n\n\ndef all_of():\n    return round(2)\n", encoding="utf-8")
    for name in ("sleep", "sorted_rows", "Shelf.items"):
        code, out = run(root, env, "impact", name)
        assert code == 0 and "direct callers: 0 in code" in out, (name, out)
    code, out = run(root, env, "impact", "round")
    assert "pkg/user.py" not in out.split("indirect")[0] and "pkg/star.py:5  all_of" in out, out
    code, out = run(root, env, "impact", "Shelf.restock")
    assert "pkg/user.py:10  go  (INFERRED" in out, out


def test_a_name_a_package_passes_on_is_followed_to_its_definition():
    root, env = checkout()
    for name, text in {"lib/__init__.py": "from .http import fetch_page\nfrom .extra import *\n",
                       "lib/http.py": "from .low import fetch_page, loop_a\n", "lib/low.py": "from .http import loop_a\n\n\ndef fetch_page():\n    return 1\n",
                       "lib/extra.py": "def extra_page():\n    return 2\n", "other/web.py": "def fetch_page():\n    return 3\n",
                       "pkg/far.py": "from lib import extra_page, fetch_page, loop_a\n\n\ndef far():\n    loop_a()\n    extra_page()\n    return fetch_page()\n"}.items():
        (root / name).parent.mkdir(exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    for name in ("lib/low.py::fetch_page", "extra_page"):
        code, out = run(root, env, "impact", name)
        assert "  far" in out and "INFERRED" not in out.split("tests that")[0], (name, out)
    code, out = run(root, env, "impact", "other/web.py::fetch_page")
    assert "direct callers: 0 in code" in out, out


def test_a_javascript_method_every_value_has_is_no_caller():
    files = {"web/row.js": "class Row {\n  filter() { return 1 }\n  reprice() { return 2 }\n}\n",
             "web/use.js": "function use(xs, r) {\n  xs.filter(Boolean)\n  return r.reprice()\n}\n"}
    ask = with_grammars(files)
    if ask is None:
        return
    code, out = ask("impact", "Row.filter")
    assert "direct callers: 0 in code" in out, out
    code, out = ask("impact", "Row.reprice")
    assert "web/use.js:3  use  (INFERRED" in out, out


def test_a_constant_has_users_documents_and_an_edit_note():
    root, env = checkout()
    (root / "pkg/limits.py").write_text("MAX_CART = 5\nlower = 1\nMAX_CART = 6\n\n\ndef f():\n    INNER_ONE = 1\n    return INNER_ONE\n", encoding="utf-8")
    (root / "pkg/uses.py").write_text("from pkg import limits\nfrom pkg.limits import MAX_CART\n\n\ndef full(n):\n    return n > MAX_CART\n\n\n"
                                      "def left(n):\n    return limits.MAX_CART - n\n", encoding="utf-8")
    (root / "docs/spec.txt").write_text("The cart in pkg/limits.py holds at most MAX_CART items, which the shop agreed on last year.\n", encoding="utf-8")
    code, out = run(root, env, "impact", "MAX_CART")
    assert code == 0 and out.startswith("pkg/limits.py:1  constant MAX_CART"), out
    assert "pkg/uses.py:6  full" in out and "pkg/uses.py:10  left" in out and "docs/spec.txt:1" in out, out
    assert run(root, env, "impact", "INNER_ONE")[0] == 4 and run(root, env, "impact", "lower")[0] == 4
    code, out = hook(root, env, json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Edit", "session_id": "c", "cwd": str(root),
                                            "tool_input": {"file_path": str(root / "pkg/limits.py"), "old_string": "MAX_CART = 5", "new_string": "MAX_CART = 9"}}))
    assert "pkg/limits.py::MAX_CART is used in 2 places" in out, out


def test_constants_set_together_are_each_found_and_told():
    root, env = checkout()
    (root / "pkg/limits.py").write_text("MAX_CART, MIN_CART = 5, 1\n[ROW_LIMIT, *REST_ROWS] = 1, 2, 3\n", encoding="utf-8")
    (root / "pkg/uses.py").write_text("from pkg.limits import MAX_CART, MIN_CART, ROW_LIMIT, REST_ROWS\n\n\ndef full(n):\n    return n > MAX_CART\n\n\n"
                                      "def bare(n):\n    return n < MIN_CART\n\n\ndef rows():\n    return ROW_LIMIT, REST_ROWS\n", encoding="utf-8")
    for name, user in (("MAX_CART", "uses.py:5  full"), ("MIN_CART", "uses.py:9  bare"), ("ROW_LIMIT", "rows"), ("REST_ROWS", "rows")):
        code, out = run(root, env, "impact", name)
        assert code == 0 and user in out, (name, out)
    said = hook(root, env, json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Edit", "session_id": "c", "cwd": str(root),
                                       "tool_input": {"file_path": str(root / "pkg/limits.py"), "old_string": "= 5, 1"}}))[1]
    assert "::MAX_CART is used" in said and "::MIN_CART is used" in said, said


def committed(root):
    for args in (["init", "-q"], ["config", "core.autocrlf", "false"], ["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "x"]):
        subprocess.run(["git", "-C", str(root), *args], check=True, capture_output=True)


def test_a_change_made_by_a_command_is_told_like_an_edit():
    root, env = copied()
    committed(root)
    bash = lambda command, session="s1": searched(root, env, ("Bash", {"command": command}, {"stdout": ""}), session=session)
    assert bash("python fix.py") == "", "nothing changed"
    core, rules = root / "pkg/core.py", root / "a/crash_rules.py"
    core.write_text(core.read_text(encoding="utf-8").replace("x * 2", "x * 3"), encoding="utf-8")
    rules.write_text(RULES.replace("speed > 3 ", "speed > 4 "), encoding="utf-8")
    assert bash("ls pkg") == "", "a command that writes nothing is not checked"
    said = bash("python fix.py")
    assert "pkg/core.py::price is used in" in said and "pkg/api.py:5  checkout" in said and "Cart.total is used" not in said, said
    assert "b/crash_rules.py" in said and "c/crash_rules.py" not in said, said
    assert bash("python fix.py") == "", "told once a session"
    raw = core.read_bytes()
    core.write_bytes(raw.replace(b"\r\n", b"\n") if b"\r\n" in raw else raw.replace(b"\n", b"\r\n"))
    said = bash("python fix.py", "s3")
    assert "core.py::price is used" in said and "Cart" not in said.split("core.py::price")[0] and "core.py::Cart" not in said, said
    run(root, env, "index")
    assert bash("python fix.py", "s2") == "", "a change the index already holds was made before"


def after_command(root, env, command="python fix.py", session="s1"):
    return searched(root, env, ("Bash", {"command": command}, {"stdout": ""}), session=session)


def swap(path, old, new):
    text = path.read_text(encoding="utf-8")
    assert old in text, (path, old)
    path.write_text(text.replace(old, new), encoding="utf-8")


def test_a_function_a_command_renames_or_deletes_is_told_where_its_name_is_left():
    root, env = checkout()
    run(root, env, "index")
    core = root / "pkg/core.py"
    text = core.read_text(encoding="utf-8")
    swap(core, "def price", "def cost")
    said = after_command(root, env)
    assert "pkg/core.py::price is gone" in said and "pkg/api.py:5  checkout" in said and "docs/guide.md" in said, said
    core.write_text(text[text.index("class Cart"):], encoding="utf-8")
    assert "pkg/core.py::price is gone" in after_command(root, env, session="s2")
    core.write_text(text, encoding="utf-8")
    for path in root.rglob("*"):
        if path.is_file():
            path.write_text(re.sub(r"\bprice\b", "cost", path.read_text(encoding="utf-8")), encoding="utf-8")
    assert "is gone" not in after_command(root, env, session="s3"), "a rename that reached every place leaves nothing to tell"


def test_a_change_by_a_command_is_told_without_a_commit_to_compare_with():
    root, env = checkout()
    committed(root)
    (root / "pkg/newer.py").write_text("def made_new(x):\n    return x\n\n\ndef use_new():\n    return made_new(1)\n", encoding="utf-8")
    run(root, env, "index")
    swap(root / "pkg/newer.py", "return x", "return x + 1")
    said = after_command(root, env)
    assert "pkg/newer.py::made_new is used in 1 places" in said and "use_new is" not in said, said
    swap(root / "pkg/core.py", "x * 2", "x * 3")
    committed(root)
    assert "pkg/core.py::price is used in" in after_command(root, env, "python fix.py && git commit -qam x")


def test_a_change_the_same_command_indexed_is_told_and_one_from_before_the_session_is_not():
    root, env = checkout()
    run(root, env, "index")
    swap(root / "pkg/core.py", "x * 2", "x * 3")
    os.utime(root / "pkg/core.py", (time.time() - 60,) * 2)
    hook(root, env, json.dumps({"hook_event_name": "SessionStart", "session_id": "s1", "cwd": str(root)}))
    run(root, env, "find", "price")
    assert after_command(root, env) == "", "changed before the session began"
    swap(root / "pkg/core.py", "x * 3", "x * 4")
    run(root, env, "find", "price")
    assert "pkg/core.py::price is used in" in after_command(root, env, "python fix.py && python graph.py find price")
    assert after_command(root, env) == "", "told once"


def test_a_command_that_changes_many_files_is_told_in_parts_and_nothing_is_lost():
    root, env = checkout()
    for k in range(15):
        (root / f"pkg/many{k:02}.py").write_text(f"def fn_{k:02}(x):\n    return x\n\n\ndef go_{k:02}():\n    return fn_{k:02}(1)\n", encoding="utf-8")
    run(root, env, "index")
    for k in range(15):
        swap(root / f"pkg/many{k:02}.py", "return x", "return x + 1")
    told = [re.findall(r"::(fn_\d+) is used", after_command(root, env)) for _ in range(4)]
    assert [len(t) for t in told] == [6, 6, 3, 0] and len({n for t in told for n in t}) == 15, told


def test_the_note_after_a_command_leaves_the_git_index_alone():
    root, env = copied()
    committed(root)
    swap(root / "a/crash_rules.py", "speed > 3 ", "speed > 4 ")
    for path in (root / "pkg").glob("*.py"):
        os.utime(path, (1e9, 1e9))
    index = (root / ".git/index").read_bytes()
    assert "b/crash_rules.py" in after_command(root, env)
    assert (root / ".git/index").read_bytes() == index


def test_a_variable_of_a_known_class_is_a_stated_caller():
    root, env = checkout()
    (root / "pkg/known.py").write_text("from pkg.core import Cart\n\n\ndef made():\n    c = Cart()\n    return c.total()\n\n\n"
                                       "def given(c: Cart):\n    return c.total()\n\n\n"
                                       "def changed(other):\n    c = Cart()\n    c = other\n    return c.total()\n", encoding="utf-8")
    code, out = run(root, env, "impact", "Cart.total")
    lines = {x.split()[1]: x for x in out.splitlines() if x.startswith("  pkg/known.py")}
    assert "INFERRED" not in lines["made"] and "INFERRED" not in lines["given"] and "INFERRED" in lines["changed"], out


def searched(root, env, *calls, session="g1"):
    event = {"hook_event_name": "PostToolBatch", "session_id": session, "cwd": str(root), "tool_calls": [
        {"tool_name": name, "tool_input": given, "tool_use_id": f"t{i}", "tool_response": said}
        for i, (name, given, said) in enumerate(calls)]}
    r = subprocess.run([sys.executable, "-I", "-S", "-X", "utf8", str(HERE / "scripts/read.py"), "hook"],
                       input=json.dumps(event).encode(), capture_output=True, env=env)
    assert r.returncode == 0 and not r.stderr, r.stderr
    return json.loads(r.stdout)["hookSpecificOutput"]["additionalContext"] if r.stdout.strip() else ""


def test_a_search_is_told_the_callers_it_did_not_show():
    root, env = checkout()
    (root / "pkg/tax.py").write_text("def base_tax(x):\n    return x\n\n\ndef load_all():\n    return 1\n", encoding="utf-8")
    (root / "pkg/bill.py").write_text("from pkg.tax import base_tax\n\n\ndef bill():\n    return base_tax(1)\n", encoding="utf-8")
    grep = ("Grep", {"pattern": "def base_tax", "path": "pkg/tax.py"}, "1:def base_tax(x):")
    assert searched(root, env, grep) == "", "no index yet"
    run(root, env, "find", "price")
    said = searched(root, env, grep)
    assert "pkg/tax.py:1" in said and "pkg/bill.py:5  bill" in said, said
    assert searched(root, env, grep) == "", "told once a session"
    shell = ("Bash", {"command": "cd x && grep -rn 'base_tax' pkg/bill.py"}, {"stdout": "pkg/bill.py:5: base_tax(1)"})
    said = searched(root, env, shell, session="g2")
    assert "pkg/tax.py:1" in said and "pkg/bill.py:5" not in said, said
    whole = ("Grep", {"pattern": "base_tax"}, "pkg/tax.py\npkg/bill.py")
    assert searched(root, env, whole, session="g3") == "", "the search showed every place"
    for quiet in (("Grep", {"pattern": "load"}, ""), ("Grep", {"pattern": "price"}, "x"),
                  ("Grep", {"pattern": "load_all"}, "pkg/tax.py:5"), ("Bash", {"command": "echo base_tax"}, ""),
                  ("Bash", {"command": "cat log | grep base_tax"}, "")):
        assert searched(root, env, quiet, session="g4") == "", quiet


RULES = "import math\n\n\ndef crash_level(speed, drop):\n" + "".join(
    f"    if speed > {n} and drop > {n * 2}:\n        return {n}\n" for n in range(12)) + "    return 0\n"


def copied():
    root, env = checkout()
    for name, text in {"a/crash_rules.py": RULES, "b/crash_rules.py": RULES,
                       "c/crash_rules.py": RULES.replace("speed > 3 ", "speed > 33 "),
                       "d/crash_rules.py": "def other():\n    return 1\n"}.items():
        (root / name).parent.mkdir(exist_ok=True)
        (root / name).write_text(text, encoding="utf-8")
    run(root, env, "index")
    return root, env


def test_an_opened_file_is_told_its_copies_once_a_session():
    root, env = copied()
    read = lambda name, session: searched(root, env, ("Read", {"file_path": str(root / name)}, "x"), session=session)
    said = read("a/crash_rules.py", "s1")
    assert said.startswith("Code graph: a/crash_rules.py has 2 copies"), said
    assert "  b/crash_rules.py  identical" in said and "  c/crash_rules.py  1 of 27 lines differs" in said, said
    assert read("a/crash_rules.py", "s1") == "" and read("b/crash_rules.py", "s1") == "", "told once a session"
    assert read("pkg/core.py", "s2") == "" and read("d/crash_rules.py", "s2") == ""
    shell = searched(root, env, ("Bash", {"command": "cd b && cat -n crash_rules.py | head -40"}, "x"), session="s3")
    assert "  a/crash_rules.py  identical" in shell, shell


def test_the_copies_note_shows_the_lines_that_differ():
    root, env = copied()
    (root / "e").mkdir()
    (root / "e/crash_rules.py").write_bytes((root / "c/crash_rules.py").read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
    (root / "a/crash_rules.py").write_bytes(RULES.encode())
    (root / "f").mkdir()
    (root / "f/crash_rules.py").write_text(RULES.replace("drop", "fall") + "\n\ndef more():\n    return 0\n" * 9, encoding="utf-8")
    run(root, env, "index")
    said = searched(root, env, ("Read", {"file_path": str(root / "a/crash_rules.py")}, "x"), session="s1")
    assert "  c/crash_rules.py, e/crash_rules.py  1 of 27 lines differs:\n" in said, said
    assert "    11-     if speed > 3 and drop > 6:\n    11+     if speed > 33 and drop > 6:" in said, said
    assert "--strip-trailing-cr" in said, said
    assert "f/crash_rules.py" not in said


def test_a_large_difference_names_the_functions_and_the_command():
    root, env = copied()
    for name, word in (("a", "drop"), ("f", "fall")):
        (root / name).mkdir(exist_ok=True)
        body = "".join(f"    if {word} > {n}:\n        return {n}\n" for n in range(40))
        (root / name / "roll_rules.py").write_text(
            "def same(v):\n" + "".join(f"    v += {n}\n" for n in range(60)) + "    return v\n\n\ndef roll(drop, fall):\n" + body, encoding="utf-8")
    run(root, env, "index")
    said = searched(root, env, ("Read", {"file_path": str(root / "a/roll_rules.py")}, "x"), session="s1")
    assert "lines differ, in roll: `git diff --no-index --ignore-cr-at-eol a/roll_rules.py f/roll_rules.py`" in said, said
    assert "same" not in said and "if fall" not in said, said


def test_a_comparison_or_a_find_that_names_copies_is_told_them():
    root, env = copied()
    bash = lambda command, answer, session: searched(root, env, ("Bash", {"command": command}, answer), session=session)
    said = bash('for d in b c; do for f in crash_rules; do diff a/$f.py $d/$f.py; done; done', "refused", "s1")
    assert "a/crash_rules.py has 2 copies" in said, said
    assert bash("md5sum a/crash_rules.py b/crash_rules.py", {"stdout": "x"}, "s1") == "", "told once a session"
    assert "has 2 copies" in bash("md5sum a/crash_rules.py b/crash_rules.py", {"stdout": "x"}, "s2")
    assert bash("git diff a/crash_rules.py", {"stdout": "x"}, "s3") == "", "one file is not a comparison of copies"
    found = run(root, env, "find", "crash_level")[1]
    assert "has 2 copies" in bash('python "x/scripts/graph.py" find "crash_level"', {"stdout": found}, "s4")
    assert bash('python "x/scripts/graph.py" find "price"', run(root, env, "find", "price")[1], "s4") == ""


def test_an_edit_names_the_copies_that_hold_the_same_text():
    root, env = copied()

    def edit(old):
        return hook(root, env, json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Edit", "session_id": "s1",
                                           "tool_input": {"file_path": str(root / "a/crash_rules.py"), "old_string": old}}))[1]

    said = edit("    if speed > 3 and drop > 6:")
    assert "b/crash_rules.py" in said and "c/crash_rules.py" not in said, said
    assert edit("    if speed > 3 and drop > 6:") == ""


def test_impact_names_the_copies_of_a_file():
    root, env = copied()
    for name in ("a/crash_rules.py", "a/crash_rules.py::crash_level"):
        out = run(root, env, "impact", name)[1]
        assert "copies: 2" in out and "  b/crash_rules.py  identical" in out, out
    assert "copies" not in run(root, env, "impact", "pkg/core.py")[1]


def test_a_port_to_another_language_is_named_with_the_names_it_shares():
    body = "def crash_level(v):\n    return v\n\n\ndef roll_angle(v):\n    return v\n\n\ndef drop_speed(v):\n    return v\n"
    ask = with_grammars({"pkg/crash_rules.py": body, "pkg/CrashRules.kt":
                         "fun crashLevel(v: Int) = v\nfun rollAngle(v: Int) = v\nfun dropSpeed(v: Int) = v\n"})
    if ask is None:
        return
    out = ask("impact", "pkg/crash_rules.py")[1]
    assert "  pkg/CrashRules.kt  another language, 3 names in common" in out, out


def test_a_port_with_other_names_is_known_by_the_port_beside_it():
    body = "def crash_level(v):\n    return v\n\n\ndef roll_angle(v):\n    return v\n\n\ndef drop_speed(v):\n    return v\n"
    port = "fun crashLevel(v: Int) = v\nfun rollAngle(v: Int) = v\nfun dropSpeed(v: Int) = v\n"
    ask = with_grammars({"pkg/crash_rules.py": body, "app/CrashRules.kt": port,
                         "pkg/crash_alarm.py": "def ring_bell(v):\n    return v\n", "app/CrashAlarm.kt": "fun onImpact(v: Int) = v\n",
                         "web/CrashAlarm.kt": "fun paintIcon(v: Int) = v\n"})
    if ask is None:
        return
    for name, other in (("pkg/crash_alarm.py", "app/CrashAlarm.kt"), ("app/CrashAlarm.kt", "pkg/crash_alarm.py")):
        out = ask("impact", name)[1]
        assert f"  {other}  another language, no names in common, but the files beside both are ports" in out, out
        assert "web/CrashAlarm.kt  another" not in out, out


def test_a_search_is_not_told_a_namesake_in_another_language_or_a_files_own_constant():
    root, env = checkout()
    (root / "pkg/words.py").write_text("NO_REPLY = 1\n\n\ndef sign_in():\n    return NO_REPLY\n", encoding="utf-8")
    run(root, env, "index")
    ask = lambda name, said, session: searched(root, env, ("Grep", {"pattern": name, "path": "app"}, said), session=session)
    assert ask("sign_in", 'app/audit.ts:3: "sign_in"', "n1") == ""
    assert ask("NO_REPLY", "docs/words.md:3: NO_REPLY", "n1") == ""
    assert "pkg/words.py:4" in ask("sign_in", "app/audit.py:3: # sign_in", "n1")
    assert "pkg/words.py:4" in ask("sign_in", "No matches found", "n2")


def test_many_callers_are_all_named_by_file():
    root, env = checkout()
    for k in range(6):
        (root / f"pkg/user_{k}.py").write_text("from pkg.core import price\n\n\n" + "".join(f"def f{k}_{n}():\n    return price({n})\n\n\n" for n in range(5)), encoding="utf-8")
    code, out = run(root, env, "impact", "price")
    assert code == 0 and "direct callers: 32 in code, 1 in tests, all listed" in out, out
    assert "  pkg/user_3.py  f3_0:5, f3_1:9, f3_2:13, f3_3:17, f3_4:21" in out and "more" not in out, out
    assert "  tests/test_core.py  test_price:5" in out, out
    for k in range(6, 60):
        (root / f"pkg/user_{k}.py").write_text("from pkg.core import price\n\n\n" + "".join(f"def f{k}_{n}():\n    return price({n})\n\n\n" for n in range(5)), encoding="utf-8")
    code, out = run(root, env, "impact", "price")
    assert "all listed" not in out and "add --all" in out and len(out) < 6000, out[:900]
    code, out = run(root, env, "impact", "price", "--all")
    assert "302 in code, 1 in tests, all listed" in out and "f59_4:21" in out, out[-900:]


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
    (root / "pkg/farlib.py").write_text("class Far:\n    def load_far(self):\n        return 1\n", encoding="utf-8")
    code, out = run(root, env, "impact", "load_far")
    assert code == 0 and "INFERRED" in out and "[subsystem:" not in out.splitlines()[0], (code, out)


def test_many_files_read_by_several_processes_give_the_same_index():
    root, env = checkout()
    for k in range(260):
        (root / f"pkg/many_{k}.py").write_text(f"from pkg.core import price\n\n\ndef use_{k}():\n    return price({k})\n", encoding="utf-8")
    (root / "pkg/broken.py").write_text("def broken(:\n", encoding="utf-8")
    code, out = run(root, env, "impact", "price")
    assert code == 0 and "direct callers: 262 in code" in out, out
    code, out = run(root, env, "find", "use_259")
    assert out.startswith("pkg/many_259.py:4  function use_259"), out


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


def test_impact_on_a_document_lists_what_it_names_what_links_to_it_and_what_is_gone():
    root, env = checkout()
    (root / "docs/plan.md").write_text(
        "# Plan\n\n## Money\n\nSee [the guide](guide.md); `pkg/core.py::price` and `pkg/gone.py` and "
        "`pkg/core.py::refund` and `on/off`.\n\n## Other\n\nNothing.\n", encoding="utf-8")
    code, out = run(root, env, "impact", "plan.md")
    assert code == 0 and out.startswith("docs/plan.md  document, 3 sections"), (code, out)
    assert "pkg/core.py:1  function price" in out and "docs/guide.md:1  file guide.md" in out, out
    assert "linked from: 0 documents" in out, out
    assert "`pkg/gone.py`" in out and "`pkg/core.py::refund`" in out and "on/off" not in out, out
    code, out = run(root, env, "impact", "docs/guide.md")
    assert code == 0 and "linked from: 1 documents" in out and "docs/plan.md:3  Plan > Money" in out, out
    assert "paths it names that are gone: none" in out, out
    code, out = run(root, env, "impact", "plan.md::Other")
    assert code == 0 and "names: 0 places in code" in out and "gone: none" in out, out
    assert run(root, env, "impact", "plan.md::Nope")[0] == 4


def test_a_document_without_backticks_links_to_the_code_it_names():
    from test_reader_docm import P, docm
    files = {"pkg/order_total.py": "def compute_total(items):\n    return sum(items)\n\n\ndef load_cart():\n    return 1\n",
             "pkg/other.py": "def load_cart():\n    return 2\n\n\nclass batchSize:\n    pass\n",
             "docs/plain.md": "# Notes\n\nThe sum is made by compute_total in order_total.py, and price is a plain word.\n",
             "docs/standard.md": "# Terms\n\nThe standard defines compute_total as a field of its own.\n",
             "docs/twice.md": "# Notes\n\nBoth define load_cart. A missing_name and gone_file.py are named too.\n\n```\ncompute_total()\n```\n"}
    root, env = checkout()
    for name, text in files.items():
        (root / name).write_text(text, encoding="utf-8")
    (root / "docs/spec.docx").write_bytes(docm(P("The sum is made by compute_total in order_total.py.")).read_bytes())
    assert run(root, env, "index")[0] == 0
    out = run(root, env, "impact", "compute_total")[1]
    assert "standard.md" not in out, "a word another standard also uses is no link: " + out
    assert "docs/plain.md:1  Notes  (INFERRED)" in out and "docs/spec.docx:1  (top)  (INFERRED)" in out, out
    assert "twice.md" not in out, out
    out = run(root, env, "impact", "docs/plain.md")[1]
    assert "pkg/order_total.py:1  file order_total" in out and "function price" not in out, out
    out = run(root, env, "impact", "docs/twice.md")[1]
    assert "names: 0 places in code" in out and "gone: none" in out, out


def test_a_dotted_name_in_a_document_links_only_to_the_owner_it_names():
    root, env = checkout()
    (root / "pkg/client.py").write_text("class Reply:\n    def json(self):\n        return {}\n", encoding="utf-8")
    (root / "docs/run.md").write_text("# Run\n\nThe result goes to `stale.json`.\n", encoding="utf-8")
    (root / "docs/reply.md").write_text("# Reply\n\n`Reply.json` and `client.Reply` answer.\n", encoding="utf-8")
    out = run(root, env, "impact", "json")[1]
    assert "docs/reply.md" in out and "docs/run.md" not in out, out


def test_impact_on_a_code_file_lists_its_importers_and_documents():
    root, env = checkout()
    code, out = run(root, env, "impact", "pkg/core.py")
    assert code == 0 and out.startswith("pkg/core.py  code file"), (code, out)
    assert "pkg/api.py" in out and "tests/test_core.py" in out and "docs/guide.md:3" in out, out
    (root / "app").mkdir()
    (root / "app/core.py").write_text("def other():\n    return 0\n", encoding="utf-8")
    code, out = run(root, env, "impact", "core.py")
    assert code == 3 and "pkg/core.py" in out and "app/core.py" in out, (code, out)


def test_a_document_joins_the_subsystem_whose_code_it_names():
    root, env = checkout()
    (root / "docs/api.md").write_text("# Api\n\n`checkout` calls `pkg/core.py::price` from `pkg/api.py`.\n",
                                      encoding="utf-8")
    run(root, env, "index")
    code, out = run(root, env, "status")
    assert any(line.startswith("subsystem\t") and "\t2 documents\t" in line for line in out.splitlines()), out
    code, out = run(root, env, "impact", "docs/api.md")
    assert "[subsystem: pkg" in out.splitlines()[0], out


def test_text_files_and_notebooks_are_documents_but_logs_are_not_read():
    root, env = checkout()
    (root / "notes.txt").write_text("The refund policy is decided by the shop owner every month.\n" * 3, encoding="utf-8")
    (root / "run.log.txt").write_text("".join(f"12-01 10:00:{i:02d} I refund queued\n" for i in range(30)),
                                      encoding="utf-8")
    cells = [{"cell_type": "markdown", "source": ["# Study\n", "\n", "## Refund rate\n"]},
             {"cell_type": "code", "source": ["rate = 0.1\n"]}]
    (root / "study.ipynb").write_text(json.dumps({"cells": cells, "nbformat": 4}, indent=1), encoding="utf-8")
    code, out = run(root, env, "find", "refund")
    assert code == 0 and "notes.txt:1" in out and "run.log.txt" not in out, out
    line = next(l for l in out.splitlines() if l.startswith("study.ipynb:"))
    raw = (root / "study.ipynb").read_text(encoding="utf-8").split("\n")
    assert '"cell_type"' in raw[int(line.split(":")[1].split()[0]) - 1] and "Refund rate" in line, (line, out)


def test_an_edit_warns_once_about_documents_and_gone_paths():
    root, env = checkout()
    run(root, env, "index")
    (root / "pkg/lonely.py").write_text("def alone():\n    return 0\n", encoding="utf-8")
    (root / "docs/lonely.md").write_text("# Lonely\n\nUse `pkg/lonely.py::alone`.\n", encoding="utf-8")
    run(root, env, "index")

    def edit(path, **tool):
        return hook(root, env, json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Edit", "session_id": "d1",
                                           "tool_input": {"file_path": str(root / path), **tool}}))

    said = json.loads(edit("pkg/lonely.py", old_string="return 0")[1])["hookSpecificOutput"]["additionalContext"]
    assert "documents name pkg/lonely.py::alone" in said and "docs/lonely.md:1  Lonely (document)" in said, said
    said = json.loads(edit("pkg/core.py", old_string="return x * 2")[1])["hookSpecificOutput"]["additionalContext"]
    assert "pkg/api.py:5" in said and "docs/guide.md:3  Guide > Pricing (document)" in said, said
    new = "See `pkg/missing.py`, `pkg/core.py::price`, `pkg/core.py::nope` and [x](../pkg/api.py)."
    said = json.loads(edit("docs/guide.md", old_string="x", new_string=new)[1])["hookSpecificOutput"]["additionalContext"]
    assert "`pkg/missing.py`" in said and "`pkg/core.py::nope`" in said and "price`" not in said, said
    assert "api.py" not in said, said
    assert edit("docs/guide.md", old_string="x", new_string=new) == (0, ""), "told once a session"


def test_a_folder_of_documents_alone_gets_the_rule_once_indexed():
    root = Path(tempfile.mkdtemp())
    (root / "notes.md").write_text("# Notes\n\nThe plan.\n", encoding="utf-8")
    env = {**os.environ, "PHRO_GRAPH_DIR": str(Path(tempfile.mkdtemp()) / "graph")}
    env.pop("PHRO_GRAPH_CHILD", None)
    env.pop("CLAUDE_PROJECT_DIR", None)
    run(root, env, "index")
    code, out = hook(root, env, "{}")
    assert code == 0 and "impact <path>" in out, (code, out)


def test_background_spawns_get_a_hidden_console_not_none():
    # A detached child has no console, so on Windows its own console children open a visible terminal window.
    for path in (GRAPH, HERE / "scripts/reader/gate.py"):
        text = path.read_text(encoding="utf-8")
        assert "0x00000008" not in text and "DETACHED_PROCESS" not in text, path


def module(name):
    spec = importlib.util.spec_from_file_location(name, GRAPH)
    graph = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(graph)
    return graph


def docx(path, *paragraphs):
    import zipfile
    w = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
    office = "http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument"
    body = "".join(f"<w:p><w:r><w:t>{p}</w:t></w:r></w:p>" for p in paragraphs)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                   '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                   '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                   'wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                   f'<Relationship Id="rId1" Type="{office}" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", f"<w:document {w}><w:body>{body}</w:body></w:document>")


def test_words_deep_in_a_long_section_are_found_at_their_own_line():
    root, env = checkout()
    filler = "\n".join(f"Ordinary sentence number {n} about nothing in particular." for n in range(400))
    (root / "docs/long.md").write_text(f"# Manual\n\n## Limits\n\n{filler}\nThe zebracorn threshold is set here.\n{filler}\n",
                                       encoding="utf-8")
    code, out = run(root, env, "find", "zebracorn threshold")
    first = out.splitlines()[0] if out else ""
    assert code == 0 and first.startswith("docs/long.md:") and "section Manual > Limits" in first, (code, out)
    assert 300 < int(first.split(":")[1].split(" ")[0]) <= 405, first
    code, out = run(root, env, "find", "Manual Limits")
    assert out.splitlines()[0].startswith("docs/long.md:3  section Manual > Limits"), out
    assert out.count("section Manual > Limits") == 1, "one section is one line of the answer"
    code, out = run(root, env, "impact", "docs/long.md")
    assert "document, 2 sections" in out, out



def test_find_names_the_files_ranked_below_the_answer():
    root, env = checkout()
    for n in range(30):
        (root / f"pkg/shelf{n:02}.py").write_text(f"def shelf_{n:02}():\n    return 'walrusbin stock'\n", encoding="utf-8")
    run(root, env, "index")
    code, out = run(root, env, "find", "walrusbin stock")
    tail = [l for l in out.splitlines() if l.startswith("also: ")]
    assert code == 0 and len(tail) == 1, out
    shown = {l.split(":")[0] for l in out.splitlines() if l.startswith("pkg/")}
    below = tail[0].removeprefix("also: pkg/: ").split(", ")
    assert len(shown) == 8 and len(below) == 12 and not {f"pkg/{b}" for b in below} & shown, out
    assert "also: " not in run(root, env, "find", "shelf_03")[1], "an exact name keeps its short answer"
    assert "also: " not in run(root, env, "find", "tax included")[1], "nothing is ranked below"

def test_find_shows_the_sentence_that_matched_in_a_document():
    root, env = checkout()
    env["PHRO_READER_CACHE"] = str(Path(env["PHRO_GRAPH_DIR"]).parent / "reader")
    filler = [f"담당자는 매주 점검 결과를 {n}번 기록한다. 책임자는 일정을 공유한다." for n in range(60)]
    fact = "연속 48시간 넘게 멈춘 고객은 위약금을 면제받는다."
    docx(root / "docs/terms.docx", *filler, "앞 문장이다. " + fact + " 뒤 문장이다.", *filler)
    (root / "docs/terms.md").write_text("# 약관\n\n" + "\n".join(filler) + "\n\n" + fact + "\n", encoding="utf-8")
    run(root, env, "index")
    code, out = run(root, env, "find", "위약금 면제 고객")
    rows = {l.split(":")[0]: l for l in out.splitlines()}
    assert rows["docs/terms.docx"].endswith("  - " + fact) and rows["docs/terms.md"].endswith("  - " + fact), out
    for made in Path(env["PHRO_READER_CACHE"]).glob("??/*/out.md"):
        made.unlink()
    code, out = run(root, env, "find", "위약금 면제 고객")
    assert code == 0 and "docs/terms.docx:" in out, "a pruned cache still gives the place"


def test_digits_inside_a_word_asked_for_do_not_bring_in_code():
    root, env = checkout()
    (root / "docs/ops.md").write_text("# 운영\n\n심각도 2등급 장애는 25분 안에 1차 대응을 시작한다.\n", encoding="utf-8")
    for n in range(20):
        (root / f"docs/other{n}.md").write_text("# 기록\n\n담당자가 대응 결과를 적는다.\n", encoding="utf-8")
    (root / "pkg/pins.py").write_text('def pin_2_1():\n    """Version 2 or 1."""\n    return 2 - 1\n', encoding="utf-8")
    code, out = run(root, env, "find", "심각도 2등급 1차 대응")
    assert code == 0 and out.startswith("docs/ops.md:1  section 운영"), out


def test_the_sentence_shown_is_cut_around_the_match():
    root, env = checkout()
    (root / "docs/wide.md").write_text("# Wide\n\n" + "filler words here " * 300 + "the quokkaflux limit " + "more text again " * 300 + "\n",
                                       encoding="utf-8")
    code, out = run(root, env, "find", "quokkaflux limit")
    shown = out.splitlines()[0].split("  - ", 1)[1]
    assert "quokkaflux limit" in shown and len(shown) <= 170, (len(shown), shown)


def test_a_notebook_is_found_without_its_raw_json():
    root, env = checkout()
    (root / "docs/try.ipynb").write_text(json.dumps({"cells": [
        {"cell_type": "markdown", "source": ["# Trial\n", "The wombat rule holds."]}]}, indent=1), encoding="utf-8")
    code, out = run(root, env, "find", "wombat rule")
    assert out.splitlines()[0].endswith("  - The wombat rule holds."), out


def test_the_parts_of_a_long_section_are_neither_symbols_nor_link_sources():
    root, env = checkout()
    filler = "\n".join(f"Ordinary sentence number {n} about nothing in particular." for n in range(400))
    (root / "docs/long.md").write_text(f"intro\n\n# Limits\n\nSet by `price`.\n{filler}\n", encoding="utf-8")
    code, out = run(root, env, "impact", "price")
    assert "  docs/long.md:3  Limits" in out, out
    code, out = run(root, env, "impact", "Limits")
    assert code == 4 and "No symbol named" in out, (code, out)


def test_a_very_long_line_is_searched_to_its_end():
    root, env = checkout()
    (root / "docs/wide.md").write_text("# Wide\n\n" + "filler words here " * 900 + "quokkaflux\n", encoding="utf-8")
    code, out = run(root, env, "find", "quokkaflux")
    assert code == 0 and out.startswith("docs/wide.md:3  section Wide"), (code, out)


def test_an_edit_after_lines_moved_still_names_the_callers():
    root, env = checkout()
    run(root, env, "index")
    core = root / "pkg/core.py"
    core.write_text("\n" * 30 + FILES["pkg/core.py"], encoding="utf-8")
    code, out = hook(root, env, json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Edit", "session_id": "moved",
                                            "tool_input": {"file_path": str(core), "old_string": "return x * 2"}}))
    assert code == 0 and "pkg/core.py::price is used in" in out and "pkg/api.py:5  checkout" in out, (code, out)


def test_a_document_the_index_read_is_already_in_the_reader_cache():
    root, env = checkout()
    env["PHRO_READER_CACHE"] = str(Path(env["PHRO_GRAPH_DIR"]).parent / "reader")
    docx(root / "docs/spec.docx", "The wombat rule holds.")
    run(root, env, "index")
    assert run(root, env, "find", "wombat rule")[1].startswith("docs/spec.docx:"), "the converted text is indexed"
    outs = lambda: {p: p.stat().st_mtime_ns for p in Path(env["PHRO_READER_CACHE"]).glob("??/*/out.md")}
    before = outs()
    event = {"hook_event_name": "PreToolUse", "tool_name": "Read", "session_id": "r", "cwd": str(root),
             "tool_input": {"file_path": str(root / "docs/spec.docx")}}
    r = subprocess.run([sys.executable, "-I", "-S", "-X", "utf8", str(HERE / "scripts/read.py"), "hook"], env=env,
                       capture_output=True, text=True, encoding="utf-8", input=json.dumps(event))
    given = json.loads(r.stdout)["hookSpecificOutput"]["updatedInput"]["file_path"]
    assert len(before) == 1 and outs() == before and Path(given) in before, (before, given)


def test_a_document_that_cannot_be_read_is_named_with_its_reason():
    root, env = checkout()
    env["PHRO_READER_CACHE"] = str(Path(env["PHRO_GRAPH_DIR"]).parent / "reader")
    (root / "docs/broken.docx").write_bytes(b"PK\x03\x04 not a zip")
    (root / "docs/~$spec.docx").write_bytes(b"lock")
    code, out = run(root, env, "index")
    assert "not read\tdocs/broken.docx\tdamaged" in out and "~$" not in out, out
    code, out = run(root, env, "find", "nothingnamedthis")
    assert code == 4 and "1 file could not be read" in out, (code, out)
    docx(root / "docs/broken.docx", "Mended.")
    assert "not read" not in run(root, env, "index")[1]


def test_a_timed_out_document_is_tried_again_after_a_day():
    graph = module("graph_under_test_retry")
    root, env = checkout()
    docx(root / "docs/slow.docx", "Slow.")
    docx(root / "docs/locked.docx", "Locked.")
    tried = []

    def convert(root, rel):
        tried.append(rel)
        raise graph.Unread("timeout at page 3" if "slow" in rel else "encrypted")

    graph.convert_doc = convert
    os.environ["PHRO_GRAPH_DIR"] = env["PHRO_GRAPH_DIR"]
    try:
        graph.refresh(root, slow=True)[0].close()
        graph.refresh(root, slow=True)[0].close()
        assert sorted(tried) == ["docs/locked.docx", "docs/slow.docx"], tried
        db = graph.connect(root)
        db.execute("update unread set at=at-90000")
        db.commit()
        db.close()
        graph.refresh(root, slow=True)[0].close()
        assert sorted(tried)[-1] == "docs/slow.docx" and len(tried) == 3, tried
    finally:
        del os.environ["PHRO_GRAPH_DIR"]


def test_a_document_added_in_a_session_is_named_as_waiting():
    root, env = checkout()
    run(root, env, "index")
    docx(root / "docs/new.docx", "Fresh.")
    code, out = run(root, env, "find", "price")
    assert code == 0 and "1 document is new or changed and not read yet" in out, out
    run(root, env, "index")
    assert "not read yet" not in run(root, env, "find", "price")[1]


def test_queries_and_edits_go_on_while_documents_are_converted():
    graph = module("graph_under_test_slow")
    root, env = checkout()
    docx(root / "docs/slow.docx", "Slow.")
    seen = {}

    def convert(where, rel):
        (root / "pkg/late.py").write_text("def latecomer():\n    return 1\n", encoding="utf-8")
        seen["find"] = run(root, env, "find", "latecomer")
        started = time.monotonic()
        seen["edit"] = hook(root, env, json.dumps(
            {"hook_event_name": "PreToolUse", "tool_name": "Edit", "session_id": "w",
             "tool_input": {"file_path": str(root / "pkg/core.py"), "old_string": "return x * 2"}}))
        seen["seconds"] = time.monotonic() - started
        made = Path(env["PHRO_GRAPH_DIR"]) / "slow.md"
        made.write_text("# Slow\n\nSlow.\n", encoding="utf-8")
        return made

    graph.convert_doc = convert
    os.environ["PHRO_GRAPH_DIR"] = env["PHRO_GRAPH_DIR"]
    try:
        graph.refresh(root, slow=True)[0].close()
    finally:
        del os.environ["PHRO_GRAPH_DIR"]
    assert seen["find"][1].startswith("pkg/late.py:1  function latecomer") and "busy" not in seen["find"][1], seen
    assert "pkg/api.py:5" in seen["edit"][1] and seen["seconds"] < 5, seen


def test_an_edit_does_not_wait_for_an_index_being_written():
    import sqlite3
    root, env = checkout()
    run(root, env, "index")
    db = sqlite3.connect(str(next(Path(env["PHRO_GRAPH_DIR"]).glob("*.sqlite"))))
    db.execute("delete from edges where src=-1")
    started = time.monotonic()
    code, out = hook(root, env, json.dumps({"hook_event_name": "PreToolUse", "tool_name": "Edit", "session_id": "w",
                                            "tool_input": {"file_path": str(root / "pkg/core.py"), "old_string": "return x * 2"}}))
    seconds = time.monotonic() - started
    db.rollback()
    assert code == 0 and seconds < 5, (code, out, seconds)


def test_a_file_with_an_odd_escape_prints_no_warning():
    root, env = checkout()
    (root / "pkg/odd.py").write_text("def odd():\n    return '\\s'\n", encoding="utf-8")
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(GRAPH), "find", "odd", "--root", str(root)],
                       capture_output=True, text=True, encoding="utf-8", env=env)
    assert r.stdout.startswith("pkg/odd.py:1  function odd") and r.stderr == "", (r.stdout, r.stderr)


def test_an_index_from_before_is_read_again_and_keeps_its_documents_meanwhile():
    graph = module("graph_under_test_old")
    root, env = checkout()
    env["PHRO_READER_CACHE"] = str(Path(env["PHRO_GRAPH_DIR"]).parent / "reader")
    docx(root / "docs/spec.docx", "The wombat rule holds.")
    run(root, env, "index")
    os.environ["PHRO_GRAPH_DIR"] = env["PHRO_GRAPH_DIR"]
    try:
        db = graph.connect(root)
        db.execute("pragma user_version=0")
        db.commit()
        db.close()
        code, out = run(root, env, "find", "wombat rule")
        assert out.startswith("docs/spec.docx:") and "1 document is new or changed" in out, out
    finally:
        del os.environ["PHRO_GRAPH_DIR"]

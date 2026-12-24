import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
SCRIPT = HERE / "scripts/restructure.py"
TEMPLATE = HERE / "skills/reconstruction/references/test_structure.py"
sys.path.insert(0, str(SCRIPT.parent))
import restructure

FILES = {
    "run.py": 'from lib.util import f\nfrom lib import helper\nimport json\nif __name__ == "__main__":\n    print(f(), helper.g(), json.load(open("data/table.json"))["a"])\n',
    "lib/__init__.py": "",
    "lib/util.py": "from .helper import g\n\n\ndef f():\n    return g() + 1\n",
    "lib/helper.py": "def g():\n    return 41\n",
    "lib/frag.py": "import sys\nfrom pathlib import Path\nsys.path.insert(0, str(Path(__file__).parents[1]))\n",
    "lib/alias.py": "import lib.helper as h\nimport lib.util\n",
    "tests/__init__.py": "",
    "tests/test_run.py": 'from lib.util import f\n\nassert f() == 42\nprint("pass")\n',
    "docs/guide.md": "See [run](../run.py), `lib/util.py`, [table](../data/table.json) and `C:/nowhere/x.py`.\n",
    "docs/tool.py": "print('code in docs')\n",
    "web/index.html": '<script src="js/main.js"></script>\n',
    "web/js/main.js": "const dep = require('./dep');\nconst table = require('../../data/table.json');\nmodule.exports = dep + table.a;\n",
    "web/js/dep.js": "module.exports = 1;\n",
    "data/table.json": '{"a": 1}\n',
    "backup_old/copy_of_helper.py": "def g():\n    return 41\n",
    "scripts/job.sh": 'python "$PROJECT/run.py"\n',
    "unused.py": "VALUE = 1\n",
    "web/notes.md": "See `../web` for the page.\n",
    "sub/main.py": "from routers.a import b\n",
    "sub/routers/a.py": "b = 1\n",
    "sub/tools/job.py": "from routers.a import b\n",
}
PAD = "# padding so the duplicate check, which ignores tiny files, sees this file.\n" * 4
FILES["lib/helper.py"] += PAD
FILES["backup_old/copy_of_helper.py"] += PAD
MOVES = {"lib": "core/shared", "web/js": "app/js", "backup_old": "legacy/backup_old", "docs/tool.py": "tools/tool.py", "data/table.json": "assets/table.json", "sub": "legacy/sub"}


def build(root):
    for rel, text in FILES.items():
        path = root / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))


def put(root, rel, text):
    (root / rel).write_bytes(text.encode("utf-8"))


def tool(root, *args):
    args = (*args, "--live") if args[0] == "apply" else args
    return subprocess.run([sys.executable, "-I", "-X", "utf8", str(SCRIPT), *args], capture_output=True, text=True, encoding="utf-8", cwd=root)


def own_test(root):
    return subprocess.run([sys.executable, "-m", "tests.test_run"], capture_output=True, text=True, cwd=root)


def fingerprint(root):
    skip = root / ".phro-project"
    return {p.relative_to(root).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in root.rglob("*")
            if p.is_file() and skip not in p.parents and "__pycache__" not in p.parts}


def plan_file(folder, moves):
    path = folder / "moves.json"
    path.write_text(json.dumps({"moves": moves}), encoding="utf-8")
    return str(path)


def edges(scan, src):
    return {(e["dst"], e["how"]) for e in scan.edges if e["src"] == src}


def demo():
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        root = folder / "proj"
        root.mkdir()
        build(root)
        assert own_test(root).stdout.strip() == "pass"

        scan = restructure.Scan(root)
        assert ("lib/util.py", "import") in edges(scan, "run.py") and ("lib/helper.py", "import") in edges(scan, "run.py")
        assert ("lib/helper.py", "import") in edges(scan, "lib/util.py")
        assert ("run.py", "path") in edges(scan, "docs/guide.md") and ("lib/util.py", "path") in edges(scan, "docs/guide.md")
        assert ("web/js/main.js", "path") in edges(scan, "web/index.html")
        assert ("web/js/dep.js", "js") in edges(scan, "web/js/main.js") and ("data/table.json", "path") in edges(scan, "web/js/main.js")
        assert ("run.py", "path") in edges(scan, "scripts/job.sh"), "a path after an environment variable counts"
        assert not any(e["dst"] == "x.py" or "nowhere" in e["token"] for e in scan.edges), "a path outside the project does not resolve"
        found = restructure.smells(scan)
        assert "docs/tool.py" in found["code-in-docs"] and "backup_old" in found["backup-folder"] and "unused.py" in found["orphan-code"]
        assert any("copy_of_helper" in row for row in found["duplicate"])
        assert not found["dangling"], found["dangling"]
        with tempfile.TemporaryDirectory() as other:
            (Path(other) / "api").mkdir()
            (Path(other) / "api/app.py").write_text("x = 1\n", encoding="utf-8")
            (Path(other) / "api/README.md").write_text("Run `api/app.py` with `fixtures/gone.json`, not a path: `a/b c.d`.\n", encoding="utf-8")
            gone = restructure.smells(restructure.Scan(Path(other)))["dangling"]
            assert gone == ["api/README.md:1\tfixtures/gone.json"], gone
        assert {"sys-path", "parents", "file-dir"} <= {row[1] for row in scan.fragile}

        original = fingerprint(root)
        plan = plan_file(folder, MOVES)
        out = tool(root, "plan", str(root), plan)
        assert out.returncode == 0 and "MANUAL\t1" in out.stdout and "dotted import" in out.stdout, out.stdout + out.stderr
        assert fingerprint(root) == original, "plan writes nothing"

        for bad in ({"gone": "x"}, {"lib": "run.py"}, {"lib": "lib/inner"}, {"lib": "../out"}, {"lib": "same", "web": "SAME"}):
            refused = tool(root, "apply", str(root), plan_file(folder, bad))
            assert refused.returncode == 1 and "error" in refused.stdout, (bad, refused.stdout, refused.stderr)
        assert fingerprint(root) == original, "a refused plan changes nothing"

        out = tool(root, "apply", str(root), plan_file(folder, MOVES))
        assert out.returncode == 0, out.stdout + out.stderr
        stamp = out.stdout.split("\n")[0].split("\t")[1]
        text = lambda rel: (root / rel).read_text(encoding="utf-8")
        assert "from core.shared.util import f" in text("run.py") and "from core.shared import helper" in text("run.py")
        assert '"assets/table.json"' in text("run.py")
        assert "from .helper import g" in text("core/shared/util.py"), "a relative import between files that moved together stays"
        assert "import core.shared.helper as h" in text("core/shared/alias.py")
        assert "import lib.util" in text("core/shared/alias.py"), "a dotted import without alias waits for a person"
        assert "(../run.py)" in text("docs/guide.md") and "`core/shared/util.py`" in text("docs/guide.md") and "(../assets/table.json)" in text("docs/guide.md")
        assert 'src="../app/js/main.js"' in text("web/index.html")
        assert "require('./dep')" in text("app/js/main.js") and "require('../../assets/table.json')" in text("app/js/main.js")
        assert "$PROJECT/run.py" in text("scripts/job.sh")
        assert text("web/notes.md") == FILES["web/notes.md"], "a reference that still points the same way keeps its spelling"
        assert text("legacy/sub/main.py") == FILES["sub/main.py"] and text("legacy/sub/tools/job.py") == FILES["sub/tools/job.py"], "a whole subproject keeps its own imports"
        assert not (root / "lib").exists() and not (root / "web/js").exists(), "emptied folders go"

        assert own_test(root).stdout.strip() == "pass", "the project's own test still passes"
        assert tool(root, "verify", str(root), stamp).returncode == 1, "the dotted import is still broken"
        put(root, "core/shared/alias.py", "import core.shared.helper as h\nimport core.shared.util\n")
        ok = tool(root, "verify", str(root), stamp)
        assert ok.returncode == 0 and "VERIFIED" in ok.stdout, ok.stdout + ok.stderr

        saved = text("core/shared/util.py")
        put(root, "core/shared/util.py", saved.replace("from .helper import g", "from .missing import g"))
        broken = tool(root, "verify", str(root), stamp)
        assert broken.returncode == 1 and "lost\t" in broken.stdout, broken.stdout
        put(root, "core/shared/util.py", saved)

        changed = text("core/shared/helper.py")
        put(root, "core/shared/helper.py", changed.replace("return 41", "return 40 + 1"))
        untested = tool(root, "verify", str(root), stamp)
        assert untested.returncode == 1 and "no-test\tcore/shared/helper.py" in untested.stdout, untested.stdout
        put(root, "tests/test_helper.py", "from core.shared import helper\n\nassert helper.g() == 41\n")
        tested = tool(root, "verify", str(root), stamp)
        assert tested.returncode == 0 and "logic-changed\tcore/shared/helper.py" in tested.stdout, tested.stdout
        strong = text("tests/test_run.py")
        put(root, "tests/test_run.py", strong.replace("assert f() == 42\n", "f()\n"))
        weakened = tool(root, "verify", str(root), stamp)
        assert weakened.returncode == 1 and "weaker-test\ttests/test_run.py\t1 checks, now 0" in weakened.stdout, weakened.stdout
        assert "test-edited\ttests/test_run.py" in weakened.stdout, weakened.stdout
        put(root, "tests/test_run.py", strong)
        put(root, "core/new_part.py", "X = 1\n")
        added = tool(root, "verify", str(root), stamp)
        assert added.returncode == 1 and "no-test\tcore/new_part.py" in added.stdout, added.stdout
        (root / "core/new_part.py").unlink()
        (root / "tests/test_helper.py").unlink()
        put(root, "core/shared/helper.py", changed)

        held = tool(root, "undo", str(root), stamp)
        assert held.returncode == 1 and "CHANGED SINCE APPLY" in held.stdout, "undo must not drop later edits silently"
        back = tool(root, "undo", str(root), stamp, "--force")
        assert back.returncode == 0, back.stdout + back.stderr
        assert fingerprint(root) == original, "undo restores every byte"
        assert own_test(root).stdout.strip() == "pass"

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        for rel, text in {"scripts/job.py": "X = 1\n", "skill.md": "Run ${ROOT}/scripts/<name>.py or scripts/<name>.py, not myscripts/x.\n", "tests/test_x.py": 'FOLDER = "scripts"\n'}.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        out = tool(root, "apply", str(root), plan_file(root.parent / root.name, {"scripts": "tools"}))
        (root / "moves.json").unlink()
        stamp = out.stdout.split("\n")[0].split("\t")[1]
        said = tool(root, "verify", str(root), stamp).stdout
        assert said.count("old-mention\tskill.md:1") == 2 and "old-mention\ttests/test_x.py:1" in said, said
        assert "myscripts" not in said, "a longer word is not a mention"

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        (root / "a").mkdir()
        (root / "b").mkdir()
        (root / "a/one.txt").write_text("1\n", encoding="utf-8")
        (root / "b/two.txt").write_text("2\n", encoding="utf-8")
        before = fingerprint(root)
        out = tool(root, "apply", str(root), plan_file(root.parent / root.name, {"a": "b"}))
        (root / "moves.json").unlink()
        assert out.returncode == 0 and (root / "b/one.txt").exists() and (root / "b/two.txt").exists(), out.stdout + out.stderr
        stamp = out.stdout.split("\n")[0].split("\t")[1]
        assert tool(root, "undo", str(root), stamp, "--force").returncode == 0
        assert fingerprint(root) == before and not (root / "b/one.txt").exists(), "undo of a merge touches only what moved"

    with tempfile.TemporaryDirectory() as d:
        root = Path(d)
        for rel, text in {"core/a.py": "X = 1\n", "services/b.py": "from core.a import X\n", "docs/core/x.txt": "doc\n"}.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        (root / "tests").mkdir()
        shutil.copyfile(TEMPLATE, root / "tests/test_structure.py")
        rules = {"top": ["core", "services", "docs", "tests"], "no_code_in": ["docs"], "layers": {"core": [], "services": ["core"]}, "forbid": [{"pattern": r"sys\.path\.insert"}]}
        (root / "docs/core/structure.json").write_text(json.dumps(rules), encoding="utf-8")
        check = lambda: subprocess.run([sys.executable, "-I", "-X", "utf8", "tests/test_structure.py"], capture_output=True, text=True, cwd=root)
        assert check().returncode == 0, check().stderr
        (root / "docs/core/structure.json").write_text(json.dumps({**rules, "layer": {"core": ["services"]}}), encoding="utf-8")
        assert check().returncode == 1 and "layer" in check().stderr, "a misspelled rule would otherwise check nothing"
        (root / "docs/core/structure.json").write_text(json.dumps(rules), encoding="utf-8")
        for rel, text in {"misc/x.txt": "x\n", "docs/y.py": "Y = 1\n", "core/c.py": "from services.b import X\n", "services/d.py": "import sys\nsys.path.insert(0, '.')\n"}.items():
            path = root / rel
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            assert check().returncode == 1, rel
            path.unlink()
            if rel.startswith("misc/"):
                path.parent.rmdir()
        assert check().returncode == 0
        nested = root / ".worktrees/branch/services/e.py"
        nested.parent.mkdir(parents=True)
        nested.write_text("import sys\nsys.path.insert(0, '.')\n", encoding="utf-8")
        assert check().returncode == 0, "dot folders (.worktrees, .claude, ...) are not the project's code: " + check().stderr[-300:]

    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        root = folder / "proj"
        for rel, text in {"src/a.py": "X = 1\n", "docs/n.md": "n\n"}.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        moves = folder / "moves.json"
        moves.write_text(json.dumps({"moves": {"src": "app"}, "also": ["elsewhere"]}), encoding="utf-8")
        refused = tool(root, "apply", str(root), str(moves))
        assert refused.returncode == 1 and "outside.py" in refused.stderr and (root / "src").exists(), refused.stderr
        assert tool(root, "map", str(root)).returncode == 0 and not (root / ".phro-project").exists(), "map writes nothing unless asked"
        out = tool(root, "map", str(root), "--out", str(folder / "map.json"))
        assert out.returncode == 0 and (folder / "map.json").exists(), out.stdout + out.stderr
        out = tool(root, "apply", str(root), plan_file(folder, {"src": "app"}))
        assert out.returncode == 0, out.stdout + out.stderr
        if shutil.which("git"):
            subprocess.run(["git", "init", "-q", str(root)], check=True)
            listed = subprocess.run(["git", "-C", str(root), "status", "--porcelain", "--untracked-files=all"], capture_output=True, text=True, check=True).stdout
            assert ".phro-project" not in listed, "undo data stays out of git"
            shutil.rmtree(root / ".git", onerror=lambda f, p, e: (os.chmod(p, 0o700), f(p)))

    compass = lambda root, *args: subprocess.run([sys.executable, "-I", "-X", "utf8", str(HERE / "scripts/compass.py"), *args, str(root)], capture_output=True, text=True, encoding="utf-8")
    with tempfile.TemporaryDirectory() as d:
        folder = Path(d)
        root = folder / "proj"
        files = {
            "src/app.py": "X = 1\n",
            "src/deep/job.py": "Y = 1\n",
            "src/deep/table.json": "{}\n",
            "src/single.py": "Z = 1\n",
            "src/readme.txt": "stays\n",
            "pipeline/run.py": "W = 1\n",
            "other/o.py": "V = 1\n",
            "setup.toml": "\n",
            "docs/core/README.md": "# 핵심\n\n- `goals.md`\n- `features/app.md`\n",
            "docs/core/goals.md": "# 목표\n\n## 최종 목표\n\n> 결제 API 안정화\n",
            "docs/core/features/app.md": "# 앱\n\n진입점은 `src/app.py`다.\n",
        }
        for rel, text in files.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text, encoding="utf-8")
        manifest = {"refresh_days": 1, "docs": [{"file": "goals.md", "sources": ["~memory"]}, {"file": "features/app.md", "sources": ["src/*.py", "pipeline/run.py", "pipeline", "other/*.py", "*.toml"]}]}
        (root / "docs/core/core.json").write_text(json.dumps(manifest), encoding="utf-8")
        assert compass(root, "stamp").returncode == 0
        original = fingerprint(root)
        plan = folder / "moves.json"
        plan.write_text(json.dumps({"moves": {"src/deep": "lib/deep", "src/single.py": "lib/single.py", "src/app.py": "web/app.py", "pipeline": "training"}}), encoding="utf-8")
        out = tool(root, "apply", str(root), str(plan))
        assert out.returncode == 0, out.stdout + out.stderr
        stamp = out.stdout.split("\n")[0].split("\t")[1]
        sources = json.loads((root / "docs/core/core.json").read_text(encoding="utf-8"))["docs"]
        assert sources[0]["sources"] == ["~memory"], sources
        assert sources[1]["sources"] == ["src/*.py", "lib/deep/*.py", "lib/single.py", "web/app.py", "training/run.py", "training", "other/*.py", "*.toml"], sources
        lint = compass(root, "lint")
        assert lint.stdout.splitlines() == ["dead-source\tfeatures/app.md\tsrc/*.py\tpoint the pattern at where those files are now, or remove it", "FINDINGS\t1"], lint.stdout
        manifest = json.loads((root / "docs/core/core.json").read_text(encoding="utf-8"))
        manifest["docs"][1]["sources"].remove("src/*.py")
        (root / "docs/core/core.json").write_text(json.dumps(manifest), encoding="utf-8")
        assert compass(root, "lint").stdout.strip() == "OK", compass(root, "lint").stdout
        assert compass(root, "stamp").returncode == 0
        future = time.time() + 60
        for rel in ("web/app.py", "lib/deep/job.py", "lib/single.py", "training/run.py"):
            os.utime(root / rel, (future, future))
        said = compass(root, "status").stdout
        assert "features/app.md\t4 changed" in said, said

        (root / "docs/core/structure.md").write_text("# 구조\n", encoding="utf-8")
        manifest = json.loads((root / "docs/core/core.json").read_text(encoding="utf-8"))
        manifest["docs"].append({"file": "structure.md", "brief": "folder rules", "sources": []})
        (root / "docs/core/core.json").write_text(json.dumps(manifest), encoding="utf-8")
        (root / "docs/core/structure.json").write_text("{}\n", encoding="utf-8")
        readme = (root / "docs/core/README.md").read_text(encoding="utf-8") + "- `structure.md`\n"
        (root / "docs/core/README.md").write_text(readme, encoding="utf-8")
        assert compass(root, "stamp").returncode == 0, "the documents step of the reconstruction skill leaves compass clean"

        assert tool(root, "undo", str(root), stamp, "--force").returncode == 0
        (root / "docs/core/structure.md").unlink()
        (root / "docs/core/structure.json").unlink()
        (root / "docs/core/README.md").write_text(files["docs/core/README.md"], encoding="utf-8")
        assert json.loads((root / "docs/core/core.json").read_text(encoding="utf-8"))["docs"][1]["sources"][:2] == ["src/*.py", "pipeline/run.py"], "undo restores the sources too"
        restored = fingerprint(root)
        assert restored == original, sorted(k for k in set(original) | set(restored) if original.get(k) != restored.get(k))
    print("ok")



def ledger_demo():
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        build(root)
        put(root, ".gitignore", "*.log\n")
        put(root, "run.log", "noise\n")
        (root / "inner").mkdir()
        put(root, "inner/app.py", "VALUE = 1\n")
        put(root, "inner/.gitignore", "cache/\n")
        (root / "inner/cache").mkdir()
        put(root, "inner/cache/blob.bin", "x")
        subprocess.run(["git", "init", "-q", str(root / "inner")], check=True)
        put(root, "tests/test_extra.py", "assert True\n")
        (root / "vendored/lib/tests").mkdir(parents=True)
        put(root, "vendored/lib/tests/test_theirs.py", "assert True\n")
        put(root, "vendored/lib/tool.py", 'if __name__ == "__main__":\n    pass\n')
        units = {"units": {"run": {"paths": ["run.py", "lib/"], "tests": ["tests/test_run.py"], "contracts": ["data/table.json"]},
                           "web": {"paths": ["web/"], "entry": ["open web/index.html"]}},
                 "legacy": ["backup_old/"]}
        (root / "docs/core").mkdir(parents=True)
        (root / "docs/core/units.json").write_text(json.dumps(units), encoding="utf-8")
        said = tool(root, "ledger", str(root))
        assert said.returncode == 1 and "  docs/guide.md" in said.stdout, said.stdout
        assert "run.log" not in said.stdout and "inner/cache" not in said.stdout, "ignored files stay out, also in a nested repository"
        assert "  inner/app.py" in said.stdout, "a nested repository's own files are listed"
        units["units"]["project"] = {"paths": [".gitignore", "docs/", "data/", "scripts/", "sub/", "tests/", "unused.py", "inner/"]}
        units["units"]["vendored"] = {"paths": ["vendored/"], "outside": True}
        units["units"]["ghost"] = {"paths": ["nowhere/"], "tests": ["tests/test_gone.py::test_a"]}
        (root / "docs/core/units.json").write_text(json.dumps(units), encoding="utf-8")
        said = tool(root, "ledger", str(root))
        assert "UNCLAIMED\t0" in said.stdout and "EMPTY\t1" in said.stdout and "MISSING\t1" in said.stdout, said.stdout
        assert "ghost\ttests\ttests/test_gone.py::test_a" in said.stdout, said.stdout
        assert "UNLISTED-TEST\t1\n  tests/test_extra.py" in said.stdout, said.stdout
        assert "UNLISTED-ENTRY\t1\n  run.py" in said.stdout, "outside code is exempt, the project's own main is not"
        del units["units"]["ghost"]
        units["units"]["run"]["tests"].append("tests/test_extra.py")
        units["units"]["run"]["entry"] = ["python run.py"]
        (root / "docs/core/units.json").write_text(json.dumps(units), encoding="utf-8")
        said = tool(root, "ledger", str(root))
        assert said.returncode == 1 and "UNLISTED-CONTEXT\t1\n  docs/core/units.json" in said.stdout, "the core documents are agent text"
        units["context"] = ["docs/core/"]
        (root / "docs/core/units.json").write_text(json.dumps(units), encoding="utf-8")
        said = tool(root, "ledger", str(root))
        assert said.returncode == 0 and "unit\trun\tentry 1\tcontracts 1\ttests 2\tchecks 0" in said.stdout, said.stdout

        put(root, "CLAUDE.md", "rules\n")
        (root / ".claude/skills/x").mkdir(parents=True)
        put(root, ".claude/skills/x/SKILL.md", "skill\n")
        put(root, "vendored/lib/AGENTS.md", "theirs\n")
        said = tool(root, "ledger", str(root))
        assert "UNLISTED-CONTEXT\t2\n  .claude/skills/x/SKILL.md\n  CLAUDE.md" in said.stdout, said.stdout
        memory = Path(tmp).parent / f"memory-{root.name}"
        units["context"] += ["CLAUDE.md", ".claude/", memory.as_posix()]
        (root / "docs/core/units.json").write_text(json.dumps(units), encoding="utf-8")
        said = tool(root, "ledger", str(root))
        assert "UNCLAIMED\t0" in said.stdout and f"MISSING\t1\n  context\t{memory.as_posix()}" in said.stdout, said.stdout
        memory.mkdir()
        try:
            said = tool(root, "ledger", str(root))
        finally:
            memory.rmdir()
        assert said.returncode == 0 and "CONTEXT\t4" in said.stdout, said.stdout
        del units["context"][-1]

        def ledger(text, **aims):
            put(root, "docs/core/goals.md", "# Goals\n\n## Final goal\n\n> ship\n\n## Now\n\n" + text)
            for name in units["units"]:
                units["units"][name].pop("goals", None)
                if name in aims:
                    units["units"][name]["goals"] = aims[name]
            (root / "docs/core/units.json").write_text(json.dumps(units), encoding="utf-8")
            return tool(root, "ledger", str(root))

        said = ledger("- Fast search\n")
        assert said.returncode == 1 and "UNNUMBERED-GOAL\t1\n  docs/core/goals.md:9\tFast search" in said.stdout and "UNSAID" not in said.stdout, said.stdout
        listed = "- [G1] Fast search: 100 ms\n- [G2] Certified\n- [G3 x] Own index\n  > \"no\"\n"
        said = ledger(listed, run=["G1", "G9"], web=["G3"])
        assert said.returncode == 1 and "UNSAID-GOAL\t1\n  project" in said.stdout and "UNKNOWN-GOAL\t1\n  run\tG9" in said.stdout, "outside code needs none: " + said.stdout
        said = ledger(listed, run=["G1"], web=["G3"], project=[])
        assert said.returncode == 0 and "SERVES-NO-GOAL\t1\n  project" in said.stdout and "SERVES-ENDED-GOAL\t1\n  web\tG3" in said.stdout, said.stdout
        assert "GOAL-WITHOUT-UNIT\t1\n  G2\tCertified" in said.stdout, said.stdout
    print("ledger ok")

if __name__ == "__main__":
    demo()
    ledger_demo()

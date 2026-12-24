"""shadow.py: a project folder without git gets a branch, nothing moves where people work until it lands, and a landing can be undone."""
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_outside import HERE, put

ENV = {**os.environ, "GIT_CONFIG_GLOBAL": os.devnull, "GIT_CONFIG_NOSYSTEM": "1"}


def run(script, *args):
    return subprocess.run([sys.executable, "-I", "-X", "utf8", str(HERE / f"scripts/{script}.py"), *map(str, args)], capture_output=True, text=True, encoding="utf-8", env=ENV)


def git(folder, *args):
    done = subprocess.run(["git", "-C", str(folder), "-c", "user.name=t", "-c", "user.email=t@t", *args], capture_output=True, text=True, encoding="utf-8", env=ENV)
    assert done.returncode == 0, done.stderr
    return done.stdout


def seen(root):
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file() and not {".phro-project", ".worktrees", ".git"} & set(p.relative_to(root).parts)}


def folder_without_git(test):
    def ran():
        with tempfile.TemporaryDirectory() as base:
            root = Path(base).resolve() / "home/proj"
            for rel, text in {"tools/eval.py": "print(1)\r\n", "tools/.env": "KEY=1\n", "tools/big.bin": "x" * 2_100_000, "run.md": "Run `tools/eval.py`.\n", "한글 문서.md": "글\n",
                              ".gitignore": "*.log\n", "a.log": "noise\n", "inner/app.py": "A = 1\n", "queue/tickets/T1.md": "see tools/eval.py\n"}.items():
                put(root / rel, text)
            for repo in ("inner", "queue"):
                git(root / repo, "init", "-q")
                git(root / repo, "add", "-A")
                git(root / repo, "commit", "-qm", "a")
            test(root, root / ".worktrees/r")
    ran.__name__ = test.__name__
    return ran


def begin(root):
    said = run("shadow", "start", root, "--name", "r", "--max-mb", 2)
    assert said.returncode == 0, said.stdout + said.stderr
    return said.stdout


def move(root, tree):
    plan = root.parent / "moves.json"
    put(plan, json.dumps({"moves": {"tools": "ops"}}))
    said = run("restructure", "apply", tree, plan)
    assert said.returncode == 0, said.stdout + said.stderr
    git(tree, "add", "-A")
    git(tree, "commit", "-qm", "move")


@folder_without_git
def test_a_move_is_refused_where_people_work(root, tree):
    plan = root.parent / "moves.json"
    put(plan, json.dumps({"moves": {"tools": "ops"}}))
    before = seen(root)
    said = run("restructure", "apply", root, plan)
    assert said.returncode == 1 and "shadow.py start" in said.stderr and seen(root) == before, said.stderr


@folder_without_git
def test_start_leaves_the_folder_alone_and_names_what_it_left_out(root, tree):
    before = seen(root)
    dry = run("shadow", "start", root, "--dry-run")
    assert dry.returncode == 0 and "RECORDED" in dry.stdout and not (root / ".phro-project").exists(), dry.stderr
    said = begin(root)
    assert seen(root) == before and not (root / ".git").exists()
    assert "left-out\ttools/.env\tlooks like a key" in said and "left-out\ttools/big.bin\t2 MB" in said and "nested\tinner\tgit -C" in said, said
    held = set(seen(tree))
    assert held == {"tools/eval.py", "run.md", "한글 문서.md", ".gitignore"}, held
    assert (tree / "tools/eval.py").read_bytes() == b"print(1)\r\n", "line endings stay"
    assert "already started" in run("shadow", "start", root).stderr


@folder_without_git
def test_landing_moves_everything_at_once_and_can_go_back(root, tree):
    begin(root)
    before = seen(root)
    move(root, tree)
    assert seen(root) == before, "nothing moves before the landing"
    early = run("outside", "draft", root, "--from", tree)
    assert early.returncode == 0 and "NOT-MERGED" in run("outside", "apply", root).stdout, early.stderr
    said = run("shadow", "land", root)
    assert said.returncode == 0 and "left-behind\ttools/.env\tits folder is now ops/.env" in said.stdout, said.stdout + said.stderr
    assert (root / "ops/eval.py").is_file() and not (root / "tools/eval.py").exists() and (root / "run.md").read_text(encoding="utf-8") == "Run `ops/eval.py`.\n"
    assert (root / "tools/.env").is_file() and (root / "tools/big.bin").is_file(), "what was left out stays where it was"
    done = run("outside", "apply", root)
    assert done.returncode == 0 and (root / "queue/tickets/T1.md").read_text(encoding="utf-8") == "see ops/eval.py\n", done.stdout + done.stderr
    commit = said.stdout.split("BACK\t")[1].split()[-1]
    put(root / "ops/eval.py", "print(2)\n")
    kept = run("shadow", "back", root, commit)
    assert kept.returncode == 1 and "changed-since" in kept.stdout and (root / "ops/eval.py").exists(), kept.stdout
    assert run("shadow", "back", root, commit, "--force").returncode == 0
    now = seen(root)
    assert {k: v for k, v in now.items() if not k.startswith("queue/")} == {k: v for k, v in before.items() if not k.startswith("queue/")}


@folder_without_git
def test_work_done_meanwhile_is_merged_in_the_worktree_first(root, tree):
    begin(root)
    move(root, tree)
    put(root / "tools/eval.py", "print(3)\r\n")
    put(root / "new.md", "new\n")
    before = seen(root)
    said = run("shadow", "land", root)
    assert said.returncode == 1 and "CHANGED-MEANWHILE\t2" in said.stdout and seen(root) == before, said.stdout + said.stderr
    git(tree, "merge", "-q", "--no-edit", said.stdout.split()[-1])
    put(tree / "loose.py", "L = 1\n")
    assert "UNCOMMITTED\t1" in run("shadow", "land", root).stdout and seen(root) == before
    (tree / "loose.py").unlink()
    landed = run("shadow", "land", root)
    assert landed.returncode == 0 and (root / "ops/eval.py").read_bytes() == b"print(3)\r\n" and (root / "new.md").is_file(), landed.stdout + landed.stderr


@folder_without_git
def test_a_repository_inside_is_part_of_the_worktree(root, tree):
    line = next(l for l in begin(root).splitlines() if l.startswith("nested\t"))
    count = lambda where: run("restructure", "map", where).stdout.splitlines()[0]
    alone = count(tree)
    assert subprocess.run(line.split("\t")[2], shell=True, capture_output=True, env=ENV).returncode == 0
    assert int(count(tree).split("\t")[1]) == int(alone.split("\t")[1]) + 1, (alone, count(tree))
    put(tree / "docs/core/units.json", json.dumps({"units": {"all": {"paths": [".gitignore", "*.md", "tools/"]}}, "context": ["docs/core/"]}))
    assert "UNCLAIMED\t1\n  inner/app.py" in run("restructure", "ledger", tree).stdout


@folder_without_git
def test_a_repository_inside_can_move_and_never_lands_as_an_empty_folder(root, tree):
    line = next(l for l in begin(root).splitlines() if l.startswith("nested\t"))
    assert subprocess.run(line.split("\t")[2], shell=True, capture_output=True, env=ENV).returncode == 0
    put(tree / "run.md", "Run `inner/app.py`.\n")
    git(tree, "commit", "-q", "-am", "names it")
    put(tree / "moves.json", json.dumps({"moves": {"inner": "apps/inner"}}))
    moved = run("restructure", "apply", tree, tree / "moves.json")
    (tree / "moves.json").unlink()
    git(root / "inner", "worktree", "repair", str(tree / "apps/inner"))
    assert moved.returncode == 0 and "prunable" not in git(root / "inner", "worktree", "list"), moved.stdout + moved.stderr
    git(tree, "add", "-A")
    git(tree, "commit", "-q", "-m", "all of it")
    before = seen(root)
    said = run("shadow", "land", root)
    assert said.returncode == 1 and "repository-in-commit\tapps/inner" in said.stdout and seen(root) == before, said.stdout + said.stderr
    git(tree, "rm", "-q", "--cached", "apps/inner")
    git(tree, "commit", "-q", "-m", "without it")
    said = run("shadow", "land", root)
    assert said.returncode == 0 and "left-behind\tinner\tits folder is now apps/inner" in said.stdout, said.stdout + said.stderr
    assert (root / "run.md").read_text(encoding="utf-8") == "Run `apps/inner/app.py`.\n" and (root / "inner/app.py").is_file() and not (root / "apps").exists()

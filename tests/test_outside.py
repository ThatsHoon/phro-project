"""outside.py: a move reaches the project's plugin copy, memory and scheduled tasks only after the merge, whole and undoable.
limits.py: every line that can hold an agent back gets a verdict. restructure.py: a worktree is not a second copy of the project."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
import clone
import places

MOVES = {"tools": "ops/checks", "scripts/graph.py": "lib/graph.py", "run job": "jobs/run job", "mix/a.py": "one/a.py", "mix/b.py": "two/b.py"}


def put(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode("utf-8"))


class World:
    def __init__(self, base):
        self.home = Path(base).resolve() / "home"
        self.root = self.home / "work/proj"
        self.config = self.home / ".claude"
        self.env = {**os.environ, "USERPROFILE": str(self.home), "HOME": str(self.home), "CLAUDE_CONFIG_DIR": str(self.config),
                    **{f"GIT_{who}_{what}": "t@t" for who in ("AUTHOR", "COMMITTER") for what in ("NAME", "EMAIL")}}
        for rel, text in {"tools/eval.py": "print(1)\n", "scripts/graph.py": "G = 1\n", "run job/a.py": "A = 1\n", "mix/a.py": "A = 1\n", "mix/b.py": "B = 1\n",
                          "stay/x.py": "X = 1\n", ".gitignore": ".worktrees/\n.phro-project/\n", "CLAUDE.md": "Run `tools/eval.py`.\n"}.items():
            put(self.root / rel, text)
        self.git("init", "-q")
        self.git("add", "-A")
        self.git("commit", "-qm", "a")
        self.copy = self.home / "phro-PROJ"
        self.backup = self.home / "phro-PROJ.backup"
        put(self.copy / "scripts/graph.py", "x = 1\n")
        put(self.copy / "skills/orig/SKILL.md", "The plugin's `scripts/graph.py`, and tools/eval.py.\n")
        put(self.copy / ".claude-plugin/plugin.json", json.dumps({"name": "phro-PROJ"}))
        files = {rel: clone.digest(self.copy / rel) for rel in clone.files_of(self.copy)}
        put(self.copy / "origin.json", json.dumps({"origin": "phro-project", "project": str(self.root), "files": files}))
        shutil.copytree(self.copy, self.backup)
        self.memory = self.config / "projects" / places.key_of(self.root) / "memory"
        put(self.memory / "a.md", "use `tools/eval.py`\n")
        put(self.config / "projects/C--other/memory/b.md", "use `tools/eval.py`\n")
        self.task = self.config / "scheduled-tasks/nightly"
        put(self.task / "SKILL.md", f"cd {self.root.as_posix()} && python tools/eval.py\n")
        put(self.config / "scheduled-tasks/foreign/SKILL.md", f"cd {self.root.as_posix()}-web && python tools/eval.py\n")
        self.skill = self.copy / "skills/mine/SKILL.md"

    def git(self, *args):
        done = subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", *args], cwd=self.root, capture_output=True, text=True)
        assert done.returncode == 0, done.stderr

    def run(self, script, *args):
        return subprocess.run([sys.executable, "-I", "-X", "utf8", str(HERE / f"scripts/{script}.py"), *map(str, args)], capture_output=True, text=True, encoding="utf-8", env=self.env)

    def move(self, moves=None):
        self.tree = self.root / ".worktrees/r"
        if not self.tree.exists():
            self.git("worktree", "add", "-q", str(self.tree), "-b", "r")
        plan = self.home / "moves.json"
        put(plan, json.dumps({"moves": moves or MOVES}))
        done = self.run("restructure", "apply", self.tree, plan)
        assert done.returncode == 0, done.stdout + done.stderr
        return done.stdout.split("\n")[0].split("\t")[1]

    def merge(self):
        subprocess.run(["git", "add", "-A"], cwd=self.tree, check=True)
        subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "move"], cwd=self.tree, check=True)
        self.git("merge", "-q", "r")

    def draft(self, place, rel):
        return self.root / ".phro-project/reconstruction/context-after/files" / place / rel


def world(test):
    def run():
        with tempfile.TemporaryDirectory() as base:
            test(World(base))
    run.__name__ = test.__name__
    return run


def snapshot(*folders):
    return {p: p.read_bytes() for f in folders for p in f.rglob("*") if p.is_file()}


@world
def test_every_spelling_of_a_moved_path_follows(w):
    root, back = w.root.as_posix(), str(w.root)
    put(w.skill, "\r\n".join((f"abs {root}/tools/eval.py:12", f"win {back}\\tools\\eval.py", f'json "{back}\\tools\\eval.py"'.replace("\\", "\\\\"), "home ~/work/proj/tools/eval.py",
                              "env ${CLAUDE_PROJECT_DIR}/scripts/graph.py", "rel `tools/eval.py`.", "dot ./tools/eval.py", "glob tools/*.py", "dir tools/ here", "space `run job/a.py`",
                              "own ${CLAUDE_PLUGIN_ROOT}/scripts/graph.py", "url https://x.test/tools/eval.py", f"longer {root}-web/tools/eval.py", "stay stay/x.py", "조사 tools/eval.py에서")))
    put(w.copy / "scripts/mine.py", "T = ROOT / 'tools' / 'eval.py'\nG = 'scripts/graph.py'\nM = 'mix/'\nQ = \"$DATA/tools/eval.py\"\nN = 'tools/gone.py'\n")
    before = snapshot(w.copy, w.config)
    w.move()
    said = w.run("outside", "draft", w.root, "--from", w.tree)
    assert said.returncode == 0, said.stdout + said.stderr
    assert snapshot(w.copy, w.config) == before, "a draft changes nothing outside"
    assert w.draft("copy-phro-PROJ", "skills/mine/SKILL.md").read_bytes().decode("utf-8").split("\r\n") == [
        f"abs {root}/ops/checks/eval.py:12", f"win {back}\\ops\\checks\\eval.py", f'json "{back}\\ops\\checks\\eval.py"'.replace("\\", "\\\\"), "home ~/work/proj/ops/checks/eval.py",
        "env ${CLAUDE_PROJECT_DIR}/lib/graph.py", "rel `ops/checks/eval.py`.", "dot ./ops/checks/eval.py", "glob ops/checks/*.py", "dir ops/checks/ here", "space `jobs/run job/a.py`",
        "own ${CLAUDE_PLUGIN_ROOT}/scripts/graph.py", "url https://x.test/tools/eval.py", f"longer {root}-web/tools/eval.py", "stay stay/x.py", "조사 ops/checks/eval.py에서"]
    assert w.draft("memory", "a.md").read_text(encoding="utf-8") == "use `ops/checks/eval.py`\n"
    assert w.draft("task-nightly", "SKILL.md").read_text(encoding="utf-8") == f"cd {root} && python ops/checks/eval.py\n"
    drafts = {p.name for p in (w.root / ".phro-project/reconstruction/context-after/files").iterdir()}
    assert drafts == {"copy-phro-PROJ", "memory", "task-nightly"}, drafts
    assert not w.draft("copy-phro-PROJ", "skills/orig/SKILL.md").exists(), "a file equal to the original's is the plugin's, not the project's"
    checked = w.run("outside", "check", w.root)
    assert checked.returncode == 0 and "LEFT\t0" in checked.stdout, checked.stdout + checked.stderr
    for number, why in ((1, "a bare name"), (2, "also a file beside this text"), (3, "more than one place"), (4, "after $DATA"), (5, "not a file git knew")):
        assert any(f"mine.py:{number}\t" in line and why in line for line in checked.stdout.splitlines()), (number, checked.stdout)


@world
def test_nothing_is_written_before_the_merge_and_restore_puts_it_back(w):
    put(w.skill, "`tools/eval.py`\n")
    put(w.memory / "dead.md", "tools/eval.py never works\n")
    before = snapshot(w.copy, w.config)
    w.move()
    assert w.run("outside", "draft", w.root, "--from", w.tree).returncode == 0
    early = w.run("outside", "apply", w.root)
    assert early.returncode == 1 and "not-merged\t" in early.stdout and snapshot(w.copy, w.config) == before, early.stdout
    w.merge()
    w.draft("memory", "dead.md").unlink()
    put(w.draft("memory", "new.md"), "merged from two\n")
    put(w.memory / "a.md", "use `tools/eval.py`, written since\n")
    stale = w.run("outside", "apply", w.root)
    assert stale.returncode == 1 and "a.md" in stale.stdout and w.skill.read_text(encoding="utf-8") == "`tools/eval.py`\n", stale.stdout
    before[w.memory / "a.md"] = (w.memory / "a.md").read_bytes()
    assert w.run("outside", "draft", w.root, "--from", w.tree).returncode == 0
    assert not w.draft("memory", "dead.md").exists(), "a second draft keeps what the audit deleted"
    done = w.run("outside", "apply", w.root)
    assert done.returncode == 0 and "DELETED\t1" in done.stdout and "ADDED\t1" in done.stdout, done.stdout + done.stderr
    assert w.skill.read_text(encoding="utf-8") == "`ops/checks/eval.py`\n" and not (w.memory / "dead.md").exists() and (w.memory / "new.md").exists()
    assert "written since" in (w.memory / "a.md").read_text(encoding="utf-8")
    clean = w.run("outside", "check", w.root)
    assert clean.returncode == 0 and "the real files" in clean.stdout, clean.stdout
    put(w.skill, "`tools/eval.py`\n")
    assert w.run("outside", "check", w.root).returncode == 1, "an old path that comes back is found"
    put(w.skill, "`ops/checks/eval.py`\n")
    stamp = done.stdout.split("\n")[0].split("\t")[1]
    assert w.run("outside", "restore", w.root, stamp).returncode == 0
    assert snapshot(w.copy, w.config) == before, "restore puts every byte back"


@world
def test_audited_drafts_survive_later_phases(w):
    put(w.skill, "`tools/eval.py`\n")
    assert w.run("outside", "draft", w.root).returncode == 0, "the audit runs before anything moves"
    put(w.draft("memory", "a.md"), "short: tools/eval.py\n")
    w.move({"tools": "ops"})
    assert w.run("outside", "draft", w.root, "--from", w.tree).returncode == 0
    assert w.draft("memory", "a.md").read_text(encoding="utf-8") == "short: ops/eval.py\n"
    import time
    time.sleep(1.1)
    undone = w.move({"ops": "wrong"})
    assert w.run("restructure", "undo", w.tree, undone).returncode == 0
    time.sleep(1.1)
    w.move({"ops": "lib/checks"})
    assert w.run("outside", "draft", w.root, "--from", w.tree).returncode == 0
    assert w.draft("memory", "a.md").read_text(encoding="utf-8") == "short: lib/checks/eval.py\n"
    assert w.draft("copy-phro-PROJ", "skills/mine/SKILL.md").read_text(encoding="utf-8") == "`lib/checks/eval.py`\n", "two phases follow as one, an undone one not at all"
    put(w.memory / "a.md", "changed at both ends\n")
    both = w.run("outside", "draft", w.root, "--from", w.tree)
    assert both.returncode == 1 and "conflict\t" in both.stdout and w.draft("memory", "a.md").read_text(encoding="utf-8").startswith("short"), both.stdout


@world
def test_a_new_path_that_was_an_old_one_is_not_moved_twice(w):
    put(w.skill, "a `mix/a.py` b `stay/x.py`\n")
    w.move({"mix": "third", "stay": "mix"})
    assert w.run("outside", "draft", w.root, "--from", w.tree).returncode == 0
    assert w.draft("copy-phro-PROJ", "skills/mine/SKILL.md").read_text(encoding="utf-8") == "a `third/a.py` b `mix/x.py`\n"
    assert w.run("outside", "check", w.root).returncode == 0


@world
def test_a_nested_repository_and_moved_session_folders(w):
    put(w.skill, "`app/src/main.py` and `src/main.py`\n")
    nested = w.root / "app"
    put(nested / "src/main.py", "M = 1\n")
    (w.config / "projects" / f"{places.key_of(w.root)}-tools").mkdir()
    plan = w.home / "nested.json"
    put(plan, json.dumps({"moves": {"src": "core"}}))
    assert w.run("restructure", "apply", nested, plan).returncode == 0
    w.move({"tools": "ops"})
    said = w.run("outside", "draft", w.root, "--from", f"{nested}=app", "--from", w.tree)
    assert said.returncode == 0, said.stdout + said.stderr
    assert w.draft("copy-phro-PROJ", "skills/mine/SKILL.md").read_text(encoding="utf-8") == "`app/core/main.py` and `src/main.py`\n"
    assert "SESSIONS\t1" in w.run("outside", "check", w.root).stdout


@world
def test_the_ledger_misses_no_outside_place_and_no_worktree_counts_twice(w):
    count = lambda: w.run("restructure", "map", w.root).stdout.splitlines()[0]
    alone = count()
    w.git("worktree", "add", "-q", str(w.root / ".worktrees/a"), "-b", "a")
    w.git("worktree", "add", "-q", str(w.root / ".claude/worktrees/b"), "-b", "b")
    assert count() == alone, (alone, count())
    ledger = {"units": {"all": {"paths": ["*"]}}, "context": ["CLAUDE.md", "docs/core/"]}
    put(w.root / "docs/core/units.json", json.dumps(ledger))
    for folder in (w.root, w.root / ".worktrees/a"):
        put(folder / "docs/core/units.json", json.dumps(ledger))
        said = w.run("restructure", "ledger", folder)
        assert "UNLISTED-CONTEXT\t3" in said.stdout and w.copy.as_posix() in said.stdout and ".backup" not in said.stdout, said.stdout
    ledger["context"] += [w.copy.as_posix(), "~/.claude/projects/" + places.key_of(w.root), w.task.as_posix()]
    put(w.root / "docs/core/units.json", json.dumps(ledger))
    assert "UNLISTED-CONTEXT\t0" in w.run("restructure", "ledger", w.root).stdout
    shared = w.run("outside", "draft", w.root, "--at", w.config / "projects/C--other/memory")
    assert shared.returncode == 1 and "shared with other projects" in shared.stderr, shared.stderr


@world
def test_old_mentions_reach_the_core_documents_and_skip_the_ledger_s_superseded_code(w):
    put(w.root / "docs/core/app.md", "Globs `tools/*.py`.\n")
    put(w.root / "attic/old.md", "Globs `tools/*.py`.\n")
    put(w.root / "legacy/live.md", "Globs `tools/*.py`.\n")
    put(w.root / "docs/core/units.json", json.dumps({"units": {}, "legacy": ["attic/"]}))
    w.git("add", "-A")
    w.git("commit", "-qm", "docs")
    said = w.run("restructure", "verify", (stamp := w.move({"tools": "ops"})) and w.tree, stamp).stdout
    assert "old-mention\tdocs/core/app.md:1" in said and "old-mention\tlegacy/live.md:1" in said and "attic/old.md" not in said, said


@world
def test_the_queue_and_local_settings_follow_though_no_branch_holds_them(w):
    put(w.root / ".gitignore", ".worktrees/\n.phro-project/\n.claude/settings.local.json\n")
    w.git("add", "-A")
    w.git("commit", "-qm", "ignore")
    assert w.run("queue", "init", w.root).returncode == 0
    asked = w.run("queue", "ask", w.root, "--title", "a", "--question", "keep tools/eval.py?", "--option", "A", "--priority", "2", "--reason", "r",
                  "--session", "12345678-aaaa-bbbb-cccc-1234567890ab", "--link", "tools/eval.py")
    assert asked.returncode == 0, asked.stdout + asked.stderr
    ticket = next((w.root / "queue/tickets").glob("*.md"))
    note, trail, local = (w.root / rel for rel in ("queue/notes/t1.md", "queue/trail.tsv", ".claude/settings.local.json"))
    put(note, "## Files\n\ntools/eval.py\n")
    put(trail, "2026-12-01T00:00:00Z\ts\tp\td\tw\ttools/eval.py\tok\tnone\n")
    put(local, json.dumps({"permissions": {"allow": ["Bash(python tools/eval.py)"]}}))
    inner = lambda *a: subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@t", "-C", str(w.root / "queue"), *a], capture_output=True, text=True).stdout
    inner("add", "-A")
    inner("commit", "-qm", "t")
    before = snapshot(ticket.parent, note.parent) | {local: local.read_bytes(), trail: trail.read_bytes()}
    w.move({"tools": "ops"})
    w.merge()
    assert w.run("outside", "draft", w.root, "--from", w.tree).returncode == 0 and "LEFT\t0" in w.run("outside", "check", w.root).stdout
    done = w.run("outside", "apply", w.root)
    assert done.returncode == 0 and "QUEUE" not in done.stdout and "SKIPPED" not in done.stdout, done.stdout + done.stderr
    assert all("tools/eval.py" not in p.read_text(encoding="utf-8") and "ops/eval.py" in p.read_text(encoding="utf-8") for p in (ticket, note, local))
    assert trail.read_bytes() == before[trail], "the trail says what was true then"
    assert inner("status", "--porcelain") == "" and "paths after" in inner("log", "-1", "--format=%s"), "the queue's own repository holds the edit"
    assert w.run("outside", "restore", w.root, done.stdout.split("\n")[0].split("\t")[1]).returncode == 0
    assert snapshot(ticket.parent, note.parent) | {local: local.read_bytes(), trail: trail.read_bytes()} == before and inner("status", "--porcelain") == ""


@world
def test_a_korean_ban_is_found_whatever_its_verb(w):
    bans = ["정기 결제 기능은 만들지 않는다.", "표를 넣지 마라.", "색을 바꾸지 마세요.", "새 폴더를 만들지 말자.", "로그를 남기지는 않는다.", "캐시는 안 쓴다."]
    fine = ["만들지 여부는 정한다.", "이미지 말풍선을 그린다.", "편지 마감은 금요일이다.", "제안 한다면 적는다."]
    put(w.root / "CLAUDE.md", "\n".join(bans + fine) + "\n")
    w.run("limits", "scan", w.root)
    rows = [line.split("\t") for line in (w.root / ".phro-project/reconstruction/limits.tsv").read_text(encoding="utf-8").splitlines()]
    assert [(r[2], r[4]) for r in rows] == [("ban", f"CLAUDE.md:{n}") for n in range(1, len(bans) + 1)], rows


@world
def test_every_limit_gets_a_verdict_and_the_verdict_is_carried_out(w):
    put(w.root / "CLAUDE.md", "Never touch `tools/eval.py`.\n> \"결제는 만들지 말자\" 금지\nWrite at most 3 files. See docs/plan.md.\n")
    put(w.root / "docs/plan.md", "Route B is a dead end.\nAt most 9 rows.\n")
    put(w.root / "docs/far.md", "이 방법은 불가능하다.\n표는 금지.\n")
    put(w.root / "vendor/r.md", "never\n")
    put(w.root / "docs/core/units.json", json.dumps({"units": {"v": {"paths": ["vendor/"], "outside": True}}}))
    put(w.memory / "a.md", "That does not work.\n")
    said = w.run("limits", "scan", w.root)
    base = w.root / ".phro-project/reconstruction"
    rows = [line.split("\t") for line in (base / "limits.tsv").read_text(encoding="utf-8").splitlines()]
    assert {(r[1], r[2], r[4]) for r in rows} == {("context", "ban", "CLAUDE.md:1"), ("context", "ban", "CLAUDE.md:2"), ("context", "cap", "CLAUDE.md:3"), ("context", "closed", "memory/a.md:1"),
                                                  ("linked", "closed", "docs/plan.md:1"), ("other", "closed", "docs/far.md:1"), ("other", "ban", "docs/far.md:2")}, rows
    assert [r[4] for r in rows if r[3] == "quoted"] == ["CLAUDE.md:2"] and "dead end" not in said.stdout, "counts only on the screen"
    assert "UNJUDGED\t7" in w.run("limits", "check", w.root).stdout
    name = {r[4]: r[0] for r in rows}
    verdicts = {name["CLAUDE.md:1"]: "delete", name["CLAUDE.md:2"]: "keep", name["CLAUDE.md:3"]: "ask", name["docs/plan.md:1"]: "convert", name["memory/a.md:1"]: "delete", "docs/": "keep"}
    write = lambda: put(base / "verdicts.tsv", "".join(f"{k}\t{v}\tbecause\n" for k, v in verdicts.items()))
    write()
    assert w.run("limits", "check", w.root).returncode == 0
    final = w.run("limits", "check", w.root, "--final")
    assert final.returncode == 1 and "OPEN\t1" in final.stdout and "STILL-THERE\t3" in final.stdout, final.stdout
    put(w.root / "CLAUDE.md", (w.root / "CLAUDE.md").read_text(encoding="utf-8").replace("Never touch `tools/eval.py`.\n", ""))
    put(w.root / "docs/plan.md", "Route B failed in 2026-11 with X; again when Y.\n")
    assert w.run("outside", "draft", w.root).returncode == 0
    put(w.draft("memory", "a.md"), "Works.\n")
    verdicts[name["CLAUDE.md:3"]] = "keep"
    write()
    final = w.run("limits", "check", w.root, "--final")
    assert final.returncode == 0, "a draft counts as done: " + final.stdout
    put(base / "verdicts.tsv", f"{name['CLAUDE.md:2']}\tmaybe\tx\n")
    assert "BAD-LINE\t1" in w.run("limits", "check", w.root).stdout

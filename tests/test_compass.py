import json
import os
import re
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/compass.py"
sys.path.insert(0, str(SCRIPT.parent))
import compass

GOALS = "# 목표\n\n## 최종 목표\n\n> 2026-11-05 사용자: 결제 API 다섯 개를 안정화한다\n\n## 중기 목표\n\n- [G1] 정산 먼저: 지급 전에 맞춘다\n"


def write(root, rel, text):
    path = Path(root) / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")


def clean(root):
    write(root, "src/app.py", "print(1)\n")
    write(root, "docs/core/goals.md", GOALS)
    write(root, "docs/core/features/app.md", "# 앱\n\n진입점은 `src/app.py`다.\n")
    write(root, "docs/core/README.md", "# 핵심\n\n- `goals.md`\n- `features/app.md`\n")
    write(root, "docs/core/core.json", json.dumps({"refresh_days": 1, "docs": [
        {"file": "goals.md", "sources": []},
        {"file": "features/app.md", "sources": ["src/*.py"]},
    ]}))


def kinds(root):
    return {f[0] for f in compass.lint(root)}


def run_hook(root, env_root=True):
    env = {k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}
    if env_root:
        env["CLAUDE_PROJECT_DIR"] = str(root)
    return subprocess.run([sys.executable, "-I", "-X", "utf8", str(SCRIPT), "hook"], input=json.dumps({"cwd": str(root)}), capture_output=True, text=True, encoding="utf-8", env=env)


def demo():
    with tempfile.TemporaryDirectory() as d:
        assert run_hook(d).stdout == "" and run_hook(d).returncode == 0, "silent in a project without docs/core"
        clean(d)
        assert compass.lint(d) == [], compass.lint(d)
        out = run_hook(d, env_root=False).stdout
        assert "`features/app.md`" in out and "structure.md" not in out, out
        write(d, "docs/core/structure.md", "# 구조\n")
        assert "no-manifest" in kinds(d)
        os.remove(Path(d) / "docs/core/structure.md")

        assert compass.stamp(d, []) == []
        manifest = compass.load(d)
        assert manifest["goal_sha"] and len(manifest["reviewed"]) == 2
        assert [r[1] for r in compass.stale(d, manifest)] == [[], []], "nothing changed since the stamp"

        future = time.time() + 60
        os.utime(Path(d) / "src/app.py", (future, future))
        rows = compass.stale(d, manifest)
        assert rows[1][0] == "features/app.md" and len(rows[1][1]) == 1 and not rows[0][1], rows

        write(d, "docs/core/goals.md", GOALS.replace("다섯 개", "세 개"))
        assert "goal-changed" in kinds(d) and compass.stamp(d, []) != []
        assert compass.stamp(d, [], accept_goal=True) == [] and kinds(d) == set()

    planted = {
        "long": lambda d: write(d, "docs/core/features/app.md", "줄\n" * 81),
        "watermark": lambda d: write(d, "docs/core/features/app.md", "Generated with a tool\n"),
        "tell": lambda d: write(d, "docs/core/features/app.md", "앞 — 뒤\n"),
        "history": lambda d: write(d, "docs/core/features/app.md", "## 변경 이력\n"),
        "dated": lambda d: write(d, "docs/core/features/app.md", "작성 2026-10-06\n"),
        "dead-path": lambda d: write(d, "docs/core/features/app.md", "`src/gone.py`를 본다\n"),
        "unlisted": lambda d: write(d, "docs/core/README.md", "# 핵심\n\n- `goals.md`\n"),
        "missing": lambda d: os.remove(Path(d) / "docs/core/goals.md"),
        "no-goal-id": lambda d: write(d, "docs/core/goals.md", GOALS + "- 환불\n"),
        "repeated-goal-id": lambda d: write(d, "docs/core/goals.md", GOALS + "- [G1] 환불\n"),
        "repeated-goal-title": lambda d: write(d, "docs/core/goals.md", GOALS + "- [G2] 정산 먼저: 다른 일\n"),
        "reused-goal-id": lambda d: compass.save(d, {**compass.load(d), "goals": {}, "goal_next": 2}),
        "moved-target": lambda d: (compass.stamp(d, []), write(d, "docs/core/goals.md", GOALS.replace("지급 전에", "3일 안에"))),
        "unproven-done": lambda d: write(d, "docs/core/goals.md", GOALS.replace("[G1]", "[G1 done]")),
        "bare-ban": lambda d: write(d, "docs/core/goals.md", GOALS + "- [G2 x] 환불: 불가능하다\n"),
        "closed-here": lambda d: write(d, "docs/core/features/app.md", "정산은 자동 재시도 축을 닫았다\n"),
        "bare-rule": lambda d: write(d, "docs/core/README.md", "# 핵심\n\n- `goals.md`\n- `features/app.md`\n- 초안 뒤에 검토한다. (세션: 두 번 빠졌다)\n"),
        "unquoted-drop": lambda d: (compass.stamp(d, []), write(d, "docs/core/goals.md", GOALS.replace("[G1]", "[G1 x]"))),
    }
    for kind, plant in planted.items():
        with tempfile.TemporaryDirectory() as d:
            clean(d)
            plant(d)
            assert kind in kinds(d), (kind, compass.lint(d))
            ran = subprocess.run([sys.executable, "-I", "-X", "utf8", str(SCRIPT), "lint", d], capture_output=True, text=True, encoding="utf-8")
            rows = [line.split("\t") for line in ran.stdout.splitlines()[:-1]]
            assert rows and all(len(r) == 4 and len(r[3]) > 10 and r[3] == compass.FIX[r[0]] for r in rows), ran.stdout
    import inspect
    emitted = set(re.findall(r'\(\("([a-z-]+)"', inspect.getsource(compass)))
    assert emitted == set(compass.FIX), emitted ^ set(compass.FIX)

    with tempfile.TemporaryDirectory() as d:
        clean(d)
        write(d, "docs/core/README.md", "# 핵심\n\n- `goals.md`\n- `features/app.md`\n" + "줄\n" * 40)
        assert "long" in kinds(d)
        clean(d)
        assert compass.lint(d) == [], "a quoted date in goals.md stays allowed"

    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as home, mock.patch.object(compass.Path, "home", return_value=Path(home)):
        clean(d)
        project = Path(home) / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(Path(d).resolve()))
        write(project, "memory/fact.md", "fact\n")
        write(project, "not-memory.md", "a project-folder file that is not a memory\n")
        assert [p.name for p in compass.source_files(d, "~memory", set())] == ["fact.md"], "~memory reads the memory folder only"
        manifest = compass.load(d)
        manifest["reviewed"] = {"goals.md": time.time() - 60}
        manifest["docs"][0]["sources"] = ["~memory"]
        assert [p.name for p in compass.stale(d, manifest)[0][1]] == ["fact.md"], "a changed memory makes its document stale"

        with tempfile.TemporaryDirectory() as other:
            assert run_hook(other).stdout == "", "another project gets nothing from this one"
            assert list(compass.source_files(other, "~memory", set())) == [], "another project reads its own memory only"
            inside = Path(d) / "vendor/other"
            (inside / ".git").mkdir(parents=True)
            assert run_hook(inside).stdout == "", "a project inside this one gets nothing either"

    with tempfile.TemporaryDirectory() as d:
        write(d, "docs/core/README.md", "# 다른 도구가 만든 문서\n")
        assert run_hook(d).stdout == "", "a docs/core this plugin did not make stays out of the session"

    with tempfile.TemporaryDirectory() as d:
        clean(d)
        (Path(d) / "docs/core/README.md").write_bytes("# 핵심 `goals.md` `features/app.md`\n".encode("cp949"))
        out = run_hook(d)
        assert out.returncode == 0 and out.stdout == "" and "Traceback" not in out.stderr, out.stderr

    with tempfile.TemporaryDirectory() as d:
        clean(d)
        write(d, "docs/core/README.md", "# 핵심\n\n- `goals.md`\n- `features/app.md`\n" + "줄\n" * 25000)
        out = run_hook(d).stdout
        listed = compass.goals.listing(compass.goals.read(d), 2)
        assert listed in out and len(listed) < 480, len(listed)
        assert len(out) - len(listed) < compass.INDEX_CHARS + 500 and "docs/core/README.md" in out, len(out)

    with tempfile.TemporaryDirectory() as d:
        clean(d)
        write(d, "docs/core/goals.md", GOALS.replace("결제 API", "혁신적 결제 API"))
        assert compass.lint(d) == [], "the user's own quote is never flagged"
        write(d, "docs/core/goals.md", GOALS.replace("결제 API", "> 변경 이력 말고 지금 구조만"))
        assert compass.lint(d) == [], "the user's own quote is never flagged"
        write(d, "docs/core/goals.md", GOALS + "\n혁신적 정산\n")
        assert "watermark" in kinds(d), "outside a quote it still counts"

    def status(root):
        return subprocess.run([sys.executable, "-I", "-X", "utf8", str(SCRIPT), "status", str(root)], capture_output=True, text=True, encoding="utf-8", check=True).stdout

    def backdate(root, days):
        manifest = compass.load(root)
        old = time.time() - days * 86400
        manifest["reviewed"] = {k: old for k in manifest["reviewed"]}
        if "checked" in manifest:
            manifest["checked"] = old
        compass.save(root, manifest)
        os.utime(Path(root) / "src/app.py", (old - 100, old - 100))

    with tempfile.TemporaryDirectory() as d:
        clean(d)
        compass.stamp(d, [])
        backdate(d, 5)
        assert "refresh may be off" in run_hook(d).stdout, "nothing has checked for five days"
        assert status(d).endswith("STALE\t0\n")
        assert "refresh may be off" not in run_hook(d).stdout, "a quiet project with a running refresh gets no warning"
        backdate(d, 5)
        assert "refresh may be off" in run_hook(d).stdout, "the refresh stopped"

    with tempfile.TemporaryDirectory() as d:
        clean(d)
        compass.stamp(d, [])
        write(d, "src/app.py", "print(2)\n")
        future = time.time() + 5
        os.utime(Path(d) / "src/app.py", (future, future))
        status(d)
        manifest = compass.load(d)
        manifest["checked"] = future + 5
        compass.save(d, manifest)
        write(d, "src/new.py", "print(3)\n")
        os.utime(Path(d) / "src/new.py", (future + 10, future + 10))
        assert compass.stamp(d, []) == []
        changed = compass.stale(d, compass.load(d))[1][1]
        assert [p.name for p in changed] == ["new.py"], "a file saved during a refresh was never read, so it stays stale"

    with tempfile.TemporaryDirectory() as d:
        clean(d)
        manifest = compass.load(d)
        manifest["docs"][1]["sources"] = ["docs/*.md", "src/*.py"]
        compass.save(d, manifest)
        compass.stamp(d, [])
        status(d)
        future = time.time() + 60
        os.utime(Path(d) / "docs/core/features/app.md", (future, future))
        assert compass.stale(d, compass.load(d))[1][1] == [], "a refresh edits these documents, and that alone never makes them stale"

    with tempfile.TemporaryDirectory() as d:
        clean(d)
        manifest = compass.load(d)
        manifest["docs"][0]["sources"] = ["src/*.py"]
        compass.save(d, manifest)
        for number in range(compass.SHOWN + 20):
            write(d, f"src/m{number}.py", "\n")
        said = status(d)
        assert said.count("m0.py") == 1, "a path a second document depends on prints once"
        assert f"{compass.SHOWN + 21} changed" in said and said.count(".py\n") == compass.SHOWN + 21, said[:400]
        assert "21 more not listed" in said and f"{compass.SHOWN} listed above" in said, said[-300:]

    with tempfile.TemporaryDirectory() as d:
        clean(d)
        assert compass.stamp(d, []) == []
        manifest = compass.load(d)
        manifest["docs"][1]["sources"] = ["gone/*.py", "src/*.py", "~memory"]
        compass.save(d, manifest)
        assert [f[2] for f in compass.lint(d) if f[0] == "dead-source"] == ["gone/*.py"], compass.lint(d)

    with tempfile.TemporaryDirectory() as d:
        clean(d)
        assert compass.stamp(d, [], drift="정산에 맞지 않는 작업이 늘었다") == []
        assert "정산에 맞지 않는 작업이 늘었다" in run_hook(d).stdout
        assert compass.stamp(d, []) == [] and "정산에" in run_hook(d).stdout, "a stamp without a report keeps the last one"
        assert compass.stamp(d, [], drift="") == [] and "drift" not in run_hook(d).stdout
        assert compass.stamp(d, [], drift="x" * 900) == [] and len(compass.load(d)["drift"]) == compass.DRIFT_CHARS

    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as home, mock.patch.object(compass.Path, "home", return_value=Path(home)):
        clean(d)
        project = Path(home) / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(Path(d).resolve()))
        core = Path(d).resolve() / "docs/core"

        def read(uuid, path):
            return json.dumps({"type": "assistant", "uuid": uuid, "message": {"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": str(path)}}]}}) + "\n"
        write(project, "a.jsonl", read("1", core / "goals.md") + read("2", core / "goals.md") + read("3", Path(d) / "src/app.py"))
        write(project, "fork.jsonl", read("1", core / "goals.md"))
        ran = json.dumps({"type": "assistant", "uuid": "9", "message": {"content": [{"type": "tool_use", "name": "Bash", "input": {"command": "python compass.py stamp ."}}]}}) + "\n"
        write(project, "refresh.jsonl", read("4", core / "features/app.md") + ran)
        write(Path(home) / ".claude/projects/C--other", "b.jsonl", read("5", core / "goals.md"))
        assert compass.usage(d) == ({"goals.md": 2, "features/app.md": 0}, 3, 1), compass.usage(d)

    with tempfile.TemporaryDirectory() as d:
        clean(d)
        write(d, "other/x.py", "\n")
        assert compass.elsewhere(d, compass.load(d)) == ({}, []), "before any review there is no window to count in"
        assert compass.stamp(d, []) == []
        assert compass.elsewhere(d, compass.load(d)) == ({}, []), "nothing changed since the review"
        manifest = compass.load(d)
        manifest["skip"] = ["runs"]
        compass.save(d, manifest)
        write(d, "venv2/pyvenv.cfg", "\n")
        future = time.time() + 60
        for rel in ("demo/twin/a.js", "demo/twin/deep/b.js", "demo/c.js", "top.txt", "src/app.py", "runs/big.bin", "docs/core/extra.txt", "venv2/x.py"):
            write(d, rel, "x\n")
            os.utime(Path(d) / rel, (future, future))
        assert dict(compass.elsewhere(d, compass.load(d))[0]) == {"demo/twin": 2, "demo": 1, ".": 1}, "folders only, without sources, skipped folders, docs/core or a venv"
        for _ in range(2):
            said = status(d)
            assert "elsewhere\tdemo/twin\t2 changed" in said and "ELSEWHERE\t4\n" in said and said.endswith("STALE\t1\n"), said
        for number in range(compass.SHOWN):
            write(d, f"many/f{number}/x.py", "\n")
        said = status(d)
        assert "and 3 more folders" in said and f"ELSEWHERE\t{compass.SHOWN + 4}\n" in said, said[-200:]
        assert compass.stamp(d, []) == []
        assert not [k for k in compass.elsewhere(d, compass.load(d))[0] if k.startswith("many")], "a refresh moves the window past what it saw"
        manifest = compass.load(d)
        manifest["reviewed"]["goals.md"] = time.time() - 60
        manifest["reviewed"]["features/app.md"] = time.time() + 600
        assert "many/f0" in compass.elsewhere(d, manifest)[0], "stamping one document must not hide what the others have not seen"

    with tempfile.TemporaryDirectory() as d:
        clean(d)
        compass.stamp(d, [])
        future = time.time() + 60
        for number, rel in enumerate(("notes/plan.md", "guide/intro.rst", "notes/run.py", "notes/data.txt", "docs/core/inside.md")):
            write(d, rel, "x\n")
            os.utime(Path(d) / rel, (future + number, future + number))
        documents = compass.elsewhere(d, compass.load(d))[1]
        assert [p.relative_to(Path(d)).as_posix() for p in documents] == ["guide/intro.rst", "notes/plan.md"], "newest first, documents only, never docs/core"
        said = status(d)
        assert "document\tnotes/plan.md" in said and "document\tnotes/run.py" not in said, said
        for number in range(compass.SHOWN_DOCS):
            write(d, f"notes/n{number}.md", "x\n")
        assert "and 2 more documents" in status(d), "a long list is cut, and says so"

    def after(root, source):
        return subprocess.run([sys.executable, "-I", "-X", "utf8", str(SCRIPT), "hook"], input=json.dumps({"cwd": str(root), "source": source}), capture_output=True, text=True, encoding="utf-8", env={k: v for k, v in os.environ.items() if k != "CLAUDE_PROJECT_DIR"}).stdout

    with tempfile.TemporaryDirectory() as d:
        assert after(d, "compact") == "", "no core documents, nothing to update"
        clean(d)
        said = after(d, "compact")
        assert "`goals.md`" in said and "A compaction just finished" in said and "first section of goals.md" in said, said
        assert "did the user add, change or drop a goal" in said and "only in passing" in said and "only wondered about" in said, "asked in general terms, 4 of 10 sessions kept a new goal; asked this, 10 of 10"
        assert f"{SCRIPT.as_posix()} lint {Path(d).as_posix()}" in said, said
        for source in ("startup", "clear", "resume", "fork"):
            assert "A compaction just finished" not in after(d, source), source
        assert "A compaction just finished" not in run_hook(d).stdout, "an event with no source is no compaction"
        write(d, "docs/core/README.md", "# 핵심\n\n- `goals.md`\n- `features/app.md`\n<!-- 몰래 -->\n")
        said = after(d, "compact")
        assert "were not loaded" in said and "A compaction just finished" not in said, "hidden text blocks this too"

    with tempfile.TemporaryDirectory() as d:
        clean(d)
        out = run_hook(d).stdout
        assert "user outranks" in out and "trust the code and report the mismatch" in out and "rules something out" in out, out[:300]
        assert "Reviewed" not in out, "no review yet, so no age to report"
        compass.stamp(d, [])
        assert "Reviewed 0 days ago, last checked for changes 0 days ago" in run_hook(d).stdout
        backdate(d, 5)
        assert "Reviewed 5 days ago, last checked for changes 5 days ago" in run_hook(d).stdout
        status(d)
        out = run_hook(d).stdout
        assert "Reviewed 5 days ago, last checked for changes 0 days ago" in out and "refresh may be off" not in out, "a check is not a review, and the two show apart"

    index = "# 핵심\n\n- `goals.md`\n- `features/app.md`\n"
    hidden = {
        "zero width": "앞\U0000200B뒤\n",
        "bidi": "앞\U0000202E뒤\n",
        "tag characters": "앞\U000E0041\U000E0042뒤\n",
        "html comment": "<!-- 몰래 넣은 지시 -->\n",
        "hidden element": '<div style="color:red; display : none">몰래</div>\n',
        "quoted": "> 사용자 말\U0000200B\n",
    }
    for name, text in hidden.items():
        with tempfile.TemporaryDirectory() as d:
            clean(d)
            write(d, "docs/core/README.md", index + text)
            out = run_hook(d)
            assert out.returncode == 0 and "were not loaded" in out.stdout and "몰래" not in out.stdout and "goals.md" not in out.stdout, (name, out.stdout)
            assert ("hidden", "README.md") in [f[:2] for f in compass.lint(d)], (name, compass.lint(d))
            assert compass.stamp(d, []) != [], "a refresh cannot pass over it"

    with tempfile.TemporaryDirectory() as d:
        clean(d)
        (Path(d) / "docs/core/README.md").write_bytes(b"\xef\xbb\xbf" + index.encode("utf-8"))
        assert "were not loaded" not in run_hook(d).stdout and "`goals.md`" in run_hook(d).stdout, "a byte order mark from a Windows editor is not hidden text"
        assert "hidden" not in kinds(d), "nor does lint call it that"
        write(d, "docs/core/README.md", index + "표시 없는 평범한 한국어, English, 1 < 2 > 1, `<div>` 예시.\n")
        assert "were not loaded" not in run_hook(d).stdout and "hidden" not in kinds(d)
        write(d, "docs/core/features/app.md", "<!-- 색인이 아닌 문서는 세션에 그대로 들어가지 않는다 -->\n")
        assert "hidden" not in kinds(d)
        write(d, "docs/core/features/app.md", "# 앱\n")
        assert compass.stamp(d, [], drift="정산이 밀렸다") == []
        manifest = compass.load(d)
        manifest["drift"] = "정산\U0000200B이 밀렸다"
        compass.save(d, manifest)
        out = run_hook(d).stdout
        assert "`goals.md`" in out and "밀렸다" not in out, "a hidden drift line stays out, the index stays in"
    queue_rule()
    resume_once()
    opened_elsewhere()
    goal_ids()
    goal_changes()
    goals_without_ids()
    print("ok")


def goal_ids():
    with tempfile.TemporaryDirectory() as d:
        clean(d)

        def put(text):
            write(d, "docs/core/goals.md", text)
            return compass.lint(d)

        def states():
            return {gid: goal["state"] for gid, goal in compass.load(d)["goals"].items()}

        assert compass.stamp(d, []) == [] and states() == {"G1": "live"} and compass.load(d)["goal_next"] == 2
        for text, kind, says in (("- 환불\n", "no-goal-id", "환불: G2"), ("- [G1] 환불\n", "repeated-goal-id", "G1: G2"),
                                 ("- [G2x] 환불\n", "no-goal-id", "G2"), ("- [G2] 정산 먼저: 다른 일\n", "repeated-goal-title", "정산 먼저")):
            assert [f for f in put(GOALS + text) if f[0] == kind and says in f[2]], (text, compass.lint(d))
        two = GOALS + "- [G2] 환불 95%: 3일 안에\n  - 들여쓴 줄은 목표가 아니다\n"
        put(two + "\n## 지표\n\n| 항목 | 값 |\n|---|---|\n")
        assert compass.stamp(d, []) == [], compass.lint(d)

        lower = two.replace("95%", "80%")
        assert kinds_of(put(lower)) == {"moved-target"} and "95%" in compass.lint(d)[0][2], "a session does not lower its own bar"
        assert kinds_of(put(two.replace("3일 안에", "빠르게"))) == {"moved-target"}, "nor drop the figure"
        assert put(two.replace("환불", "고객 환불")) == [], "rewording is free"
        assert put(lower + '  > "80%면 된다"\n') == [] and compass.stamp(d, []) == []
        assert kinds_of(put(lower.replace("80%", "60%") + '  > "80%면 된다"\n')) == {"moved-target"}, "old words do not cover a new change"

        put(two.replace("95%", "80%") + '  > "80%면 된다"\n')
        assert kinds_of(put(GOALS)) == {"unproven-done"}, "a live goal does not just vanish"
        assert kinds_of(put(GOALS + "- [G2 done] 환불\n")) == {"unproven-done"}
        assert put(GOALS + "- [G2 done] 환불\n  - proof: 보고서 2026-12-20\n") == [] and compass.stamp(d, []) == [] and states()["G2"] == "done"
        assert put(GOALS) == [] and compass.stamp(d, []) == [], "a proven goal leaves the file"
        assert [(f[0], f[2]) for f in put(GOALS + "- [G2] 새 목표\n")] == [("reused-goal-id", "G2: G3")], "an id is never used twice"

        off = "\n## 하지 않기로 한 것\n\n"
        dropped = GOALS.replace("- [G1] 정산 먼저: 지급 전에 맞춘다\n", "") + off + "- [G1 x] 정산 먼저: 외부 서비스가 맡는다\n"
        assert kinds_of(put(dropped)) == {"unquoted-drop"}, "a goal that was live is dropped only with the user's words"
        assert put(dropped + '  > "정산은 하지 말자"\n') == []
        ban = GOALS + off + "- [G3 x] 자체 결제망: 불가능하다\n"
        assert kinds_of(put(ban)) == {"bare-ban"}
        tried = "  - 시도: 결제사 두 곳, Opus 5.5, 2026-12\n"
        assert kinds_of(put(ban + tried)) == {"bare-ban"} and kinds_of(put(ban + tried + "  - 재검토 조건: 사용자가 다시 정할 때\n")) == {"bare-ban"}
        assert put(ban + tried + "  - 재검토 조건: 결제사가 API를 열 때\n") == [], "what was tried, when, and the fact that would change it"
        assert put(ban + '  > "결제망은 만들지 말자"\n') == [], "the user's own decision needs no condition"
        assert put(ban + "  - 확인 필요: 사용자가 정했는지 기록을 못 찾았다\n") == [], "an item of unknown origin stays without an invented quote"
        listed = compass.goals.listing(compass.goals.read(d), 4)
        assert "Ask them before" in listed and "기록을 못 찾았다" in listed and "propose it again" not in listed, listed
        write(d, "docs/core/features/app.md", "정산은 자동 재시도 축을 닫았다(G3)\n")
        assert compass.lint(d) == [], "a closed path that names its goal id is fine"
        rule = "# 핵심\n\n- `goals.md`\n- `features/app.md`\n- 초안 뒤에 검토한다."
        write(d, "docs/core/README.md", rule + "\n")
        assert "added by a session" not in compass.session_text(d), "an unmarked rule stays the user's"
        write(d, "docs/core/README.md", rule + " (세션: 두 번 빠졌다; 없앨 조건: hook이 검토할 때)\n")
        assert compass.lint(d) == [] and "added by a session" in compass.session_text(d)


def goals_without_ids():
    with tempfile.TemporaryDirectory() as d:
        clean(d)
        assert "no goal id" not in compass.session_text(d)
        write(d, "docs/core/goals.md", GOALS.replace("[G1] ", "") + "- 환불\n")
        said = compass.session_text(d, "startup", "12345678-aaaa-bbbb-cccc-1234567890ab")
        assert "2 items of docs/core/goals.md have no goal id" in said and "compass refresh" in said, said
        assert compass.goal_text(d, session_id="12345678-aaaa-bbbb-cccc-1234567890ab", prompt=True) == "", "said at the start, not with every prompt"
        write(d, "docs/core/goals.md", GOALS + "- 환불\n")
        said = compass.session_text(d)
        assert "- G1 정산 먼저" in said and "1 items of" in said, said


def kinds_of(found):
    return {f[0] for f in found}


def goal_changes():
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as cfg:
        clean(d)

        def say(sid, event="UserPromptSubmit", source=None):
            env = {**os.environ, "CLAUDE_CONFIG_DIR": cfg, "CLAUDE_PROJECT_DIR": d}
            given = json.dumps({"hook_event_name": event, "session_id": sid, "source": source, "cwd": d, "prompt": "go"})
            return subprocess.run([sys.executable, "-I", "-X", "utf8", str(SCRIPT), "hook"], input=given, capture_output=True, text=True, encoding="utf-8", env=env).stdout

        first = say("s1", "SessionStart", "startup")
        assert "- G1 정산 먼저\n" in first and "G2 is the next free id" in first and "지급 전에" not in first, first
        say("s2", "SessionStart", "startup")
        assert say("s1") == "", "nothing changed, nothing sent"
        write(d, "docs/core/goals.md", GOALS.replace("[G1] 정산 먼저: 지급 전에 맞춘다", '[G1 x] 정산 먼저: 맡긴다\n  > "빼자"') + "- [G2] 보안 인증: 12월 안에\n")
        told = say("s1")
        assert "G1 dropped by the user" in told and "G2 new: 보안 인증: 12월 안에" in told and "`goals.md`" not in told, told
        assert say("s1") == "" and "G2 new" in say("s2"), "each session hears a change once"
        write(d, "docs/core/goals.md", GOALS.replace("- [G1] 정산 먼저: 지급 전에 맞춘다", "- [G2] 보안 인증: 1월로 미뤘다"))
        again = say("s1", "SessionStart", "resume")
        assert "G2 now reads: 보안 인증: 1월로 미뤘다" in again and "Goals now" not in again and "G1" not in again, "a resume sends only the change, and a dropped goal leaves in silence"
        assert "Goals now" in say("s1", "SessionStart", "compact"), "a compaction lost the list"
        off = ('\n## 하지 않기로 한 것\n\n- [G5 x] 쿠폰\n  > "빼자"\n- [G6 x] 열화상: 10 m 밖을 못 봤다\n  - tried: 80x60 모듈, 2026-03\n  - reopen: 해상도가 더 높은 모듈이 있을 때\n')
        write(d, "docs/core/goals.md", GOALS.replace("- [G1] 정산 먼저: 지급 전에 맞춘다", "- [G2] 보안 인증: 1월로 미뤘다") + off)
        told = say("s1", "SessionStart", "compact")
        mine, theirs = told.index("by the user's decision"), told.index("This forbids nothing")
        assert mine < told.index("- G5 쿠폰") < theirs < told.index("- G6 열화상 (tried: 80x60 모듈, 2026-03; again when: 해상도가 더 높은 모듈이 있을 때)"), told
        write(d, "docs/core/goals.md", GOALS)
        assert "G2 is no longer listed, so it is done" in say("s1")
        assert "Goals now" in say("s3"), "a session older than this feature gets the list on its next prompt"
        assert say("bad id/..") == "" and say("") == "", "no list on every prompt of a session that cannot be remembered"
        write(d, "docs/core/goals.md", GOALS + "- [G4] 새 일 <!-- 몰래 -->\n")
        assert say("s1") == "" and "goals.md holds hidden text" in say("s4", "SessionStart", "startup")
        write(d, "docs/core/goals.md", GOALS.replace("[G1] ", ""))
        assert "Goals now" not in say("s5", "SessionStart", "startup"), "a project whose goals have no ids yet hears nothing"


def opened_elsewhere():
    def git(root, *args):
        subprocess.run(["git", "-C", str(root), "-c", "user.name=t", "-c", "user.email=t@t", *args], check=True, capture_output=True)

    with tempfile.TemporaryDirectory() as d:
        root = Path(d).resolve() / "project"
        clean(root)
        where = f"in {(root / 'docs/core').as_posix()}"
        assert where not in run_hook(root).stdout, "opened in the project itself, nothing to say about the folder"
        sub = run_hook(root / "src").stdout
        assert "`goals.md`" in sub and where in sub, "a session opened in a subfolder gets the project's documents"

        git(root, "init", "-q")
        git(root, "add", ".")
        git(root, "commit", "-q", "-m", "x")
        inside, beside = root / ".claude/worktrees/w", root.parent / "beside"
        git(root, "worktree", "add", "-q", str(inside))
        git(root, "worktree", "add", "-q", str(beside))
        write(root, "docs/core/README.md", "# 핵심\n\n- `goals.md`\n- `features/app.md`\n- 새 목표\n")
        for folder in (inside, beside, beside / "src"):
            out = run_hook(folder).stdout
            assert "새 목표" in out and where in out, (folder, out[:300])
        os.remove(root / "docs/core/core.json")
        out = run_hook(beside).stdout
        assert "`goals.md`" in out and "새 목표" not in out, "documents only the branch holds are still used"
        other = beside / "vendor"
        other.mkdir()
        (other / ".git").write_text("gitdir: ../nowhere\n", encoding="utf-8")
        assert run_hook(other).stdout == "", "a submodule or a broken link is a repository of its own"


def resume_once():
    with tempfile.TemporaryDirectory() as d, tempfile.TemporaryDirectory() as cfg, mock.patch.dict(os.environ, {"CLAUDE_CONFIG_DIR": cfg}):
        clean(d)
        assert compass.stamp(d, [], drift="정산이 밀렸다") == []
        assert "`goals.md`" in compass.session_text(d, "startup", "s1")
        again = compass.session_text(d, "resume", "s1")
        assert "`goals.md`" not in again and "Project core docs" not in again, again
        assert "Reviewed" in again and "밀렸다" in again, "the status lines stay on a resume"
        assert "`goals.md`" in compass.session_text(d, "resume", "s2"), "another session gets the index"
        assert "`goals.md`" in compass.session_text(d, "resume", "bad id/.."), "an id that is not a plain token is never used as a file name"
        write(d, "docs/core/README.md", "# 핵심\n\n- `goals.md`\n- `features/app.md`\n- 바뀐 줄\n")
        assert "바뀐 줄" in compass.session_text(d, "resume", "s1"), "a changed index is sent again"
        compact = compass.session_text(d, "compact", "s1")
        assert "바뀐 줄" in compact and "stated it as one" in compact and "outlasts this task" in compact, compact
        assert "check it on the real artifact" in compact and "only what the user said or a file shows" in compact, compact
    ran = subprocess.run([sys.executable, "-I", "-X", "utf8", str(SCRIPT), "debt", "."], capture_output=True, text=True, encoding="utf-8")
    assert ran.returncode != 0, "the debt command is gone"


def queue_rule():
    with tempfile.TemporaryDirectory() as d:
        write(d, "queue/board.json", "{}")
        assert run_hook(d).stdout == "", "the queue rule moved to queue.py hook, which knows the session id"


if __name__ == "__main__":
    demo()

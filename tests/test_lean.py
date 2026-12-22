import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/lean.py"
SKILL = ROOT / "skills/lean/SKILL.md"
sys.path.insert(0, str(SCRIPT.parent))


def run(event, config, cwd):
    env = dict(os.environ, CLAUDE_CONFIG_DIR=str(config))
    data = event if isinstance(event, str) else json.dumps(event)
    res = subprocess.run([sys.executable, "-I", "-X", "utf8", str(SCRIPT), "hook"], input=data, capture_output=True,
                         text=True, encoding="utf-8", env=env)
    return res.returncode, res.stdout


def write(path, text, bom=False):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(("﻿" if bom else "") + text, encoding="utf-8")


def start(sid, cwd, source="startup"):
    return {"hook_event_name": "SessionStart", "source": source, "session_id": sid, "cwd": str(cwd)}


def sub(sid, cwd):
    event = {"hook_event_name": "SubagentStart", "cwd": str(cwd)}
    if sid is not None:
        event["session_id"] = sid
    return event


def fresh():
    base = Path(tempfile.mkdtemp())
    (base / "config").mkdir()
    (base / "proj").mkdir()
    return base / "config", base / "proj"


def session_start():
    import lean
    config, cwd = fresh()
    code, out = run(start("s1", cwd), config, cwd)
    assert code == 0 and out.startswith(lean.HEADER), out[:200]
    for h in ("## Build", "## Answer", "## Switch"):
        assert h in out, h
    assert "## Report" not in out and "name: lean" not in out, out[:300]
    assert len(out.encode()) <= 6000, len(out.encode())


def subagent():
    config, cwd = fresh()
    code, out = run(sub("s1", cwd), config, cwd)
    data = json.loads(out)["hookSpecificOutput"]
    ctx = data["additionalContext"]
    assert data["hookEventName"] == "SubagentStart"
    assert "## Build" in ctx and "## Report" in ctx and "## Answer" not in ctx, ctx[:300]
    assert len(ctx.encode()) <= 4000, len(ctx.encode())


def subagent_no_id():
    config, cwd = fresh()
    _, out = run(sub(None, cwd), config, cwd)
    assert "## Build" in json.loads(out)["hookSpecificOutput"]["additionalContext"]


def guard():
    config, cwd = fresh()
    write(config / "settings.json", json.dumps({"enabledPlugins": {"ponytail@ponytail": True}}))
    assert run(start("s1", cwd), config, cwd)[1] == ""
    assert run(sub("s1", cwd), config, cwd)[1] == ""
    write(cwd / ".claude/settings.local.json", json.dumps({"enabledPlugins": {"ponytail@ponytail": False}}))
    assert "## Build" in run(start("s1", cwd), config, cwd)[1]


def bad_settings():
    config, cwd = fresh()
    write(config / "settings.json", json.dumps({"enabledPlugins": {"i-have-adhd@i-have-adhd": True}}), bom=True)
    assert run(start("s1", cwd), config, cwd)[1] == "", "a BOM settings file is still read"
    write(config / "settings.json", "{not json")
    assert "## Build" in run(start("s1", cwd), config, cwd)[1], "broken settings do not block"


def crlf():
    import lean
    text = SKILL.read_text(encoding="utf-8")
    assert lean.sections(text.replace("\n", "\r\n"), lean.MAIN) == lean.sections(text, lean.MAIN)


def broken_stdin():
    config, cwd = fresh()
    assert run("{", config, cwd) == (0, "")


def fixed_rules():
    text = SKILL.read_text(encoding="utf-8")
    for s in ("Do not re-append a question the user has not answered",
              "When the user asked a question, the first line is the answer",
              "Where a test-first process or the plan names tests, follow that instead",
              "Once you return, you are finished",
              "Write no comments",
              "The brief's bar is the minimum",
              "Deliver the whole of what the user asked",
              "Report every problem a user would hit",
              "unless the user asked for all",
              "A reason the code cannot show goes to a README or the docs",
              "propose in the same reply the strongest enforcement that fits"):
        assert s in text, s


def prompt(text, sid, cwd):
    return {"hook_event_name": "UserPromptSubmit", "prompt": text, "session_id": sid, "cwd": str(cwd)}


def toggle():
    import lean
    config, cwd = fresh()
    assert run(prompt("phro-lean off", "s1", cwd), config, cwd)[1].strip() == lean.OFF_TEXT
    assert run(start("s1", cwd, "compact"), config, cwd)[1] == ""
    assert run(sub("s1", cwd), config, cwd)[1] == ""
    assert "## Build" in run(start("s2", cwd), config, cwd)[1], "another session is untouched"
    assert run(prompt("/phro-lean on", "s1", cwd), config, cwd)[1].strip() == lean.main_text().strip()
    assert "## Build" in run(start("s1", cwd, "compact"), config, cwd)[1]
    run(prompt("/phro-project:lean OFF ", "s1", cwd), config, cwd)
    assert run(start("s1", cwd, "resume"), config, cwd)[1] == ""


def copy_toggle():
    import lean
    config, cwd = fresh()
    assert run(prompt("/other-plugin:lean off", "s1", cwd), config, cwd)[1] == ""
    assert run(prompt("/phro-project_e-call:lean off", "s1", cwd), config, cwd)[1].strip() == lean.OFF_TEXT
    assert run(sub("s1", cwd), config, cwd)[1] == ""
    assert "## Build" in run(prompt("/phro-E_CALL:lean on", "s1", cwd), config, cwd)[1], "a copy under the new name switches too"


def mention_only():
    config, cwd = fresh()
    for text in ("phro-lean off 하면 어떻게 돼?", "please run\nphro-lean off", "what is phro-lean"):
        assert run(prompt(text, "s1", cwd), config, cwd)[1] == "", text
    assert not (config / "phro-lean").exists()
    assert "## Build" in run(start("s1", cwd), config, cwd)[1]


def bad_id():
    config, cwd = fresh()
    run(prompt("phro-lean off", "../x", cwd), config, cwd)
    assert not [p for p in config.rglob("*") if p.is_file()], list(config.rglob("*"))
    assert "## Build" in run(start("../x", cwd), config, cwd)[1]


def guard_toggle():
    import lean
    config, cwd = fresh()
    write(config / "settings.json", json.dumps({"enabledPlugins": {"ponytail@ponytail": True}}))
    assert run(prompt("phro-lean off", "s1", cwd), config, cwd)[1].strip() == lean.OFF_TEXT + lean.GUARD_NOTE


def prune():
    config, cwd = fresh()
    folder = config / "phro-lean/off"
    folder.mkdir(parents=True)
    for name in ("old", "new", "notes.txt"):
        (folder / name).write_text("", encoding="utf-8")
    week_ago = (folder / "old").stat().st_mtime - 8 * 86400
    os.utime(folder / "old", (week_ago, week_ago))
    os.utime(folder / "notes.txt", (week_ago, week_ago))
    run(start("s9", cwd, "compact"), config, cwd)
    assert (folder / "old").exists(), "only startup prunes"
    run(start("s9", cwd, "startup"), config, cwd)
    assert not (folder / "old").exists() and (folder / "new").exists() and (folder / "notes.txt").exists()


def hooks_json():
    cmd = 'python -I -X utf8 "${CLAUDE_PLUGIN_ROOT}/scripts/lean.py" hook'
    hooks = json.loads((ROOT / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]
    hint = 'python -I -S -X utf8 "${CLAUDE_PLUGIN_ROOT}/scripts/read.py" hook'   # the document reader's fetch hint rides beside it
    graph = 'python -I -X utf8 "${CLAUDE_PLUGIN_ROOT}/scripts/graph.py" hook'   # the code graph rule, for agents with a shell
    assert hooks["SubagentStart"] == [{"hooks": [{"type": "command", "command": cmd, "timeout": 5},
                                                 {"type": "command", "command": hint, "timeout": 5},
                                                 {"type": "command", "command": graph, "timeout": 5}]}], hooks.get("SubagentStart")
    for event in ("SessionStart", "UserPromptSubmit"):
        assert any("hook.py" in h["command"] and "lean" in h["command"].split() for e in hooks[event] for h in e["hooks"]), event


def has_all(rel, strings):
    text = (ROOT / rel).read_text(encoding="utf-8")
    for s in strings:
        assert s in text, (rel, s)


def grill_rules():
    has_all("skills/grill/SKILL.md", ("one line of rationale", "grill-<topic>.md", "at most 5 questions",
                                      "When at most 2 decisions remain and both are cheap to reverse",
                                      "restate that decision's cost in one line", 'Word each question so "yes" accepts',
                                      "Finding facts is your job"))


def review_fixes():
    has_all("skills/lean/SKILL.md", ("Ask a question at most once",
                                     "never drop a finding to fit",
                                     "when you can write files and the brief allows it",
                                     "skills in use (TDD, brainstorming, plans, grill and the like)",
                                     "In a subagent, the brief counts as the user's words"))


def comment_rules():
    import lean
    text = SKILL.read_text(encoding="utf-8")
    for injected in (lean.main_text(), lean.sections(text, lean.SUB)):
        assert "Write no comments" in injected and "| when:" not in injected and "lean: <" not in injected, injected[:200]
    compass_skill = (ROOT / "skills/compass/SKILL.md").read_text(encoding="utf-8")
    assert "debt" not in compass_skill and "(hook: guard.py)" in compass_skill
    assert "5. A repeated mistake" in (ROOT / "skills/creator/references/place.md").read_text(encoding="utf-8")
    has_all("skills/creator/references/place.md", ("`${CLAUDE_PLUGIN_ROOT}/skills/creator/references/mistake.md`",))
    has_all("skills/creator/SKILL.md", ("`${CLAUDE_PLUGIN_ROOT}/skills/creator/references/build.md`",))


def design_reads_a_repository_as_repo_brief_does():
    has_all("skills/creator/references/place.md", ("as `${CLAUDE_PLUGIN_ROOT}/skills/creator/references/outside.md` says",))
    has_all("skills/creator/references/outside.md", ("## Read", "## Risk signals"))


def callers_from_the_graph():
    import lean
    text = SKILL.read_text(encoding="utf-8")
    for injected in (lean.main_text(), lean.sections(text, lean.SUB)):
        assert "read its callers (`impact`, else grep)" in injected and "Grep every caller" not in injected, injected[:200]


def evidence_rules():
    import lean
    text = SKILL.read_text(encoding="utf-8")
    main, sub, report = lean.main_text(), lean.sections(text, lean.SUB), lean.sections(text, ["Report"])
    for s in ("A guard, retry, fallback or swallowed error that makes the symptom go away is not a fix",
              "write the premise down and test it directly before a third",
              "move every caller and delete the old path in the same change",
              "stays only if a run shows it helped",
              "seen failing once on broken code before it counts",
              "checked on the real artifact before you build on it or report it"):
        assert s in main and s in sub, s
    for s in ("the check that shows done, the proof to return", "Deliver the whole of what the user asked",
              "the check that will show it done", "never loosen it to finish", "A choice that is cheap to undo is yours",
              "Never hand the user a check you could run", "ran it, read it (file:line) or inferred",
              "agreeing is not the default"):
        assert s in main and s not in sub, s
    for s in ("A check that could not run is inconclusive, not a pass", "gets one line, not a fix"):
        assert s in report and s in sub and s not in main, s
    assert "how to try it" not in text and "diagnostic question" not in text and "Quote only the log lines" not in text
    has_all("skills/grill/SKILL.md", ("A question that a quick run or prototype can settle is a fact too",
                                      "If `<root>/docs/core/` exists", "If `<root>/queue/` exists", "the tree file is the only record"))
    has_all("skills/creator/references/place.md", ("`echo-description`",))
    has_all("skills/creator/references/mistake.md", ("the rule was the symptom",))
    has_all("skills/creator/references/build.md", ("names what is wrong, where, and the next step", "stops the run before any side effect"))


def long_run_rules():
    import lean
    main, sub = lean.main_text(), lean.sections(SKILL.read_text(encoding="utf-8"), lean.SUB)
    for s in ("search the git log and the project's problem log for earlier attempts, and start where the last one failed",
              "a number that looks too good, is checked for what else it measured",
              "the rest of that work is taken as given, not redone",
              "units, each ending in a check run before the next starts",
              "a rerunnable script, proven first on one unit by hand",
              "what must outlive this context goes to a file, not the chat"):
        assert s in main and s in sub, s
    has_all("skills/creator/references/place.md", ("| Scheduled run or loop |", "`references/runs.md`"))
    has_all("skills/creator/references/runs.md", ("A duration is not a finish condition", "## Before turning it on",
                                                 "a minimum number of attempts", "`queue.py log`", "`queue.py pause`",
                                                 "never a looser check", "stops the run instead of passing it on"))
    has_all("skills/compass/SKILL.md", ("with no enforcer in parentheses", "--default \"keep the rule as written\"",
                                        "no open ticket in `queue/board.json` already proposes it", "the tickets opened"))


def resume_once():
    config, cwd = fresh()
    assert "## Build" in run(start("s1", cwd), config, cwd)[1]
    assert run(start("s1", cwd, "resume"), config, cwd)[1] == "", "a resume that holds the same text gets nothing"
    assert "## Build" in run(start("s2", cwd, "resume"), config, cwd)[1], "another session gets the rules"
    assert "## Build" in run(start("s1", cwd, "compact"), config, cwd)[1], "a compaction drops the rules, so they come back"
    assert "## Build" in run(start("s3", cwd, "resume"), config, cwd)[1]
    seen = config / "phro-project/seen/s3.lean"
    seen.write_text("stale", encoding="ascii")
    assert "## Build" in run(start("s3", cwd, "resume"), config, cwd)[1], "changed rules are sent again"
    old = seen.stat().st_mtime - 15 * 86400
    os.utime(seen, (old, old))
    run(start("s4", cwd), config, cwd)
    assert not seen.exists(), "startup prunes old records"


def read_only_subagent():
    config, cwd = fresh()
    for kind in ("Explore", "Plan", "claude-code-guide", "web-fetch"):
        event = dict(sub("s1", cwd), agent_type=kind)
        ctx = json.loads(run(event, config, cwd)[1])["hookSpecificOutput"]["additionalContext"]
        assert "## Report" in ctx and "## Build" not in ctx, (kind, ctx[:200])
    for kind in ("general-purpose", "my-plugin:writer"):
        event = dict(sub("s1", cwd), agent_type=kind)
        assert "## Build" in json.loads(run(event, config, cwd)[1])["hookSpecificOutput"]["additionalContext"], kind
    plugin = config.parent / "plugin"
    write(plugin / "agents/reader.md", "---\nname: reader\ntools: Read, Grep, Glob\n---\nReads.\n")
    write(plugin / "agents/editor.md", "---\nname: editor\ntools:\n  - Read\n  - Edit\n---\nEdits.\n")
    write(plugin / "agents/any.md", "---\nname: any\n---\nEvery tool.\n")
    write(config / "plugins/installed_plugins.json", json.dumps({"version": 2, "plugins": {"kit@market": [{"installPath": str(plugin)}]}}))
    write(cwd / ".claude/agents/scout.md", "---\nname: scout\ntools: [WebSearch, WebFetch]\n---\n")
    for kind, build in (("kit:reader", False), ("kit:editor", True), ("kit:any", True), ("scout", False), ("kit:missing", True)):
        ctx = json.loads(run(dict(sub("s1", cwd), agent_type=kind), config, cwd)[1])["hookSpecificOutput"]["additionalContext"]
        assert ("## Build" in ctx) == build and "## Report" in ctx, (kind, ctx[:120])


def stats():
    import lean
    base = Path(tempfile.mkdtemp())

    def session(name, header, replies):
        lines = []
        if header:
            lines.append(json.dumps({"type": "attachment", "attachment": {"type": "hook_additional_context", "content": [lean.HEADER + " rules"]}}))
        for text in replies:
            lines.append(json.dumps({"type": "user", "message": {"content": "q"}}))
            lines.append(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": text}, {"type": "tool_use", "name": "Read"}]}}))
        (base / f"{name}.jsonl").write_text("\n".join(lines) + "\n{broken\n", encoding="utf-8")

    big = "Done.\n\n" + "\n".join(f"- item {i}" for i in range(6))
    numbered = "\n".join(f"{i}. step" for i in range(1, 7))
    session("a", True, ["Done.", big])
    session("b", True, ["One?\n\nTwo? Three?"])
    session("c", False, [numbered, "A? B?", "plain"])
    session("d", False, [])
    old = base / "old.jsonl"
    old.write_text(json.dumps({"type": "assistant", "message": {"content": [{"type": "text", "text": "x"}]}}) + "\n", encoding="utf-8")
    t = old.stat().st_mtime - 30 * 86400
    os.utime(old, (t, t))
    rows = lean.stats(base, 7)
    assert rows == ["arm\tsessions\treplies\tbig_list\tmulti_question",
                    "lean\t2\t3\t33.3%\t33.3%",
                    "none\t1\t3\t33.3%\t33.3%"], rows
    assert lean.reply_flags("- a\n- b\n\n- c\n- d\n- e\n- f") == (False, False), "a blank line ends a group"
    res = subprocess.run([sys.executable, "-I", "-X", "utf8", str(SCRIPT), "stats", str(base), "--days", "60"],
                         capture_output=True, text=True, encoding="utf-8")
    assert res.returncode == 0 and res.stdout.splitlines()[2].startswith("none\t2\t4\t"), res.stdout + res.stderr


CHECKS = [session_start, subagent, subagent_no_id, guard, bad_settings, crlf, broken_stdin, fixed_rules,
          toggle, copy_toggle, mention_only, bad_id, guard_toggle, prune, hooks_json, grill_rules, review_fixes,
          comment_rules, design_reads_a_repository_as_repo_brief_does, callers_from_the_graph, evidence_rules, long_run_rules, resume_once, read_only_subagent, stats]


def main():
    for check in CHECKS:
        check()
    print("pass")


if __name__ == "__main__":
    main()

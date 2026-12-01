import datetime
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/tools.py"


def write(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(data if isinstance(data, str) else json.dumps(data), encoding="utf-8")


def skill(path, name, desc, user_only=False):
    extra = "disable-model-invocation: true\n" if user_only else ""
    write(path / name / "SKILL.md", f"---\nname: {name}\ndescription: {desc}\n{extra}---\n\nBody of {name}.\n")


def stamp(days_ago):
    return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days_ago)).isoformat().replace("+00:00", "Z")


def line(n, kind, days_ago=1, **extra):
    return json.dumps({"uuid": f"u{n}", "type": kind, "timestamp": stamp(days_ago), "sessionId": "s1", **extra})


def build():
    base = Path(tempfile.mkdtemp())
    config, project = base / "config", base / "work" / "app"
    project.mkdir(parents=True)
    old = stamp(60)
    researcher = base / "cache/alpha/1.0.0"
    write(researcher / ".claude-plugin/plugin.json", {"name": "alpha"})
    skill(researcher / "skills", "research", "Researches a topic across many sources into a report.")
    skill(researcher / "skills", "manual", "Runs only when typed.", user_only=True)
    write(researcher / "agents/finder.md", "---\nname: finder\ndescription: Finds pages.\n---\nFind.\n")
    write(researcher / "hooks/hooks.json", {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "echo hi"}]}]}})
    write(researcher / ".mcp.json", {"mcpServers": {"web": {"command": "node", "args": ["web.js"]}}})
    beta = base / "cache/beta/2.0.0"
    write(beta / ".claude-plugin/plugin.json", {"name": "beta"})
    skill(beta / "skills", "digest", "Digests weekly news.")
    off = base / "cache/gamma/1.0.0"
    write(off / ".claude-plugin/plugin.json", {"name": "gamma"})
    skill(off / "skills", "gone", "Should never be inventoried.")
    write(config / "plugins/installed_plugins.json", {"version": 2, "plugins": {
        "alpha@m": [{"scope": "user", "installPath": str(researcher), "version": "1.0.0", "installedAt": old}],
        "beta@m": [{"scope": "user", "installPath": str(beta), "version": "2.0.0", "installedAt": old}],
        "gamma@m": [{"scope": "user", "installPath": str(off), "version": "1.0.0", "installedAt": old}],
        "other@m": [{"scope": "local", "projectPath": str(base / "elsewhere"), "installPath": str(off), "installedAt": old}]}})
    write(config / "settings.json", {"enabledPlugins": {"alpha@m": True, "beta@m": True, "gamma@m": True}})
    write(project / ".claude/settings.local.json", {"enabledPlugins": {"gamma@m": False}, "skillOverrides": {"quiet": "off"}})
    skill(config / "skills", "trainer", "Trains models on remote GPUs.")
    skill(config / "skills", "quiet", "Hidden here by an override.")
    skill(project / ".claude/skills", "local-tool", "A project skill.")
    write(project / ".mcp.json", {"mcpServers": {"db": {"command": "node", "args": ["web.js"]}, "pending": {"url": "http://x"}}})
    write(config / ".claude.json", {"mcpServers": {"globalsrv": {"url": "http://g"}},
                                    "projects": {str(project).replace("\\", "/"): {"enabledMcpjsonServers": ["db"]}},
                                    "skillUsage": {"trainer": {"usageCount": 2, "lastUsedAt": 0},
                                                   "beta:digest": {"usageCount": 1, "lastUsedAt": int(datetime.datetime.now().timestamp() * 1000)}},
                                    "pluginUsage": {"beta@m": {"usageCount": 3, "lastUsedAt": int(datetime.datetime.now().timestamp() * 1000)}}})
    folder = config / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(project.resolve()))
    listing = "\n".join(["- alpha:research: Researches a topic across many sources into a report.", "- beta:digest",
                         "- trainer: Trains models on remote GPUs.", "- local-tool: A project skill.", "- gamma:gone"])
    names = ["alpha:research", "beta:digest", "trainer", "local-tool", "gamma:gone"]
    rows = [
        line(1, "attachment", attachment={"type": "skill_listing", "isInitial": True, "content": listing, "names": names}),
        line(2, "attachment", attachment={"type": "hook_success", "hookEvent": "SessionStart", "hookName": "SessionStart:startup", "content": "x" * 1500}),
        line(3, "attachment", attachment={"type": "deferred_tools_delta", "addedNames": ["mcp__plugin_alpha_web__get", "mcp__plugin_alpha_web__put"]}),
        line(4, "user", message={"content": "<command-name>/alpha:research</command-name>"}),
        line(5, "assistant", message={"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "alpha:research"}}]}),
        line(6, "assistant", message={"content": [{"type": "tool_use", "name": "mcp__plugin_alpha_web__get", "input": {}}]}),
        line(7, "assistant", message={"content": [{"type": "tool_use", "name": "Read", "input": {"file_path": str(config / "skills/trainer/SKILL.md")}}]}),
        line(8, "assistant", 90, message={"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "local-tool"}}]}),
        line(5, "assistant", message={"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "alpha:research"}}]}),
    ]
    write(folder / "s1.jsonl", "\n".join(rows) + "\n")
    worktree = config / "projects" / (folder.name + "--claude-worktrees-x")
    write(worktree / "s2.jsonl", line(9, "assistant", message={"content": [{"type": "tool_use", "name": "Agent", "input": {"subagent_type": "alpha:finder"}}]}) + "\n")
    sibling = config / "projects" / (folder.name + "-two")
    write(sibling / "s3.jsonl", line(10, "assistant", message={"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": "beta:digest"}}]}) + "\n")
    return base, config, project


def run(config, project, out):
    res = subprocess.run([sys.executable, "-I", "-X", "utf8", str(SCRIPT), str(project), "--config", str(config), "--out", str(out)],
                         capture_output=True, text=True, encoding="utf-8")
    assert res.returncode == 0, res.stderr
    return res.stdout, json.loads(out.read_text(encoding="utf-8"))


def test_inventory():
    base, config, project = build()
    stdout, report = run(config, project, base / "out.json")
    items = {(i["kind"], i["name"]): i for i in report["items"]}
    assert ("skill", "gamma:gone") not in items, "a plugin turned off in local settings is not inventoried"
    assert any(p["key"] == "gamma@m" and not p["on"] and p["enabled_at"] == "local" for p in report["plugins"])
    assert not any(p["key"] == "other@m" for p in report["plugins"]), "a local install for another project is not this project's"
    assert items[("skill", "alpha:manual")]["invocable"] == "user"
    assert items[("skill", "quiet")]["invocable"] == "off", "skillOverrides turns a user skill off"
    research = items[("skill", "alpha:research")]
    assert research["uses"] == 2 and research["status"] == "used", "typed once, called once; the repeated uuid counts once"
    assert research["listing_chars"] > 40
    trainer = items[("skill", "trainer")]
    assert trainer["uses"] == 0 and trainer["weak_uses"] == 1 and trainer["status"] == "weak-only"
    assert items[("skill", "local-tool")]["uses"] == 0, "a call older than the window does not count"
    assert items[("agent", "alpha:finder")]["uses"] == 1, "worktree sessions count as this project"
    assert items[("skill", "beta:digest")]["uses"] == 0, "a sibling project whose name only starts the same is not read"
    assert items[("skill", "beta:digest")]["status"] == "used-global", "skillUsage shows use within the window"
    web = items[("mcp", "plugin_alpha_web")]
    assert web["uses"] == 1 and web["deferred_tools"] == 2
    mcp = {i["name"]: i for i in report["items"] if i["kind"] == "mcp"}
    assert mcp["db"]["state"] == "on" and mcp["pending"]["state"] == "pending" and mcp["globalsrv"]["source"] == "user"
    kinds = {(f["kind"], f["item"]) for f in report["findings"]}
    assert ("name-only", "beta:digest") in kinds, "listed without its description means the budget is full"
    assert ("listed-but-off", "gamma@m") in kinds
    assert ("hook-injection", "SessionStart:startup") in kinds
    assert any(k == "mcp-endpoint-dup" for k, _ in kinds), "db and plugin web share one command"
    assert {j["name"] for j in report["judge"]} >= {"alpha:research", "beta:digest", "trainer", "alpha:finder"}
    assert "alpha:manual" not in {j["name"] for j in report["judge"]}, "a skill the model cannot call competes with nothing"
    assert stdout.splitlines()[0].startswith("tools\t") and "inventory\t" in stdout


def test_no_transcripts():
    base, config, project = build()
    for f in (config / "projects").rglob("*.jsonl"):
        f.unlink()
    stdout, report = run(config, project, base / "out.json")
    assert report["measured"] is None and "measured\tnone" in stdout


def test_missing_root():
    res = subprocess.run([sys.executable, "-I", "-X", "utf8", str(SCRIPT), str(Path(tempfile.mkdtemp()) / "nope")],
                         capture_output=True, text=True, encoding="utf-8")
    assert res.returncode != 0 and "FAILED" in res.stderr

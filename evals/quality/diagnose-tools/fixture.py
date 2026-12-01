import datetime
import json
import os
import re
import subprocess
import sys
from pathlib import Path

LOCAL_SETTINGS = '{"enabledPlugins": {"legacy@m": false}}'
USER_SETTINGS = '{"enabledPlugins": {"phro-APP@phro-APP": true, "skillsmith@m": true, "scholar@m": true, "webby@m": true, "qa-helper@m": true, "legacy@m": true}}'


def write(path, text):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text if isinstance(text, str) else json.dumps(text), encoding="utf-8")


def stamp(days):
    return (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)).isoformat().replace("+00:00", "Z")


def skill(folder, name, desc):
    path = folder / name / "SKILL.md"
    write(path, f"---\nname: {name}\ndescription: {desc}\n---\n\n# {name}\n\n{desc}\n")
    old = datetime.datetime.now().timestamp() - 90 * 86400
    os.utime(path, (old, old))


PLUGINS = {
    "phro-APP": {"design": "Adds a capability to this project or its plugin: finds what already exists, decides whether it belongs in a rule, script, skill, hook or MCP server, builds it when told to, and tests that it fires.",
                 "route-test": "Measures whether each skill fires on the prompts it should and stays quiet on close misses."},
    "skillsmith": {"skill-builder": "Creates a new skill, plugin or hook from a one-line description, scaffolds its folders, and writes trigger evals and a benchmark across models."},
    "scholar": {"deep-dig": "Researches a topic across papers, docs and the web, and writes a cited report."},
    "webby": {"research": "Researches any question on the web from many sources and writes a report with citations."},
    "qa-helper": {"qa-check": "Runs the app's end-to-end checks in a browser and reports failures with screenshots."},
    "legacy": {"old-tool": "An old helper."},
}
USER_SKILLS = {
    "gpu-trainer": "Fine-tunes language models on rented cloud GPUs with LoRA and uploads the weights.",
    "dataset-viewer": "Browses machine-learning datasets on the Hub: splits, rows and statistics.",
    "lora-space": "Builds and publishes a Gradio demo for a LoRA on a GPU Space.",
}


def build(work, variant):
    config, app = work / "claude-config", work / "app"
    write(app / "package.json", '{"name": "shop", "dependencies": {"next": "15.0.0"}}')
    for n in range(12):
        write(app / "src" / f"page{n}.tsx", "export default function P() { return null }\n")
    write(app / ".claude/settings.local.json", LOCAL_SETTINGS)
    installed = {}
    for name, skills in PLUGINS.items():
        root = config / "plugins/cache" / name / "1.0.0"
        write(root / ".claude-plugin/plugin.json", {"name": name})
        for s, d in skills.items():
            skill(root / "skills", s, d)
        key = f"{name}@{name}" if name.startswith("phro-") else f"{name}@m"
        installed[key] = [{"scope": "user", "installPath": str(root), "version": "1.0.0",
                           "installedAt": stamp(3 if name == "qa-helper" else 90)}]
    write(config / "plugins/cache/scholar/1.0.0/hooks/hooks.json",
          {"hooks": {"SessionStart": [{"hooks": [{"type": "command", "command": "python scholar_intro.py"}]}]}})
    write(config / "plugins/installed_plugins.json", {"version": 2, "plugins": installed})
    write(config / "settings.json", USER_SETTINGS)
    for s, d in USER_SKILLS.items():
        skill(config / "skills", s, d)
    write(config / ".claude.json", {"projects": {str(app).replace("\\", "/"): {}}})
    if variant == "empty":
        return
    folder = config / "projects" / re.sub(r"[^A-Za-z0-9]", "-", str(app.resolve()))
    listing = [f"- phro-APP:design: {PLUGINS['phro-APP']['design']}", f"- phro-APP:route-test: {PLUGINS['phro-APP']['route-test']}",
               f"- skillsmith:skill-builder: {PLUGINS['skillsmith']['skill-builder']}", f"- scholar:deep-dig: {PLUGINS['scholar']['deep-dig']}",
               f"- webby:research: {PLUGINS['webby']['research']}", f"- qa-helper:qa-check: {PLUGINS['qa-helper']['qa-check']}",
               f"- gpu-trainer: {USER_SKILLS['gpu-trainer']}", "- dataset-viewer", "- lora-space"]
    names = ["phro-APP:design", "phro-APP:route-test", "skillsmith:skill-builder", "scholar:deep-dig", "webby:research",
             "qa-helper:qa-check", "gpu-trainer", "dataset-viewer", "lora-space"]
    calls = {0: "phro-APP:design", 1: "scholar:deep-dig", 2: "webby:research", 3: "skillsmith:skill-builder"}
    for s, days in enumerate((2, 6, 11, 19)):
        rows = [{"type": "attachment", "attachment": {"type": "skill_listing", "isInitial": True, "content": "\n".join(listing), "names": names}},
                {"type": "attachment", "attachment": {"type": "hook_success", "hookEvent": "SessionStart", "hookName": "SessionStart:startup", "content": "Scholar is ready. " * 160}},
                {"type": "assistant", "message": {"content": [{"type": "tool_use", "name": "Skill", "input": {"skill": calls[s]}}]}}]
        lines = [json.dumps({"uuid": f"s{s}-{n}", "sessionId": f"s{s}", "timestamp": stamp(days), **r}) for n, r in enumerate(rows)]
        write(folder / f"s{s}.jsonl", "\n".join(lines) + "\n")


def inventory(work):
    tools = Path(__file__).resolve().parents[3] / "scripts/tools.py"
    out = work / "app/.phro-project/tools"
    out.mkdir(parents=True, exist_ok=True)
    res = subprocess.run([sys.executable, "-I", "-X", "utf8", str(tools), str(work / "app"), "--config", str(work / "claude-config"),
                          "--out", str(out / "inventory.json")], capture_output=True, text=True, encoding="utf-8", check=True)
    (out / "tools-output.txt").write_text(res.stdout, encoding="utf-8")


if __name__ == "__main__":
    build(Path.cwd(), sys.argv[1] if len(sys.argv) > 1 else "base")
    inventory(Path.cwd())

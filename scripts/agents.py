"""The tools a subagent type may call, read from its definition, so a SubagentStart hook injects only what it can use.
Standard library only.

tools_of(kind, cwd) is a set of tool names, or None when the agent has every tool or its definition is not found.
"""
import json
import os
import re
from pathlib import Path

BUILT_IN = {"Explore": {"Bash", "Read", "Grep", "Glob", "WebFetch", "WebSearch"},
            "Plan": {"Bash", "Read", "Grep", "Glob", "WebFetch", "WebSearch"},
            "claude-code-guide": {"Read", "Grep", "Glob", "WebFetch", "WebSearch"},
            "web-fetch": {"WebFetch"}}
WRITERS = {"Edit", "Write", "MultiEdit", "NotebookEdit"}
SHELLS = {"Bash", "PowerShell"}


def config_dir():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


def definition(kind, cwd):
    if ":" in kind:
        plugin, name = kind.split(":", 1)
        try:
            installed = json.loads((config_dir() / "plugins/installed_plugins.json").read_text(encoding="utf-8"))["plugins"]
        except (OSError, ValueError, KeyError, TypeError):
            return None
        for key, rows in installed.items():
            if key.split("@", 1)[0] == plugin:
                for row in rows if isinstance(rows, list) else []:
                    path = Path(str(row.get("installPath", ""))) / "agents" / f"{name}.md"
                    if path.is_file():
                        return path
        return None
    for base in (Path(cwd or ".") / ".claude/agents", config_dir() / "agents"):
        if (base / f"{kind}.md").is_file():
            return base / f"{kind}.md"
    return None


def tools_of(kind, cwd):
    if not kind:
        return None
    if kind in BUILT_IN:
        return BUILT_IN[kind]
    path = definition(kind, cwd)
    if path is None:
        return None
    try:
        head = re.match(r"\A---\n(.*?)\n---", path.read_text(encoding="utf-8").replace("\r\n", "\n"), re.S)
    except OSError:
        return None
    m = head and re.search(r"(?m)^tools:[ \t]*(.*)\n?((?:[ \t]+-[^\n]*\n?)*)", head.group(1))
    if not m:
        return None
    named = m.group(1).strip().strip("[]") or ",".join(re.findall(r"-\s*([^\n]+)", m.group(2)))
    tools = {re.sub(r"\(.*", "", t).strip().strip("\"'") for t in named.split(",")} - {""}
    return tools or None


def read_only(kind, cwd):
    tools = tools_of(kind, cwd)
    return tools is not None and not tools & WRITERS


def has_shell(kind, cwd):
    tools = tools_of(kind, cwd)
    return tools is None or bool(tools & SHELLS)

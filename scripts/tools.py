"""Inventory every AI tool one project loads: what is on, what each costs every session, and what was used. Standard library only.

  tools.py <project root> [--days 30] [--budget-mb 2000] [--config DIR] [--out FILE]

Reads, and writes nothing but --out (default <root>/.phro-project/tools/<date>.json): the user, project and local settings,
installed_plugins.json, each plugin's skills, agents, commands, hooks and MCP servers, user, synced and project skills and
agents, the MCP servers of .claude.json and the project's .mcp.json, CLAUDE.md files, and this project's transcripts,
worktree sessions included. The config folder is CLAUDE_CONFIG_DIR when set, else ~/.claude.

Measured costs come from what the last sessions actually received (their listing attachments); tokens are UTF-8 bytes / 4,
an estimate. Transcripts are read newest first up to --budget-mb; covered_from says how far back that reached. Use is counted by record time: strong = a Skill or Agent call, a typed command, an MCP call; weak = a Read
of a SKILL.md. Status: used, weak-only, used-global (none in the covered transcripts, but .claude.json skillUsage or pluginUsage shows use in
the window), unused (no use here or anywhere in the window, or none here over at least 14 covered days), hold (installed under
14 days ago, or too little covered to tell). Printed lines: tools, measured, plugin, skill, agent, mcp, hook, instructions, finding, profile, inventory.
"""
import argparse
import collections
import datetime
import functools
import json
import os
import re
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from project import LISTING_LIMIT, frontmatter, tokens

GRACE_DAYS = 14
MIN_SESSIONS = 3
MEASURED_SESSIONS = 10
HOOK_INJECTION = 1000
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".venv", "venv", ".phro-project", "dist", "build", ".next", "target"}
MANIFESTS = ("package.json", "pyproject.toml", "requirements.txt", "Cargo.toml", "go.mod", "pom.xml", "build.gradle",
             "Gemfile", "composer.json", "pubspec.yaml", "Package.swift", "CMakeLists.txt", "Dockerfile")


CONFIG = Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude")


@functools.lru_cache(maxsize=1)
def claude_json():
    return load(CONFIG / ".claude.json" if norm(CONFIG) != norm(Path.home() / ".claude") else Path.home() / ".claude.json")


def load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return {}


def norm(path):
    return os.path.normcase(os.path.normpath(str(path))).replace("\\", "/").rstrip("/")


def encode(path):
    return re.sub(r"[^A-Za-z0-9]", "-", str(path))


def when(ts):
    try:
        return datetime.datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None


def skill_files(folder):
    return sorted(p for p in Path(folder).rglob("SKILL.md") if not SKIP_DIRS & set(p.parts)) if Path(folder).is_dir() else []


def read_skill(path, name, source, plugin=None):
    fields, body = frontmatter(path.read_text(encoding="utf-8", errors="replace"))
    desc = " ".join(filter(None, [fields.get("description"), fields.get("when_to_use")]))
    invocable = "user" if fields.get("disable-model-invocation") == "true" else "model"
    if fields.get("user-invocable") == "false" and invocable == "user":
        invocable = "off"
    return {"kind": "skill", "name": name, "source": source, "plugin": plugin, "path": str(path), "invocable": invocable,
            "description": desc, "desc_chars": len(desc), "body_tokens": tokens(body)}


def read_agent(path, name, source, plugin=None):
    fields, body = frontmatter(path.read_text(encoding="utf-8", errors="replace"))
    return {"kind": "agent", "name": name, "source": source, "plugin": plugin, "path": str(path),
            "description": fields.get("description", ""), "body_tokens": tokens(body)}


def endpoint(entry):
    if not isinstance(entry, dict):
        return ""
    if entry.get("url"):
        return entry["url"]
    return " ".join([str(entry.get("command", ""))] + [str(a) for a in entry.get("args", [])]).strip()


def hook_items(hooks, source, plugin=None):
    out = []
    for event, groups in (hooks or {}).items():
        for group in groups if isinstance(groups, list) else []:
            for h in group.get("hooks", []) if isinstance(group, dict) else []:
                out.append({"kind": "hook", "name": f"{event}:{group.get('matcher', '') or '*'}", "event": event,
                            "source": source, "plugin": plugin, "command": h.get("command") or h.get("prompt") or h.get("type", "")})
    return out


def settings_layers(root, config):
    return [("user", load(config / "settings.json")), ("project", load(root / ".claude/settings.json")),
            ("local", load(root / ".claude/settings.local.json"))]


def plugins(root, config, layers):
    enabled, scope_of = {}, {}
    for scope, data in layers:
        for key, value in (data.get("enabledPlugins") or {}).items():
            enabled[key], scope_of[key] = value is True, scope
    installed = load(config / "plugins/installed_plugins.json").get("plugins", {})
    out, items = [], []
    for key, entries in sorted(installed.items()):
        mine = [e for e in entries if e.get("scope") == "user" or norm(e.get("projectPath", "")) == norm(root)]
        if not mine:
            continue
        entry = mine[-1]
        home = Path(entry.get("installPath", ""))
        manifest = load(home / ".claude-plugin/plugin.json")
        name = manifest.get("name") or key.split("@")[0]
        on = enabled.get(key, False)
        row = {"key": key, "name": name, "install_scope": entry.get("scope"), "enabled_at": scope_of.get(key),
               "on": on, "version": entry.get("version"), "installed": entry.get("installedAt"), "path": str(home)}
        out.append(row)
        if not on:
            continue
        for path in skill_files(home / "skills"):
            items.append(read_skill(path, f"{name}:{path.parent.name}", "plugin", key))
        for path in sorted((home / "commands").rglob("*.md")) if (home / "commands").is_dir() else []:
            items.append({"kind": "command", "name": f"{name}:{path.stem}", "source": "plugin", "plugin": key, "path": str(path)})
        for path in sorted((home / "agents").glob("*.md")) if (home / "agents").is_dir() else []:
            items.append(read_agent(path, f"{name}:{path.stem}", "plugin", key))
        hooks = load(home / "hooks/hooks.json").get("hooks") or (manifest.get("hooks") if isinstance(manifest.get("hooks"), dict) else {})
        items += hook_items(hooks, "plugin", key)
        servers = manifest.get("mcpServers") if isinstance(manifest.get("mcpServers"), dict) else {}
        loaded = load(home / ".mcp.json")
        servers = {**servers, **(loaded.get("mcpServers", loaded) if isinstance(loaded, dict) else {})}
        for server, spec in servers.items():
            items.append({"kind": "mcp", "name": f"plugin_{name}_{server}", "label": f"plugin:{name}:{server}", "server": server,
                          "source": "plugin", "plugin": key, "endpoint": endpoint(spec), "state": "on"})
    return out, items


def local_items(root, config, layers):
    items = []
    for path in skill_files(config / "skills"):
        if "synced" in path.relative_to(config / "skills").parts:
            items.append(read_skill(path, path.parent.name, "synced"))
        else:
            items.append(read_skill(path, path.parent.name, "user"))
    for path in skill_files(root / ".claude/skills"):
        items.append(read_skill(path, path.parent.name, "project"))
    for folder, source in ((config / "agents", "user"), (root / ".claude/agents", "project")):
        for path in sorted(folder.glob("*.md")) if folder.is_dir() else []:
            items.append(read_agent(path, path.stem, source))
    overrides = {}
    for scope, data in layers:
        items += hook_items(data.get("hooks"), scope)
        overrides.update(data.get("skillOverrides") or {})
    for item in items:
        state = overrides.get(item["name"]) if item["kind"] == "skill" and item["source"] in ("user", "project") else None
        if state == "off":
            item["invocable"] = "off"
        elif state == "user-invocable-only":
            item["invocable"] = "user"
        if state:
            item["override"] = state
    cj = claude_json()
    project_entry = next((v for k, v in (cj.get("projects") or {}).items() if norm(k) == norm(root)), {})
    merged = {k: v for _, data in layers for k, v in data.items() if k in ("enabledMcpjsonServers", "disabledMcpjsonServers", "enableAllProjectMcpServers")}
    approved = set(project_entry.get("enabledMcpjsonServers") or []) | set(merged.get("enabledMcpjsonServers") or [])
    rejected = set(project_entry.get("disabledMcpjsonServers") or []) | set(merged.get("disabledMcpjsonServers") or [])
    for server, spec in (cj.get("mcpServers") or {}).items():
        items.append({"kind": "mcp", "name": server, "server": server, "source": "user", "endpoint": endpoint(spec), "state": "on"})
    for server, spec in (project_entry.get("mcpServers") or {}).items():
        items.append({"kind": "mcp", "name": server, "server": server, "source": "local", "endpoint": endpoint(spec), "state": "on"})
    mcp_json = load(root / ".mcp.json")
    for server, spec in (mcp_json.get("mcpServers") or {}).items():
        state = "rejected" if server in rejected else "on" if server in approved or merged.get("enableAllProjectMcpServers") else "pending"
        items.append({"kind": "mcp", "name": server, "server": server, "source": "project", "endpoint": endpoint(spec), "state": state})
    for path in [config / "CLAUDE.md", root / "CLAUDE.md", root / ".claude/CLAUDE.md", root / "CLAUDE.local.md",
                 *sorted((root / ".claude/rules").glob("*.md"))]:
        if path.is_file():
            items.append({"kind": "instructions", "name": str(path), "source": "file", "chars": len(path.read_text(encoding="utf-8", errors="replace"))})
    return items


def transcript_dirs(root, config):
    base, prefix = config / "projects", encode(Path(root).resolve())
    if not base.is_dir():
        return []
    return sorted(d for d in base.iterdir() if d.is_dir() and (d.name == prefix or d.name.startswith(prefix + "--claude-worktrees-")))


def listing_entries(attachment):
    names = sorted(attachment.get("names") or [], key=len, reverse=True)
    out, current = {}, None
    for line in attachment.get("content", "").split("\n"):
        if line.startswith("- "):
            body = line[2:]
            current = next((n for n in names if body == n or body.startswith(n + ":") or body.startswith(n + " (")), body.split(":")[0])
            out[current] = {"chars": len(line) + 1, "name_only": body == current}
        elif current and line.strip():
            out[current]["chars"] += len(line) + 1
    return out


STATE_KINDS = ("skill_listing", "agent_listing_delta", "mcp_instructions_delta", "deferred_tools_delta", "instructions",
               "hook_success", "hook_additional_context")
STATE_MARKS = [k.encode() for k in STATE_KINDS]


def session_state(path, found):
    listing, agents, mcp, deferred, hooks, instructions = {}, {}, {}, set(), {}, {}
    seen_listing = False
    for a in found:
        t = a["type"]
        if t == "skill_listing":
            if a.get("isInitial"):
                listing = {}
            listing.update(listing_entries(a))
            seen_listing = True
        elif t == "agent_listing_delta":
            if a.get("isInitial"):
                agents = {}
            agents.update(zip(a.get("addedTypes") or [], map(len, a.get("addedLines") or [])))
            for n in a.get("removedTypes") or []:
                agents.pop(n, None)
        elif t == "mcp_instructions_delta":
            mcp.update(zip(a.get("addedNames") or [], map(len, a.get("addedBlocks") or [])))
            for n in a.get("removedNames") or []:
                mcp.pop(n, None)
        elif t == "deferred_tools_delta":
            deferred |= set(a.get("addedNames") or [])
            deferred -= set(a.get("removedNames") or [])
        elif t == "instructions":
            instructions = {f.get("path", ""): len(f.get("content", "")) for f in a.get("files") or []}
        elif a.get("hookEvent", "SessionStart") == "SessionStart":
            hooks[a.get("hookName", "SessionStart")] = len(a.get("content") or "")
    if not seen_listing:
        return None
    return {"file": str(path), "listing": listing, "agents": agents, "mcp": mcp, "deferred": sorted(deferred),
            "hooks": hooks, "instructions": instructions}


def summarize(sessions):
    if not sessions:
        return None
    totals = {
        "listing_chars": [sum(e["chars"] for e in s["listing"].values()) for s in sessions],
        "agents_chars": [sum(s["agents"].values()) for s in sessions],
        "mcp_instructions_chars": [sum(s["mcp"].values()) for s in sessions],
        "deferred_tools": [len(s["deferred"]) for s in sessions],
        "session_start_chars": [sum(s["hooks"].values()) for s in sessions],
        "instructions_chars": [sum(s["instructions"].values()) for s in sessions],
    }
    latest = sessions[0]
    return {"sessions": len(sessions), "latest": latest["file"], "median": {k: statistics.median(v) for k, v in totals.items()},
            **{k: latest[k] for k in ("listing", "agents", "mcp", "deferred", "hooks", "instructions")}}


def hits_of(d, skill_paths):
    hits = []
    content = (d.get("message") or {}).get("content")
    if d.get("type") == "user":
        text = content if isinstance(content, str) else " ".join(b.get("text", "") for b in content or [] if isinstance(b, dict))
        hits += [("skill", n, True) for n in re.findall(r"<command-name>/?([^<\s]+)</command-name>", text[:3000])]
    elif d.get("type") == "assistant" and isinstance(content, list):
        for b in content:
            if not isinstance(b, dict) or b.get("type") != "tool_use":
                continue
            name, args = b.get("name", ""), b.get("input") or {}
            if name == "Skill":
                hits.append(("skill", str(args.get("skill", "")), True))
            elif name in ("Agent", "Task"):
                hits.append(("agent", str(args.get("subagent_type") or "general-purpose"), True))
            elif name.startswith("mcp__"):
                hits.append(("mcp", name.split("__")[1], True))
            elif name == "Read" and str(args.get("file_path", "")).endswith("SKILL.md"):
                owner = skill_paths.get(norm(args["file_path"]))
                if owner:
                    hits.append(("skill", owner, False))
    return hits


def scan(dirs, since, skill_paths, budget):
    strong, weak, first, last = collections.Counter(), collections.Counter(), {}, {}
    seen, sessions, read, states = set(), 0, 0, []
    files = sorted(((p.stat().st_mtime, p) for d in dirs for p in d.rglob("*.jsonl")), reverse=True)
    recent = [(t, p) for t, p in files if t >= since.timestamp()]
    covered = since
    for n, (mtime, path) in enumerate(recent):
        if read >= budget:
            covered = datetime.datetime.fromtimestamp(recent[n - 1][0], datetime.timezone.utc)
            break
        read += path.stat().st_size
        main = path.parent.name != "subagents"
        sessions += main
        want_state = main and len(states) < MEASURED_SESSIONS
        found = []
        try:
            with open(path, "rb") as f:
                for line in f:
                    if b'"tool_use"' in line or b"<command-name>" in line:
                        try:
                            d = json.loads(line)
                        except ValueError:
                            continue
                        uid = d.get("uuid")
                        if uid in seen:
                            continue
                        seen.add(uid)
                        at = when(d.get("timestamp"))
                        if not at or at < since:
                            continue
                        for kind, name, is_strong in hits_of(d, skill_paths):
                            key, stamp = (kind, name), at.isoformat()
                            (strong if is_strong else weak)[key] += 1
                            first[key] = min(first.get(key, stamp), stamp)
                            last[key] = max(last.get(key, stamp), stamp)
                    elif want_state and b'"attachment"' in line and any(m in line for m in STATE_MARKS):
                        try:
                            a = json.loads(line).get("attachment") or {}
                        except ValueError:
                            continue
                        if a.get("type") in STATE_KINDS:
                            found.append(a)
        except OSError:
            continue
        state = session_state(path, found) if want_state else None
        if state:
            states.append(state)
    if not states:
        for _, path in files[:MEASURED_SESSIONS * 3]:
            if states:
                break
            if path.parent.name == "subagents":
                continue
            found = []
            with open(path, "rb") as f:
                for line in f:
                    if b'"attachment"' in line and any(m in line for m in STATE_MARKS):
                        try:
                            a = json.loads(line).get("attachment") or {}
                        except ValueError:
                            continue
                        if a.get("type") in STATE_KINDS:
                            found.append(a)
            state = session_state(path, found)
            if state:
                states.append(state)
    used = {"strong": strong, "weak": weak, "first": first, "last": last, "sessions": sessions,
            "covered_from": covered.isoformat(), "read_mb": read // 2**20, "files": len(recent)}
    return summarize(states), used


def resolve_name(item, used):
    names = {item["name"]}
    if item["kind"] == "skill" and item["source"] == "plugin":
        names.add(item["name"].split(":", 1)[1])
    elif item["kind"] == "skill" and item["source"] == "synced":
        names |= {k[1] for k in (*used["strong"], *used["weak"]) if k[0] == "skill" and k[1].endswith(":" + item["name"])}
    return names


def global_use(item):
    cj = claude_json()
    if item["kind"] == "skill":
        entry = (cj.get("skillUsage") or {}).get(item["name"]) or next(
            (v for k, v in (cj.get("skillUsage") or {}).items() if item["source"] == "synced" and k.endswith(":" + item["name"])), None)
    elif item.get("plugin"):
        entry = (cj.get("pluginUsage") or {}).get(item["plugin"])
    else:
        entry = None
    if not entry or not entry.get("usageCount"):
        return None
    return datetime.datetime.fromtimestamp(entry["lastUsedAt"] / 1000, datetime.timezone.utc)


def attach_use(item, used, now, since):
    kind = item["kind"]
    if kind not in ("skill", "agent", "mcp"):
        return
    names = resolve_name(item, used)
    keys = [(kind, n) for n in names]
    item["uses"] = sum(used["strong"][k] for k in keys)
    item["weak_uses"] = sum(used["weak"][k] for k in keys)
    stamps = [used["last"][k] for k in keys if k in used["last"]]
    item["last_used"] = max(stamps) if stamps else None
    anywhere = global_use(item)
    item["last_used_anywhere"] = anywhere.isoformat() if anywhere else None
    installed = when(item.get("installed") or "")
    young = installed is not None and (now - installed).days < GRACE_DAYS
    covered = (now - when(used["covered_from"])).days >= GRACE_DAYS and used["sessions"] >= MIN_SESSIONS
    if item["uses"]:
        item["status"] = "used"
    elif item["weak_uses"]:
        item["status"] = "weak-only"
    elif young:
        item["status"] = "hold"
    elif anywhere and anywhere >= since:
        item["status"] = "used-global"
    elif covered or (kind == "skill" or item.get("plugin")):
        item["status"] = "unused"
    else:
        item["status"] = "hold"


def profile(root):
    exts, manifests, seen = collections.Counter(), [], 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in SKIP_DIRS and not d.startswith(".")]
        for f in filenames:
            seen += 1
            if f in MANIFESTS and os.path.relpath(dirpath, root).count(os.sep) < 2:
                manifests.append(os.path.relpath(os.path.join(dirpath, f), root).replace("\\", "/"))
            ext = os.path.splitext(f)[1].lower()
            if ext:
                exts[ext] += 1
        if seen > 20000:
            break
    return {"extensions": exts.most_common(10), "manifests": sorted(manifests)[:20]}


def findings(items, measured, plugin_rows):
    out = []
    listing = (measured or {}).get("listing", {})
    skills = [i for i in items if i["kind"] == "skill"]
    for i in skills:
        entry = listing.get(i["name"]) or next((v for k, v in listing.items() if i["source"] == "synced" and k.endswith(":" + i["name"])), None)
        if entry and entry["name_only"] and i["desc_chars"]:
            out.append(("name-only", i["name"], f"listed without its {i['desc_chars']}-char description: the listing budget is full"))
        if i["desc_chars"] > LISTING_LIMIT and i["invocable"] == "model":
            out.append(("long-description", i["name"], f"{i['desc_chars']} chars, cut at {LISTING_LIMIT}"))
    known = {i["name"] for i in skills}
    off = {p["name"]: p["key"] for p in plugin_rows if not p["on"]}
    stray = collections.Counter(n.split(":")[0] for n in listing if n not in known and n.split(":")[0] in off)
    for name, count in stray.items():
        out.append(("listed-but-off", off[name], f"{count} of its skills were in the last session's listing though its settings say off here"))
    by_name = collections.defaultdict(list)
    for i in skills:
        if i["source"] in ("user", "project", "synced"):
            by_name[i["name"]].append(i["source"])
    for name, sources in by_name.items():
        if len(sources) > 1:
            out.append(("shadowed", name, "same skill name in " + ", ".join(sources)))
    by_end = collections.defaultdict(list)
    for i in items:
        if i["kind"] == "mcp" and i.get("endpoint") and i.get("state") == "on":
            by_end[i["endpoint"]].append(i["name"])
    for end, names in by_end.items():
        if len(names) > 1:
            out.append(("mcp-endpoint-dup", " + ".join(names), f"one endpoint under {len(names)} names: {end[:80]}"))
    for name, chars in ((measured or {}).get("hooks") or {}).items():
        if chars > HOOK_INJECTION:
            out.append(("hook-injection", name, f"{chars} chars added at session start and after every compaction"))
    return out


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("root", type=Path)
    parser.add_argument("--days", type=int, default=30)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--config", type=Path, help="the Claude Code config folder, when not CLAUDE_CONFIG_DIR or ~/.claude")
    parser.add_argument("--budget-mb", type=int, default=2000, help="transcript bytes to read, newest first")
    a = parser.parse_args()
    root = a.root.resolve()
    if not root.is_dir():
        sys.exit(f"FAILED\tno folder at {root}: pass the project root")
    global CONFIG
    CONFIG = (a.config or CONFIG).resolve()
    config = CONFIG
    now = datetime.datetime.now(datetime.timezone.utc)
    since = now - datetime.timedelta(days=a.days)
    layers = settings_layers(root, config)
    plugin_rows, items = plugins(root, config, layers)
    items += local_items(root, config, layers)
    installed = {p["key"]: p["installed"] for p in plugin_rows}
    for i in items:
        if i.get("plugin"):
            i["installed"] = installed.get(i["plugin"])
        elif i["kind"] == "skill":
            i["installed"] = datetime.datetime.fromtimestamp(Path(i["path"]).stat().st_mtime, datetime.timezone.utc).isoformat()
    dirs = transcript_dirs(root, config)
    skill_paths = {norm(i["path"]): i["name"] for i in items if i["kind"] == "skill"}
    measured, used = scan(dirs, since, skill_paths, a.budget_mb * 2**20)
    for i in items:
        attach_use(i, used, now, since)
    listing = (measured or {}).get("listing", {})
    for i in items:
        if i["kind"] == "skill":
            entry = listing.get(i["name"]) or next((v for k, v in listing.items() if i["source"] == "synced" and k.endswith(":" + i["name"])), None)
            i["listing_chars"] = entry["chars"] if entry else 0
        elif i["kind"] == "agent":
            i["listing_chars"] = (measured or {}).get("agents", {}).get(i["name"], 0)
        elif i["kind"] == "mcp":
            prefix = f"mcp__{i['name']}__"
            i["deferred_tools"] = sum(1 for n in (measured or {}).get("deferred", []) if n.startswith(prefix))
            i["instructions_chars"] = (measured or {}).get("mcp", {}).get(i.get("label", i["name"]), 0)
    found = findings(items, measured, plugin_rows)
    report = {"root": str(root), "days": a.days, "generated": now.isoformat(), "transcript_dirs": [str(d) for d in dirs],
              "sessions_in_window": used["sessions"], "covered_from": used["covered_from"], "measured": measured, "plugins": plugin_rows, "items": items,
              "other_use": sorted(([k[0], k[1], n] for k, n in used["strong"].items()
                                   if not any(k[1] in resolve_name(i, used) for i in items if i["kind"] == k[0])), key=lambda r: -r[2]),
              "findings": [{"kind": k, "item": n, "detail": d} for k, n, d in found], "profile": profile(root),
              "judge": [{"name": i["name"], "kind": i["kind"], "source": i.get("plugin") or i["source"], "description": i.get("description", "")}
                        for i in items if i["kind"] in ("skill", "agent") and i.get("invocable", "model") == "model" and i.get("description")]}
    out = a.out or root / ".phro-project/tools" / f"{now.date().isoformat()}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")

    print(f"tools\t{root}\tdays={a.days}\tcovered_from={used['covered_from'][:10]}\tsessions={used['sessions']}"
          f"\tread={used['read_mb']}MB of {used['files']} files\ttranscript_dirs={len(dirs)}")
    if measured:
        m = measured["median"]
        name_only = sum(1 for e in measured["listing"].values() if e["name_only"])
        print(f"measured\tmedian of {measured['sessions']} sessions\tlisting={m['listing_chars']:.0f}c ({len(measured['listing'])} skills, {name_only} name-only)"
              f"\tagents={m['agents_chars']:.0f}c\tmcp_instructions={m['mcp_instructions_chars']:.0f}c\tdeferred_tools={m['deferred_tools']:.0f}"
              f"\tsession_start_hooks={m['session_start_chars']:.0f}c\tinstructions={m['instructions_chars']:.0f}c\t~tokens=chars/4")
    else:
        print("measured\tnone: no transcript of this project holds a skill listing, so costs are unmeasured")
    for p in plugin_rows:
        mine = [i for i in items if i.get("plugin") == p["key"]]
        cost = sum(i.get("listing_chars", 0) + i.get("instructions_chars", 0) for i in mine)
        uses = sum(i.get("uses", 0) for i in mine)
        kinds = collections.Counter(i["kind"] for i in mine)
        print(f"plugin\t{p['key']}\t{'on' if p['on'] else 'off'}@{p['enabled_at'] or '-'}\tinstalled={p['install_scope']}"
              f"\t{' '.join(f'{k}={n}' for k, n in sorted(kinds.items())) or '-'}\tlisting={cost}c\tuses={uses}")
    for i in items:
        if i["kind"] in ("skill", "agent") and not i.get("plugin"):
            print(f"{i['kind']}\t{i['name']}\t{i['source']}\t{i.get('invocable', 'model')}\tlisting={i.get('listing_chars', 0)}c\tuses={i.get('uses', 0)}+{i.get('weak_uses', 0)}w\t{i.get('status', '-')}")
        elif i["kind"] == "mcp":
            print(f"mcp\t{i['name']}\t{i['source']}\t{i['state']}\ttools={i.get('deferred_tools', 0)}\tuses={i.get('uses', 0)}\t{i.get('status', '-')}")
        elif i["kind"] == "hook":
            print(f"hook\t{i['name']}\t{i.get('plugin') or i['source']}\t{str(i['command'])[:80]}")
        elif i["kind"] == "instructions":
            print(f"instructions\t{i['name']}\t{i['chars']}c")
    for k, n, d in found:
        print(f"finding\t{k}\t{n}\t{d}")
    prof = report["profile"]
    print(f"profile\t{' '.join(f'{e}={n}' for e, n in prof['extensions'])}\t{', '.join(prof['manifests']) or '-'}")
    print(f"inventory\t{out}")


if __name__ == "__main__":
    main()

"""Where a project's agent context lives outside its folder: its plugin copy, its memory folder and its scheduled tasks."""
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import clone
import project_root

QUEUE = "queue"


def config_folder():
    return Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude").resolve()


def home_of(root):
    """The project's own folder when `root` is a worktree of it."""
    here = Path(root).resolve()
    return project_root.main_checkout(here) or here


def key_of(folder):
    return re.sub(r"[^A-Za-z0-9]", "-", str(folder))


def names_project(root):
    """Finds the project's full path, or its `~/` form, in a text. A longer folder name is another project."""
    root = home_of(root)
    forms = [r"[\\/]+".join(map(re.escape, root.as_posix().split("/")))]
    try:
        inside = root.relative_to(Path.home().resolve()).as_posix()
        forms.append(r"(?:~|\$HOME|\$\{HOME\}|%USERPROFILE%|\$env:USERPROFILE)[\\/]+" + r"[\\/]+".join(map(re.escape, inside.split("/"))))
    except ValueError:
        pass
    return re.compile(r"(?<![\w.\-])(?:" + "|".join(forms) + r")(?![\w\-]|\.\w)", re.I)


def is_copy_of(folder, root):
    try:
        record = json.loads((folder / clone.ORIGIN).read_text(encoding="utf-8"))
        return clone.same_path(record["project"], root) and json.loads((folder / clone.MANIFEST).read_text(encoding="utf-8"))["name"] == folder.name
    except (OSError, ValueError, KeyError, TypeError):
        return False


def registered(root):
    for name in ("settings.json", "settings.local.json"):
        try:
            markets = json.loads((root / ".claude" / name).read_text(encoding="utf-8-sig")).get("extraKnownMarketplaces") or {}
            yield from (Path(m["source"]["path"]) for m in markets.values() if m.get("source", {}).get("path"))
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            continue


def read(path):
    try:
        return path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError):
        return None


def places(root):
    """[(name, folder)] of the project's agent context outside it, found from what names the project."""
    root, config = home_of(root), config_folder()
    home = Path.home().resolve()
    folders = [f for f in home.iterdir() if (f / clone.ORIGIN).is_file()] if home.is_dir() else []
    copies = dict.fromkeys(f.resolve() for f in (*sorted(folders), *registered(root)) if is_copy_of(f, root))
    out = [(f"copy-{f.name}", f) for f in copies]
    memory = config / "projects" / key_of(root) / "memory"
    if memory.is_dir() and any(memory.iterdir()):
        out.append(("memory", memory))
    named, tasks = names_project(root), config / "scheduled-tasks"
    for task in sorted(tasks.iterdir()) if tasks.is_dir() else []:
        if task.is_dir() and any(named.search(read(p) or "") for p in task.rglob("*.md")):
            out.append((f"task-{task.name}", task))
    return out


def untracked(root, rel):
    done = subprocess.run(["git", "-C", str(root), "ls-files", "--", rel], capture_output=True)
    return done.returncode == 0 and not done.stdout.strip()


def unbranched(root):
    """[(name, place)] inside the project that a branch of it never holds, so a move there leaves them behind: the work queue,
    which is a repository of its own, and this computer's Claude settings."""
    root = home_of(root)
    owned, out = (root / ".git").exists(), []
    if (root / QUEUE / ".git").exists() and (owned or (root / project_root.SHADOW).is_dir()):
        out.append((QUEUE, root / QUEUE))
    local = root / ".claude/settings.local.json"
    if owned and local.is_file() and untracked(root, ".claude/settings.local.json"):
        out.append(("local-settings", local))
    return out


def refuse_shared(root, folder):
    config = config_folder()
    projects, mine = config / "projects", config / "projects" / key_of(home_of(root))
    shared = folder in (config, projects, config / "scheduled-tasks") or folder in config.parents
    other = projects in folder.parents and folder != mine and mine not in folder.parents
    if shared or other:
        sys.exit(f"--at {folder}: shared with other projects. Name one task's folder or one file.")


def files_in(name, folder, suffixes):
    """The text files of a place that belong to the project. Of a plugin copy, only what the project added or changed:
    a file still equal to the original's names the plugin's own paths, and an edit there would stop its updates."""
    if folder.is_file():
        return [folder]
    if name == QUEUE:
        return sorted(p for part in ("tickets", "notes") for p in (folder / part).glob("*.md"))
    if name.startswith("copy-"):
        known = json.loads((folder / clone.ORIGIN).read_text(encoding="utf-8")).get("files", {})
        found = [folder / rel for rel in clone.files_of(folder) if known.get(rel) != clone.digest(folder / rel)]
    else:
        found = [p for p in folder.rglob("*") if p.is_file()]
    return sorted(p for p in found if p.suffix.lower() in suffixes)

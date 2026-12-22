"""Goal ids in docs/core/goals.md, and what a session has seen of them. Standard library only.

A goal is a list item with no indent, after the first section: `- [G12] title: detail`. `[G12 x]` is a dropped goal, and an id
the file no longer holds is done. Indented lines under an item belong to it; one that starts with `>` holds the user's words.
"""
import json
import re
from pathlib import Path

import once

FILE = Path("docs/core/goals.md")
ITEM = re.compile(r"[-*] (?:\[G([1-9]\d*)( x)?\] )?(.+)")
TITLE_CHARS, TEXT_CHARS = 60, 200
LISTED, CHANGED = 25, 8


def parse(text):
    """The goals by id, then the items that need an id and the repeated ids, each with its line number."""
    found, bare, repeated = {}, [], []
    sections, item = 0, None
    for number, line in enumerate(text.splitlines(), 1):
        if line.startswith("## "):
            sections, item = sections + 1, None
            continue
        match = ITEM.match(line) if sections > 1 else None
        if match:
            item = {"dropped": bool(match[2]), "text": match[3].strip(), "quoted": False, "line": number}
            if not match[1]:
                bare.append((number, item["text"]))
            elif f"G{match[1]}" in found:
                repeated.append((number, f"G{match[1]}"))
            else:
                found[f"G{match[1]}"] = item
        elif item and line[:1].isspace() and line.strip():
            item["quoted"] = item["quoted"] or line.lstrip().startswith(">")
            item["text"] += " " + line.strip()
        elif line.strip():
            item = None
    return found, bare, repeated


def read(root):
    try:
        return parse((Path(root) / FILE).read_text(encoding="utf-8-sig"))[0]
    except OSError:
        return {}


def state(found, gid):
    return "done" if gid not in found else "dropped" if found[gid]["dropped"] else "live"


def cut(text, limit):
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."


def title(goal):
    return cut(re.split(r"[:：](?:\s|$)", goal["text"], maxsplit=1)[0].strip(), TITLE_CHARS)


def live(found):
    return [f"{gid} {title(goal)}" for gid, goal in found.items() if not goal["dropped"]]


def next_number(found, recorded=1):
    return max([recorded, *(int(gid[1:]) + 1 for gid in found)])


def listing(found, number):
    names = live(found)
    more = [f"and {len(names) - LISTED} more in {FILE.as_posix()}"] if len(names) > LISTED else []
    return (f"Goals now, from {FILE.as_posix()}, where each is `- [G{number}] title: detail` (G{number} is the next free id). "
            "Add, reword or remove (done) one as the work shows. Drop one only on the user's word: mark it `[G<n> x]` under what was ruled out, "
            "with the user's words on an indented `>` line.\n"
            + "\n".join(f"- {name}" for name in names[:LISTED] + more))


def snapshot(found):
    return {gid: [goal["dropped"], goal["text"]] for gid, goal in found.items()}


def changes(before, now):
    lines = []
    for gid, (dropped, text) in now.items():
        old = before.get(gid)
        if old == [dropped, text]:
            continue
        word = "dropped, stop work that serves only it" if dropped and not (old and old[0]) else "new" if not old else "live again" if old[0] and not dropped else "now reads"
        lines.append(f"- {gid} {word}: {cut(text, TEXT_CHARS)}")
    lines += [f"- {gid} is no longer listed, so it is done: {cut(text, TITLE_CHARS)}" for gid, (dropped, text) in before.items() if gid not in now and not dropped]
    if not lines:
        return ""
    more = [f"- and {len(lines) - CHANGED} more"] if len(lines) > CHANGED else []
    return "\n".join([f"Goals changed in {FILE.as_posix()} since this session last saw them. Where this session's work conflicts with a change, say so to the user before going on.",
                      *lines[:CHANGED], *more])


def seen_file(session_id):
    return once.folder() / f"{session_id}.goals" if session_id and once.TOKEN.fullmatch(session_id) else None


def seen(session_id):
    try:
        return json.loads(seen_file(session_id).read_text(encoding="utf-8"))
    except (OSError, ValueError, AttributeError):
        return None


def remember(session_id, shot):
    path = seen_file(session_id)
    if not path:
        return
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(shot, ensure_ascii=False), encoding="utf-8")
    except OSError:
        pass

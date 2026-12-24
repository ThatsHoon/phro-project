"""Goal ids in docs/core/goals.md, and what a session has seen of them.

A goal is a list item with no indent, after the first section: `- [G12] title: detail`. `[G12 done]` is a goal that was reached and
`[G12 x]` is one that is off the table; an id the file no longer holds is done. Indented lines under an item belong to it. One
that starts with `>` holds the user's words, and `tried:`, `reopen:` and `proof:` (or their Korean names) hold what was tried and when,
the fact that would open it again, and what shows a goal was reached. An `x` item with the user's words is their decision. One
without them is only an attempt that failed, and forbids nothing. `unconfirmed:` (`확인 필요:`) marks an `x` item whose origin nobody has found.
"""
import json
import re
from pathlib import Path

import once

FILE = Path("docs/core/goals.md")
ITEM = re.compile(r"[-*] (?:\[G([1-9]\d*)(?: (x|done))?\] )?(.+)")
FIELD = re.compile(r"\s+(?:[-*] )?(tried|reopen|proof|unconfirmed|시도|재검토 조건|근거|확인 필요)\s*[:：]\s*(.+)", re.I)
FIELDS = {"시도": "tried", "재검토 조건": "reopen", "근거": "proof", "확인 필요": "unconfirmed"}
STATES = {None: "live", "x": "dropped", "done": "done"}
FIGURE = re.compile(r"\d+(?:[.,]\d+)*")
TITLE_CHARS, TEXT_CHARS, NOTE_CHARS = 60, 200, 120
LISTED, CHANGED, SHUT, SHUT_CHARS = 25, 8, 8, 2400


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
            item = {"state": STATES[match[2]], "text": match[3].strip(), "quote": "", "tried": "", "reopen": "", "proof": "", "unconfirmed": "", "line": number}
            if not match[1]:
                bare.append((number, item["text"]))
            elif f"G{match[1]}" in found:
                repeated.append((number, f"G{match[1]}"))
            else:
                found[f"G{match[1]}"] = item
        elif item and line[:1].isspace() and line.strip():
            field = FIELD.match(line)
            if line.lstrip().startswith(">"):
                item["quote"] = f"{item['quote']} {line.lstrip(' >').strip()}".strip()
            elif field:
                name = field[1].lower()
                item[FIELDS.get(name, name)] = field[2].strip()
            else:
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
    return found[gid]["state"] if gid in found else "done"


def cut(text, limit):
    return text if len(text) <= limit else text[:limit - 3].rstrip() + "..."


def title(goal):
    return cut(re.split(r"[:：](?:\s|$)", goal["text"], maxsplit=1)[0].strip(), TITLE_CHARS)


def live(found):
    return [f"{gid} {title(goal)}" for gid, goal in found.items() if goal["state"] == "live"]


def figures(text):
    return sorted(FIGURE.findall(text))


def next_number(found, recorded=1):
    return max([recorded, *(int(gid[1:]) + 1 for gid in found)])


def origin(goal):
    return "user" if goal["quote"] else "unknown" if goal["unconfirmed"] else "attempt"


def shut(found):
    """What is off the table, the user's decisions apart from attempts that failed, each with what would open it again.
    Every title is listed first; the notes fill what is left of SHUT_CHARS, because a session gets only the start of a hook text over 10,000 characters."""
    out, notes = [], []
    for heading, kind in (("Off the table by the user's decision. Only they open one again, so when the facts behind it have changed, tell them:", "user"),
                             ("Tried and not working at the time. This forbids nothing: when the condition holds, or a newer model or method is at hand, propose it again:", "attempt"),
                          ("Off the table, but whether the user decided it is not known. Ask them before the work turns on one, and keep it until they answer:", "unknown")):
        rows = [(gid, goal) for gid, goal in found.items() if goal["state"] == "dropped" and origin(goal) == kind]
        if rows:
            out.append(heading)
            for gid, goal in rows[:SHUT]:
                said = [f"{name} {cut(goal[key], NOTE_CHARS)}" for name, key in (("tried:", "tried"), ("again when:", "reopen"), ("not known:", "unconfirmed")) if goal[key]]
                if said:
                    notes.append((len(out), f" ({'; '.join(said)})"))
                out.append(f"- {gid} {title(goal)}")
            if len(rows) > SHUT:
                out.append(f"- and {len(rows) - SHUT} more in {FILE.as_posix()}")
    room, left = SHUT_CHARS - sum(len(line) + 1 for line in out), 0
    for at, note in notes:
        if len(note) <= room:
            out[at] += note
            room -= len(note)
        else:
            left += 1
    if left:
        out.append(f"What was tried, and what opens it again, is left out here for {left} of these: read {FILE.as_posix()} before the work turns on one.")
    return out


def listing(found, number):
    names = live(found)
    more = [f"and {len(names) - LISTED} more in {FILE.as_posix()}"] if len(names) > LISTED else []
    return "\n".join([f"Goals now, from {FILE.as_posix()}, where each is `- [G{number}] title: detail` (G{number} is the next free id). "
                      "Add or reword one as the work shows. Only the user's word, on an indented `>` line under the item, changes a figure in one or drops it (`[G<n> x]`). "
                      "A reached one becomes `[G<n> done]` with an indented `proof:` line.",
                      *(f"- {name}" for name in names[:LISTED] + more), *shut(found)])


def unnumbered(count, plugin):
    return (f"{count} items of {FILE.as_posix()} have no goal id, so this session did not get them as goals, a change to one is announced to no session, "
            f"and queue work cannot name the one it serves. Read that file before a large decision, and tell the user, who can run /{plugin}:compass refresh to give each an id.")


def snapshot(found):
    return {gid: [goal["state"], *(goal[key] for key in ("text", "quote", "tried", "reopen", "proof")), *filter(None, [goal["unconfirmed"]])] for gid, goal in found.items()}


def changes(before, now):
    lines = []
    for gid, row in now.items():
        old, status = before.get(gid), row[0]
        if old == row:
            continue
        if status == "live":
            word = "new" if not old else "now reads" if old[0] == "live" else "live again"
        elif status == "done":
            word = "reached"
        else:
            word = "dropped by the user, stop work that serves only it" if row[2] else "off the table, by whom is not known, so ask the user" if row[6:] else "tried and did not work, not forbidden"
        note = f" (again when: {cut(row[4], NOTE_CHARS)})" if status == "dropped" and row[4] else ""
        lines.append(f"- {gid} {word}: {cut(row[1], TEXT_CHARS)}{note}")
    lines += [f"- {gid} is no longer listed, so it is done: {cut(row[1], TITLE_CHARS)}" for gid, row in before.items() if gid not in now and row[0] == "live"]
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

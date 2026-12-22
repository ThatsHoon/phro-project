"""A shell command that opens a document with code of its own: say where the document's text already is. The command is
never stopped or changed."""
import hashlib
import os
import re
from pathlib import Path

from . import FORMATS, cache, ext_of, gate, grep
from .exts import SHELL_OPENERS

EXTS = "|".join(sorted(FORMATS, key=len, reverse=True))
NAMED = re.compile(rf"\"([^\"\n]*\.(?:{EXTS}))\"|'([^'\n]*\.(?:{EXTS}))'|((?:[^\s\"'|;&()<>=,]|\\ )+\.(?:{EXTS}))(?![\w.])",
                   re.I)
OPENS = re.compile(r"(?<![\w.])(?:" + "|".join(SHELL_OPENERS) + r")", re.I)
WRITES = re.compile(r"\.save(as)?\(|to_excel|ZipFile\([^)]*['\"][wax]['\"]|convert-to|ExportAsFixedFormat|"
                    r"writestr|\bpandoc\b[^\n]*\s-o\s", re.I)
CD = re.compile(r"(?:^|[;&\n])\s*(?:cd|Set-Location|pushd)\s+(?:\"([^\"\n]+)\"|'([^'\n]+)'|([^\s;&]+))", re.I)
SHOWN = 3


def _windows_path(text: str) -> str:
    return re.sub(r"^/([a-zA-Z])/", r"\1:/", text.replace("\\ ", " ")) if os.name == "nt" else text.replace("\\ ", " ")


def opened(command: str, cwd: str) -> list:
    """The documents on disk that a command reads with code of its own, in the order it names them."""
    if not OPENS.search(command) or WRITES.search(command) or "read.py" in command:
        return []
    folders = [Path(cwd or ".")]
    for m in CD.finditer(command):
        folders.append(folders[-1] / _windows_path("".join(x or "" for x in m.groups())))
    out = []
    for m in NAMED.finditer(command):
        name = _windows_path("".join(x or "" for x in m.groups()))
        for folder in reversed(folders):
            try:
                if (folder / name).is_file():
                    out.append(folder / name)
                    break
            except (OSError, ValueError):
                continue
    off = gate.off_exts()
    return [p for p in dict.fromkeys(out) if ext_of(p) not in off]


def said(event):
    """The PreToolUse answer for a shell command, or None. Each document is named once a session."""
    ti = event.get("tool_input")
    command = ti.get("command") if isinstance(ti, dict) else None
    if not isinstance(command, str):
        return None
    found = opened(command, event.get("cwd") if isinstance(event.get("cwd"), str) else "")
    if not found:
        return None
    mark = cache.root() / "offers" / (hashlib.sha1(str(event.get("session_id")).encode("utf-8", "replace")).hexdigest() + ".shell")
    told = set(mark.read_text(encoding="utf-8").splitlines()) if mark.is_file() else set()
    new = [p for p in found if str(p) not in told][:SHOWN]
    if not new:
        return None
    mark.parent.mkdir(parents=True, exist_ok=True)
    with open(mark, "a", encoding="utf-8", newline="\n") as f:
        f.writelines(f"{p}\n" for p in new)
    lines, run = [], f"python -I -X utf8 \"{gate.READ_PY}\""
    for p in new:
        entry = grep.cached(p)
        lines.append(f"{p.name}: " + (f"its text is already in {entry / 'out.md'}" if entry else f"`{run} convert \"{p}\"` prints the path of its Markdown to Read"))
    text = ("No script is needed to read a document. " + "; ".join(lines) + ". To find words inside: "
            f"`{run} grep \"<regex>\" <file or folder>`.")
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "additionalContext": text}}

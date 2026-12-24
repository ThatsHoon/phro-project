"""What changed between two versions of a document, told from the Markdown each converts to."""
import difflib
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from . import cache, ext_of, grep

HASH_BYTES = 32 * 2**20  # past this size a file is told changed by its size and time, not by its bytes
PAIRS = 4_000  # (old line, new line) pairs of one replaced block compared for likeness; past them none is paired
ALIKE = 0.5  # the likeness from which an old and a new line are one line, changed
MOVED_CHARS = 8  # the shortest line told as moved: a shorter one is found elsewhere by chance
AROUND = 30  # chars of unchanged text kept on each side of a change in a long line
RULE = re.compile(r"[\s|:-]+")
TOKEN = re.compile(r"\d[\d,.]*\d|\d|[^\W\d_]+|\s+|.", re.S)


def lines_of(text: str) -> list:
    """[(line number, the place it is under, its plain text)] of a Markdown text: no blank, page or table rule line."""
    out, page, place = [], "", ""
    for n, line in enumerate(text.split("\n"), 1):
        head = grep.HEADING.match(line)
        said = grep.plain(head[1] if head else line)
        if head and grep.PAGE.match(said):
            page = place = said
            continue
        if not said or RULE.fullmatch(said):
            continue
        out.append((n, place[:grep.PLACE_CHARS], said))
        if head:
            place = f"{page} > {said}" if page else said
    return out


def _likeness(a: str, b: str) -> float:
    m = difflib.SequenceMatcher(None, a, b, autojunk=False)
    return m.ratio() if m.real_quick_ratio() >= ALIKE and m.quick_ratio() >= ALIKE else 0.0


def _paired(old: list, new: list) -> list:
    """The (i, j) of a replaced block's lines that are one line changed, in order, the likest set of them."""
    if len(old) * len(new) > PAIRS:
        return []
    like = [[_likeness(a[2], b[2]) for b in new] for a in old]
    best = [[0.0] * (len(new) + 1) for _ in range(len(old) + 1)]
    for i in range(len(old) - 1, -1, -1):
        for j in range(len(new) - 1, -1, -1):
            one = like[i][j] + best[i + 1][j + 1] if like[i][j] >= ALIKE else 0.0
            best[i][j] = max(one, best[i + 1][j], best[i][j + 1])
    out, i, j = [], 0, 0
    while i < len(old) and j < len(new):
        if like[i][j] >= ALIKE and best[i][j] == like[i][j] + best[i + 1][j + 1]:
            out.append((i, j))
            i, j = i + 1, j + 1
        elif best[i][j] == best[i + 1][j]:
            i += 1
        else:
            j += 1
    return out


def marked(a: str, b: str) -> str:
    """`b` with what it says otherwise than `a` as [-old-]{+new+}; long unchanged runs are cut to AROUND chars."""
    x, y = TOKEN.findall(a), TOKEN.findall(b)
    ops = difflib.SequenceMatcher(None, x, y, autojunk=False).get_opcodes()
    out = []
    for k, (tag, i, i2, j, j2) in enumerate(ops):
        gone, come = "".join(x[i:i2]), "".join(y[j:j2])
        if tag == "equal":
            before, after = come[:AROUND] if k else "", come[-AROUND:] if k < len(ops) - 1 else ""
            out.append(come if len(come) <= 2 * AROUND else f"{before}…{after}")
        else:
            out.append((f"[-{_short(gone)}-]" if gone else "") + (f"{{+{_short(come)}+}}" if come else ""))
    return "".join(out)


def _short(text: str) -> str:
    return text if len(text) <= grep.LINE_CHARS else text[:grep.LINE_CHARS] + "…"


def compared(old: str, new: str) -> list:
    """[(kind, new line number or 0, old line number or 0, place, text)] in the new text's order; kind is "changed",
    "added", "removed" or "moved"."""
    a, b = lines_of(old), lines_of(new)
    found, here = [], 0
    for tag, i, i2, j, j2 in difflib.SequenceMatcher(None, [x[2] for x in a], [x[2] for x in b]).get_opcodes():
        if tag == "equal":
            continue
        pairs = _paired(a[i:i2], b[j:j2])
        gone, come = {x for x, _ in pairs}, {y for _, y in pairs}
        got = [(y + j, 0, "changed", b[j + y], a[i + x]) for x, y in pairs]
        got += [(y, 0, "added", b[y], None) for y in range(j, j2) if y - j not in come]
        for x in range(i, i2):
            if x - i not in gone:
                after = max((q + j for p, q in pairs if p + i < x), default=j - 1)
                got.append((after, 1 + x, "removed", None, a[x]))
        found += got
    added = {}
    for f in found:
        if f[2] == "added" and len(f[3][2]) >= MOVED_CHARS:
            added.setdefault(f[3][2], []).append(f)
    moved, dropped = {}, set()
    for f in found:
        if f[2] == "removed" and added.get(f[4][2]):
            to = added[f[4][2]].pop(0)
            moved[id(to)] = f[4]
            dropped.add(id(f))
    out = []
    for f in sorted((f for f in found if id(f) not in dropped), key=lambda f: f[:2]):
        _, _, kind, now, was = f
        if id(f) in moved:
            out.append(("moved", now[0], moved[id(f)][0], now[1], _short(now[2])))
        elif kind == "changed":
            out.append((kind, now[0], was[0], now[1], marked(was[2], now[2])))
        elif kind == "added":
            out.append((kind, now[0], 0, now[1], _short(now[2])))
        else:
            out.append((kind, 0, was[0], was[1], _short(was[2])))
    return out


def told(found: list, skip: int = 0) -> str:
    """The counts and the changes from `skip` on, under their places, within grep.OUT_CHARS."""
    if not found:
        return "no change in the text"
    counts = [f"{n} {k}" for k in ("changed", "added", "removed", "moved") if (n := sum(f[0] == k for f in found))]
    out, used, place = [", ".join(counts)], 0, None
    for n, (kind, now, was, where, text) in enumerate(found[skip:], skip):
        lines = [f"[{where}]"] if where and where != place else []
        lines.append({"changed": f"  {now}: ~ {text}", "added": f"  {now}: + {text}",
                      "removed": f"  (old {was}): - {text}", "moved": f"  {now}: > {text}  (moved, old {was})"}[kind])
        used += sum(map(len, lines)) + len(lines)
        if used > grep.OUT_CHARS and n > skip:
            out.append(f"(+{len(found) - n} more: --skip {n})")
            break
        out += lines
        place = where
    return "\n".join(out)


def _git(folder: Path, *args) -> bytes | None:
    """What a git command prints, None when it fails or git is not there."""
    try:
        r = subprocess.run(["git", "-C", str(folder), "-c", "core.quotepath=off", *args], capture_output=True, timeout=60)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return r.stdout if r.returncode == 0 else None


def from_git(path: Path, rev: str = "") -> tuple | None:
    """(the bytes of an earlier version, what it is called) from the file's git history: the version at `rev`, else the
    committed one when the file differs from it, else the one before the last commit that touched it. None with none."""
    folder, name = path.resolve().parent, path.resolve().name
    at, spec = rev, f"{rev}:./{name}"
    if rev.startswith("-"):
        return None
    if not rev:
        kept = _git(folder, "rev-parse", "--verify", "--quiet", f"HEAD:./{name}")
        if kept is None:
            return None
        if kept.strip() != (_git(folder, "hash-object", f"--path={name}", "--", name) or b"").strip():
            at, spec = "HEAD", f"HEAD:./{name}"
        else:
            log = _git(folder, "log", "--follow", "-2", "--format=%x00%H", "--name-only", "--", name) or b""
            seen = [x.strip().split("\n") for x in log.decode("utf-8", "replace").split("\0")[1:]]
            if len(seen) < 2:
                return None
            at, spec = seen[1][0], f"{seen[1][0]}:{seen[1][-1]}"
    data = _git(folder, "cat-file", "--filters", spec)
    if data is None:
        return None
    said = (_git(folder, "log", "-1", "--format=%h %cs %s", at, "--") or b"").decode("utf-8", "replace").strip()
    return data, f"{rev or 'git'} {said[:80]}".strip()


def _place(path) -> Path:
    h = hashlib.sha1(os.path.normcase(os.path.abspath(path)).encode("utf-8", "surrogatepass")).hexdigest()
    return cache.root() / cache.HISTORY / h[:2] / h


def _record(d: Path) -> dict:
    try:
        got = json.loads((d / "record.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return got if isinstance(got, dict) else {}


def _put(d: Path, name: str, data: bytes) -> None:
    tmp = d / f".tmp-{name}-{os.getpid()}-{time.monotonic_ns()}"
    tmp.write_bytes(data)
    os.replace(tmp, d / name)


def _content(path: Path, seen: list) -> str:
    if seen[0] > HASH_BYTES:
        return f"{seen[0]}-{seen[1]}"
    h = hashlib.sha1()
    with open(path, "rb") as f:
        while chunk := f.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def remember(path, entry: Path, session: str = "") -> bool:
    """Keeps the text of a document just read (the cache entry `entry`), and says whether `session` should be told that
    it changed: it read the version before this one, or is the first to read this one."""
    path = Path(path)
    try:
        d = _place(path)
        r, st = _record(d), os.stat(path)
        seen = [st.st_size, st.st_mtime_ns]
        same = r.get("seen") == seen
        content = r.get("content") if same else _content(path, seen)
        first = not r
        changed = not first and content != r.get("content")
        part = cache.partial(entry)
        d.mkdir(parents=True, exist_ok=True)
        if changed and (d / "now.md").is_file():
            os.replace(d / "now.md", d / "before.md")
            r = {"before": {k: r.get(k) for k in ("at", "code", "part")}, "was": r.get("readers") or []}
        if first or changed or r.get("part") and not part or not (d / "now.md").is_file():
            _put(d, "now.md", (entry / "out.md").read_bytes())
            r.update(at=int(time.time()), code=cache.code_digest(), part=part)
        readers = r.get("readers") or []
        tell = changed or session in (r.get("was") or []) and session not in readers
        if session and session not in readers:
            readers = [*readers, session][-20:]
        r.update(seen=seen, content=content, readers=readers)
        _put(d, "record.json", json.dumps(r).encode("utf-8"))
        return tell and (d / "before.md").is_file()
    except (OSError, ValueError):
        return False


def last_read(path) -> tuple | None:
    """(the text of the version read before the file's present one, what it is called) from remember's record."""
    d = _place(path)
    r = _record(d)
    try:
        st = os.stat(path)
        kept = "before" if r.get("content") == _content(Path(path), [st.st_size, st.st_mtime_ns]) else "now"
        text = (d / f"{kept}.md").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None
    of = r.get("before") if kept == "before" else r
    of = of if isinstance(of, dict) else {}
    called = "the version read " + time.strftime("%Y-%m-%d %H:%M", time.localtime(of.get("at") or 0))
    if of.get("part"):
        called += " (in part, its conversion ran out of time)"
    if of.get("code") != cache.code_digest():
        called += " by another version of the reader, whose own changes show too"
    return text, called


def _read(path: Path, until: float) -> Path:
    md, why = grep.markdown(path, until)
    if md is None:
        raise ValueError(f"not read: {path}  {why or 'the time ran out; the same command goes on from here'}")
    return md


def diff(old, new, rev: str = "", last: bool = False, skip: int = 0, seconds: int = 100) -> str:
    """What `new` says otherwise than `old`; with `new` None, than an earlier version of `old` itself. Raises
    ValueError with the reason when either cannot be read."""
    until = time.time() + seconds
    path = Path(old if new is None else new)
    for p in (path, Path(old)):
        if not p.is_file():
            raise ValueError(f"no such file: {p}")
        if ext_of(p) not in grep.FORMATS:
            raise ValueError(f"not a document this reads: {p}")
    before, called = None, str(old)
    if new is None:
        got = None if last else from_git(path, rev)
        if got is not None:
            folder = Path(tempfile.mkdtemp(prefix="phro-diff-"))
            try:
                (folder / path.name).write_bytes(got[0])
                md = _read(folder / path.name, until)
                before, called = md.read_text(encoding="utf-8", errors="replace"), got[1]
                called += " (read in part)" if cache.partial(md.parent) else ""
            finally:
                shutil.rmtree(folder, ignore_errors=True)
        elif rev:
            raise ValueError(f"git has no {path.name} at {rev}")
        else:
            got = last_read(path)
            if got is None:
                raise ValueError(f"no earlier version of {path}: git has none and none was read before; "
                                 "name both files to compare them")
            before, called = got
    else:
        md = _read(Path(old), until)
        before = md.read_text(encoding="utf-8", errors="replace")
        called += " (read in part)" if cache.partial(md.parent) else ""
    md = _read(path, until)
    part = " (read in part)" if cache.partial(md.parent) else ""
    head = f"old: {called}\nnew: {path}{part}\nline numbers are those of {md}"
    return head + "\n" + told(compared(before, md.read_text(encoding="utf-8", errors="replace")), skip)

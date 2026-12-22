"""Search inside documents: each is converted once (the reader's cache), then its Markdown is searched line by line."""
import glob
import os
import re
import subprocess
import sys
import time
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from . import FORMATS, cache, ext_of, gate, pyenv

SKIP_DIRS = {".git", "node_modules", "__pycache__", "venv", ".venv"}
NOT_IN_A_FOLDER = {"picture", "pst", "mbox"}  # slow or huge: searched only when named
JOBS = 4
SHOWN = 20
LINE_CHARS = 200
OUT_CHARS = 8000
PLACE_CHARS = 60
FAILED_SHOWN = 10
HEADING = re.compile(r"#{1,6}\s+(.+)")
PAGE = re.compile(r"(Page|Slide) \d+\b|Sheet: ")
ESCAPED = re.compile(r"\\([\\`*_{}\[\]()#+\-.!|<>~$&])")
MARKUP = re.compile(r"<[^<>]+>|\*\*|~~")
PICTURE = re.compile(r"!\[[^\]]*\]\([^)]*\)")


def compiled(pattern: str, ignore_case=False):
    """The pattern as a regular expression; `a\\|b`, the way grep writes a choice, is one too."""
    if "\\|" in pattern and "|" not in pattern.replace("\\|", ""):
        pattern = pattern.replace("\\|", "|")
    return re.compile(unicodedata.normalize("NFC", pattern), re.I if ignore_case else 0)


def plain(line: str) -> str:
    """A line of the Markdown as the document shows it: no escapes, bold marks, tags or picture links."""
    line = MARKUP.sub(lambda m: " " if m[0][0] == "<" else "", PICTURE.sub("", line))
    return unicodedata.normalize("NFC", re.sub(r"\s+", " ", ESCAPED.sub(r"\1", line)).strip())


def targets(paths) -> tuple[list, list, set]:
    """(documents, names that hold none, the documents named one by one) for files, folders and glob patterns."""
    found, missing, named = [], [], set()
    for given in paths:
        p = Path(given)
        if p.is_dir():
            here = []
            for d, dirs, names in os.walk(p):
                dirs[:] = sorted(x for x in dirs if x not in SKIP_DIRS)
                here += [Path(d, n) for n in sorted(names) if not n.startswith("~$")
                         and FORMATS.get(ext_of(n), "picture") not in NOT_IN_A_FOLDER]
        else:
            here = [p] if p.is_file() else [Path(x) for x in sorted(glob.glob(given, recursive=True)) if os.path.isfile(x)]
            here = [x for x in here if ext_of(x) in FORMATS]
            named.update(here)
        found += here
        if not here:
            missing.append(given)
    return list(dict.fromkeys(found)), missing, named


def cached(path: Path):
    """The cache entry the Read gate would use for this document, or None."""
    if FORMATS[ext_of(path)] == "pdf":
        k = cache.key(path, pyenv.engine(kind="pdf", venv=pyenv.venv_dir()), ocr=gate.ocr_backend())
    else:
        k = cache.key(path, image=gate.image_backend(pyenv.venv_dir("image")), ocr=gate.ocr_backend())
    return cache.lookup(k)


def markdown(path: Path, until: float) -> tuple:
    """(the document's Markdown file, "") or (None, why it was not read); why is "" when the time ran out."""
    try:
        entry = cached(path)
        if entry is not None:
            return entry / "out.md", ""
        left = int(until - time.time())
        if left < 2:
            return None, ""
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(gate.READ_PY), "convert", str(path),
                            "--seconds", str(left)], capture_output=True, timeout=left + 5)
    except subprocess.TimeoutExpired:
        return None, ""
    except OSError as e:
        return None, type(e).__name__
    said = (r.stdout.decode("utf-8", "replace").strip().splitlines() or ["FAIL\tdamaged\tno output"])[-1]
    if r.returncode == 0:
        return Path(said), ""
    kind, _, detail = said.partition("\t")[2].partition("\t")
    return None, "" if kind == "timeout" else f"{kind} {detail}".strip()


def matches(text: str, rx) -> list:
    """[(line number, the page or heading it is under, the line cut around its first match)]"""
    out, page, place = [], "", ""
    for n, line in enumerate(text.split("\n"), 1):
        head = HEADING.match(line)
        said = plain(head[1] if head else line)
        if head:
            said_page = PAGE.match(said)
            page = said if said_page else page
            place = (f"{page} > {said}" if page and not said_page else said)[:PLACE_CHARS]
        m = rx.search(said) if said else None
        if m is None:
            continue
        start = max(0, min(m.start() - LINE_CHARS // 3, len(said) - LINE_CHARS))
        cut = ("…" if start else "") + said[start:start + LINE_CHARS] + ("…" if start + LINE_CHARS < len(said) else "")
        out.append((n, "" if head else place, cut))
    return out


def search(pattern: str, paths, ignore_case=False, shown=SHOWN, names_only=False, seconds=100) -> tuple[list, int]:
    """(lines to print, how many matches). Raises re.error for a pattern that is not one."""
    rx = compiled(pattern, ignore_case)
    until = time.time() + seconds
    docs, missing, named = targets(paths)
    lines, total, without, late, failed = [f"no document here: {m}" for m in missing], 0, 0, 0, []
    listed = [p for p in docs if p not in named]
    with ThreadPoolExecutor(JOBS) as pool:
        for path, (md, why) in zip(docs, pool.map(lambda p: markdown(p, until), docs)):
            if md is None:
                if why:
                    failed.append(f"not read: {path}  {why[:120]}")
                else:
                    late += 1
                continue
            hits = matches(md.read_text(encoding="utf-8", errors="replace"), rx)
            total += len(hits)
            part = "  (read in part, its conversion ran out of time)" if cache.partial(md.parent) else ""
            if not hits and path not in named:
                without += 1
                continue
            lines.append(f"{path}  " + (f"{len(hits)} match{'es' if len(hits) > 1 else ''}" if hits else "no match") + part)
            last = None
            for n, place, said in [] if names_only else hits[:shown]:
                lines.append(f"  {n}: " + (f"[{place}] " if place and place != last else "") + said)
                last = place
            if len(hits) > shown and not names_only:
                lines.append(f"  (+{len(hits) - shown} more: -m {len(hits)})")
    if without:
        lines.append(f"no match in {without} of {len(listed)} documents")
    lines += failed[:FAILED_SHOWN] + ([f"(+{len(failed) - FAILED_SHOWN} more not read)"] if len(failed) > FAILED_SHOWN else [])
    if late:
        lines.append(f"not searched, the time ran out: {late} of {len(docs)} documents; the same command goes on from here")
    return lines, total


def clip(lines) -> str:
    out, used = [], 0
    for n, line in enumerate(lines):
        if used + len(line) + 1 > OUT_CHARS:
            out.append(f"(+{len(lines) - n} more lines cut: narrow the pattern or the files, or -l for names only)")
            break
        out.append(line)
        used += len(line) + 1
    return "\n".join(out)

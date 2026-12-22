#!/usr/bin/env python3
"""Where work in one project keeps hitting a wall, measured from its Claude Code transcripts. Standard library only.

  walls.py scan <project root> [--days N] [--top 8] [--config DIR]   ranked rows per signal; everything goes to walls.json
  walls.py show <project root> <row id>... [-n 12]                   the evidence of a row: session, line, date, excerpt;
                                                                     for churn and text, the owner messages it was changed after

Rows are candidates, not verdicts: each says what was measured, and `show` gives the places to read before believing it.

  ask     the owner typed the same request again and again: work they still start or check by hand
  churn   a code or page file changed again right after one owner message and then the next: a result the model did not get
          right, or could not judge, alone. `faults` counts the owner messages in between that sound like a complaint; the
          rest are often new wishes. `looks` counts pictures opened after changing it
  text    the same for documents and data files; ledgers and plans land here too, so read the evidence before counting one
  script  near-identical throwaway code written again: a tool that is missing
  read    a file read over and over: `again` is the part that was already read unchanged
  limit   the model said it could not see, hear, run, reach or verify something, grouped by which of these it was
  error   the same failure on several days, with the calls spent before the same kind of call worked in that turn
  wait    wall-clock time in one kind of command; `polling` is a loop or sleep that waited for something else

Each row also says how often it came up in the last 30 days of the window, and `trend`: that rate per owner message against the
rate before. Rows under 0.5 are fading: something already helped, or the work ended, so they are listed after the live ones.

Main sessions and their worktree sessions are read, subagent transcripts are not. A fork repeats its parent's records, so
each record counts once, in the earliest session. Nothing is sent anywhere: walls.json stays in <root>/.phro-project/walls/, which git ignores,
with excerpts cut to 200 characters and strings that look like secrets masked.
"""
import argparse
import collections
import datetime
import json
import os
import re
import sys
import zlib
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

HERE = str(Path(__file__).resolve().parent)
sys.path.insert(0, HERE)
from tools import transcript_dirs, when
sys.path[:] = [p for p in sys.path if p != HERE]  # worker processes inherit this path, and scripts/queue.py would hide the standard queue module they import

SHELLS = ("Bash", "PowerShell")
EDITS = ("Edit", "Write", "MultiEdit", "NotebookEdit")
EXCERPT, EVIDENCE = 200, 40
MIN_DAYS, MIN_TURNS = 3, 4
RECENT_DAYS, FADING = 30, 0.5
SIMILAR = 0.4
SKETCH = 32
KEEP_CHARS = 8000
SECRET = re.compile(r"(?i)\b(?:sk|pk|ghp|gho|xox[abp]|hf|AKIA|AIza)[-_A-Za-z0-9]{12,}|(?:password|passwd|secret|token|api[_-]?key)\s*[=:]\s*\S+|\b(?=[\w-]*\d)(?=[\w-]*[a-z])(?=[\w-]*[A-Z])[A-Za-z0-9_-]{40,}")
WRAPPED = re.compile(r"<([a-z][\w-]*)[^>]*>.*?</\1>", re.S)
INLINE = re.compile(r"<<-?\s*['\"]?(\w+)['\"]?[^\n]*\n(.*?)\n\1\b|python3? (?:-\S+ )*-c \"((?:[^\"\\]|\\.)*)\"|python3? (?:-\S+ )*-c '([^']*)'|node (?:-\S+ )*-e \"((?:[^\"\\]|\\.)*)\"", re.S)
SETUP = re.compile(r"^\s*(?:(?:cd|export|set|source)\s[^;&\n]*(?:&&|;|\n)\s*|\w+=(?:\"[^\"]*\"|'[^']*'|[^\s;]*)[;\s]\s*)+")
WRITES = re.compile(r"sed -i|write_text|write_bytes|open\([^)]*['\"][wa]b?['\"]")
FAILED = re.compile(r"Error|Exception|denied|not found|No such|cannot|failed|refused|timed out|timeout|찾을 수 없", re.I)
LIMITS = {
    "see or open": r"(?:볼|열|열어 볼|읽을|눈으로 확인할)\s*수\s*(?:는\s*|가\s*)?없|(?:화면|그림|사진|영상|모양|레이아웃)[^.\n]{0,20}확인(?:은|을)?\s*(?:하지\s*)?못|\b(?:can't|cannot|could not|couldn't|unable to) (?:see|view|open|read|render)\b",
    "hear": r"들(?:을|어 볼)\s*수\s*(?:는\s*)?없|\b(?:can't|cannot|could not|unable to) (?:hear|listen)\b",
    "run or operate": r"(?:실행|재현|설치|입력|조작|클릭|빌드|누를|돌릴)(?:할)?\s*수\s*(?:는\s*|가\s*)?없|(?:실행|재현|설치)(?:은|을|는)?\s*(?:하지\s*)?못\s*(?:했|합)|\b(?:can't|cannot|could not|couldn't|unable to) (?:run|execute|install|click|build|launch)\b",
    "reach": r"(?:접근|접속|로그인|연결|다운로드|받을)(?:할)?\s*수\s*(?:는\s*|가\s*)?없|(?:접근|접속|연결)(?:은|을|이)?\s*(?:하지\s*)?못\s*(?:했|합)|\b(?:can't|cannot|could not|couldn't|unable to) (?:access|reach|connect|log in|download)\b",
    "handed to the owner": r"직접\s*(?:확인|실행|입력|눌러|올려|열어|설치|로그인|받아)[^.\n]{0,12}(?:주세요|주셔야|하셔야)",
    "verify or measure": r"(?:확인|검증|측정|시험|테스트|비교|판단)(?:은|을|를|이|까지는)?\s*(?:하지\s*)?못\s*(?:했|합)|(?:확인|검증|측정|비교|판단|구분)할\s*수\s*(?:는\s*|가\s*)?없|미검증(?!\s*0)|\b(?:can't|cannot|could not|couldn't|unable to) (?:verify|test|measure|confirm|check)\b|\bnot verified\b",
}
LIMITS = {kind: re.compile(pattern, re.I) for kind, pattern in LIMITS.items()}
PROSE = {"md", "txt", "json", "jsonl", "tsv", "csv", "yaml", "yml", "toml", "rst"}
OWN = re.compile(r"제가|내가|저는|나는|이 환경|여기서|이 세션|못했|못 했|없었|없어서|없으니|주세요|주셔야|하셔야|아직|\b(?:I|we|this (?:session|environment|machine))\b|\bcould ?n[o']t\b|\bnot verified\b", re.I)
GO_AHEAD = re.compile(r"(?:진행|계속|그렇게|그대로|권장안|추천)[^.\n]{0,12}$|^.{0,12}$|\b(?:go ahead|continue|proceed|yes)\b[^.\n]{0,12}$", re.I)
DEFECT = re.compile(r"엉망|이상(?:해|하|함|한)|깨(?:져|지|짐|진)|잘(?:림|려|리)|겹(?:쳐|치|침)|안 ?(?:보|돼|되|맞|나와|들려)|어색|틀(?:렸|린|리)|잘못|빠(?:졌|져|진)|왜|여전히|아직도|또 |다시|부자연|느려|느리|레이아웃|줄넘김|\b(?:wrong|broken|still|again|overlap|cut off|missing|ugly|why)\b", re.I)
SENTENCE = re.compile(r"[^.!?\n]+")


def text_of(content):
    if isinstance(content, str):
        return content, 0
    blocks = [b for b in content or [] if isinstance(b, dict)]
    return "\n".join(b.get("text", "") for b in blocks if b.get("type") == "text"), sum(b.get("type") == "image" for b in blocks)


def is_owner(entry, origin):
    return not entry.get("isMeta") and not entry.get("isCompactSummary") and (origin or {"kind": "human"}).get("kind") == "human"


def read_file(job):
    path, since = job
    events, seen = [], set()
    with open(path, "rb") as lines:
        for number, raw in enumerate(lines, 1):
            if b'"message"' not in raw and b'"queued_command"' not in raw:
                continue
            try:
                e = json.loads(raw)
            except ValueError:
                continue
            uid, at = e.get("uuid"), when(e.get("timestamp"))
            if not uid or uid in seen or not at or at.timestamp() < since or e.get("isSidechain"):
                continue
            seen.add(uid)
            head = (uid, at.timestamp(), number)
            if e.get("type") == "attachment":
                a = e.get("attachment") or {}
                origin = a.get("origin")
                if a.get("type") == "queued_command" and isinstance(origin, dict) and origin.get("kind") == "human":
                    events.append((*head, "owner", text_of(a.get("prompt"))[0][:KEEP_CHARS]))
                continue
            content = (e.get("message") or {}).get("content")
            if e.get("type") == "assistant":
                for b in content if isinstance(content, list) else []:
                    if b.get("type") == "text":
                        events.append((*head, "said", b["text"][:KEEP_CHARS]))
                    elif b.get("type") == "tool_use":
                        given = b.get("input") or {}
                        kept = {k: v[:KEEP_CHARS] if isinstance(v, str) else None for k, v in given.items()}
                        events.append((*head, "call", b["id"], b["name"], kept))
            elif e.get("type") == "user":
                results = [b for b in content if isinstance(b, dict) and b.get("type") == "tool_result"] if isinstance(content, list) else []
                for b in results:
                    text, images = text_of(b.get("content"))
                    failed = bool(b.get("is_error"))
                    events.append((*head, "result", b["tool_use_id"], failed, len(text.encode("utf-8", "replace")), images, hash_text(text), text[-1500:] if failed else ""))
                if not results and is_owner(e, e.get("origin")):
                    events.append((*head, "owner", text_of(content)[0][:KEEP_CHARS]))
    return Path(path).stem, events


def hash_text(text):
    return zlib.crc32(text.encode("utf-8", "replace"))


def first_time(path):
    with open(path, "rb") as lines:
        for _, raw in zip(range(200), lines):
            found = re.search(rb'"timestamp":"([^"]+)"', raw)
            if found:
                return found.group(1).decode()
    return "9"


def sessions(root, config, days):
    since = (datetime.datetime.now(datetime.timezone.utc) - datetime.timedelta(days=days)).timestamp() if days else 0
    paths = [p for d in transcript_dirs(root, config) for p in d.glob("*.jsonl") if p.stat().st_mtime >= since]
    paths.sort(key=lambda p: (first_time(p), p.name))
    seen, kept, bytes_read = set(), [], sum(p.stat().st_size for p in paths)
    with ProcessPoolExecutor(max(1, min(12, (os.cpu_count() or 2) - 2, len(paths) or 1))) as pool:
        for name, events in pool.map(read_file, [(str(p), since) for p in paths]):
            fresh = [e for e in events if e[0] not in seen]
            seen.update(e[0] for e in fresh)
            if fresh:
                kept.append((name, fresh))
    return kept, len(paths), bytes_read


def day(at):
    return datetime.datetime.fromtimestamp(at).strftime("%Y-%m-%d")


def clip(text):
    return re.sub(r"\s+", " ", SECRET.sub("[masked]", text)).strip()[:EXCERPT]


def short(path):
    return str(path).replace("\\", "/").replace(Path.home().as_posix(), "~")


def head_of(name, given):
    if name not in SHELLS:
        return name
    command = SETUP.sub("", given.get("command") or "")
    if re.search(r"\bsleep \d|\buntil\b|\bwhile\b|Start-Sleep|--watch\b", command):
        return "polling"
    words = command.split()
    if not words:
        return name
    program = words[0].replace("\\", "/").split("/")[-1].strip("\"'()")
    if program == "timeout" and len(words) > 2:
        words, program = words[2:], words[2].split("/")[-1]
    if program == "ssh":
        host = next((w for i, w in enumerate(words[1:], 1) if not w.startswith("-") and words[i - 1] not in ("-o", "-p", "-i", "-l")), "")
        return f"ssh {host}".strip()
    second = words[1] if len(words) > 1 and re.fullmatch(r"[a-z][a-z-]*", words[1]) else ""
    return f"{program} {second}".strip()


def complaint(text):
    lines = [l.strip() for l in text.splitlines() if l.strip()]
    line = next((l for l in reversed(lines) if FAILED.search(l)), lines[-1] if lines else "")
    line = re.sub(r"</?[a-z_]+>", "", line)
    line = re.sub(r"[A-Za-z]:[\\/][^\s'\"]+|(?<![\w.])/[^\s'\":]+", "<path>", line)
    return re.sub(r"\d+", "N", re.sub(r"'[^']*'|\"[^\"]*\"", "<text>", line))[:120]


def similar_groups(texts):
    def shingles(text):
        tokens = re.findall(r"[A-Za-z_]\w+|[가-힣]+|[^\w\s]", re.sub(r"(['\"]).*?\1", "S", text))
        return {shingle_hash(tokens[i:i + 4]) for i in range(len(tokens) - 3)}
    sets = [shingles(t) for t in texts]
    parent = list(range(len(texts)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    buckets = collections.defaultdict(list)
    for i, items in enumerate(sets):
        if len(items) < 15:
            continue
        low = [None] * SKETCH
        for h in items:
            slot = h % SKETCH
            if low[slot] is None or h < low[slot]:
                low[slot] = h
        for band in range(0, SKETCH, 2):
            if None not in low[band:band + 2]:
                buckets[(band, *low[band:band + 2])].append(i)
    for members in buckets.values():
        for other in members[1:]:
            a, b = find(members[0]), find(other)
            if a != b and len(sets[members[0]] & sets[other]) >= SIMILAR * len(sets[members[0]] | sets[other]):
                parent[b] = a
    groups = collections.defaultdict(list)
    for i in range(len(texts)):
        groups[find(i)].append(i)
    return [g for g in groups.values() if len(g) > 1]


def shingle_hash(tokens):
    return zlib.crc32(" ".join(tokens).encode("utf-8", "replace"))


def row(signal, what, rank, places, shown=None, **measures):
    spread = {}
    for place in sorted(shown or places, key=lambda p: p[2]):
        spread.setdefault(place[2][:10], []).append(place)
    chosen = []
    while spread and len(chosen) < EVIDENCE:
        for key in list(spread):
            chosen.append(spread[key].pop(0))
            if not spread[key]:
                del spread[key]
    days = sorted({p[2][:10] for p in places})
    return {"signal": signal, "what": clip(what), "rank": rank, "by_day": collections.Counter(p[2][:10] for p in places), "measures": {**measures, "sessions": len({p[0] for p in places}), "days": len(days)},
            "first": days[0], "last": days[-1], "evidence": [dict(zip(("session", "line", "at", "excerpt"), p)) for p in sorted(chosen[:EVIDENCE], key=lambda p: p[2])]}


def analyse(kept):
    asks, limits, scripts = collections.defaultdict(list), collections.defaultdict(list), []
    files = collections.defaultdict(lambda: {"turns": set(), "edits": 0, "looks": 0, "places": [], "remarks": []})
    reads = collections.defaultdict(lambda: {"n": 0, "bytes": 0, "again": 0, "images": 0, "places": []})
    errors = collections.defaultdict(lambda: {"calls": 0, "open": 0, "places": []})
    waits = collections.defaultdict(lambda: {"seconds": 0, "n": 0, "places": []})
    already, owner_days = set(), collections.Counter()
    by_name = {}
    for _, events in kept:
        for e in events:
            if e[3] == "call" and e[5] in EDITS and e[6].get("file_path"):
                path = short(e[6]["file_path"])
                by_name.setdefault(path.rsplit("/", 1)[-1], set()).add(path)
    for name, events in kept:
        turn, calls, last_changed, pending, remark, changed_in = 0, {}, None, {}, None, {}
        for e in events:
            at, line, kind = e[1], e[2], e[3]
            stamp = datetime.datetime.fromtimestamp(at).strftime("%Y-%m-%d %H:%M")
            if kind == "owner":
                text = WRAPPED.sub(" ", e[4]).strip()
                if not text or text.startswith(("<", "[Request interrupted")):
                    continue
                turn += 1
                owner_days[stamp[:10]] += 1
                last_changed = None
                remark = (name, line, stamp, clip(text)) if len(text) <= 60 and not GO_AHEAD.search(text) or len(text) > 60 else None
                for tries in pending.values():
                    for key, _ in tries:
                        errors[key]["open"] += 1
                pending = {}
                key = re.sub(r"[\s.,!?~ㅋㅎ]+", "", text).lower()
                if 3 < len(key) <= 40:
                    asks[key].append((name, line, stamp, clip(text)))
            elif kind == "said":
                for sentence in SENTENCE.findall(e[4]):
                    said = next((k for k, pattern in LIMITS.items() if pattern.search(sentence)), None)
                    if said and OWN.search(sentence) and "|" not in sentence:
                        limits[said].append((name, line, stamp, clip(sentence)))
            elif kind == "call":
                calls[e[4]] = e
                given, tool = e[6], e[5]
                changed = []
                if tool in EDITS and given.get("file_path"):
                    changed = [short(given["file_path"])]
                elif tool in SHELLS:
                    command = given.get("command") or ""
                    for found in INLINE.finditer(command):
                        body = next((g for g in found.groups()[1:] if g), "")
                        if len(body) >= 200:
                            scripts.append((body, (name, turn), (name, line, stamp, clip(body))))
                    if WRITES.search(command):
                        named = set(re.findall(r"[\w.-]+\.\w{1,5}\b", command))
                        changed = [next(iter(by_name[n])) for n in named if len(by_name.get(n, ())) == 1]
                for path in changed:
                    f = files[path]
                    if (name, turn) not in f["turns"] and remark and turn - changed_in.get(path, -9) == 1:
                        f["remarks"].append(remark)
                    changed_in[path] = turn
                    f["turns"].add((name, turn))
                    f["edits"] += 1
                    f["places"].append((name, line, stamp, clip(given.get("description") or given.get("new_string") or "rewritten")))
                    last_changed = path
            elif kind == "result" and e[4] in calls:
                call = calls.pop(e[4])
                tool, given = call[5], call[6]
                head, seconds = head_of(tool, given), at - call[1]
                failed, size, images, digest = e[5], e[6], e[7], e[8]
                for tries in pending.values():
                    for item in tries:
                        item[1] += 1
                if images and last_changed:
                    files[last_changed]["looks"] += images
                if tool == "Read" and not failed:
                    path = short(given.get("file_path") or "")
                    r = reads[path]
                    r["n"] += 1
                    r["bytes"] += size
                    r["images"] += images
                    r["places"].append((name, line, stamp, f"{size // 1024} KB, {images} pictures"))
                    if (path, size, digest) in already:
                        r["again"] += size
                    already.add((path, size, digest))
                if tool in SHELLS and seconds >= 5:
                    w = waits[head]
                    w["seconds"] += seconds
                    w["n"] += 1
                    w["places"].append((name, line, stamp, f"{seconds:.0f}s {clip(SETUP.sub('', given.get('command') or ''))}"[:EXCERPT]))
                if failed:
                    key = (head, complaint(e[9]))
                    errors[key]["places"].append((name, line, stamp, clip(e[9][-400:])))
                    pending.setdefault(head, []).append([key, 0])
                else:
                    for key, spent in pending.pop(head, []):
                        errors[key]["calls"] += spent
        for tries in pending.values():
            for key, _ in tries:
                errors[key]["open"] += 1
    return {"owner_days": owner_days, "rows": [
        *ask_rows(asks), *churn_rows(files), *script_rows(scripts), *read_rows(reads), *limit_rows(limits),
        *error_rows(errors), *wait_rows(waits)]}


def distinct_days(places):
    return len({p[2][:10] for p in places})


def ask_rows(asks):
    keys = sorted(asks, key=lambda k: -len(asks[k]))
    pairs = {k: {k[i:i + 2] for i in range(len(k) - 1)} for k in keys}
    used = set()
    for key in keys:
        if key in used:
            continue
        near = [k for k in keys if k not in used and len(pairs[k] & pairs[key]) >= 0.6 * min(len(pairs[k]), len(pairs[key]))]
        used.update(near)
        places = [p for k in near for p in asks[k]]
        if distinct_days(places) >= MIN_DAYS:
            yield row("ask", asks[key][0][3], len(places), places, times=len(places), wordings=len(near))


def churn_rows(files):
    for path, f in files.items():
        again = len(f["remarks"])
        if again >= 2 and len(f["turns"]) >= MIN_TURNS:
            signal = "text" if path.rsplit(".", 1)[-1].lower() in PROSE else "churn"
            faults = [r for r in f["remarks"] if DEFECT.search(r[3])]
            yield row(signal, path, len(faults) + again / 100, f["places"], faults + [r for r in f["remarks"] if r not in faults], faults=len(faults), changed_again=again, owner_turns=len(f["turns"]), edits=f["edits"], looks=f["looks"])


def script_rows(scripts):
    for group in similar_groups([s[0] for s in scripts]):
        places = [scripts[i][2] for i in group]
        turns, size = {scripts[i][1] for i in group}, sum(len(scripts[i][0].encode("utf-8", "replace")) for i in group)
        if len(turns) >= MIN_TURNS and distinct_days(places) >= MIN_DAYS:
            yield row("script", places[0][3], size, places, times=len(group), owner_turns=len(turns), written_kb=size // 1024)


def read_rows(reads):
    for path, r in reads.items():
        if r["n"] >= MIN_TURNS and r["bytes"] + r["images"] * 4000 >= 100_000:
            yield row("read", path, r["bytes"] + r["images"] * 4000, r["places"], times=r["n"], read_kb=r["bytes"] // 1024, again_kb=r["again"] // 1024, pictures=r["images"])


def limit_rows(limits):
    for kind, places in limits.items():
        yield row("limit", kind, len(places), places, times=len(places))


def error_rows(errors):
    for (head, text), found in errors.items():
        if distinct_days(found["places"]) >= MIN_DAYS and re.search(r"[A-Za-z가-힣]{4}", text.replace("Exit code N", "").replace("<path>", "")):
            yield row("error", f"{head}: {text}", len(found["places"]) + found["calls"], found["places"], times=len(found["places"]), calls_to_recover=found["calls"], never_worked_again=found["open"])


def wait_rows(waits):
    for head, w in waits.items():
        if w["seconds"] >= 1800 and distinct_days(w["places"]) >= MIN_DAYS:
            yield row("wait", head, w["seconds"], w["places"], times=w["n"], hours=round(w["seconds"] / 3600, 1))


def add_trend(rows, owner_days, cut):
    recent_messages = sum(n for d, n in owner_days.items() if d > cut)
    earlier_messages = sum(owner_days.values()) - recent_messages
    for r in rows:
        by_day = r.pop("by_day")
        recent = sum(n for d, n in by_day.items() if d > cut)
        earlier = sum(by_day.values()) - recent
        r["measures"]["last_30d"] = recent
        trend = (recent / recent_messages) / (earlier / earlier_messages) if recent_messages and earlier else None
        r["fading"] = trend is not None and trend < FADING
        if trend is not None:
            r["measures"]["trend"] = round(trend, 2)


def scan(root, config, days, top):
    kept, count, size = sessions(root, config, days)
    if not kept:
        sys.exit(f"FAILED\tno transcripts of {root} under {config / 'projects'}: pass the folder its sessions were opened in")
    result = analyse(kept)
    numbers = collections.Counter()
    stamps = [e[1] for _, events in kept for e in events]
    owner_days = result.pop("owner_days")
    result["owner_messages"] = sum(owner_days.values())
    add_trend(result["rows"], owner_days, day(max(stamps) - RECENT_DAYS * 86400))
    result["rows"].sort(key=lambda r: (r["signal"], r["fading"], -r["rank"]))
    for r in result["rows"]:
        numbers[r["signal"]] += 1
        r["id"] = f"{r['signal']}-{numbers[r['signal']]}"
    result |= {"root": str(root), "files": count, "read_mb": size // 2**20, "records": len(stamps), "from": day(min(stamps)), "to": day(max(stamps))}
    out = root / ".phro-project/walls/walls.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    (out.parent / ".gitignore").write_text("*\n", encoding="utf-8")
    out.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"SCANNED\t{count} transcripts, {size // 2**20} MB, {len(stamps)} records once forks are merged, {result['owner_messages']} owner messages, {result['from']} to {result['to']}")
    for signal in ("ask", "churn", "text", "script", "read", "limit", "error", "wait"):
        rows = [r for r in result["rows"] if r["signal"] == signal]
        for r in rows[:top]:
            print("\t".join([r["id"], ", ".join(f"{k} {v}" for k, v in r["measures"].items()), r["what"][-110:] if signal in ("churn", "text", "read") else r["what"][:110]]))
        if len(rows) > top:
            print(f"  and {len(rows) - top} more {signal} rows in the file, {sum(r['fading'] for r in rows[top:])} of them fading")
    print(f"WROTE\t{out.as_posix()}")


def show(root, ids, places):
    path = root / ".phro-project/walls/walls.json"
    if not path.is_file():
        sys.exit(f"FAILED\tno {path.as_posix()}: run scan first")
    rows = {r["id"]: r for r in json.loads(path.read_text(encoding="utf-8"))["rows"]}
    for wanted in ids:
        r = rows.get(wanted)
        if not r:
            print(f"MISSING\t{wanted}")
            continue
        print(f"{r['id']}\t{r['what']}\t" + ", ".join(f"{k} {v}" for k, v in r["measures"].items()) + f"\t{r['first']} to {r['last']}")
        step = max(1, len(r["evidence"]) / places)
        for p in [r["evidence"][int(i * step)] for i in range(min(places, len(r["evidence"])))]:
            print(f"  {p['session'][:8]}:{p['line']}\t{p['at']}\t{p['excerpt']}")


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("scan")
    p.add_argument("root", type=Path)
    p.add_argument("--days", type=int, default=0, help="only the last N days; everything when left out")
    p.add_argument("--top", type=int, default=8, help="rows printed per signal")
    p.add_argument("--config", type=Path, default=Path(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude"))
    p = sub.add_parser("show")
    p.add_argument("root", type=Path)
    p.add_argument("ids", nargs="+")
    p.add_argument("-n", type=int, default=12, help="places shown per row, spread over its days; walls.json keeps up to 40")
    a = parser.parse_args()
    root = a.root.resolve()
    if a.command == "scan":
        scan(root, a.config.resolve(), a.days, a.top)
    else:
        show(root, a.ids, a.n)


if __name__ == "__main__":
    main()

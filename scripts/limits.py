#!/usr/bin/env python3
"""List every line in a project's documents and agent context that can hold an agent back, and hold a run to judging each one.

  limits.py scan <root>            write limits.tsv, print counts: closed, ban, ask, cap and model lines per tier
  limits.py check <root>           every line has a verdict
  limits.py check <root> --final   also: no question is open, and what was to go or change is gone

Read: every document of the project's own (superseded and outside code of the ledger left out), every file agents read, and the
places outside the project (`outside.py places`), through their drafts when there are any. Tiers: `context` an agent reads it
to work here, `linked` a context file names it, `other` the rest. `ask`, `cap` and `model` lines are listed for `context` only.
A row is a candidate, not a verdict. `quoted` marks a line under `>`, which usually holds the user's words.

limits.tsv: id, tier, kind, quoted, file:line, text. Verdicts go to verdicts.tsv beside it, one per line: <id>, verdict, reason,
tab separated; for the `other` tier a file's path, or a folder's ending in `/`, in place of the id judges all its lines. The id leaves paths out, so a verdict
survives a move, and the same sentence in two files is judged once.
"""
import argparse
import collections
import json
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import outside
import places
import restructure

KINDS = (
    ("closed", re.compile(r"닫았|닫혔|닫힌 (?:채|축|실험)|불가능|할 수 없|안 (?:된다|됨|돼)|효과 ?없|보류|폐기|기각|포기|\b(?:ruled out|dead end|impossible|cannot|can't|does(?: not|n't) work|did(?: not|n't) help|not possible|not worth|infeasible|abandoned|gave up)\b", re.I)),
    ("ban", re.compile(r"금지|말 것|쓰지 않|건드리지|\w지(?:는|도|를)? ?(?:않는다|않도록|않기|않을 것|않습니다|말(?:고|라|자|아|아야|아라|것)?(?!\w)|마(?:라|세요|십시오|시오)?(?!\w))|(?<!\w)안 (?:한다|만든다|쓴다|넣는다|함|씀)(?!\w)|\b(?:never|must not|do not|don't|not allowed|forbidden|prohibited|off.limits|avoid)\b", re.I)),
    ("ask", re.compile(r"승인 ?(?:없|받|후|전)|허락|먼저 (?:묻|물어)|\b(?:ask (?:first|before|the user)|without (?:approval|asking|permission)|(?:needs?|requires?|wait for) (?:approval|the user|permission)|only (?:when|if) the user)\b", re.I)),
    ("cap", re.compile(r"최대 ?\d|\d+ ?(?:개|줄|회|번|자|분|시간|파일)(?:까지|만| ?이하| ?이내)|\b(?:at most|no more than|up to|max(?:imum)?(?: of)?|limit(?:ed)? (?:of|to)) \d", re.I)),
    ("model", re.compile(r"\b(?:opus|sonnet|haiku|fable|claude|gpt|gemini|codex|llama|qwen)[- ]?\d", re.I)),
)
CONTEXT_ONLY = {"ask", "cap", "model"}
STAY, GO, OPEN = {"keep"}, {"delete", "enforce", "merge", "fix", "convert"}, {"ask"}
PATHS = re.compile(r"[\w.\-~$:{}]*(?:[\\/]+[\w.\-*]+)+[\\/]?")


def folder_of(root):
    return places.home_of(root) / outside.HOME


def ident(text):
    return restructure.sha(re.sub(r"\W+", " ", PATHS.sub("", text)).strip().lower().encode("utf-8"))[:10]


def ledger_of(root):
    try:
        data = json.loads((root / "docs/core/units.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return [], []
    skipped = data.get("legacy", []) + [p for u in data.get("units", {}).values() if u.get("outside") for p in u.get("paths", [])]
    return skipped, data.get("context", [])


def texts(root):
    """(tier, name, text) of every file to read."""
    skipped, listed = ledger_of(root)
    inside, context, wanted = {}, set(), []
    for rel in restructure.project_files(root):
        agent = restructure.agent_text(rel) or any(restructure.claims(p, rel) for p in listed)
        suffix = Path(rel).suffix.lower()
        if any(restructure.claims(p, rel) for p in skipped) or not (suffix in restructure.DOC or agent and suffix in restructure.TEXT):
            continue
        wanted.append(rel)
        context |= {rel} if agent else set()
    with ThreadPoolExecutor(16) as pool:
        for rel, text in zip(wanted, pool.map(lambda rel: places.read(root / rel), wanted)):
            if text is not None and len(text) <= restructure.MAX_READ:
                inside[rel] = text
    away = {}
    desk = outside.Desk(root)
    for key, _, _, path in desk.found():
        text = desk.text(key, path)
        if text is not None:
            away[key] = text
    named = set()
    for text in [inside[rel] for rel in context & inside.keys()] + list(away.values()):
        named |= {re.sub(r"[\\/]+", "/", token).rstrip("./").removeprefix("./") for token in re.findall(r"[\w.\-\\/]+", text)}
    for rel, text in inside.items():
        yield "context" if rel in context else "linked" if rel in named else "other", rel, text
    for key, text in away.items():
        yield "context", key, text


def rows_of(root):
    out = []
    for tier, name, text in texts(root):
        for number, line in enumerate(text.splitlines(), 1):
            kinds = [kind for kind, rx in KINDS if (tier == "context" or kind not in CONTEXT_ONLY) and rx.search(line)]
            if kinds:
                clean = " ".join(line.split())
                out.append([ident(clean), tier, "+".join(kinds), "quoted" if clean.startswith(">") else "-", f"{name}:{number}", clean[:240]])
    return sorted(out, key=lambda r: (("context", "linked", "other").index(r[1]), r[4].rsplit(":", 1)[0], int(r[4].rsplit(":", 1)[1])))


def command_scan(args):
    root = Path(args.root).resolve()
    rows, base = rows_of(root), folder_of(root)
    base.mkdir(parents=True, exist_ok=True)
    (base / ".gitignore").write_bytes(b"*\n")
    (base / "limits.tsv").write_text("".join("\t".join(r) + "\n" for r in rows), encoding="utf-8", newline="\n")
    print("TIER\tlines\tto judge\tfiles\tkinds")
    for tier in ("context", "linked", "other"):
        mine = [r for r in rows if r[1] == tier]
        kinds = collections.Counter(k for r in mine for k in r[2].split("+"))
        print(f"{tier}\t{len(mine)}\t{len({r[0] for r in mine})}\t{len({r[4].rsplit(':', 1)[0] for r in mine})}\t" + ", ".join(f"{k} {n}" for k, n in kinds.most_common()))
    where = collections.Counter("/".join(r[4].split("/")[:-1][:3]) + "/" for r in rows if r[1] == "other" and "/" in r[4])
    for name, n in where.most_common(12):
        print(f"other in\t{n}\t{name}")
    print(f"LIMITS\t{(base / 'limits.tsv').as_posix()}")
    return 0


def command_check(args):
    root = Path(args.root).resolve()
    source, verdicts, bad = folder_of(root) / "verdicts.tsv", {}, []
    for number, line in enumerate((places.read(source) or "").splitlines(), 1):
        if line.strip():
            cells = [c.strip() for c in line.split("\t")]
            if len(cells) < 3 or cells[1] not in STAY | GO | OPEN or not cells[2]:
                bad.append(f"{number}\t{line[:80]}")
            else:
                verdicts[cells[0]] = cells[1]
    unjudged, still = [], []
    for ident_, tier, _, _, where, _ in rows_of(root):
        said = verdicts.get(ident_)
        name = where.rsplit(":", 1)[0]
        if not said and tier == "other":
            said = next((verdicts[p] for p in sorted(verdicts, key=len, reverse=True) if name == p or p.endswith("/") and name.startswith(p)), None)
        if not said:
            unjudged.append(f"{ident_}\t{tier}\t{where}")
        elif said in GO:
            still.append(f"{ident_}\t{said}\t{where}")
    groups = [("bad-line", bad), ("unjudged", unjudged)]
    if args.final:
        groups += [("open", [k for k, v in verdicts.items() if v in OPEN]), ("still-there", still)]
    print("VERDICTS\t" + (", ".join(f"{k} {n}" for k, n in collections.Counter(verdicts.values()).most_common()) or "none"))
    for kind, rows in groups:
        outside.show(kind, rows, args.limit)
    return 1 if any(rows for _, rows in groups) else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("scan", "check"):
        p = sub.add_parser(name)
        p.add_argument("root")
        p.add_argument("--limit", type=int, default=40)
        if name == "check":
            p.add_argument("--final", action="store_true")
    args = parser.parse_args()
    sys.exit(command_scan(args) if args.command == "scan" else command_check(args))


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""The record of one thing the creator skill builds, and the three claims it never takes on word: that something was
tried, that an output changed, and that the result works.

  creator.py open <root> <name> --kind ability|fact|structure --problem "<text>" [--ordered "<the owner's words>"]
        start a record and print what earlier records already tried; with only <root> <name>, print that record.
        --ordered: the owner asked for it to exist. Only the owner stops it, and refute-1 attacks the design, not the need
  creator.py open <root> <name> --better "<axis>; <axis>"
        the owner asked for something better than what exists, on these axes; also given with --kind, or later to add one.
        `done` then wants a comparison won on every axis
  creator.py hold <root> <name> <input>...
        keep half of the inputs (chosen by a hash of their names) unopened for that comparison, and print the half to build on
  creator.py compare <root> <name> --against "<the strongest tool, its version>" -- <command with {input}>
        run the command on every held input, once: it runs both tools and prints, per axis, `WIN`, `TIE` or `LOSE`, a tab,
        the axis, a tab and both numbers. An axis is won with more wins than losses. The inputs count as opened afterwards,
        so after a loss the next comparison needs new ones
  creator.py attempt <root> <name> --approach "<principle>" --by "<tool or model>" --again-when "<fact>" -- <command>
        run one attempt that did not get there and keep what it printed; the fact is what could make it work
  creator.py changed <root> <name> --before -- <command>     run the command and keep its output, before a fix
  creator.py changed <root> <name>                           run the same command after the fix: exit 1 when nothing changed
  creator.py done <root> <name> --good <path>... --bad <path>... -- <grader with {input}>
        run the grader on every input: each good one must pass and each bad one must fail
  creator.py done <root> <name> --not-built "<reason>" --why solved|faded|blocked|stopped --again-when "<fact>"
        close it without building; the fact is what would make it worth building. blocked: needs 3 attempts on different
        approaches. stopped: the owner's decision, with their words as the reason, and the only way to close an ordered one

Everything stays in <root>/.phro-project/creator/<name>/, which git ignores: record.json, notes.md with the dead ends (each with
the month and an `again when:`, or the record does not close), and the
refuter's refute-1*.md (before building) and refute-2*.md (after), each with a line `VERDICT: HOLDS`, `WEAKENED` or `REFUTED`.
A grader prints `PASS`, or `FAIL` with what is wrong, as its last line; anything else counts as a broken grader, since a crash
is not a failed input. Commands run in <root> without a shell.
"""
import argparse
import datetime
import difflib
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

ATTEMPTS = 3
HELD = 3
NOTES = "# {name}\n\n## Facts\n\nEach with how it was observed.\n\n## Dead ends\n\n"
MONTH = re.compile(r"(?<!\d)20\d\d[-./]\d{1,2}(?!\d)|(?<!\d)20\d\d년 \d{1,2}월")
AGAIN = re.compile(r"(?:again when|재검토 조건)\s*[:：]\s*\S", re.I)
OUTCOME = re.compile(r"^(WIN|TIE|LOSE)\t([^\t\n]+)(?:\t(.*))?$", re.M)
VERDICT = re.compile(r"^\W*VERDICT\W+(HOLDS|WEAKENED|REFUTED)\b", re.M)


def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def stop(text):
    print(text)
    raise SystemExit(1)


def base(root):
    return Path(root) / ".phro-project/creator"


def load(folder):
    try:
        return json.loads((folder / "record.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        stop(f"NO RECORD\t{folder.name}\trun `open` with --kind and --problem first")


def save(folder, record):
    temp = folder / "record.json.tmp"
    temp.write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    temp.replace(folder / "record.json")


def dead_ends(folder):
    try:
        notes = (folder / "notes.md").read_text(encoding="utf-8")
    except FileNotFoundError:
        return ""
    return notes.partition("## Dead ends")[2].partition("\n## ")[0].strip()


def bare_dead_ends(folder):
    ends = re.split(r"\n(?=[-*] )", dead_ends(folder))
    return [end.splitlines()[0][:120] for end in ends if end and not (MONTH.search(end) and AGAIN.search(end))]


def words(text):
    return {w[:2] if "가" <= w[0] <= "힣" else w for w in re.findall(r"[a-z0-9_]{3,}|[가-힣]{2,}", text.lower())}


def show(folder, record):
    print(f"{record['status'].upper()}\t{record['name']}\t{record['kind']}\t{record['problem']}")
    if record.get("ordered"):
        print(f"  ordered by the owner: {record['ordered']}")
    if record.get("better"):
        print(f"  must be better on: {'; '.join(record['better'])}")
    if record.get("reason"):
        print(f"  not built, {record.get('closed', '')[:7]}: {record['reason']} (again when: {record.get('again_when') or 'not recorded, so test it afresh'})")
    for line in dead_ends(folder).splitlines():
        print(f"  dead end: {line}")
    for t in record.get("attempts", []):
        last = (t["out"].strip() or t["err"].strip()).splitlines()[-1][:160]
        print(f"  attempt, {t['at'][:7]}, {t['by']}: {t['approach']} -> exit {t['code']}, {last} (again when: {t['again_when']})")


def axes(text):
    return list(dict.fromkeys(" ".join(x.split()).casefold() for x in (text or "").split(";") if x.strip()))


def open_(a):
    folder = base(a.root) / a.name
    if (folder / "record.json").exists():
        if a.problem or a.kind:
            stop(f"EXISTS\t{a.name}\topen it without --kind and --problem, or choose another name")
        record = load(folder)
        if a.better:
            if record["status"] != "open":
                stop(f"CLOSED\t{a.name}\talready {record['status']}")
            record["better"] = list(dict.fromkeys(record.get("better", []) + axes(a.better)))
            save(folder, record)
        return show(folder, record)
    if not a.problem or not a.kind:
        stop(f"NO RECORD\t{a.name}\tgive --kind and --problem to start it")
    mine = words(a.name + " " + a.problem)
    earlier = [(len(mine & words(r["name"] + " " + r["problem"])), p.parent, r)
               for p in sorted(base(a.root).glob("*/record.json")) for r in [load(p.parent)]]
    folder.mkdir(parents=True, exist_ok=True)
    (base(a.root) / ".gitignore").write_text("*\n", encoding="utf-8")
    if not (folder / "notes.md").exists():
        (folder / "notes.md").write_text(NOTES.format(name=a.name), encoding="utf-8")
    save(folder, {"name": a.name, "kind": a.kind, "problem": a.problem, "opened": now(), "status": "open", "changes": [],
                  **({"ordered": a.ordered} if a.ordered else {}), **({"better": axes(a.better)} if axes(a.better) else {})})
    print(f"OPENED\t{folder}")
    close = sorted((e for e in earlier if e[0]), key=lambda e: -e[0])
    if close:
        print(f"EARLIER\t{len(close)} records share words with this one. What failed or was not built then forbids nothing: when its condition holds, or a newer model, tool or method is at hand, try it again")
    for _, where, record in close[:5]:
        show(where, record)


def run(command, root, seconds):
    program = shutil.which(command[0], path=None) or command[0]
    try:
        done = subprocess.run([program, *command[1:]], cwd=root, capture_output=True, stdin=subprocess.DEVNULL, timeout=seconds)
    except FileNotFoundError:
        stop(f"NOT FOUND\t{command[0]}\tname a program on PATH or give its full path")
    except subprocess.TimeoutExpired:
        stop(f"TIMEOUT\t{seconds} s\traise --timeout or use a smaller input")
    out, err = (b.decode("utf-8", "replace").replace("\r\n", "\n") for b in (done.stdout, done.stderr))
    return {"code": done.returncode, "out": out, "err": err}


def approaches(record):
    tried = record.get("attempts", [])
    return min(len({" ".join(sorted(words(t["approach"]))) for t in tried}), len({tuple(t["command"]) for t in tried}))


def attempt(a, command):
    folder = base(a.root) / a.name
    record = load(folder)
    if not command:
        stop("NO COMMAND\tgive it after --: an attempt is something that ran, and reading that it cannot work is not one")
    for flag, value in (("--approach", a.approach), ("--by", a.by), ("--again-when", a.again_when)):
        if not (value or "").strip():
            stop(f"MISSING\t{flag}")
    result = run(command, a.root, a.timeout)
    if not result["out"].strip() and not result["err"].strip():
        stop("SILENT\tthe command prints nothing: print what it got and what was missing")
    record.setdefault("attempts", []).append({"approach": a.approach, "by": a.by, "again_when": a.again_when, "at": now(), "command": command,
                                              "code": result["code"], "out": result["out"][-4000:], "err": result["err"][-4000:]})
    save(folder, record)
    count = approaches(record)
    print(f"ATTEMPT\t{count} different of {ATTEMPTS}\texit {result['code']}\tname the next one, on another principle")


def changed(a, command):
    folder = base(a.root) / a.name
    record = load(folder)
    if a.before:
        if not command:
            stop("NO COMMAND\tgive it after --")
        first, again = run(command, a.root, a.timeout), run(command, a.root, a.timeout)
        if first != again:
            stop("UNSTABLE\ttwo runs before the fix already differ, so a difference would prove nothing: print only what the fix should change")
        if not first["out"].strip() and not first["err"].strip():
            stop("SILENT\tthe command prints nothing: print what the fix should change")
        record["before"] = {"command": command, "at": now(), **first}
        save(folder, record)
        return print(f"KEPT\texit {first['code']}, {len(first['out'].splitlines())} lines\tmake the fix, then run `changed {a.root} {a.name}`")
    if command:
        stop("COMMAND GIVEN\tthe kept command is run again; to change it, start over with --before")
    if not record.get("before"):
        stop("NO BEFORE\trun it with --before ahead of the fix")
    old = record["before"]
    new = run(old["command"], a.root, a.timeout)
    same = all(old[k] == new[k] for k in ("code", "out", "err"))
    record["changes"].append({"command": old["command"], "at": now(), "changed": not same})
    save(folder, record)
    if same:
        stop("SAME\tthe output did not change, so this was not the cause or the fix did not reach it: test that belief before blaming the tool")
    lines = [x for x in difflib.unified_diff((old["out"] + old["err"]).splitlines(), (new["out"] + new["err"]).splitlines(), lineterm="", n=0) if x[:2] not in ("--", "++", "@@")]
    print(f"CHANGED\texit {old['code']} -> {new['code']}, {len(lines)} lines differ\tthis shows a difference, not that it is right")
    print("\n".join(x[:200] for x in lines[:12]))


def verdict(folder, stage):
    files = sorted(folder.glob(f"refute-{stage}*.md"), key=lambda p: p.stat().st_mtime_ns)
    if not files:
        stop(f"NOT REFUTED\trefute-{stage}.md is missing\tspawn the refuter {'before' if stage == 1 else 'after'} building and have it write that file")
    found = VERDICT.findall(files[-1].read_text(encoding="utf-8"))
    if not found:
        stop(f"NO VERDICT\t{files[-1].name}\tit needs a line `VERDICT: HOLDS`, `WEAKENED` or `REFUTED`")
    if found[-1] == "REFUTED":
        stop(f"REFUTED\t{files[-1].name}\tchange the conclusion or the work, then have it refuted again")
    return found[-1]


def digest(path):
    total = hashlib.sha256()
    for f in sorted(p for p in path.rglob("*") if p.is_file()) if path.is_dir() else [path]:
        total.update(f.relative_to(path).as_posix().encode() + b"\0" + f.read_bytes())
    return total.hexdigest()


def grade(command, path, a):
    result = run([part.replace("{input}", str(path)) for part in command], a.root, a.timeout)
    last = (result["out"].strip().splitlines() or [""])[-1]
    found = re.match(r"(PASS|FAIL)\b", last)
    if not found:
        stop(f"GRADER BROKEN\t{path}\texit {result['code']}, last line is neither PASS nor FAIL: {(last or result['err'].strip()[-200:])[:200]!r}")
    return found[1], last[:200]


def hold(a, command):
    folder = base(a.root) / a.name
    record = load(folder)
    held = record.setdefault("held", [])
    known, fresh = {h["sha256"] for h in held}, {}
    for given in a.inputs:
        path = (Path(a.root) / given).resolve()
        if not path.exists():
            stop(f"NOT FOUND\t{path}")
        total = digest(path)
        if total in known:
            stop(f"KNOWN\t{path}\tit was given to `hold` before: give only new inputs")
        fresh.setdefault(total, path)
    if len(fresh) < 2 * HELD:
        stop(f"TOO FEW\t{len(fresh)} different inputs\tgive at least {2 * HELD}, since half is held and {HELD} is the least a comparison counts")
    order = sorted(fresh.items(), key=lambda e: hashlib.sha256(e[1].name.encode()).hexdigest())
    cut = len(order) // 2
    held += [{"input": str(path), "sha256": total, "at": now(), "opened": None} for total, path in order[:cut]]
    held += [{"input": str(path), "sha256": total, "at": now(), "opened": "to build on"} for total, path in order[cut:]]
    save(folder, record)
    for _, path in order[cut:]:
        print(f"BUILD ON\t{path}")
    print(f"HELD\t{cut} of {len(order)}\tlisted in record.json: open none of them before `compare`")


def compare(a, command):
    folder = base(a.root) / a.name
    record = load(folder)
    wanted = record.get("better")
    if not wanted:
        stop(f"NO AXES\tname what must be better first: open {a.root} {a.name} --better \"<axis>; <axis>\"")
    if not (a.against or "").strip():
        stop("MISSING\t--against")
    if not any("{input}" in part for part in command):
        stop("NO COMMAND\tgive it after --, with {input} in it: it runs both tools on that input")
    held = [h for h in record.get("held", []) if not h["opened"]]
    if len(held) < HELD:
        stop(f"NOT HELD\t{len(held)} unopened inputs\tgive {2 * HELD} or more new ones to `hold`")
    ran = [part for t in (*record.get("attempts", []), *record["changes"], record.get("before") or {"command": []}) for part in t["command"]]
    tally, rows = {x: {"WIN": 0, "TIE": 0, "LOSE": 0} for x in wanted}, []
    for h in held:
        path = Path(h["input"])
        if not path.exists() or digest(path) != h["sha256"]:
            stop(f"NOT THE SAME\t{path}\tit is gone or changed since `hold`")
        if any(path.name in part for part in ran):
            stop(f"OPENED\t{path}\ta recorded run already used it, so it proves nothing")
    for h in held:
        result = run([part.replace("{input}", h["input"]) for part in command], a.root, a.timeout)
        said = {" ".join(x.split()).casefold(): (word, numbers.strip()) for word, x, numbers in OUTCOME.findall(result["out"])}
        lack = [x for x in wanted if x not in said]
        if lack:
            stop(f"COMPARISON BROKEN\t{h['input']}\texit {result['code']}, no WIN, TIE or LOSE line for: {'; '.join(lack)}")
        for x in wanted:
            tally[x][said[x][0]] += 1
            rows.append({"input": h["input"], "axis": x, "said": said[x][0], "numbers": said[x][1][:200]})
    for h in held:
        h["opened"] = now()
    won = all(t["WIN"] > t["LOSE"] for t in tally.values())
    record.setdefault("comparisons", []).append({"against": a.against, "command": command, "at": now(), "won": won, "tally": tally, "rows": rows})
    save(folder, record)
    for r in rows:
        print(f"{r['said']}\t{r['axis']}\t{Path(r['input']).name}\t{r['numbers']}")
    for x, t in tally.items():
        print(f"{'BETTER' if t['WIN'] > t['LOSE'] else 'NOT BETTER'}\t{x}\t{t['WIN']} won, {t['TIE']} even, {t['LOSE']} lost against {a.against}")
    if not won:
        stop("NOT WON\tthese inputs are opened now: learn from them, then `hold` new ones and compare again")


def compared(record):
    if not record.get("better"):
        return None
    last = (record.get("comparisons") or [None])[-1]
    if not last or set(record["better"]) - set(last["tally"]):
        stop(f"NOT COMPARED\tit must be better on: {'; '.join(record['better'])}\trun `hold` and `compare` against the strongest tool")
    if not last["won"]:
        stop(f"NOT WON\tthe last comparison, against {last['against']}, was not won on every axis\t`hold` new inputs and compare again")
    return last["against"]


def done(a, command):
    folder = base(a.root) / a.name
    record = load(folder)
    if record["status"] != "open":
        stop(f"CLOSED\t{a.name}\talready {record['status']}")
    bare = bare_dead_ends(folder)
    if bare:
        stop("\n".join(f"BARE DEAD END\t{end}\tadd what was tried with which model or tool, the month as 2026-12, and `again when: <fact>`" for end in bare))
    if a.not_built:
        if command or a.good or a.bad:
            stop("BOTH GIVEN\t--not-built takes no grader")
        if not (a.again_when or "").strip():
            stop("NO CONDITION\tgive --again-when, the fact that would make it worth building")
        if not a.why:
            stop("NO KIND\tgive --why solved, faded, blocked or stopped")
        if record.get("ordered") and a.why != "stopped":
            stop(f"ORDERED\t{record['ordered']}\tonly the owner stops it: go on with the next approach, or show them what was tried and close with --why stopped and their words")
        if a.why == "blocked" and approaches(record) < ATTEMPTS:
            stop(f"NOT YET\t{approaches(record)} of {ATTEMPTS} different attempts\trun the next one with `attempt`, on another principle; what a source says cannot be done is not an attempt")
        first = "owner" if a.why == "stopped" else verdict(folder, 1)
        record.update(status="not built", why=a.why, reason=a.not_built, again_when=a.again_when, closed=now(), refuted=[first])
        save(folder, record)
        return print(f"NOT BUILT\t{a.name}\t{a.not_built}")
    if not a.good or not a.bad or not any("{input}" in part for part in command):
        stop("GRADER MISSING\tgive --good, --bad and, after --, a grader command with {input} in it")
    rival = compared(record)
    first, second = verdict(folder, 1), verdict(folder, 2)
    inputs = [(kind, (Path(a.root) / p).resolve()) for kind, given in (("good", a.good), ("bad", a.bad)) for p in given]
    for _, path in inputs:
        if not path.exists():
            stop(f"NOT FOUND\t{path}")
    sums = {path: digest(path) for _, path in inputs}
    good = {sums[path] for kind, path in inputs if kind == "good"}
    for kind, path in inputs:
        if kind == "bad" and sums[path] in good:
            stop(f"NOT BROKEN\t{path}\tit is the same as a good input")
    graded, wrong = [], 0
    for kind, path in inputs:
        got, last = grade(command, path, a)
        right = got == ("PASS" if kind == "good" else "FAIL")
        wrong += not right
        graded.append({"input": str(path), "sha256": sums[path], "kind": kind, "said": last})
        print(f"{'ok' if right else 'WRONG'}\t{kind}\t{path.name}\t{last}")
    if wrong:
        stop(f"NOT DONE\t{wrong} of {len(inputs)} inputs graded wrong\ta good one that fails is a fault in the work; a bad one that passes is a grader that sees nothing")
    record.update(status="done", closed=now(), grader=command, graded=graded, refuted=[first, second])
    save(folder, record)
    print(f"DONE\t{a.name}\t{len(inputs)} inputs graded right; refuter: {first}, {second}")
    if rival:
        print(f"  better than {rival} on: {'; '.join(record['better'])}, on inputs held back from the build")
    if record.get("ordered"):
        print(f"  built on the owner's word: {record['ordered']}")


def main():
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8")
    given, command = sys.argv[1:], []
    if "--" in given:
        at = given.index("--")
        given, command = given[:at], given[at + 1:]
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    subs = parser.add_subparsers(dest="do", required=True)
    for name in ("open", "hold", "compare", "attempt", "changed", "done"):
        p = subs.add_parser(name)
        p.add_argument("root")
        p.add_argument("name")
        if name == "open":
            p.add_argument("--kind", choices=("ability", "fact", "structure"))
            p.add_argument("--problem")
            p.add_argument("--ordered")
            p.add_argument("--better")
        else:
            p.add_argument("--timeout", type=int, default=600)
        if name == "hold":
            p.add_argument("inputs", nargs="+")
        if name == "compare":
            p.add_argument("--against")
        if name == "attempt":
            p.add_argument("--approach")
            p.add_argument("--by")
        if name in ("attempt", "done"):
            p.add_argument("--again-when")
        if name == "changed":
            p.add_argument("--before", action="store_true")
        if name == "done":
            p.add_argument("--good", nargs="+", default=[])
            p.add_argument("--bad", nargs="+", default=[])
            p.add_argument("--not-built")
            p.add_argument("--why", choices=("solved", "faded", "blocked", "stopped"))
    a = parser.parse_args(given)
    if not Path(a.root).is_dir():
        stop(f"NOT FOUND\t{a.root}\tgive the project root")
    if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", a.name):
        stop(f"BAD NAME\t{a.name}\tuse lowercase letters, digits and hyphens")
    if a.do == "open":
        open_(a)
    else:
        {"hold": hold, "compare": compare, "attempt": attempt, "changed": changed, "done": done}[a.do](a, command)


if __name__ == "__main__":
    main()

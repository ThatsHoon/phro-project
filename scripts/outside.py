#!/usr/bin/env python3
"""Carry a finished move into what the branch does not hold: the project's plugin copy, memory, scheduled tasks, work queue and local settings.

  outside.py places <root>                                       those places, and how many of their files name project paths
  outside.py draft <root> [--from <worktree>[=<folder>]] [--at P]
                                                                 copy their files to context-after/ with the moved paths rewritten
  outside.py check <root>                                        what the drafts still get wrong, or the real files once applied
  outside.py apply <root>                                        after the merge: write the drafts, keeping a copy of each file
  outside.py restore <root> <stamp>                              put back what that apply changed

Of the queue, tickets and paused notes follow; the trail stays as it was written, since it says what was true then.
Nothing outside the branch changes before `apply`, which refuses until the moved files are at their new paths in <root>.
`--from` names a folder `restructure.py apply` ran in; `=<folder>` says where a nested repository sits in the project.
`--at` adds a folder or file nobody could find by itself, such as a server script. Drafts are plain files: edit or delete one,
or add one, and `apply` does the same to the real file. Prints paths and counts, never file contents.

Rows: `left` a moved path still in its old form; `unsure` a line to read, with the reason; `sessions` the Claude folder of a
subfolder that moved; `conflict` a file that changed at both ends since the draft.
"""
import argparse
import importlib.util
import json
import re
import shutil
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import places
import restructure
from restructure import mapper, sha

HOME = ".phro-project/reconstruction"
PLUGIN = re.compile(r"(?:\$\{?CLAUDE_PLUGIN_ROOT\}?|%CLAUDE_PLUGIN_ROOT%)$")
PROJECT = re.compile(r"(?:\$\{?CLAUDE_PROJECT_DIR\}?|%CLAUDE_PROJECT_DIR%|\$env:CLAUDE_PROJECT_DIR)$")
VARIABLE = r"\$\{\w+\}|\$env:\w+|\$\w+|%\w+%"
PART = r"[\w.\-*?\[\]+@()]+"
PARTICLE = re.compile(r"\.[A-Za-z0-9]+([가-힣]+)$")
QUOTED_NAME = re.compile(r"""(["'`])([\w.\-]+)\1""")


class Moves:
    """Every phase's moves as one map from the project's first layout to its last."""

    def __init__(self, phases):
        self.steps = [(p["folder"], mapper(p["moves"])) for p in phases]
        self.files = set()
        for folder in {p["folder"] for p in phases}:
            first = next(p for p in phases if p["folder"] == folder)
            self.files |= {f"{folder}/{f}" if folder else f for f in first["files"]}
        self.dirs = folders(self.files)
        self.after = {self.to(f) for f in self.files}
        self.after_dirs = folders(self.after)
        spaced = sorted({(f"{p['folder']}/" if p["folder"] else "") + old for p in phases for old in p["moves"] if re.search(r"[^\w.\-/]", old)}, key=len, reverse=True)
        names = "|".join(r"[\\/]+".join(map(re.escape, s.split("/"))) for s in spaced)
        self.path = rf"(?:{names + '|' if names else ''}{PART})(?:[\\/]+{PART})*[\\/]?"

    def to(self, rel):
        for folder, step in self.steps:
            if not folder:
                rel = step(rel)
            elif rel == folder or rel.startswith(folder + "/"):
                rel = (folder + "/" + step(rel[len(folder) + 1:])).rstrip("/")
        return rel

    def known(self, rel):
        return rel in self.files or rel in self.dirs

    def target(self, rel):
        """(new path, None), or (None, why it needs a reader), or (None, None) when nothing moved."""
        parts = rel.split("/")
        fixed = next((i for i, part in enumerate(parts) if re.search(r"[*?\[]", part)), len(parts))
        head, tail = "/".join(parts[:fixed]), "/".join(parts[fixed:])
        new = self.to(head) if head else head
        if new != head:
            return "/".join(filter(None, [new, tail])), None
        if head in self.dirs and head not in self.after_dirs:
            return None, "its files went to more than one place"
        return None, None


def folders(files):
    out = set()
    for rel in files:
        while "/" in rel:
            rel = rel.rsplit("/", 1)[0]
            out.add(rel)
    return out


def rewrite(text, moves, root_form, own=None, settled=False):
    """The text with every certain mention of a moved path rewritten, and the lines a reader has to decide.
    `own(path)` says a relative path also names a file beside the text; `settled` reads a text written after the move,
    where a path of the new layout is right even if the old one had it too."""
    token = re.compile(rf"(?P<lead>{root_form.pattern}|{VARIABLE})(?P<gap>[\\/]+)(?P<deep>{moves.path})|(?<![\w.\-/\\~$}}%>:])(?P<near>(?:\./)?{moves.path})", re.I)
    unsure, changed, out = [], [], []
    for number, line in enumerate(text.split("\n"), 1):

        def swap(found):
            lead, raw = found["lead"], found["deep"] or found["near"]
            if lead and PLUGIN.match(lead):
                return found[0]
            body = raw[2:] if raw.startswith("./") else raw
            particle = PARTICLE.search(body)
            stop = particle.start(1) if particle else len(body.rstrip("\\/.()"))
            plain = re.sub(r"[\\/]+", "/", body[:stop])
            if not plain:
                return found[0]
            certain = bool(lead) and (PROJECT.match(lead) or root_form.match(lead))
            if settled and (plain in moves.after or plain in moves.after_dirs):
                return found[0]
            if not certain and "/" not in plain and not body[stop:].startswith(("/", "\\")):
                return found[0]
            new, why = moves.target(plain)
            if new is None and why is None:
                return found[0]
            head = re.split(r"/?[^/]*[*?\[]", plain, maxsplit=1)[0]
            if not why and not certain:
                why = f"after {lead}" if lead else "also a file beside this text" if own and own(head or plain) else None if moves.known(head) else "not a file git knew before the move"
            if why:
                unsure.append((number, plain, why))
                return found[0]
            changed.append((number, plain))
            mark = "\\\\" if "\\\\" in raw else "\\" if "\\" in raw else "\\\\" if "\\\\" in (found["gap"] or "") else "\\" if "\\" in (found["gap"] or "") else "/"
            return found[0][:len(found[0]) - len(body)] + new.replace("/", mark) + body[stop:]

        done = token.sub(swap, line)
        for name in QUOTED_NAME.finditer(done):
            moved = moves.known(name[2]) and moves.to(name[2]) != name[2]
            if moved and not (settled and (name[2] in moves.after or name[2] in moves.after_dirs)):
                unsure.append((number, name[2], "a bare name, maybe one part of a path"))
        out.append(done)
    return "\n".join(out), changed, unsure


def phases_from(sources):
    out = []
    for source in sources:
        where, _, folder = source.partition("=")
        state = Path(where).resolve() / restructure.STATE
        found = sorted(p for p in state.glob("*/journal.json"))
        if not found:
            sys.exit(f"--from {where}: no move of restructure.py is recorded there")
        for path in found:
            journal = json.loads(path.read_text(encoding="utf-8"))
            if not journal.get("undone"):
                out.append({"id": f"{folder.strip('/')}:{path.parent.name}", "folder": folder.strip("/"), "moves": journal["moves"], "files": journal["all"]})
    return sorted(out, key=lambda p: p["id"].rsplit(":", 1)[1])


class Desk:
    """The drafts, and what the project's folder remembers about them."""

    def __init__(self, root):
        self.root = places.home_of(root)
        self.base = self.root / HOME
        self.after = self.base / "context-after"
        self.index = self.after / "index.json"
        self.data = json.loads(self.index.read_text(encoding="utf-8")) if self.index.is_file() else {"phases": [], "applied": [], "at": [], "files": {}}

    def save(self):
        self.after.mkdir(parents=True, exist_ok=True)
        (self.base / ".gitignore").write_bytes(b"*\n")
        self.index.write_text(json.dumps(self.data, ensure_ascii=False, indent=1), encoding="utf-8")

    def places(self):
        return places.places(self.root) + places.unbranched(self.root) + [(f"at-{n}", Path(p)) for n, p in enumerate(self.data["at"], 1)]

    def found(self):
        for name, folder in self.places():
            for path in places.files_in(name, folder, restructure.TEXT):
                rel = path.name if folder.is_file() else path.relative_to(folder).as_posix()
                yield f"{name}/{rel}", name, folder, path

    def pending(self):
        return [p for p in self.data["phases"] if p["id"] not in self.data["applied"]]

    def draft_of(self, key):
        return self.after / "files" / key

    def text(self, key, path):
        """What the file will say: its draft when there is one, None when the draft was deleted."""
        if key in self.data["files"]:
            return places.read(self.draft_of(key)) if self.draft_of(key).is_file() else None
        return places.read(path)


def commit_queue(desk, keys, message):
    """The queue is a repository of its own, and its board is made from the tickets."""
    rels = sorted(key.partition("/")[2] for key in keys if key.startswith(places.QUEUE + "/"))
    if not rels:
        return
    spec = importlib.util.spec_from_file_location("phro_queue", Path(__file__).resolve().parent / "queue.py")
    queue = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(queue)
    try:
        queue.commit(desk.root, message, rels)
    except queue.Refused as why:
        print(f"QUEUE\tedited but not committed: {why}")


def beside(path, folder):
    here = folder if folder.is_dir() else folder.parent
    return lambda rel: (here / rel).exists() or (path.parent / rel).exists()


def show(kind, rows, limit):
    print(f"{kind.upper()}\t{len(rows)}")
    for row in rows[:limit]:
        print(f"{kind}\t{row}")
    if len(rows) > limit:
        print(f"  (+{len(rows) - limit} more, --limit N)")


def command_places(args):
    desk = Desk(args.root)
    form = places.names_project(desk.root)
    tops = {rel.split("/")[0] for rel in restructure.project_files(desk.root) if "/" in rel}
    near = re.compile(r"(?<![\w.\-/\\])(?:" + "|".join(map(re.escape, sorted(tops, key=len, reverse=True))) + r")[\\/]") if tops else form
    counts = {}
    for key, name, folder, path in desk.found():
        row = counts.setdefault((name, folder), [0, 0])
        text = places.read(path) or ""
        row[0] += 1
        row[1] += bool(form.search(text) or near.search(text))
    print("PLACE\tfolder\tfiles\tname project paths")
    for name, folder in desk.places():
        print(f"{name}\t{folder.as_posix()}\t" + "\t".join(map(str, counts.get((name, folder), (0, 0)))))
    return 0


def command_draft(args):
    desk = Desk(args.root)
    for item in args.at:
        item = Path(item).expanduser().resolve()
        if not item.exists():
            sys.exit(f"--at {item}: not there")
        places.refuse_shared(desk.root, item)
        if str(item) not in desk.data["at"]:
            desk.data["at"].append(str(item))
    ids = {p["id"] for p in desk.data["phases"]}
    fresh = [p for p in phases_from(args.source) if p["id"] not in ids]
    desk.data["phases"] = sorted(desk.data["phases"] + fresh, key=lambda p: p["id"].rsplit(":", 1)[1])
    pending = desk.pending()
    moves, form = Moves(pending), places.names_project(desk.root)
    conflicts, unread, rewritten, files = [], [], 0, desk.data["files"]
    for key, name, folder, path in desk.found():
        text = places.read(path)
        if text is None:
            unread.append(path.as_posix())
            continue
        kept, target, now = files.get(key), desk.draft_of(key), sha(text.encode("utf-8"))
        stamps = [p["id"] for p in pending]
        touched = kept and (not target.is_file() or sha(target.read_bytes()) != kept["draft"])
        if kept and touched and kept["source"] != now:
            conflicts.append(path.as_posix())
            continue
        if kept and kept["source"] == now and kept["phases"] == stamps:
            continue
        base = text
        use = moves
        if touched:
            if not target.is_file():
                kept["phases"] = stamps
                continue
            base, use = target.read_bytes().decode("utf-8"), Moves([p for p in pending if p["id"] not in kept["phases"]] or pending)
        new, changed, _ = rewrite(base, use, form, beside(path, folder) if name.startswith("copy-") else None, settled=bool(touched))
        rewritten += len(changed)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(new.encode("utf-8"))
        files[key] = {"path": str(path), "source": now, "draft": kept["draft"] if touched else sha(new.encode("utf-8")), "phases": stamps}
    desk.save()
    print(f"DRAFTS\t{desk.after.as_posix()}\nFILES\t{len(files)}\nREWRITTEN\t{rewritten}")
    show("conflict", conflicts, args.limit)
    show("unread", unread, args.limit)
    return 1 if conflicts else 0


def session_folders(root, moves):
    projects, key = places.config_folder() / "projects", places.key_of(root)
    for rel in sorted(moves.dirs):
        old, new = projects / f"{key}-{places.key_of(rel)}", moves.to(rel)
        if new != rel and old.is_dir():
            yield f"{old.name}\tits folder is now {new}, whose sessions and memory go to {key}-{places.key_of(new)}"


def command_check(args):
    desk = Desk(args.root)
    if not desk.data["phases"]:
        sys.exit("no draft yet: run draft first")
    moves, form = Moves(desk.data["phases"]), places.names_project(desk.root)
    left, unsure = [], []
    for key, name, folder, path in desk.found():
        text = desk.text(key, path) if desk.pending() else places.read(path)
        if text is None:
            continue
        _, changed, doubts = rewrite(text, moves, form, beside(path, folder) if name.startswith("copy-") else None, settled=True)
        left += [f"{key}:{n}\t{token}" for n, token in changed]
        unsure += [f"{key}:{n}\t{token}\t{why}" for n, token, why in doubts]
    print(f"READ\t{'drafts' if desk.pending() else 'the real files'}")
    show("left", left, args.limit)
    show("unsure", list(dict.fromkeys(unsure)), args.limit)
    show("sessions", list(session_folders(desk.root, moves)), args.limit)
    return 1 if left else 0


def command_apply(args):
    desk = Desk(args.root)
    pending, files = desk.pending(), desk.data["files"]
    if not files:
        sys.exit("no draft yet: run draft first")
    moves = Moves(pending)
    olds = [(f"{p['folder']}/" if p["folder"] else "") + old for p in pending for old in p["moves"]]
    absent = sorted({moves.to(old) for old in olds if moves.known(old) and not (desk.root / moves.to(old)).exists()})
    if absent:
        show("not-merged", absent, args.limit)
        print("The moved files are not in the project's folder yet. Merge first: sessions there still use the old paths.")
        return 1
    stale = [f["path"] for f in files.values() if not Path(f["path"]).is_file() or sha(Path(f["path"]).read_bytes()) != f["source"]]
    if stale:
        show("changed", stale, args.limit)
        print("These changed after the draft. Run draft again, then check.")
        return 1
    roots = dict(desk.places())
    known = {str(desk.draft_of(key)) for key in files}
    added = []
    for draft in sorted(p for p in (desk.after / "files").rglob("*") if p.is_file() and str(p) not in known):
        name, _, rel = draft.relative_to(desk.after / "files").as_posix().partition("/")
        if name not in roots or not roots[name].is_dir() or (roots[name] / rel).exists():
            print(f"error\t{draft.as_posix()}\tno place for this new file, or one is already there")
            return 1
        added.append((draft, roots[name] / rel))
    stamp = time.strftime("%Y%m%d-%H%M%S")
    before = desk.base / "context-before" / stamp
    record = {"phases": [p["id"] for p in pending], "files": [], "added": [str(target) for _, target in added]}
    edits = [(key, f) for key, f in files.items() if not desk.draft_of(key).is_file() or desk.draft_of(key).read_bytes() != Path(f["path"]).read_bytes()]
    for key, f in edits:
        (before / "files" / key).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(f["path"], before / "files" / key)
        record["files"].append([key, f["path"]])
    before.mkdir(parents=True, exist_ok=True)
    (before / "record.json").write_text(json.dumps(record, ensure_ascii=False, indent=1), encoding="utf-8")
    deleted = 0
    for key, f in edits:
        if desk.draft_of(key).is_file():
            shutil.copyfile(desk.draft_of(key), f["path"])
        else:
            Path(f["path"]).unlink()
            deleted += 1
    for draft, target in added:
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(draft, target)
    desk.data["applied"] += record["phases"]
    desk.data["files"] = {}
    shutil.rmtree(desk.after / "files", ignore_errors=True)
    desk.save()
    print(f"STAMP\t{stamp}\nEDITED\t{len(edits) - deleted}\nDELETED\t{deleted}\nADDED\t{len(added)}\nBEFORE\t{before.as_posix()}")
    commit_queue(desk, [key for key, _ in edits], "paths after the reconstruction")
    return 0


def command_restore(args):
    desk = Desk(args.root)
    before = desk.base / "context-before" / args.stamp
    record = json.loads((before / "record.json").read_text(encoding="utf-8"))
    for key, path in record["files"]:
        Path(path).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(before / "files" / key, path)
    for path in record["added"]:
        Path(path).unlink(missing_ok=True)
    commit_queue(desk, [key for key, _ in record["files"]], "paths before the reconstruction")
    desk.data["applied"] = [i for i in desk.data["applied"] if i not in record["phases"]]
    desk.save()
    print(f"RESTORED\t{len(record['files'])}\nREMOVED\t{len(record['added'])}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("places", "draft", "check", "apply", "restore"):
        p = sub.add_parser(name)
        p.add_argument("root")
        if name == "draft":
            p.add_argument("--from", dest="source", action="append", default=[], help="leave out to draft before anything moved")
            p.add_argument("--at", action="append", default=[])
        if name == "restore":
            p.add_argument("stamp")
        p.add_argument("--limit", type=int, default=60)
    args = parser.parse_args()
    sys.exit(globals()[f"command_{args.command}"](args))


if __name__ == "__main__":
    main()

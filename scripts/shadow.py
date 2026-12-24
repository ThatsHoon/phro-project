#!/usr/bin/env python3
"""A branch for a project whose folder is not a git repository, so a move never happens in the folder people work in.

  shadow.py start <root> [--name N] [--max-mb 5] [--dry-run]   record the project's files and open a worktree on a branch of them
  shadow.py land <root>                                        bring the finished branch into the project's folder
  shadow.py back <root> <commit>                               put the folder back to what it was before that landing

The record is a git folder of its own, .phro-project/reconstruction/root.git: the project's folder gets no .git, and no other tool
sees a repository there. Repositories inside the project keep their own history: `start` prints the command that opens a branch of
each at the same place in the worktree. The record leaves out ignored files, files that look like keys or passwords, and files over
--max-mb; `land` names those whose folder moved. `land` only ever fast-forwards: when the project's folder changed since, it
records that and asks for a merge in the worktree first, so a conflict is never written into the folder people work in.
"""
import argparse
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import outside
import project_root
import restructure

SECRET = re.compile(r"^\.env(?:\.(?!example$|sample$|template$).*)?$|\.(?:pem|key|pfx|p12|jks|keystore)$|^id_(?:rsa|dsa|ecdsa|ed25519)$|^(?:credentials|secrets?|service[-_]?account)[\w.\-]*\.(?:json|ya?ml|toml|ini|txt)$", re.I)
QUIET = "# written by shadow.py\n/.phro-project/\n/.worktrees/\n/queue/\n"


class Shadow:
    def __init__(self, root):
        self.root = Path(root).resolve()
        self.folder = self.root / project_root.SHADOW
        self.state = self.folder.parent / "shadow.json"

    def git(self, *args, given=None, check=True):
        done = subprocess.run(["git", "--git-dir", str(self.folder), *args], cwd=self.root, input=given, capture_output=True)
        if check and done.returncode:
            sys.exit(f"git {args[0]}: {done.stderr.decode('utf-8', 'replace').strip()[-600:]}")
        return done

    def out(self, *args):
        return self.git(*args).stdout.decode("utf-8", "replace").strip()

    def survey(self, limit):
        """(files to record, repositories inside, files left out with the reason)."""
        names = restructure.git_list("--git-dir", str(self.folder), "--work-tree", str(self.root)) if self.folder.is_dir() else None
        names = restructure.root_files(self.root) if names is None else names
        keep, inner, out = [], [], []
        for name in names:
            path = self.root / name
            if set(name.rstrip("/").split("/")) & restructure.SKIP_DIRS or name.split("/")[0] == "queue" and (self.root / "queue/.git").exists():
                continue
            if name.endswith("/"):
                if (path / ".git").is_dir():
                    inner.append(name.rstrip("/"))
            elif path.is_file():
                size = path.stat().st_size
                why = "looks like a key or password" if SECRET.search(path.name) else f"{size / 1e6:.0f} MB" if size > limit * 1e6 else ""
                out.append((name, why)) if why else keep.append(name)
        return keep, sorted(inner), out

    def record(self, message, limit):
        keep, _, _ = self.survey(limit)
        known = [n for n in self.out("ls-files", "-z").split("\0") if n]
        listed = "\0".join(dict.fromkeys(known + keep)) + "\0"
        self.git("update-index", "--add", "--remove", "--replace", "-z", "--stdin", given=listed.encode("utf-8"))
        if self.git("diff", "--cached", "--quiet", "HEAD", check=False).returncode or not self.has_head():
            self.commit(message)
        return self.out("rev-parse", "HEAD")

    def has_head(self):
        return self.git("rev-parse", "-q", "--verify", "HEAD", check=False).returncode == 0

    def commit(self, message):
        who = ["-c", "commit.gpgsign=false"] + ([] if self.git("config", "user.email", check=False).stdout.strip() else ["-c", "user.name=project", "-c", "user.email=project@localhost"])
        self.git(*who, "commit", "-q", "--no-verify", "--allow-empty", "-m", message)


def show(kind, rows, limit=40):
    print(f"{kind.upper()}\t{len(rows)}")
    for row in rows[:limit]:
        print(f"{kind}\t{row}")
    if len(rows) > limit:
        print(f"  (+{len(rows) - limit} more, --limit N)")


def command_start(args):
    s = Shadow(args.root)
    if any((folder / ".git").exists() for folder in (s.root, *s.root.parents)):
        sys.exit(f"{s.root} is in a git repository: use git worktree add there")
    if s.state.is_file():
        sys.exit(f"already started: {json.loads(s.state.read_text(encoding='utf-8'))['tree']}")
    keep, inner, out = s.survey(args.max_mb)
    size = sum((s.root / n).stat().st_size for n in keep) / 1e6
    print(f"RECORDED\t{len(keep)} files\t{size:.0f} MB, held twice more: in the record and in the worktree")
    show("left-out", [f"{name}\t{why}" for name, why in out], args.limit)
    tree = s.root / ".worktrees" / args.name
    show("nested", [f'{rel}\tgit -C "{(s.root / rel).as_posix()}" worktree add "{(tree / rel).as_posix()}" -b {args.name}' for rel in inner], args.limit)
    if args.dry_run:
        return 0
    s.folder.parent.mkdir(parents=True, exist_ok=True)
    (s.folder.parent / ".gitignore").write_bytes(b"*\n")
    s.git("init", "-q", "--bare")
    for key, value in (("core.bare", "false"), ("core.worktree", s.root.as_posix()), ("core.autocrlf", "false"), ("core.longpaths", "true"),
                       ("core.filemode", "false"), ("core.quotepath", "false"), ("gc.auto", "0")):
        s.git("config", key, value)
    (s.folder / "info").mkdir(exist_ok=True)
    (s.folder / "info/exclude").write_text(QUIET, encoding="utf-8")
    s.record("the project before the reconstruction", args.max_mb)
    s.git("worktree", "add", "-q", str(tree), "-b", args.name)
    s.state.write_text(json.dumps({"tree": str(tree), "branch": args.name, "max_mb": args.max_mb, "nested": inner}, indent=1), encoding="utf-8")
    print(f"WORKTREE\t{tree.as_posix()}\nBRANCH\t{args.name}")
    return 0


def opened(root):
    s = Shadow(root)
    if not s.state.is_file():
        sys.exit("not started: run start first")
    return s, json.loads(s.state.read_text(encoding="utf-8"))


def command_land(args):
    s, state = opened(args.root)
    tree, branch = Path(state["tree"]), state["branch"]
    dirty = [line for line in subprocess.run(["git", "-C", str(tree), "status", "--porcelain", "-uall"], capture_output=True, text=True, encoding="utf-8").stdout.splitlines()]
    dirty = [line for line in dirty if not (tree / line[3:].strip('"') / ".git").exists()]
    if dirty:
        show("uncommitted", dirty, args.limit)
        print(f"Commit these in the worktree, then land. Links to data that must stay out go in {(s.folder / 'info/exclude').as_posix()}.")
        return 1
    linked = [row.split("\t", 1)[1] for row in s.out("ls-tree", "-r", branch).splitlines() if row.startswith("160000 ")]
    if linked:
        show("repository-in-commit", linked, args.limit)
        print("These repositories have their own history, and a commit of them here lands as an empty folder. In the worktree run git rm --cached on each, commit, then land.")
        return 1
    before = s.record("what changed in the project's folder", state["max_mb"])
    if s.git("merge-base", "--is-ancestor", before, branch, check=False).returncode:
        show("changed-meanwhile", s.out("diff", "--name-only", f"{branch}...{before}").splitlines(), args.limit)
        print(f"The project's folder changed after the branch was cut. Take it in where nobody works, test again, then land:\ngit -C \"{tree.as_posix()}\" merge {before}")
        return 1
    done = s.git("merge", "-q", "--ff-only", branch, check=False)
    if done.returncode:
        s.git("reset", "-q", "--hard", before, check=False)
        print(f"FAILED\t{done.stderr.decode('utf-8', 'replace').strip()[-900:]}\nThe folder was put back. A file held open by a program is the usual reason: stop it and land again.")
        return 1
    moves = outside.Moves(outside.phases_from([str(tree)])) if any((tree / restructure.STATE).glob("*/journal.json")) else None
    if moves:
        _, _, out = s.survey(state["max_mb"])
        stay = [name for name, _ in out] + state["nested"]
        show("left-behind", [f"{name}\tits folder is now {moves.to(name)}" for name in stay if moves.to(name) != name], args.limit)
    print(f"LANDED\t{s.out('rev-parse', 'HEAD')}\nBACK\tpython -I -X utf8 \"{Path(__file__).resolve().as_posix()}\" back \"{s.root.as_posix()}\" {before}")
    return 0


def command_back(args):
    s, state = opened(args.root)
    s.record("the project's folder before going back", state["max_mb"]) if args.force else None
    changed = s.out("status", "--porcelain", "-uno").splitlines()
    if changed:
        show("changed-since", changed, args.limit)
        print("These changed after the landing. --force records them first, then goes back.")
        return 1
    if s.git("merge-base", "--is-ancestor", args.commit, "HEAD", check=False).returncode:
        sys.exit(f"{args.commit} is not an earlier state of this folder")
    left = s.out("rev-parse", "HEAD")
    s.git("reset", "-q", "--hard", args.commit)
    print(f"BACK\t{args.commit}\nLEFT\t{left}")
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("start", "land", "back"):
        p = sub.add_parser(name)
        p.add_argument("root")
        if name == "start":
            p.add_argument("--name", default=time.strftime("reconstruction-%Y-%m-%d"))
            p.add_argument("--max-mb", type=float, default=5)
            p.add_argument("--dry-run", action="store_true")
        if name == "back":
            p.add_argument("commit")
            p.add_argument("--force", action="store_true")
        p.add_argument("--limit", type=int, default=40)
    args = parser.parse_args()
    sys.exit(globals()[f"command_{args.command}"](args))


if __name__ == "__main__":
    main()

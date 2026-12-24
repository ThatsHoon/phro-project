#!/usr/bin/env python3
"""Map a project's files and dependencies, check a move plan, apply it with reference rewrites, verify nothing was lost, undo it. Prints paths and counts, never file contents.

Move plan, moves.json: {"moves": {"old/path": "new/path"}}. Texts outside the project follow later, through outside.py.
"""
import argparse
import ast
import collections
import fnmatch
import hashlib
import json
import os
import posixpath
import re
import shutil
import subprocess
import sys
import tempfile
import time
import warnings
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goals
import places
import project_root

warnings.filterwarnings("ignore", category=SyntaxWarning)

SKIP_DIRS = {".git", "node_modules", "__pycache__", ".pytest_cache", ".mypy_cache", ".ruff_cache", ".phro-project", ".idea", ".vscode", "site-packages", ".cache", ".worktrees"}
SCRIPT = {".py", ".js", ".ts", ".tsx", ".jsx", ".cjs", ".mjs", ".sh", ".ps1", ".bat", ".cmd"}
JS = {".js", ".ts", ".tsx", ".jsx", ".cjs", ".mjs", ".vue", ".svelte"}
WEB = {".html", ".htm", ".css", ".vue", ".svelte"}
DOC = {".md", ".txt", ".rst"}
CONFIG = {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg"}
TEXT = SCRIPT | WEB | DOC | CONFIG
MAX_READ = 1_500_000
MAX_LINE = 2000
BULK_FILES = 200
HARD = {"import", "js", "path"}
SHOWN = 12
STATE = ".phro-project/restructure"
MANIFEST = "docs/core/core.json"
LEDGER = "docs/core/units.json"

QUOTED = re.compile(r"""(["'`])((?:(?!\1)[^\n]){2,240})\1""")
MD_LINK = re.compile(r"\]\(([^)\s]+)\)")
BARE = re.compile(r"(?<![\w.\-/\\])((?:\.{1,2}[/\\]+)*[\w가-힣.\-]+(?:[/\\]+[\w가-힣.\-]+)+|[\w가-힣\-]+\.[A-Za-z][A-Za-z0-9]{0,5})(?![\w\-])")
ENV_PREFIX = re.compile(r"(?:\$\{?\w+\}?|%\w+%)[/\\]+")
TAIL = re.compile(r"(?::\d+(?:-\d+)?|#[^/]*)$")
FRAGILE = {
    "sys-path": re.compile(r"sys\.path\.(?:insert|append)"),
    "parents": re.compile(r"parents\[\d+\]|\.parent\.parent"),
    "file-dir": re.compile(r"__file__|__dirname|\$PSScriptRoot|BASH_SOURCE"),
    "home": re.compile(r"Path\.home\(\)|expanduser\("),
    "abs-path": re.compile(r"""["'][A-Za-z]:[\\/]|["']/(?:home|Users)/"""),
    "path-join": re.compile(r"""os\.path\.join\(|\s/\s*["'][\w.]|path\.join\(|path\.resolve\("""),
    "cwd": re.compile(r"os\.getcwd\(\)|Path\.cwd\(\)|os\.chdir\(|process\.cwd\(\)"),
}
BACKUP_NAME = re.compile(r"(^|[_\-. ])(backup|bak|old|orig|copy|복사본|백업)([_\-. \d]|$)", re.I)
BACKUP_FILE = re.compile(r"\.(bak|orig|old)(_|$|\.)|~$|\.bak_", re.I)
CHECK_MARK = re.compile(r"\bassert|\bexpect\s*\(|\bshould\b|\braises\s*\(|\bdef test_|\b(?:it|test)\s*\(")
AGENT_NAMES = {"CLAUDE.md", "CLAUDE.local.md", "AGENTS.md", "GEMINI.md", ".cursorrules", ".windsurfrules", "copilot-instructions.md"}
AGENT_DIRS = {".claude", ".cursor", ".codex", ".gemini"}
LOGIC_SKIP = re.compile(r"""^\s*(?:from\s+\S+\s+import\b|import\s+[\w.,\s]+(?:as\s+\w+)?\s*$|import\s.*\sfrom\s|const\s.*require\(|sys\.path\.|#|//|$)""")


def is_test(rel):
    name = rel.rsplit("/", 1)[-1]
    return name.startswith("test_") or ".test." in name or "_test." in name or any(p in ("tests", "test", "__tests__") for p in rel.split("/")[:-1])


def check_count(text):
    return len(CHECK_MARK.findall(text))


def agent_text(rel):
    parts = rel.split("/")
    return parts[-1] in AGENT_NAMES or bool(AGENT_DIRS & set(parts[:-1])) or rel.startswith("docs/core/")


def sha(data):
    return hashlib.sha256(data).hexdigest()[:16]


def logic_sha(text):
    return sha("\n".join(line.strip() for line in text.splitlines() if not LOGIC_SKIP.match(line)).encode("utf-8"))


def read_text(path):
    return path.read_bytes().decode("utf-8")


def dotted(rel):
    parts = rel.split("/")
    if parts[-1].endswith(".py"):
        parts[-1] = parts[-1][:-3]
    if parts[-1] == "__init__":
        parts = parts[:-1]
    return ".".join(parts) if parts and all(p.isidentifier() for p in parts) else None


def left_out(folder):
    """A folder that is not the project's own: a dependency cache, a virtual environment, or a worktree of a repository,
    which holds a second copy of its files. In a worktree, a repository's own worktree at the place it has in the project is its part."""
    if folder.name in SKIP_DIRS or (folder / "pyvenv.cfg").exists():
        return True
    own = project_root.main_checkout(folder) if (folder / ".git").is_file() else None
    above = own and project_root.main_checkout(folder.parent)
    return own is not None and own != (above and above / folder.name)


class Scan:

    def __init__(self, root):
        self.root = Path(root).resolve()
        self.files, self.dirs, self.bulk = {}, set(), {}
        self.edges, self.fragile, self.undecodable, self.dangling = [], [], [], []
        self.suffix = collections.defaultdict(list)
        self.mains = set()
        self.logic = {}
        self.hashes = {}
        parts = self.root.as_posix().split("/")
        self.root_prefix = re.compile(r"[\\/]+".join(map(re.escape, parts)) + r"[\\/]+", re.I)
        self.walk()
        for rel in self.files:
            if rel.endswith(".py"):
                pieces = rel[:-3].split("/")
                if pieces[-1] == "__init__":
                    pieces = pieces[:-1]
                for i in range(len(pieces)):
                    self.suffix[".".join(pieces[i:])].append(rel)
        for rel, (kind, size) in list(self.files.items()):
            if Path(rel).suffix.lower() in TEXT and size <= MAX_READ:
                self.read_file(rel)

    def walk(self):
        for folder, dirs, names in os.walk(self.root):
            here = Path(folder)
            dirs[:] = sorted(d for d in dirs if not left_out(here / d))
            rel_dir = here.relative_to(self.root).as_posix()
            rel_dir = "" if rel_dir == "." else rel_dir
            if rel_dir:
                self.dirs.add(rel_dir)
            names = [n for n in names if n != ".git"]
            code = sum(Path(n).suffix.lower() in SCRIPT for n in names)
            if len(names) >= BULK_FILES and code * 10 < len(names):
                self.bulk[rel_dir] = len(names)
                continue
            for name in names:
                path = here / name
                try:
                    size = path.stat().st_size
                except OSError:
                    continue
                suffix = path.suffix.lower()
                kind = "code" if suffix in SCRIPT else "web" if suffix in WEB else "doc" if suffix in DOC else "config" if suffix in CONFIG else "data"
                self.files[f"{rel_dir}/{name}" if rel_dir else name] = (kind, size)

    def known(self, rel):
        if rel in self.files or rel in self.dirs:
            return True
        parent = rel
        while "/" in parent:
            parent = parent.rsplit("/", 1)[0]
            if parent in self.bulk:
                return (self.root / rel).exists()
        return False

    def edge(self, src, dst, how, line, start, end, token, form, **extra):
        self.edges.append({"src": src, "dst": dst, "how": how, "line": line, "start": start, "end": end, "token": token, "form": form, **extra})

    def read_file(self, rel):
        path = self.root / rel
        try:
            data = path.read_bytes()
            text = data.decode("utf-8")
        except UnicodeDecodeError:
            self.undecodable.append(rel)
            return
        except OSError:
            return
        self.hashes[rel] = sha(data)
        suffix = path.suffix.lower()
        if suffix in SCRIPT:
            self.logic[rel] = logic_sha(text)
        if suffix == ".py":
            self.python_imports(rel, text)
        if "__main__" in text or text.startswith("#!"):
            self.mains.add(rel)
        is_js = suffix in JS or suffix in WEB
        for number, line in enumerate(text.split("\n"), 1):
            if len(line) > MAX_LINE:
                continue
            if suffix in SCRIPT:
                for kind, rx in FRAGILE.items():
                    if rx.search(line):
                        self.fragile.append([rel, kind, number])
            self.tokens(rel, number, line, is_js)

    def mask(self, line):
        blank = lambda m: " " * len(m.group(0))
        return ENV_PREFIX.sub(blank, self.root_prefix.sub(blank, line))

    def tokens(self, src, number, line, is_js):
        masked = self.mask(line)
        taken = []

        def consider(start, end):
            raw = masked[start:end]
            start += len(raw) - len(raw.lstrip())
            raw = raw.strip()
            found = TAIL.search(raw)
            if found:
                raw = raw[:found.start()]
            raw = raw.rstrip("/\\")
            end = start + len(raw)
            if not raw or "://" in raw or raw[0] in "~#@" or any(c in raw for c in '<>*?|{}$"\' '.replace(" ", "")):
                return
            prefixed = start > 0 and masked[start - 1] == " " and line[start - 1] in "/\\"
            hit = self.resolve(src, raw.replace("\\\\", "/").replace("\\", "/"), is_js, prefixed)
            if hit:
                self.edge(src, hit[0], hit[1], number, start, end, raw, hit[2])
                taken.append((start, end))
            elif Path(src).suffix.lower() in DOC and "/" in raw and "." in raw.rsplit("/", 1)[-1] and not any(c.isspace() for c in raw) and not re.match(r"[A-Za-z]:|/", raw):
                taken.append((start, end))
                if f"{src}:{number}\t{raw}" not in self.dangling[-3:]:
                    self.dangling.append(f"{src}:{number}\t{raw}")

        for found in QUOTED.finditer(masked):
            consider(found.start(2), found.end(2))
        for found in MD_LINK.finditer(masked):
            if not any(a <= found.start(1) < b for a, b in taken):
                consider(found.start(1), found.end(1))
        for found in BARE.finditer(masked):
            if not any(a < found.end(1) and found.start(1) < b for a, b in taken):
                consider(found.start(1), found.end(1))

    def resolve(self, src, token, is_js, prefixed=False):
        if prefixed and self.known(posixpath.normpath(token)):
            return posixpath.normpath(token), "path", "root"
        here = posixpath.dirname(src)
        relative = token.startswith(("./", "../"))
        if relative or "/" in token or "." in token.rsplit("/", 1)[-1]:
            joined = posixpath.normpath(posixpath.join(here, token))
            if not joined.startswith("..") and joined != ".":
                if self.known(joined):
                    return joined, "path", "rel"
                if relative and is_js:
                    for ext in (".js", ".ts", ".tsx", ".jsx", ".cjs", ".mjs", ".json", "/index.js", "/index.ts"):
                        if joined + ext in self.files:
                            return joined + ext, "js", "js"
        if relative:
            return None
        if "/" in token and self.known(posixpath.normpath(token)):
            return posixpath.normpath(token), "path", "root"
        if "/" not in token and "." in token and len(token) > 5 and Path(src).suffix.lower() in SCRIPT:
            same = [f for f in self.files if f.endswith("/" + token) or f == token] if token not in self.name_index() else self.name_index()[token]
            if len(same) == 1:
                return same[0], "name", "name"
        return None

    def name_index(self):
        if not hasattr(self, "_names"):
            names = collections.defaultdict(list)
            for rel in self.files:
                names[rel.rsplit("/", 1)[-1]].append(rel)
            self._names = names
        return self._names

    def python_imports(self, rel, text):
        try:
            tree = ast.parse(text)
        except (SyntaxError, ValueError):
            return
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.python_edge(rel, node.lineno, "import", alias.name, None, alias.asname, 0)
            elif isinstance(node, ast.ImportFrom):
                for alias in node.names:
                    self.python_edge(rel, node.lineno, "from", node.module or "", alias.name, alias.asname, node.level)

    def module_at(self, base, dotted_name):
        path = posixpath.normpath(posixpath.join(base, dotted_name.replace(".", "/"))) if dotted_name else (base or ".")
        if path + ".py" in self.files:
            return path + ".py"
        if path + "/__init__.py" in self.files:
            return path + "/__init__.py"
        return path if path in self.dirs else None

    def python_edge(self, rel, line, stmt, module, name, alias, level):
        here = posixpath.dirname(rel)
        if level:
            base = here
            for _ in range(level - 1):
                base = posixpath.dirname(base)
            bases = [("rel", base)]
        else:
            bases = [("dir", here), ("root", "")]
        name_path = f"{module}.{name}" if module and name and name != "*" else (name if name and name != "*" else None)
        for kind, base in bases:
            if name_path:
                dst = self.module_at(base, name_path)
                if dst:
                    return self.edge(rel, dst, "import", line, 0, 0, name_path, "py", stmt=stmt, module=module, name=name, alias=alias, level=level, base=kind, via="name")
            if module:
                dst = self.module_at(base, module)
                if dst:
                    return self.edge(rel, dst, "import", line, 0, 0, module, "py", stmt=stmt, module=module, name=name, alias=alias, level=level, base=kind, via="module")
        top = module.split(".")[0] if module else ""
        if not level and top not in sys.stdlib_module_names:
            found = self.suffix.get(module, [])
            if len(found) == 1 and found[0] != rel:
                self.edge(rel, found[0], "import~", line, 0, 0, module, "py", stmt=stmt, module=module, name=name, alias=alias, level=level, base="hack", via="module")


def top(rel):
    return rel.split("/", 1)[0] if "/" in rel else "."


def clusters(scan):
    parent = {}

    def find(x):
        parent.setdefault(x, x)
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    code = {f for f, (kind, _) in scan.files.items() if kind in ("code", "web")}
    for e in scan.edges:
        real = e["how"] in ("import", "import~", "js") or (e["how"] == "path" and scan.files.get(e["src"], ("",))[0] == "web")
        if real and e["src"] in code and e["dst"] in code and e["src"] != e["dst"]:
            parent[find(e["src"])] = find(e["dst"])
    groups = collections.defaultdict(list)
    for f in code:
        groups[find(f)].append(f)
    return sorted(groups.values(), key=len, reverse=True)


def smells(scan):
    out = collections.defaultdict(list)
    hashes = collections.defaultdict(list)
    for rel, value in scan.hashes.items():
        if scan.files[rel][1] > 200:
            hashes[value].append(rel)
    for group in hashes.values():
        if len({posixpath.dirname(g) for g in group}) > 1:
            out["duplicate"].append(" = ".join(sorted(group)[:3]) + (f" (+{len(group) - 3})" if len(group) > 3 else ""))
    for folder in sorted(scan.dirs):
        if BACKUP_NAME.search(folder.rsplit("/", 1)[-1]):
            out["backup-folder"].append(folder)
    inbound = collections.Counter(e["dst"] for e in scan.edges if e["how"] in HARD | {"import~"} and e["src"] != e["dst"])
    for rel, (kind, _) in scan.files.items():
        parts = rel.split("/")
        if BACKUP_FILE.search(parts[-1]):
            out["backup-file"].append(rel)
        if kind == "code" and "docs" in parts[:-1]:
            out["code-in-docs"].append(rel)
        if kind == "code" and len(parts) > 6:
            out["deep-code"].append(rel)
        if kind == "code" and not inbound[rel] and rel not in scan.mains and not is_test(rel) and parts[-1] != "__init__.py":
            out["orphan-code"].append(rel)
    for rel, (kind, _) in scan.files.items():
        if "/" not in rel and Path(rel).suffix.lower() in {".zip", ".tar", ".gz", ".7z"}:
            out["archive-at-root"].append(rel)
    for rel in scan.undecodable:
        out["not-utf8"].append(rel)
    out["dangling"].extend(scan.dangling)
    return out


def summary(scan):
    sizes, counts, code = collections.Counter(), collections.Counter(), collections.Counter()
    for rel, (kind, size) in scan.files.items():
        sizes[top(rel)] += size
        counts[top(rel)] += 1
        code[top(rel)] += kind == "code"
    for folder, n in scan.bulk.items():
        counts[top(folder or ".")] += n
    print("TOP\tfiles\tcode\tMB")
    for name, n in counts.most_common():
        print(f"{name}\t{n}\t{code[name]}\t{sizes[name] // 1_000_000}")
    print(f"BULK\t{len(scan.bulk)} folders held as data\t" + ", ".join(f"{k or '.'} ({v})" for k, v in sorted(scan.bulk.items(), key=lambda x: -x[1])[:5]))
    tests = [f for f in scan.files if is_test(f) and scan.files[f][0] == "code"]
    print(f"TESTS\t{len(tests)}\t" + ", ".join(sorted(tests)[:5]))
    roots = sorted(posixpath.dirname(f) for f in scan.files if f.rsplit("/", 1)[-1] in {"package.json", "pyproject.toml", "requirements.txt", "setup.py"} and "/" in f)
    print(f"SUBPROJECTS\t{len(roots)}\t" + ", ".join(roots[:SHOWN]))
    print("\nSMELL\tcount\texamples")
    for kind, rows in sorted(smells(scan).items(), key=lambda x: -len(x[1])):
        print(f"{kind}\t{len(rows)}\t" + " | ".join(rows[:3]))
    fragile = collections.Counter(row[1] for row in scan.fragile)
    print("\nFRAGILE\t" + ", ".join(f"{k} {v}" for k, v in fragile.most_common()))
    groups = clusters(scan)
    print(f"\nCLUSTER\tfiles\tfolders ({len(groups)} groups, by real references)")
    for group in groups[:SHOWN]:
        folders = collections.Counter(posixpath.dirname(f) or "." for f in group)
        print(f"-\t{len(group)}\t" + ", ".join(f"{k} ({v})" for k, v in folders.most_common(3)))
    inbound = collections.Counter(e["dst"] for e in scan.edges if e["how"] in {"import", "import~", "js"} and top(e["src"]) != top(e["dst"]))
    print("\nHUB\tused across folders\tfile")
    for rel, n in inbound.most_common(SHOWN):
        print(f"-\t{n}\t{rel}")
    cross = collections.Counter((top(e["src"]), top(e["dst"])) for e in scan.edges if e["how"] in {"import", "import~", "js"} and top(e["src"]) != top(e["dst"]))
    print("\nCROSS\tcount\tfrom -> to (both directions mean a cycle)")
    for (a, b), n in cross.most_common(SHOWN):
        print(f"{'cycle' if (b, a) in cross else '-'}\t{n}\t{a} -> {b}")


def load_plan(path):
    plan = json.loads(Path(path).read_text(encoding="utf-8"))
    moves = {k.rstrip("/"): v.rstrip("/") for k, v in plan["moves"].items()}
    if plan.get("also"):
        sys.exit("moves.json: `also` is gone. After the moves, draft the texts outside the project with outside.py.")
    return moves


def mapper(moves):
    ordered = sorted(moves, key=len, reverse=True)

    def mapped(rel):
        for old in ordered:
            if rel == old or rel.startswith(old + "/"):
                return moves[old] + rel[len(old):]
        return rel
    return mapped


def validate(root, moves):
    errors = []
    root = Path(root)
    targets = collections.defaultdict(list)
    for old, new in moves.items():
        if posixpath.isabs(old) or posixpath.isabs(new) or ":" in new or ".." in new.split("/") or ".." in old.split("/"):
            errors.append(f"not inside the project: {old} -> {new}")
            continue
        if not (root / old).exists():
            errors.append(f"source missing: {old}")
            continue
        if new == old or new.startswith(old + "/"):
            errors.append(f"target inside its own source: {old} -> {new}")
            continue
        targets[new.lower()].append(old)
        target = root / new
        if target.exists():
            if target.is_dir() and (root / old).is_dir():
                for folder, _, names in os.walk(root / old):
                    for name in names:
                        rel = (Path(folder) / name).relative_to(root / old)
                        if (target / rel).exists() and not any((new + "/" + rel.as_posix()) == o or (new + "/" + rel.as_posix()).startswith(o + "/") for o in moves):
                            errors.append(f"target exists: {new}/{rel.as_posix()}")
            elif not any(new == o or new.startswith(o + "/") for o in moves):
                errors.append(f"target exists: {new}")
    errors += [f"same target: {' and '.join(olds)}" for olds in targets.values() if len(olds) > 1]
    return errors


def between(target, start):
    return posixpath.relpath("/" + target, "/" + start)


def same_position(edge, src, dst):
    return between(dst, posixpath.dirname(src)) == between(edge["dst"], posixpath.dirname(edge["src"]))


def new_token(edge, mapped):
    src, dst = mapped(edge["src"]), mapped(edge["dst"])
    old = edge["token"]
    plain = old.replace("\\\\", "/").replace("\\", "/")
    if edge["form"] == "root":
        if dst == edge["dst"]:
            return None
        new = dst
    else:
        if same_position(edge, src, dst):
            return None
        new = between(dst, posixpath.dirname(src))
        if edge["form"] == "js":
            if not plain.endswith(Path(edge["dst"]).suffix) and new.endswith(Path(edge["dst"]).suffix):
                new = new[: -len(Path(edge["dst"]).suffix)]
            if plain.rsplit("/", 1)[-1] != "index" and new.endswith("/index") and not edge["dst"].endswith(plain + Path(edge["dst"]).suffix):
                new = new[: -len("/index")]
            if not new.startswith("."):
                new = "./" + new
        elif plain.startswith("./") and not new.startswith("."):
            new = "./" + new
    if new == posixpath.normpath(plain) or new == plain:
        return None
    if "\\\\" in old:
        return new.replace("/", "\\\\")
    return new.replace("/", "\\") if "\\" in old else new


def import_change(edge, mapped):
    src, dst = mapped(edge["src"]), mapped(edge["dst"])
    base = edge["base"]
    if src == edge["src"] and dst == edge["dst"]:
        return None
    if base in ("dir", "rel", "hack") and same_position(edge, src, dst):
        return None
    if base in ("root", "hack") and dst == edge["dst"]:
        return None
    module = dotted(dst)
    if module is None:
        return f"a folder in {dst} cannot be imported"
    stem = module.rsplit(".", 1)[-1]
    package = module.rsplit(".", 1)[0] if "." in module else ""
    written = "." * edge["level"] + edge["module"]
    if edge["stmt"] == "from":
        if edge["via"] == "module":
            return written, module, "from"
        if stem != edge["name"]:
            return f"module renamed, {edge['name']} is now {stem}"
        if not package:
            return f"{stem} moved to the root, write the import by hand"
        return written, package, "from"
    if edge["alias"]:
        return edge["module"], module, "import-as"
    if "." in edge["module"]:
        return "dotted import without alias, its uses must change too"
    if module == edge["module"]:
        return None
    if stem != edge["module"]:
        return f"module renamed, {edge['module']} is now {stem}"
    return edge["module"], (package, stem), "import-bare"


def rewrite_import(line, change):
    old, new, form = change
    if form == "from":
        done, count = re.subn(rf"^(\s*from\s+){re.escape(old)}(\s+import\b)", lambda m: m.group(1) + new + m.group(2), line)
        if count:
            return done
        return line if re.match(rf"^\s*from\s+{re.escape(new)}\s+import\b", line) else None
    if form == "import-as":
        done, count = re.subn(rf"^(\s*import\s+){re.escape(old)}(\s+as\b)", lambda m: m.group(1) + new + m.group(2), line)
        return done if count else None
    package, stem = new
    done, count = re.subn(rf"^(\s*)import\s+{re.escape(old)}(\s*(?:#.*)?)$", lambda m: f"{m.group(1)}from {package} import {stem}{m.group(2)}", line.rstrip("\r"))
    return done + ("\r" if line.endswith("\r") else "") if count else None


def compute(scan, moves):
    mapped = mapper(moves)
    edits = collections.defaultdict(lambda: collections.defaultdict(lambda: {"spans": [], "imports": []}))
    manual = []
    for e in scan.edges:
        if e["how"] == "path" or e["how"] == "js":
            new = new_token(e, mapped)
            if new is not None:
                edits[e["src"]][e["line"]]["spans"].append((e["start"], e["end"], new))
        elif e["how"] in ("import", "import~"):
            change = import_change(e, mapped)
            if isinstance(change, str):
                manual.append((e["src"], e["line"], e["token"], change))
            elif change:
                if e["how"] == "import~":
                    manual.append((e["src"], e["line"], e["token"], f"found only through a path hack, should import {dotted(mapped(e['dst']))}"))
                else:
                    edits[e["src"]][e["line"]]["imports"].append((change, e["token"]))
        elif posixpath.dirname(mapped(e["src"])) != posixpath.dirname(mapped(e["dst"])) and mapped(e["dst"]) != e["dst"]:
            manual.append((e["src"], e["line"], e["token"], f"name only, the file is now at {mapped(e['dst'])}"))
    return edits, manual, fragile_lines(scan, moves, mapped)


def fragile_lines(scan, moves, mapped):
    words = {part for key in moves for part in key.split("/") if len(part) > 1}
    named = re.compile(r"(?<![\w\-])(?:" + "|".join(map(re.escape, sorted(words, key=len, reverse=True))) + r")(?![\w\-])") if words else None
    out, texts = [], {}
    for rel, kind, number in scan.fragile:
        moved = mapped(rel) != rel
        if moved and kind in ("sys-path", "parents", "file-dir"):
            out.append([rel, kind, number])
            continue
        if rel not in texts:
            try:
                texts[rel] = read_text(scan.root / rel).split("\n")
            except (OSError, UnicodeDecodeError):
                texts[rel] = []
        line = texts[rel][number - 1] if number <= len(texts[rel]) else ""
        if named and named.search(line):
            out.append([rel, kind, number])
    return out


def apply_edits(text, per_line, manual, src):
    lines = text.split("\n")
    count = 0
    for number, change in per_line.items():
        line = lines[number - 1]
        for start, end, new in sorted(set(change["spans"]), reverse=True):
            line = line[:start] + new + line[end:]
            count += 1
        for item, token in change["imports"]:
            done = rewrite_import(line, item)
            if done is None:
                manual.append((src, number, token, "the import statement has a form the script does not rewrite"))
            else:
                count += done != line
                line = done
        lines[number - 1] = line
    return "\n".join(lines), count


def move_tree(root, old, new, done):
    source, target = root / old, root / new
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.is_dir() and source.is_dir():
        for child in sorted(source.iterdir()):
            move_tree(root, f"{old}/{child.name}", f"{new}/{child.name}", done)
        source.rmdir()
    else:
        os.rename(source, target)
        done.append((old, new))


def prune(root, rel):
    folder = (root / rel).parent
    while folder != root and folder.is_dir() and not any(folder.iterdir()):
        folder.rmdir()
        folder = folder.parent


def reverse_moves(root, done):
    for old, new in reversed(done):
        (root / old).parent.mkdir(parents=True, exist_ok=True)
        os.rename(root / new, root / old)
        prune(root, new)


def moved_sources(root, patterns, moves):
    mapped = mapper(moves)
    out = []
    for pattern in patterns:
        if pattern.startswith("~"):
            out.append(pattern)
            continue
        parts = pattern.split("/")
        fixed = next((i for i, part in enumerate(parts) if "*" in part or "?" in part), len(parts))
        prefix, tail = "/".join(parts[:fixed]), "/".join(parts[fixed:])
        out.append("/".join(filter(None, [mapped(prefix), tail])))
        wanted = pattern if tail else pattern.rstrip("/") + "/*"
        for old, new in moves.items():
            if not prefix or not old.startswith(prefix + "/") or new.startswith(mapped(prefix) + "/"):
                continue
            path = root / old
            if path.is_file():
                if fnmatch.fnmatch(old, wanted):
                    out.append(new)
            elif any(p.is_file() and fnmatch.fnmatch(p.relative_to(root).as_posix(), wanted) for p in path.rglob("*")):
                out.append(f"{new}/{tail}" if tail else new)
    return list(dict.fromkeys(out))


def moved_manifest(root, original, current, moves):
    try:
        manifest = json.loads(current)
        changed = False
        for doc, old in zip(manifest["docs"], json.loads(original)["docs"]):
            sources = moved_sources(root, old.get("sources", []), moves)
            changed = changed or sources != doc.get("sources", [])
            doc["sources"] = sources
    except (ValueError, KeyError, TypeError, AttributeError):
        return current
    return json.dumps(manifest, ensure_ascii=False, indent=1) + "\n" if changed else current


def command_apply(args):
    root = Path(args.root).resolve()
    if not args.live and not any((folder / ".git").exists() for folder in (root, *root.parents)):
        sys.exit("error\tthis folder is not in a git repository, so the move would happen where people work, with no branch. "
                 "Open one with shadow.py start and apply there, or pass --live for a folder nobody uses.")
    moves = load_plan(args.moves)
    errors = validate(root, moves)
    if errors:
        print("\n".join(f"error\t{e}" for e in errors))
        sys.exit(1)
    scan = Scan(root)
    edits, manual, fragile = compute(scan, moves)
    mapped = mapper(moves)
    stamp = time.strftime("%Y%m%d-%H%M%S")
    state = root / STATE / stamp
    (state / "orig").mkdir(parents=True)
    (root / STATE / ".gitignore").write_bytes(b"*\n")
    done, edited, auto = [], [], 0
    planned = {}
    for index, (src, per_line) in enumerate(sorted(edits.items())):
        text = read_text(root / src)
        new_text, count = apply_edits(text, per_line, manual, src)
        if new_text != text:
            backup = f"{index:05d}"
            (state / "orig" / backup).write_bytes(text.encode("utf-8"))
            planned[src] = new_text
            edited.append({"src": src, "after": mapped(src), "orig": backup})
            auto += count
    if (root / MANIFEST).is_file():
        text = read_text(root / MANIFEST)
        current = planned.get(MANIFEST, text)
        new_text = moved_manifest(root, text, current, moves)
        if new_text != current:
            if MANIFEST not in planned:
                (state / "orig" / "manifest").write_bytes(text.encode("utf-8"))
                edited.append({"src": MANIFEST, "after": mapped(MANIFEST), "orig": "manifest"})
            planned[MANIFEST] = new_text
    try:
        for old in sorted(moves, key=len, reverse=True):
            move_tree(root, old, moves[old], done)
            prune(root, old)
        for item in edited:
            (root / item["after"]).write_bytes(planned[item["src"]].encode("utf-8"))
    except OSError as error:
        reverse_moves(root, done)
        for item in edited:
            shutil.copyfile(state / "orig" / item["orig"], root / item["src"])
        print(f"error\t{error}; everything was put back")
        sys.exit(1)
    after = Scan(root)
    checks = {}
    for rel, (kind, _) in scan.files.items():
        if kind == "code" and is_test(rel) and (root / mapped(rel)).is_file():
            try:
                checks[mapped(rel)] = check_count(read_text(root / mapped(rel)))
            except (OSError, UnicodeDecodeError):
                pass
    journal = {"checks": checks, "moves": moves, "done": done, "edited": edited, "manual": manual, "fragile": fragile,
               "hashes": after.hashes, "logic": after.logic,
               "before": [e for e in scan.edges if e["how"] in HARD],
               "files": sorted(f for f, (k, _) in scan.files.items() if k == "code"), "all": sorted(scan.files)}
    (state / "journal.json").write_text(json.dumps(journal, ensure_ascii=False), encoding="utf-8")
    print(f"STAMP\t{stamp}\nMOVED\t{len(done)}\nREWRITTEN\t{auto} references in {len(edited)} files\nMANUAL\t{len(manual)}\nFRAGILE\t{len(fragile)}")
    for row in manual[:args.limit]:
        print("manual\t" + f"{row[0]}:{row[1]}\t{row[2]}\t{row[3]}")
    for row in fragile[:args.limit]:
        print(f"fragile\t{row[0]}:{row[2]}\t{row[1]}")
    print(f"Next: fix the manual and fragile lines, then run: verify {args.root} {stamp}")


def command_plan(args):
    root = Path(args.root).resolve()
    moves = load_plan(args.moves)
    errors = validate(root, moves)
    for e in errors:
        print(f"error\t{e}")
    if errors:
        sys.exit(1)
    scan = Scan(root)
    edits, manual, fragile = compute(scan, moves)
    mapped = mapper(moves)
    moved_code = [f for f, (k, _) in scan.files.items() if k == "code" and mapped(f) != f]
    unimportable = sorted({mapped(f) for f in moved_code if f.endswith(".py") and dotted(mapped(f)) is None})
    auto = changed = 0
    for src, per_line in edits.items():
        text = read_text(root / src)
        new_text, count = apply_edits(text, per_line, manual, src)
        auto += count
        changed += new_text != text
    print(f"MOVES\t{len(moves)}\nCODE MOVED\t{len(moved_code)}\nAUTO\t{auto} references in {changed} files\nMANUAL\t{len(manual)}\nFRAGILE\t{len(fragile)}\nUNIMPORTABLE\t{len(unimportable)}")
    for row in manual[:args.limit]:
        print("manual\t" + f"{row[0]}:{row[1]}\t{row[2]}\t{row[3]}")
    for row in fragile[:args.limit]:
        print(f"fragile\t{row[0]}:{row[2]}\t{row[1]}")
    for rel in unimportable[:args.limit]:
        print(f"unimportable\t{rel}")


def syntax_errors(root, scan, targets):
    out = []
    node = shutil.which("node")
    for rel in sorted(targets):
        suffix = Path(rel).suffix.lower()
        path = root / rel
        if suffix == ".py":
            try:
                compile(read_text(path), rel, "exec")
            except (SyntaxError, ValueError, UnicodeDecodeError) as error:
                out.append((rel, type(error).__name__))
        elif suffix in {".js", ".cjs", ".mjs"} and node:
            run = subprocess.run([node, "--check", str(path)], capture_output=True)
            if run.returncode:
                out.append((rel, "node --check failed"))
    return out


def superseded_code(root):
    try:
        return json.loads((root / LEDGER).read_text(encoding="utf-8-sig")).get("legacy", [])
    except (OSError, ValueError, AttributeError):
        return []


def command_verify(args):
    root = Path(args.root).resolve()
    state = root / STATE / args.stamp
    journal = json.loads((state / "journal.json").read_text(encoding="utf-8"))
    mapped = mapper(journal["moves"])
    scan = Scan(root)
    found = collections.defaultdict(list)
    have = {(e["src"], e["dst"]) for e in scan.edges}
    for e in journal["before"]:
        src, dst = mapped(e["src"]), mapped(e["dst"])
        if src != dst and (src, dst) not in have and (src in scan.files or src in scan.dirs):
            found["lost"].append(f"{src}:{e['line']}\t{e['token']}\tused to reach {dst}")
    expected = {mapped(f) for f in journal["files"]}
    found["missing"] = [f for f in sorted(expected) if f not in scan.files and not (root / f).exists()]
    code = {f for f, (k, _) in scan.files.items() if k == "code"}
    changed = {f for f in code if journal["logic"].get(f) != scan.logic.get(f) and f in journal["logic"]}
    new = {f for f in code if f not in expected and Path(f).name != "__init__.py"}
    found["logic-changed"] = sorted(changed)
    found["new-code"] = sorted(new)
    tested = {e["dst"] for e in scan.edges if is_test(e["src"]) and e["how"] in {"import", "import~", "js", "path"}}
    stems = {Path(f).stem.removeprefix("test_").removesuffix("_test").split(".")[0] for f in code if is_test(f)}
    found["no-test"] = sorted(f for f in (changed | new) if not is_test(f) and f not in tested and Path(f).stem not in stems)
    for rel, before in journal.get("checks", {}).items():
        try:
            now = check_count(read_text(root / rel)) if (root / rel).is_file() else 0
        except (OSError, UnicodeDecodeError):
            continue
        if now < before:
            found["weaker-test"].append(f"{rel}\t{before} checks, now {now}")
    found["test-edited"] = sorted(f for f in changed if is_test(f))
    touched = {mapped(f) for f in journal["files"] if mapped(f) != f} | {i["after"] for i in journal["edited"]} | changed | new
    found["syntax"] = [f"{a}\t{b}" for a, b in syntax_errors(root, scan, {f for f in touched if f in scan.files})]
    keys = [k for k in journal["moves"] if not (root / k).exists()]
    paths = [k for k in keys if "/" in k or "." in k]
    names = [k for k in keys if k not in paths]
    pieces = []
    if paths:
        pieces.append(r"(?:(?<![\w.\-/])|(?<=\}/))(?:" + "|".join(map(re.escape, sorted(paths, key=len, reverse=True))) + r")(?![\w\-])")
    if names:
        joined = "|".join(map(re.escape, names))
        pieces.append(rf"""(?<=["'])(?:{joined})(?=["'])|(?:(?<![\w.\-/])|(?<=\}}/))(?:{joined})(?=/)""")
    if pieces:
        pattern = re.compile("|".join(pieces))
        superseded = superseded_code(root)
        for rel, (kind, size) in scan.files.items():
            if Path(rel).suffix.lower() in TEXT and size <= MAX_READ and not any(claims(p, rel) for p in superseded):
                try:
                    text = read_text(root / rel)
                except (UnicodeDecodeError, OSError):
                    continue
                for number, line in enumerate(text.split("\n"), 1):
                    if len(line) <= MAX_LINE:
                        for hit in pattern.findall(line):
                            if not (root / hit).exists() and not (root / posixpath.dirname(rel) / hit).exists():
                                found["old-mention"].append(f"{rel}:{number}\t{hit}")
    blocking = ("lost", "missing", "syntax", "no-test", "weaker-test")
    for kind in blocking + ("logic-changed", "test-edited", "new-code", "old-mention"):
        rows = found[kind]
        print(f"{kind.upper()}\t{len(rows)}")
        for row in rows[:args.limit]:
            print(f"{kind}\t{row}")
    failed = sum(len(found[k]) for k in blocking)
    print(f"FAILED\t{failed}" if failed else "VERIFIED")
    sys.exit(1 if failed else 0)


def command_undo(args):
    root = Path(args.root).resolve()
    state = root / STATE / args.stamp
    journal = json.loads((state / "journal.json").read_text(encoding="utf-8"))
    later = []
    for rel, value in journal["hashes"].items():
        path = root / rel
        if not path.is_file() or sha(path.read_bytes()) != value:
            later.append(rel)
    if later and not args.force:
        print(f"CHANGED SINCE APPLY\t{len(later)}")
        for rel in later[:args.limit]:
            print(f"changed\t{rel}")
        print("Undo reverses the moves and restores rewritten files, so later edits to those files are lost. Pass --force to go ahead.")
        sys.exit(1)
    reverse_moves(root, [tuple(pair) for pair in journal["done"]])
    for item in journal["edited"]:
        shutil.copyfile(state / "orig" / item["orig"], root / item["src"])
    (state / "journal.json").write_text(json.dumps({**journal, "undone": True}, ensure_ascii=False), encoding="utf-8")
    print(f"RESTORED\t{len(journal['done'])} moves, {len(journal['edited'])} files")


def command_map(args):
    scan = Scan(args.root)
    print(f"FILES\t{len(scan.files)}\nREFERENCES\t{len(scan.edges)}")
    if args.out:
        out = Path(args.out)
        out.parent.mkdir(parents=True, exist_ok=True)
        payload = {"files": scan.files, "dirs": sorted(scan.dirs), "bulk": scan.bulk, "edges": scan.edges, "fragile": scan.fragile, "undecodable": scan.undecodable}
        out.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
        print(f"MAP\t{out.as_posix()}")
    print()
    summary(scan)


def git_list(*where):
    try:
        out = subprocess.run(["git", *where, "ls-files", "-co", "--exclude-standard", "-z"], capture_output=True, timeout=300)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return [n.decode("utf-8", "replace") for n in out.stdout.split(b"\0") if n] if out.returncode == 0 else None


def root_files(root):
    """What git would list if the folder were a repository, or None without git."""
    bare = Path(tempfile.mkdtemp(prefix="ledger-git-"))
    try:
        subprocess.run(["git", "init", "-q", "--bare", str(bare)], capture_output=True, timeout=60)
        return git_list("--git-dir", str(bare), "--work-tree", str(root))
    finally:
        shutil.rmtree(bare, ignore_errors=True)


def project_files(root):
    """Git's view of the files: ignored ones left out. A folder that is not a repository is read as if it were one,
    so its .gitignore files count, and each repository inside it is listed by its own git."""
    names = None
    if (root / ".git").exists():
        names = git_list("-C", str(root))
    elif shutil.which("git"):
        names = root_files(root)
    home = project_root.main_checkout(root) or root
    if names is not None and not (home / ".git").exists():
        for sub in [n for n in names if n.endswith("/") and not left_out(root / n)]:
            names += [sub + n for n in git_list("-C", str(root / sub)) or []]
    if names is None:
        names = []
        for folder, dirs, files in os.walk(root):
            here = Path(folder)
            dirs[:] = [d for d in dirs if not left_out(here / d)]
            names += [(here / n).relative_to(root).as_posix() for n in files]
    return sorted(n for n in names if not n.endswith("/") and not set(n.split("/")[:-1]) & SKIP_DIRS and (root / n).is_file())


def is_entry(root, rel):
    if rel.endswith(".py"):
        try:
            return "__main__" in (root / rel).read_text(encoding="utf-8", errors="replace")[:MAX_READ]
        except OSError:
            return False
    if posixpath.basename(rel) == "package.json":
        try:
            return bool(json.loads((root / rel).read_text(encoding="utf-8-sig")).get("scripts"))
        except (OSError, ValueError, AttributeError):
            return False
    return False


def claims(pattern, rel):
    pattern = pattern.strip()
    while pattern.startswith("./"):
        pattern = pattern[2:]
    return rel.startswith(pattern) if pattern.endswith("/") else fnmatch.fnmatch(rel, pattern)


def listed_path(entry):
    head = entry.split("::")[0].split("#")[0].strip()
    return head if head and " " not in head and ("/" in head or "." in head) else None


def test_file(rel):
    name = posixpath.basename(rel)
    return Path(name).suffix.lower() in SCRIPT and (name.startswith("test_") or any(m in name for m in ("_test.", ".test.", ".spec.")))


def mentioned(rel, text):
    folder = posixpath.dirname(rel)
    if posixpath.basename(rel) == "package.json":
        return (folder and folder in text) or (not folder and re.search(r"\b(npm|pnpm|yarn|bun)\b", text) is not None)
    module = rel[:-3].replace("/", ".") if rel.endswith(".py") else rel
    return rel in text or module in text or module.rsplit(".", 1)[-1] + ".py" in text and folder in text


GOAL_ROWS = ("UNSAID-GOAL", "UNKNOWN-GOAL", "SERVES-NO-GOAL", "SERVES-ENDED-GOAL", "GOAL-WITHOUT-UNIT")


def goals_of(root, units):
    """Whether goals.md has ids, its items without one, and what the units' `goals` leave open. Only the first two rows are faults of the
    ledger; the rest are for the user: code for no goal, code whose goals all ended, and a live goal nothing here serves."""
    aims = {label: [] for label in GOAL_ROWS}
    try:
        found, bare, _ = goals.parse((root / goals.FILE).read_text(encoding="utf-8-sig"))
    except (OSError, UnicodeDecodeError):
        return False, [], aims
    served = set()
    for name, unit in units.items() if found else ():
        if unit.get("outside"):
            continue
        given = unit.get("goals")
        if not isinstance(given, list):
            aims["UNSAID-GOAL"].append(name)
            continue
        served.update(given)
        aims["UNKNOWN-GOAL"] += [f"{name}\t{gid}\tnot in goals.md, so it is done or never was" for gid in given if gid not in found]
        states = {found[gid]["state"] for gid in given if gid in found}
        if not given:
            aims["SERVES-NO-GOAL"].append(name)
        elif states and "live" not in states:
            aims["SERVES-ENDED-GOAL"].append(f"{name}\t{' '.join(given)}")
    aims["GOAL-WITHOUT-UNIT"] = [f"{gid}\t{goals.title(goal)}" for gid, goal in found.items() if goal["state"] == "live" and gid not in served]
    return bool(found), [f"{goals.FILE.as_posix()}:{line}\t{goals.cut(text, goals.TITLE_CHARS)}" for line, text in bare], aims


def command_ledger(args):
    root = Path(args.root).resolve()
    path = root / args.file
    if not path.is_file():
        print(f"FAILED\tno ledger at {args.file}")
        return 1
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    units = data.get("units") or {}
    patterns = [(name, p) for name, unit in units.items() for p in unit.get("paths", [])]
    patterns += [("legacy", p) for p in data.get("legacy", [])]
    context = data.get("context", [])
    away = [p for p in context if Path(p).expanduser().is_absolute()]
    inside = [p for p in context if p not in away]
    patterns += [("context", p) for p in inside]
    files = project_files(root)
    unclaimed = [rel for rel in files if rel != args.file and not any(claims(p, rel) for _, p in patterns)]
    empty = [f"{name}\t{p}" for name, p in patterns if not any(claims(p, rel) for rel in files)]
    missing = [f"{name}\t{kind}\t{entry}" for name, unit in units.items() for kind in ("contracts", "tests")
               for entry in unit.get(kind, []) if listed_path(entry) and not (root / listed_path(entry)).exists()]
    missing += [f"context\t{p}" for p in away if not Path(p).expanduser().exists()]
    exempt = [p for _, unit in units.items() if unit.get("outside") for p in unit.get("paths", [])] + data.get("legacy", [])
    own = [rel for rel in files if not any(claims(p, rel) for p in exempt)]
    tests = [listed_path(t) for unit in units.values() for t in unit.get("tests", []) if listed_path(t)]
    unlisted_tests = [rel for rel in own if test_file(rel) and not any(rel == t or (t.endswith("/") or "*" in t) and claims(t, rel) for t in tests)]
    entries = " ".join(e for unit in units.values() for e in unit.get("entry", [])).replace("\\", "/")
    unlisted_entries = [rel for rel in own if is_entry(root, rel) and not mentioned(rel, entries)]
    unlisted_context = [rel for rel in own if agent_text(rel) and not any(claims(p, rel) for p in inside)]
    held = [Path(p).expanduser().resolve() for p in away]
    unlisted_context += [folder.as_posix() for _, folder in places.places(root) if not any(h == folder or h in folder.parents for h in held)]
    numbered, unnumbered, aims = goals_of(root, units)
    print(f"UNITS\t{len(units)}\tFILES\t{len(files)}\tCONTEXT\t{len(context)}")
    for label, rows in (("UNCLAIMED", unclaimed), ("EMPTY", empty), ("MISSING", missing),
                        ("UNLISTED-TEST", unlisted_tests), ("UNLISTED-ENTRY", unlisted_entries), ("UNLISTED-CONTEXT", unlisted_context),
                        ("UNNUMBERED-GOAL", unnumbered), *((label, aims[label]) for label in GOAL_ROWS if numbered)):
        print(f"{label}\t{len(rows)}")
        for row in rows[:args.limit]:
            print(f"  {row}")
        if len(rows) > args.limit:
            print(f"  (+{len(rows) - args.limit} more)")
    for name, unit in units.items():
        counts = "\t".join(f"{k} {len(unit.get(k, []))}" for k in ("entry", "contracts", "tests", "checks"))
        print(f"unit\t{name}\t{counts}")
    return 1 if unclaimed or empty or missing or unlisted_tests or unlisted_entries or unlisted_context or unnumbered or aims["UNSAID-GOAL"] or aims["UNKNOWN-GOAL"] else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("map", help="every file and reference, with smells, clusters, hubs and folder cycles")
    p.add_argument("root")
    p.add_argument("--out")
    p = sub.add_parser("ledger", help="every file claimed by a unit, legacy or context, every pattern matching, every listed contract, test and context path present, every test, entry and agent text listed, the plugin copy, memory and scheduled tasks outside included")
    p.add_argument("root")
    p.add_argument("--file", default=LEDGER)
    p.add_argument("--limit", type=int, default=40)
    p = sub.add_parser("plan", help="check a move plan and list what it would change; writes nothing")
    p.add_argument("root")
    p.add_argument("moves")
    p.add_argument("--limit", type=int, default=60)
    p = sub.add_parser("apply", help="move files and rewrite references, keeping what undo needs")
    p.add_argument("root")
    p.add_argument("moves")
    p.add_argument("--live", action="store_true", help="move files in a folder that has no branch to go back to")
    p.add_argument("--limit", type=int, default=60)
    p = sub.add_parser("verify", help="after apply: lost references, syntax, changed code without a test, tests with fewer checks, old mentions")
    p.add_argument("root")
    p.add_argument("stamp")
    p.add_argument("--limit", type=int, default=60)
    p = sub.add_parser("undo", help="reverse an apply")
    p.add_argument("root")
    p.add_argument("stamp")
    p.add_argument("--force", action="store_true")
    p.add_argument("--limit", type=int, default=30)
    args = parser.parse_args()
    commands = {"map": command_map, "ledger": command_ledger, "plan": command_plan, "apply": command_apply,
                "verify": command_verify, "undo": command_undo}
    sys.exit(commands[args.command](args) or 0)


if __name__ == "__main__":
    main()

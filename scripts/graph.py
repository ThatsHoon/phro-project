"""The code and document graph of one checkout: symbols, who calls them, the document sections that name them, and
the subsystems they and their documents form. One SQLite file per checkout in the user's cache, no daemon; every query first re-reads the files that changed.

  graph.py find "<name or words>" [--root DIR] [--limit N]   ranked places in the code and documents
  graph.py impact "<name | path::name>" [--root DIR] [--depth N] [--all]   callers, tests, documents and subsystem of a symbol
  graph.py impact "<path | doc::heading>"   what a document names and what links to it; who imports a code file
  graph.py index [DIR] [--full]     build or refresh the index (the SessionStart hook runs it in the background)
  graph.py status [DIR]             what the index holds
  graph.py setup                    the venv with tree-sitter, for languages other than Python
  graph.py hook                     SessionStart: start a refresh, print the standing rule
                                    PreToolUse on Edit: name the callers and documents of the symbol about to change,
                                    or the paths a document edit names that are not on disk, once a session
                                    PostToolBatch: the same after a command changed a code file, the copies of one just
                                    opened, and what a search for one symbol did not show (called by read.py hook)

Exit codes: 0 answered, 2 the index is not built yet, 3 the name is ambiguous (candidates listed), 4 nothing matches.
An edge is EXTRACTED when the source states it (a local definition, an import, self) and INFERRED when only the name
matches."""
import ast
import contextlib
import difflib
import hashlib
import json
import os
import re
import shlex
import shutil
import sqlite3
import subprocess
import sys
import threading
import time
import warnings
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
SKIP_DIRS = {".git", "node_modules", "__pycache__", ".pytest_cache", "venv", ".venv", "dist", "build", "target",
             ".mypy_cache", ".ruff_cache", ".phro-project", "graphify-out"}
CODE = {".py": "python", ".js": "javascript", ".jsx": "javascript", ".mjs": "javascript", ".cjs": "javascript",
        ".ts": "typescript", ".mts": "typescript", ".cts": "typescript", ".tsx": "tsx", ".go": "go", ".rs": "rust",
        ".java": "java", ".kt": "kotlin", ".kts": "kotlin"}
TEXT_DOCS = {".md", ".mdx", ".rst", ".adoc", ".txt", ".ipynb"}
SKIP_FORMATS = {"picture", "pst", "mbox", "jet"}
MAX_BYTES = 1_500_000
MINIFIED_LINE = 1000
CONVERT_SECONDS = 90
CONVERT_BUDGET = 180
CONVERT_JOBS = 4
READ_JOBS = min(4, os.cpu_count() or 1)
READ_ALONE = 200
RETRY_SECONDS = 86400
LOCK_STALE = 900
LOCK_WAIT = 60
INDEX_VERSION = 5
CONSTANT = re.compile(r"[A-Z][A-Z0-9]*_[A-Z0-9_]+|[A-Z]{4,}")
SCRIPT_LANGS = {"javascript", "typescript", "tsx", "kotlin"}
FAMILY = {"typescript": "javascript", "tsx": "javascript", "kotlin": "java"}
BUILTIN_METHODS = {n for t in (str, bytes, list, dict, set, tuple, int, float) for n in dir(t)}
SCRIPT_METHODS = set("""add all any apply at catch clear concat delete endsWith entries every filter find findIndex flat flatMap
    forEach get has includes indexOf join keys let map match padStart pop push reduce repeat replace reverse set shift slice
    some sort splice split startsWith substring test then toFixed toLowerCase toString toUpperCase trim unshift values""".split())
JS_GLOBALS = {"console", "document", "window", "Math", "Object", "Date", "Array", "JSON", "Promise", "Number", "String",
              "localStorage", "navigator", "location", "process"}
SECTION_CHARS = 3000
SENTENCE_CHARS = 160
UNREAD_SHOWN = 10
SPANS_SECONDS = 3
HOOK_WAIT = 1
NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0
GIT_SECONDS = 60
LOOSE_FILES = 20_000
BUDGET_CHARS = 2400
PER_FILE = 2
EXTRA_AFTER_EXACT = 3
BELOW_FILES = 12
EDIT_CALLERS = 6
CALLER_LINES = 14
CALLERS_SHOWN = 80
CALLER_CHARS = 5600
SEARCH_NOTES = 2
SEARCH_CALLERS = 4
SEARCH_NAME = re.compile(r"[A-Za-z_][A-Za-z0-9_]{4,}")
SEARCH_COMMAND = re.compile(r"(?:^|[;&\n])\s*(?:grep|rg)\s+(?:-\S+\s+)*(?:\"([^\"]*)\"|'([^']*)'|(\S+))")
DOC_VOTES = 2
COPY_LINES = 20
COPY_ALIKE = 0.5
COPY_NAMES = 3
COPIES_SHOWN = 6
COPY_GROUPS = 3
DIFF_LINES = 30
DIFF_WIDTH = 160
COMPARES = re.compile(r"\b(?:diff|cmp|comm|md5sum|sha\d+sum|hash-object|Compare-Object|Get-FileHash)\b")
WRITES = re.compile(r">|\b(?:python3?|py|node|npx|ruby|perl|sed\s+-\w*i|tee|patch|git\s+apply|mv|cp|Set-Content|Add-Content|Out-File|"
                    r"Copy-Item|Move-Item|WriteAll\w+)\b", re.I)
HUNK = re.compile(r"@@ -\d+(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
DIFF_SECONDS = 3
CHANGED_TOLD = 6
CHANGED_SECONDS = 5
RUNS_FIND = re.compile(r"\bgraph\.py[\"']?\s+find\b")
FOUND_FILE = re.compile(r"^(\S.*?):\d+ ", re.M)
OPENS = re.compile(r"\b(?:cat|sed\s+-n|head|tail|Get-Content)\b")
SHELL_PATH = re.compile(r"[^\s\"';|&]+\.\w+")
SHELL_FOLDER = re.compile(r"\bcd\s+\"?([^\"&;|\n]+?)\"?\s*(?:&&|;|\n)")
SHOWS_CODE = re.compile(r"\w\.(" + "|".join(e[1:] for e in CODE) + r")\b")
TOLD_SECONDS = 7 * 86400
CORE_DOCS = "docs/core/"
AREA_NAMES = 5
CHILD = "PHRO_GRAPH_CHILD"
RULE = ("Code and document graph, `python -I -X utf8 \"{script}\" <command>`: before changing a function, class or "
        "method that other code may use, run `impact <name>` and read its callers, tests and documents; before "
        "rewriting a document, `impact <path>` lists the code it names, the documents that link to it and the paths it "
        "names that are gone; to find where something is done or decided, run `find \"<name or words>\"` before grepping.")
LOOSE = (f"No graph here: this folder is not a git checkout and git could not list it, or it holds more than "
         f"{LOOSE_FILES} code and document files. Pass --root <one project folder>.")
STOP = set("a an and are as at be by for from how in into is it its of on or that the this to was were what when "
           "where which who with does do did".split())
SCHEMA = """
create table if not exists files(path text primary key, mtime integer, size integer, kind text, cluster integer);
create table if not exists nodes(id integer primary key, kind text, name text, qual text, file text, line integer,
  end integer, doc text);
create index if not exists nodes_file on nodes(file);
create index if not exists nodes_name on nodes(name);
create table if not exists imports(file text, local text, module text, name text);
create index if not exists imports_file on imports(file);
create table if not exists uses(file text, src text, name text, recv text, rel text, line integer);
create index if not exists uses_file on uses(file);
create table if not exists edges(src integer, dst integer, rel text, conf text, line integer);
create index if not exists edges_dst on edges(dst);
create index if not exists edges_src on edges(src);
create table if not exists clusters(id integer primary key, label text, size integer);
create table if not exists meta(key text primary key, value text);
create table if not exists unread(path text primary key, why text, at integer);
create table if not exists converted(path text primary key, text text);
create table if not exists bodies(file text, qual text, digest text, at real, primary key(file, qual));
create table if not exists told(session text, symbol text, at integer, primary key(session, symbol));
"""
FTS_KEEPS_TEXT = sqlite3.sqlite_version_info < (3, 43)
FTS = ("create virtual table if not exists fts using fts5(name, qual, doc, body, path, tokenize='porter unicode61'"
       + ("" if FTS_KEEPS_TEXT else ", content='', contentless_delete=1") + ")")


def cache_base() -> Path:
    env = os.environ.get("PHRO_GRAPH_DIR")
    if env:
        return Path(env)
    sys.path.append(str(HERE))
    from reader import cache
    return cache.venv_base() / "graph"


def db_path(root) -> Path:
    key = hashlib.sha256(os.path.normcase(str(Path(root).resolve())).encode("utf-8")).hexdigest()[:16]
    return cache_base() / f"{key}.sqlite"


def venv_python() -> Path:
    venv = cache_base().parent / "graph-venv"
    return venv / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python3")


def connect(root, create=True, wait=15):
    path = db_path(root)
    if not create and not path.is_file():
        return None
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(str(path), timeout=wait)
    db.execute("pragma journal_mode=wal")
    db.execute("pragma synchronous=normal")
    old = db.execute("select sql from sqlite_master where name='fts'").fetchone()
    if old and ("contentless_delete" not in old[0]) != FTS_KEEPS_TEXT:
        db.executescript("drop table fts; " + " ".join(
            f"delete from {t};" for t in ("files", "nodes", "imports", "uses", "edges", "clusters", "meta")))
    db.executescript(SCHEMA + FTS)
    if db.execute("pragma user_version").fetchone()[0] < INDEX_VERSION:
        db.execute("update files set mtime=0")
        db.execute(f"pragma user_version={INDEX_VERSION}")
        db.commit()
    return db


def is_test(path: str) -> bool:
    parts = path.lower().split("/")
    name = parts[-1]
    return (any(p in ("tests", "test", "__tests__", "testdata", "fixtures") for p in parts[:-1])
            or name.startswith("test_") or re.search(r"(_test|\.test|\.spec)\.\w+$", name) is not None)


def words(name: str) -> str:
    return " ".join(re.findall(r"[A-Za-z][a-z]+|[A-Z]+(?![a-z])|\d+", name))


def git_names(*where):
    """The files git sees from `where` (tracked, and untracked but not ignored), or None when git cannot say."""
    try:
        skip = [a for d in sorted(SKIP_DIRS) for a in ("-x", d + "/")]
        r = subprocess.run(["git", *where, "ls-files", "-co", "--exclude-standard", *skip, "-z"],
                           capture_output=True, timeout=GIT_SECONDS, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return None
    return [n for n in r.stdout.decode("utf-8", "replace").split("\0") if n] if r.returncode == 0 else None


def empty_repo() -> Path:
    path = cache_base() / "empty.git"
    if not (path / "HEAD").is_file():
        path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["git", "init", "-q", "--bare", str(path)], capture_output=True, timeout=GIT_SECONDS,
                       creationflags=NO_WINDOW)
    return path


def walked(root: Path):
    for d, dirs, files in os.walk(root):
        dirs[:] = [x for x in dirs if x not in SKIP_DIRS and not (Path(d, x) / ".git").exists()]
        rel = os.path.relpath(d, root).replace(os.sep, "/")
        yield from (f if rel == "." else f"{rel}/{f}" for f in files)


def listing(root: Path):
    """{relative posix path: (mtime_ns, size)} of the files the index reads. A repository gives git's view (ignored
    files and nested checkouts left out). A folder that is not one gives git's view of it as if it were (its
    .gitignore files count) plus each checkout inside it; None when it holds more files than one project does."""
    repo = (root / ".git").exists()
    if repo:
        names = git_names("-C", str(root))
    elif shutil.which("git"):
        names = git_names("--git-dir", str(empty_repo()), "--work-tree", str(root))
        if names is None:
            return None
        subs = [n for n in names if n.endswith("/")]
        inner = {}
        threads = [threading.Thread(target=lambda s=s: inner.update({s: git_names("-C", str(root / s))})) for s in subs]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        for s in subs:
            names += [s + n for n in inner.get(s) or []]
    else:
        names = None
    out = {}
    for n in walked(root) if names is None else names:
        if n.endswith("/") or kind_of(n) is None or any(p in SKIP_DIRS for p in n.split("/")[:-1]):
            continue
        try:
            st = os.stat(root / n)
        except OSError:
            continue
        out[n] = (st.st_mtime_ns, st.st_size)
        if not repo and len(out) > LOOSE_FILES:
            return None
    return out


def kind_of(path: str):
    if path.rsplit("/", 1)[-1].startswith("~$"):
        return None
    ext = os.path.splitext(path)[1].lower()
    if ext in CODE:
        return "code"
    if ext in TEXT_DOCS:
        return "doc"
    return "bin" if formats().get(ext[1:]) not in (None, *SKIP_FORMATS) else None


_FORMATS = None


def formats():
    global _FORMATS
    if _FORMATS is None:
        scope = {}
        try:
            exec((HERE / "reader" / "exts.py").read_text(encoding="utf-8"), scope)
        except OSError:
            pass
        _FORMATS = scope.get("FORMATS", {})
    return _FORMATS


def body_words(lines, start, end) -> str:
    seen = []
    for token in re.findall(r"[A-Za-z_][A-Za-z0-9_]{2,}", "\n".join(lines[start - 1:end])):
        if token not in seen:
            seen.append(token)
            if len(seen) == 80:
                break
    return " ".join(f"{t} {words(t)}" for t in seen)


def py_extract(src: str, path: str):
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        tree = ast.parse(src)
    lines = src.split("\n")
    defs = [dict(kind="file", name=Path(path).stem, qual="", line=1, end=len(lines),
                 doc=(ast.get_docstring(tree) or "")[:600], body="")]
    imports, uses, constants = [], [], set()

    def target(node):
        if isinstance(node, ast.Name):
            return node.id, None
        if isinstance(node, ast.Attribute):
            return node.attr, node.value.id if isinstance(node.value, ast.Name) else "?"
        return None, None

    def bound_names(node):
        if isinstance(node, (ast.Tuple, ast.List)):
            return [n for e in node.elts for n in bound_names(e)]
        if isinstance(node, ast.Starred):
            return bound_names(node.value)
        return [node.id] if isinstance(node, ast.Name) else []

    def typed(scope, outer):
        """The variables of `scope`, a function or the module, whose class its text states: an annotated parameter, or a
        name bound once, to a call of a capitalized name. `outer` holds the enclosing scope's."""
        args = getattr(scope, "args", None)
        params = [*args.posonlyargs, *args.args, *args.kwonlyargs] if args else []
        bound = {a.arg: [a.annotation] for a in params}
        stack = list(ast.iter_child_nodes(scope))
        while stack:
            node = stack.pop()
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            stack += ast.iter_child_nodes(node)
            if isinstance(node, ast.Assign) and len(node.targets) == 1 and isinstance(node.targets[0], ast.Name) \
                    and isinstance(node.value, ast.Call):
                bound.setdefault(node.targets[0].id, []).append(node.value.func)
                stack.remove(node.targets[0])
            elif isinstance(node, ast.Name) and isinstance(node.ctx, ast.Store):
                bound.setdefault(node.id, []).append(None)
        kept = {k: v for k, v in outer.items() if k not in bound}
        return {**kept, **{k: v[0].id for k, v in bound.items()
                           if len(v) == 1 and isinstance(v[0], ast.Name) and v[0].id[:1].isupper()}}

    def walk(node, quals, in_class, types):
        for child in ast.iter_child_nodes(node):
            src_qual = ".".join(quals)
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                is_class = isinstance(child, ast.ClassDef)
                qual = ".".join(quals + [child.name])
                end = getattr(child, "end_lineno", child.lineno)
                defs.append(dict(kind="class" if is_class else ("method" if in_class else "function"),
                                 name=child.name, qual=qual, line=child.lineno, end=end,
                                 doc=(ast.get_docstring(child) or "")[:600],
                                 body=body_words(lines, child.lineno, end)))
                for base in (child.bases if is_class else []):
                    name, recv = target(base)
                    if name:
                        uses.append((qual, name, recv, "inherits", child.lineno))
                for dec in child.decorator_list:
                    walk(ast.Expr(dec), quals, in_class, types)
                walk(child, quals + [child.name], is_class, types if is_class else typed(child, types))
            elif isinstance(child, ast.Import):
                for a in child.names:
                    imports.append((a.asname or a.name.split(".")[0], a.name if a.asname else a.name.split(".")[0], None))
            elif isinstance(child, ast.ImportFrom):
                module = "." * child.level + (child.module or "")
                for a in child.names:
                    imports.append((a.asname or a.name, module, a.name))
            else:
                if isinstance(child, (ast.Assign, ast.AnnAssign)) and isinstance(node, (ast.Module, ast.ClassDef)):
                    targets = child.targets if isinstance(child, ast.Assign) else [child.target]
                    for name in (n for t in targets for n in bound_names(t) if CONSTANT.fullmatch(n)):
                        qual = ".".join(quals + [name])
                        if qual not in constants:
                            constants.add(qual)
                            end = getattr(child, "end_lineno", child.lineno)
                            defs.append(dict(kind="constant", name=name, qual=qual, line=child.lineno, end=end, doc="",
                                             body=body_words(lines, child.lineno, end)))
                if isinstance(child, ast.Call):
                    name, recv = target(child.func)
                    if name:
                        uses.append((src_qual, name, types.get(recv, recv), "calls", child.lineno))
                elif isinstance(child, ast.Name) and isinstance(child.ctx, ast.Load):
                    uses.append((src_qual, child.id, None, "uses", child.lineno))
                elif isinstance(child, ast.Attribute) and CONSTANT.fullmatch(child.attr) and isinstance(child.value, ast.Name):
                    uses.append((src_qual, child.attr, child.value.id, "uses", child.lineno))
                walk(child, quals, in_class, types)

    walk(tree, [], False, typed(tree, {}))
    return defs, imports, uses


TS_LANGS = {"javascript": ("tree_sitter_javascript", "language"), "typescript": ("tree_sitter_typescript", "language_typescript"),
            "tsx": ("tree_sitter_typescript", "language_tsx"), "go": ("tree_sitter_go", "language"),
            "rust": ("tree_sitter_rust", "language"), "java": ("tree_sitter_java", "language"),
            "kotlin": ("tree_sitter_kotlin", "language")}
TS_DEFS = {"function_declaration": "function", "generator_function_declaration": "function", "function_item": "function",
           "method_definition": "method", "method_declaration": "method", "constructor_declaration": "method",
           "class_declaration": "class", "abstract_class_declaration": "class", "interface_declaration": "class",
           "enum_declaration": "class", "record_declaration": "class", "struct_item": "class", "enum_item": "class",
           "trait_item": "class", "type_spec": "class", "object_declaration": "class"}
TS_CALLS = {"call_expression": "function", "new_expression": "constructor", "method_invocation": "name",
            "object_creation_expression": "type"}
_PARSERS = {}


def parser_for(lang):
    if lang not in _PARSERS:
        try:
            import importlib
            from tree_sitter import Language, Parser
            module, fn = TS_LANGS[lang]
            _PARSERS[lang] = Parser(Language(getattr(importlib.import_module(module), fn)()))
        except Exception:
            _PARSERS[lang] = None
    return _PARSERS[lang]


def ts_extract(src: str, path: str, lang: str):
    parser = parser_for(lang)
    if parser is None:
        return None
    data = src.encode("utf-8")
    tree = parser.parse(data)
    lines = src.split("\n")
    text = lambda n: data[n.start_byte:n.end_byte].decode("utf-8", "replace")
    defs = [dict(kind="file", name=Path(path).stem, qual="", line=1, end=len(lines), doc="", body="")]
    imports, uses = [], []

    def comment(node):
        holder = node.parent if node.parent is not None and node.parent.type in ("export_statement", "decorated_definition") else node
        prev = holder.prev_named_sibling
        if prev is not None and "comment" in prev.type:
            return re.sub(r"^[\s/*#!]+|[\s/*]+$", "", re.sub(r"\n\s*[*/]+ ?", "\n", text(prev)))[:600]
        return ""

    def callee(node):
        if node is None:
            return None, None
        t = node.type
        if t in ("identifier", "type_identifier", "field_identifier", "property_identifier"):
            return text(node), None
        for name_field, recv_fields in (("property", ("object",)), ("field", ("operand", "value")), ("name", ("path",))):
            name = node.child_by_field_name(name_field)
            if name is not None and t in ("member_expression", "selector_expression", "field_expression", "scoped_identifier"):
                recv = next((r for r in map(node.child_by_field_name, recv_fields) if r is not None), None)
                simple = recv is not None and recv.type in ("identifier", "this", "self", "type_identifier")
                return text(name), (text(recv) if simple else "?")
        if t in ("generic_type", "user_type", "constructor_invocation") and node.named_child_count:
            return callee(node.named_children[0])
        if t == "navigation_expression" and node.named_child_count > 1:
            recv = node.named_children[0]
            return text(node.named_children[-1]), (text(recv) if recv.type in ("identifier", "this_expression") else "?")
        return None, None

    def add_def(node, kind, name, quals, in_class):
        qual = ".".join(quals + [name])
        line, end = node.start_point[0] + 1, node.end_point[0] + 1
        if kind == "function" and in_class:
            kind = "method"
        defs.append(dict(kind=kind, name=name, qual=qual, line=line, end=end, doc=comment(node),
                         body=body_words(lines, line, end)))
        return qual

    def js_import(node):
        source = node.child_by_field_name("source")
        if source is None:
            return
        spec = text(source).strip("\"'`")
        stack = list(node.named_children)
        while stack:
            n = stack.pop()
            if n.type == "import_specifier":
                name, alias = n.child_by_field_name("name"), n.child_by_field_name("alias")
                imports.append((text(alias or name), spec, text(name)))
            elif n.type == "namespace_import":
                imports.extend((text(c), spec, None) for c in n.named_children if c.type == "identifier")
            elif n.type == "identifier" and n.parent.type == "import_clause":
                imports.append((text(n), spec, "default"))
            else:
                stack += n.named_children

    def walk(node, quals, in_class):
        for child in node.named_children:
            t = child.type
            src_qual = ".".join(quals)
            if t == "import_statement":
                js_import(child)
                continue
            if t == "impl_item":
                owner = child.child_by_field_name("type")
                walk(child, quals + [text(owner).split("<")[0]] if owner is not None else quals, True)
                continue
            if t in TS_DEFS:
                name = child.child_by_field_name("name")
                if name is not None:
                    kind = TS_DEFS[t]
                    scope = quals
                    receiver = child.child_by_field_name("receiver")
                    if receiver is not None:
                        owner = re.findall(r"[A-Za-z_]\w*", text(receiver))
                        scope = quals + owner[-1:]
                    qual = add_def(child, kind, text(name), scope, in_class or receiver is not None)
                    base = child.child_by_field_name("superclass")
                    bases = [base.named_children[-1] if base is not None and base.named_child_count else base]
                    bases += [s.named_children[0] for d in child.named_children if d.type == "delegation_specifiers"
                              for s in d.named_children if s.named_child_count]
                    listed = child.child_by_field_name("interfaces")
                    bases += [b for group in (listed.named_children if listed is not None else []) for b in group.named_children]
                    for base in bases:
                        name_, recv = callee(base)
                        if name_:
                            uses.append((qual, name_, recv, "inherits", child.start_point[0] + 1))
                    walk(child, qual.split("."), kind == "class")
                    continue
            if t == "variable_declarator":
                name, value = child.child_by_field_name("name"), child.child_by_field_name("value")
                if (name is not None and name.type == "identifier" and value is not None
                        and value.type in ("arrow_function", "function_expression", "function")):
                    qual = add_def(child, "function", text(name), quals, False)
                    walk(value, qual.split("."), False)
                    continue
            if t in TS_CALLS:
                name, recv = callee(child.child_by_field_name(TS_CALLS[t])
                                    or (child.named_children[0] if lang == "kotlin" and child.named_child_count else None))
                if name:
                    uses.append((src_qual, name, recv, "calls", child.start_point[0] + 1))
            walk(child, quals, in_class)

    walk(tree.root_node, [], False)
    return defs, imports, uses


HEADING = re.compile(r"^(#{1,6})\s+(.+?)\s*#*\s*$")
TICKED = re.compile(r"`([^`\n]{2,120})`")
LINK = re.compile(r"\]\(([^)\s#]+)(?:#[^)\s]*)?\)")
PLAIN = re.compile(r"(?<![A-Za-z0-9_./\\-])(?:[A-Za-z0-9_.\-]+/)*[A-Za-z0-9_\-]+\.(?:"
                   + "|".join(sorted((e[1:] for e in CODE), key=len, reverse=True)) + r")(?![A-Za-z0-9_])"
                   r"|(?<![A-Za-z0-9_])[A-Za-z_][A-Za-z0-9_]{5,}(?![A-Za-z0-9_])")
CODE_SHAPED = re.compile(r"[A-Za-z0-9]_[A-Za-z0-9]|[a-z][A-Z]|\.")
NOT_PLAIN = re.compile(r"`[^`\n]*`|\]\([^)]*\)|https?://\S+")
PATH_TOKEN = re.compile(r"[\w.\-/]+(?:::[\w.]+(?:\(\))?)?")
EDIT_DOCS = 3


def pieces(rows):
    """[(first line, last line, text)] of at most SECTION_CHARS characters each, from the (line, text) rows of a section."""
    out, held, size = [], [], 0

    def close():
        if held:
            out.append((held[0][0], held[-1][0], " ".join(t for _, t in held)))
            held.clear()

    for n, line in rows:
        rest = re.sub(r"\s+", " ", line).strip()
        while rest:
            cut = len(rest) if len(rest) <= SECTION_CHARS else rest.rfind(" ", 1, SECTION_CHARS + 1)
            cut = cut if cut > 0 else SECTION_CHARS
            if size + cut > SECTION_CHARS:
                close()
                size = 0
            held.append((n, rest[:cut]))
            size += cut + 1
            rest = rest[cut:].lstrip()
    close()
    return out


def doc_extract(src: str, path: str):
    """A document's text (Markdown, prose, or an office or pdf file the reader converted) as sections: one per
    heading, each holding its text and the links to code it names (backticked names, relative links to files, and in
    plain text a code file's name or a word shaped like an identifier: Word and pdf have no backticks). The text of a
    section past SECTION_CHARS goes into parts, each with its own line."""
    lines = src.split("\n")
    defs = [dict(kind="file", name=Path(path).name, qual="", line=1, end=len(lines), doc="", body="")]
    uses, plain, trail, fence = [], {}, [], False
    current = defs[0]
    text = []

    def close():
        first, *more = pieces(text) or [(0, 0, "")]
        current["doc"], current["body"] = first[2][:400], first[2]
        defs.extend(dict(kind="part", name="", qual=current["qual"], line=a, end=b, doc=t[:90], body=t) for a, b, t in more)

    for i, line in enumerate(lines, 1):
        if line.lstrip().startswith(("```", "~~~")):
            fence = not fence
            continue
        m = None if fence else HEADING.match(line)
        if m:
            close()
            current["end"] = i - 1
            level = len(m.group(1))
            trail[:] = [t for t in trail if t[0] < level] + [(level, m.group(2))]
            current = dict(kind="section", name=m.group(2), qual=" > ".join(t[1] for t in trail), line=i, end=len(lines),
                           doc="", body="")
            defs.append(current)
            text = []
            continue
        text.append((i, line))
        for token in TICKED.findall(line):
            uses.append((current["qual"], token.strip(), None, "mentions", i))
        if not fence:
            for token in LINK.findall(line):
                if "://" not in token:
                    uses.append((current["qual"], token, None, "links", i))
            for token in PLAIN.findall(NOT_PLAIN.sub(" ", line.replace("\\_", "_"))):
                if CODE_SHAPED.search(token):
                    plain.setdefault((current["qual"], token), i)
    close()
    return defs, [], uses + [(qual, token, None, "names", i) for (qual, token), i in plain.items()]


def prose(src: str) -> bool:
    """A text file written for people, not a log, a word list, a checksum list or a requirements file."""
    lines = [l for l in src.split("\n")[:400] if l.strip()]
    if not lines:
        return False
    data = sum(1 for l in lines if re.match(r"\s*[\d\[]|[0-9a-fA-F]{8,}\b", l))
    return data * 2 <= len(lines) and sum(l.count(" ") for l in lines) >= 3 * len(lines)


def notebook_extract(src: str, path: str):
    """A Jupyter notebook as a document: markdown cells as text, code cells fenced; lines point at each cell's start."""
    import bisect
    cells = json.loads(src).get("cells", [])
    marks = [i for i, line in enumerate(src.split("\n"), 1) if '"cell_type"' in line]
    text, starts = [], []
    for c in cells:
        body = c.get("source", "")
        body = "".join(body) if isinstance(body, list) else str(body)
        starts.append(len(text) + 1)
        text += body.split("\n") if c.get("cell_type") == "markdown" else ["```", *body.split("\n"), "```"]
        text.append("")
    defs, imports, uses = doc_extract("\n".join(text), path)
    if len(marks) == len(cells) and cells:
        at = lambda n: marks[max(0, bisect.bisect_right(starts, n) - 1)]
        for d in defs[1:]:
            d["line"], d["end"] = at(d["line"]), at(d["end"])
        uses = [(*u[:4], at(u[4])) for u in uses]
    return defs, imports, uses


class Unread(Exception):
    """A document the index could not read; the message says why."""


def convert_doc(root: Path, rel: str):
    """The Markdown file the reader makes of a document, in the reader's cache, so a later Read finds it there."""
    try:
        r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(HERE / "read.py"), "convert", str(root / rel),
                            "--seconds", str(CONVERT_SECONDS - 10)], capture_output=True, timeout=CONVERT_SECONDS,
                           creationflags=NO_WINDOW)
        said = (r.stdout.decode("utf-8", "replace").strip().splitlines() or [""])[-1]
        if r.returncode == 0:
            return Path(said)
    except subprocess.TimeoutExpired:
        raise Unread("timeout") from None
    except OSError as e:
        raise Unread(f"the reader did not run: {type(e).__name__}") from None
    raise Unread(" ".join(said.split("\t")[1:]).strip() or "the reader gave no output")


def extract(root: Path, rel: str, kind: str):
    """(defs, imports, uses), "skip" for a file no parser here reads, or None for code that does not parse. A document
    that cannot be read raises Unread."""
    try:
        if kind == "bin":
            text = convert_doc(root, rel)
            defs, imports, uses = doc_extract(text.read_text(encoding="utf-8", errors="replace"), rel)
            defs[0]["text"] = str(text)
            return defs, imports, uses
        if os.path.getsize(root / rel) > MAX_BYTES:
            if kind == "doc":
                raise Unread(f"over {MAX_BYTES / 1e6} MB")
            return None
        src = (root / rel).read_text(encoding="utf-8", errors="replace")
        if kind == "code" and len(src) > MINIFIED_LINE * (src.count("\n") + 1):
            return None
        if kind == "doc":
            ext = os.path.splitext(rel)[1].lower()
            if ext == ".ipynb":
                return notebook_extract(src, rel)
            if ext == ".txt" and not prose(src):
                return doc_extract("", rel)
            return doc_extract(src, rel)
        lang = CODE[os.path.splitext(rel)[1].lower()]
        got = py_extract(src, rel) if lang == "python" else ts_extract(src, rel, lang)
        if not got:
            return "skip"
        own_text(src, got[0][1:])
        return got
    except (OSError, SyntaxError, ValueError, RecursionError) as e:
        if kind != "code":
            raise Unread(f"does not parse: {type(e).__name__}") from None
        return None


def own_text(src, defs):
    """Give each symbol the digest of its own text: its lines that no symbol inside it holds, without blank lines and line
    ends. Symbols that share a name in one file share a digest."""
    lines, parts, open_ = src.replace("\r\n", "\n").split("\n"), {}, []
    for d in sorted(defs, key=lambda d: (d["line"], -d["end"])):
        while open_ and open_[-1][0]["end"] < d["line"]:
            open_.pop()
        held = [False] * (d["end"] - d["line"] + 1)
        if open_ and (open_[-1][0]["line"], open_[-1][0]["end"]) == (d["line"], d["end"]):
            held = open_[-1][1]
        elif open_:
            outer, mask = open_[-1]
            for n in range(d["line"], min(d["end"], outer["end"]) + 1):
                mask[n - outer["line"]] = True
        parts.setdefault(d["qual"], []).append((d, held))
        open_.append((d, held))
    for qual, found in parts.items():
        text = "\n".join(x.rstrip() for d, held in found for x, inside in zip(lines[d["line"] - 1:d["end"]], held)
                         if x.strip() and not inside)
        for d, _ in found:
            d["own"] = hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()


def drop_file(db, rel):
    ids = [r[0] for r in db.execute("select id from nodes where file=?", (rel,))]
    db.executemany("delete from fts where rowid=?", [(i,) for i in ids])
    for table, column in (("nodes", "file"), ("imports", "file"), ("uses", "file"), ("files", "path"),
                          ("unread", "path"), ("converted", "path")):
        db.execute(f"delete from {table} where {column}=?", (rel,))


def store(db, rel, stat, kind, result):
    drop_file(db, rel)
    db.execute("insert into files(path, mtime, size, kind) values(?,?,?,?)", (rel, stat[0], stat[1], kind))
    if isinstance(result, Unread):
        db.execute("insert into unread values(?,?,?)", (rel, str(result), int(time.time())))
    if not isinstance(result, tuple):
        return
    defs, imports, uses = result
    if "text" in defs[0]:
        db.execute("insert into converted values(?,?)", (rel, defs[0]["text"]))
    for d in defs:
        cur = db.execute("insert into nodes(kind, name, qual, file, line, end, doc) values(?,?,?,?,?,?,?)",
                         (d["kind"], d["name"], d["qual"], rel, d["line"], d["end"], d["doc"]))
        db.execute("insert into fts(rowid, name, qual, doc, body, path) values(?,?,?,?,?,?)",
                   (cur.lastrowid, f"{d['name']} {words(d['name'])}", d["qual"], d["doc"], d["body"], rel))
    if kind == "code":
        had = dict(db.execute("select qual, digest from bodies where file=?", (rel,)))
        now = {d["qual"]: d["own"] for d in defs[1:]}
        db.executemany("delete from bodies where file=? and qual=?", [(rel, q) for q in had if q not in now])
        db.executemany("insert or replace into bodies values(?,?,?,?)",
                       [(rel, q, own, stat[0] / 1e9 if q in had else 0) for q, own in now.items() if had.get(q) != own])
    db.executemany("insert into imports values(?,?,?,?)", [(rel, *i) for i in imports])
    db.executemany("insert into uses values(?,?,?,?,?,?)", [(rel, *u) for u in uses])


JS_EXTS = [".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".mts", ".cts"]


def link(db):
    """Rebuild every edge from the stored definitions, imports and uses. An identifier in a document's plain text is a link
    only when the document also names one of the code's files: a standard's own term may be spelled like a class here."""
    nodes = db.execute("select id, kind, name, qual, file from nodes").fetchall()
    by_qual, by_name, file_node, lang_of = {}, {}, {}, {}
    for i, kind, name, qual, file in nodes:
        if kind == "part":
            continue
        by_qual[(file, qual)] = i
        if kind == "file":
            file_node[file] = i
            lang_of[file] = CODE.get(os.path.splitext(file)[1].lower(), "doc")
        elif kind != "section":
            by_name.setdefault(name, []).append((i, kind, file))
    modules, stems = {}, {}
    for file in file_node:
        stems.setdefault(file.split("/")[-1], []).append(file)
        if file.endswith(".py"):
            parts = file[:-3].split("/")
            if parts[-1] == "__init__":
                parts = parts[:-1]
            for k in range(len(parts)):
                modules.setdefault(".".join(parts[k:]), []).append(file)
    imports = {}
    for file, local, module, name in db.execute("select file, local, module, name from imports"):
        imports.setdefault(file, {})[local] = (module, name)

    def closest(importer, files):
        if len(files) <= 1:
            return files[0] if files else None
        base = importer.split("/")
        score = lambda f: sum(1 for a, b in zip(base, f.split("/")) if a == b)
        return max(sorted(files), key=score)

    def module_file(importer, module):
        if lang_of.get(importer) == "python":
            if module.startswith("."):
                level = len(module) - len(module.lstrip("."))
                base = importer.split("/")[:-1]
                base = base[:len(base) - (level - 1)] if level > 1 else base
                dotted = ".".join(base + [p for p in module.lstrip(".").split(".") if p])
                return closest(importer, [f for f in modules.get(dotted, []) if f[:-3].replace("/", ".").removesuffix(".__init__") == dotted])
            return closest(importer, modules.get(module, []))
        if module.startswith("."):
            path = os.path.normpath(os.path.join(os.path.dirname(importer), module)).replace(os.sep, "/")
            for cand in [path] + [path + e for e in JS_EXTS] + [f"{path}/index{e}" for e in JS_EXTS]:
                if cand in file_node:
                    return cand
        return None

    def imported(importer, local, passed=()):
        """The node an imported name stands for, and the file it comes from. A name the module only passes on, imported
        there by name or by `*`, is followed to where it is defined; `passed` holds the files already followed."""
        known = imports.get(importer, {})
        if local not in known:
            if "*" not in known or not passed:
                return None, None
            star = module_file(importer, known["*"][0])
            return (by_qual.get((star, local)), star) if (star, local) in by_qual else (None, None)
        module, name = known[local]
        target = module_file(importer, module)
        if name is None:
            return (file_node.get(target), target) if target else (None, None)
        if target:
            hit = by_qual.get((target, name)) or by_qual.get((target, local))
            if hit:
                return hit, target
            if lang_of.get(importer) == "python" and target not in passed:
                hit, source = imported(target, name, (*passed, importer, target))
                if hit:
                    return hit, source
        sub = module_file(importer, f"{module}.{name}" if not module.endswith(".") else module + name)
        if sub:
            return file_node[sub], sub
        return (file_node.get(target), target) if target and name == "default" else (None, None)

    def guess(importer, name, kinds, recv=None):
        """The project's own definitions a call may mean, by its name alone. None for a call that cannot reach one: in
        Python a bare name neither defined nor imported is a builtin unless the file imports `*`, a receiver imported
        from outside the project stays outside, and any other receiver is an object, whose method may be a builtin's, as
        in JavaScript and Kotlin."""
        lang, known = lang_of.get(importer), imports.get(importer, {})
        if lang == "python":
            if recv is None and "*" not in known:
                return []
            if recv is not None and recv not in known:
                if name in BUILTIN_METHODS:
                    return []
                kinds = ("method",)
            elif recv is not None and imported(importer, recv)[1] is None:
                return []
        elif lang in SCRIPT_LANGS and recv is not None and recv not in known and (
                recv in JS_GLOBALS or name in SCRIPT_METHODS):
            return []
        cands = [c for c in by_name.get(name, [])
                 if c[1] in kinds and FAMILY.get(lang_of[c[2]], lang_of[c[2]]) == FAMILY.get(lang, lang)]
        if not is_test(importer):
            cands = [c for c in cands if not is_test(c[2])] or cands
        same_dir = [c for c in cands if os.path.dirname(c[2]) == os.path.dirname(importer)]
        if same_dir and lang_of.get(importer) == "go":
            return [(c[0], "EXTRACTED") for c in same_dir]
        return [(c[0], "INFERRED") for c in cands] if len(cands) <= 3 else []

    edges = {}

    def add(src, dst, rel, conf, line):
        if src is None or dst is None or src == dst:
            return
        key = (src, dst, rel)
        if key not in edges or (conf == "EXTRACTED" and edges[key][0] != "EXTRACTED"):
            edges[key] = (conf, line)

    for file, table in imports.items():
        for local in table:
            node, target = imported(file, local)
            if target and target != file:
                add(file_node.get(file), file_node[target], "imports", "EXTRACTED", 0)
    stem_of, spoken, file_of = {}, [], {n[0]: n[4] for n in nodes}
    for name_, files in stems.items():
        stem_of.setdefault(os.path.splitext(name_)[0], []).extend(files)
    for file, src, name, recv, rel, line in db.execute("select file, src, name, recv, rel, line from uses"):
        source = by_qual.get((file, src))
        if rel == "names":
            if "." in name:
                path = name.lstrip("./")
                hits = [f for f in stems.get(path.split("/")[-1], []) if f == path or f.endswith("/" + path)]
                hits = [f for f in hits if f == path] or hits
                conf = "EXTRACTED" if "/" in path else "INFERRED"
                if len(hits) == 1:
                    add(source, file_node[hits[0]], "mentions", conf, line)
            else:
                cands = by_name.get(name, [])
                cands = [c for c in cands if not is_test(c[2])] or cands
                if len(cands) == 1:
                    spoken.append((file, source, cands[0][0], line))
            continue
        if rel in ("mentions", "links"):
            if rel == "links" or "/" in name or os.path.splitext(name)[1].lower() in (*CODE, *TEXT_DOCS):
                path = name.split("::")[0].lstrip("./")
                near = os.path.normpath(os.path.join(os.path.dirname(file), name.split("::")[0])).replace(os.sep, "/")
                hits = [f for f in (near, path) if f in file_node] or [
                    f for f in stems.get(path.split("/")[-1], []) if f.endswith("/" + path)]
                if len(hits) == 1 or (hits and hits[0] in (near, path)):
                    symbol = by_qual.get((hits[0], name.split("::")[1].rstrip("()"))) if "::" in name else None
                    add(source, symbol or file_node[hits[0]], "mentions", "EXTRACTED", line)
                continue
            token = re.sub(r"\(.*\)$", "", name)
            if not re.fullmatch(r"[A-Za-z_][\w.]*", token):
                continue
            parts = token.split(".")
            cands = by_name.get(parts[-1], [])
            if len(parts) > 1:
                owners = [c for c in cands if os.path.splitext(c[2].split("/")[-1])[0] == parts[-2]
                          or by_qual.get((c[2], ".".join(parts[-2:]))) == c[0]]
                for c in owners[:3]:
                    add(source, c[0], "mentions", "EXTRACTED", line)
                continue
            cands = [c for c in cands if not is_test(c[2])] or cands
            if len(cands) <= 3:
                for c in cands:
                    add(source, c[0], "mentions", "INFERRED", line)
            continue
        if recv is None:
            chain = src.split(".") if src else []
            hit = next((by_qual[(file, ".".join(chain[:k] + [name]))] for k in range(len(chain), -1, -1)
                        if (file, ".".join(chain[:k] + [name])) in by_qual), None)
            if hit is None:
                hit, _ = imported(file, name)
            if hit is not None:
                add(source, hit, rel, "EXTRACTED", line)
            elif rel != "uses":
                for dst, conf in guess(file, name, ("function", "class")):
                    add(source, dst, rel, conf, line)
            continue
        hit = None
        if recv in ("self", "this", "cls"):
            chain = src.split(".")
            hit = next((by_qual[(file, ".".join(chain[:k] + [name]))] for k in range(len(chain) - 1, 0, -1)
                        if (file, ".".join(chain[:k] + [name])) in by_qual), None)
        elif recv != "?":
            hit = by_qual.get((file, f"{recv}.{name}"))
            if hit is None:
                node, target = imported(file, recv)
                if target:
                    module, orig = imports[file][recv]
                    hit = by_qual.get((target, name if orig is None or node == file_node.get(target) else f"{orig}.{name}"))
        if hit is not None:
            add(source, hit, rel, "EXTRACTED", line)
        elif rel != "uses":
            for dst, conf in guess(file, name, ("method", "function"), recv):
                add(source, dst, rel, conf, line)
    code_files = {i for f, i in file_node.items() if lang_of[f] != "doc"}
    about = {file_of[s] for (s, d, rel) in edges if rel == "mentions" and d in code_files}
    for file, source, dst, line in spoken:
        if file in about:
            add(source, dst, "mentions", "INFERRED", line)
    called = {(s, d) for (s, d, rel) in edges if rel == "calls"}
    db.execute("delete from edges")
    db.executemany("insert into edges values(?,?,?,?,?)",
                   [(s, d, rel, conf, line) for (s, d, rel), (conf, line) in edges.items()
                    if not (rel == "uses" and (s, d) in called)])
    cluster(db)


def louvain(adj):
    """Community of each node of a weighted undirected graph {u: {v: w}}, by Louvain's local moves and merges."""
    total = sum(sum(d.values()) for d in adj.values())
    part = {u: u for u in adj}
    if not total:
        return part
    graph = adj
    while True:
        deg = {u: sum(graph[u].values()) for u in graph}
        comm = {u: u for u in graph}
        tot = dict(deg)
        moved = False
        improved = True
        while improved:
            improved = False
            for u in sorted(graph):
                own = comm[u]
                tot[own] -= deg[u]
                weight = {}
                for v, w in graph[u].items():
                    if v != u:
                        weight[comm[v]] = weight.get(comm[v], 0) + w
                best, gain = own, weight.get(own, 0) - tot[own] * deg[u] / total
                for c, w in sorted(weight.items()):
                    g = w - tot[c] * deg[u] / total
                    if g > gain + 1e-12:
                        best, gain = c, g
                comm[u] = best
                tot[best] += deg[u]
                if best != own:
                    improved = moved = True
        if not moved:
            return part
        part = {n: comm[c] for n, c in part.items()}
        merged = {comm[u]: {} for u in graph}
        for u in graph:
            for v, w in graph[u].items():
                merged[comm[u]][comm[v]] = merged[comm[u]].get(comm[v], 0) + w
        graph = merged


def cluster(db):
    """Group the code files into subsystems by the calls, imports and uses between them, and name each group. A
    document joins the subsystem whose code it names most, when it names that code at least DOC_VOTES times."""
    file_of = dict(db.execute("select id, file from nodes"))
    code = {f for (f,) in db.execute("select path from files where kind='code'")}
    adj = {f: {} for f in code}
    for src, dst in db.execute("select src, dst from edges where conf='EXTRACTED' and rel in ('calls','imports','uses','inherits')"):
        a, b = file_of.get(src), file_of.get(dst)
        if a != b and a in code and b in code:
            adj[a][b] = adj[a].get(b, 0) + 1
            adj[b][a] = adj[b].get(a, 0) + 1
    part = louvain(adj)
    groups = {}
    for f, c in part.items():
        groups.setdefault(c, []).append(f)
    db.execute("delete from clusters")
    db.execute("update files set cluster=null")
    for n, members in enumerate(sorted(groups.values(), key=lambda m: (-len(m), m[0])), 1):
        if len(members) < 2:
            continue
        named = [m for m in members if not is_test(m)] or members
        count = {}
        for m in named:
            count[os.path.dirname(m)] = count.get(os.path.dirname(m), 0) + 1
        folder = min(count, key=lambda d: (-count[d], d))
        hub = max(sorted(named), key=lambda f: sum(adj[f].values()))
        label = f"{folder or '.'} ({os.path.splitext(os.path.basename(hub))[0]})"
        db.execute("insert into clusters values(?,?,?)", (n, label, len(members)))
        db.executemany("update files set cluster=? where path=?", [(n, m) for m in members])
    votes = {}
    for doc, c, n in db.execute(
            "select x.file, fy.cluster, count(*) from edges e join nodes x on x.id=e.src join nodes y on y.id=e.dst "
            "join files fx on fx.path=x.file join files fy on fy.path=y.file where e.rel='mentions' "
            "and fx.kind in ('doc','bin') and fy.kind='code' and fy.cluster is not null group by 1, 2"):
        votes.setdefault(doc, []).append((n, -c))
    db.executemany("update files set cluster=? where path=?",
                   [(-max(v)[1], doc) for doc, v in votes.items() if max(v)[0] >= DOC_VOTES])


def take_lock(path: Path) -> bool:
    try:
        if path.exists() and time.time() - path.stat().st_mtime > LOCK_STALE:
            path.unlink()
        os.close(os.open(str(path), os.O_CREAT | os.O_EXCL | os.O_WRONLY))
        return True
    except OSError:
        return False


def attempt(root: Path, rel: str, kind: str):
    try:
        return extract(root, rel, kind)
    except Unread as e:
        return e


def attempts(root: Path, todo):
    """`attempt` on each (path, stat, kind) of `todo`, in order; more than READ_ALONE files are shared among READ_JOBS
    processes."""
    tasks = [[root] * len(todo), [t[0] for t in todo], [t[2] for t in todo]]
    if len(todo) <= READ_ALONE or READ_JOBS < 2:
        return list(map(attempt, *tasks))
    from concurrent.futures import ProcessPoolExecutor
    with ProcessPoolExecutor(READ_JOBS) as pool:
        return list(pool.map(attempt, *tasks, chunksize=20))


def stamp(db, root, **values):
    for key, value in {"root": root, "indexed_at": int(time.time()), **values}.items():
        db.execute("insert or replace into meta values(?,?)", (key, str(value)))


def refresh(root: Path, full=False, slow=False):
    """Bring the index up to the files on disk. Returns (db, state): state is "ok", "busy" when another process is
    indexing, or "loose". Documents the reader must convert are read only when `slow` (the background index), inside a
    time budget; the rest wait for the next run."""
    db, state, waiting = read_text(root, full)
    if slow and state == "ok":
        state = read_documents(root, db, waiting)
        if db.execute("pragma freelist_count").fetchone()[0] * 4 > db.execute("pragma page_count").fetchone()[0]:
            db.execute("vacuum")
        db.execute("pragma wal_checkpoint(truncate)")
    return db, state


def read_text(root: Path, full: bool):
    """Read the changed code and text files: (db, state, the documents to convert as (path, stat, already read once))."""
    db = connect(root)
    lock = db_path(root).with_suffix(".lock")
    if not take_lock(lock):
        return db, "busy", []
    try:
        now = listing(root)
        if now is None:
            return db, "loose", []
        known = {p: (m, s) for p, m, s in db.execute("select path, mtime, size from files")}
        late = {p for (p,) in db.execute("select path from unread where why like 'timeout%' and at<?",
                                         (int(time.time()) - RETRY_SECONDS,))}
        gone = [p for p in known if p not in now]
        todo, waiting = [], []
        for rel, stat in now.items():
            kind, same = kind_of(rel), known.get(rel) == stat
            if full or not same or rel in late:
                if kind == "bin":
                    waiting.append((rel, stat, same))
                else:
                    todo.append((rel, stat, kind))
        pending = str(sum(1 for w in waiting if not w[2]))
        told = db.execute("select value from meta where key='pending'").fetchone() or ("0",)
        if todo or gone:
            todo.sort()
            read = [(*t, result) for t, result in zip(todo, attempts(root, todo))]
            for rel in gone:
                drop_file(db, rel)
                db.execute("delete from bodies where file=?", (rel,))
            skipped = 0
            for rel, stat, kind, result in read:
                skipped += result == "skip"
                store(db, rel, stat, kind if result != "skip" else "skip", result)
            link(db)
            stamp(db, root, pending=pending, **({"skipped": skipped} if full or skipped else {}))
        elif pending != told[0]:
            db.execute("insert or replace into meta values('pending',?)", (pending,))
        db.commit()
        return db, "ok", waiting
    finally:
        lock.unlink(missing_ok=True)


def read_documents(root: Path, db, waiting):
    """Convert the waiting documents and store them. The index is locked only for the storing, so queries and edits go
    on meanwhile."""
    from concurrent.futures import ThreadPoolExecutor
    lock, turn = db_path(root).with_suffix(".lock"), db_path(root).with_suffix(".convert")
    if not waiting or not take_lock(turn):
        return "ok"
    try:
        started = time.monotonic()
        waiting = sorted(waiting, key=lambda w: (w[2], w[0]))

        def convert(item):
            if time.monotonic() - started > CONVERT_BUDGET:
                return None
            return item[0], item[1], attempt(root, item[0], "bin")

        with ThreadPoolExecutor(CONVERT_JOBS) as pool:
            read = [r for r in pool.map(convert, waiting) if r]
        if not read:
            return "ok"
        until = time.monotonic() + LOCK_WAIT
        while not take_lock(lock):
            if time.monotonic() > until:
                return "busy"
            time.sleep(0.2)
        try:
            for rel, stat, result in read:
                store(db, rel, stat, "bin", result)
            link(db)
            done = {r[0] for r in read}
            stamp(db, root, pending=sum(1 for w in waiting if not w[2] and w[0] not in done))
            db.commit()
        finally:
            lock.unlink(missing_ok=True)
        return "ok"
    finally:
        turn.unlink(missing_ok=True)


def where(db, row):
    i, kind, name, qual, file, line = row[:6]
    if kind == "part":
        return f"{file}:{line}  " + (f"section {heading(qual)}" if qual else "text")
    return f"{file}:{line}  {kind} {heading(qual) if kind == 'section' else qual or name}"


def heading(qual):
    parts = qual.split(" > ")
    return " > ".join(p if len(p) <= 60 else p[:57] + "..." for p in parts[-2:])


def exact(db, token):
    path, _, name = token.rpartition("::")
    name = name.rstrip("()").split(".")[-1] if "." in name and not path else name.rstrip("()")
    owner = token.rpartition("::")[2].rstrip("()")
    rows = db.execute("select id, kind, name, qual, file, line, doc from nodes where kind not in ('file','section','part') "
                      "and (name=? or qual=?)", (name, owner)).fetchall()
    if "." in owner:
        rows = [r for r in rows if r[3] == owner or r[3].endswith("." + owner)] or rows
    if path:
        rows = [r for r in rows if r[4] == path or r[4].endswith("/" + path.lstrip("./"))]
    order = {"class": 0, "function": 1, "method": 2}
    return sorted(rows, key=lambda r: (is_test(r[4]), order.get(r[1], 3), r[4], r[5]))


def search(db, query, limit):
    token = query.strip()
    rows = exact(db, token) if re.fullmatch(r"[\w./:\\-]*[A-Za-z_]\w*(\(\))?", token) else []
    seen = {r[0] for r in rows}
    terms = asked(query)
    extra = []
    for t in list(terms):
        extra += [w.lower() for w in words(t).split() if w.lower() != t and len(w) > 1 and not w.isdigit()]
    terms = list(dict.fromkeys(terms + extra))
    if terms and len(rows) < limit:
        match = " OR ".join(f'"{t}"' if t.isascii() else f'"{t}"*' for t in terms)
        found = db.execute(
            "select n.id, n.kind, n.name, n.qual, n.file, n.line, n.doc, bm25(fts, 8.0, 4.0, 3.0, 1.0, 1.0) "
            "from fts join nodes n on n.id = fts.rowid where fts match ? order by 8 limit 300", (match,)).fetchall()
        code = {f for (f,) in db.execute("select path from files where kind='code'")}
        scored = sorted(found, key=lambda r: r[7] * (0.6 if is_test(r[4]) else 1.0) * (1.0 if r[4] in code else 0.6))
        room = min(limit - len(rows), EXTRA_AFTER_EXACT) if rows else limit
        per_file, places = {}, set()
        for r in scored:
            if room <= 0:
                break
            place = (r[4], r[3]) if r[1] in ("file", "section", "part") else r[0]
            if r[0] in seen or place in places or per_file.get(r[4], 0) >= PER_FILE:
                continue
            places.add(place)
            per_file[r[4]] = per_file.get(r[4], 0) + 1
            rows.append(r)
            room -= 1
    return rows[:limit]


def area(db, query):
    """The section of the project's core documents that holds every word asked for, with the code it names."""
    terms = asked(query)
    if not terms:
        return []
    match = " AND ".join(f'"{t}"' if t.isascii() else f'"{t}"*' for t in terms)
    hit = db.execute(
        "select n.qual, n.file, n.line from fts join nodes n on n.id = fts.rowid where fts match ? and n.kind='section' "
        "and substr(n.file, 1, ?) = ? order by bm25(fts, 8.0, 4.0, 3.0, 1.0, 1.0) limit 1",
        (match, len(CORE_DOCS), CORE_DOCS)).fetchone()
    if not hit:
        return []
    qual, file, line = hit
    names = []
    below = qual + " > "
    for (token,) in db.execute("select name from uses where file=? and rel='mentions' and (src=? or substr(src, 1, ?) = ?) "
                               "order by line", (file, qual, len(below), below)):
        path = token.strip().lstrip("./").rstrip("/")
        if db.execute("select 1 from files where path=?", (path,)).fetchone():
            name = path
        else:
            count = db.execute("select count(*) from files where kind='code' and substr(path, 1, ?) = ?",
                               (len(path) + 1, path + "/")).fetchone()[0]
            name = f"{path}/ ({count} code files)" if count else None
        if name and name not in names:
            names.append(name)
    return [f"area: {heading(qual)}  ({file}:{line})" + (f"  names {', '.join(names[:AREA_NAMES])}" if names else "")]


def asked(query):
    return [t for t in re.findall(r"\w+", query.lower()) if t not in STOP and len(t) > 1]


def sentence(db, root, row, terms):
    """The sentence of a document section that holds the rarest of the words asked for, cut around them; "" when its
    text is not at hand (a notebook, a converted file the reader's cache dropped) or holds none of them."""
    i, _, _, _, file, _ = row[:6]
    made = db.execute("select text from converted where path=?", (file,)).fetchone()
    if not made and os.path.splitext(file)[1].lower() not in TEXT_DOCS - {".ipynb"}:
        return ""
    first, last = db.execute("select line, end from nodes where id=?", (i,)).fetchone()
    try:
        text = Path(made[0] if made else Path(root) / file).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    if made:
        with contextlib.suppress(OSError):
            os.utime(Path(made[0]).with_name("meta.json"))
    said = [s.strip() for line in text.split("\n")[first - 1:last] if not HEADING.match(line)
            for s in re.split(r"(?<=[.!?])\s+", line) if s.strip()]
    stems = [t[:-2] if t.isascii() and len(t) > 5 else t for t in terms]
    holds = {t: sum(1 for s in said if t in s.lower()) for t in stems}
    worth = lambda s: sum(1 / holds[t] for t in holds if t in s.lower())
    best = max(said, key=worth, default="")
    if not best or not worth(best):
        return ""
    best = re.sub(r"\s+", " ", best)
    if len(best) > SENTENCE_CHARS:
        rare = min((t for t in holds if t in best.lower()), key=holds.get)
        start = max(0, min(best.lower().index(rare) - SENTENCE_CHARS // 3, len(best) - SENTENCE_CHARS))
        best = ("..." if start else "") + best[start:start + SENTENCE_CHARS] + ("..." if start + SENTENCE_CHARS < len(best) else "")
    return best


def clip(lines, budget=BUDGET_CHARS):
    out, used = [], 0
    for n, line in enumerate(lines):
        if used + len(line) + 1 > budget:
            out.append(f"(+{len(lines) - n} more lines cut at the {budget // 4}-token budget)")
            break
        out.append(line)
        used += len(line) + 1
    return "\n".join(out)


def note(db, state):
    notes = []
    meta = dict(db.execute("select key, value from meta"))
    if state == "busy":
        notes.append("note: another process is refreshing the index; this answer may miss the latest edits")
    waiting = int(meta.get("pending", 0))
    if waiting:
        notes.append(f"note: {waiting} document{'s are' if waiting > 1 else ' is'} new or changed and not read yet; "
                     "`graph.py index` reads them now")
    if int(meta.get("skipped", 0)):
        notes.append(f"note: {meta['skipped']} code files in languages other than Python are not indexed; run "
                     f"`python -I -X utf8 \"{Path(__file__).resolve().as_posix()}\" setup` once")
    return notes


def find(root, query, limit):
    db, state = refresh(root)
    if state == "loose":
        print(LOOSE)
        return 2
    if not db.execute("select 1 from nodes limit 1").fetchone():
        print("The index is not built yet (a first build runs in the background); retry in a minute.")
        return 2
    ranked = search(db, query, limit + BELOW_FILES * PER_FILE)
    rows = ranked[:limit]
    if not rows:
        unread = db.execute("select count(*) from unread").fetchone()[0]
        more = [f"note: {unread} file{'s' if unread > 1 else ''} could not be read; `graph.py status` says why"] if unread else []
        print("\n".join([f"Nothing matches {query!r}.", *note(db, state), *more]))
        return 4
    lines = area(db, query)
    terms = asked(query)
    for r in rows:
        doc = (sentence(db, root, r, terms) if r[1] in ("file", "section", "part") else "") or re.sub(r"\s+", " ", r[6] or "")[:90]
        lines.append(where(db, r) + (f"  - {doc}" if doc else ""))
    print(clip(lines + note(db, state)))
    shown = {r[4] for r in rows}
    below = list(dict.fromkeys(r[4] for r in ranked[limit:] if r[4] not in shown))[:BELOW_FILES]
    if below:
        print("also: " + by_folder(below))
    return 0


def by_folder(paths):
    folders = {}
    for p in paths:
        folder, _, name = p.rpartition("/")
        folders.setdefault(folder, []).append(name)
    return "; ".join((f"{f}/: " if f else "") + ", ".join(names) for f, names in folders.items())


def grouped(rows, most):
    """(a line a file with its callers as `name:line`, how many of `rows` are left out past `most`)."""
    by_file = {}
    for r in sorted(rows[:most], key=lambda r: (is_test(r[4]), r[4], r[5])):
        by_file.setdefault(r[4], []).append(f"{r[3] or '<module>'}:{r[5]}" + ("" if r[6] == "EXTRACTED" else "?"))
    return [f"  {f}  {', '.join(names)}" for f, names in by_file.items()], len(rows) - len(rows[:most])


def impact(root, token, depth, every=False):
    db, state = refresh(root)
    if state == "loose":
        print(LOOSE)
        return 2
    if not db.execute("select 1 from nodes limit 1").fetchone():
        print("The index is not built yet (a first build runs in the background); retry in a minute.")
        return 2
    path, _, part = token.partition("::")
    files = file_named(db, path)
    if len(files) > 1:
        print(f"Ambiguous: {path!r} names {len(files)} files. Ask again with more of the path:")
        print(clip([f"  {f}" for f, _ in files]))
        return 3
    if files and (files[0][1] in ("doc", "bin") or not part):
        return file_impact(root, db, state, files[0][0], files[0][1], part)
    rows = exact(db, token)
    if not rows:
        print(f"No symbol named {token!r}. Try: find \"{token}\"")
        return 4
    real = [r for r in rows if not is_test(r[4])] or rows
    if len(real) > 1:
        print(f"Ambiguous: {token!r} names {len(real)} symbols. Ask again as <path>::<name>:")
        print(clip([f"  {r[4]}::{r[3]}  ({r[1]}, line {r[5]})" for r in real]))
        return 3
    target = real[0]
    ids = [target[0]]
    if target[1] == "class":
        ids += [r[0] for r in db.execute("select id from nodes where file=? and qual like ? and kind='method'",
                                         (target[4], target[3] + ".%"))]
    label = db.execute("select c.label, c.size from files f join clusters c on c.id=f.cluster where f.path=?",
                       (target[4],)).fetchone()
    lines = [f"{where(db, target)}" + (f"  [subsystem: {label[0]}, {label[1]} files]" if label else "")]
    marks = ",".join("?" * len(ids))
    direct = db.execute(
        f"select n.id, n.kind, n.name, n.qual, n.file, e.line, e.conf, e.rel from edges e join nodes n on n.id=e.src "
        f"where e.dst in ({marks}) and e.rel in ('calls','uses','inherits') and n.kind != 'section' "
        f"order by e.conf, n.file, e.line", ids).fetchall()
    direct = [r for r in direct if r[0] not in ids]
    code = [r for r in direct if not is_test(r[4])]
    tests = {r[4] for r in direct if is_test(r[4])}
    in_tests = [r for r in direct if is_test(r[4])]
    guessed = any(r[6] != "EXTRACTED" for r in direct)
    if len(code) <= CALLER_LINES:
        lines.append(f"direct callers: {len(code)} in code, {len(in_tests)} in tests" + (", all listed" if direct else ""))
        for r in code:
            tag = "" if r[6] == "EXTRACTED" else "  (INFERRED: name match only)"
            verb = "" if r[7] == "calls" else f" [{r[7]}]"
            lines.append(f"  {r[4]}:{r[5]}  {r[3] or '<module>'}{verb}{tag}")
        shown = grouped(in_tests, CALLERS_SHOWN if not every else None)
    else:
        shown = grouped(code + in_tests, CALLERS_SHOWN if not every else None)
        lines.append(f"direct callers: {len(code)} in code, {len(in_tests)} in tests, "
                     + (f"{CALLERS_SHOWN} shown (add --all for the rest)" if shown[1] else "all listed")
                     + ("; ? marks a guess by name only" if guessed else ""))
    lines += shown[0]
    seen, frontier, far = set(ids) | {r[0] for r in direct}, {r[0] for r in direct}, []
    for _ in range(max(0, depth - 1)):
        if not frontier:
            break
        marks = ",".join("?" * len(frontier))
        nxt = db.execute(f"select distinct n.id, n.file from edges e join nodes n on n.id=e.src where e.dst in ({marks}) "
                         f"and e.rel in ('calls','inherits') and n.kind != 'section'", list(frontier)).fetchall()
        frontier = {i for i, _ in nxt if i not in seen}
        far += [(i, f) for i, f in nxt if i in frontier]
        seen |= frontier
    if far:
        files = {}
        for _, f in far:
            files[f] = files.get(f, 0) + 1
        tests |= {f for f in files if is_test(f)}
        top = sorted((f for f in files if not is_test(f)), key=lambda f: (-files[f], f))
        lines.append(f"indirect (up to {depth} calls away): {len(far)} symbols in {len(files)} files"
                     + (": " + ", ".join(top[:5]) + (" ..." if len(top) > 5 else "") if top else ""))
    if tests:
        shown = sorted(tests)
        lines.append("tests that reach it: " + ", ".join(shown[:6]) + (f" (+{len(shown) - 6})" if len(shown) > 6 else ""))
    else:
        lines.append("tests that reach it: none found")
    lines += twins(root, db, target[4])
    file_id = db.execute("select id from nodes where file=? and kind='file'", (target[4],)).fetchone()
    marks = ",".join("?" * len(ids))
    docs = db.execute(
        f"select distinct n.file, n.line, n.qual, e.conf, e.dst from edges e join nodes n on n.id=e.src "
        f"where e.rel='mentions' and e.dst in ({marks},?) order by (e.dst = ?), n.file, n.line",
        ids + [file_id[0] if file_id else -1, file_id[0] if file_id else -1]).fetchall()
    named = [d for d in docs if d[4] in ids]
    of_file = [d for d in docs if d[4] not in ids]
    if named or of_file:
        lines.append(f"documents: {len(named)} name it, {len(of_file)} name its file")
        for d in (named + of_file)[:5]:
            lines.append(f"  {d[0]}:{d[1]}  {heading(d[2]) or '(top)'}" + ("" if d[3] == "EXTRACTED" else "  (INFERRED)"))
    else:
        near = [f for (f,) in db.execute(
            "select d.path from files d join files c on c.cluster=d.cluster where c.path=? and d.kind in ('doc','bin') "
            "order by d.path limit 4", (target[4],))]
        lines.append("documents: none name it" + (f"; its subsystem's documents: {', '.join(near)}" if near else ""))
    print(clip(lines + note(db, state), CALLER_CHARS if every is False else 10 ** 9))
    return 0


def file_named(db, path):
    """[(path, kind)] of the indexed files `path` names: itself, else the files whose path ends with it."""
    path = path.strip().replace("\\", "/").lstrip("./")
    if not path or not re.search(r"\.\w+$", path):
        return []
    hit = db.execute("select path, kind from files where path=?", (path,)).fetchall()
    return hit or db.execute("select path, kind from files where substr(path, -?) = ? order by path",
                             (len(path) + 1, "/" + path)).fetchall()


def dangling(db, root, file, names):
    """The names a document gives that point at nothing: a path not on disk, or `path::name` with no such symbol.
    Only names that look like paths count: a slash with a file extension, a trailing slash, or two slashes."""
    out = []
    for name in dict.fromkeys(n.strip() for n in names):
        base, _, sym = name.partition("::")
        if not PATH_TOKEN.fullmatch(name) or "/" not in base:
            continue
        if not (re.search(r"\.\w+$", base) or base.endswith("/") or base.count("/") >= 2):
            continue
        near = os.path.normpath(os.path.join(os.path.dirname(file), base)).replace(os.sep, "/")
        clean = base.lstrip("./")
        there = next((p for p in (near, clean) if (Path(root) / p).exists()), None)
        if there is None:
            hit = file_named(db, clean)
            there = hit[0][0] if len(hit) == 1 else None
        if there is None:
            out.append(name)
        elif sym and not db.execute("select 1 from nodes where file=? and (qual=? or name=?)",
                                    (there.rstrip("/"), sym.rstrip("()"), sym.rstrip("()"))).fetchone():
            out.append(name)
    return out


def file_impact(root, db, state, file, kind, part):
    """What a file is tied to: for a document, the code and documents its sections name, the documents that link to
    it and the paths it names that are gone; for a code file, the files that import it and the documents naming it."""
    secs = db.execute("select id, qual, line from nodes where file=? and kind='section' order by line", (file,)).fetchall()
    top = db.execute("select id from nodes where file=? and kind='file'", (file,)).fetchone()
    label = db.execute("select c.label from files f join clusters c on c.id=f.cluster where f.path=?", (file,)).fetchone()
    tag = f"  [subsystem: {label[0]}]" if label else ""
    if part:
        chosen = [s for s in secs if s[1] == part or s[1].endswith(" > " + part) or s[1].split(" > ")[-1] == part]
        if not chosen:
            print(f"No section {part!r} in {file}. Its sections: " + "; ".join(heading(s[1]) for s in secs[:12]))
            return 4
        quals = [chosen[0][1]]
        ids = [s[0] for s in secs if s[1] == quals[0] or s[1].startswith(quals[0] + " > ")]
        lines = [f"{file}:{chosen[0][2]}  section {heading(quals[0])}{tag}"]
    else:
        ids = [s[0] for s in secs] + ([top[0]] if top else [])
        quals = None
        noun = "document" if kind in ("doc", "bin") else "code file"
        lines = [f"{file}  {noun}" + (f", {len(secs)} sections" if secs else "") + tag]
    marks = ",".join("?" * len(ids)) or "-1"
    if kind == "code" and not part:
        importers = [f for (f,) in db.execute(
            "select distinct n.file from edges e join nodes n on n.id=e.src where e.dst=? and e.rel='imports' "
            "order by n.file", (top[0] if top else -1,))]
        lines.append(f"imported by: {len(importers)} files" + (": " + ", ".join(importers[:8]) if importers else ""))
        named = db.execute(
            "select distinct n.file, n.line, n.qual, e.conf from edges e join nodes n on n.id=e.src join nodes t "
            "on t.id=e.dst where e.rel='mentions' and t.file=? order by n.file, n.line", (file,)).fetchall()
        lines += twins(root, db, file)
        lines.append(f"documents: {len({d[0] for d in named})} name it or its symbols")
        lines += [f"  {d[0]}:{d[1]}  {heading(d[2]) or '(top)'}" + ("" if d[3] == "EXTRACTED" else "  (INFERRED)")
                  for d in named[:6]]
        print(clip(lines + note(db, state)))
        return 0
    names = db.execute(
        f"select distinct t.file, t.line, t.kind, t.qual, t.name, e.conf, f.kind from edges e join nodes t on t.id=e.dst "
        f"join files f on f.path=t.file where e.src in ({marks}) and e.rel='mentions' and t.file != ? "
        f"order by f.kind != 'code', e.conf, t.file, t.line", ids + [file]).fetchall()
    code = [n for n in names if n[6] == "code"]
    lines.append(f"names: {len(code)} places in code, {len(names) - len(code)} in documents")
    for t in names[:12]:
        what = t[4] if t[2] == "file" else (heading(t[3]) if t[2] == "section" else t[3] or t[4])
        lines.append(f"  {t[0]}:{t[1]}  {t[2]} {what}" + ("" if t[5] == "EXTRACTED" else "  (INFERRED: name match only)"))
    if len(names) > 12:
        lines.append(f"  (+{len(names) - 12} more)")
    back = db.execute(
        f"select distinct n.file, n.line, n.qual from edges e join nodes n on n.id=e.src where e.dst in ({marks}) "
        f"and e.rel='mentions' and n.file != ? order by n.file, n.line", ids + [file]).fetchall()
    lines.append(f"linked from: {len({b[0] for b in back})} documents")
    lines += [f"  {b[0]}:{b[1]}  {heading(b[2]) or '(top)'}" for b in back[:6]]
    said = [n for (n,) in db.execute(
        "select name from uses where file=? and rel in ('mentions','links')" +
        (" and (src=? or substr(src, 1, ?) = ?)" if quals else ""),
        [file] + ([quals[0], len(quals[0]) + 3, quals[0] + " > "] if quals else []))]
    gone = dangling(db, root, file, said)
    lines.append("paths it names that are gone: " + (", ".join(f"`{g}`" for g in gone[:10]) if gone else "none"))
    print(clip(lines + note(db, state)))
    return 0


def opened(root):
    """The index for a page to draw, read as it stands (no refresh), or (None, state) when there is none to draw."""
    db = connect(root, create=False)
    if db is None or not db.execute("select 1 from meta where key='indexed_at'").fetchone():
        return None, "building" if db_path(root).with_suffix(".lock").exists() else "none"
    return db, "ok"


def map_view(root, top=40, most=160):
    """Subsystems and the calls between them, for the board page. The JSON goes to the page, never to the model."""
    db, state = opened(root)
    if db is None:
        return {"state": state}
    clusters = db.execute("select id, label, size from clusters order by size desc limit ?", (top,)).fetchall()
    keep = {c[0] for c in clusters}
    pairs = {}
    for a, b, conf, n in db.execute(
            "select fa.cluster, fb.cluster, e.conf, count(*) from edges e join nodes x on x.id=e.src "
            "join nodes y on y.id=e.dst join files fa on fa.path=x.file join files fb on fb.path=y.file "
            "where e.rel in ('calls','imports','inherits','uses') and fa.cluster != fb.cluster group by 1, 2, 3"):
        if a in keep and b in keep:
            pairs.setdefault((a, b), [0, 0])[conf != "EXTRACTED"] += n
    links = sorted(pairs.items(), key=lambda kv: -sum(kv[1]))[:most]
    total = db.execute("select count(*) from clusters").fetchone()[0]
    db.close()
    return {"state": "ok", "total": total,
            "clusters": [{"id": i, "label": label, "size": size} for i, label, size in clusters],
            "links": [{"src": a, "dst": b, "extracted": n[0], "inferred": n[1]} for (a, b), n in links]}


def around_view(root, token, depth=2, most=60):
    """One symbol with its callers up to `depth` calls away, the tests among them and the documents naming it."""
    db, state = opened(root)
    if db is None:
        return {"state": state}
    rows = exact(db, token)
    real = [r for r in rows if not is_test(r[4])] or rows
    if len(real) != 1:
        db.close()
        return {"state": "ambiguous" if real else "missing",
                "candidates": [f"{r[4]}::{r[3]}" for r in real[:20]]}
    target = real[0]
    ids = [target[0]]
    if target[1] == "class":
        ids += [r[0] for r in db.execute("select id from nodes where file=? and qual like ? and kind='method'",
                                         (target[4], target[3] + ".%"))]
    nodes = {target[0]: {"id": target[0], "label": target[3] or target[2], "file": target[4], "line": target[5],
                         "ring": 0, "kind": "center"}}
    links, frontier = [], set(ids)
    for ring in range(1, depth + 1):
        if not frontier or len(nodes) >= most:
            break
        marks = ",".join("?" * len(frontier))
        found = db.execute(
            f"select n.id, n.qual, n.name, n.file, n.line, e.dst, e.conf, e.rel from edges e join nodes n on n.id=e.src "
            f"where e.dst in ({marks}) and e.rel in ('calls','uses','inherits') and n.kind != 'section' "
            f"order by e.conf, n.file", list(frontier)).fetchall()
        nxt = set()
        for i, qual, name, file, line, dst, conf, rel in found:
            if i in ids:
                continue
            if i not in nodes:
                if len(nodes) >= most:
                    continue
                nodes[i] = {"id": i, "label": qual or name or "<module>", "file": file, "line": line, "ring": ring,
                            "kind": "test" if is_test(file) else "code"}
                nxt.add(i)
            links.append({"src": i, "dst": target[0] if dst in ids else dst, "conf": conf, "rel": rel})
        frontier = nxt
    file_id = db.execute("select id from nodes where file=? and kind='file'", (target[4],)).fetchone()
    marks = ",".join("?" * len(ids))
    for i, qual, file, line, conf in db.execute(
            f"select n.id, n.qual, n.file, n.line, e.conf from edges e join nodes n on n.id=e.src "
            f"where e.rel='mentions' and e.dst in ({marks},?) group by n.id limit 12",
            ids + [file_id[0] if file_id else -1]):
        nodes.setdefault(i, {"id": i, "label": heading(qual) or file, "file": file, "line": line, "ring": 1,
                             "kind": "doc"})
        links.append({"src": i, "dst": target[0], "conf": conf, "rel": "mentions"})
    db.close()
    return {"state": "ok", "center": target[0], "nodes": list(nodes.values()),
            "links": [l for l in links if l["src"] in nodes and l["dst"] in nodes], "capped": len(nodes) >= most}


def status(root):
    db = connect(root, create=False)
    if db is None:
        print(f"no index for {root}")
        return 2
    counts = dict(db.execute("select kind, count(*) from files group by kind"))
    nodes = db.execute("select count(*) from nodes where kind not in ('file','section','part')").fetchone()[0]
    edges = dict(db.execute("select conf, count(*) from edges group by conf"))
    meta = dict(db.execute("select key, value from meta"))
    size = sum(p.stat().st_size for p in db_path(root).parent.glob(db_path(root).name + "*"))
    print(f"index\t{db_path(root)}\t{size / 1e6:.1f} MB")
    if "indexed_at" not in meta:
        building = db_path(root).with_suffix(".lock").exists()
        print("state\tbuilding: the first index is in progress, retry in a minute" if building
              else "state\tnot built yet: run graph.py index")
        return 2
    print(f"files\t{counts.get('code', 0)} code\t{counts.get('doc', 0) + counts.get('bin', 0)} documents\t"
          f"{counts.get('skip', 0)} waiting for setup\t{meta.get('pending', 0)} documents waiting to be converted")
    unread = db.execute("select path, why from unread order by path").fetchall()
    for path, why in unread[:UNREAD_SHOWN]:
        print(f"not read\t{path}\t{why[:120]}")
    if len(unread) > UNREAD_SHOWN:
        print(f"not read\t(+{len(unread) - UNREAD_SHOWN} more)")
    print(f"symbols\t{nodes}\tedges\t{edges.get('EXTRACTED', 0)} extracted\t{edges.get('INFERRED', 0)} inferred")
    for i, label, n, d in db.execute("select c.id, c.label, c.size, count(f.path) from clusters c left join files f "
                                     "on f.cluster=c.id and f.kind in ('doc','bin') group by c.id order by c.size desc limit 12"):
        print(f"subsystem\t{n} files\t{d} documents\t{label}")
    return 0


def setup():
    """The venv that holds tree-sitter and its grammars, from the pinned, hashed requirements file."""
    python = venv_python()
    venv = python.parent.parent
    try:
        venv.parent.mkdir(parents=True, exist_ok=True)
        r = subprocess.run([sys.executable, "-I", "-m", "venv", str(venv)], capture_output=True, text=True)
        if r.returncode != 0:
            print(f"FAIL\tvenv\t{(r.stderr or r.stdout).strip()[-300:]}")
            return 1
        r = subprocess.run([str(python), "-I", "-m", "pip", "install", "--disable-pip-version-check", "--no-input",
                            "--only-binary", ":all:", "--require-hashes", "--no-deps", "-r",
                            str(HERE / "requirements-graph.txt")], capture_output=True, text=True, timeout=600)
        if r.returncode != 0:
            print(f"FAIL\tpip\t{(r.stderr or r.stdout).strip()[-300:]}")
            return 1
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"FAIL\tinstall\t{e}")
        return 1
    print(f"READY\t{venv}\trun `graph.py index --full` in each project to read the other languages")
    return 0


def on_disk(root, rel):
    """[(qual, line, end, digest of its own text)] of the functions, methods and classes of a code file as it stands on
    disk, or None when it does not parse now."""
    if rel.endswith(".py"):
        got = extract(Path(root), rel, "code")
        return [(d["qual"], d["line"], d["end"], d["own"]) for d in got[0][1:]] if isinstance(got, tuple) else None
    if not venv_python().is_file():
        return None
    try:
        r = subprocess.run([str(venv_python()), "-I", "-X", "utf8", str(Path(__file__).resolve()), "spans", rel, "--root",
                            str(root)], capture_output=True, timeout=SPANS_SECONDS, creationflags=NO_WINDOW,
                           env=dict(os.environ, **{CHILD: "1"}))
        got = json.loads(r.stdout)
        return None if got is None else [tuple(x) for x in got]
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def spans(root, db, rel):
    """[(qual, line, end)] of the symbols of a code file as it stands on disk; as the index has them when the file is
    unchanged or does not parse now."""
    st = os.stat(Path(root) / rel)
    same = db.execute("select 1 from files where path=? and mtime=? and size=?", (rel, st.st_mtime_ns, st.st_size)).fetchone()
    now = None if same else on_disk(root, rel)
    return [x[:3] for x in now] if now else db.execute(
        "select qual, line, end from nodes where file=? and kind in ('function','method','class','constant') order by line",
        (rel,)).fetchall()


def innermost(found, first, last):
    """The symbols of `found` the lines first to last fall in, without those that hold another of them."""
    hit = [r for r in found if r[1] <= last and r[2] >= first]
    return [r[0] for r in hit if not any(r[1] <= o[1] and o[2] <= r[2] and r[1:] != o[1:] for o in hit)]


def family(suffix):
    lang = CODE.get(suffix.lower())
    return FAMILY.get(lang, lang)


def copies(root, db, file):
    """[(path, how it differs)] of the code files that are the same work as `file`: the same name and most lines alike,
    or the same name in another language with symbols in common, or with none when other files of the two folders are
    such a pair."""
    plain = lambda s: re.sub(r"[\W_]", "", s.lower())
    suffix, stem = Path(file).suffix, plain(Path(file).stem)
    code = [p for (p,) in db.execute("select path from files where kind='code' and path!=? order by path", (file,))]
    alike = [p for p in code if plain(Path(p).stem) == stem]
    if not alike:
        return []
    text = lambda p: [x.rstrip() for x in (Path(root) / p).read_text(encoding="utf-8", errors="replace").splitlines()]
    names = lambda p: {plain(n) for (n,) in db.execute("select name from nodes where file=? and kind in "
                                                       "('function','method','class','constant')", (p,)) if len(n) > 3}
    count = lambda c: sum(c.values())
    place = lambda p: (p.rpartition("/")[0], os.path.splitext(p)[1])
    folders, known = {}, {}

    def ported(p):
        if not folders:
            for x in code:
                folders.setdefault(place(x), []).append((plain(Path(x).stem), x))
        known_names = lambda x: known[x] if x in known else known.setdefault(x, names(x))
        there = {}
        for other, x in folders[place(p)]:
            there.setdefault(other, []).append(x)
        return any(len(known_names(x) & known_names(y)) >= COPY_NAMES
                   for other, x in folders.get(place(file), []) if other != stem for y in there.get(other, []))

    out = []
    with contextlib.suppress(OSError):
        mine, my_names = text(file), names(file)
        lines = Counter(x.strip() for x in mine if x.strip())
        for p in alike:
            if Path(p).suffix != suffix:
                shared = len(my_names & names(p))
                if shared >= COPY_NAMES:
                    out.append((p, f"another language, {shared} names in common"))
                elif ported(p):
                    out.append((p, f"another language, {shared or 'no'} name{'' if shared == 1 else 's'} in common, "
                                   "but the files beside both are ports"))
                continue
            theirs = text(p)
            other = Counter(x.strip() for x in theirs if x.strip())
            size, same = max(count(lines), count(other)), count(lines & other)
            if min(count(lines), count(other)) < COPY_LINES or same < COPY_ALIKE * size:
                continue
            n = size - same
            out.append((p, "identical" if theirs == mine else
                        f"{n} of {size} lines {'differs' if n == 1 else 'differ'}" if n else "same lines, other order or indent"))
    return out


def copy_lines(found):
    return [f"  {p}  {how}" for p, how in found[:COPIES_SHOWN]] + (
        [f"  (+{len(found) - COPIES_SHOWN} more)"] if len(found) > COPIES_SHOWN else [])


def copy_note(root, db, file, found):
    """The copies of `file` for an agent about to compare them: the lines that differ when they are few, else the
    functions they are in and the command that shows them."""
    raw = lambda p: (Path(root) / p).read_bytes()
    text = lambda b: [x.rstrip() for x in b.decode("utf-8", "replace").splitlines()]
    mine = raw(file)
    lines, crlf, groups = text(mine), b"\r\n" in mine, {}
    mixed = False
    for p, how in found[:COPIES_SHOWN]:
        theirs = raw(p) if Path(p).suffix == Path(file).suffix else None
        mixed |= theirs is not None and (b"\r\n" in theirs) != crlf
        groups.setdefault((how, tuple(text(theirs)) if theirs is not None else p), []).append(p)
    out = [f"Code graph: {file} has {len(found)} {'copies' if len(found) > 1 else 'copy'} in this project"
           + (" (some end lines with CRLF and some with LF, which is left out here; `diff` needs --strip-trailing-cr):"
              if mixed else ":")]
    for (how, theirs), paths in groups.items():
        head = f"  {', '.join(paths)}  {how}"
        if " differ" not in how:
            out.append(head)
            continue
        changed = []
        if int(how.split()[0]) <= DIFF_LINES:
            for tag, a, b, c, d in difflib.SequenceMatcher(None, lines, theirs).get_opcodes():
                if tag != "equal":
                    changed += [(n + 1, "-", lines[n]) for n in range(a, b) if lines[n]]
                    changed += [(n + 1, "+", theirs[n]) for n in range(c, d) if theirs[n]]
        if 0 < len(changed) <= DIFF_LINES:
            out += [head + ":", *(f"    {n}{sign} {x[:DIFF_WIDTH]}" for n, sign, x in changed)]
            continue
        names = []
        for p, here, there in ((file, lines, theirs), (paths[0], theirs, lines)):
            other = {x.strip() for x in there}
            own = [n for n, x in enumerate(here, 1) if x.strip() and x.strip() not in other]
            names += [name for name, at, end in db.execute(
                "select name, line, end from nodes where file=? and kind in ('function','method') order by line", (p,))
                if any(at <= n <= end for n in own)]
        names = list(dict.fromkeys(names))
        out.append(head + (f", in {', '.join(names[:8])}" + (f" (+{len(names) - 8} more)" if len(names) > 8 else "")
                           if names else "")
                   + f": `git diff --no-index --ignore-cr-at-eol {shlex.quote(file)} {shlex.quote(paths[0])}`")
    if len(found) > COPIES_SHOWN:
        out.append(f"  (+{len(found) - COPIES_SHOWN} more)")
    return out


def twins(root, db, file):
    found = copies(root, db, file)
    return [f"copies: {len(found)} of its file", *copy_lines(found)] if found else []


def opened_code(root, cwd, call):
    """The code files under `root` a finished Read or shell call showed."""
    given = call.get("tool_input") or {}
    if call.get("tool_name") == "Read":
        paths = [str(given.get("file_path") or "")]
    elif call.get("tool_name") in ("Bash", "PowerShell") and OPENS.search(str(given.get("command") or "")):
        command = str(given["command"])
        folders = ["", *SHELL_FOLDER.findall(command)]
        paths = [os.path.join(cwd, f, p) for p in SHELL_PATH.findall(command) for f in folders]
    else:
        return []
    out = []
    for p in paths:
        if os.path.splitext(p)[1].lower() in CODE:
            with contextlib.suppress(ValueError, OSError):
                if Path(p).is_file():
                    out.append(Path(p).resolve().relative_to(Path(root).resolve()).as_posix())
    return list(dict.fromkeys(out))


def compared_code(db, call):
    """The code files a shell command compares or a `find` of this script answered with. A command may keep the folder
    and the name apart, as a loop does, so a file counts when both are in it."""
    command = str((call.get("tool_input") or {}).get("command") or "").replace("\\", "/")
    if call.get("tool_name") not in ("Bash", "PowerShell"):
        return []
    if RUNS_FIND.search(command):
        said = call.get("tool_response")
        said = str(said.get("stdout") or "") if isinstance(said, dict) else str(said or "")
        known = {p for (p,) in db.execute("select path from files where kind='code'")}
        return [p for p in dict.fromkeys(FOUND_FILE.findall(said)) if p in known]
    if not COMPARES.search(command):
        return []
    has = lambda word: re.search(r"(?<!\w)" + re.escape(word) + r"(?!\w)", command)
    named = [p for (p,) in db.execute("select path from files where kind='code' order by path")
             if "/" in p and Path(p).stem in command and has(Path(p).stem) and has(p.rpartition("/")[0])]
    stems = Counter(Path(p).stem for p in named)
    return [p for p in named if stems[Path(p).stem] > 1]


def before_edit(root, event):
    tool = event.get("tool_input") or {}
    path = tool.get("file_path")
    if not path:
        return
    rel = Path(path).resolve().relative_to(Path(root).resolve()).as_posix()
    suffix = Path(rel).suffix.lower()
    db = connect(root, create=False, wait=HOOK_WAIT) if suffix in CODE or suffix in TEXT_DOCS else None
    if db is None:
        return
    if suffix in TEXT_DOCS:
        return before_doc_edit(root, db, rel, tool, str(event.get("session_id") or ""))
    old = tool.get("old_string")
    if not old:
        return
    src = Path(path).read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
    old = old.replace("\r\n", "\n")
    at = src.find(old)
    if at < 0:
        return
    first = src.count("\n", 0, at) + 1
    last = first + old.count("\n")
    session = str(event.get("session_id") or "")
    now, out = int(time.time()), []
    inner = innermost(spans(root, db, rel), first, last)
    db.execute("delete from told where at<?", (now - TOLD_SECONDS,))
    for key, note in change_notes(root, db, rel, dict.fromkeys(inner, False), copies(root, db, rel),
                                  [(old, inner[0] if inner else "")], session, "this edit"):
        db.execute("insert or ignore into told values(?,?,?)", (session, key, now))
        out += note
    db.commit()
    say(out)


def change_notes(root, db, rel, symbols, alike, held, session, what):
    """(key, note) for the copies `alike` of `rel` that still hold a changed text, and for each changed symbol that code uses
    or documents name; those the session was told are left out, and the caller records the key of each note it shows.
    `symbols` is {qual: whether it is gone from the file}, `held` [(old text, the symbol it was in)]. A symbol that is
    gone is told only with the files that still hold its name."""
    told = lambda key: db.execute("select 1 from told where session=? and symbol=?", (session, key)).fetchone()
    same, place = [], ""
    for p, how in alike:
        with contextlib.suppress(OSError):
            if Path(p).suffix == Path(rel).suffix:
                text = (Path(root) / p).read_text(encoding="utf-8", errors="replace").replace("\r\n", "\n")
                at = next((q for old, q in held if old.strip() and old in text), None)
                if at is not None:
                    place = place if same else at
                    same.append((p, how))
    if same and not told(f"copy:{rel}::{place}"):
        yield f"copy:{rel}::{place}", [
            f"Code graph: the text {what} changes in {rel} is also in its copies; change them too if it should hold there:",
            *copy_lines(same)]
    texts = {}

    def holds(file, name):
        if file not in texts:
            try:
                texts[file] = (Path(root) / file).read_text(encoding="utf-8", errors="replace")
            except OSError:
                texts[file] = ""
        return os.path.splitext(file)[1].lower() not in {**CODE, **dict.fromkeys(TEXT_DOCS)} or re.search(
            rf"(?<!\w){re.escape(name)}(?!\w)", texts[file])

    for qual, gone in symbols.items():
        key = f"{rel}::{qual}" + (" gone" if gone else "")
        found = None if told(key) else db.execute(
            "select id, name from nodes where file=? and qual=? and kind in ('function','method','class','constant')",
            (rel, qual)).fetchone()
        if not found:
            continue
        node, name = found
        callers = db.execute(
            "select n.file, e.line, n.qual, e.conf from edges e join nodes n on n.id=e.src where e.dst=? and e.src!=? "
            "and e.rel in ('calls','uses','inherits') and n.kind!='section' order by e.conf, n.file, e.line",
            (node, node)).fetchall()
        docs = db.execute(
            "select distinct n.file, n.line, n.qual from edges e join nodes n on n.id=e.src where e.dst=? "
            "and e.rel='mentions' order by e.conf, n.file, n.line", (node,)).fetchall()
        if gone:
            callers, docs = [c for c in callers if holds(c[0], name)], [d for d in docs if holds(d[0], name)]
        if not (callers or docs):
            continue
        if gone:
            head = f"{rel}::{qual} is gone from the file after {what}; " + (
                f"{len(callers)} places used it:" if callers else "documents still name it:")
        elif callers:
            head = f"{rel}::{qual} is used in {len(callers)} places; check they still hold after {what}:"
        else:
            head = f"documents name {rel}::{qual}; check they still hold after {what}:"
        note = [f"Code graph: {head}"]
        note += [f"  {f}:{line}  {q or '<module>'}" + ("" if conf == "EXTRACTED" else "  (INFERRED: name match only)")
                 for f, line, q, conf in callers[:EDIT_CALLERS]]
        if len(callers) > EDIT_CALLERS:
            note.append(f"  (+{len(callers) - EDIT_CALLERS} more: `impact {rel}::{qual}`)")
        yield key, note + [f"  {f}:{line}  {heading(q) or '(top)'} (document)" for f, line, q in docs[:EDIT_DOCS]]


def replaced_text(root, rel):
    """[(first line, last line, old text)] of what differs in a file from the last commit; empty where git cannot say.
    Git is kept from refreshing its index: stopped at the time limit, it would leave the index locked."""
    try:
        r = subprocess.run(["git", "--literal-pathspecs", "-c", "diff.autoRefreshIndex=false", "-C", str(root), "diff", "-U0",
                            "--no-color", "--no-ext-diff", "--ignore-cr-at-eol", "HEAD", "--", rel],
                           capture_output=True, timeout=DIFF_SECONDS, creationflags=NO_WINDOW)
    except (OSError, subprocess.TimeoutExpired):
        return []
    out, lines = [], iter(r.stdout.decode("utf-8", "replace").split("\n"))
    for line in lines:
        if m := HUNK.match(line):
            gone, first, new = int(m[1] or 1), int(m[2]), int(m[3] or 1)
            body = [next(lines, "") for _ in range(gone + new)]
            out.append((first, first + max(new, 1) - 1, "\n".join(x[1:].rstrip("\r") for x in body[:gone])))
    return out


def command_notes(root, db, session):
    """The notes for the code files that changed since the index read them, or since the session's last check when the index
    was refreshed in between. Each state of a file is checked once a session. The check stops at CHANGED_TOLD notes or
    CHANGED_SECONDS; the files left are named and checked after the next command."""
    began, until, out, count, left = time.time(), time.monotonic() + CHANGED_SECONDS, [], 0, []
    db.execute("delete from told where at<?", (began - TOLD_SECONDS,))
    told = dict(db.execute("select symbol, at from told where session=?", (session,)))
    late = {}
    for rel, qual in db.execute("select file, qual from bodies where at>?", (told.get("checked", began),)):
        late.setdefault(rel, {})[qual] = False
    for rel, mtime, size in db.execute("select path, mtime, size from files where kind='code' and mtime>0 order by path").fetchall():
        try:
            st = os.stat(Path(root) / rel)
        except OSError:
            continue
        state, same = f"seen:{rel}:{st.st_mtime_ns}:{st.st_size}", (st.st_mtime_ns, st.st_size) == (mtime, size)
        if state in told or same and rel not in late:
            continue
        if left or time.monotonic() > until:
            left.append(rel)
            continue
        symbols, now = late.get(rel, {}), None if same else on_disk(root, rel)
        if now is not None:
            digests = {x[0]: x[3] for x in now}
            had = db.execute("select qual, digest from bodies where file=?", (rel,)).fetchall()
            symbols = {**{q: True for q, _ in had if q not in digests},
                       **{q: False for q, digest in had if digests.get(q, digest) != digest or q in symbols and q in digests}}
        alike = copies(root, db, rel) if symbols else []
        found = spans(root, db, rel) if same or now is None else [x[:3] for x in now]
        held = [(old, next(iter(innermost(found, first, last)), "")) for first, last, old in replaced_text(root, rel)] if alike else []
        for key, note in change_notes(root, db, rel, symbols, alike, held, session, "this command"):
            if count == CHANGED_TOLD:
                left.append(rel)
                break
            db.execute("insert or ignore into told values(?,?,?)", (session, key, began))
            out += note
            count += 1
        else:
            db.execute("insert or ignore into told values(?,?,?)", (session, state, began))
        db.commit()
    if left:
        out.append(f"Code graph: {len(left)} more changed files are checked after the next command: {', '.join(left[:CHANGED_TOLD])}"
                   + (", ..." if len(left) > CHANGED_TOLD else ""))
    else:
        db.execute("insert or replace into told values(?,'checked',?)", (session, began))
    db.commit()
    return out


def after_batch(raw):
    """What a finished tool batch left out: the copies of a code file just opened, compared or found; for a file a command
    changed, what an edit of it would have been told; for a function, class or method only one place defines, the definition and callers in files the search's result does not name. Each name is told once a session; a failure
    ends silently, as in `hook`."""
    try:
        event = json.loads(raw.decode("utf-8", "replace"))
        root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd")
        if not root or not Path(root).is_dir() or os.environ.get(CHILD):
            return
        asked, opened_now = [], []
        for call in event.get("tool_calls") or []:
            opened_now += opened_code(root, event.get("cwd") or root, call)
            given = call.get("tool_input") or {}
            if call.get("tool_name") == "Grep":
                patterns = [str(given.get("pattern") or "")]
            elif call.get("tool_name") in ("Bash", "PowerShell"):
                patterns = ["".join(m) for m in SEARCH_COMMAND.findall(str(given.get("command") or ""))]
            else:
                continue
            seen = json.dumps([given, call.get("tool_response")], ensure_ascii=False)
            asked += [(name, seen) for p in patterns for name in SEARCH_NAME.findall(p) if CODE_SHAPED.search(name)]
        shell = [c for c in event.get("tool_calls") or [] if c.get("tool_name") in ("Bash", "PowerShell")
                 and re.search(f"{COMPARES.pattern}|{RUNS_FIND.pattern}", str((c.get("tool_input") or {}).get("command") or ""))]
        wrote = any(c.get("tool_name") in ("Bash", "PowerShell")
                    and WRITES.search(str((c.get("tool_input") or {}).get("command") or "")) for c in event.get("tool_calls") or [])
        db = connect(root, create=False, wait=HOOK_WAIT) if asked or opened_now or shell or wrote else None
        if db is None:
            return
        for call in shell:
            opened_now += compared_code(db, call)
        session, now, out = str(event.get("session_id") or ""), int(time.time()), []
        if wrote:
            out += command_notes(root, db, session)
        groups = 0
        for file in dict.fromkeys(opened_now):
            if groups == COPY_GROUPS:
                break
            if db.execute("select 1 from told where session=? and symbol=?", (session, f"copies:{file}")).fetchone():
                continue
            found = copies(root, db, file)
            if found:
                db.executemany("insert or ignore into told values(?,?,?)",
                               [(session, f"copies:{p}", now) for p in (file, *(p for p, _ in found))])
                out += copy_note(root, db, file, found)
                groups += 1
        notes = 0
        for name, seen in dict(asked).items():
            found = [r for r in exact(db, name) if not is_test(r[4])]
            if len(found) != 1:
                continue
            node, _, _, qual, file, line = found[0][:6]
            callers = [c for c in db.execute(
                "select n.file, min(e.line), n.qual from edges e join nodes n on n.id=e.src where e.dst=? and n.file!=? "
                "and e.rel in ('calls','uses','inherits') and e.conf='EXTRACTED' and n.kind!='section' "
                "group by n.file, n.qual order by n.file, e.line", (node, file)) if Path(c[0]).name not in seen]
            hidden = Path(file).name not in seen
            shown = {family("." + e) for e in SHOWS_CODE.findall(seen)}
            if hidden and (shown and family(Path(file).suffix) not in shown or found[0][1] == "constant" and not callers):
                continue
            if not (callers or hidden) or db.execute("insert or ignore into told values(?,?,?)",
                                                     (session, f"search:{file}::{qual}", now)).rowcount == 0:
                continue
            out.append(f"Code graph: {qual} is defined at {file}:{line}" + (
                "; also used where this search did not show:" if callers else ""))
            out += [f"  {f}:{at}  {q or '<module>'}" for f, at, q in callers[:SEARCH_CALLERS]]
            if len(callers) > SEARCH_CALLERS:
                out.append(f"  (+{len(callers) - SEARCH_CALLERS} more: `impact {file}::{qual}`)")
            notes += 1
            if notes == SEARCH_NOTES:
                break
        db.commit()
        say(out, "PostToolBatch")
    except Exception:
        return


def say(out, event="PreToolUse"):
    if out:
        print(json.dumps({"hookSpecificOutput": {"hookEventName": event, "additionalContext": "\n".join(out)}},
                         ensure_ascii=False))


def before_doc_edit(root, db, rel, tool, session):
    """A document edit that names a path not on disk, or `path::name` with no such symbol, is told once a session."""
    new = "\n".join([tool.get("new_string") or ""] + [e.get("new_string") or "" for e in tool.get("edits") or []])
    names = TICKED.findall(new) + [t for t in LINK.findall(new) if "://" not in t]
    now = int(time.time())
    db.execute("delete from told where at<?", (now - TOLD_SECONDS,))
    gone = [g for g in dangling(db, root, rel, names)
            if db.execute("insert or ignore into told values(?,?,?)", (session, f"{rel}->{g}", now)).rowcount]
    db.commit()
    if gone:
        say([f"Code graph: this edit of {rel} names paths that are not on disk: "
             + ", ".join(f"`{g}`" for g in gone[:8]) + ". Fix them, or say in the text that they are planned."])


def hook():
    """A hook must never break a session, so every failure ends silently."""
    try:
        event = json.loads(sys.stdin.read() or "{}")
    except ValueError:
        event = {}
    try:
        root = os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd")
        if not root or not Path(root).is_dir() or os.environ.get(CHILD):
            return
        if event.get("hook_event_name") == "PreToolUse":
            return before_edit(root, event)
        with contextlib.suppress(sqlite3.Error):
            db = connect(root, create=False, wait=HOOK_WAIT) if event.get("session_id") else None
            if db is not None:
                db.execute("insert or replace into told values(?,'checked',?)", (str(event["session_id"]), time.time()))
                db.commit()
                db.close()
        flags = 0x00000200 | 0x08000000 if sys.platform == "win32" else 0
        subprocess.Popen([sys.executable, "-I", "-X", "utf8", str(Path(__file__).resolve()), "index", root],
                         stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=flags, start_new_session=sys.platform != "win32", close_fds=True)
        db = connect(root, create=False)
        indexed = db is not None and db.execute("select 1 from meta where key='indexed_at'").fetchone()
        if indexed:
            wanted = db.execute("select 1 from files limit 1").fetchone()
        else:
            wanted = (Path(root) / ".git").exists()
        if wanted:
            print(RULE.format(script=Path(__file__).resolve().as_posix()))
    except Exception:
        return


def main(argv):
    if len(argv) < 2 or argv[1] in ("-h", "--help"):
        print(__doc__)
        return 0
    command, rest = argv[1], argv[2:]
    if command == "hook":
        hook()
        return 0
    if command == "setup":
        return setup()
    python = venv_python()
    if python.is_file() and not os.environ.get(CHILD) and Path(sys.prefix).resolve() != python.parent.parent.resolve():
        cmd = [str(python), "-I", "-X", "utf8", str(Path(__file__).resolve()), *argv[1:]]
        env = dict(os.environ, **{CHILD: "1"})
        if sys.stdout and sys.stdout.isatty():
            return subprocess.run(cmd, env=env).returncode
        r = subprocess.run(cmd, env=env, capture_output=True, creationflags=NO_WINDOW)
        for stream, data in ((sys.stdout, r.stdout), (sys.stderr, r.stderr)):
            if stream and data:
                stream.flush()
                if hasattr(stream, "buffer"):
                    stream.buffer.write(data)
                    stream.buffer.flush()
                else:
                    stream.write(data.decode("utf-8", "replace"))
        return r.returncode

    def option(name, default):
        if name in rest:
            i = rest.index(name)
            value = rest[i + 1] if i + 1 < len(rest) else default
            del rest[i:i + 2]
            return value
        return default

    root_opt = option("--root", None)
    limit, depth, full = int(option("--limit", 8)), int(option("--depth", 2)), "--full" in rest
    args = [a for a in rest if a not in ("--full", "--all")]
    if command in ("index", "status"):
        root = Path(args[0] if args else root_opt or os.environ.get("CLAUDE_PROJECT_DIR") or ".").resolve()
    else:
        root = Path(root_opt or os.environ.get("CLAUDE_PROJECT_DIR") or ".").resolve()
    if not root.is_dir():
        print(f"FAILED\tnot a folder: {root}")
        return 1
    if command == "index":
        started = time.monotonic()
        db, state = refresh(root, full=full, slow=True)
        if state == "busy":
            print("BUSY\tanother process is indexing this checkout")
            return 0
        if state == "loose":
            print(f"SKIPPED\t{LOOSE}")
            return 0
        print(f"INDEXED\t{time.monotonic() - started:.1f}s")
        return status(root)
    if command == "status":
        return status(root)
    if command == "spans" and args:
        got = extract(root, args[0], "code")
        print(json.dumps([(d["qual"], d["line"], d["end"], d["own"]) for d in got[0][1:]] if isinstance(got, tuple) else None))
        return 0
    if command in ("find", "impact") and args:
        return find(root, " ".join(args), limit) if command == "find" else impact(root, args[0], depth, "--all" in rest)
    print(__doc__)
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv))

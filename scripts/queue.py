#!/usr/bin/env python3
"""The project's queue of owner decisions.

Tickets are Markdown files in <root>/queue/, its own git repository. This script is the only writer: every write
regenerates board.json and commits only its own paths, so sessions writing at once never commit
each other's files. Output is paths and counts, never ticket bodies.

  queue.py init <root>
  queue.py ask <root> --title T --question Q --option O [--option O ...] --priority N --reason R --session UUID [--goal G<n>|none] [--default D] [--link P ...] [--ticket ID]
  queue.py decide <root> <id> --text T [--priority N]
  queue.py move <root> <id> <status> [--priority N] [--session UUID] [--goal G<n>|none]
  queue.py done <root> <id>
  queue.py drop <root> <id>        the owner removes a waiting question (closed with a record line)
  queue.py log <root> --session UUID --phase P --decision D --why W --evidence E --result R [--goal G<n>|none] [--supersedes TS]
                                   one row of the decision trail, queue/trail.tsv, append-only
  queue.py pause <root> --session UUID --note FILE (--title T | --ticket ID) [--goal G<n>|none] [--priority N]
                                   unfinished work any later session may pick up; the note needs ## Goal, ## Verified, ## Next, ## Files
  queue.py board <root>
  queue.py deliver <root> <id>     prints SEND<TAB>local_<UUID><TAB><message> for the asking session
  queue.py sessions <root>         repairs ticket session values to bare UUIDs
  queue.py serve <root> [--port N] the board page (ui/board.html) on 127.0.0.1, read live, answers and drops written through
  queue.py hook                    SessionStart / UserPromptSubmit hook: event JSON on stdin
"""
import argparse
import json
import os
import re
import subprocess
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import goals
import once
import project_root

QUEUE = "queue"
PLUGIN = Path(__file__).resolve().parents[1]
STATES = ("new", "researching", "ready", "doing", "verify", "done", "needs-owner", "blocked", "paused")
FIELDS = ("status", "waiting_on", "priority", "priority_reason", "session", "links", "returns")
OPTIONAL = ("default", "goal")
UUID = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}")
TICKET_ID = re.compile(r"\b\d{8}-[a-z0-9-]+\b")
SELF = "self:"
DROPPED = "dropped by the owner"
HOOK_LINES = 10
ASKING_TURN_TAIL_S = 300
CLOSE_OR_SHRINK = "Close this ticket or shrink it to one step?"
CLOSE_OPTIONS = ["A: close it", "B: shrink it to one step"]
LINE_MAX = 120
TRAIL = "trail.tsv"
TRAIL_COLS = ("ts", "session", "phase", "decision", "why", "evidence", "result", "goal")
NO_GOAL = "none"
IDLE_DAYS = 14
TRAIL_SHOWN = 8
CELL_MAX = 300
PHASE_MAX = 40
TS_FORMAT = "%Y-%m-%dT%H:%M:%SZ"
NOTE_HEADS = ("Goal", "Verified", "Next", "Files")
STALE_PAUSED_S = 3 * 86400
STALE_DOING_S = 7 * 86400
PICKUP_SHOWN = 3


class Refused(Exception):
    pass


def qdir(root):
    return Path(root) / QUEUE


def git(root, *args, check=True):
    r = subprocess.run(["git", "-C", str(qdir(root)), *args], capture_output=True, text=True, encoding="utf-8")
    if check and r.returncode:
        raise Refused(f"git {args[0]}: {(r.stderr or r.stdout).strip().splitlines()[-1:]}")
    return r


def write_atomic(path, text):
    tmp = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    tmp.write_text(text, encoding="utf-8", newline="\n")
    for _ in range(40):  # Windows refuses the replace while another process has the target open
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            time.sleep(0.05)
    tmp.unlink(missing_ok=True)
    raise Refused(f"could not replace {path.as_posix()}: in use")


def read_ticket(path):
    return parse_ticket(Path(path).read_text(encoding="utf-8"), Path(path).stem)


def parse_ticket(text, tid):
    m = re.match(r"---\n(.*?)\n---\n(.*)\Z", text, re.S)
    if not m:
        raise ValueError("no frontmatter")
    meta = {}
    for line in m.group(1).splitlines():
        key, sep, value = line.partition(": ")
        if not sep or key not in FIELDS + OPTIONAL:
            raise ValueError(f"bad line: {line[:40]}")
        meta[key] = value
    if not set(FIELDS) <= set(meta):
        raise ValueError(f"missing: {', '.join(sorted(set(FIELDS) - set(meta)))}")
    if meta["status"] not in STATES or meta["priority"] not in ("1", "2", "3"):
        raise ValueError("bad status or priority")
    links = json.loads(meta["links"])
    if not isinstance(links, list) or not all(isinstance(l, str) for l in links):
        raise ValueError("links is not a list of paths")
    body = m.group(2).splitlines()
    if not body or not body[0].startswith("# "):
        raise ValueError("no title")
    options = [l[2:] for l in body if l.startswith("- ")]
    decisions = [l[len("decision: "):] for l in body if l.startswith("decision: ")]
    question = "\n".join(l for l in body[1:] if l.strip() and not l.startswith(("- ", "decision: "))).strip()
    return {"id": tid, "title": body[0][2:], "status": meta["status"], "waiting_on": meta["waiting_on"],
            "priority": int(meta["priority"]), "priority_reason": meta["priority_reason"], "session": meta["session"],
            "links": links, "returns": int(meta["returns"]), "default": meta.get("default", ""), "goal": meta.get("goal", ""), "question": question,
            "options": options, "decisions": decisions}


def render_ticket(t):
    meta = dict(t, priority=str(t["priority"]), returns=str(t["returns"]), links=json.dumps(t["links"], ensure_ascii=False))
    head = "\n".join(f"{k}: {meta[k]}" for k in FIELDS + OPTIONAL if k in FIELDS or meta.get(k))
    body = [f"# {t['title']}", "", t["question"], ""] + [f"- {o}" for o in t["options"]]
    if t["decisions"]:
        body += [""] + [f"decision: {d}" for d in t["decisions"]]
    return f"---\n{head}\n---\n" + "\n".join(body) + "\n"


def slug(title, day, tickets):
    base = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")[:40].strip("-")
    taken = {p.stem for p in tickets.glob("*.md")}
    if not base:
        n = 1
        while f"{day}-t{n}" in taken:
            n += 1
        return f"{day}-t{n}"
    name, n = f"{day}-{base}", 2
    while name in taken:
        name, n = f"{day}-{base}-{n}", n + 1
    return name


def set_status(t, status):
    if t["status"] in ("doing", "verify") and status in ("ready", "needs-owner"):
        t["returns"] += 1
        if t["returns"] == 3:
            t["question"], t["options"], status = CLOSE_OR_SHRINK, list(CLOSE_OPTIONS), "needs-owner"
    t["status"] = status
    t["waiting_on"] = "owner" if status == "needs-owner" else "agent"


def last_line(root, links):
    for link in links:
        p = Path(link) if Path(link).is_absolute() else Path(root) / link
        if p.is_file():
            with p.open("rb") as f:
                f.seek(max(0, p.stat().st_size - 65536))
                lines = [l.strip() for l in f.read().decode("utf-8", "replace").splitlines() if l.strip()]
            return lines[-1][:LINE_MAX] if lines else ""
    return ""


def age_of(root, path):
    r = git(root, "log", "--diff-filter=A", "--format=%ct", "--", f"tickets/{path.name}", check=False)
    stamps = r.stdout.split()
    born = int(stamps[-1]) if stamps else int(path.stat().st_mtime)
    return int(time.time()) - born


def clean(text):
    return re.sub(r"[\r\n`]+", " ", str(text)).strip()


def norm_session(value):
    v = (value or "").strip().lower()
    v = v[len("local_"):] if v.startswith("local_") else v
    if not UUID.fullmatch(v):
        raise Refused("--session takes this session's id, a UUID or local_<UUID>; the queue hook prints it at session start")
    return v


def transcripts(root):
    return Path.home() / ".claude/projects" / re.sub(r"[^A-Za-z0-9]", "-", str(Path(root).resolve()))


def session_info(root, sid):
    path = transcripts(root) / f"{sid}.jsonl"
    try:
        size, mtime = path.stat().st_size, int(path.stat().st_mtime)
    except (OSError, ValueError):
        return {"title": clean(sid)[:8], "last_active": None, "gone": True}
    title = ""
    try:
        with path.open("rb") as f:
            f.seek(max(0, size - 65536))
            for line in f.read().decode("utf-8", "replace").splitlines():
                if '"custom-title"' in line:
                    try:
                        title = json.loads(line).get("customTitle") or title
                    except (ValueError, AttributeError):
                        pass
    except OSError:
        pass
    return {"title": clean(title)[:80] or sid[:8], "last_active": mtime, "gone": False}


def trail_rows(root):
    try:
        lines = (qdir(root) / TRAIL).read_text(encoding="utf-8").splitlines()
    except OSError:
        return []
    rows = [l.split("\t") for l in lines[1:]]
    return [dict(zip(TRAIL_COLS, [*r, ""])) for r in rows if len(r) in (len(TRAIL_COLS) - 1, len(TRAIL_COLS))]


def trail_time(row):
    try:
        return datetime.strptime(row["ts"], TS_FORMAT).replace(tzinfo=timezone.utc).timestamp()
    except (KeyError, ValueError):
        return 0


def goal_of(root, given, kept=""):
    """The goal a write names. Required once goals.md has ids, so work that serves no listed goal says so."""
    found = goals.read(root)
    value = (given or kept).strip()
    value = value.upper() if value.lower() != NO_GOAL else NO_GOAL
    if not found and not given:
        return kept
    if value == NO_GOAL or value and (goals.state(found, value) == "live" or not given):
        return value
    why = f"{value} is {'dropped' if goals.state(found, value) == 'dropped' else 'not a goal'} in {goals.FILE.as_posix()}" if value else "--goal is missing"
    raise Refused(f"{why}: give the goal this serves, or {NO_GOAL}. " + "; ".join(goals.live(found)))


def goal_state(found, t):
    return goals.state(found, t["goal"]) if found and t.get("goal") not in ("", None, NO_GOAL) else ""


def plugin_name():
    try:
        return json.loads((PLUGIN / ".claude-plugin/plugin.json").read_text(encoding="utf-8"))["name"]
    except (OSError, ValueError, KeyError):
        return "phro-project"


def board(root):
    rows, counts, closed = [], {s: 0 for s in STATES}, 0
    found = goals.read(root)
    now = time.time()
    week = now - 7 * 86400
    for path in sorted((qdir(root) / "tickets").glob("*.md")):
        try:
            t = read_ticket(path)
        except (ValueError, OSError) as e:
            print(f"SKIPPED\t{path.as_posix()}\t{e}")
            continue
        counts[t["status"]] += 1
        changed = path.stat().st_mtime
        if t["status"] == "done" and changed >= week:
            closed += 1
        rows.append({"id": t["id"], "title": t["title"], "status": t["status"], "priority": t["priority"],
                     "session": t["session"], "age_s": age_of(root, path), "changed_s": int(now - changed), "returns": t["returns"],
                     "can_wait": bool(t["default"]), "default": t["default"], "goal": t["goal"], "goal_state": goal_state(found, t),
                     "dropped": t["status"] == "ready" and bool(t["decisions"]) and t["decisions"][-1].endswith(DROPPED),
                     "question": t["question"][:300] if t["status"] == "needs-owner" else "",
                     "last_line": last_line(root, t["links"]) if t["status"] in ("doing", "verify") else ""})
    rows.sort(key=lambda r: (r["priority"], -r["age_s"]))
    sessions = {sid: session_info(root, sid) for sid in sorted({r["session"] for r in rows if r["status"] != "done"})}
    for r in rows:
        last = sessions.get(r["session"], {}).get("last_active")
        r["still_working"] = bool(r["status"] == "needs-owner" and last and last > now - r["changed_s"] + ASKING_TURN_TAIL_S)
    open_rows = [r for r in rows if r["status"] != "done"]
    attention = {"gone": sum(1 for r in open_rows if r["status"] != "paused" and sessions[r["session"]]["gone"]),
                 "returned": sum(1 for r in open_rows if r["returns"] >= 3),
                 "stale_ready": sum(1 for r in rows if r["status"] == "ready" and r["changed_s"] > 86400),
                 "stale_paused": sum(1 for r in rows if r["status"] == "paused" and r["changed_s"] > STALE_PAUSED_S),
                 "stale_doing": sum(1 for r in rows if r["status"] in ("doing", "verify") and r["changed_s"] > STALE_DOING_S)}
    recent = [r for r in trail_rows(root) if trail_time(r) >= week]
    attention["ended_goal"] = sum(1 for r in open_rows if r["goal_state"] in ("dropped", "done"))
    attention["no_goal"] = sum(1 for r in open_rows + recent if r["goal"] == NO_GOAL)
    titles = {sid: session_info(root, sid)["title"] for sid in {r["session"] for r in recent[-TRAIL_SHOWN:]}}
    trail = [{k: r[k] for k in ("ts", "phase", "decision", "result", "goal")} | {"who": titles[r["session"]]} for r in recent[-TRAIL_SHOWN:]][::-1]
    data = {"generated": int(now), "counts": counts, "closed_7d": closed, "inbox": f"/{plugin_name()}:inbox",
            "script": Path(__file__).resolve().as_posix(), "root": Path(root).resolve().as_posix(),
            "attention": attention, "sessions": sessions, "tickets": rows, "trail_7d": len(recent), "trail": trail}
    write_atomic(qdir(root) / "board.json", json.dumps(data, ensure_ascii=False, indent=1) + "\n")
    return data


def core_data(root):
    core = Path(root) / "docs/core"
    try:
        manifest = json.loads((core / "core.json").read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return None
    def text_of(name):
        try:
            return (core / name).read_text(encoding="utf-8-sig")
        except OSError:
            return None
    lines_of = lambda text: [l.strip() for l in text.splitlines() if l.strip()]
    goal_file = text_of("goals.md") or ""
    first = goal_file.split("\n## ", 2)[1] if "\n## " in goal_file else ""
    goal, label, quoting = [], "", False
    for l in lines_of(first)[1:]:
        if l.startswith(">"):
            if not quoting:
                goal.append({"label": label, "quotes": []})
            goal[-1]["quotes"].append(l.lstrip("> ").strip())
            quoting = True
        else:
            label, quoting = l, False
    docs = []
    for doc in manifest.get("docs", []):
        name = str(doc.get("file", ""))
        text = text_of(name)
        reviewed = (manifest.get("reviewed") or {}).get(name)
        row = {"file": name, "brief": str(doc.get("brief", "")), "missing": text is None,
               "reviewed_days": int((time.time() - reviewed) // 86400) if reviewed else None}
        if text is not None:
            body = lines_of(text)
            row.update(lines=len(text.splitlines()), heads=[l[3:] for l in body if l.startswith("## ")][:8],
                       first=next((l for l in body if not l.startswith("#")), "")[:200])
        docs.append(row)
    current = [{"id": gid, "title": goals.title(g)} for gid, g in goals.read(root).items() if g["state"] == "live"]
    return {"goals": goal, "current": current, "drift": str(manifest.get("drift") or ""), "docs": docs}


def view(root):
    data = board(root)
    questions = {}
    for t in data["tickets"]:
        if t["status"] == "needs-owner":
            try:
                full = read_ticket(qdir(root) / "tickets" / f"{t['id']}.md")
                questions[t["id"]] = {"question": full["question"], "options": full["options"]}
            except (ValueError, OSError):
                pass
    return {**data, "questions": questions, "core": core_data(root), "project": Path(root).resolve().name}


def code_graph():
    """graph.py as a module, loaded on the first request for the code map, so serving the board never needs it."""
    if "graph" not in sys.modules:
        import importlib.util
        spec = importlib.util.spec_from_file_location("graph", PLUGIN / "scripts/graph.py")
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        sys.modules["graph"] = module
    return sys.modules["graph"]


def cmd_serve(a):
    import secrets
    import threading
    from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
    from urllib.parse import parse_qs, urlsplit
    from urllib.request import urlopen
    root, token, lock = Path(a.root), secrets.token_urlsafe(24), threading.Lock()
    try:
        with urlopen(f"http://127.0.0.1:{a.port}/api/ping", timeout=1) as r:
            if a.port and json.loads(r.read()).get("root") == root.resolve().as_posix():
                print(f"RUNNING\thttp://127.0.0.1:{a.port}/", flush=True)
                return None
    except (OSError, ValueError):
        pass
    page = (PLUGIN / "ui/board.html").read_text(encoding="utf-8").replace("__TOKEN__", token)
    old = qdir(root) / "inbox.html"
    if old.exists():
        old.unlink()
        git(root, "rm", "-q", "--cached", "--ignore-unmatch", "inbox.html", check=False)
        git(root, "commit", "-q", "-m", "board page is served now", "--", "inbox.html", check=False)

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def local(self):
            port = self.server.server_address[1]
            hosts = {f"127.0.0.1:{port}", f"localhost:{port}"}
            origin = self.headers.get("Origin")
            return self.headers.get("Host") in hosts and (origin is None or origin.split("//", 1)[-1] in hosts)

        def send(self, code, body, kind="application/json; charset=utf-8"):
            raw = body if isinstance(body, bytes) else json.dumps(body, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def do_GET(self):
            if not self.local():
                return self.send(403, {"error": "local requests only"})
            if self.path in ("/", "/index.html"):
                return self.send(200, page.encode("utf-8"), "text/html; charset=utf-8")
            if self.path == "/api/ping":
                return self.send(200, {"root": root.resolve().as_posix()})
            if self.path == "/api/view":
                with lock:
                    return self.send(200, view(root))
            url = urlsplit(self.path)
            if url.path in ("/api/graph/map", "/api/graph/around"):
                name = (parse_qs(url.query).get("name") or [""])[0].strip()[:200]
                try:
                    graph = code_graph()
                    if url.path == "/api/graph/map":
                        return self.send(200, graph.map_view(root))
                    return self.send(200, graph.around_view(root, name) if name else {"state": "missing", "candidates": []})
                except Exception as e:
                    return self.send(500, {"state": "error", "error": f"{type(e).__name__}: {e}"[:300]})
            self.send(404, {"error": "not found"})

        def do_POST(self):
            if not self.local() or not secrets.compare_digest(self.headers.get("X-Queue-Token", ""), token):
                return self.send(403, {"error": "this page is out of date: reload it"})
            try:
                body = json.loads(self.rfile.read(min(int(self.headers.get("Content-Length") or 0), 65536)) or b"{}")
                tid, text = str(body.get("id", "")), str(body.get("text", "")).strip()
            except (ValueError, AttributeError):
                return self.send(400, {"error": "bad request"})
            if not re.fullmatch(r"\d{8}-[a-z0-9-]+", tid):
                return self.send(400, {"error": "bad ticket id"})
            act = argparse.Namespace(root=root, id=tid, text=text, priority=None)
            try:
                with lock:
                    if self.path == "/api/decide":
                        if not text:
                            raise Refused("write an answer or pick an option")
                        cmd_decide(act)
                    elif self.path == "/api/drop":
                        cmd_drop(act)
                    else:
                        return self.send(404, {"error": "not found"})
            except (Refused, ValueError) as e:
                return self.send(409, {"error": str(e)})
            self.send(200, {"ok": True})

    try:
        server = ThreadingHTTPServer(("127.0.0.1", a.port), Handler)
    except OSError:
        server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    print(f"SERVING\thttp://127.0.0.1:{server.server_address[1]}/", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    return None


def commit(root, message, paths):
    """Another session may hold the index lock or be replacing board.json, so retry."""
    board(root)
    paths = [p for p in [*paths, "board.json"] if (qdir(root) / p).exists()]
    for _ in range(10):
        add = git(root, "add", "--", *paths, check=False)
        r = add if add.returncode else git(root, "commit", "-q", "-m", message, "--", *paths, check=False)
        if not r.returncode:
            return
        time.sleep(0.5)
    err = [l for l in (r.stderr + r.stdout).splitlines() if not l.startswith("warning:")] or ["unknown"]
    if any("index.lock" in l for l in err):
        raise Refused(f"git index locked: {(qdir(root) / '.git/index.lock').as_posix()}")
    raise Refused(f"git: {err[-1][:200]}")


def ticket_path(root, tid):
    p = qdir(root) / "tickets" / f"{tid}.md"
    if not p.is_file():
        raise Refused(f"no ticket {tid}")
    return p


def save(root, path, t, message, also=()):
    text = render_ticket(t)
    try:
        back = parse_ticket(text, path.stem)
    except ValueError as e:
        raise Refused(f"a field would not read back: {e}")
    if any(back[k] != t[k] for k in back if k != "id"):
        raise Refused("a field would not read back the same: keep titles, options, reasons and answers on one line")
    for rel, body in also:
        (qdir(root) / rel).parent.mkdir(parents=True, exist_ok=True)
        write_atomic(qdir(root) / rel, body)
    write_atomic(path, text)
    commit(root, message, [f"tickets/{path.name}", *(rel for rel, _ in also)])
    return path


def git_out(root, *args):
    return subprocess.run(["git", "-C", str(root), *args], capture_output=True, text=True, encoding="utf-8").stdout.strip()


def cmd_init(a):
    q = qdir(a.root)
    outer = subprocess.run(["git", "-C", str(a.root), "rev-parse", "--git-path", "info/exclude"],
                           capture_output=True, text=True, encoding="utf-8")
    if (q / ".git").is_dir():
        return q, "exists"
    if not outer.returncode:
        exclude = Path(outer.stdout.strip())
        exclude = exclude if exclude.is_absolute() else Path(a.root) / exclude
        exclude.parent.mkdir(parents=True, exist_ok=True)
        old = exclude.read_text(encoding="utf-8") if exclude.exists() else ""
        prefix = git_out(a.root, "rev-parse", "--show-prefix")
        entry = f"/{prefix}{QUEUE}/"
        if entry not in old.split():
            exclude.write_text(old + ("" if old.endswith("\n") or not old else "\n") + entry + "\n", encoding="utf-8")
    (q / "tickets").mkdir(parents=True, exist_ok=True)
    git(a.root, "init", "-q")
    git(a.root, "config", "core.autocrlf", "false")
    commit(a.root, "init queue", [])
    return q, None


def cmd_ask(a):
    if a.ticket:
        path = ticket_path(a.root, a.ticket)
        t = read_ticket(path)
        if t["decisions"] and t["question"] == a.question:
            raise Refused(f"already decided: {path.as_posix()}")
        if a.title:
            t["title"] = a.title
        t.update(question=one_block(a.question), options=a.option, priority=a.priority, priority_reason=a.reason,
                 session=norm_session(a.session), default=a.default or "", goal=goal_of(a.root, a.goal, t["goal"]))
        t["links"] = t["links"] + [l for l in links_of(a) if l not in t["links"]]
        set_status(t, "needs-owner")
    else:
        if not a.title:
            raise Refused("--title is needed for a new ticket")
        tickets = qdir(a.root) / "tickets"
        path = tickets / f"{slug(a.title, time.strftime('%Y%m%d'), tickets)}.md"
        t = {"title": a.title, "status": "needs-owner", "waiting_on": "owner", "priority": a.priority,
             "priority_reason": a.reason, "session": norm_session(a.session), "links": links_of(a), "returns": 0,
             "default": a.default or "", "goal": goal_of(a.root, a.goal), "question": one_block(a.question), "options": a.option, "decisions": []}
    return save(a.root, path, t, f"ask {path.stem}"), None


def one_block(text):
    return "\n".join(l for l in text.splitlines() if l.strip()).strip()


def links_of(a):
    return [l.replace("\\", "/") for l in (a.link or [])]


def cmd_decide(a):
    path = ticket_path(a.root, a.id)
    t = read_ticket(path)
    t["decisions"].append(f"{time.strftime('%Y%m%d')} {a.text}")
    if a.priority:
        t["priority"] = a.priority
    t["status"], t["waiting_on"] = ("done" if a.text.strip().startswith(SELF) else "ready"), "agent"
    return save(a.root, path, t, f"decide {path.stem}"), None


def cmd_move(a):
    path = ticket_path(a.root, a.id)
    t = read_ticket(path)
    if a.priority:
        t["priority"] = a.priority
    if a.session:
        t["session"] = norm_session(a.session)
    if a.goal:
        t["goal"] = goal_of(a.root, a.goal)
    if a.status != t["status"]:
        set_status(t, a.status)
    return save(a.root, path, t, f"move {path.stem} {t['status']}"), None


def cmd_done(a):
    path = ticket_path(a.root, a.id)
    t = read_ticket(path)
    set_status(t, "done")
    return save(a.root, path, t, f"done {path.stem}"), None


def cmd_drop(a):
    path = ticket_path(a.root, a.id)
    t = read_ticket(path)
    t["decisions"].append(f"{time.strftime('%Y%m%d')} {DROPPED}")
    set_status(t, "ready")
    return save(a.root, path, t, f"drop {path.stem}"), None


def cell(name, value, limit=CELL_MAX):
    v = re.sub(r"[\t\r\n]+", " ", str(value)).strip()
    if not v:
        raise Refused(f"--{name} is empty: say it in a few words")
    if len(v) > limit:
        raise Refused(f"--{name} is {len(v)} characters, over {limit}: put the detail in a file and point at it with --evidence")
    return "'" + v if v[0] in "=+-@" else v


def cmd_log(a):
    sid = norm_session(a.session)
    path = qdir(a.root) / TRAIL
    rows = trail_rows(a.root)
    decision = cell("decision", a.decision)
    if a.supersedes:
        hits = [r for r in rows if r["ts"] == a.supersedes.strip()]
        if len(hits) != 1:
            raise Refused(f"{len(hits)} trail rows at {a.supersedes!r}: copy the ts of the row being corrected from {path.as_posix()}")
        decision = cell("decision", f"supersedes {hits[0]['ts']}: {decision}", CELL_MAX + 40)
    now = datetime.now(timezone.utc).replace(microsecond=0)
    last = max((trail_time(r) for r in rows), default=0)
    if now.timestamp() <= last:
        now = datetime.fromtimestamp(last, timezone.utc) + timedelta(seconds=1)
    ts = now.strftime(TS_FORMAT)
    row = [ts, sid, cell("phase", a.phase, PHASE_MAX), decision, cell("why", a.why), cell("evidence", a.evidence), cell("result", a.result),
           goal_of(a.root, a.goal)]
    title = "\t".join(TRAIL_COLS) + "\n"
    head = "" if path.exists() and path.stat().st_size else title
    old = "\t".join(TRAIL_COLS[:-1]) + "\n"
    if not head:
        text = path.read_text(encoding="utf-8")
        if text.startswith(old):
            write_atomic(path, title + text[len(old):])
    with path.open("a", encoding="utf-8", newline="\n") as f:
        f.write(head + "\t".join(row) + "\n")
    commit(a.root, f"log {row[2]}", [TRAIL])
    return path, ts


def note_sections(text):
    found = {}
    for part in re.split(r"(?m)^(?=## )", text.replace("\r\n", "\n")):
        if part.startswith("## "):
            head, _, body = part[3:].partition("\n")
            found[head.strip()] = body.strip()
    return found


def cmd_pause(a):
    note = Path(a.note)
    try:
        text = note.read_text(encoding="utf-8-sig").replace("\r\n", "\n")
    except OSError:
        raise Refused(f"cannot read {note.as_posix()}: write the note first, with " + ", ".join(f"## {h}" for h in NOTE_HEADS))
    found = note_sections(text)
    missing = [f"## {h}" for h in NOTE_HEADS if not found.get(h)]
    if missing:
        raise Refused(f"the note {note.as_posix()} has no text under {', '.join(missing)}: add it, then pause again")
    sid = norm_session(a.session)
    if a.ticket:
        path = ticket_path(a.root, a.ticket)
        t = read_ticket(path)
        if t["status"] == "done":
            raise Refused(f"ticket {a.ticket} is done: pause new work with --title")
        t["goal"] = goal_of(a.root, a.goal, t["goal"])
    else:
        if not a.title:
            raise Refused("--title or --ticket is needed")
        tickets = qdir(a.root) / "tickets"
        path = tickets / f"{slug(a.title, time.strftime('%Y%m%d'), tickets)}.md"
        goal = re.sub(r"^(?:[-*+]|\d+[.)])\s+", "", next(l.strip() for l in found["Goal"].splitlines() if l.strip()))
        t = {"title": a.title, "status": "paused", "waiting_on": "agent", "priority": a.priority or 2,
             "priority_reason": "paused by its session", "session": sid, "links": [], "returns": 0, "default": "", "goal": goal_of(a.root, a.goal),
             "question": clean(goal)[:LINE_MAX * 2], "options": [], "decisions": []}
    rel = f"notes/{path.stem}.md"
    link = f"{QUEUE}/{rel}"
    t["links"] = t["links"] + ([link] if link not in t["links"] else [])
    t["session"] = sid
    if a.priority:
        t["priority"] = a.priority
    if t["status"] != "paused":
        set_status(t, "paused")
    return save(a.root, path, t, f"pause {path.stem}", also=[(rel, text.rstrip("\n") + "\n")]), None


def idle_goals(root):
    """Live goals that no logged work has served for IDLE_DAYS: (id, title, days since the last, or None when there was none)."""
    last = {}
    for row in trail_rows(root):
        last[row["goal"]] = max(last.get(row["goal"], 0), trail_time(row))
    for path in (qdir(root) / "tickets").glob("*.md"):
        try:
            goal = read_ticket(path)["goal"]
        except (ValueError, OSError):
            continue
        last[goal] = max(last.get(goal, 0), path.stat().st_mtime)
    for gid, goal in goals.read(root).items():
        days = int((time.time() - last[gid]) / 86400) if last.get(gid) else None
        if goal["state"] == "live" and (days is None or days >= IDLE_DAYS):
            yield gid, goals.title(goal), days


def cmd_board(a):
    data = board(a.root)
    for t in data["tickets"]:
        if t["status"] == "needs-owner":
            print(f"WAITING\t{t['id']}\t{t['priority']}\t{clean(t['title'])[:80]}")
        if t["status"] != "done" and t["goal_state"] in ("dropped", "done"):
            print(f"ENDED-GOAL\t{t['id']}\t{t['goal']} {t['goal_state']}\t{clean(t['title'])[:80]}")
    for gid, title, days in idle_goals(a.root):
        print(f"IDLE-GOAL\t{gid}\t{'no logged work' if days is None else f'{days} days'}\t{title}")
    counts = ", ".join(f"{n} {s}" for s, n in data["counts"].items() if n)
    return qdir(a.root) / "board.json", f"{len(data['tickets'])} tickets" + (f": {counts}" if counts else "")


def cmd_deliver(a):
    path = ticket_path(a.root, a.id)
    t = read_ticket(path)
    if not UUID.fullmatch(t["session"]):
        raise Refused(f"the ticket's session {clean(t['session'])[:40]!r} is not a session id: run queue.py sessions first")
    if t["status"] == "needs-owner":
        raise Refused("not decided yet: run decide first")
    print(f"SEND\tlocal_{t['session']}\tticket {t['id']} decided, read the ticket file {path.resolve().as_posix()}")
    return None


def cmd_sessions(a):
    names = [p.stem.lower() for p in transcripts(a.root).glob("*.jsonl")]
    changed = []
    for path in sorted((qdir(a.root) / "tickets").glob("*.md")):
        try:
            t = read_ticket(path)
        except (ValueError, OSError):
            continue
        v = t["session"].strip().lower()
        v = v[len("local_"):] if v.startswith("local_") else v
        if not UUID.fullmatch(v):
            hits = [n for n in names if n.startswith(v)] if re.fullmatch(r"[0-9a-f][0-9a-f-]{3,}", v) else []
            if len(hits) != 1:
                print(f"LEFT\t{t['id']}\t{clean(t['session'])[:40]}\t{len(hits)} matching transcripts")
                continue
            v = hits[0]
        if v != t["session"]:
            t["session"] = v
            write_atomic(path, render_ticket(t))
            changed.append(f"tickets/{path.name}")
    if changed:
        commit(a.root, f"sessions {len(changed)}", changed)
    else:
        board(a.root)
    return qdir(a.root) / "board.json", f"{len(changed)} fixed"


RULE = ("Owner decisions go through the queue; Q below is `{queue}`. When you need one, run `Q ask {root} --session {sid}` "
        "(--help lists its options) and also ask in chat in one line naming the ticket id. Give --default \"<what you will do without an answer>\" "
        "whenever going on is reasonable, and go on with it; without a default the ticket blocks the work that hangs on it: go on with the rest, and stop only when nothing else is left. "
        "Record whichever answer comes first with `Q decide {root} <id> --text <answer>`, and close a ticket you went past with `Q done {root} <id>`. "
        "An answer that names no ticket id while this session owns no waiting ticket: ask the owner for the id in one line. "
        "In a run nobody watches, or work that will span sessions, record each fork, revert, finished unit and stop with `Q log` (see its --help). "
        "Leave unfinished work for a later session only when the owner says so or this session must end, with `Q pause` (see its --help).")


GOAL_RULE = " With `ask`, `log` and `pause` give --goal <id of the goal it serves>, or --goal none when it serves no listed goal."
FORKED = ("This session is a fork and its own id is {sid}. An id in earlier queue instructions is the session it came from: tickets asked "
          "before the fork stay with that session, and every command here takes this session's id.")


def find_root(start):
    return project_root.find(start, lambda p: (qdir(p) / "board.json").is_file(), cross_repositories=True)


def hook_lines(event):
    sid = str(event.get("session_id") or "").lower()
    root = find_root(os.environ.get("CLAUDE_PROJECT_DIR") or event.get("cwd") or ".")
    if not root or not UUID.fullmatch(sid):
        return []
    data = json.loads((qdir(root) / "board.json").read_text(encoding="utf-8"))
    rows = [t for t in data.get("tickets", []) if isinstance(t, dict) and "id" in t]
    queue, r = f'python -I -X utf8 "{Path(__file__).resolve().as_posix()}"', f'"{root.as_posix()}"'
    out, name = [], event.get("hook_event_name")
    found = goals.read(root)
    if name == "SessionStart":
        rule = RULE.format(queue=queue, root=r, sid=sid) + (GOAL_RULE if found else "")
        if once.needed(sid, "queue", rule, event.get("source")):
            out.append(rule)
        if event.get("source") == "fork":
            out.append(FORKED.format(sid=sid))
        mine = [t for t in rows if t.get("session") == sid and t.get("status") in ("needs-owner", "doing", "verify", "blocked", "paused")]
        if mine:
            out.append("Your open tickets: " + ", ".join(f"{t['id']} ({t.get('status')})" for t in mine[:8])
                       + ". Close any you already went past, as the rule says.")
        paused = [t for t in rows if t.get("status") == "paused" and t.get("session") != sid]
        if paused and event.get("source") in ("startup", "clear", None):
            for t in paused[:PICKUP_SHOWN]:
                out.append(f'Paused work: {t["id"]} "{clean(t.get("title"))[:80]}", note {(qdir(root) / "notes" / (t["id"] + ".md")).as_posix()}.')
            out.append(f"Pick paused work up only when the owner asks for it: run {queue} move {r} <id> doing --session {sid}, read its note, "
                       "check what the note calls verified on the real files, and go on from its next step without redoing the rest.")
    for t in rows:
        if t.get("session") == sid and t.get("status") == "ready":
            path = (qdir(root) / "tickets" / f"{t['id']}.md").as_posix()
            if t.get("dropped"):
                out.append(f"Ticket {t['id']} was dropped by the owner: stop waiting on it and do not do its work. Close it with {queue} done {r} {t['id']}.")
            else:
                out.append(f"Ticket {t['id']} was decided for you: read {path}, then run {queue} move {r} {t['id']} doing.")
    ended = [t for t in rows if t.get("session") == sid and t.get("status") != "done" and goal_state(found, t) in ("dropped", "done")]
    if ended:
        said = ("Your open tickets serve goals that ended: " + ", ".join(f"{t['id']} ({t['goal']} {goal_state(found, t)})" for t in ended[:8])
                + f". Stop work that serves only them and ask the owner whether to close each ({queue} done {r} <id>) "
                f"or move it to another goal ({queue} move {r} <id> <status> --goal G<n>).")
        if once.needed(sid, "ended", said, "resume" if name == "UserPromptSubmit" else event.get("source")):
            out.append(said)
    if name == "UserPromptSubmit":
        by_id = {t["id"]: t for t in rows}
        for tid in dict.fromkeys(TICKET_ID.findall(str(event.get("prompt") or ""))):
            t = by_id.get(tid)
            if not t or t.get("session") == sid or t.get("status") == "done":
                continue
            owner = clean(t.get("session"))[:40]
            title = clean((data.get("sessions") or {}).get(owner, {}).get("title") or owner[:8])[:80]
            out.append(f'Ticket {tid} belongs to session {owner} ("{title}"), not this one. Record the owner\'s answer with '
                       f'{queue} decide {r} {tid} --text "<answer>", then deliver: {queue} deliver {r} {tid}. Do not do that ticket\'s work here.')
    return out[:HOOK_LINES]


def hook():
    """A hook must never break a session: every failure ends silently with exit 0."""
    try:
        lines = hook_lines(json.loads(sys.stdin.buffer.read().decode("utf-8") or "{}"))
    except Exception:
        return 0
    if lines:
        sys.stdout.buffer.write(("\n".join(lines) + "\n").encode("utf-8"))
    return 0


GOAL_HELP = "id of the goal in docs/core/goals.md it serves, such as G12, or none; required once that file has ids"


def main(argv=None):
    if (argv if argv is not None else sys.argv[1:])[:1] == ["hook"]:
        return hook()
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = p.add_subparsers(dest="cmd", required=True)
    prio = dict(type=int, choices=(1, 2, 3))
    s = sub.add_parser("init"); s.add_argument("root"); s.set_defaults(fn=cmd_init)
    s = sub.add_parser("ask"); s.add_argument("root"); s.set_defaults(fn=cmd_ask)
    s.add_argument("--title"); s.add_argument("--question", required=True); s.add_argument("--option", action="append", required=True)
    s.add_argument("--priority", required=True, **prio); s.add_argument("--reason", required=True)
    s.add_argument("--session", required=True, help="this session's id, a UUID or local_<UUID>")
    s.add_argument("--default", help="what the session does without an answer; makes the ticket can-wait")
    s.add_argument("--link", action="append"); s.add_argument("--ticket"); s.add_argument("--goal", help=GOAL_HELP)
    s = sub.add_parser("decide"); s.add_argument("root"); s.add_argument("id"); s.set_defaults(fn=cmd_decide)
    s.add_argument("--text", required=True, help='the answer; "self: ..." when the asking session went past it (closes the ticket)')
    s.add_argument("--priority", **prio)
    s = sub.add_parser("move"); s.add_argument("root"); s.add_argument("id"); s.add_argument("status", choices=STATES)
    s.add_argument("--priority", **prio); s.add_argument("--session", help="reassign to this session"); s.set_defaults(fn=cmd_move)
    s.add_argument("--goal", help="the goal it now serves, or none")
    s = sub.add_parser("done"); s.add_argument("root"); s.add_argument("id"); s.set_defaults(fn=cmd_done)
    s = sub.add_parser("drop", help="the owner removes a waiting question; closes it with a record line")
    s.add_argument("root"); s.add_argument("id"); s.set_defaults(fn=cmd_drop)
    s = sub.add_parser("log", help="one row of the decision trail, append-only: each fork, revert, finished unit and stop of a run "
                                   "nobody watches; correct a wrong row with a new one and --supersedes")
    s.add_argument("root"); s.set_defaults(fn=cmd_log)
    s.add_argument("--session", required=True); s.add_argument("--phase", required=True); s.add_argument("--decision", required=True)
    s.add_argument("--why", required=True); s.add_argument("--evidence", required=True, help="a path, commit, URL or command, not prose")
    s.add_argument("--result", required=True); s.add_argument("--supersedes", help="the ts of the row this one corrects")
    s.add_argument("--goal", help=GOAL_HELP)
    s = sub.add_parser("pause", help="leave unfinished work, with a resume note, for a later session; --ticket for a ticket you hold")
    s.add_argument("root"); s.set_defaults(fn=cmd_pause)
    s.add_argument("--session", required=True); s.add_argument("--note", required=True, help="a Markdown file with ## Goal, ## Verified, ## Next, ## Files")
    s.add_argument("--title"); s.add_argument("--ticket"); s.add_argument("--priority", **prio); s.add_argument("--goal", help=GOAL_HELP)
    s = sub.add_parser("board"); s.add_argument("root"); s.set_defaults(fn=cmd_board)
    s = sub.add_parser("deliver"); s.add_argument("root"); s.add_argument("id"); s.set_defaults(fn=cmd_deliver)
    s = sub.add_parser("sessions"); s.add_argument("root"); s.set_defaults(fn=cmd_sessions)
    s = sub.add_parser("serve", help="the board page on 127.0.0.1, read live from queue/ and docs/core")
    s.add_argument("root"); s.add_argument("--port", type=int, default=8765); s.set_defaults(fn=cmd_serve)
    a = p.parse_args(argv)
    a.root = Path(a.root).resolve()
    if a.cmd != "init" and not (qdir(a.root) / ".git").is_dir():
        print(f"REFUSED\tno queue at {qdir(a.root).as_posix()}: run queue.py init first")
        return 1
    try:
        done = a.fn(a)
    except (Refused, ValueError) as e:
        print(f"REFUSED\t{e}")
        return 1
    if done is None:
        return 0
    path, note = done
    print("\t".join(["OK", a.cmd, Path(path).as_posix()] + ([note] if note else [])))
    return 0


if __name__ == "__main__":
    sys.exit(main())

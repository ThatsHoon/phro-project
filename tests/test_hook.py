"""hook.py: one process runs several modules' hooks of an event and prints what the separate processes printed.
hooks.json: no single command prints more than Claude Code puts into a session."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
START = ["compass", "lean", "queue", "graph", "read"]
FORK = ["compass", "queue"]
OUTPUT_CHARS = 10_000
PROMPT = ["lean", "compass", "queue"]


def python(script, *args, event, env, flags=("-I", "-X", "utf8")):
    return subprocess.run([sys.executable, *flags, str(HERE / "scripts" / script), *args], input=json.dumps(event).encode("utf-8"),
                          capture_output=True, env=env)


def world():
    base = Path(tempfile.mkdtemp())
    project = base / "project"
    (project / "docs/core").mkdir(parents=True)
    (project / "docs/core/README.md").write_text("# Core\n\n## Final goal\n\nShip it.\n", encoding="utf-8")
    (project / "docs/core/core.json").write_text("{}", encoding="utf-8")
    (project / ".git").mkdir()
    (project / "a.py").write_text("a = 1", encoding="utf-8")
    env = {**os.environ, "CLAUDE_CONFIG_DIR": str(base / "config"), "PHRO_GRAPH_DIR": str(base / "graph"),
           "PHRO_GRAPH_CHILD": "", "CLAUDE_PROJECT_DIR": str(project)}
    done = python("queue.py", "init", str(project), event={}, env=env)
    assert done.returncode == 0, done.stderr.decode("utf-8", "replace")
    return base, project, env


def both(event, modules):
    base, project, env = world()
    event = {**event, "cwd": str(project)}
    twin = base / "twin"
    shutil.copytree(base / "config", twin) if (base / "config").exists() else twin.mkdir()
    apart = b"".join(python(f"{name}.py", "hook", event=event, env=env).stdout for name in modules)
    together = python("hook.py", *modules, event=event, env={**env, "CLAUDE_CONFIG_DIR": str(twin)})
    return apart, together


def test_a_session_start_prints_what_the_five_processes_printed():
    apart, together = both({"hook_event_name": "SessionStart", "source": "startup", "session_id": "11111111-1111-4111-8111-111111111111"}, START)
    assert together.returncode == 0 and together.stderr == b"", together.stderr
    for part in (b"Ship it.", b"PHRO-LEAN ON", b"queue.py", b"document graph"):
        assert part in apart, part
    assert together.stdout == apart, (len(together.stdout), len(apart))


def test_a_prompt_prints_what_the_three_processes_printed():
    for prompt in ("hello", "phro-lean off"):
        apart, together = both({"hook_event_name": "UserPromptSubmit", "prompt": prompt, "session_id": "22222222-2222-4222-8222-222222222222"}, PROMPT)
        assert together.returncode == 0 and together.stdout == apart, (prompt, together.stdout[:200], apart[:200])
    assert apart, "switching lean off answers the prompt"


def test_one_module_failing_does_not_stop_the_rest():
    base, project, env = world()
    event = {"hook_event_name": "SessionStart", "source": "startup", "session_id": "33333333-3333-4333-8333-333333333333", "cwd": str(project)}
    out = python("hook.py", "no_such_module", "lean", event=event, env=env)
    assert out.returncode == 0 and b"PHRO-LEAN ON" in out.stdout, out.stderr


def commands(event, source=None):
    groups = json.loads((HERE / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"][event]
    return [h for g in groups if source is None or source in g["matcher"].split("|") for h in g["hooks"]]


def test_the_plugin_runs_every_module_once_per_event():
    run = 'python -I -X utf8 "${CLAUDE_PLUGIN_ROOT}/scripts/hook.py" '
    for event, source, modules, timeout in (("SessionStart", "startup", START, 30), ("SessionStart", "fork", FORK, 30), ("UserPromptSubmit", None, PROMPT, 15)):
        found = commands(event, source)
        assert all(h["command"].startswith(run) and h["timeout"] == timeout for h in found), found
        assert [name for h in found for name in h["command"][len(run):].split()] == modules, (event, source, found)


def fill(project, env, sid):
    """Every part of the start text at its limit: a long index, open and closed goals with full notes, old reviews, decided and paused tickets."""
    core = project / "docs/core"
    (core / "structure.md").write_text("# Structure\n", encoding="utf-8")
    (core / "README.md").write_text("# Core\n\n- Draft first. (session: skipped twice; drop when: a hook checks it)\n" + "- a line of the index\n" * 200, encoding="utf-8")
    (core / "core.json").write_text(json.dumps({"reviewed": {"goals.md": 1}, "drift": "d" * 200, "goal_next": 90}), encoding="utf-8")
    lines = ["# Goals", "", "## Final goal", "", "Ship it.", "", "## Goals", ""] + [f"- [G{n}] {'g' * 58}: detail" for n in range(1, 31)]
    for first, notes in ((31, ["> no", "reopen: " + "r" * 130]), (46, ["tried: " + "t" * 130, "reopen: " + "r" * 130]), (61, ["unconfirmed: " + "u" * 130, "reopen: " + "r" * 130])):
        for n in range(first, first + 15):
            lines += [f"- [G{n} x] {'x' * 58}: detail", *(f"  {note}" for note in notes)]
    (core / "goals.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    board = next(project.rglob("board.json"))
    rows = [{"id": f"T-{n:04d}", "title": "p" * 80, "status": "paused", "session": "other"} for n in range(5)]
    rows += [{"id": f"T-{n:04d}", "title": "r" * 80, "status": "ready", "session": sid, "goal": "G31"} for n in range(10, 30)]
    board.write_text(json.dumps({**json.loads(board.read_text(encoding="utf-8")), "tickets": rows}), encoding="utf-8")


def test_no_command_prints_more_than_a_session_is_given():
    base, project, env = world()
    (project / "sub").mkdir()
    said = {}
    for number, (event, source) in enumerate([("SessionStart", s) for s in ("startup", "resume", "clear", "compact", "fork")] + [("UserPromptSubmit", None)]):
        sid = f"55555555-5555-4555-8555-{number:012d}"
        given = {"hook_event_name": event, "source": source, "session_id": sid, "cwd": str(project), "prompt": "go"}
        if event == "UserPromptSubmit":
            (project / "docs/core/goals.md").write_text("# Goals\n\n## Final goal\n\nShip it.\n\n## Goals\n\n- [G1] one\n", encoding="utf-8")
            python("hook.py", "compass", event={**given, "hook_event_name": "SessionStart", "source": "startup"}, env=env)
        fill(project, env, sid)
        for h in commands(event, source):
            modules = h["command"].rsplit('" ', 1)[1]
            opened_in = {"CLAUDE_PROJECT_DIR": str(project / "sub")} if modules == "compass" else {}
            said[event, source, modules] = python("hook.py", *modules.split(), event=given, env={**env, **opened_in}).stdout.decode("utf-8")
    sizes = {key: len(text) for key, text in said.items()}
    assert max(sizes.values()) <= OUTPUT_CHARS, sizes
    whole = "".join(text for (_, source, _), text in said.items() if source == "compact")
    for part in ("This index is over its limit", "- G38 ", "- G53 ", "- G68 ", "is left out here for", "Last drift report", "A compaction just finished",
                 "PHRO-LEAN ON", "was decided for you", "document graph", "opened in another folder"):
        assert part in whole, part
    assert "G2" in said["UserPromptSubmit", None, " ".join(PROMPT)], "the prompt hook told the changed goals"


def test_every_way_a_session_starts_runs_one_group():
    groups = json.loads((HERE / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]["SessionStart"]
    for source in ("startup", "resume", "clear", "compact", "fork"):
        assert sum(source in g["matcher"].split("|") for g in groups) == 1, source


def test_a_fork_gets_the_index_and_its_own_id_and_not_what_it_inherited():
    base, project, env = world()
    sid = "44444444-4444-4444-8444-444444444444"
    event = {"hook_event_name": "SessionStart", "source": "fork", "session_id": sid, "cwd": str(project)}
    out = python("hook.py", *FORK, event=event, env=env).stdout
    assert b"Ship it." in out and f"--session {sid}".encode() in out and b"This session is a fork" in out, out
    assert b"PHRO-LEAN ON" not in out and b"document graph" not in out, "the parent's conversation already holds these"

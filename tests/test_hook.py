"""hook.py: one process runs every module's hook of an event and prints what the separate processes printed."""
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


def test_the_plugin_starts_one_process_for_a_session_and_one_for_a_prompt():
    hooks = json.loads((HERE / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]
    run = 'python -I -X utf8 "${CLAUDE_PLUGIN_ROOT}/scripts/hook.py" '
    for event, matcher, modules, timeout in (("SessionStart", "startup|resume|clear|compact", START, 30), ("SessionStart", "fork", FORK, 30),
                                             ("UserPromptSubmit", None, PROMPT, 15)):
        groups = [g for g in hooks[event] if g.get("matcher") == matcher]
        assert [g["hooks"] for g in groups] == [[{"type": "command", "command": run + " ".join(modules), "timeout": timeout}]], (event, matcher, groups)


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

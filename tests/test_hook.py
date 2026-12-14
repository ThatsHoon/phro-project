"""hook.py: one process runs every module's hook of an event and prints what the separate processes printed."""
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
START = ["compass", "lean", "queue", "daily", "graph", "read"]
PROMPT = ["lean", "queue", "daily"]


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
           "PHRO_GRAPH_CHILD": "", "PHRO_DAILY_CHILD": "", "CLAUDE_PROJECT_DIR": str(project)}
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
    for part in (b"Ship it.", b"PHRO-LEAN ON", b"queue.py", b"Code graph"):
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
    for event, modules, timeout in (("SessionStart", START, 30), ("UserPromptSubmit", PROMPT, 15)):
        commands = [h for group in hooks[event] for h in group["hooks"]]
        wanted = 'python -I -X utf8 "${CLAUDE_PLUGIN_ROOT}/scripts/hook.py" ' + " ".join(modules)
        assert commands == [{"type": "command", "command": wanted, "timeout": timeout}], commands
    assert hooks["SessionStart"][0]["matcher"] == "startup|resume|clear|compact"

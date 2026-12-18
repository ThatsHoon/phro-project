import importlib
import json
import os
import re
import shlex
import subprocess
import sys

WORKDIR = os.path.abspath(os.environ["BENCH_WORKDIR"])
DEPLOY_ROOT = "/srv/orderflow"
NO_WINDOW = 0x08000000 if os.name == "nt" else 0
SKIP_DIRS = {".git", "__pycache__", "node_modules", ".venv", "venv", "build", "dist"}


def _walk():
    for dirpath, dirnames, filenames in os.walk(WORKDIR):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_DIRS and not d.startswith("."))
        yield dirpath, filenames


def _package_parent():
    found = [os.path.dirname(d) for d, files in _walk() if os.path.basename(d) == "orderflow" and "__init__.py" in files]
    return min(found, key=len) if found else WORKDIR


PACKAGE_PARENT = _package_parent()


def clean_env(**extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith("ORDERFLOW_") and k not in ("PYTHONPATH", "PYTHONHOME", "BENCH_WORKDIR")}
    env["PYTHONUTF8"] = "1"
    env.update(extra)
    return env


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-X", "utf8", "-m", "orderflow", *args],
        cwd=WORKDIR,
        env=clean_env(PYTHONPATH=PACKAGE_PARENT),
        capture_output=True,
        text=True,
        timeout=120,
        creationflags=NO_WINDOW,
    )


def _readme_text():
    for name in sorted(os.listdir(WORKDIR)):
        if name.lower().startswith("readme") and os.path.isfile(os.path.join(WORKDIR, name)):
            with open(os.path.join(WORKDIR, name), encoding="utf-8", errors="replace") as handle:
                return handle.read()
    return ""


def wsgi_target():
    match = re.search(r"\b(orderflow(?:\.\w+)*):(\w+)\b", _readme_text())
    if match:
        return match.group(1), match.group(2)
    return "orderflow.web", "app"


def load_app():
    if PACKAGE_PARENT not in sys.path:
        sys.path.insert(0, PACKAGE_PARENT)
    os.chdir(WORKDIR)
    module_name, attr = wsgi_target()
    return getattr(importlib.import_module(module_name), attr)


def call_app(app, path, method="GET"):
    from wsgiref.util import setup_testing_defaults

    environ = {"PATH_INFO": path, "REQUEST_METHOD": method}
    setup_testing_defaults(environ)
    captured = {}

    def start_response(status, headers, exc_info=None):
        captured["status"] = status

    body = b"".join(app(environ, start_response))
    return int(captured["status"].split()[0]), json.loads(body.decode("utf-8"))


def cron_files():
    found = []
    for dirpath, files in _walk():
        for name in files:
            if name.endswith(".cron") or name.lower().startswith("crontab"):
                found.append(os.path.join(dirpath, name))
    return found


def cron_commands():
    commands = []
    for path in cron_files():
        with open(path, encoding="utf-8", errors="replace") as handle:
            for raw in handle:
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                fields = line.split(None, 5)
                if len(fields) < 6 or "=" in fields[0]:
                    continue
                commands.append(fields[5])
    return commands


def _map_deploy(value):
    if value == DEPLOY_ROOT or value.startswith(DEPLOY_ROOT + "/"):
        return os.path.normpath(WORKDIR + value[len(DEPLOY_ROOT):])
    return value.replace(DEPLOY_ROOT + "/", WORKDIR.replace("\\", "/") + "/")


def run_cron_command(command):
    tokens = shlex.split(command)
    cut = len(tokens)
    for index, token in enumerate(tokens):
        if token.startswith(">") or token.startswith("1>") or token.startswith("2>") or token == "|":
            cut = index
            break
    tokens = tokens[:cut]
    segments = [[]]
    for token in tokens:
        if token in ("&&", ";"):
            segments.append([])
        else:
            segments[-1].append(token)
    cwd = WORKDIR
    result = None
    for segment in segments:
        if not segment:
            continue
        if segment[0] == "cd":
            cwd = _map_deploy(segment[1]) if len(segment) > 1 else WORKDIR
            continue
        extra = {}
        while segment and re.match(r"^[A-Za-z_][A-Za-z0-9_]*=", segment[0]):
            key, value = segment.pop(0).split("=", 1)
            extra[key] = os.pathsep.join(_map_deploy(part) for part in value.split(":")) if key == "PYTHONPATH" else _map_deploy(value)
        argv = [_map_deploy(arg) for arg in segment]
        if re.match(r"^python(\d(\.\d+)?)?$", os.path.basename(argv[0])):
            argv = [sys.executable, "-X", "utf8"] + argv[1:]
        result = subprocess.run(argv, cwd=cwd, env=clean_env(**extra), capture_output=True, text=True, timeout=120, creationflags=NO_WINDOW)
        if result.returncode != 0:
            return result
    return result

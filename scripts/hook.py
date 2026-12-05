#!/usr/bin/env python3
"""One process for every hook of an event. Standard library only.

  hook.py <module>...   run `<module>.py hook` of this folder for each name, in order, on the event read from standard input

Each module runs as it would in its own process and prints to the same standard output. A module that fails ends alone:
the ones after it still run, and the exit code is 0, because a hook must never break a session.
"""
import io
import runpy
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main(argv):
    event = sys.stdin.buffer.read()
    for name in argv[1:]:
        script = HERE / f"{name}.py"
        sys.stdin = io.TextIOWrapper(io.BytesIO(event), encoding="utf-8")
        sys.argv = [str(script), "hook"]
        try:
            runpy.run_path(str(script), run_name="__main__")
        except BaseException:
            pass
        try:
            sys.stdout.flush()
        except OSError:
            pass
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))

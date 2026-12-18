import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "orderflow", *args],
        cwd=ROOT,
        capture_output=True,
        text=True,
        timeout=60,
    )

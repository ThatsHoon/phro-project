#!/usr/bin/env bash
set -e
python -I -X utf8 -c 'import runpy, sys; from pathlib import Path; f = Path(sys.argv[1]).resolve().parents[1] / "fixture.py"; sys.argv = [str(f), sys.argv[2]]; runpy.run_path(str(f), run_name="__main__")' "$0" empty

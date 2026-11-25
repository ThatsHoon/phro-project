"""Hangul templates: a .hwt is an HWP 5 compound file or an HWPX package, a .hwtx an HWPX package; the hwp module
reads either by its head. A .hwt of text passes through the gate.

Run: python -I -X utf8 tests/test_reader_hwt.py
"""
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import reader  # noqa: E402
from reader import gate, markdown  # noqa: E402
from reader.model import Context  # noqa: E402
from reader_fix import hwp_para, make_hwp  # noqa: E402
import test_reader_hwpx as hwpx_test  # noqa: E402


def tmp():
    return Path(tempfile.mkdtemp())


def md(path):
    ctx = Context()
    doc = reader.parse(path, ctx)
    return markdown.render(doc, path.parent / "assets", False, ctx.skipped)


def as_name(path, name):
    target = tmp() / name
    target.write_bytes(path.read_bytes())
    return target


def test_registered():
    for ext in ("hwt", "hwtx"):
        assert reader.FORMATS[ext] == "hwp" and ext in reader.BUILT, ext
        assert gate.SAVE_AS[ext] == "hwpx or pdf", ext


def test_hwp_template():
    assert md(make_hwp(tmp() / "a.hwt", [hwp_para("서식 본문")])) == "서식 본문\n"


def test_hwpx_template():
    src = hwpx_test.hwpx_doc(hwpx_test.P("개방형 서식"))
    for name in ("a.hwt", "a.hwtx"):
        assert md(as_name(src, name)) == "개방형 서식\n", name


def test_text_hwt_passes_through():
    p = tmp() / "notes.hwt"
    p.write_bytes("메모 서식\n".encode("utf-8"))
    assert gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(p)}}) is None


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

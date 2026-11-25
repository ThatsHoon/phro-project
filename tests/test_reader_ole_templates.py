"""The binary Office templates, shows and add-ins (.dot, .xlt, .xla, .pot, .pps): compound files read by the doc, xls
and ppt readers; a .pot or .dot of text (a gettext template, a Graphviz graph) is passed through by the gate.

Run: python -I -X utf8 tests/test_reader_ole_templates.py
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
from reader_fix import make_doc, make_ppt, make_xls  # noqa: E402

NEW = {"dot": "doc", "xlt": "xls", "xla": "xls", "pot": "ppt", "pps": "ppt"}


def tmp():
    return Path(tempfile.mkdtemp())


def md(path):
    ctx = Context()
    doc = reader.parse(path, ctx)
    return markdown.render(doc, path.parent / "assets", False, ctx.skipped)


def test_registered():
    for ext, module in NEW.items():
        assert reader.FORMATS[ext] == module and ext in reader.BUILT, ext
    for ext, want in (("dot", "docx or pdf"), ("xlt", "xlsx or pdf"), ("xla", "xlsx or pdf"), ("pot", "pptx or pdf"),
                      ("pps", "pptx or pdf")):
        assert gate.SAVE_AS[ext] == want, ext


def test_word_template():
    assert md(make_doc(tmp() / "a.dot", [("편지 서식\r", False)])) == "편지 서식\n"


def test_excel_template_and_add_in():
    for ext in ("xlt", "xla"):
        p = tmp() / f"a.{ext}"
        make_xls(p, [{"name": "Data", "cells": {(0, 0): "cell text"}}])
        out = md(p)
        assert "## Sheet: Data" in out and "cell text" in out, (ext, out)


def test_powerpoint_template_and_show():
    for ext in ("pot", "pps"):
        p = tmp() / f"a.{ext}"
        make_ppt(p, [{"title": "Agenda", "body": ["first point"]}])
        out = md(p)
        assert out.startswith("## Slide 1: Agenda") and "first point" in out, (ext, out)


def test_text_files_of_these_names_pass_through():
    gettext = b'# SOME DESCRIPTIVE TITLE.\nmsgid ""\nmsgstr ""\n"Content-Type: text/plain; charset=UTF-8\\n"\n'
    for name, data in (("messages.pot", gettext), ("graph.dot", b"digraph G {\n  a -> b;\n}\n")):
        p = tmp() / name
        p.write_bytes(data)
        assert gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(p)}}) is None, name


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

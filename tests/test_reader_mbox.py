"""Mailbox (.mbox, .mbx; RFC 4155): its messages one after another, each a "## Message N" section with its headers
on a properties line, read by mail.py.

Run: python -I -X utf8 tests/test_reader_mbox.py
"""
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import reader  # noqa: E402
from reader import gate, markdown  # noqa: E402
from reader.model import Context, Section  # noqa: E402
import test_reader_mail as tm  # noqa: E402

LINE = b"From alice@example.com Tue Nov 24 09:30:00 2026\n"


def tmp():
    return Path(tempfile.mkdtemp())


def put(data, name="a.mbox"):
    p = tmp() / name
    p.write_bytes(data)
    return p


def box(*messages, line=LINE, gap=b"\n"):
    """An mbox of `messages` (bytes), each after a From_ line, its body lines starting "From " quoted with ">"."""
    out = []
    for m in messages:
        body = b"\n".join(b">" + s if s.lstrip(b">").startswith(b"From ") else s for s in m.split(b"\n"))
        out.append(line + body.rstrip(b"\n") + b"\n" + gap)
    return b"".join(out)


def raw(subject, body):
    return tm.message(subject, body).as_bytes().replace(b"\r\n", b"\n")


def read(data, name="a.mbox"):
    p = put(data, name)
    ctx = Context()
    doc = reader.parse(p, ctx)
    return doc, markdown.render(doc, p.parent / "assets", False, ctx.skipped), ctx


def test_registered():
    for ext in ("mbox", "mbx"):
        assert reader.FORMATS[ext] == "mbox" and ext in reader.BUILT, ext


def test_each_message_is_a_section_with_its_headers():
    doc, out, ctx = read(box(raw("First", "One body.\n"), raw("Second", "Two body.\n"), raw("Third", "Three.\n")))
    sections = [b for b in doc.blocks if isinstance(b, Section)]
    assert [(s.kind, s.number, s.title) for s in sections] == [("message", 1, "First"), ("message", 2, "Second"),
                                                                ("message", 3, "Third")], sections
    assert doc.meta["properties"] == [("messages", "3")], doc.meta
    for head in ("## Message 1: First", "## Message 2: Second", "## Message 3: Third"):
        assert head in out, out
    assert "from: Alice Example <alice@example.com>; to: Bob Example <bob@example.com>; date: " in out, out
    assert out.index("One body.") < out.index("## Message 2") < out.index("Two body.") < out.index("Three."), out
    assert not ctx.skipped, ctx.skipped


def test_quoted_from_lines_are_body_lines():
    """A body line the writer quoted (">From ", mboxrd ">>From ") loses one ">" and splits nothing; an unquoted
    "From " line that follows no empty line and is no From_ line is body too."""
    body = "Hi,\nFrom here on it works.\n\nFrom the top, again.\n>From quoted already.\nEnd.\n"
    doc, out, _ = read(box(raw("Only", body)))
    assert [s.title for s in doc.blocks if isinstance(s, Section)] == ["Only"], out
    for want in ("From here on it works.", "From the top, again.", "> From quoted already.", "End."):
        assert want in out, (want, out)
    loose = LINE + raw("Loose", "Line one\nFrom me, unquoted\nLine three\n")
    doc, out, _ = read(loose)
    assert len([s for s in doc.blocks if isinstance(s, Section)]) == 1 and "From me, unquoted" in out, out


def test_from_line_without_a_gap_still_splits():
    """Writers that leave no empty line before the next From_ line: a line with a ctime date still starts one."""
    data = box(raw("A", "alpha\n"), raw("B", "beta\n"), gap=b"")
    doc, out, _ = read(data)
    assert [s.title for s in doc.blocks if isinstance(s, Section)] == ["A", "B"], out
    gmail = b"From 1771234567890123456@xxx Wed Nov 25 10:00:00 +0000 2026\n"
    doc, out, _ = read(box(raw("G1", "one\n"), raw("G2", "two\n"), line=gmail, gap=b""))
    assert [s.title for s in doc.blocks if isinstance(s, Section)] == ["G1", "G2"], out


def test_single_message_without_from_line():
    doc, out, _ = read(raw("Bare", "Just one.\n"), "a.mbx")
    assert [s.title for s in doc.blocks if isinstance(s, Section)] == ["Bare"] and "Just one." in out, out


def test_crlf_mailbox():
    doc, out, _ = read(box(raw("A", "alpha\n"), raw("B", "beta\n")).replace(b"\n", b"\r\n"))
    assert [s.title for s in doc.blocks if isinstance(s, Section)] == ["A", "B"] and "beta" in out, out


def test_not_a_mailbox():
    p = put(b"\x00\x01binary")
    try:
        reader.parse(p, Context())
    except reader.limits.ReadError as e:
        assert e.kind == "damaged", e
    else:
        raise AssertionError("read")


def test_reading_stops_at_the_time_limit():
    """Past the time the messages left are not read; the properties line still counts them all."""
    ctx = Context()
    p = put(box(*(raw(f"M{i}", f"body {i}\n") for i in range(5))))
    calls = iter(range(10_000))
    ctx.stop, ctx.clock = 3, lambda: next(calls)
    doc = reader.parse(p, ctx)
    kept = [s for s in doc.blocks if isinstance(s, Section)]
    assert 0 < len(kept) < 5 and ctx.skipped["time"] == 1, (len(kept), ctx.skipped)
    assert doc.meta["properties"] == [("messages", "5")], doc.meta


def test_a_message_that_fails_is_counted_and_the_rest_read():
    from reader.formats import mail
    old = mail.Mail.doc

    def doc(self, msg):
        if "Bad" in mail.header(msg, "subject"):
            raise ValueError("fault")
        return old(self, msg)
    mail.Mail.doc = doc
    try:
        doc_, out, ctx = read(box(raw("Good", "kept\n"), raw("Bad", "lost\n"), raw("Fine", "also\n")))
    finally:
        mail.Mail.doc = old
    assert [s.title for s in doc_.blocks if isinstance(s, Section)] == ["Good", "Fine"], out
    assert ctx.skipped["message"] == 1 and "1 message" in out, (ctx.skipped, out)


def test_gate_converts_mailbox_and_passes_other_text():
    os.environ["PHRO_READER_CACHE"] = str(tmp())
    p = put(box(raw("Gate", "gated body\n")))
    o = gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(p)}})
    assert o is not None and "gated body" in Path(o["hookSpecificOutput"]["updatedInput"]["file_path"]).read_text(
        encoding="utf-8"), o
    other = put(b"just notes\n", "notes.mbox")
    assert gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(other)}}) is None


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

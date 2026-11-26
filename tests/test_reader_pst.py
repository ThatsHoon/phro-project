"""Outlook data files (.pst, .ost): the same mailbox written as a Unicode file with permutative encoding, an ANSI file
with cyclic encoding (its strings 8-bit in the messages' code page) and an unencoded file whose heaps and heap
B-trees span several blocks reads to the same Markdown: the store's name, a heading for each folder that holds
messages in its parent's order, each message in its contents table's order with its headers, its HTML, long plain
or RTF body, the picture its HTML shows, its attachments, the message and OLE object attached to it; a damaged
message is counted and the rest read; damaged, encrypted and 4 KiB-page files are reported.

Run: python -I -X utf8 tests/test_reader_pst.py
"""
import struct
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import reader  # noqa: E402
from reader import markdown  # noqa: E402
from reader.formats import msg_rtf  # noqa: E402
from reader.limits import ReadError  # noqa: E402
from reader.model import Context  # noqa: E402
from reader_fix import cfb_bytes  # noqa: E402
import pst_fix as fix  # noqa: E402
import test_reader_embedded_docs as docs  # noqa: E402
import test_reader_odt as odt  # noqa: E402

S, B, I, T = fix.STRING, fix.BINARY, fix.INT, fix.TIME
WHEN = (datetime(2026, 11, 24, 0, 30, tzinfo=timezone.utc) - datetime(1601, 1, 1, tzinfo=timezone.utc)).days
TICKS = WHEN * 86400 * 10**7 + 30 * 60 * 10**7
LONG = "".join(f"Line {k} of the long body.\r\n" for k in range(2000))


def person(name, addr, kind=1):
    return {0x3001: (S, name), 0x39FE: (S, addr), 0x0C15: (I, kind)}


def mailbox() -> tuple:
    html = b'<p>See the <b>chart</b>:</p><img src="cid:chart@x">'
    first = fix.Msg({0x0037: (S, "\x01\x04Re: Status"), 0x1013: (B, html), 0x0C1A: (S, "Alice Example"),
                     0x5D01: (S, "alice@example.com"), 0x0039: (T, TICKS), 0x3FFD: (I, 1251)},
                    [person("Bob Example", "bob@example.com"), person("Carol Example", "carol@example.com", 2)],
                    [fix.Att({0x3705: (I, 1), 0x3707: (S, "chart.png"), 0x370E: (S, "image/png"),
                              0x3712: (S, "chart@x"), 0x3701: (B, odt.PNG)}),
                     fix.Att({0x3705: (I, 1), 0x3707: (S, "notes.txt"), 0x3701: (B, b"line one\r\nline two\r\n")})])
    second = fix.Msg({0x0037: (S, "Long report"), 0x1000: (S, "Привет, Bob.\r\n" + LONG), 0x3FFD: (I, 1251)})
    rtf = rb"{\rtf1\ansi {\b Forwarded} words\par}"
    original = fix.Msg({0x0037: (S, "Original"), 0x1000: (S, "Original words.\r\n"), 0x0C1A: (S, "Dan Example")},
                       [person("Erin Example", "erin@example.com")])
    ole = cfb_bytes(docs.streams(docs.old_word("Object words")))[0]
    third = fix.Msg({0x0037: (S, "Fwd: Original"), 0x3FFD: (I, 1251), 0x1009: (B, struct.pack(
        "<IIII", len(rtf) + 12, len(rtf), msg_rtf.MELA, 0) + rtf)},
        attachments=[fix.Att({0x3705: (I, 5), 0x3707: (S, "Original")}, original),
                     fix.Att({0x3705: (I, 6), 0x3707: (S, "Document")}, ole)])
    top = fix.Folder("Top of Personal Folders", folders=[
        fix.Folder("Deleted Items"), fix.Folder("Inbox", [first, second], [fix.Folder("Sub", [third])])])
    return fix.Folder("", folders=[top]), second


def read(data, ext="pst"):
    p = Path(tempfile.mkdtemp()) / f"mail.{ext}"
    p.write_bytes(data)
    ctx = Context()
    doc = reader.parse(p, ctx)
    return markdown.render(doc, p.parent / "assets", False, ctx.skipped), ctx


def test_registered():
    assert reader.FORMATS["pst"] == reader.FORMATS["ost"] == "pst" and {"pst", "ost"} <= reader.BUILT


def test_every_layout_and_encoding_reads_the_same():
    root, _ = mailbox()
    out, ctx = read(fix.build("Team mailbox", root))
    for kw in ({"wide": False, "crypt": 2}, {"crypt": 0, "heap": 90, "leaf": 24}):
        other, _ = read(fix.build("Team mailbox", root, **kw), "ost")
        assert other == out, (kw, other, out)
    order = ["Properties: messages: 3", "# Team mailbox", "# Top of Personal Folders / Inbox\n",
             "## Message 1: Re: Status", "from: Alice Example <alice@example.com>; to: Bob Example <bob@example.com>; "
             "cc: Carol Example <carol@example.com>; date: Tue, 24 Nov 2026 00:30:00 +0000", "See the **chart**",
             "![](assets/", "> Embedded attachment notes.txt\n>\n> line one\n> line two",
             "## Message 2: Long report", "Привет, Bob.", "Line 1999 of the long body.",
             "# Top of Personal Folders / Inbox / Sub", "## Message 3: Fwd: Original", "**Forwarded** words",
             "> Embedded message: Original", "to: Erin Example <erin@example.com>", "> Original words.",
             "> Embedded Word document", "> Object words"]
    at = [out.find(w) for w in order]
    assert -1 not in at and at == sorted(at), (list(zip(order, at)), out)
    assert "Deleted Items" not in out and "attachment chart.png" not in out and not ctx.skipped, (out, ctx.skipped)


def test_a_damaged_message_is_counted_and_the_rest_read():
    root, second = mailbox()
    out, ctx = read(fix.build("Team mailbox", root, drop={second}))
    assert ctx.skipped == {"message": 1}, ctx.skipped
    assert "## Message 1: Re: Status" in out and "## Message 3: Fwd: Original" in out and "Long report" not in out
    assert "(could not read: 1 message)" in out, out


def test_an_attachment_past_the_embedded_bytes_is_named_unread():
    big = b"word " * 4000
    m = fix.Msg({0x0037: (S, "Big"), 0x1000: (S, "See attached.\r\n")},
                attachments=[fix.Att({0x3705: (I, 1), 0x3707: (S, "big.txt"), 0x3701: (B, big)})])
    old = reader.limits.EMBED_BYTES
    reader.limits.EMBED_BYTES = len(big) - 1
    try:
        for wide in (True, False):
            out, ctx = read(fix.build("Box", fix.Folder("", [m]), wide=wide))
            assert f"Attached file: big.txt ({len(big)} bytes, text/plain)" in out, out
            assert ctx.skipped == {"object": 1}, ctx.skipped
    finally:
        reader.limits.EMBED_BYTES = old


def test_damaged_encrypted_and_unsupported_files():
    root, _ = mailbox()
    data = fix.build("Team mailbox", root)
    nbt_at_bbt = data[:224] + data[240:248] + data[232:]
    for bad, kind, why in ((data[:600], "damaged", "past the end"), (b"XBDN" + data[4:], "damaged", "no header"),
                           (nbt_at_bbt, "damaged", "a B-tree page"),
                           (data[:10] + struct.pack("<H", 36) + data[12:], "unsupported", "4 KiB pages"),
                           (data[:513] + b"\x10" + data[514:], "encrypted", "encrypted")):
        try:
            read(bad)
        except ReadError as e:
            assert e.kind == kind and why in str(e), (kind, why, e)
        else:
            raise AssertionError(f"read a {kind} file")


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

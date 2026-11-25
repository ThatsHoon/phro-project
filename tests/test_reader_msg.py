"""Outlook message (.msg, .oft): its MAPI properties as the title and properties line, its body (HTML, RTF and the
HTML RTF encapsulates, plain text), the pictures the HTML shows, its attachments and the messages attached to it.

Run: python -I -X utf8 tests/test_reader_msg.py
"""
import os
import struct
import sys
import tempfile
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import reader  # noqa: E402
from reader import gate, markdown  # noqa: E402
from reader.containers.cfb import Compound  # noqa: E402
from reader.formats import msg_rtf  # noqa: E402
from reader.model import Context, Image, Table  # noqa: E402
from reader_fix import cfb_bytes, make_doc  # noqa: E402
import test_reader_odt as odt  # noqa: E402

WHEN = datetime(2026, 11, 24, 0, 30, tzinfo=timezone.utc)
INNER = "__substg1.0_3701000D/"


def tmp():
    return Path(tempfile.mkdtemp())


def u(s):
    return s.encode("utf-16-le")


def store(base, head, strings=(), binaries=(), ints=(), times=(), string8=()):
    s, entries = {}, []
    for pid, v in dict(strings).items():
        s[f"{base}__substg1.0_{pid:04X}001F"] = u(v)
    for pid, v in dict(string8).items():
        s[f"{base}__substg1.0_{pid:04X}001E"] = v + b"\0"
    for pid, v in dict(binaries).items():
        s[f"{base}__substg1.0_{pid:04X}0102"] = v
    for pid, v in dict(ints).items():
        entries.append(struct.pack("<HHIi4x", 0x0003, pid, 6, v))
    for pid, v in dict(times).items():
        ticks = int((v - datetime(1601, 1, 1, tzinfo=timezone.utc)).total_seconds()) * 10**7
        entries.append(struct.pack("<HHIQ", 0x0040, pid, 6, ticks))
    s[base + "__properties_version1.0"] = bytes(head) + b"".join(entries)
    return s


def message(base="", head=32, subject="Status", body="Hello Bob,\r\n\r\nThe report is ready.\r\n",
            recips=((1, "Bob Example", "bob@example.com"),), strings=(), binaries=(), ints=(), string8=(), atts=(),
            cls="IPM.Note"):
    strs = {0x001A: cls, 0x0C1A: "Alice Example", 0x5D01: "alice@example.com"}
    if subject is not None:
        strs[0x0037] = subject
    if body is not None:
        strs[0x1000] = body
    s = store(base, head, {**strs, **dict(strings)}, binaries, ints, {0x0039: WHEN}, string8)
    for i, (kind, name, addr) in enumerate(recips):
        s.update(store(f"{base}__recip_version1.0_#{i:08X}/", 8, {0x3001: name, 0x3003: addr}, ints={0x0C15: kind}))
    for i, att in enumerate(atts):
        s.update(att(f"{base}__attach_version1.0_#{i:08X}/"))
    return s


def by_value(name, data, mime=None, cid=None):
    strs = {0x3707: name, **({0x370E: mime} if mime else {}), **({0x3712: cid} if cid else {})}
    return lambda b: store(b, 8, strs, {0x3701: data}, {0x3705: 1})


def put(streams, name="a.msg"):
    p = tmp() / name
    p.write_bytes(cfb_bytes(streams)[0])
    return p


def read(streams, name="a.msg"):
    ctx = Context()
    return reader.parse(put(streams, name) if isinstance(streams, dict) else streams, ctx), ctx


def md(streams, name="a.msg"):
    p = put(streams, name) if isinstance(streams, dict) else streams
    ctx = Context()
    doc = reader.parse(p, ctx)
    return markdown.render(doc, p.parent / "assets", False, ctx.skipped)


def lzfu(raw):
    """`raw` compressed as literals only, then the end reference."""
    items = [bytes((b,)) for b in raw] + [None]
    end = (len(msg_rtf.PREBUF) + len(raw)) % msg_rtf.RING
    body = bytearray()
    for i in range(0, len(items), 8):
        chunk = items[i:i + 8]
        body.append(sum(1 << j for j, it in enumerate(chunk) if it is None))
        for it in chunk:
            body += struct.pack(">H", end << 4) if it is None else it
    return struct.pack("<IIII", len(body) + 12, len(raw), msg_rtf.LZFU, 0) + bytes(body)


def mela(raw):
    return struct.pack("<IIII", len(raw) + 12, len(raw), msg_rtf.MELA, 0) + raw


def test_registered():
    assert reader.FORMATS["msg"] == reader.FORMATS["oft"] == "msg"
    assert "msg" in reader.BUILT and "oft" in reader.BUILT


def test_plain_message():
    out = md(message(recips=((1, "Bob Example", "bob@example.com"), (2, "Carol", "carol@example.com"),
                             (3, "Dan", "/O=ORG/OU=EXCHANGE/CN=RECIPIENTS/CN=DAN"), (1, "", ""),
                             (1, "eve@example.com", "eve@example.com")), strings={0x0050: "Help Desk"}))
    assert out == ("Properties: from: Alice Example <alice@example.com>; to: Bob Example <bob@example.com>, "
                   "eve@example.com; cc: Carol <carol@example.com>; bcc: Dan; reply to: Help Desk; "
                   "date: Tue, 24 Nov 2026 00:30:00 +0000\n\n# Status\n\nHello Bob,\n\nThe report is ready.\n"), out


def test_strings_end_at_a_nul():
    doc, _ = read(message(subject="Status\0\0junk"))
    assert doc.title == "Status", doc.title


def test_transport_headers_give_the_original_fields():
    sent = ("Received: from mx.example.kr\r\nFrom: =?utf-8?b?6rmA7LKg7IiY?= <kim@example.kr>\r\n"
            "To: lee@example.kr\r\nDate: Tue, 24 Nov 2026 09:30:00 +0900\r\nSubject: x\r\n")
    doc, _ = read(message(strings={0x007D: sent}, recips=((3, "Hidden", "hidden@example.com"),)))
    assert doc.meta["properties"] == [("from", "김철수 <kim@example.kr>"), ("to", "lee@example.kr"),
                                      ("bcc", "Hidden <hidden@example.com>"),
                                      ("date", "Tue, 24 Nov 2026 09:30:00 +0900")], doc.meta


def test_display_lists_stand_in_for_missing_recipients():
    doc, _ = read(message(recips=(), strings={0x0E04: "Bob Example; Carol", 0x0E03: "Dan"}))
    assert ("to", "Bob Example; Carol") in doc.meta["properties"] and ("cc", "Dan") in doc.meta["properties"]


def test_8bit_strings_are_read_in_the_message_code_page():
    doc, _ = read(message(subject=None, body=None, ints={0x3FFD: 949},
                          string8={0x0037: "회의 일정".encode("cp949"), 0x1000: "똠방각하.".encode("cp949")}))
    assert doc.title == "회의 일정" and doc.blocks[0].inlines[0].text == "똠방각하.", doc


def test_the_html_body_and_its_pictures():
    html = ('<p>Quarter <b>results</b></p><table><tr><td>Q1</td><td>12</td></tr><tr><td>Q2</td><td>15</td></tr>'
            '</table><img src="cid:logo@x" alt="logo"><p>Grüße</p>').encode()
    doc, ctx = read(message(binaries={0x1013: html}, ints={0x3FDE: 65001},
                            atts=[by_value("logo.png", odt.PNG, "image/png", "<logo@x>"),
                                  by_value("other.png", odt.PNG)]))
    imgs = [b for b in doc.blocks if isinstance(b, Image)]
    assert [i.alt for i in imgs] == ["logo", "other.png"] and not ctx.skipped, (imgs, ctx.skipped)
    assert any(isinstance(b, Table) for b in doc.blocks)
    out = md(message(binaries={0x1013: html}, ints={0x3FDE: 65001}))
    assert "Quarter **results**" in out and "Grüße" in out and "Hello Bob" not in out, out


def test_the_html_an_rtf_body_encapsulates_is_read():
    rtf = (rb"{\rtf1\ansi\ansicpg1252\fromhtml1 \deff0{\fonttbl{\f0\fswiss Arial;}}"
           rb"{\*\htmltag19 <html><body>}\htmlrtf {\htmlrtf0 {\*\htmltag84 <p>}Quarter {\*\htmltag84 <b>}results"
           rb"{\*\htmltag92 </b>}{\*\htmltag84 </p>}\htmlrtf\par}\htmlrtf0 {\*\htmltag27 </body></html>}}")
    for packed in (lzfu(rtf), mela(rtf)):
        out = md(message(body="plain copy", binaries={0x1009: packed}))
        assert out.endswith("# Status\n\nQuarter **results**\n") and "plain copy" not in out, out


def test_an_rtf_body_is_read_unless_it_repeats_the_plain_text():
    rich = rb"{\rtf1\ansi {\b Bold} words\par}"
    out = md(message(body="plain copy", binaries={0x1009: lzfu(rich)}))
    assert out.endswith("# Status\n\n**Bold** words\n"), out
    copy = rb"{\rtf1\ansi\fromtext rtf copy\par}"
    assert md(message(body="plain words", binaries={0x1009: lzfu(copy)})).endswith("plain words\n")
    assert md(message(body=None, binaries={0x1009: lzfu(copy)})).endswith("rtf copy\n")
    assert md(message(body="plain words", binaries={0x1009: lzfu(rb"{\rtf1\ansi }")})).endswith("plain words\n")


def test_a_broken_rtf_body_is_counted_and_the_plain_text_read():
    for packed in (b"\x10\0\0\0\x10\0\0\0ABCD" + bytes(12), mela(b"not rtf at all")):
        doc, ctx = read(message(body="plain words", binaries={0x1009: packed}))
        assert doc.blocks[0].inlines[0].text == "plain words" and ctx.skipped == {"block": 1}, (doc.blocks,
                                                                                                ctx.skipped)


def test_decompression_follows_the_specification_examples():
    one = bytes.fromhex("2d0000002b0000004c5a4675f1c5c7a703000a007263706731323542320af32068656c090020627705b06c"
                        "647d0a800fa0")
    two = bytes.fromhex("1a0000001c0000004c5a4675e2d44b51410004205758595a0d6e7d010eb0")
    assert msg_rtf.decompress(one) == b"{\\rtf1\\ansi\\ansicpg1252\\pard hello world}\r\n"
    assert msg_rtf.decompress(two) == b"{\\rtf1 WXYZWXYZWXYZWXYZWXYZ}"
    assert msg_rtf.decompress(lzfu(b"x" * 21)) == b"x" * 21
    for bad in (b"short", struct.pack("<IIII", 4, 4, 0x12345678, 0)):
        try:
            msg_rtf.decompress(bad)
        except ValueError:
            continue
        raise AssertionError(bad)


def test_the_html_inside_rtf():
    rtf = (rb"{\rtf1\ansi\ansicpg1251\fromhtml1{\fonttbl{\f0\fswiss Arial;}{\f1\fnil\fcharset129 Gulim;}}\uc1"
           rb"{\*\htmltag50 <style>p \{margin:0\}</style>}\htmlrtf {\b\htmlrtf0 \'cf\'f0\'e8\'e2\'e5\'f2 "
           rb"\f1\'c8\'b8\u51032?\f0 \u-10179?\u-8704?{\*\mhtmltag84 &amp;x}{\*\htmltag84 &amp;}\htmlrtf &\htmlrtf0 "
           rb"a\tab b\htmlrtf\par \~\{\htmlrtf0 {\*\htmltag84 <br>}\htmlrtf {\*\htmltag84 <br>}\line\htmlrtf0 \par}"
           rb"\htmlrtf0 {\*\htmltag27 </html>}}")
    want = "<style>p {margin:0}</style>Привет 회의\U0001F600&amp;a\tb<br><br>\r\n</html>"
    assert msg_rtf.html(rtf) == want, msg_rtf.html(rtf)


def test_attachments():
    word = make_doc(tmp() / "spec.doc", [("Attached spec text\r", False)]).read_bytes()
    doc, ctx = read(message(atts=[by_value("spec.doc", word), by_value("notes.txt", b"line one\r\nline two\r\n"),
                                  by_value("bundle.zip", b"PK\x05\x06" + bytes(18), "application/zip"),
                                  by_value("chart.png", odt.PNG)]))
    out = md(message(atts=[by_value("spec.doc", word), by_value("notes.txt", b"line one\r\nline two\r\n"),
                           by_value("bundle.zip", b"PK\x05\x06" + bytes(18), "application/zip")]))
    assert "> Embedded attachment spec.doc\n>\n> Attached spec text" in out, out
    assert "> Embedded attachment notes.txt\n>\n> line one\n> line two" in out, out
    assert "Attached file: bundle.zip (22 bytes, application/zip)" in out, out
    assert [b.alt for b in doc.blocks if isinstance(b, Image)] == ["chart.png"] and ctx.skipped == {"attachment": 1}


def test_an_attachment_past_the_embedded_bytes_is_named_unread():
    word = make_doc(tmp() / "spec.doc", [("Attached spec text\r", False)]).read_bytes()
    old = reader.limits.EMBED_BYTES
    reader.limits.EMBED_BYTES = len(word) - 1
    try:
        doc, ctx = read(message(atts=[by_value("spec.doc", word, "application/msword")]))
    finally:
        reader.limits.EMBED_BYTES = old
    assert doc.blocks[-1].inlines[0].text == f"Attached file: spec.doc ({len(word)} bytes, application/msword)"
    assert ctx.skipped == {"object": 1}, ctx.skipped


def test_an_attached_message():
    def inner(b):
        return {**store(b, 8, {0x3707: "Original.msg"}, ints={0x3705: 5}),
                **message(b + INNER, 24, subject="Original", body="Original words.\r\n")}
    out = md(message(subject="Fwd: Original", body="See below.\r\n", atts=[inner]))
    assert ("> Embedded message: Original\n>\n> Properties: from: Alice Example <alice@example.com>; "
            "to: Bob Example <bob@example.com>; date: Tue, 24 Nov 2026 00:30:00 +0000\n") in out, out
    assert "> Original words." in out, out


def test_an_ole_attachment_and_its_macros():
    import test_reader_embedded_docs as docs
    import test_reader_vba as vba
    streams = {**docs.streams(docs.old_word("Object words")), **vba.project({"NewMacros": (vba.SUB, 0x21)}, "Macros/")}

    def ole(b):
        return {**store(b, 8, {0x3707: "Document"}, ints={0x3705: 6}), **{b + INNER + n: v for n, v in streams.items()}}
    doc, ctx = read(message(atts=[ole]))
    assert ctx.vba == vba.MOD and not ctx.skipped, (ctx.vba, ctx.skipped)
    out = md(message(atts=[ole]))
    assert "> Embedded Word document" in out and "> Object words" in out, out
    streams = {**docs.streams(docs.old_word("Object words")), "Macros/VBA/broken": b"x"}
    doc, ctx = read(message(atts=[ole]))
    assert not ctx.vba and ctx.skipped == {"vba": 1}, (ctx.vba, ctx.skipped)


def test_a_class_other_than_a_note_is_named():
    doc, _ = read(message(cls="IPM.Appointment"))
    assert doc.meta["properties"][-1] == ("message class", "IPM.Appointment"), doc.meta


def test_other_files_named_msg():
    word = make_doc(tmp() / "w.doc", [("Word words\r", False)])
    renamed = tmp() / "w.msg"
    renamed.write_bytes(word.read_bytes())
    assert "Word words" in md(renamed)
    for data in (cfb_bytes({"Other": b"x"})[0], b"\x00\x01binary\x02" * 50):
        p = tmp() / "x.msg"
        p.write_bytes(data)
        try:
            read(p)
        except reader.limits.ReadError as e:
            assert e.kind == "damaged", e
        else:
            raise AssertionError(data[:10])
    text = tmp() / "t.msg"
    text.write_bytes(b"From: a@x\r\nSubject: Text mail\r\n\r\nbody\r\n")
    assert read(text)[0].title == "Text mail"
    assert read(message(), "outlook.doc")[0].title == "Status"
    eml = tmp() / "o.eml"
    eml.write_bytes(cfb_bytes(message())[0])
    assert read(eml)[0].title == "Status"


def test_gate_reads_outlook_messages_and_passes_other_msg_files():
    os.environ["PHRO_READER_CACHE"] = str(tmp())
    p = put(message())
    assert gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(p)}}) is not None
    other = tmp() / "firebird.msg"
    other.write_bytes(b"\x00\x05\x00\x00\x9a\x02" + bytes(range(200)) * 3)
    assert gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(other)}}) is None
    text = tmp() / "saved.msg"
    text.write_bytes(b"From: a@x\r\nSubject: Text mail\r\nContent-Transfer-Encoding: base64\r\n\r\nYm9keQ==\r\n")
    assert gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(text)}}) is not None


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

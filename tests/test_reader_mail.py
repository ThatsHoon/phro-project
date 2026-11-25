"""Mail: an Internet message (.eml) read with its headers as the title and properties line, its body, the pictures
its HTML shows, its attachments (a document read as an embedded one) and the messages it forwards.

Run: python -I -X utf8 tests/test_reader_mail.py
"""
import os
import sys
import tempfile
from email.message import EmailMessage
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import reader  # noqa: E402
from reader import gate, markdown  # noqa: E402
from reader.model import Context, Image, Quote, Table  # noqa: E402
from reader_fix import make_doc  # noqa: E402
import test_reader_odt as odt  # noqa: E402


def tmp():
    return Path(tempfile.mkdtemp())


def put(data, name="a.eml"):
    p = tmp() / name
    p.write_bytes(data if isinstance(data, bytes) else data.as_bytes())
    return p


def read(data, name="a.eml"):
    ctx = Context()
    return reader.parse(put(data, name), ctx), ctx


def md(data, name="a.eml"):
    p = put(data, name)
    ctx = Context()
    doc = reader.parse(p, ctx)
    return markdown.render(doc, p.parent / "assets", False, ctx.skipped)


def message(subject="Status", body="Hello Bob,\n\nThe report is ready.\n", **headers):
    m = EmailMessage()
    m["From"] = headers.pop("sender", "Alice Example <alice@example.com>")
    m["To"] = headers.pop("to", "Bob Example <bob@example.com>")
    m["Subject"] = subject
    m["Date"] = "Tue, 24 Nov 2026 09:30:00 +0900"
    for k, v in headers.items():
        m[k.replace("_", "-")] = v
    m.set_content(body)
    return m


def test_registered():
    assert reader.FORMATS["eml"] == "mail" and "eml" in reader.BUILT


def test_plain_message():
    out = md(message(cc="Carol <carol@example.com>"))
    assert out == ("Properties: from: Alice Example <alice@example.com>; to: Bob Example <bob@example.com>; "
                   "cc: Carol <carol@example.com>; date: Tue, 24 Nov 2026 09:30:00 +0900\n\n# Status\n\n"
                   "Hello Bob,\n\nThe report is ready.\n"), out


def test_encoded_headers_and_a_legacy_charset():
    raw = ("From: =?utf-8?b?6rmA7LKg7IiY?= <kim@example.kr>\r\nTo: lee@example.kr\r\n"
           "Subject: =?euc-kr?b?yLjAxyDAz8Gk?=\r\nMIME-Version: 1.0\r\n"
           "Content-Type: text/plain; charset=euc-kr\r\nContent-Transfer-Encoding: quoted-printable\r\n\r\n"
           "=BE=C8=B3=E7=C7=CF=BC=BC=BF=E4.\r\n").encode("ascii")
    doc, _ = read(raw)
    assert doc.title == "회의 일정" and dict(doc.meta["properties"])["from"] == "김철수 <kim@example.kr>", doc
    assert md(raw).endswith("# 회의 일정\n\n안녕하세요.\n")


def body_of(charset, data):
    head = "From: a@x\r\nSubject: s\r\nContent-Type: text/plain" + (f"; charset={charset}" if charset else "")
    return read((head + "\r\nContent-Transfer-Encoding: 8bit\r\n\r\n").encode() + data)[0].blocks[0].inlines[0].text


def test_a_body_is_decoded_as_its_charset_is_read_in_practice():
    assert body_of("", b"caf\xe9 au lait") == "café au lait"
    assert body_of("utf-8", b"caf\xe9 \x93quoted\x94") == "café “quoted”"
    assert body_of("utf-8", "café".encode()) == "café"
    assert body_of("euc-kr", "똠방각하".encode("cp949")) == "똠방각하"


def test_the_html_of_an_alternative_is_read():
    m = message(body="plain copy")
    m.add_alternative("<html><body><p>Quarter <b>results</b></p><table><tr><td>Q1</td><td>12</td></tr>"
                      "<tr><td>Q2</td><td>15</td></tr></table></body></html>", subtype="html")
    doc, _ = read(m)
    out = md(m)
    assert "plain copy" not in out and "Quarter **results**" in out, out
    assert any(isinstance(b, Table) for b in doc.blocks), doc.blocks


def test_a_picture_the_html_shows_by_content_id():
    m = message(body="plain")
    m.add_alternative('<p>Logo:</p><img src="cid:logo@x" alt="company logo">', subtype="html")
    m.get_payload()[1].add_related(odt.PNG, "image", "png", cid="<logo@x>")
    doc, ctx = read(m)
    imgs = [b for b in doc.blocks if isinstance(b, Image)]
    assert len(imgs) == 1 and imgs[0].data == odt.PNG and not ctx.skipped, (doc.blocks, ctx.skipped)


def test_quoted_lines_are_a_quote():
    doc, _ = read(message(body="Agreed.\n\n> Can we ship Friday?\n> > First draft\n"))
    quote = doc.blocks[-1]
    assert isinstance(quote, Quote) and isinstance(quote.blocks[-1], Quote), doc.blocks
    out = md(message(body="Agreed.\n\n> Can we ship Friday?\n"))
    assert out.endswith("Agreed.\n\n> Can we ship Friday?\n"), out


def test_quotes_nest_no_deeper_than_the_limit():
    from reader.formats import mail
    doc, _ = read(message(body=">" * (mail.MAX_QUOTE + 5) + " deep\n"))
    block, levels = doc.blocks[0], 0
    while isinstance(block, Quote):
        block, levels = block.blocks[0], levels + 1
    assert levels == mail.MAX_QUOTE and block.inlines[0].text == ">" * 5 + " deep", (levels, block)


def test_attachments():
    m = message()
    word = make_doc(tmp() / "spec.doc", [("Attached spec text\r", False)]).read_bytes()
    m.add_attachment(word, "application", "msword", filename="spec.doc")
    m.add_attachment("line one\nline two\n", filename="notes.txt")
    m.add_attachment(b"PK\x05\x06" + bytes(18), "application", "zip", filename="bundle.zip")
    m.add_attachment(odt.PNG, "image", "png", filename="chart.png")
    doc, ctx = read(m)
    assert [(b.data, b.alt) for b in doc.blocks if isinstance(b, Image)] == [(odt.PNG, "chart.png")], doc.blocks
    out = md(m)
    assert "> Embedded attachment spec.doc\n>\n> Attached spec text" in out, out
    assert "> Embedded attachment notes.txt\n>\n> line one\n> line two" in out, out
    assert "Attached file: bundle.zip (22 bytes, application/zip)" in out, out
    assert dict(ctx.skipped) == {"attachment": 1}, ctx.skipped


def test_a_forwarded_message():
    inner = message(subject="Original", body="Original words.\n", sender="Dan <dan@example.com>")
    m = message(subject="Fwd: Original", body="See below.\n")
    m.add_attachment(inner)
    out = md(m)
    assert "> Embedded message: Original\n>\n> Properties: from: Dan <dan@example.com>;" in out, out
    assert "> Original words." in out, out


def test_signatures_are_not_content():
    raw = ("From: a@example.com\r\nSubject: Signed\r\nMIME-Version: 1.0\r\nContent-Type: multipart/signed; "
           'protocol="application/pkcs7-signature"; boundary="b"\r\n\r\n--b\r\nContent-Type: text/plain\r\n\r\n'
           "Signed words.\r\n--b\r\nContent-Type: application/pkcs7-signature; name=smime.p7s\r\n"
           "Content-Transfer-Encoding: base64\r\n\r\nMIIB\r\n--b--\r\n").encode()
    doc, ctx = read(raw)
    assert md(raw).endswith("# Signed\n\nSigned words.\n") and not ctx.skipped, ctx.skipped


def test_a_damaged_part_keeps_the_rest():
    raw = ("From: a@example.com\r\nSubject: Parts\r\nMIME-Version: 1.0\r\n"
           'Content-Type: multipart/mixed; boundary="b"\r\n\r\n--b\r\nContent-Type: text/plain\r\n\r\nKept.\r\n'
           "--b\r\nContent-Type: application/pdf; name=x.pdf\r\nContent-Disposition: attachment; filename=x.pdf\r\n"
           "Content-Transfer-Encoding: base64\r\n\r\nJVBERi0x\r\n--b--\r\n").encode()
    doc, ctx = read(raw)
    out = md(raw)
    assert "Kept." in out and "Attached file: x.pdf (6 bytes, application/pdf)" in out, out
    assert ctx.skipped["object"] == 1, ctx.skipped


def test_bytes_that_do_not_start_as_a_message_are_damaged():
    for data in (b"\x00\x01binary junk" * 100, bytes(range(256)) * 4, b"", b"\xef\xbb\xbfjust text\n"):
        try:
            read(data)
        except reader.limits.ReadError as e:
            assert e.kind == "damaged", (data[:20], e)
        else:
            raise AssertionError(data[:20])
    assert read(b"\xef\xbb\xbfSubject: BOM first\r\n\r\nbody\r\n")[0].title == "BOM first"
    assert read(b"From alice@example.com Tue Nov 24 09:30:00 2026\r\nSubject: mbox\r\n\r\nbody\r\n")[0].title == "mbox"


def test_nested_parts_past_the_limit_are_counted():
    from reader.formats import mail
    n = mail.MAX_PARTS + 3
    head = b"From: a@x\r\nSubject: deep\r\nContent-Type: multipart/mixed; boundary=b0\r\n\r\n"
    body = b"".join(b"--b%d\r\nContent-Type: multipart/mixed; boundary=b%d\r\n\r\n" % (i, i + 1) for i in range(n))
    doc, ctx = read(head + body + b"--b%d\r\nContent-Type: text/plain\r\n\r\ninner\r\n" % n)
    assert not doc.blocks and ctx.skipped == {"depth": 1}, (doc.blocks, ctx.skipped)


def test_a_picture_shown_again_and_again_stops_at_the_image_budget():
    from reader import limits
    m = message(body="plain")
    m.add_alternative('<img src="cid:p@x">' * 5, subtype="html")
    m.get_payload()[1].add_related(odt.PNG, "image", "png", cid="<p@x>")
    old = limits.IMAGE_BYTES
    limits.IMAGE_BYTES = len(odt.PNG) * 3
    try:
        doc, ctx = read(m)
    finally:
        limits.IMAGE_BYTES = old
    assert len([b for b in doc.blocks if isinstance(b, Image)]) == 3 and ctx.skipped == {"image": 2}, ctx.skipped


def test_gate_reads_mail_and_passes_other_text():
    os.environ["PHRO_READER_CACHE"] = str(tmp())
    p = put(message())
    assert gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(p)}}) is not None
    other = put(b"just some notes\nwithout headers\n", "notes.eml")
    assert gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(other)}}) is None


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

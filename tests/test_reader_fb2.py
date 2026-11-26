"""FictionBook 2 (.fb2, and .fbz, a zip holding one): the book's description as its title and properties line, its
annotation and cover, its body's nested sections as headings, poems, citations, tables and pictures, and the notes
body read as footnotes.

Run: python -I -X utf8 tests/test_reader_fb2.py
"""
import base64
import io
import os
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import reader  # noqa: E402
from reader import gate, markdown  # noqa: E402
from reader.limits import ReadError  # noqa: E402
from reader.model import Context, Heading, Image  # noqa: E402
import test_reader_odt as odt  # noqa: E402

NS = 'xmlns="http://www.gribuser.ru/xml/fictionbook/2.0" xmlns:l="http://www.w3.org/1999/xlink"'
PNG = base64.b64encode(odt.PNG).decode("ascii")
INFO = ("<title-info><genre>sf</genre><author><first-name>Anna</first-name><middle-name>B.</middle-name>"
        "<last-name>Writer</last-name></author><author><nickname>Ghost</nickname></author>"
        "<book-title>The  Long\n Road</book-title><annotation><p>A book about a road.</p></annotation>"
        "<keywords>road, travel</keywords><date>2026</date><coverpage><image l:href='#cover.png'/></coverpage>"
        "<lang>en</lang><translator><first-name>Tom</first-name><last-name>Tran</last-name></translator>"
        "<sequence name='Roads' number='2'/></title-info>"
        "<document-info><author><nickname>maker</nickname></author><program-used>X</program-used></document-info>"
        "<publish-info><publisher>Pub House</publisher><year>2027</year><isbn>978-0</isbn></publish-info>")
BODY = ("<body><title><p>Anna Writer</p><p>The Long Road</p></title>"
        "<epigraph><p>Roads go on.</p><text-author>Someone</text-author></epigraph>"
        "<section><title><p>Part One</p></title>"
        "<section><title><p>Chapter 1</p><p>The Start</p></title>"
        "<p>It began <strong>here</strong> with <emphasis>care</emphasis>.<a l:href='#n1' type='note'>[1]</a></p>"
        "<subtitle>* * *</subtitle><empty-line/>"
        "<poem><title><p>Song</p></title><stanza><v>Line one</v><v>Line two</v></stanza>"
        "<stanza><v>Line three</v></stanza><text-author>Poet</text-author></poem>"
        "<cite><p>Quoted words.</p><text-author>Sage</text-author></cite>"
        "<image l:href='#pic.png' alt='a map'/>"
        "<table><tr><th>Town</th><th>Miles</th></tr><tr><td>Ashby</td><td>12</td></tr></table>"
        "<p>See <a l:href='https://example.com/road'>the site</a> and <a l:href='#n2'>note two</a>.</p>"
        "</section></section>"
        "<section><title><p>Part Two</p></title><p>The end.</p></section></body>"
        "<body name='notes'><title><p>Notes</p></title>"
        "<section id='n1'><title><p>1</p></title><p>First note text.</p></section>"
        "<section id='n2'><title><p>2</p></title><p>Second note text.</p></section>"
        "<section id='n3'><title><p>3</p></title><p>Unused note.</p></section></body>")


def book(body=BODY, info=INFO, binaries=True, decl='<?xml version="1.0" encoding="utf-8"?>\n'):
    bins = (f"<binary id='cover.png' content-type='image/png'>{PNG}</binary>"
            f"<binary id='pic.png' content-type='image/png'>\n{PNG[:40]}\n{PNG[40:]}</binary>") if binaries else ""
    return (decl + f"<FictionBook {NS}><description>{info}</description>{body}{bins}</FictionBook>").encode("utf-8")


def tmp():
    return Path(tempfile.mkdtemp())


def put(data, name="a.fb2"):
    p = tmp() / name
    p.write_bytes(data)
    return p


def read(data, name="a.fb2"):
    p = put(data, name)
    ctx = Context()
    doc = reader.parse(p, ctx)
    return doc, markdown.render(doc, p.parent / "assets", False, ctx.skipped), ctx


def test_registered():
    for ext in ("fb2", "fbz"):
        assert reader.FORMATS[ext] == "fb2" and ext in reader.BUILT, ext


def test_description_is_title_and_properties():
    doc, out, _ = read(book())
    assert doc.title == "The Long Road", doc.title
    assert doc.meta["properties"] == [
        ("author", "Anna B. Writer, Ghost"), ("translator", "Tom Tran"), ("series", "Roads 2"), ("genre", "sf"),
        ("language", "en"), ("date", "2026"), ("keywords", "road, travel"), ("publisher", "Pub House"),
        ("year", "2027"), ("isbn", "978-0")], doc.meta
    assert out.index("A book about a road.") < out.index("# Anna Writer The Long Road"), out
    assert isinstance(doc.blocks[0], Image) or isinstance(doc.blocks[1], Image), doc.blocks[:2]


def test_sections_nest_as_headings():
    doc, out, _ = read(book())
    heads = [(b.level, markdown.one_line("".join(getattr(i, "text", "") for i in b.inlines)))
             for b in doc.blocks if isinstance(b, Heading)]
    assert heads == [(1, "Anna Writer The Long Road"), (2, "Part One"), (3, "Chapter 1 The Start"),
                     (2, "Part Two")], heads
    for want in ("> Roads go on.", "> Someone", "It began **here** with care.", "* * *", "> **Song**",
                 "> Line one\n> Line two", "> Line three", "> Poet", "> Quoted words.", "> Sage", "Town|Miles",
                 "Ashby|12", "[the site](https://example.com/road)", "The end."):
        assert want in out, (want, out)
    assert out.index("Chapter 1") < out.index("![a map](assets/") < out.index("Town|Miles"), out


def test_notes_body_is_footnotes():
    doc, out, ctx = read(book())
    assert "care.[^1]" in out and "note two[^2]" in out, out
    assert "[^1]: First note text." in out and "[^2]: Second note text." in out, out
    assert "Unused note." not in out and "# Notes" not in out and ctx.skipped["note"] == 1, (ctx.skipped, out)


def test_windows_1251_book():
    data = book(decl='<?xml version="1.0" encoding="windows-1251"?>\n',
                body="<body><section><p>Привет, мир.</p></section></body>").decode("utf-8")
    doc, out, _ = read(data.encode("cp1251"))
    assert "Привет, мир." in out, out


def test_missing_picture_is_counted():
    doc, out, ctx = read(book(binaries=False))
    assert ctx.skipped["image"] == 2 and not any(isinstance(b, Image) for b in doc.blocks), ctx.skipped


def test_fbz_and_zipped_fb2():
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("book/a.fb2", book())
    for name in ("a.fbz", "a.fb2"):
        doc, out, _ = read(buf.getvalue(), name)
        assert doc.title == "The Long Road" and "The end." in out, (name, out)


def test_not_a_book():
    for data in (b"<html><body>x</body></html>", b"\x00\x01", b'<?xml version="1.0"?><!DOCTYPE x><x/>'):
        try:
            read(data)
        except ReadError as e:
            assert e.kind == "damaged", e
        else:
            raise AssertionError(data)


def test_gate_converts_book_and_passes_other_text():
    os.environ["PHRO_READER_CACHE"] = str(tmp())
    o = gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(put(book()))}})
    assert o is not None and "The end." in Path(o["hookSpecificOutput"]["updatedInput"]["file_path"]).read_text(
        encoding="utf-8"), o
    assert gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(put(b"plain notes\n"))}}) is None


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

"""OneNote sections (.one): the same section written as a revision store file and in the alternative packaging reads
to the same Markdown: pages and subpages under their titles and dates, outlines in the order they sit on the page,
runs (bold, hyperlinks, hidden), paragraph styles, bulleted and numbered lists by indent, tables, images, note tags
and 8-bit text in its language's code page; damaged, encrypted and older files are reported.

Run: python -I -X utf8 tests/test_reader_one.py
"""
import struct
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import reader  # noqa: E402
from reader import markdown  # noqa: E402
from reader.limits import ReadError  # noqa: E402
from reader.model import Context  # noqa: E402
import one_fix as fix  # noqa: E402
import test_reader_odt as odt  # noqa: E402

ROOT, PAGE1, PAGE2 = (fix.guid(1), 1), (fix.guid(2), 1), (fix.guid(3), 1)


def u16(s) -> bytes:
    return fix.utf16(s)


def f32(x) -> int:
    return struct.unpack("<I", struct.pack("<f", x))[0]


class Space:
    def __init__(self, osid, n):
        self.osid, self.g, self.n, self.objects = osid, fix.guid(n), 0, []

    def add(self, jcid, props=(), data=None, ext=""):
        self.n += 1
        o = fix.Obj((self.g, self.n), jcid, props, data, ext)
        self.objects.append(o)
        return o.xg

    def style(self, name):
        return self.add(0x12004D, [(0x1C00345A, u16(name))])

    def text(self, s, style=None, runs=None, extra=()):
        props = [(0x1C001C22, u16(s))] + ([(0x2000342C, style)] if style else []) + list(extra)
        if runs:
            ends, fmts = runs
            props += [(0x1C001E12, struct.pack(f"<{len(ends)}I", *ends)),
                      (0x24001E13, [self.add(0x12004D, f) for f in fmts])]
        return self.add(0x6000E, props)

    def element(self, content, kids=(), lists=()):
        props = [(0x24001C1F, list(content))]
        if kids:
            props.append((0x24001C20, list(kids)))
        if lists:
            props.append((0x24001C26, list(lists)))
        return self.add(0x6000D, props)

    def para(self, s, **kw):
        return self.element([self.text(s, **kw)])

    def listed(self, s, fmt, kids=(), restart=None):
        props = [(0x1C001C1A, struct.pack("<H", len(fmt)) + fmt.encode("utf-16-le"))]
        if restart:
            props.append((0x14001CB7, restart))
        return self.element([self.text(s)], kids, [self.add(0x60012, props)])

    def outline(self, elements, y):
        return self.add(0x6000C, [(0x24001C20, list(elements)), (0x14001C14, f32(1.0)), (0x14001C15, f32(y))])

    def page(self, title, level, outlines):
        t = self.outline([self.element([self.text(title, extra=[(0x08001CB4, True)])]),
                          self.element([self.text("Monday, May 4, 2026 9:00 AM")])], 0)
        title_node = self.add(0x6002C, [(0x24001C20, [t])])
        page = self.add(0x6000B, [(0x24001D5F, [title_node]), (0x24001C20, list(outlines))])
        manifest = self.add(0x60037, [(0x24001C1F, [page])])
        meta = self.add(0x20030, [(0x14001DFF, level), (0x1C001CF3, u16(title))])
        return fix.Space(self.osid, {1: manifest, 2: meta}, self.objects)


def section() -> tuple:
    root = Space(ROOT, 1)
    series = root.add(0x60008, [(0x2C001D63, [PAGE1, PAGE2])])
    sec = root.add(0x60007, [(0x1C00349B, u16("My Notes")), (0x24001C20, [series])])
    first = Space(PAGE1, 2)
    p = first
    link = "﷟HYPERLINK \"https://example.com/x\"link"
    runs = ([6, 10, 10 + len(link)], [[], [(0x08001C04, True)], [(0x08001E14, True)], []])
    tag = p.add(0x120043, [(0x1C003468, u16("To Do"))])
    cell = lambda s: p.add(0x60024, [(0x24001C20, [p.para(s)])])
    table = p.add(0x60022, [(0x24001C20, [p.add(0x60023, [(0x24001C20, [cell("A1"), cell("B1")])]),
                                          p.add(0x60023, [(0x24001C20, [cell("A2"), cell("B2")])])])])
    picture = p.add(0x80039, data=odt.PNG, ext=".png")
    image = p.add(0x60011, [(0x20001C3F, picture), (0x1C001E58, u16("A logo"))])
    first_outline = p.outline([
        p.para("Plain bold" + link + ".", runs=runs),
        p.para("Sub heading", style=p.style("h2")),
        p.listed("Apple", "•", [p.listed("Seed", "◦")]),
        p.listed("One", "�\0."), p.listed("Two", "�\0."),
        p.listed("Four", "(�\x02)", restart=4),
        p.element([p.text("Finish", extra=[(0x40003489, [[(0x20003488, tag), (0x10003470, 1)]])])]),
        p.para("print(1)", style=p.style("code")),
        p.para("Quoted words", style=p.style("blockquote")),
        p.element([table]), p.element([image]),
        p.para("Shown secret", runs=([6], [[], [(0x08001E16, True)]])),
    ], 10.0)
    later = p.outline([p.para("Lower outline")], 50.0)
    one = p.page("First page", 1, [later, first_outline])
    second = Space(PAGE2, 3)
    s = second
    sub = second.page("Child page", 2, [s.outline([
        s.element([s.add(0x6000E, [(0x1C003498, "Привет".encode("cp1251")), (0x10001CFE, 0x419)])]),
        s.para("\U0001F600 ok", runs=([2], [[(0x08001C04, True)], []])),
    ], 1.0)])
    zero = fix.Space(ROOT, {1: sec}, root.objects)
    return [zero, one, sub], ROOT


def read(data):
    p = Path(tempfile.mkdtemp()) / "notes.one"
    p.write_bytes(data)
    ctx = Context()
    doc = reader.parse(p, ctx)
    return doc, markdown.render(doc, p.parent / "assets", False, ctx.skipped), ctx


def test_registered():
    assert reader.FORMATS["one"] == "one" and "one" in reader.BUILT


def test_both_encodings_read_the_same():
    spaces, root = section()
    doc, out, ctx = read(fix.native(spaces, root))
    doc2, out2, _ = read(fix.package(spaces, root))
    assert out == out2, (out, out2)
    assert doc.title == "My Notes", doc.title
    order = ["# First page", "Monday, May 4, 2026 9:00 AM", "Plain **bold**[link](https://example.com/x).",
             "### Sub heading", "- Apple", "  - Seed", "1. One", "2. Two", "(iv) Four", "[To Do: done] Finish",
             "print(1)", "> Quoted words", "A1", "B2", "![A logo](assets/", "Shown", "Lower outline",
             "## Child page", "Привет", "**\U0001F600** ok"]
    at = [out.find(w) for w in order]
    assert -1 not in at and at == sorted(at), (list(zip(order, at)), out)
    assert "HYPERLINK" not in out and "﷟" not in out and not ctx.skipped, (out, ctx.skipped)


def test_a_onenote_2007_section_reads_as_the_2010_one():
    spaces, root = section()
    for sp in spaces:
        sp.objects = [o for o in sp.objects if o.data is None]
    _, out, _ = read(fix.native(spaces, root))
    _, out2, _ = read(fix.native(spaces, root, v2007=True))
    assert "# First page" in out and "- Apple" in out and "Привет" in out, out
    assert out2 == out, (out, out2)


def test_a_onenote_2007_paragraph_keeps_its_8bit_text_in_its_language_code_page():
    spaces, root = section()
    for sp in spaces:
        sp.objects = [o for o in sp.objects if o.data is None]
        for o in sp.objects:
            if any(p == 0x1C003498 for p, _ in o.props):
                o.props = [(0x1C001C40, "한글 문단\v둘째 줄\r\0\0".encode("cp949")), (0x10001CFE, 0x412)]
    _, out, _ = read(fix.native(spaces, root, v2007=True))
    at = out.find("한글 문단")
    assert at >= 0 and "둘째 줄" in out[at:] and "\n" in out[at:out.find("둘째 줄")] and "\r" not in out, out


def test_a_transaction_log_in_fragments_with_room_left_over_reads_the_same():
    spaces, root = section()
    _, out, _ = read(fix.native(spaces, root))
    _, out2, _ = read(fix.native(spaces, root, office_log=True))
    assert out2 == out, (out, out2)


def test_damaged_encrypted_and_older_files():
    spaces, root = section()
    data = fix.native(spaces, root)
    for bad, kind in ((data[:600], "damaged"), (data[:-300], "damaged"),
                      (fix.package(spaces, root)[:400], "damaged"),
                      (data[:48] + bytes(16) + data[64:], "unsupported"),
                      (fix.native(spaces, root, encrypted=True), "encrypted")):
        try:
            read(bad)
        except ReadError as e:
            assert e.kind == kind, (kind, e)
        else:
            raise AssertionError(f"read a {kind} file")


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

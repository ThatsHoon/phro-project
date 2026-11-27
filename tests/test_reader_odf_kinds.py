"""OpenDocument kinds past odt, ods and odp: templates, master and web documents, drawings (odg), charts (odc), formulas
(.odf) and the flat XML files (fodt, fods, fodp, fodg) that hold a whole document in one office:document.

Run: python -I -X utf8 tests/test_reader_odf_kinds.py
"""
import base64
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import reader  # noqa: E402
from reader import gate, limits, markdown  # noqa: E402
from reader.limits import ReadError  # noqa: E402
from reader.model import Context, Image  # noqa: E402
import test_reader_ods_odp as odp  # noqa: E402
import test_reader_odt as odt  # noqa: E402
from reader_fix import make_zip  # noqa: E402

NS = odt.NS + (' xmlns:presentation="urn:oasis:names:tc:opendocument:xmlns:presentation:1.0"'
               ' xmlns:script="urn:oasis:names:tc:opendocument:xmlns:script:1.0"'
               ' xmlns:ooo="http://openoffice.org/2004/office"')
MIME = "application/vnd.oasis.opendocument."
NEW = ("ott", "ots", "otp", "odg", "otg", "odm", "oth", "odc", "otc", "odf", "fodt", "fods", "fodp", "fodg")


def tmp():
    return Path(tempfile.mkdtemp())


def read(path):
    ctx = Context()
    return reader.parse(Path(path), ctx), ctx


def md(path, hidden=False):
    doc, _ = read(path)
    return markdown.render(doc, tmp() / "assets", hidden)


def package(ext, kind, mime, body, auto="", masters="", extra=None, content=None):
    members = {
        "mimetype": MIME + (mime or ""),
        "content.xml": content or (f'<office:document-content {NS}><office:automatic-styles>{auto}'
                                   f'</office:automatic-styles><office:body><office:{kind}>{body}</office:{kind}>'
                                   '</office:body></office:document-content>'),
        "styles.xml": (f'<office:document-styles {NS}><office:master-styles>{masters}</office:master-styles>'
                       '</office:document-styles>'),
        "META-INF/manifest.xml": f'<manifest:manifest {NS}/>',
    }
    members.update(extra or {})
    if mime is None:
        del members["mimetype"]
    return make_zip(tmp() / f"a.{ext}", members)


def flat(ext, kind, mime, body, head="", auto="", masters=""):
    m = f' office:mimetype="{MIME}{mime}"' if mime else ""
    xml = (f'<?xml version="1.0" encoding="UTF-8"?>\n<office:document {NS} office:version="1.3"{m}>{head}'
           f'<office:automatic-styles>{auto}</office:automatic-styles>'
           f'<office:master-styles>{masters}</office:master-styles>'
           f'<office:body><office:{kind}>{body}</office:{kind}></office:body></office:document>')
    p = tmp() / f"a.{ext}"
    p.write_bytes(xml.encode("utf-8"))
    return p


def link(target, text):
    return f'<draw:a xlink:href="{target}">{odp.frame(text)}</draw:a>'


def test_registered():
    for ext in NEW:
        assert ext in reader.BUILT and reader.FORMATS[ext] == "odf", ext
    assert "otf" not in reader.FORMATS  # an OpenType font, not a formula template
    for ext, want in (("ott", "docx or pdf"), ("fodt", "docx or pdf"), ("odm", "docx or pdf"),
                      ("ots", "xlsx or pdf"), ("fods", "xlsx or pdf"), ("otp", "pptx or pdf"), ("fodp", "pptx or pdf")):
        assert gate.SAVE_AS[ext] == want, ext


def test_templates_and_master_documents_read_as_their_kind():
    out = md(package("ott", "text", "text-template", odt.P("템플릿 본문")))
    assert out == "템플릿 본문\n", out
    out = md(package("odm", "text", "text-master", odt.P("master body")))
    assert out == "master body\n", out
    out = md(package("ots", "spreadsheet", "spreadsheet-template",
                     odp.sheet("S1", [odp.row(odp.c("a"), odp.c("b"))])))
    assert "## Sheet: S1" in out and "a|b" in out, out
    out = md(package("otp", "presentation", "presentation-template", odp.page("p1", odp.frame("Agenda", cls="title"))))
    assert out.startswith("## Slide 1: Agenda"), out


def test_a_template_of_styles_alone_reads_its_title_and_page_styles():
    meta = (f'<office:document-meta {NS}><office:meta><dc:title>Modern</dc:title></office:meta>'
            '</office:document-meta>')
    masters = ('<style:master-page style:name="Standard"><style:header>' + odt.P("머리말")
               + '</style:header></style:master-page>')
    p = package("ott", "text", "text-template", "", masters=masters, extra={"meta.xml": meta})
    with __import__("zipfile").ZipFile(p) as z:
        members = {n: z.read(n) for n in z.namelist() if n != "content.xml"}
    p = make_zip(tmp() / "a.ott", members)
    doc, ctx = read(p)
    assert doc.title == "Modern" and doc.headers == ["머리말"] and not doc.blocks and not ctx.skipped, (doc, ctx)
    for kind, mime in (("spreadsheet", "spreadsheet-template"), ("presentation", "presentation-template"),
                       ("drawing", "graphics-template")):
        members["mimetype"] = MIME + mime
        doc, ctx = read(make_zip(tmp() / "a.ott", members))
        assert not doc.blocks and not doc.headers and not ctx.skipped, (kind, doc, ctx)
    for mime in (MIME + "chart", MIME + "formula", "text/plain"):
        members["mimetype"] = mime
        try:
            read(make_zip(tmp() / "a.ott", members))
        except ReadError as e:
            assert e.kind == "damaged", e
        else:
            raise AssertionError(mime)
    del members["mimetype"]
    try:
        read(make_zip(tmp() / "a.ott", members))
    except ReadError as e:
        assert e.kind == "damaged", e
    else:
        raise AssertionError("no mimetype")


def test_drawing_pages_are_pages():
    body = (odp.page("page1", odp.frame("첫 장"), link("#Flow", "go"))
            + odp.page("Flow", odp.frame("Box A", "1cm", "1cm"), odp.frame("Box B", "1cm", "5cm")))
    out = md(package("odg", "drawing", "graphics", body))
    assert "## Page 1\n" in out and "## Page 2: Flow\n" in out and "Slide" not in out, out
    assert "첫 장" in out and "Box A" in out and out.index("Box A") < out.index("Box B"), out
    assert "go (→ Page 2)" in out, out
    out = md(package("otg", "drawing", "graphics-template", odp.page("page1", odp.frame("template page"))))
    assert out == "## Page 1\n\ntemplate page\n", out


def test_the_body_a_package_holds_wins_over_its_mimetype():
    assert md(package("odc", "text", "chart", odt.P("chart mime, text body"))) == "chart mime, text body\n"
    out = md(package("odt", "spreadsheet", "text", odp.sheet("S1", [odp.row(odp.c("x"), odp.c("y"))])))
    assert "## Sheet: S1" in out and "x|y" in out, out
    out = md(package("odp", "drawing", "presentation", odp.page("page1", odp.frame("drawn"))))
    assert out == "## Page 1\n\ndrawn\n", out


def test_drawing_without_mimetype_is_known_by_its_body():
    out = md(package("odg", "drawing", None, odp.page("page1", odp.frame("no mime"))))
    assert out == "## Page 1\n\nno mime\n", out


def test_drawing_master_shapes_are_written_once_for_every_page():
    masters = '<style:master-page style:name="M">' + odp.frame("LOGO") + '</style:master-page>'
    body = odp.page("page1", odp.frame("one"), master="M") + odp.page("page2", odp.frame("two"), master="M")
    out = md(package("odg", "drawing", "graphics", body, masters=masters))
    assert out.count("LOGO") == 1 and "## On every page" in out and "slide" not in out.lower(), out
    body += odp.page("page3", odp.frame("three"))
    masters += '<style:master-page style:name="N"/>'
    out = md(package("odg", "drawing", "graphics", body, masters=masters))
    assert "## On pages 1-2" in out, out


def test_chart_document():
    out = md(package("odc", None, "chart", None, content=odt.chart_xml()))
    assert "Chart: column — 매출" in out and "\n연도|값\n" in out and "\n2025|3\n" in out, out
    out = md(package("otc", None, "chart-template", None, content=odt.chart_xml(title="틀")))
    assert "Chart: column — 틀" in out, out


def test_formula_document():
    math = (f'<math:math {NS}><math:semantics><math:mi>E</math:mi>'
            '<math:annotation math:encoding="StarMath 5.0">E = mc^2</math:annotation></math:semantics></math:math>')
    assert md(package("odf", None, "formula", None, content=math)) == "$$E = mc^2$$\n"
    assert md(package("odf", None, None, None, content=math)) == "$$E = mc^2$$\n"
    assert md(package("odf", None, "text", None, content=math)) == "$$E = mc^2$$\n"
    wrapped = f'<office:document-content {NS}><office:body><office:formula>{math}</office:formula></office:body>'
    assert md(package("odf", None, "formula", None, content=wrapped + "</office:document-content>")) == "$$E = mc^2$$\n"
    empty = f'<office:document-content {NS}><office:body><office:formula/></office:body></office:document-content>'
    try:
        read(package("odf", None, "formula", None, content=empty))
    except ReadError as e:
        assert e.kind == "damaged", e
    else:
        raise AssertionError("empty formula")


def test_an_opendocument_with_neither_body_nor_formula_is_damaged():
    content = f'<office:document-content {NS}><office:body><office:database/></office:body></office:document-content>'
    for mime in ("database", None):
        try:
            read(package("odf", None, mime, None, content=content))
        except ReadError as e:
            assert e.kind == "damaged", e
        else:
            raise AssertionError(mime)


def test_a_drawing_object_in_a_text_is_read_whole():
    sub = (f'<office:document-content {NS}><office:body><office:drawing>'
           + odp.page("page1", odp.frame("INNER DRAW")) + '</office:drawing></office:body></office:document-content>')
    p = odt.odt_doc(odt.P("host") + odt.frame('<draw:object xlink:href="./Object 1"/>'),
                    extra={"Object 1/content.xml": sub})
    doc, ctx = read(p)
    out = markdown.render(doc, tmp() / "assets", False)
    assert "> Embedded OpenDocument drawing" in out and "> INNER DRAW" in out and not ctx.skipped, (out, ctx.skipped)


# ---- flat XML
def test_flat_text_with_meta_styles_and_footer():
    head = '<office:meta><dc:title>평면 문서</dc:title></office:meta>'
    auto = ('<style:style style:name="T1" style:family="text"><style:text-properties fo:font-weight="bold"/>'
            '</style:style>')
    masters = ('<style:master-page style:name="Standard"><style:footer>' + odt.P("쪽 아래")
               + '</style:footer></style:master-page>')
    body = (odt.P('<text:span text:style-name="T1">굵게</text:span> 보통')
            + '<text:h text:outline-level="1">제목</text:h>')
    doc, ctx = read(flat("fodt", "text", "text", body, head, auto, masters))
    out = markdown.render(doc, tmp() / "assets", False)
    assert doc.title == "평면 문서" and "**굵게** 보통" in out and "# 제목" in out, out
    assert "쪽 아래" in out, out
    assert not ctx.skipped, ctx.skipped


def test_flat_sheet_slides_and_drawing():
    out = md(flat("fods", "spreadsheet", "spreadsheet", odp.sheet("S1", [odp.row(odp.c("x"), odp.c("y"))])))
    assert "## Sheet: S1" in out and "x|y" in out, out
    masters = '<style:master-page style:name="M">' + odp.frame("FOOT") + '</style:master-page>'
    body = (odp.page("p1", odp.frame("Agenda", cls="title"), master="M")
            + odp.page("p2", odp.frame("Next", cls="title"), master="M"))
    out = md(flat("fodp", "presentation", "presentation", body, masters=masters))
    assert "## Slide 1: Agenda" in out and "## Slide 2: Next" in out and out.count("FOOT") == 1, out
    out = md(flat("fodg", "drawing", "graphics", odp.page("page1", odp.frame("평면 그림"))))
    assert out == "## Page 1\n\n평면 그림\n", out


def test_flat_kind_from_its_body_without_mimetype():
    assert md(flat("fodt", "text", None, odt.P("no mime"))) == "no mime\n"


def test_flat_inline_picture():
    data = base64.encodebytes(odt.PNG).decode()
    pic = odt.frame(f'<draw:image draw:mime-type="image/png"><office:binary-data>\n{data}  </office:binary-data>'
                    '</draw:image><svg:title>그림</svg:title>')
    doc, ctx = read(flat("fodt", "text", "text", odt.P(pic)))
    img = [b for b in doc.blocks if isinstance(b, Image)]
    assert len(img) == 1 and img[0].data == odt.PNG and img[0].alt == "그림" and not ctx.skipped, (doc.blocks, ctx)
    broken = odt.frame('<draw:image><office:binary-data>QUJD@REVG</office:binary-data></draw:image>')
    empty = odt.frame('<draw:image><office:binary-data>  </office:binary-data></draw:image>')
    outside = odt.frame('<draw:image xlink:href="Pictures/a.png"/>')
    doc, ctx = read(flat("fodt", "text", "text", odt.P(broken) + odt.P(empty) + odt.P(outside)))
    assert not [b for b in doc.blocks if isinstance(b, Image)] and ctx.skipped == {"image": 3}, (doc.blocks, ctx)


def test_package_inline_picture():
    data = base64.b64encode(odt.PNG).decode()
    pic = odt.frame(f'<draw:image><office:binary-data>{data}</office:binary-data></draw:image>')
    assert md(odt.odt_doc(odt.P(pic))) == "![](assets/img-001.png)\n"


def scripts(*libs):
    return ('<office:scripts><office:script script:language="ooo:Basic"><ooo:libraries>' + "".join(libs)
            + '</ooo:libraries></office:script><office:script script:language="ooo:Python"/></office:scripts>')


def lib(name, *modules, protected=False):
    mods = "".join(f'<ooo:module ooo:name="{m}"><ooo:source-code>{src}</ooo:source-code></ooo:module>'
                   for m, src in modules)
    p = ' ooo:passwordprotected="true"' if protected else ""
    return f'<ooo:library-embedded ooo:name="{name}"{p}>{mods}</ooo:library-embedded>'


def test_flat_basic_modules():
    head = scripts(lib("Standard", ("Module1", "Sub Main\n  Shell(&quot;calc.exe&quot;)\nEnd Sub\n"),
                       ("Blank", "REM  *****  BASIC  *****\n\nSub Main\n\nEnd Sub\n"), ("Empty", "  ")),
                   lib("Tools", ("Helper", "Function F()\nEnd Function")),
                   lib("Secret", ("Hidden", "Sub X\nEnd Sub"), protected=True),
                   '<ooo:library-linked ooo:name="Ext" xlink:href="file:///x.xlb"/>')
    doc, ctx = read(flat("fodt", "text", "text", odt.P("body"), head))
    got = doc.meta["scripts"]
    assert got == [("Module1", "Basic module, library Standard", 'Sub Main\n  Shell("calc.exe")\nEnd Sub', "bas"),
                   ("Helper", "Basic module, library Tools", "Function F()\nEnd Function", "bas")], got
    assert ctx.skipped == {"script_locked": 1, "linked_basic": 1}, ctx.skipped
    out = md(flat("fodt", "text", "text", odt.P("body"), head))
    assert out == ("Document scripts (source in assets/scripts/): Module1.bas (Basic module, library Standard, "
                   "3 lines); Helper.bas (Basic module, library Tools, 2 lines)\n\nbody\n"), out


def test_flat_basic_past_the_script_room_is_counted():
    from reader import limits
    head = scripts(lib("Standard", ("A", "Sub A\nEnd Sub"), ("B", "x" * 64)))
    old = limits.SCRIPT_BYTES
    limits.SCRIPT_BYTES = 20
    try:
        doc, ctx = read(flat("fodt", "text", "text", odt.P("body"), head))
    finally:
        limits.SCRIPT_BYTES = old
    assert [s[0] for s in doc.meta["scripts"]] == ["A"] and ctx.skipped == {"script": 1}, (doc.meta, ctx.skipped)


def test_flat_inline_objects():
    inner = (f'<office:document office:mimetype="{MIME}text"><office:body><office:text>' + odt.P("INNER FLAT")
             + '</office:text></office:body></office:document>')
    chart = odt.chart_xml().replace("office:document-content", "office:document").replace(f" {odt.NS} ", " ")
    math = ('<math:math><math:semantics><math:mi>a</math:mi>'
            '<math:annotation math:encoding="StarMath 5.0">a over b</math:annotation></math:semantics></math:math>')
    body = (odt.P("host") + odt.frame(f"<draw:object>{inner}</draw:object>")
            + odt.frame(f"<draw:object>{chart}</draw:object>") + odt.frame(f"<draw:object>{math}</draw:object>"))
    doc, ctx = read(flat("fodt", "text", "text", body))
    out = markdown.render(doc, tmp() / "assets", False)
    assert "> Embedded OpenDocument text\n>\n> INNER FLAT" in out, out
    assert "Chart: column — 매출" in out and "$$a over b$$" in out and not ctx.skipped, (out, ctx.skipped)


def test_held_objects_past_the_object_cap_are_counted():
    math = ('<draw:object><math:math><math:semantics><math:mi>{0}</math:mi><math:annotation math:encoding="StarMath 5.0">'
            '{0}</math:annotation></math:semantics></math:math></draw:object>')
    old = limits.EMBED_OBJECTS
    limits.EMBED_OBJECTS = 1
    try:
        doc, ctx = read(flat("fodt", "text", "text", odt.frame(math.format("p")) + odt.frame(math.format("q"))))
    finally:
        limits.EMBED_OBJECTS = old
    out = markdown.render(doc, tmp() / "assets", False)
    assert "$$p$$" in out and "$$q$$" not in out and ctx.skipped == {"object": 1}, (out, ctx.skipped)


def test_documents_nested_past_the_depth_are_counted():
    inner = ""
    for level in range(limits.EMBED_DEPTH + 1, 0, -1):
        held = odt.frame(f"<draw:object>{inner}</draw:object>") if inner else ""
        inner = (f'<office:document office:mimetype="{MIME}text"><office:body><office:text>'
                 + odt.P(f"L{level}") + held + '</office:text></office:body></office:document>')
    doc, ctx = read(flat("fodt", "text", "text", odt.P("L0") + odt.frame(f"<draw:object>{inner}</draw:object>")))
    out = markdown.render(doc, tmp() / "assets", False)
    assert all(f"L{n}" in out for n in range(limits.EMBED_DEPTH + 1)), out
    assert f"L{limits.EMBED_DEPTH + 1}" not in out and ctx.skipped == {"object": 1}, (out, ctx.skipped)


def test_broken_flat_files_are_damaged():
    p = tmp() / "a.fodt"
    for data in (b"<office:document", b"", b"\xef\xbb\xbf<?xml version='1.0'?><html><body/></html>",
                 f'<office:document {NS}><office:body/></office:document>'.encode()):
        p.write_bytes(data)
        try:
            read(p)
        except ReadError as e:
            assert e.kind == "damaged", (data, e)
        else:
            raise AssertionError(data)


def test_an_sqlite_database_under_a_document_extension_is_unsupported():
    for name in ("a.otc", "a.docx", "a.one"):
        p = tmp() / name
        p.write_bytes(b"SQLite format 3\x00" + bytes(84))
        try:
            read(p)
        except ReadError as e:
            assert (e.kind, e.detail) == ("unsupported", "an SQLite database, not a document"), (name, e)
        else:
            raise AssertionError(name)


def test_a_picture_or_a_program_under_a_document_extension_is_unsupported():
    jpeg = b"\xff\xd8\xff\xe0\x00\x10JFIF\x00" + bytes(80)
    program = b"MZ\x90\x00\x03\x00\x00\x00\x04\x00" + bytes(80)
    for name, data, what in (("a.pdf", jpeg, "a JPEG picture"), ("a.docx", jpeg, "a JPEG picture"),
                             ("a.odf", program, "a Windows program (an MZ executable)"),
                             ("a.doc", program, "a Windows program (an MZ executable)"),
                             ("a.rtf", b"DCS\x01\x01\x00\x00\x00" + bytes(16),
                              "a file compressed in the Windows component store (WinSxS)"),
                             ("a.wmz", b"\x28\x9c\xd0\xbbPA31" + bytes(40),
                              "a Windows update delta (a patch against another file)")):
        p = tmp() / name
        p.write_bytes(data)
        try:
            read(p)
        except ReadError as e:
            assert (e.kind, e.detail) == ("unsupported", what + ", not a document"), (name, e)
        else:
            raise AssertionError(name)


def test_an_office_lock_file_is_unsupported():
    name = "user"
    word = bytes([len(name)]) + name.encode().ljust(53, b"\0") + bytes([len(name), 0]) + name.encode("utf-16-le")
    excel = bytes([len(name)]) + name.encode().ljust(54, b" ") + bytes([len(name), 0]) + name.encode("utf-16-le")
    for ext, lock in (("docx", word.ljust(162, b"\0")), ("xlsx", excel.ljust(165, b" ")), ("pptx", excel),
                      ("dotm", word)):
        p = tmp() / f"~$report.{ext}"
        p.write_bytes(lock)
        try:
            read(p)
        except ReadError as e:
            assert (e.kind, e.detail) == ("unsupported", "an Office lock file (who has the document open)"), (ext, e)
        else:
            raise AssertionError(ext)


def test_flat_file_with_a_doctype_is_refused():
    p = tmp() / "a.fodt"
    p.write_bytes(b'<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "b">]><office:document/>')
    try:
        read(p)
    except ReadError as e:
        assert e.kind == "damaged", e
    else:
        raise AssertionError("doctype")


def test_gate_converts_flat_files_and_passes_other_text():
    import os
    os.environ["PHRO_READER_CACHE"] = str(tmp())
    for ext, kind, body in (("fodt", "text", odt.P("flat words")),
                            ("fodg", "drawing", odp.page("p", odp.frame("flat words")))):
        o = gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(flat(ext, kind, None, body))}})
        assert o is not None and "flat words" in Path(o["hookSpecificOutput"]["updatedInput"]["file_path"]).read_text(
            encoding="utf-8"), (ext, o)
    for ext in ("fodt", "fods", "fodp", "fodg"):
        p = tmp() / f"notes.{ext}"
        p.write_bytes(b"<document>plain notes</document>\n")
        assert gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(p)}}) is None, ext


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

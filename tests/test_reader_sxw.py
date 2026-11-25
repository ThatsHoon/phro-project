"""OpenOffice.org 1.x XML files (sxw, stw, sxg, sxc, stc, sxi, sti, sxd, std, sxm): each reads as the OpenDocument
file it became. Every test writes one document twice, in the 1.x vocabulary and in OpenDocument's, and the two must
read the same.

Run: python -I -X utf8 tests/test_reader_sxw.py
"""
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import reader  # noqa: E402
from reader import embedded, gate, markdown  # noqa: E402
from reader.formats import sheet_grid  # noqa: E402
from reader.limits import ReadError  # noqa: E402
from reader.model import Context  # noqa: E402
import test_reader_odf_macros as macros  # noqa: E402
import test_reader_odt as odt  # noqa: E402
from reader_fix import make_zip  # noqa: E402

OOO = "http://openoffice.org/2000/"
NS = " ".join(f'xmlns:{p}="{OOO}{u}"' for p, u in (
    ("office", "office"), ("style", "style"), ("text", "text"), ("table", "table"), ("draw", "drawing"),
    ("meta", "meta"), ("number", "datastyle"), ("chart", "chart"), ("presentation", "presentation"),
    ("dr3d", "dr3d"), ("form", "form"), ("script", "script"))) + (
    ' xmlns:fo="http://www.w3.org/1999/XSL/Format" xmlns:svg="http://www.w3.org/2000/svg"'
    ' xmlns:xlink="http://www.w3.org/1999/xlink" xmlns:dc="http://purl.org/dc/elements/1.1/"'
    ' xmlns:math="http://www.w3.org/1998/Math/MathML"')
ODF_NS = odt.NS + (' xmlns:presentation="urn:oasis:names:tc:opendocument:xmlns:presentation:1.0"'
                   ' xmlns:meta="urn:oasis:names:tc:opendocument:xmlns:meta:1.0"')
MIME = "application/vnd.sun.xml."
MANIFEST = '<manifest:manifest xmlns:manifest="http://openoffice.org/2001/manifest"/>'
SAVE = {"sxw": "docx or pdf", "stw": "docx or pdf", "sxg": "docx or pdf", "sxc": "xlsx or pdf", "stc": "xlsx or pdf",
        "sxi": "pptx or pdf", "sti": "pptx or pdf", "sxd": None, "std": None, "sxm": None}


def tmp():
    return Path(tempfile.mkdtemp())


def legacy(ext, cls, body, auto="", masters="", extra=None, mime="writer"):
    """A 1.x package: office:class names the kind (none when `cls` is None) and office:body holds the content."""
    c = f' office:class="{cls}"' if cls is not None else ""
    members = {
        "mimetype": MIME + mime,
        "content.xml": (f'<office:document-content {NS}{c} office:version="1.0"><office:automatic-styles>{auto}'
                        f'</office:automatic-styles><office:body>{body}</office:body></office:document-content>'),
        "styles.xml": (f'<office:document-styles {NS} office:version="1.0"><office:master-styles>{masters}'
                       '</office:master-styles></office:document-styles>'),
        "META-INF/manifest.xml": MANIFEST,
    }
    members.update(extra or {})
    return make_zip(tmp() / f"a.{ext}", members)


def opendocument(ext, kind, body, auto="", masters="", extra=None):
    members = {
        "mimetype": "application/vnd.oasis.opendocument." + {"drawing": "graphics"}.get(kind, kind),
        "content.xml": (f'<office:document-content {ODF_NS}><office:automatic-styles>{auto}</office:automatic-styles>'
                        f'<office:body><office:{kind}>{body}</office:{kind}></office:body></office:document-content>'),
        "styles.xml": (f'<office:document-styles {ODF_NS}><office:master-styles>{masters}</office:master-styles>'
                       '</office:document-styles>'),
        "META-INF/manifest.xml": f'<manifest:manifest {ODF_NS}/>',
    }
    members.update(extra or {})
    return make_zip(tmp() / f"a.{ext}", members)


def read(path):
    ctx = Context()
    return reader.parse(Path(path), ctx), ctx


def md(path, hidden=False, assets=None):
    doc, ctx = read(path)
    return markdown.render(doc, assets or tmp() / "assets", hidden, ctx.skipped)


def same(old, new, hidden=False):
    """The 1.x file's Markdown, which must be the OpenDocument file's, images written to the same folder."""
    assets = tmp() / "assets"
    a, b = md(old, hidden, assets), md(new, hidden, assets)
    assert a == b, (a, b)
    return a


def test_registered():
    for ext, save in SAVE.items():
        assert ext in reader.BUILT and reader.FORMATS[ext] == "odf", ext
        assert gate.SAVE_AS.get(ext) == save, ext


AUTO = ('<style:style style:name="T1" style:family="text"><style:properties fo:font-weight="bold"/></style:style>'
        '<text:list-style style:name="L1"><text:list-level-style-number text:level="1" style:num-suffix="." '
        'style:num-format="1"><style:properties text:min-label-width="0.5cm"/></text:list-level-style-number>'
        '</text:list-style><text:list-style style:name="L2"><text:list-level-style-bullet text:level="1" '
        'text:bullet-char="*"/></text:list-style>')


def test_writer_text():
    """A heading's text:level is its outline level, text:tab-stop a tab, an ordered or unordered list a text:list,
    a footnote or endnote a text:note, and a comment's office:author its dc:creator."""
    old = ('<text:sequence-decls/><text:h text:level="2">제목</text:h>'
           '<text:p>앞 <text:span text:style-name="T1">굵게</text:span><text:tab-stop/>탭<text:s text:c="2"/>끝'
           '<text:line-break/>다음 <text:a xlink:type="simple" xlink:href="http://example.com/">링크</text:a></text:p>'
           '<text:ordered-list text:style-name="L1"><text:list-item><text:p>하나</text:p></text:list-item>'
           '<text:list-item><text:p>둘</text:p></text:list-item></text:ordered-list>'
           '<text:unordered-list text:style-name="L2"><text:list-item><text:p>점</text:p></text:list-item>'
           '</text:unordered-list>'
           '<table:table table:name="T"><table:table-column/><table:table-row><table:table-cell table:value-type='
           '"string"><text:p>칸</text:p></table:table-cell><table:table-cell table:value-type="float" '
           'table:value="2"><text:p>2</text:p></table:table-cell><table:table-cell><table:sub-table><table:table-row>'
           '<table:table-cell><text:p>안쪽</text:p></table:table-cell></table:table-row></table:sub-table>'
           '</table:table-cell></table:table-row></table:table>'
           '<text:p>주석<text:footnote text:id="ftn1"><text:footnote-citation>1</text:footnote-citation>'
           '<text:footnote-body><text:p>각주 내용</text:p></text:footnote-body></text:footnote> 미주<text:endnote '
           'text:id="edn1"><text:endnote-citation>i</text:endnote-citation><text:endnote-body><text:p>미주 내용</text:p>'
           '</text:endnote-body></text:endnote></text:p>'
           '<text:p>메모<office:annotation office:author="Kim" office:create-date="2004-01-01"><text:p>검토</text:p>'
           '</office:annotation></text:p>')
    new = ('<text:sequence-decls/><text:h text:outline-level="2">제목</text:h>'
           '<text:p>앞 <text:span text:style-name="T1">굵게</text:span><text:tab/>탭<text:s text:c="2"/>끝'
           '<text:line-break/>다음 <text:a xlink:type="simple" xlink:href="http://example.com/">링크</text:a></text:p>'
           '<text:list text:style-name="L1"><text:list-item><text:p>하나</text:p></text:list-item>'
           '<text:list-item><text:p>둘</text:p></text:list-item></text:list>'
           '<text:list text:style-name="L2"><text:list-item><text:p>점</text:p></text:list-item></text:list>'
           '<table:table table:name="T"><table:table-column/><table:table-row><table:table-cell office:value-type='
           '"string"><text:p>칸</text:p></table:table-cell><table:table-cell office:value-type="float" '
           'office:value="2"><text:p>2</text:p></table:table-cell><table:table-cell><table:table><table:table-row>'
           '<table:table-cell><text:p>안쪽</text:p></table:table-cell></table:table-row></table:table>'
           '</table:table-cell></table:table-row></table:table>'
           '<text:p>주석<text:note text:id="ftn1" text:note-class="footnote"><text:note-citation>1</text:note-citation>'
           '<text:note-body><text:p>각주 내용</text:p></text:note-body></text:note> 미주<text:note text:id="edn1" '
           'text:note-class="endnote"><text:note-citation>i</text:note-citation><text:note-body><text:p>미주 내용'
           '</text:p></text:note-body></text:note></text:p>'
           '<text:p>메모<office:annotation><dc:creator>Kim</dc:creator><dc:date>2004-01-01</dc:date>'
           '<text:p>검토</text:p></office:annotation></text:p>')
    new_auto = AUTO.replace("<style:properties fo:", "<style:text-properties fo:").replace(
        "<style:properties text:", "<style:list-level-properties text:")
    out = same(legacy("sxw", "text", old, AUTO), opendocument("odt", "text", new, new_auto))
    doc, _ = read(legacy("sxw", "text", old, AUTO))
    assert set(doc.notes) == {"fn-1", "en-1", "cm-1"}, doc.notes
    assert md(legacy("sxw", "text", '<text:h>단계 없음</text:h><text:h text:level="3">셋</text:h>')) == (
        "# 단계 없음\n\n### 셋\n")
    for want in ("## 제목", "앞 **굵게**\t탭", "다음 [링크](http://example.com/)", "1. 하나", "2. 둘", "- 점", "칸|2|", "안쪽",
                 "각주 내용", "미주 내용", "Comment by Kim: 검토"):
        assert want in out, (want, out)


def chart(old):
    """A bar chart whose style lays its bars across, in the 1.x vocabulary or in OpenDocument's."""
    props = "properties" if old else "chart-properties"
    head = f'{NS} office:class="chart"' if old else ODF_NS
    cell = "<table:table-cell><text:p>{}</text:p></table:table-cell>"
    cells = "".join("<table:table-row>" + "".join(cell.format(v) for v in r) + "</table:table-row>"
                    for r in (("연도", "값"), ("2025", "3")))
    inner = ('<chart:chart chart:class="chart:bar"><chart:title><text:p>매출</text:p></chart:title><chart:plot-area '
             f'chart:style-name="ch1"/><table:table>{cells}</table:table></chart:chart>')
    return (f'<office:document-content {head}><office:automatic-styles><style:style style:name="ch1" '
            f'style:family="chart"><style:{props} chart:vertical="true"/></style:style></office:automatic-styles>'
            f'<office:body>{inner if old else "<office:chart>" + inner + "</office:chart>"}</office:body>'
            '</office:document-content>')


def test_frames_images_and_objects():
    """An image, text box or object outside a draw:frame is framed with the position, size and name it carries, its
    description going with them; a package-internal link loses the `#` 1.x opens it with."""
    pic = {"Pictures/a.png": odt.PNG}
    old = ('<draw:text-box draw:name="f1" text:anchor-type="page" svg:width="3cm"><text:p>상자 글</text:p>'
           '<text:p><draw:image xlink:href="#Pictures/a.png" svg:width="1cm"/></text:p></draw:text-box>'
           '<text:p>그림 앞<draw:image draw:name="g1" text:anchor-type="as-char" svg:width="1cm" svg:height="1cm" '
           'xlink:href="#Pictures/a.png" xlink:type="simple"><svg:desc>로고</svg:desc></draw:image>뒤</text:p>'
           '<text:p><draw:a xlink:href="http://example.com/"><draw:image xlink:href="#Pictures/a.png"/></draw:a>'
           '</text:p>'
           '<text:p><draw:object draw:name="Object1" xlink:href="#./Object 1"/></text:p>')
    new = ('<draw:frame draw:name="f1" text:anchor-type="page" svg:width="3cm"><draw:text-box><text:p>상자 글</text:p>'
           '<text:p><draw:frame svg:width="1cm"><draw:image xlink:href="Pictures/a.png"/></draw:frame></text:p>'
           '</draw:text-box></draw:frame>'
           '<text:p>그림 앞<draw:frame draw:name="g1" text:anchor-type="as-char" svg:width="1cm" svg:height="1cm">'
           '<draw:image xlink:href="Pictures/a.png" xlink:type="simple"/><svg:desc>로고</svg:desc></draw:frame>뒤</text:p>'
           '<text:p><draw:a xlink:href="http://example.com/"><draw:frame><draw:image xlink:href="Pictures/a.png"/>'
           '</draw:frame></draw:a></text:p>'
           '<text:p><draw:frame draw:name="Object1"><draw:object xlink:href="./Object 1"/></draw:frame></text:p>')
    out = same(legacy("sxw", "text", old, extra={**pic, "Object 1/content.xml": chart(True)}),
               opendocument("odt", "text", new, extra={**pic, "Object 1/content.xml": chart(False)}))
    assert out.count("](") >= 3 and "로고" in out and "상자 글" in out and "뒤" in out, out
    assert "Chart: bar — 매출" in out and "\n2025|3\n" in out and "could not read" not in out, out


def test_tracked_changes():
    """An insertion's or deletion's office:chg-author and office:chg-date-time are its office:change-info."""
    region = ('<text:tracked-changes><text:changed-region text:id="c1"><text:insertion office:chg-author="Lee" '
              'office:chg-date-time="2004-01-01T00:00:00"/></text:changed-region><text:changed-region text:id="c2">'
              '<text:deletion office:chg-author="Park" office:chg-date-time="2004-01-02T00:00:00"><text:p>지운 글'
              '</text:p></text:deletion></text:changed-region></text:tracked-changes>')
    info = ('<office:change-info><dc:creator>{}</dc:creator><dc:date>{}</dc:date></office:change-info>')
    region_new = ('<text:tracked-changes><text:changed-region text:id="c1"><text:insertion>'
                  + info.format("Lee", "2004-01-01T00:00:00") + '</text:insertion></text:changed-region>'
                  '<text:changed-region text:id="c2"><text:deletion>' + info.format("Park", "2004-01-02T00:00:00")
                  + '<text:p>지운 글</text:p></text:deletion></text:changed-region></text:tracked-changes>')
    body = ('<text:p>원래 <text:change-start text:change-id="c1"/>넣은 글<text:change-end text:change-id="c1"/> 그리고'
            '<text:change text:change-id="c2"/></text:p>')
    for hidden in (False, True):
        out = same(legacy("sxw", "text", region + body), opendocument("odt", "text", region_new + body), hidden)
        assert "넣은 글" in out and ("Park" in out and "Lee" in out) == hidden, out


def test_meta_and_page_headers():
    """meta:keywords holds the keywords; a master page's header reads as OpenDocument's."""
    meta = ('<office:document-meta {}><office:meta><meta:generator>OpenOffice.org 1.1.5</meta:generator>'
            '<dc:title>임대</dc:title><dc:subject>4호</dc:subject><meta:initial-creator>Kim</meta:initial-creator>'
            '<dc:creator>Lee</dc:creator><meta:creation-date>2004-03-05T10:30:00</meta:creation-date>'
            '<dc:date>2004-04-01T08:00:00</dc:date>{}<meta:user-defined meta:name="Client">Hanbit</meta:user-defined>'
            '</office:meta></office:document-meta>')
    words = '<meta:keyword>lease</meta:keyword><meta:keyword>rent</meta:keyword>'
    masters = ('<style:master-page style:name="Standard" style:{}-name="pm1"><style:header><text:p>쪽 머리</text:p>'
               '</style:header></style:master-page>')
    old = meta.format(NS + ' office:version="1.0"', f"<meta:keywords>{words}</meta:keywords>")
    out = same(legacy("sxw", "text", "<text:p>body</text:p>", masters=masters.format("page-master"),
                      extra={"meta.xml": old}),
               opendocument("odt", "text", "<text:p>body</text:p>", masters=masters.format("page-layout"),
                            extra={"meta.xml": meta.format(ODF_NS, words)}))
    assert out.startswith("Properties: subject: 4호; author: Kim; last author: Lee; created: 2004-03-05 10:30; "
                          "modified: 2004-04-01 08:00; keywords: lease, rent; Client: Hanbit\n"), out
    assert "쪽 머리" in out and "# 임대" in out and out.endswith("body\n"), out
    assert md(legacy("sxw", "text", "<text:p>body</text:p>")) == "body\n"


def test_spreadsheet():
    """A cell's table:value-type and table:value are its office: ones, and a formula without a namespace prefix reads
    as an OpenFormula."""
    def sheets(ns, of, note):
        return (f'<table:table table:name="S1"><table:table-row><table:table-cell {ns}:value-type="float" '
                f'{ns}:value="1"><text:p>1</text:p></table:table-cell><table:table-cell {ns}:value-type="float" '
                f'{ns}:value="3" table:formula="{of}=SUM([.A1];2)"><text:p>3</text:p></table:table-cell>'
                f'<table:table-cell>{note}<text:p>메모 칸</text:p></table:table-cell></table:table-row></table:table>'
                '<table:table table:name="S2"><table:table-row><table:table-cell table:number-columns-spanned="2">'
                '<text:p>합침</text:p></table:table-cell><table:covered-table-cell/></table:table-row></table:table>')
    old = sheets("table", "", '<office:annotation office:author="Kim"><text:p>셀 메모</text:p></office:annotation>')
    new = sheets("office", "of:", '<office:annotation><dc:creator>Kim</dc:creator><text:p>셀 메모</text:p>'
                                  '</office:annotation>')
    out = same(legacy("sxc", "spreadsheet", old, mime="calc"), opendocument("ods", "spreadsheet", new))
    for want in ("## Sheet: S1", "## Sheet: S2", "=SUM(A1,2)", "셀 메모", "Kim", "합침"):
        assert want in out, (want, out)
    assert same(legacy("stc", "spreadsheet", old, mime="calc.template"), opendocument("ots", "spreadsheet", new)) == out


def slides(framed, href):
    def box(text, attrs):
        return (f'<draw:frame {attrs}><draw:text-box>{text}</draw:text-box></draw:frame>' if framed
                else f'<draw:text-box {attrs}>{text}</draw:text-box>')
    image = (f'<draw:frame svg:x="1cm" svg:y="9cm"><draw:image xlink:href="{href}"/></draw:frame>' if framed
             else f'<draw:image svg:x="1cm" svg:y="9cm" xlink:href="{href}"/>')
    return ('<draw:page draw:name="page1">'
            + box("<text:p>발표 제목</text:p>", 'presentation:class="title" svg:x="1cm" svg:y="1cm"')
            + box('<text:p>요점 하나</text:p>', 'presentation:class="outline" svg:x="1cm" svg:y="4cm"')
            + image + '<presentation:notes>' + box("<text:p>발표자 메모</text:p>", 'presentation:class="notes"')
            + '</presentation:notes></draw:page><draw:page draw:name="page2">'
            + box("<text:p>A</text:p>", 'draw:id="1" svg:x="1cm" svg:y="1cm" svg:width="2cm" svg:height="1cm"')
            + box("<text:p>B</text:p>", 'draw:id="2" svg:x="1cm" svg:y="5cm" svg:width="2cm" svg:height="1cm"')
            + '<draw:connector draw:start-shape="1" draw:end-shape="2" svg:x1="1cm" svg:y1="1cm" svg:x2="1cm" '
              'svg:y2="5cm"/><draw:rect svg:x="9cm" svg:y="1cm" svg:width="2cm" svg:height="1cm"><text:p>상자</text:p>'
              '</draw:rect></draw:page>')


def test_presentation_and_drawing():
    """A presentation's title, outline and notes boxes and its pictures are framed, keeping their class, position and
    draw:id, so a connector still joins the shapes it named."""
    pic = {"Pictures/a.png": odt.PNG}
    out = same(legacy("sxi", "presentation", slides(False, "#Pictures/a.png"), mime="impress", extra=pic),
               opendocument("odp", "presentation", slides(True, "Pictures/a.png"), extra=pic))
    for want in ("## Slide 1: 발표 제목", "요점 하나", "> Notes: 발표자 메모", "](", "상자", "n1 --> n2"):
        assert want in out, (want, out)
    same(legacy("sti", "presentation", slides(False, "#Pictures/a.png"), mime="impress.template", extra=pic),
         opendocument("otp", "presentation", slides(True, "Pictures/a.png"), extra=pic))
    out = same(legacy("sxd", "drawing", slides(False, "#Pictures/a.png"), mime="draw", extra=pic),
               opendocument("odg", "drawing", slides(True, "Pictures/a.png"), extra=pic))
    assert "## Page 1: 발표 제목" in out and "n1 --> n2" in out, out
    same(legacy("std", "drawing", slides(False, "#Pictures/a.png"), mime="draw.template", extra=pic),
         opendocument("otg", "drawing", slides(True, "Pictures/a.png"), extra=pic))


def test_templates_global_and_web_documents_read_as_text():
    for ext, cls, mime in (("stw", "text", "writer.template"), ("sxg", "text-global", "writer.global"),
                           ("sxw", "online-text", "writer.web"), ("sxw", None, "writer")):
        assert md(legacy(ext, cls, "<text:p>본문</text:p>", mime=mime)) == "본문\n", (ext, cls)


def test_a_drawing_without_its_class_is_known_by_its_pages():
    out = md(legacy("sxd", None, slides(False, "#Pictures/a.png"), mime="draw", extra={"Pictures/a.png": odt.PNG}))
    assert "## Page 1" in out and "## Page 2" in out, out


def test_formula():
    math = (f'<math:math {NS}><math:semantics><math:mi>E</math:mi><math:annotation math:encoding="StarMath 5.0">'
            'E = mc^2</math:annotation></math:semantics></math:math>')
    p = make_zip(tmp() / "a.sxm", {"mimetype": MIME + "math", "content.xml": math, "META-INF/manifest.xml": MANIFEST})
    assert md(p) == "$$E = mc^2$$\n"


def test_basic_macros():
    extra = macros.basic(Standard=[("test", macros.SHELL)])
    doc, ctx = read(legacy("sxw", "text", "<text:p>x</text:p>", extra=extra))
    assert doc.meta.get("scripts") == [("test", "Basic module, library Standard", macros.SHOWN, "bas")], doc.meta
    assert not ctx.skipped, ctx.skipped


def test_an_opendocument_keeps_its_own_vocabulary():
    """Only a 1.x tree is rewritten: an OpenDocument image link that opens with `#` stays a link outside the
    package, and an OpenDocument text:level is no outline level."""
    body = ('<text:h text:level="3">h</text:h><text:p><draw:frame><draw:image xlink:href="#Pictures/a.png"/>'
            '</draw:frame></text:p>')
    doc, ctx = read(opendocument("odt", "text", body, extra={"Pictures/a.png": odt.PNG}))
    out = markdown.render(doc, tmp() / "assets", False)
    assert out == "# h\n" and ctx.skipped["image"] == 1, (out, ctx.skipped)


def test_a_flat_1x_document_is_rewritten_once():
    """A 1.x file that is no zip is one office:document, handed over as content, styles and meta alike."""
    p = tmp() / "a.sxw"
    p.write_text(f'<office:document {NS} office:class="text"><office:meta><dc:title>평면</dc:title></office:meta>'
                 '<office:body><text:p>flat</text:p></office:body></office:document>', encoding="utf-8")
    assert md(p) == "# 평면\n\nflat\n"


def test_an_embedded_1x_package():
    blob = legacy("sxc", "spreadsheet", '<table:table table:name="S"><table:table-row><table:table-cell><text:p>INNER'
                  '</text:p></table:table-cell></table:table-row></table:table>', mime="calc").read_bytes()
    ctx = Context()
    got = embedded.read(blob, ctx, sheet_grid.Budget())
    assert got[0] == "table" and "INNER" in repr(got[1]) and not ctx.skipped, got


def test_a_1x_package_without_a_body_is_damaged():
    members = {"mimetype": MIME + "writer", "content.xml": f'<office:document-content {NS} office:class="text"/>',
               "META-INF/manifest.xml": MANIFEST}
    try:
        read(make_zip(tmp() / "a.sxw", members))
    except ReadError as e:
        assert e.kind == "damaged", e
    else:
        raise AssertionError("no body")


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

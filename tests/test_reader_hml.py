"""Hangul's XML file (.hml, HWPML 2.x): the same document as hwpx under older names, pictures in the file itself.

Run: python -I -X utf8 tests/run_tests.py --file tests/test_reader_hml.py
"""
import base64
import json
import os
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import reader  # noqa: E402
from reader import limits, markdown  # noqa: E402
from reader.limits import ReadError  # noqa: E402
from reader.model import Context, Image  # noqa: E402
from reader.formats import hml  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24


def raw_deflate(data):
    c = zlib.compressobj(wbits=-15)
    return c.compress(data) + c.flush()


def P(inner, para="0", style="0", char="0"):
    return f'<P ParaShape="{para}" Style="{style}"><TEXT CharShape="{char}">{inner}</TEXT></P>'


def T(text, **kw):
    return P(f"<CHAR>{text}</CHAR>", **kw)


def cell(row, col, text, rs=1, cs=1):
    return (f'<CELL BorderFill="2" ColAddr="{col}" RowAddr="{row}" ColSpan="{cs}" RowSpan="{rs}" Header="false" Width="9000" '
            f'Height="1000"><PARALIST>{T(text)}</PARALIST></CELL>')


SHAPE = ('<SHAPEOBJECT InstId="{0}" NumberingType="{1}"><SIZE Height="2000" HeightRelTo="Absolute" Width="18000" WidthRelTo="Absolute"/>'
         '<POSITION TreatAsChar="true"/>{2}</SHAPEOBJECT>')
TABLE = ('<TABLE BorderFill="2" CellSpacing="0" ColCount="2" RowCount="2">'
         + SHAPE.format(1, "Table", f'<CAPTION Side="Bottom"><PARALIST>{T("표 1 매출")}</PARALIST></CAPTION>')
         + f'<ROW>{cell(0, 0, "항목", rs=2)}{cell(0, 1, "1분기")}</ROW><ROW>{cell(1, 1, "120")}</ROW></TABLE>')
PICTURE = ('<PICTURE Reverse="false">' + SHAPE.format(2, "Figure", "<SHAPECOMMENT>회사 로고</SHAPECOMMENT>")
           + '<IMAGE Alpha="0" BinItem="1" Bright="0" Contrast="0" Effect="RealPic"/></PICTURE>')
BODY = (T("사업 개요", para="1") + T("본문 &lt;글&gt;") + P("<CHAR>보통 </CHAR>")[:-11] + '</TEXT><TEXT CharShape="1"><CHAR>굵은 글</CHAR></TEXT></P>' + P(TABLE) + P(PICTURE)
        + P(f'<CHAR>각주<FOOTNOTE><PARALIST>{T("출처: 통계청")}</PARALIST></FOOTNOTE> 뒤</CHAR>')
        + P('<CHAR>앞<TAB/>뒤<LINEBREAK/>다음<NBSPACE/>칸</CHAR>')
        + P('<EQUATION BaseUnit="1000">' + SHAPE.format(3, "Equation", "") + "<SCRIPT>a over b</SCRIPT></EQUATION>")
        + P('<FIELDBEGIN Type="Hyperlink" InstId="9" Command="https\\://example.com/a;1;0;0;"/><CHAR>링크</CHAR><FIELDEND Type="Hyperlink"/>')
        + P('<RECTANGLE>' + SHAPE.format(4, "Figure", "") + f'<DRAWINGOBJECT><DRAWTEXT><PARALIST>{T("상자 글")}</PARALIST></DRAWTEXT>'
            '</DRAWINGOBJECT></RECTANGLE>')
        + P(f'<HEADER ApplyPageType="Both"><PARALIST>{T("머리말 글")}</PARALIST></HEADER>'))
HEAD = ('<DOCSUMMARY><TITLE>연간 보고</TITLE></DOCSUMMARY><MAPPINGTABLE>'
        '<BINDATALIST Count="1"><BINITEM BinData="7" Format="png" Type="Embedding"/></BINDATALIST>'
        '<BORDERFILLLIST Count="2">' + "".join(
            f'<BORDERFILL Id="{i}"><LEFTBORDER Type="{t}"/><RIGHTBORDER Type="{t}"/><TOPBORDER Type="{t}"/><BOTTOMBORDER Type="{t}"/></BORDERFILL>'
            for i, t in ((1, "None"), (2, "Solid"))) + '</BORDERFILLLIST>'
        '<CHARSHAPELIST Count="2"><CHARSHAPE Id="0" Height="1000"/><CHARSHAPE Id="1" Height="1000"><BOLD/></CHARSHAPE></CHARSHAPELIST>'
        '<NUMBERINGLIST Count="1"><NUMBERING Id="1" Start="0"><PARAHEAD Level="1" NumFormat="Digit" Start="1">^1.</PARAHEAD></NUMBERING></NUMBERINGLIST>'
        '<PARASHAPELIST Count="3"><PARASHAPE Id="0" HeadingType="None" Level="0"/><PARASHAPE Id="1" HeadingType="Outline" Level="0"/>'
        '<PARASHAPE Id="2" Heading="1" HeadingType="Number" Level="0"/></PARASHAPELIST>'
        '<STYLELIST Count="2"><STYLE Id="0" Name="바탕글" ParaShape="0" CharShape="0" Type="Para"/>'
        '<STYLE Id="1" Name="개요 2" ParaShape="0" CharShape="0" Type="Para"/></STYLELIST></MAPPINGTABLE>')


def document(body=BODY, head=HEAD, picture=raw_deflate(PNG), compress="true", encoding="utf-8", declared=None):
    text = (f'<?xml version="1.0" encoding="{declared or encoding}" standalone="no" ?><HWPML Style="embed" SubVersion="8.0.0.0" Version="2.8">'
            f'<HEAD SecCnt="1">{head}</HEAD><BODY><SECTION Id="0">{body}</SECTION></BODY><TAIL><BINDATASTORAGE>'
            f'<BINDATA Compress="{compress}" Encoding="Base64" Id="7" Size="{len(PNG)}">{base64.encodebytes(picture).decode()}</BINDATA>'
            '</BINDATASTORAGE></TAIL></HWPML>')
    path = Path(tempfile.mkdtemp()) / "a.hml"
    path.write_bytes(text.encode(encoding))
    return path


def parse(path, **kw):
    ctx = Context(**kw)
    return hml.parse(path, ctx), ctx


def md(path):
    return markdown.render(parse(path)[0], Path(tempfile.mkdtemp()) / "assets")


def test_every_part_of_a_document():
    assert reader.FORMATS["hml"] == "hml" and "hml" in reader.BUILT
    out = md(document())
    for want in ("# 연간 보고", "# 사업 개요", "본문 <글>", "**굵은 글**", "항목|1분기", "||120|", "Merged: A1:A2", "표 1 매출", "회사 로고", "각주[^",
                 "출처: 통계청", "앞\t뒤\n다음 칸", "\\frac{a}{b}", "[링크](https://example.com/a)", "상자 글", "머리말 글"):
        assert want in out, (want, out)
    assert out.index("120") < out.index("표 1 매출") < out.index("회사 로고"), out
    doc, _ = parse(document())
    assert [b.data for b in doc.blocks if isinstance(b, Image)] == [PNG]


def test_numbers_and_style_names_give_lists_and_headings():
    out = md(document(T("하나", para="2") + T("둘", para="2") + T("작은 제목", style="1")))
    assert "1. 하나" in out and "2. 둘" in out and "## 작은 제목" in out, out


def test_encodings_and_a_picture_stored_as_it_is():
    for encoding in ("utf-16", "utf-8-sig"):
        assert "사업 개요" in md(document(encoding=encoding, declared="UTF-16" if encoding == "utf-16" else "UTF-8")), encoding
    doc, _ = parse(document(picture=PNG, compress="false"))
    assert [b.data for b in doc.blocks if isinstance(b, Image)] == [PNG]


def test_broken_parts_are_counted_and_other_xml_refused():
    doc, ctx = parse(document(picture=b"\xff\xff\xff not deflate"))
    assert ctx.skipped["image"] == 1 and any("사업" in str(b) for b in doc.blocks)
    keep, limits.IMAGE_BYTES = limits.IMAGE_BYTES, 1000
    try:
        doc, ctx = parse(document(picture=raw_deflate(PNG + b"\0" * 100_000)))
        assert ctx.skipped["image"] == 1 and not [b for b in doc.blocks if isinstance(b, Image)]
    finally:
        limits.IMAGE_BYTES = keep
    for text in ("<other/>", "<HWPML><HEAD/></HWPML>", "<HWPML"):
        path = Path(tempfile.mkdtemp()) / "b.hml"
        path.write_text(text, encoding="utf-8")
        try:
            hml.parse(path, Context())
        except ReadError as e:
            assert e.kind == "damaged", (text, e.kind)
        else:
            raise AssertionError(text)
    deep = T("x")
    for _ in range(limits.MAX_DEPTH):
        deep = P(f"<RECTANGLE><DRAWINGOBJECT><DRAWTEXT><PARALIST>{deep}</PARALIST></DRAWTEXT></DRAWINGOBJECT></RECTANGLE>")
    assert parse(document(deep))[1].skipped["depth"]


def test_a_read_of_an_hml_file_gives_its_markdown():
    path = document()
    event = {"hook_event_name": "PreToolUse", "tool_name": "Read", "session_id": "h", "cwd": str(path.parent), "tool_input": {"file_path": str(path)}}
    r = subprocess.run([sys.executable, "-I", "-S", "-X", "utf8", str(HERE / "scripts/read.py"), "hook"], input=json.dumps(event).encode(),
                       capture_output=True, env=dict(os.environ, PHRO_READER_CACHE=tempfile.mkdtemp()))
    said = json.loads(r.stdout)["hookSpecificOutput"]
    assert "사업 개요" in Path(said["updatedInput"]["file_path"]).read_text(encoding="utf-8"), said

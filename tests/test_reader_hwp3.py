"""HWP 3.x (Hangul 96/97): the same document written with and without its compressed body reads to the same
Markdown: the summary's title and author, outline headings numbered by the default outline formats, bold runs, tabs,
Johab syllables, the old-Hangul araea, hanja and symbols in Hancom's private code ranges, a table with a merged cell
and its caption, foot and end notes, a hidden comment, the header and footer, an equation box, an embedded picture
from the additional information blocks with its caption, and a drawing's text box. A body cut short keeps the
paragraphs before the cut and counts the rest; cut, encrypted and non-deflate files are reported.

Run: python -I -X utf8 tests/test_reader_hwp3.py
"""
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
import hwp3_fix as fix  # noqa: E402
import test_reader_odt as odt  # noqa: E402

P = fix.para


def document() -> list:
    cell = lambda x, y, w, h, s: (x, y, w, h, P(s))  # noqa: E731
    grid = fix.table([cell(0, 0, 100, 50, "가"), cell(100, 0, 100, 50, "나"), cell(0, 50, 200, 50, "합친 칸")],
                     caption=[P("표 설명")])
    return [
        P(fix.outline(0), "개요"),
        P("보통 ", ("b", "굵게"), " 글", fix.tab(), "탭"),
        P(fix.outline(1), "세부"),
        P(fix.raw(0x4F5D, 0x4222), " ", fix.raw(0x3446, 0x3590, 0x36E7, 0x00FC, 0x0081), "인용", fix.raw(0x0082),
          " ", fix.raw(0x37C0, 0x37C1, 0x37C2, 0x37C3, 0x37C4, 0x37C5), " ", fix.raw(0xD3C5), " ",
          fix.raw(0x3013, 0x301C, 0x3015)),
        P("본문", fix.note(P("각주 글")), " 끝", fix.note(P("미주 글"), endnote=True), fix.comment(P("메모 글"))),
        P(fix.margin(P("머리 글")), fix.margin(P("꼬리 글"), footer=True), "표 앞"),
        P(grid),
        P(fix.table([(0, 0, 100, 50, P("a over b"))], box=2)),
        P(fix.picture("pic1", caption=[P("그림 설명")])),
        P(fix.picture("", kind=3, ext=fix.textbox_drawing(P("글상자 안")))),
        P(fix.picture("", kind=3, ext=fix.textbox_drawing(P("링크 상자"), hypertext=True))),
        P(fix.outline(0), "맺음"),
    ]


def read(data, ext="hwp"):
    p = Path(tempfile.mkdtemp()) / f"doc.{ext}"
    p.write_bytes(data)
    ctx = Context()
    doc = reader.parse(p, ctx)
    return markdown.render(doc, p.parent / "assets", False, ctx.skipped), ctx


def build(**kw):
    return fix.build(document(), title="보고서 제목", author="홍길동", images=[("pic1", odt.PNG)], **kw)


def test_every_part_reads_in_order():
    out, ctx = read(build())
    plain, _ = read(build(compressed=False))
    assert plain == out, (plain, out)
    order = ["Properties: author: 홍길동", "Header: 머리 글", "Footer: 꼬리 글", "# 보고서 제목", "# I. 개요",
             "보통 **굵게** 글 탭", "## 1) 세부", "債權 →Ⅰ①ü“인용” 한글과컴퓨터 ᄒᆞᆫ ┌─┐", "본문[^1] 끝[^2][^3]",
             "표 앞", "표 설명\n가|나\n-|-\n|합친 칸||\n\nMerged: A2:B2", "$$\\frac{a}{b}$$", "![그림 설명](assets/",
             "글상자 안", "링크 상자", "# II. 맺음", "[^1]: 각주 글\n[^2]: 미주 글\n[^3]: Comment: 메모 글"]
    at = [out.find(w) for w in order]
    assert -1 not in at and at == sorted(at), (list(zip(order, at)), out)
    assert not ctx.skipped, (ctx.skipped, out)


def test_a_caption_prints_its_objects_number():
    number = fix.raw(18, 3, 0, 18)
    out, _ = read(fix.build([P(fix.picture("", kind=0)), P(fix.picture("", kind=0, caption=[P("그림 ", number)]))], title="t", author="a", images=[]))
    assert "그림 2" in out, out
    out, _ = read(fix.build([P(fix.margin(P("쪽 ", fix.raw(18, 0, 5, 18)), footer=True), "본문")], title="t", author="a", images=[]))
    assert "Footer: 쪽\n" in out, out  # a page number depends on the page


def test_headings_are_found_by_size_bold_and_box():
    body = [P("이 절에서는 연구의 배경과 범위를 설명하고 뒤에 나오는 표를 읽는 방법을 함께 적는다.")] * 4
    box = P(fix.table([(0, 0, 50, 50, P((1500, "가."))), (50, 0, 200, 50, P((1500, "주요 과업내용")))]))
    out, _ = read(fix.build([P((2000, "1. 사업 개요")), *body, P(("b", "세부 일정")), *body, box, *body, P((2000, "2. 제안 "), (1800, "요구")), *body]))
    heads = [ln for ln in out.split("\n") if ln.startswith("#")]
    assert heads == ["# 1. 사업 개요", "## 세부 일정", "## 가. 주요 과업내용", "# 2. 제안 요구"], out


def test_a_body_cut_short_keeps_what_was_read():
    data = build(compressed=False)
    cut = data[:data.find(fix.hchars("세부")) + 2]
    out, ctx = read(cut)
    assert "# I. 개요" in out and "보통 **굵게** 글" in out and "세부" not in out, out
    assert ctx.skipped == {"document": 1} and "(could not read: 1 document part)" in out, (ctx.skipped, out)


def test_damaged_and_encrypted_files():
    data = build()
    for bad, kind in ((data[:600], "damaged"), (build(encrypted=True), "encrypted"),
                      (data[:1166] + b"\xff" * 64, "damaged")):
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

"""Headings found by size and bold in Hangul documents that use no outline or title style."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))
from reader.formats import hancom, hancom_heads  # noqa: E402
from reader.model import Bold, Break, Cell, Heading, Image, Math, Para, Table, Text  # noqa: E402
from reader_fix import hwp_para, hwp_record, make_hwp  # noqa: E402
from test_reader_hwpx import P, hwpx_doc, md, tmp  # noqa: E402

BODY = "이 절에서는 연구의 배경과 범위를 설명하고 뒤에 나오는 표를 읽는 방법을 함께 적는다."


def found(*lines, body=1000):
    """[(level, text)] for lines given as text (body), (text, size, bold), or a list of such cells (a one-row table)."""
    blocks, looks, inner = [], [], {}
    for line in lines:
        if isinstance(line, list):
            cells = []
            for text, size in line:
                b = text if isinstance(text, Image) else Para([Text(text)])
                cells.append(Cell([b] if text else []))
                if text and isinstance(b, Para):
                    inner[id(b)] = (b, len("".join(text.split())), size, False)
            blocks.append(Table([cells]))
            continue
        text, size, bold = line if isinstance(line, tuple) else (line, body, False)
        b = text if isinstance(text, (Para, Heading)) else Para([Bold([Text(text)]) if bold else Text(text)])
        blocks.append(b)
        looks.append((b, len(hancom.plain(b.inlines)), size, bold))
    hancom_heads.find(blocks, looks, inner)
    return [(b.level, hancom.plain(b.inlines)) for b in blocks if isinstance(b, Heading)]


def test_larger_and_bold_lines_are_headings_nested_by_look_and_number():
    got = found(("연구 보고서", 2000, False), ("1. 개요", 1300, True), BODY, ("1.1. 배경", 1200, True), BODY,
                ("가. 목적", 1000, True), BODY, ("나. 범위", 1000, True), BODY, ("2. 방법", 1300, True), BODY, BODY)
    assert got == [(1, "연구 보고서"), (2, "1. 개요"), (3, "1.1. 배경"), (4, "가. 목적"), (4, "나. 범위"), (2, "2. 방법")]


def test_one_size_for_everything_still_nests_by_number():
    got = found(("Ⅰ. 필요성", 1000, True), BODY, ("1. 배경", 1000, True), BODY, ("2. 대안", 1000, True), BODY,
                ("Ⅱ. 적정성", 1000, True), BODY, BODY)
    assert got == [(1, "Ⅰ. 필요성"), (2, "1. 배경"), (2, "2. 대안"), (1, "Ⅱ. 적정성")]


def test_what_only_looks_like_a_heading_stays_text():
    for text in ("<표 1. 세부과제 구성>", "[그림 3] 처리 흐름", "2026. 11. 30.", "2026년 3월 19일", "○ 관련 자료 수집", "※ 참고 자료",
                 "- 하위 항목", "도지사 귀하", "모든 과제를 마쳤다.", "① 하나 ② 둘 ③ 셋", "가" * 61,
                 "□ 성인 흡연율은 정체하고 있고 청소년 흡연율은 오히려 증가하는 추세"):
        assert found((text, 1200, True), *[BODY] * 6) == [], text
    broken = Para([Text("두 줄"), Break(), Text("상자")])
    formula = Para([Text("값은 "), Math("x")])
    assert found((broken, 1200, True), (formula, 1200, True), *[BODY] * 6) == []


def test_contents_lines_are_not_headings_but_what_they_name_is():
    contents = [(f"{n} {name} {page}", 1200, False) for n, name, page in ((1, "총칙", 1), (2, "기능", 2), (3, "시공", 9))]
    got = found(*contents, ("1 총칙", 1200, True), BODY, ("2 기능", 1200, True), BODY, ("3 시공", 1200, True), BODY, BODY)
    assert [t for _, t in got] == ["1 총칙", "2 기능", "3 시공"]


def test_a_look_most_of_the_text_shares_sets_nothing_apart():
    assert found(*[(f"굵은 문단 {i}", 1000, True) for i in range(9)], BODY) == []
    assert found(*[(f"굵은 줄 {c}", 1000, True) for c in "가나다라마바사아자"], BODY * 9, BODY * 9) == [], "most of the lines"
    assert found(*[("굵고 긴 문단이 본문의 절반을 차지하는 문서의 한 줄", 1000, True)] * 3, *[BODY] * 3) == []


def test_a_box_that_holds_only_a_heading_is_one():
    got = found([("안전관리 개선 방안", 2000)], [("Ⅰ", 1500), ("", 0), ("추진 배경", 1500)], BODY, ("□ 추진 경과", 1200, True), BODY,
                [("Ⅱ. 추진 방향", 1500)], BODY, BODY, [("붙임1", 1300), ("신청 현황", 1300)], BODY,
                [("1", 1200), ("중점 기술", 1200)], BODY, [("붙임 2", 1300), ("일문일답", 1300)], BODY)
    assert got == [(1, "안전관리 개선 방안"), (2, "Ⅰ 추진 배경"), (3, "□ 추진 경과"), (2, "Ⅱ. 추진 방향"), (1, "붙임1 신청 현황"),
                   (2, "1 중점 기술"), (1, "붙임 2 일문일답")], got


def test_a_box_that_holds_something_else_stays_a_table():
    for cells in ([("구분", 1500), ("내용", 1500)], [("①", 1000), ("ㄱ", 1000)], [("□ 고용률 상승", 1500)], [("작은 상자 글", 1000)],
                  [("① 하나", 1500)], [("가격은 다음과 같이 정한다.", 1500)], [("2010", 1500)], [("비고", 1500)],
                  [("Ⅰ", 1500), ("추진", 1500), ("배경", 1500)], [(Image(b""), 0), ("보도자료", 2000)]):
        assert found(cells, *[BODY] * 6) == [], cells


def test_a_document_with_its_own_headings_is_left_alone():
    own = [(Heading(1, [Text(f"개요 {i}")]), 1000, False) for i in range(3)]
    assert len(found(*own, ("굵은 줄", 1000, True), *[BODY] * 6)) == 3
    assert len(found(*own[:2], ("굵은 줄", 1000, True), *[BODY] * 6)) == 3


def test_an_outline_paragraph_that_is_a_sentence_or_a_note_is_no_heading():
    assert hancom.heading_level(2, "용어의 뜻은 다음과 같다.") == 0
    assert hancom.heading_level(2, "※ 관리번호는 연도와 월이다") == 0 and hancom.heading_level(2, "- 발생 시") == 0
    assert hancom.heading_level(2, "제1조(목적)") == 2 and hancom.heading_level(1, "What is it?") == 1


SIZES = '<hh:charPr id="0" height="1000"/><hh:charPr id="1" height="1400"><hh:bold/></hh:charPr>'


def test_hwpx_sizes_reach_the_headings():
    body = "".join(P(BODY) for _ in range(4))
    out = md(hwpx_doc(P("1. 개요", run="1") + body + P("2. 방법", run="1") + body, SIZES))
    lines = [line for line in out.split("\n") if line.startswith("#")]
    assert lines == ["# 1. 개요", "# 2. 방법"], lines


def test_hwp_sizes_reach_the_headings():
    def shape(size, bold):
        return hwp_record(0x15, 0, bytes(42) + struct.pack("<iI", size, 2 if bold else 0) + bytes(20))
    paras = [hwp_para("1. 개요", chars=((0, 1),))] + [hwp_para(BODY)] * 4 + [hwp_para("2. 방법", chars=((0, 1),))]
    paras += [hwp_para(BODY)] * 4
    path = tmp() / "a.hwp"
    make_hwp(path, [b"".join(paras)], doc_info=shape(1000, False) + shape(1400, True))
    lines = [line for line in md(path).split("\n") if line.startswith("#")]
    assert lines == ["# 1. 개요", "# 2. 방법"], lines


def test_boxed_headings_reach_the_page():
    def cell(k, text):
        return (f'<hp:tc><hp:cellAddr colAddr="{k}" rowAddr="0"/><hp:cellSpan colSpan="1" rowSpan="1"/>'
                f'<hp:subList>{P(text, run="1")}</hp:subList></hp:tc>')
    box = (f'<hp:p><hp:run charPrIDRef="0"><hp:tbl rowCnt="1" colCnt="2"><hp:tr>{cell(0, "Ⅰ")}{cell(1, "추진 배경")}</hp:tr>'
           '</hp:tbl></hp:run></hp:p>')
    out = md(hwpx_doc(box + "".join(P(BODY) for _ in range(4)), SIZES))
    assert out.startswith("# Ⅰ 추진 배경\n") and "|" not in out, out

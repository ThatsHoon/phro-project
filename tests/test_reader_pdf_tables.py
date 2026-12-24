"""pdf tables from rule segments: grid assembly, merged and nested cells, caps.

Run: python -I -X utf8 tests/test_reader_pdf_tables.py
"""
import sys
import time
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

from reader import limits  # noqa: E402
from reader.formats import pdf_layout as L  # noqa: E402
from reader.formats import pdf_tables as T  # noqa: E402
from reader.formats.pdf_layout import Fragment  # noqa: E402
from reader.formats.pdf_tables import Segment  # noqa: E402
from reader.model import Para, Table, Text  # noqa: E402


def frag(text, x, y, order, size=10):
    return Fragment(x=x, y=y, size=size, text=text, width=len(text) * size * 0.5,
                    space_width=size * 0.25, order=order)


def grid(x0, y0, cell_w, cell_h, rows, cols, skip_v=(), skip_h=()):
    """Rules of a rows x cols grid with its top-left at (x0, y0 + rows * cell_h); y is up.
    skip_v: (row, col) inner vertical segments left out; skip_h: (row, col) inner horizontal
    segments left out (row = line index 1..rows-1, col = cell column)."""
    segs = []
    top = y0 + rows * cell_h
    for i in range(rows + 1):
        y = top - i * cell_h
        for c in range(cols):
            if (i, c) in skip_h:
                continue
            segs.append(Segment(x0 + c * cell_w, y, x0 + (c + 1) * cell_w, y))
    for j in range(cols + 1):
        x = x0 + j * cell_w
        for r in range(rows):
            if (r, j) in skip_v:
                continue
            segs.append(Segment(x, top - (r + 1) * cell_h, x, top - r * cell_h))
    return segs


def words(cells, x0, y0, cell_w, cell_h, rows, cols, start=0):
    top = y0 + rows * cell_h
    out = []
    for k, t in enumerate(cells):
        r, c = divmod(k, cols)
        out.append(frag(t, x0 + c * cell_w + 4, top - (r + 1) * cell_h + 8, start + k))
    return out


def text_of(cell):
    out = []
    for b in cell.blocks:
        if isinstance(b, Para):
            out.append("".join(i.text for i in b.inlines if isinstance(i, Text)))
    return "\n".join(out)


def rows_of(table):
    return [[text_of(c) for c in row] for row in table.rows]


def run(segs, frags, **kw):
    cut = Counter()
    found = T.tables(segs, frags, 1, T.TableBudget(), cut, **kw)
    return found, cut


def test_ruled_grid():
    segs = grid(100, 100, 60, 30, 3, 2)
    frags = words(list("abcdef"), 100, 100, 60, 30, 3, 2)
    found, cut = run(segs, frags)
    assert len(found) == 1 and not cut
    f = found[0]
    assert isinstance(f.table, Table)
    assert rows_of(f.table) == [["a", "b"], ["c", "d"], ["e", "f"]]
    assert f.used == {0, 1, 2, 3, 4, 5}
    assert f.bbox == (100, 100, 220, 190)


def test_colspan():
    segs = grid(100, 100, 60, 30, 3, 2, skip_v=((1, 1),))
    frags = words(list("abcdef"), 100, 100, 60, 30, 3, 2)
    frags[2] = frag("c", 104, 100 + 3 * 30 - 2 * 30 + 8, 2)
    del frags[3]
    found, _ = run(segs, frags)
    rows = found[0].table.rows
    assert [len(r) for r in rows] == [2, 1, 2]
    assert rows[1][0].colspan == 2 and rows[1][0].rowspan == 1
    assert text_of(rows[1][0]) == "c"


def test_rowspan():
    # the horizontal rule between row 0 and row 1 is missing in column 0
    segs = grid(100, 100, 60, 30, 3, 2, skip_h=((1, 0),))
    frags = words(list("abcdef"), 100, 100, 60, 30, 3, 2)
    del frags[2]  # the cell under "a" is part of "a"
    found, _ = run(segs, frags)
    rows = found[0].table.rows
    assert [len(r) for r in rows] == [2, 1, 2]
    assert rows[0][0].rowspan == 2 and rows[0][0].colspan == 1
    assert text_of(rows[1][0]) == "d"


def test_nested_table():
    outer = grid(100, 100, 150, 100, 2, 2)
    inner = grid(110, 210, 40, 20, 2, 2)  # inside cell (0, 0): x 100-250, y 200-300 -> inner y 210-250
    frags = [frag("p", 112, 218, 0), frag("q", 152, 218, 1), frag("r", 112, 238, 2), frag("s", 152, 238, 3),
             frag("x", 254, 250, 4), frag("y", 104, 150, 5), frag("z", 254, 150, 6)]
    found, cut = run(outer + inner, frags)
    assert len(found) == 1, found
    top = found[0].table
    cell = top.rows[0][0]
    nested = [b for b in cell.blocks if isinstance(b, Table)]
    assert len(nested) == 1
    assert sorted(t for row in rows_of(nested[0]) for t in row) == ["p", "q", "r", "s"]
    assert found[0].used == {0, 1, 2, 3, 4, 5, 6}


def test_rule_light_stays_text():
    segs = [Segment(100, 100 + 30 * i, 220, 100 + 30 * i) for i in range(4)]
    frags = words(list("abcdef"), 100, 100, 60, 30, 3, 2)
    found, cut = run(segs, frags)
    assert found == [] and not cut


def test_cell_korean_join():
    m = L.load_model()
    segs = grid(100, 100, 40, 60, 2, 2)
    f1 = Fragment(x=104, y=100 + 2 * 60 - 20, size=10, text="가나", width=20, space_width=2.5, order=0)
    f2 = frag("다라", 104, 100 + 2 * 60 - 32, 1)
    f3 = frag("m", 144, 100 + 2 * 60 - 20, 2)
    f4 = frag("n", 104, 100 + 60 - 20, 3)
    f5 = frag("o", 144, 100 + 60 - 20, 4)
    found, _ = run(segs, [f1, f2, f3, f4, f5], model=m)
    got = text_of(found[0].table.rows[0][0])
    assert got == L.join_break("가나", "다라", m), got


def test_cell_line_with_room_left_ends_a_word():
    m = L.load_model()
    first, second = "\uc9c0\ubc29\uc790\uce58\ubd84\uad8c\uc2e4", "\uc790\uce58\ud589\uc815\uacfc"

    def cell(width):
        top = 220
        lines = [Fragment(x=104, y=top - 20, size=10, text=first, width=70, space_width=2.5, order=0),
                 Fragment(x=104, y=top - 32, size=10, text=second, width=50, space_width=2.5, order=1)]
        rest = [frag(t, x, y, k) for k, (t, x, y) in enumerate(
            (("m", 104 + width, top - 20), ("n", 104, 140), ("o", 104 + width, 140)), 2)]
        found, _ = run(grid(100, 100, width, 60, 2, 2), lines + rest, model=m)
        return text_of(found[0].table.rows[0][0])

    assert cell(140) == f"{first} {second}", cell(140)
    assert cell(82) == L.join_break(first, second, m), cell(82)

    def para(*widths):
        words = ("\uc120\uc815\ud558\uc5ec \uc8fc", "\ubbfc\ub300\ud45c\ub2e8\uc744 \uad6c", "\uc131\ud55c\ub2e4")
        lines = [Fragment(x=104, y=200 - 12 * k, size=10, text=t, width=w, space_width=2.5, order=k)
                 for k, (t, w) in enumerate(zip(words, widths))]
        rest = [frag(t, x, y, k) for k, (t, x, y) in enumerate((("m", 224, 200), ("n", 104, 140), ("o", 224, 140)), 3)]
        found, _ = run(grid(100, 100, 120, 60, 2, 2), lines + rest, model=m)
        return text_of(found[0].table.rows[0][0])

    assert "\uc8fc\ubbfc\ub300\ud45c\ub2e8" in para(60, 60, 30), para(60, 60, 30)


def test_page_cell_cap():
    segs = grid(100, 100, 60, 30, 2, 2)
    frags = words(list("abcd"), 100, 100, 60, 30, 2, 2)
    old = T.MAX_PAGE_CELLS
    T.MAX_PAGE_CELLS = 3
    try:
        found, cut = run(segs, frags)
    finally:
        T.MAX_PAGE_CELLS = old
    assert found == [] and cut["cells"] == 1 and sum(cut.values()) == 1


def test_intersection_cap():
    segs = [Segment(0, 3 * i, 4500, 3 * i) for i in range(1500)]
    segs += [Segment(3 * j, 0, 3 * j, 4500) for j in range(1500)]
    frags = [frag("a", 5, 5, 0)]
    old = T.MAX_PAGE_CELLS
    T.MAX_PAGE_CELLS = 10 ** 7
    try:
        t0 = time.process_time()
        found, cut = run(segs, frags)
        spent = time.process_time() - t0
    finally:
        T.MAX_PAGE_CELLS = old
    assert found == [] and cut["cells"] == 1 and sum(cut.values()) == 1
    assert spent < 3, spent


def test_component_lines_cap():
    segs = grid(100, 100, 60, 30, 3, 3)
    assert len(segs) == 24
    # a 3x3 grid has 4 horizontal + 4 vertical lines: 8 rules
    frags = words(list("abcdefghi"), 100, 100, 60, 30, 3, 3)
    old = T.MAX_COMPONENT_LINES
    T.MAX_COMPONENT_LINES = 4
    try:
        found, cut = run(segs, frags)
    finally:
        T.MAX_COMPONENT_LINES = old
    assert found == [] and cut["cells"] == 1 and sum(cut.values()) == 1


def test_dash_rules():
    # the middle rules are solid on one side and drawn in 0.5-unit dashes on the other
    long_segs = [Segment(100, 100, 220, 100), Segment(100, 160, 220, 160),
                 Segment(100, 100, 100, 160), Segment(220, 100, 220, 160),
                 Segment(160, 100, 160, 130), Segment(100, 130, 160, 130)]
    short = []
    x = 160.0
    while x < 220:
        short.append(Segment(x, 130, x + 0.5, 130))
        x += 1.0
    y = 130.0
    while y < 160:
        short.append(Segment(160, y, 160, y + 0.5))
        y += 1.0
    frags = [frag("a", 104, 108, 0), frag("b", 164, 108, 1), frag("c", 104, 138, 2), frag("d", 164, 138, 3)]
    plain, _ = run(long_segs, frags)
    assert not plain or rows_of(plain[0].table) != [["c", "d"], ["a", "b"]]
    found, _ = run(long_segs, frags, short=short)
    assert len(found) == 1
    assert rows_of(found[0].table) == [["c", "d"], ["a", "b"]]


def test_a_rule_drawn_only_in_dashes_parts_two_columns():
    segs = [Segment(100, y, 300, y) for y in (100, 130, 160, 190)] + [Segment(180, 160, 180, 190)]
    short = [Segment(180, round(y, 3), 180, round(y + 0.4795, 3)) for y in (100 + 1.1986 * k for k in range(50))]
    frags = words(["name", "what", "one", "first", "two", "second"], 100, 100, 80, 30, 3, 2)
    assert rows_of(run(segs, frags, short=short)[0][0].table) == [["name", "what"], ["one", "first"], ["two", "second"]]


def test_a_table_drawn_with_upright_rules_alone():
    sides = [Segment(x, 100, x, 160) for x in (100, 200, 300)]
    frags = [frag("old text", 110, 140, 0), frag("new text", 210, 140, 1), frag("goes on", 110, 126, 2), frag("goes too", 210, 126, 3)]
    assert rows_of(run(sides, frags)[0][0].table) == [["old text\ngoes on", "new text\ngoes too"]]
    assert not run(sides[:2], frags)[0]


def test_table_nodes_cap():
    segs = grid(100, 100, 60, 30, 2, 2)
    frags = words(list("abcd"), 100, 100, 60, 30, 2, 2)
    budget = T.TableBudget()
    budget.nodes = 0
    cut = Counter()
    assert T.tables(segs, frags, 1, budget, cut) == []
    assert cut["cells"] == 1
    assert limits.TABLE_NODES == T.TableBudget().nodes


def test_budget_spent_by_cells():
    segs = grid(100, 100, 60, 30, 2, 2)
    frags = words(list("abcd"), 100, 100, 60, 30, 2, 2)
    budget = T.TableBudget()
    cut = Counter()
    assert len(T.tables(segs, frags, 1, budget, cut)) == 1
    assert budget.remaining == T.MAX_DOCUMENT_CELLS - 4
    assert budget.nodes == limits.TABLE_NODES - 1
    budget.remaining = 3
    assert T.tables(segs, frags, 1, budget, cut) == [] and cut["cells"] == 1


def test_short_rule_drops_row_with_rowspan():
    # the y=160 rule is a stub, so rows 0 and 1 merge in both columns; the e/f row keeps its place
    segs = [s for s in grid(100, 100, 60, 30, 3, 2) if not (s.y0 == s.y1 == 160)]
    segs += [Segment(100, 160, 105, 160)]
    frags = [frag("a", 104, 168, 0), frag("b", 164, 168, 1), frag("c", 104, 138, 2),
             frag("d", 164, 138, 3), frag("e", 104, 108, 4), frag("f", 164, 108, 5)]
    found, _ = run(segs, frags)
    rows = found[0].table.rows
    covered = sum(c.rowspan for c in rows[0])
    assert len(rows) == 2 and all(c.rowspan == 1 for c in rows[0]), [[c.rowspan for c in r] for r in rows]
    assert [text_of(c) for c in rows[1]] == ["e", "f"]


def test_cell_text_out_of_order():
    segs = grid(100, 100, 200, 60, 2, 2)
    frags = [frag("World", 140, 140, 0), frag("Hello", 104, 140, 1), frag("b", 304, 140, 2),
             frag("second", 104, 108, 3), frag("first", 104, 120, 4), frag("d", 304, 108, 5)]
    found, _ = run(segs, frags)
    got = rows_of(found[0].table)
    assert got[1][0] == "Hello World" + chr(10) + "first" + chr(10) + "second", got


def test_many_tall_boxes_fast():
    n = 4999
    segs = []
    for k in range(n):
        x = k * 11.0
        segs += [Segment(x, 0, x + 8.5, 0), Segment(x, 5000, x + 8.5, 5000),
                 Segment(x, 0, x, 5000), Segment(x + 8.5, 0, x + 8.5, 5000)]
    frags = [frag("a", (i % n) * 11.0 + 2, 10 + (i // n) * 2.0, i, size=1) for i in range(20000)]
    t0 = time.process_time()
    run(segs[:20000], frags)
    assert time.process_time() - t0 < 4, time.process_time() - t0


def test_a_table_cut_by_the_page_keeps_its_open_row():
    S = Segment
    sides = [S(x, 0, x, 100) for x in (0, 60, 120)]
    segs = sides + [S(0, 100, 120, 100), S(0, 80, 120, 80)]
    frags = [frag("a", 4, 86, 0), frag("b", 64, 86, 1), frag("c", 4, 60, 2), frag("d", 64, 60, 3)]
    found, _ = run(segs, frags)
    assert [rows_of(f.table) for f in found] == [[["a", "b"], ["c", "d"]]]
    segs = sides + [S(0, 0, 120, 0), S(0, 20, 120, 20)]
    frags = [frag("a", 4, 60, 0), frag("b", 64, 60, 1), frag("c", 4, 6, 2), frag("d", 64, 6, 3)]
    found, _ = run(segs, frags)
    assert [rows_of(f.table) for f in found] == [[["a", "b"], ["c", "d"]]], "open at the top of the next page"
    found, _ = run(sides + [S(0, 100, 120, 100), S(0, 80, 120, 80), S(0, 60, 120, 60)],
                   [frag(t, 4 + 60 * (k % 2), 86 - 20 * (k // 2), k) for k, t in enumerate("abcd")])
    assert rows_of(found[0].table) == [["a", "b"], ["c", "d"]], "sides that run on past the text add no row"


def unruled_columns(first, second):
    segs = grid(0, 0, 60, 20, 2, 1) + [Segment(260, 0, 260, 40)] + [Segment(60, y, 260, y) for y in (0, 20, 40)]
    frags = [frag("head one two", 2, 26, 0, size=8), frag("head three four", 2, 6, 1, size=6)]
    for y, row in ((26, first), (6, second)):
        frags += [frag(t, x, y, len(frags) + k) for k, (t, x) in enumerate(row)]
    return rows_of(run(segs, frags)[0][0].table)


def test_columns_without_a_rule_between_them():
    got = unruled_columns([("ab ", 70), ("c", 85), ("Kim", 120), ("(02)", 180)],
                          [("de ", 70), ("f", 85), ("Lee", 121), ("(03)", 180)])
    assert [r[1:] for r in got] == [["ab c", "Kim", "(02)"], ["de f", "Lee", "(03)"]], got
    got = unruled_columns([("ab ", 70), ("Kim", 100)], [("de ", 70), ("Lee", 100)])
    assert [r[1:] for r in got] == [["ab", "Kim"], ["de", "Lee"]], "a gap far wider than the space drawn in it"
    got = unruled_columns([("1", 100), ("2", 160)], [("3", 80), ("4", 130), ("5", 180)])
    assert [len(r) for r in got] == [2, 2], "parts that do not stand in the same columns"
    got = unruled_columns([("ab ", 70), ("cd ", 85), ("ef", 100)], [("gh ", 70), ("ij ", 85), ("kl", 100)])
    assert [r[1:] for r in got] == [["ab cd ef"], ["gh ij kl"]], "words set apart by drawn spaces are one cell"
    got = unruled_columns([("ab ", 70), ("c", 85), ("Kim", 120)], [("de ", 70), ("f ", 85), ("whole", 95)])
    assert [len(r) for r in got] == [2, 2], "a gap in one row alone is no column"


def test_word_gaps_are_no_columns_where_the_page_draws_no_spaces():
    segs = grid(0, 0, 60, 20, 2, 1) + [Segment(260, 0, 260, 40)] + [Segment(60, y, 260, y) for y in (0, 20, 40)]
    frags = [frag(t, x, y, k) for k, (t, x, y) in enumerate(
        [("k", 4, 26), ("ab", 70, 26), ("cd", 83, 26), ("l", 4, 6), ("ef", 70, 6), ("gh", 83, 6)])]
    assert [len(r) for r in run(segs, frags)[0][0].table.rows] == [2, 2]


def test_rows_without_a_rule_between_them():
    segs = grid(0, 0, 60, 20, 2, 2, skip_h=((1, 0),))
    frags = [frag("a", 4, 26, 0), frag("b", 4, 6, 1), frag("c", 64, 26, 2), frag("d", 64, 6, 3)]
    assert rows_of(run(segs, frags)[0][0].table) == [["a", "c"], ["b", "d"]]
    frags[0], frags[1] = frag("a", 4, 22, 0), frag("b", 4, 10, 1)
    rows = run(segs, frags)[0][0].table.rows
    assert [len(r) for r in rows] == [2, 1] and rows[0][0].rowspan == 2, "two lines centred in a merged cell stay in it"


def test_lines_in_columns_inside_one_ruled_cell():
    segs = grid(0, 0, 60, 40, 1, 1) + [Segment(260, 0, 260, 40), Segment(60, 0, 260, 0), Segment(60, 40, 260, 40)]
    frags = [frag("who is it", 2, 20, 0), frag("name", 70, 28, 1), frag("place of", 120, 28, 2), frag("rank", 200, 28, 3),
             frag("Kim", 72, 8, 4), frag("an office", 118, 8, 5), frag("chief", 198, 8, 6)]
    rows = run(segs, frags)[0][0].table.rows
    assert rows_of(run(segs, frags)[0][0].table) == [["who is it", "name", "place of", "rank"], ["Kim", "an office", "chief"]]
    assert rows[0][0].rowspan == 2
    frags = [frag("title", 2, 20, 0), frag("one line of words", 70, 20, 1)]
    assert not run(segs, frags)[0], "a one-row band is still no table"
    frags = [frag("title", 2, 20, 0)] + [frag(t, x, y, k) for k, (t, x, y) in enumerate(
        [("ab", 70, 30), ("cd", 160, 30), ("ef", 70, 18), ("gh", 160, 18), ("a line of prose under them", 70, 6)], 1)]
    assert not run(segs, frags)[0], "a cell whose lines are not all in columns is not split"


def test_one_row_of_three_texts_is_a_table():
    segs = grid(100, 100, 60, 30, 1, 3)
    frags = [frag(t, 110 + 60 * k, 110, k) for k, t in enumerate(("fine", "fired", "warned"))]
    assert rows_of(run(segs, frags)[0][0].table) == [["fine", "fired", "warned"]]
    assert not run(segs, frags[:2])[0], "two texts side by side are a title band"


def test_cell_with_a_table_in_it_is_not_split():
    segs = grid(0, 0, 200, 100, 2, 2) + grid(20, 110, 40, 20, 2, 2)
    frags = [frag("ab", 10, 180, 0), frag("cd", 120, 180, 1), frag("ef", 10, 166, 2), frag("gh", 120, 166, 3)]
    frags += [frag("wxyz"[k], 25 + 40 * (k % 2), 136 - 20 * (k // 2), 4 + k) for k in range(4)] + [frag("next", 220, 180, 8)]
    table = run(segs, frags)[0][0].table
    assert [len(row) for row in table.rows] == [2, 2], rows_of(table)


def test_line_ended_in_a_centred_cell():
    segs = grid(0, 0, 200, 60, 2, 2)
    frags = [frag("Name of it", 75, 90, 0), frag("(for short)", 72, 76, 1), frag("b", 220, 90, 2), frag("c", 220, 30, 3),
             frag("a line that goes on to the right side", 6, 30, 4), frag("and wraps", 77, 16, 5)]
    rows = rows_of(run(segs, frags)[0][0].table)
    assert [r[0] for r in rows] == ["Name of it\n(for short)", "a line that goes on to the right side and wraps"], rows


def test_split_cap_counts_once():
    S = Segment
    outer = [S(0, 0, 300, 0), S(0, 200, 300, 200), S(0, 0, 0, 200), S(300, 0, 300, 200), S(150, 0, 150, 200)]
    child = [S(0, y, 120, y) for y in (50, 80, 110, 140)] + [S(x, 50, x, 140) for x in (40, 80, 120)]
    frags = [frag(t, 4 + 40 * (k % 3), 58 + 30 * (k // 3), k) for k, t in enumerate("abcdefghi")]
    frags.append(frag("R", 160, 100, 9))
    old = T.MAX_PAGE_CELLS
    T.MAX_PAGE_CELLS = 5
    try:
        found, cut = run(outer + child, frags)
    finally:
        T.MAX_PAGE_CELLS = old
    assert cut["cells"] == 1 and sum(cut.values()) == 1, dict(cut)


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

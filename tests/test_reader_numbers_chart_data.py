"""A Numbers chart names the table cells it is drawn from (TN.ChartMediatorArchive, 12006) and, when that table
shows them whole, keeps its caption alone."""
import sys
import tempfile
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

from iwork_fix import (archive, cell_formula, cell_ref, cell_v5, chart, formula, iwa_member, iwork_zip,  # noqa: E402
                       mediator, numbers_doc, pages_doc, pb, range_formula, storage, string_formula, table, tile)
from reader import limits, markdown  # noqa: E402
from reader.formats import iwork  # noqa: E402
from reader.model import Context, Table  # noqa: E402

U = "68B384C7-9E7F-4B90-A1F5-067B81524A6A"
V = "9E8A4879-0DA6-4A11-951B-D97CA4696F67"


@contextmanager
def _limit(mod, name, value):
    old = getattr(mod, name)
    setattr(mod, name, value)
    try:
        yield
    finally:
        setattr(mod, name, old)


def _numbers(*archives, sheets):
    members = {"Index/Document.iwa": iwa_member(*numbers_doc(sheets), *archives)}
    ctx = Context()
    return iwork.parse_bytes(iwork_zip(members), ctx, "numbers"), ctx


def _sales(id=600, uid=U, name="Sales", hidden_rows=(), header_rows=None, footer_rows=None, rows=3):
    """Name|Units over rows Ann 11, Bo 15 (and Cy 9 with `rows` 4): strings 1-4, the units numbers."""
    names = [(1, "Name"), (2, "Units"), (3, "Ann"), (4, "Bo"), (5, "Cy")]
    body = {0: [cell_v5(3, string_id=1), cell_v5(3, string_id=2)],
            1: [cell_v5(3, string_id=3), cell_v5(2, value=11)],
            2: [cell_v5(3, string_id=4), cell_v5(2, value=15)]}
    if rows > 3:
        body[3] = [cell_v5(3, string_id=5), cell_v5(2, value=9)]
    return table(name, rows, 2, tiles={0: tile(body)}, strings=names, id=id, uid=uid, hidden_rows=hidden_rows,
                 header_rows=header_rows, footer_rows=footer_rows)


def _by_column(uid=U, **kw):
    """One series, Units over Ann and Bo, its cells B2:B3 named by B1, the categories A2 and A3."""
    med = mediator(2, [range_formula(uid, 1, 1, 2, 1)], rows=[cell_formula(uid, 1, 0), cell_formula(uid, 2, 0)],
                   cols=[cell_formula(uid, 0, 1)])
    return chart(1, ["Ann", "Bo"], ["Units"], [[11], [15]], "T", mediator=med, **kw)


def _tables(doc) -> list:
    return [b for s in doc.blocks for b in s.blocks if isinstance(b, Table)]


def _chart(doc) -> Table:
    [t] = [t for t in _tables(doc) if t.caption.startswith("Chart")]
    return t


def test_by_column_names_its_range_and_drops_rows():
    doc, ctx = _numbers(*_sales(), *_by_column(), sheets=[("S", [600, 500])])
    t = _chart(doc)
    assert t.caption == "Chart: column — T. Data: Sales::A1:B3", t.caption
    assert t.rows == [] and not ctx.skipped, (t.rows, ctx.skipped)
    with tempfile.TemporaryDirectory() as d:
        md = markdown.render(doc, Path(d) / "assets", False, ctx.skipped)
    assert "Chart: column — T. Data: Sales::A1:B3\n" in md and md.count("|15") == 1, md


def test_chart_before_its_table():
    doc, ctx = _numbers(*_sales(), *_by_column(), sheets=[("S", [500, 600])])
    t = _chart(doc)
    assert t.caption == "Chart: column — T. Data: Sales::A1:B3" and t.rows == [], (t.caption, t.rows)


def test_by_row_single_cells():
    # each data formula is one series (a row of the grid): Ann and Bo, one point each, named by A2 and A3
    med = mediator(1, [cell_formula(U, 1, 1), cell_formula(U, 2, 1)],
                   rows=[cell_formula(U, 1, 0), cell_formula(U, 2, 0)],
                   cols=[cell_formula(U, 0, 1), string_formula("Label 2"), string_formula("Label 3")])
    doc, ctx = _numbers(*_sales(), *chart(1, ["Ann", "Bo"], ["Units", "Label 2", "Label 3"], [[11], [15]], "T",
                                          by_row=True, mediator=med), sheets=[("S", [600, 500])])
    t = _chart(doc)
    assert t.caption == "Chart: column — T. Data: Sales::A1:B3, series in rows" and t.rows == [], t.caption


def test_grid_rows_are_not_table_rows():
    # Numbers keeps a chart's grid a series a row (5 by row) whichever way the series lie in the table: the storage
    # direction alone says that, here a table column (2) under a grid row and table rows (1) under grid columns
    med = mediator(2, [range_formula(U, 1, 1, 2, 1)], rows=[cell_formula(U, 1, 0), cell_formula(U, 2, 0)],
                   cols=[cell_formula(U, 0, 1)])
    doc, ctx = _numbers(*_sales(), *chart(2, ["Units"], ["Ann", "Bo"], [[11, 15]], "T", by_row=True, mediator=med),
                        sheets=[("S", [600, 500])])
    t = _chart(doc)
    assert t.caption == "Chart: bar — T. Data: Sales::A1:B3" and t.rows == [], t.caption
    med = mediator(1, [cell_formula(U, 1, 1), cell_formula(U, 2, 1)],
                   rows=[cell_formula(U, 1, 0), cell_formula(U, 2, 0)], cols=[cell_formula(U, 0, 1)])
    doc, ctx = _numbers(*_sales(), *chart(1, ["Units"], ["Ann", "Bo"], [[11, 15]], "T", mediator=med),
                        sheets=[("S", [600, 500])])
    t = _chart(doc)
    assert t.caption == "Chart: column — T. Data: Sales::A1:B3, series in rows" and t.rows == [], t.caption


def test_whole_column_takes_the_body_rows():
    med = mediator(2, [formula(cell_ref(U, None, 1))], rows=[cell_formula(U, 1, 0), cell_formula(U, 2, 0)],
                   cols=[cell_formula(U, 0, 1)])
    doc, ctx = _numbers(*_sales(header_rows=1), *chart(1, ["Ann", "Bo"], ["Units"], [[11], [15]], "T", mediator=med),
                        sheets=[("S", [600, 500])])
    assert _chart(doc).caption == "Chart: column — T. Data: Sales::A1:B3" and _chart(doc).rows == []
    # the body is the rows after the header rows: two header rows leave one, which is not the chart's two points
    doc, ctx = _numbers(*_sales(header_rows=2), *chart(1, ["Ann", "Bo"], ["Units"], [[11], [15]], "T", mediator=med),
                        sheets=[("S", [600, 500])])
    t = _chart(doc)
    assert t.caption == "Chart: column — T" and len(t.rows) == 3, t.caption
    # and before its footer rows
    doc, ctx = _numbers(*_sales(header_rows=1, footer_rows=1, rows=4),
                        *chart(1, ["Ann", "Bo"], ["Units"], [[11], [15]], "T", mediator=med), sheets=[("S", [600, 500])])
    assert _chart(doc).caption == "Chart: column — T. Data: Sales::A1:B3"


def test_categories_in_a_row():
    # each series a table row over two columns: the column labels B1 and C1 are the categories
    t = table("Grid", 3, 3, tiles={0: tile({0: [None, cell_v5(3, string_id=1), cell_v5(3, string_id=2)],
                                            1: [cell_v5(3, string_id=3), cell_v5(2, value=1), cell_v5(2, value=2)],
                                            2: [cell_v5(3, string_id=4), cell_v5(2, value=3), cell_v5(2, value=4)]})},
              strings=[(1, "Q1"), (2, "Q2"), (3, "Ann"), (4, "Bo")], uid=U)
    med = mediator(1, [range_formula(U, 1, 1, 1, 2), range_formula(U, 2, 1, 2, 2)],
                   rows=[cell_formula(U, 1, 0), cell_formula(U, 2, 0)],
                   cols=[cell_formula(U, 0, 1), cell_formula(U, 0, 2)])
    doc, ctx = _numbers(*t, *chart(1, ["Ann", "Bo"], ["Q1", "Q2"], [[1, 2], [3, 4]], "T", by_row=True, mediator=med),
                        sheets=[("S", [600, 500])])
    t = _chart(doc)
    assert t.caption == "Chart: column — T. Data: Grid::A1:C3, series in rows" and t.rows == [], t.caption


def test_no_labels():
    # no category labels: the range is the names and the values
    med = mediator(2, [range_formula(U, 1, 1, 2, 1)], cols=[cell_formula(U, 0, 1)])
    doc, ctx = _numbers(*_sales(), *chart(1, ["", ""], ["Units"], [[11], [15]], "T", mediator=med),
                        sheets=[("S", [600, 500])])
    t = _chart(doc)
    assert t.caption == "Chart: column — T. Data: Sales::B1:B3" and t.rows == [], t.caption
    # a range written last cell first is the same range
    med = mediator(2, [range_formula(U, 2, 1, 1, 1)], cols=[cell_formula(U, 0, 1)])
    doc, ctx = _numbers(*_sales(), *chart(1, ["", ""], ["Units"], [[11], [15]], "T", mediator=med),
                        sheets=[("S", [600, 500])])
    assert _chart(doc).caption == "Chart: column — T. Data: Sales::B1:B3"


def test_relative_reference_from_its_host():
    med = mediator(2, [formula(cell_ref(U, 0, 1), cell_ref(U, 1, 1), pb((1, 29)), host=(1, 0))],
                   rows=[cell_formula(U, 1, 0), cell_formula(U, 2, 0)], cols=[cell_formula(U, 0, 1)])
    doc, ctx = _numbers(*_sales(), *chart(1, ["Ann", "Bo"], ["Units"], [[11], [15]], "T", mediator=med),
                        sheets=[("S", [600, 500])])
    assert _chart(doc).caption == "Chart: column — T. Data: Sales::A1:B3"
    absolute = mediator(2, [formula(cell_ref(U, 1, 1, absolute=True), cell_ref(U, 2, 1, absolute=True), pb((1, 29)),
                                    host=(5, 5))],
                        rows=[cell_formula(U, 1, 0), cell_formula(U, 2, 0)], cols=[cell_formula(U, 0, 1)])
    doc, ctx = _numbers(*_sales(), *chart(1, ["Ann", "Bo"], ["Units"], [[11], [15]], "T", mediator=absolute),
                        sheets=[("S", [600, 500])])
    assert _chart(doc).caption == "Chart: column — T. Data: Sales::A1:B3"
    # an offset back from the host (a negative sint32)
    back = mediator(2, [formula(cell_ref(U, -1, -1), cell_ref(U, 0, -1), pb((1, 29)), host=(2, 2))],
                    rows=[cell_formula(U, 1, 0), cell_formula(U, 2, 0)], cols=[cell_formula(U, 0, 1)])
    doc, ctx = _numbers(*_sales(), *chart(1, ["Ann", "Bo"], ["Units"], [[11], [15]], "T", mediator=back),
                        sheets=[("S", [600, 500])])
    assert _chart(doc).caption == "Chart: column — T. Data: Sales::A1:B3"


def test_uuid_bytes():
    med = mediator(2, [formula(cell_ref(U, 1, 1, raw_uuid=True), cell_ref(U, 2, 1, raw_uuid=True), pb((1, 29)))],
                   rows=[cell_formula(U, 1, 0), cell_formula(U, 2, 0)], cols=[cell_formula(U, 0, 1)])
    doc, ctx = _numbers(*_sales(), *chart(1, ["Ann", "Bo"], ["Units"], [[11], [15]], "T", mediator=med),
                        sheets=[("S", [600, 500])])
    assert _chart(doc).caption == "Chart: column — T. Data: Sales::A1:B3"


def test_not_cited():
    rows, cols = [cell_formula(U, 1, 0), cell_formula(U, 2, 0)], [cell_formula(U, 0, 1)]
    cases = {
        "a literal series name": mediator(2, [range_formula(U, 1, 1, 2, 1)], rows=rows, cols=[string_formula("U")]),
        "another function": mediator(2, [formula(cell_ref(U, 1, 1), cell_ref(U, 2, 1), pb((1, 29)), function=1)],
                                     rows=rows, cols=cols),
        "a table not read": mediator(2, [range_formula(V, 1, 1, 2, 1)], rows=[cell_formula(V, 1, 0),
                                     cell_formula(V, 2, 0)], cols=[cell_formula(V, 0, 1)]),
        "two tables": mediator(2, [range_formula(U, 1, 1, 2, 1)], rows=[cell_formula(V, 1, 0), cell_formula(V, 2, 0)],
                               cols=[cell_formula(U, 0, 1)]),
        "fewer points": mediator(2, [range_formula(U, 1, 1, 1, 1)], rows=rows[:1], cols=cols),
        "two series formulas": mediator(2, [range_formula(U, 1, 1, 2, 1)] * 2, rows=rows, cols=cols),
        "a whole row": mediator(2, [formula(cell_ref(U, 1, None))], rows=rows, cols=cols),
        "labels the other way round": mediator(1, [range_formula(U, 1, 1, 2, 1)], rows=rows, cols=cols),
        "no direction": mediator(3, [range_formula(U, 1, 1, 2, 1)], rows=rows, cols=cols),
        "a local reference": mediator(2, [formula(pb((1, 36), (26, pb((1, 2))), (27, pb((1, 2)))))], rows=rows,
                                      cols=cols),
        "categories not in a line": mediator(2, [range_formula(U, 1, 1, 2, 1)],
                                             rows=[cell_formula(U, 1, 0), cell_formula(U, 0, 0)], cols=cols),
        "no formulas": pb((1, b""), (2, "entity")),
        "a row before the table": mediator(2, [range_formula(U, -1, 1, 0, 1)]),
        "fewer cells, no labels": mediator(2, [range_formula(U, 1, 1, 1, 1)]),
        "an operator between": mediator(2, [formula(cell_ref(U, 1, 1), cell_ref(U, 2, 1), pb((1, 2)))], rows=rows,
                                        cols=cols),
        "a cell to a whole column": mediator(2, [formula(cell_ref(U, 1, 1), cell_ref(U, None, 1), pb((1, 29)))],
                                             rows=rows, cols=cols),
        "a range over two tables": mediator(2, [formula(cell_ref(U, 1, 1), cell_ref(V, 2, 1), pb((1, 29)))],
                                            rows=rows, cols=cols),
        "categories as whole columns": mediator(2, [range_formula(U, 1, 1, 2, 1)], cols=cols,
                                                rows=[formula(cell_ref(U, None, 0))] * 2),
        "a category of two cells": mediator(2, [range_formula(U, 1, 1, 2, 1)], cols=cols,
                                            rows=[range_formula(U, 1, 0, 1, 1), cell_formula(U, 2, 0)]),
        "categories of two tables": mediator(2, [range_formula(U, 1, 1, 2, 1)], cols=cols,
                                             rows=[cell_formula(U, 1, 0), cell_formula(V, 2, 0)]),
        "more series than the chart": mediator(2, [range_formula(U, 1, 1, 2, 1), range_formula(U, 1, 2, 2, 2)],
                                               rows=rows, cols=cols + [cell_formula(U, 0, 2)]),
        "broken bytes": b"\x1a\x05ab",
    }
    for why, med in cases.items():
        doc, ctx = _numbers(*_sales(), *chart(1, ["Ann", "Bo"], ["Units"], [[11], [15]], "T", mediator=med),
                            sheets=[("S", [600, 500])])
        t = _chart(doc)
        assert t.caption == "Chart: column — T" and len(t.rows) == 3 and not ctx.skipped, (why, t.caption, ctx.skipped)


def test_cited_but_kept():
    # a hidden row inside the range: the table does not show it whole
    doc, ctx = _numbers(*_sales(hidden_rows=[2]), *_by_column(), sheets=[("S", [600, 500])])
    t = _chart(doc)
    assert t.caption == "Chart: column — T. Data: Sales::A1:B3" and len(t.rows) == 3, (t.caption, t.rows)
    # a chart cut to CHART_CELLS names its range before the cut and keeps what it holds
    with _limit(limits, "CHART_CELLS", 2):
        doc, ctx = _numbers(*_sales(), *_by_column(), sheets=[("S", [600, 500])])
    t = _chart(doc)
    assert t.caption == "Chart: column — T. Data: Sales::A1:B3 (first 0 points)" and len(t.rows) == 1, t.caption
    # a table with no name has nothing to be named by
    doc, ctx = _numbers(*_sales(name=""), *_by_column(), sheets=[("S", [600, 500])])
    assert _chart(doc).caption == "Chart: column — T"
    # a grid row that is not a message: the grid read is not the chart's (counted `chart`, the rest shown)
    grid = pb((1, "Units"), (2, "Ann"), (2, "Bo"), (3, pb((1, pb((1, 11.0))), (1, pb((1, 15.0))))), (3, 5))
    med = mediator(2, [range_formula(U, 1, 1, 2, 1)], rows=[cell_formula(U, 1, 0), cell_formula(U, 2, 0)],
                   cols=[cell_formula(U, 0, 1)])
    doc, ctx = _numbers(*_sales(), archive(500, 5021, pb((10000, pb((1, 1), (5, 1), (7, grid), (8, pb((1, 502))))))),
                        archive(502, 12006, med), sheets=[("S", [600, 500])])
    t = _chart(doc)
    assert t.caption == "Chart: column" and len(t.rows) == 3 and ctx.skipped == {"chart": 1}, (t.caption, ctx.skipped)
    # a table id two models answer to is not one table
    doc, ctx = _numbers(*_sales(), *_sales(id=700), *_by_column(), sheets=[("S", [600, 700, 500])])
    t = _chart(doc)
    assert t.caption == "Chart: column — T" and len(t.rows) == 3, t.caption


def test_table_named_by_sheet_when_the_name_repeats():
    # two tables named Sales: the chart on the first table's sheet names the table, on another the sheet too
    other = table("Sales", 1, 1, tiles={0: tile({0: [cell_v5(3, string_id=1)]})}, strings=[(1, "x")], id=700, uid=V)
    doc, ctx = _numbers(*_sales(), *other, *_by_column(), sheets=[("One", [600, 500]), ("Two", [700])])
    assert _chart(doc).caption == "Chart: column — T. Data: Sales::A1:B3"
    doc, ctx = _numbers(*_sales(), *other, *_by_column(), sheets=[("One", [600]), ("Two", [700, 500])])
    t = _chart(doc)
    assert t.caption == "Chart: column — T. Data: One::Sales::A1:B3" and t.rows == [], t.caption
    # a name met once is the table, wherever the chart is
    doc, ctx = _numbers(*_sales(), *_by_column(), sheets=[("One", [600]), ("Two", [500])])
    assert _chart(doc).caption == "Chart: column — T. Data: Sales::A1:B3"


def test_pages_chart_is_left_alone():
    members = {"Index/Document.iwa": iwa_member(*pages_doc(100, floating=[600, 500]),
                                                 archive(100, 2001, storage("Body")), *_sales(), *_by_column())}
    ctx = Context()
    doc = iwork.parse_bytes(iwork_zip(members), ctx, "pages")
    tables = [b for b in doc.blocks if isinstance(b, Table)]
    assert [t.caption for t in tables] == ["Sales", "Chart: column — T"], doc.blocks
    assert len(tables[1].rows) == 3 and not ctx.skipped, ctx.skipped

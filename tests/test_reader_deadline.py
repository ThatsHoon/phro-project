"""What a read loads and how long it may run.

Run: python -I -X utf8 tests/test_reader_deadline.py
"""
import itertools
import json
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import reader_fix as fx  # noqa: E402
from reader import markdown  # noqa: E402
from reader.formats import ooxml  # noqa: E402
from reader.model import Context  # noqa: E402
import reader  # noqa: E402
from reader.limits import ReadError  # noqa: E402
import test_read_cli as cli  # noqa: E402
import test_reader_doc as dc  # noqa: E402
import test_reader_docm as dm  # noqa: E402
import test_reader_hwp as hp  # noqa: E402
import test_reader_mobi as mb  # noqa: E402
import test_reader_epub as ep  # noqa: E402
import test_reader_hwpx as hx  # noqa: E402
import test_reader_ods_odp as oo  # noqa: E402
import test_reader_odt as ot  # noqa: E402
import test_reader_slides as sl  # noqa: E402
import test_reader_xps as xp  # noqa: E402

CHILD = """
import json, sys
sys.path.insert(0, sys.argv[1])
import reader
meta = reader.convert(sys.argv[2], sys.argv[3], backend=("win-ko", "1"))
print(json.dumps({"mods": sorted(m for m in sys.modules if m.startswith("reader")), "ocr": meta.get("ocr")}))
"""
OCR_PARTS = {"reader.ocr", "reader.ocr_pixels", "reader.raster", "reader.emf_write", "reader.fonts",
             "reader.svg_write", "reader.vector"}
NO_COUNTS = {"pages": 0, "doubtful": 0, "failed": 0, "stopped_at": None,
             "pictures_left": 0, "pictures_doubtful": 0, "pictures_blank": 0}


def tmp():
    return Path(tempfile.mkdtemp())


def child(src) -> dict:
    got = subprocess.run([sys.executable, "-I", "-X", "utf8", "-c", CHILD, str(HERE / "scripts"), str(src),
                          str(tmp() / "out")], capture_output=True, text=True, encoding="utf-8", timeout=120)
    assert got.returncode == 0, got.stderr
    return json.loads(got.stdout)


def test_a_read_with_no_raster_picture_loads_no_ocr_module():
    src = tmp() / "a.xlsx"
    fx.make_xlsx(src, [{"name": "S", "rows": fx.xlsx_row(1, fx.xlsx_cell("A1", "1"))}])
    got = child(src)
    assert not OCR_PARTS & set(got["mods"]), sorted(OCR_PARTS & set(got["mods"]))
    assert "reader.formats.xls" not in got["mods"] and "reader.formats.ooxml_sheets" in got["mods"]
    assert got["ocr"] == NO_COUNTS, got["ocr"]


def test_a_read_with_a_raster_picture_opens_the_ocr_session():
    got = child(cli.docx(cli.png(8, 8)))
    assert {"reader.ocr", "reader.raster"} <= set(got["mods"]), got["mods"]
    assert got["ocr"] == NO_COUNTS, got["ocr"]


def stopping(n):
    """A Context whose time is over at its n-th look at the clock."""
    ctx, looks = Context(), itertools.count(1)
    ctx.stop, ctx.clock = 1, lambda: 0 if next(looks) < n else 2
    return ctx


def shown(doc, ctx) -> str:
    return markdown.render(doc, tmp() / "assets", False, ctx.skipped)


REST = "the rest past the time limit)"


def test_context_is_late_from_its_stop_on_and_counts_it_once():
    ctx = Context()
    assert not ctx.late() and not ctx.skipped
    ctx = stopping(3)
    assert [ctx.late() for _ in range(5)] == [False, False, True, True, True] and ctx.skipped["time"] == 1


def test_a_workbook_stops_at_the_time_limit():
    rows, more = ("".join(fx.xlsx_row(r, fx.xlsx_cell(f"A{r}", f"{k}{r}", t="str")) for r in range(1, 6)) for k in "vw")
    data = fx.make_xlsx(None, [{"name": "S", "rows": rows}, {"name": "T", "rows": more}])
    ctx = stopping(4)
    out = shown(ooxml.parse_package(data, ctx), ctx)
    assert "v2" in out and "v3" not in out and "w1" not in out and REST in out, out
    assert "(Sheet cut at row 3 by the time limit; not read from there on)" in out, out
    assert "sheet S cut at the time limit" in ctx.warnings, ctx.warnings
    ctx = stopping(7)
    out = shown(ooxml.parse_package(data, ctx), ctx)
    assert "v5" in out and "Sheet cut" not in out and "Sheet: T" not in out and REST in out, out


def test_a_late_convert_says_so_and_is_filed_partial():
    import time
    from reader import cache, gate, limits
    book = tmp() / "a.xlsx"
    fx.make_xlsx(book, [{"name": "S", "rows": fx.xlsx_row(1, fx.xlsx_cell("A1", "1"))}])
    src = dm.docm(dm.P("ALPHA"))
    whole = reader.convert(src, tmp() / "out", backend=("", ""))
    assert limits.READ_LATE not in whole["warnings"], whole
    saved = reader.STARTED
    reader.STARTED = time.monotonic() - 2 * limits.READ_SECONDS
    try:
        out = tmp() / "out"
        meta = reader.convert(src, out, backend=("", ""))
        with cli.env(PHRO_READER_CACHE=str(tmp())):
            filed = json.loads((cache.store("ab" * 32, src) / "meta.json").read_text(encoding="utf-8"))
        try:
            reader.convert(book, tmp() / "out", backend=("", ""))
            raise AssertionError("a workbook with no sheet read gave a result")
        except ReadError as e:
            assert (e.kind, e.detail) == ("timeout", ""), e
    finally:
        reader.STARTED = saved
    assert limits.READ_LATE in meta["warnings"] and REST in (out / "out.md").read_text(encoding="utf-8"), meta
    assert filed["partial"] is True, filed
    assert gate._time_cut(filed) == " Cut by the time limit: the rest of the document not read.", gate._time_cut(filed)
    assert gate._time_cut(filed, True) == " Cut by the time limit."
    said = gate._context(src, filed, out / "out.md")
    assert "the rest past" not in said and said.count("Cut by the time limit: the rest") == 1, said
    said = gate._context(src, dict(filed, unread=filed["unread"] + ["XFA form"]), out / "out.md")
    assert " Some parts could not be read: XFA form." in said and "the rest past" not in said, said


def test_a_pdf_whose_pages_all_passed_the_time_limit_is_a_timeout():
    import time
    from pdf_fix import simple_pdf, text_ops
    from reader import limits
    src = tmp() / "a.pdf"
    src.write_bytes(simple_pdf([text_ops("One"), text_ops("Two")]))
    saved = reader.STARTED
    reader.STARTED = time.monotonic() - 2 * limits.READ_SECONDS
    try:
        reader.convert(src, tmp() / "out", backend=("", ""))
        raise AssertionError("a pdf with no page read gave a result")
    except ReadError as e:
        assert (e.kind, e.detail) == ("timeout", ""), e
    finally:
        reader.STARTED = saved


def test_notes_the_time_left_unread_have_no_definition():
    """A footnote the time cut before its text was read gives no empty definition; one read in full is kept, and an
    empty note whose mark is shown keeps its definition."""
    import re
    from reader.model import Doc, NoteRef, Para, Text
    fn = ('<w:footnotes {NS}><w:footnote w:id="1"><w:p><w:r><w:t>각주 하나</w:t></w:r></w:p></w:footnote>'
          '<w:footnote w:id="2"><w:p><w:r><w:t>각주 둘</w:t></w:r></w:p></w:footnote></w:footnotes>')
    body = "".join(f'<w:p><w:r><w:t>글{i}</w:t></w:r><w:r><w:footnoteReference w:id="{i}"/></w:r></w:p>'
                   for i in (1, 2))
    src = dm.docm(body, {"word/footnotes.xml": fn}, (("rF", "footnotes", "footnotes.xml", False),))
    cut = 0
    for n in range(1, 12):
        ctx = stopping(n)
        try:
            out = shown(reader.parse(src, ctx), ctx)
        except ReadError:
            continue
        cut += bool(ctx.skipped["time"])
        assert not re.search(r"^\[\^\d+\]:$", out, re.M), (n, out)
    assert cut and "각주 둘" in out, out
    doc = Doc(blocks=[Para([Text("글"), NoteRef("1")])], notes={"1": [Para([])]})
    assert shown(doc, Context()).split() == ["글[^1]", "[^1]:"], shown(doc, Context())


def test_the_read_clock_follows_the_deadline_it_is_given():
    import time
    from reader import gate, limits
    src = dm.docm(dm.P("ALPHA"))
    saved = reader.STARTED
    reader.STARTED = time.monotonic() - 2 * limits.READ_SECONDS
    try:
        with cli.env(PHRO_READER_DEADLINE=repr(time.time() + limits.HAND_SECONDS)):
            whole = reader.convert(src, tmp() / "out", backend=("", ""))
    finally:
        reader.STARTED = saved
    assert limits.READ_LATE not in whole["warnings"] and "read_budget" not in whole, whole
    with cli.env(PHRO_READER_DEADLINE=repr(time.time() - 5)):
        cut = reader.convert(src, tmp() / "out", backend=("", ""))
    assert limits.READ_LATE in cut["warnings"] and cut["read_budget"] <= limits.READ_SECONDS, cut
    meta = {"partial": True, "warnings": [limits.READ_LATE], "read_budget": limits.READ_SECONDS}
    out_md = tmp() / "k" / "out.md"
    assert "To read the rest, run: " in gate._reach(src, meta, out_md), gate._reach(src, meta, out_md)
    meta["read_budget"] = limits.HAND_SECONDS * 4 // 5
    run, n = f"{gate._by_hand(src)} --seconds {limits.BACKGROUND_SECONDS}", limits.BACKGROUND_SECONDS // 60
    assert gate._reach(src, meta, out_md) == (f" A run by hand stopped at the time limit too. To give it {n} minutes, "
                                              f"run in the background: {run}, then Read the file again.")
    short = f" A run by hand was cut too; run {run} in the background, then Read."
    assert gate._reach(src, meta, out_md, True) == short, gate._reach(src, meta, out_md, True)
    meta["read_budget"] = limits.BACKGROUND_SECONDS * 4 // 5
    assert gate._reach(src, meta, out_md) == (f" A run of {n} minutes stopped at the time limit too; tell the user the "
                                              "rest was not read."), gate._reach(src, meta, out_md)
    assert gate._reach(src, meta, out_md, True) == f" A {n}-minute run was cut too."
    both = dict(meta, warnings=[limits.READ_LATE, limits.OCR_LATE])
    assert "To read the rest, run: " in gate._reach(src, both, out_md), gate._reach(src, both, out_md)


def test_the_render_writes_no_block_past_its_stop():
    import time
    from reader.model import Doc, Para, Text
    doc = Doc(blocks=[Para([Text("ALPHA")]), Para([Text("OMEGA")])])
    for stop, late in ((None, False), (time.monotonic() + 600, False), (time.monotonic() - 1, True)):
        info = {}
        out = markdown.render(doc, tmp() / "assets", False, None, info, stop=stop)
        assert info["late"] is late and ("OMEGA" in out) is not late and (REST in out) is late, (stop, out, info)
    info = {}
    out = markdown.render(doc, tmp() / "assets", False, {"time": 1}, info, stop=time.monotonic() - 1)
    assert out.count(REST) == 1, out


def test_a_convert_whose_render_is_past_its_stop_is_late():
    from reader import limits
    src, dst = dm.docm(dm.P("ALPHA")), tmp() / "out"
    old, limits.RENDER_SECONDS = limits.RENDER_SECONDS, -limits.CONVERT_SECONDS
    try:
        meta = reader.convert(src, dst, backend=("", ""))
    finally:
        limits.RENDER_SECONDS = old
    out = (dst / "out.md").read_text(encoding="utf-8")
    assert limits.READ_LATE in meta["warnings"] and REST in out and "ALPHA" not in out, (meta, out)


def test_the_render_stops_inside_a_big_table():
    import types
    from reader.model import Cell, Doc, Table, Text, Para
    for width in (1, 3):
        rows = [[Cell([Para([Text(f"r{r}c{c}")])]) for c in range(width)] for r in range(2000)]
        doc = Doc(blocks=[Table(rows), Para([Text("OMEGA")])])
        looks = itertools.count(1)
        real, markdown.time = markdown.time, types.SimpleNamespace(monotonic=lambda: next(looks))
        info = {}
        try:
            out = markdown.render(doc, tmp() / "assets", False, None, info, stop=3)
        finally:
            markdown.time = real
        assert info["late"] and "r511c0" in out and "r512c0" not in out and "OMEGA" not in out, (width, out[-200:])
        assert REST in out, out[-200:]


def cut_mid(label, path):
    """The document at `path` (or the Doc a function of the Context gives) holds ALPHA in its first part and OMEGA in
    its last: read with a clock that is over at its n-th look, for every n, it gives its parts in order up to where
    the time ran out and says the rest was not read; some n stops it between the two."""
    read = path if callable(path) else lambda ctx: reader.parse(path, ctx)
    ctx = Context()
    out = shown(read(ctx), ctx)
    assert "ALPHA" in out and "OMEGA" in out and REST not in out, (label, out)
    mids = []
    for n in range(1, 400):
        ctx = stopping(n)
        try:
            out = shown(read(ctx), ctx)
        except ReadError as e:
            assert ctx.skipped["time"], (label, n, e)
            continue
        if not ctx.skipped["time"]:
            assert "OMEGA" in out and REST not in out, (label, n, out)
            break
        assert REST in out and not ("OMEGA" in out and "ALPHA" not in out), (label, n, out)
        if "ALPHA" in out and "OMEGA" not in out:
            mids.append(n)
    else:
        raise AssertionError(f"{label}: still late at the 400th look")
    assert mids, label


def prompt(label, path, most=4):
    """Read with a clock that is over at its n-th look, for 60 n spread over the looks of a whole read, the reader
    asks the clock at most `most` times once it said the time was over: it leaves its loops at the first yes and does
    not go on to ask at every part that is left."""
    read = path if callable(path) else lambda ctx: reader.parse(path, ctx)
    ctx, looks = Context(), itertools.count(1)
    ctx.stop, ctx.clock = 1, lambda: next(looks) and 0
    read(ctx)
    total = next(looks) - 1
    for n in sorted({1 + k * (total - 1) // 59 for k in range(60)}):
        ctx, yes = stopping(n), []
        late = ctx.late
        ctx.late = lambda: yes.append(1) or True if late() else False
        try:
            read(ctx)
        except ReadError:
            pass
        assert ctx.skipped["time"] and len(yes) <= most, (label, n, total, len(yes))


def test_hancom_sections_stop_at_the_first_late_one():
    from reader_fix import hwp_para
    prompt("hwp", hp.hwp_file(*[hwp_para(f"s{i}") for i in range(60)], doc_info=hp.info(sections=60)))
    secs = {f"Contents/section{i}.xml": f'<hs:sec {hx.NS}>{hx.P(f"s{i}")}</hs:sec>' for i in range(1, 60)}
    items = "".join(f'<opf:item id="section{i}" href="Contents/section{i}.xml" media-type="application/xml"/>'
                    for i in range(1, 60))
    prompt("hwpx", hx.hwpx_doc(hx.P("s0"), hpf_items=items, extra=secs))


def test_slides_pages_and_sheets_stop_at_the_first_late_one():
    import test_reader_vsdx as vx
    prompt("pptx", sl.deck([sl.sp(f"t{i}", "title") for i in range(60)]))
    prompt("odp", oo.odp("".join(oo.page(f"p{i}", oo.frame(f"t{i}")) for i in range(60))))
    prompt("vsdx", vx.vsdx({f"P{i}": vx.shape(1, f"t{i}") for i in range(60)}))
    sheets = [{"name": f"S{i}", "cells": {(0, 0): f"t{i}"}} for i in range(60)]
    for ext, make in (("xls", fx.make_xls), ("xlsb", fx.make_xlsb)):
        path = tmp() / ("a." + ext)
        make(path, sheets)
        prompt(ext, path)
    cut_mid("odt section", ot.odt_doc("<text:section>" + "".join(words(lambda t: f"<text:p>{t}</text:p>"))
                                      + "</text:section>"))


def test_odf_macros_stop_at_the_time_limit():
    import test_reader_odf_kinds as ok
    import test_reader_odf_macros as om
    from reader.model import Doc, Para, Text

    def names(path):
        return lambda ctx: Doc(blocks=[Para([Text(s[0])]) for s in reader.parse(path, ctx).meta.get("scripts", [])])
    src = "Sub X\nEnd Sub"
    cut_mid("Basic modules", names(ot.odt_doc(ot.P("b"), extra=om.basic(Standard=[(t, src) for t in words(str)]))))
    cut_mid("scripts", names(ot.odt_doc(ot.P("b"), extra={f"Scripts/python/{t}.py": "x = 1\n" for t in words(str)})))
    wins = [(t, om.window("", title=None)) for t in words(str)]
    cut_mid("dialogs", names(ot.odt_doc(ot.P("b"), extra=om.dialogs(Standard=wins))))
    libs = ok.scripts(*(ok.lib(f"L{t}", (t, src)) for t in words(str)))
    cut_mid("flat Basic", names(ok.flat("fodt", "text", "text", ot.P("b"), libs)))


def words(make):
    """`make(text)` for ALPHA, three fillers and OMEGA."""
    return [make(t) for t in ("ALPHA", "m1", "m2", "m3", "OMEGA")]


def test_word_documents_stop_at_the_time_limit():
    cut_mid("docx", dm.docm("".join(words(dm.P))))
    cut_mid("hwpx", hx.hwpx_doc("".join(words(hx.P))))
    cut_mid("odt", ot.odt_doc("".join(words(lambda t: f"<text:p>{t}</text:p>"))))
    path = tmp() / "a.rtf"
    path.write_bytes(b"{\\rtf1 ALPHA\\par " + b"m\\par " * 3000 + b"OMEGA\\par}")
    cut_mid("rtf", path)
    cut_mid("hwp", hp.hwp_file(b"".join(words(fx.hwp_para))))
    cut_mid("doc", dc.doc_file([(t + "\r", True) for t in words(str)]))


def test_rtf_brace_count_stops_at_the_time_limit():
    from reader.formats import rtf
    path = tmp() / "b.rtf"
    path.write_bytes(b"{\\rtf1 ALPHA\\par " + b"m\\par " * 5000 + b"}")
    real, seen = rtf.tokens, []

    def counting(data):
        for t in real(data):
            seen.append(1)
            yield t
    rtf.tokens = counting
    try:
        ctx = stopping(1)
        try:
            reader.parse(path, ctx)
        except ReadError:
            pass
    finally:
        rtf.tokens = real
    assert ctx.skipped["time"] and len(seen) < 100, len(seen)


def fewer_parts(label, path):
    """Read with a clock that is over at its n-th look, the document at `path` gives fewer top-level parts than it
    holds for some n (none, when the read fails for the time)."""
    whole = len(reader.parse(path, Context()).blocks)
    for n in range(1, 400):
        ctx = stopping(n)
        try:
            got = len(reader.parse(path, ctx).blocks)
        except ReadError:
            got = 0
        if not ctx.skipped["time"]:
            break
        if got < whole:
            return
    raise AssertionError(f"{label}: every part was read past the time limit")


def at(name, data):
    path = tmp() / name
    path.write_bytes(data)
    return path


def test_decks_stop_at_the_time_limit():
    import test_reader_ppt as pp
    cut_mid("pptx", sl.deck(words(lambda t: sl.sp(t, "title"))))
    cut_mid("odp", oo.odp("".join(oo.page(f"p{i}", oo.frame(t)) for i, t in enumerate(words(str)))))
    path = tmp() / "a.ppt"
    fx.make_ppt(path, [{"title": t, "body": []} for t in words(str)])
    cut_mid("ppt", path)
    _, path, info = pp.build([{"title": t} for t in words(str)])
    pp.rewrite(path, info, info["doc_stream"][:info["directories"][0]])  # no chain: the slides in stream order
    cut_mid("ppt without its persist chain", path)


def test_wordperfect_stops_at_the_time_limit():
    import test_reader_wpd as wp
    text = [t.encode() for t in words(str)]
    cut_mid("wp6", at("a.wpd", wp._wp6(b"\xcc".join(text))))
    cut_mid("wp5", at("a.wpd", wp._wp5(b"\x0a".join(text))))
    cut_mid("wp4.2", at("a.wpd", b"\xc0\x00\x00\x00\x00\xc0" + b"\x0a".join(text)))


def test_drawings_and_publications_stop_at_the_time_limit():
    import test_reader_pub as pb
    import test_reader_vsd as vs
    pages = [{"name": f"P{i}", "shapes": [{"text": t}]} for i, t in enumerate(words(str))]
    cut_mid("vsd", at("a.vsd", fx.cfb_bytes({"VisioDocument": vs.drawing(pages)})[0]))
    seqs = [0x30 + k for k in range(5)]
    cut_mid("pub", at("a.pub", fx.pub_file([pb.page(0x21 + k, [s]) for k, s in enumerate(seqs)],
                                           [pb.shape(s, k + 1) for k, s in enumerate(seqs)],
                                           list(enumerate(words(str), 1)))))


def test_a_vsd_chunks_items_stop_at_the_time_limit_without_a_record_cut():
    from reader.formats import vsd
    r = vsd._Reader(b"", 11, stopping(2))
    assert r.take(5) == 5 and r.take(5) == 0 and r.take(1) == 0, r.items
    assert r.ctx.skipped["time"] == 1 and not r.ctx.skipped["record"], r.ctx.skipped


def test_databases_stop_at_the_time_limit():
    import jet_fix as jf
    cut_mid("mdb", at("a.mdb", jf.jet_db(1, [jf.Tbl(t, [jf.Col("ID", jf.LONG)], [[1]]) for t in words(str)])))


def test_iwork_stops_at_the_time_limit():
    import iwork_fix as iw
    import test_reader_iwork as ti
    doc = iw.iwa_member(*iw.numbers_doc([(t, []) for t in words(str)]))
    cut_mid("numbers", at("a.numbers", iw.iwork_zip({"Index/Document.iwa": doc})))
    doc = iw.iwa_member(*iw.keynote_doc([{"title": t} for t in words(str)]))
    fewer_parts("keynote", at("a.key", iw.iwork_zip({"Index/Document.iwa": doc})))
    cut_mid("keynote '09", at("a.key", iw.keynote09("".join(iw.slide09(ti._p(t), n=i)
                                                            for i, t in enumerate(words(str))))))
    cut_mid("numbers '09", at("a.numbers", iw.numbers09("".join(ti._ws(t, ti._table09("T", [["x"]]))
                                                               for t in words(str)))))


def test_project_notes_and_calendars_stop_at_the_time_limit():
    import test_reader_mpp as mp
    from reader.formats import mpp, mpp_calendars
    tasks = [mp.task(i, f"t{i}", notes=t) for i, t in enumerate(words(str), 1)]
    cut_mid("mpp notes", lambda ctx: mpp.build(mp.project(tasks=tasks), ctx))
    mids = []
    for n in range(1, 400):  # the notes stop on their own, after every task is listed
        ctx = stopping(n)
        out = shown(mpp.build(mp.project(tasks=tasks), ctx), ctx)
        if not ctx.skipped["time"]:
            break
        mids.append("t5" in out and "ALPHA" in out and "OMEGA" not in out)
    assert True in mids, mids
    p = mp.project(tasks=[mp.task(1, "t1")])
    base = mpp_calendars.default_base()
    base.uid = 1
    p.calendars, p.default_calendar = [base], base
    for i, t in enumerate(words(str), 2):
        cal = mpp_calendars.default_derived()
        cal.uid, cal.name = i, t
        cal.set_parent(base)
        cal.set_working(5, False)
        p.calendars.append(cal)
    cut_mid("mpp calendars", lambda ctx: mpp.build(p, ctx))


def test_other_workbooks_stop_at_the_time_limit():
    sheets = [{"name": f"S{i}", "cells": {(0, 0): t, (1, 0): t + "b"}} for i, t in enumerate(words(str))]
    for ext, make in (("xls", fx.make_xls), ("xlsb", fx.make_xlsb)):
        path = tmp() / ("a." + ext)
        make(path, sheets)
        cut_mid(ext, path)
    cut_mid("ods", oo.ods("".join(oo.sheet(f"S{i}", [oo.row(oo.c(t))]) for i, t in enumerate(words(str)))))


def test_xls_formulas_stop_at_the_time_limit():
    import struct
    recs = b"".join(fx.biff(0x0006, struct.pack("<HHHdHIH", r, 1, 15, float(r), 0, 0, 9)
                            + struct.pack("<Bd", 0x1F, 100.0 + r)) for r in range(6))
    path = tmp() / "a.xls"
    fx.make_xls(path, [{"name": "S", "cells": {(0, 0): "ALPHA"}, "records": [recs]}])
    some = []
    for n in range(1, 400):
        ctx = stopping(n)
        try:
            out = shown(reader.parse(path, ctx), ctx)
        except ReadError:
            continue
        if not ctx.skipped["time"]:
            assert "B6 =105" in out, out
            break
        if "||5|" in out:
            assert "B6 =105" not in out and REST in out, (n, out)
            some.append("B1 =100" in out)
    assert True in some, some


def test_binary_records_and_shared_strings_stop_at_the_time_limit():
    import struct
    from reader.formats import biff
    body = struct.pack("<II", 5000, 5000) + (struct.pack("<HB", 1, 0) + b"x") * 5000
    assert len(biff.sst(biff.Cursor(body, [(0, len(body))]), Context().late)) == 5000
    ctx = stopping(2)
    got = biff.sst(biff.Cursor(body, [(0, len(body))]), ctx.late)
    assert 0 < len(got) < 5000 and ctx.skipped["time"] == 1, len(got)
    data = fx.biff(0x0203, bytes(14)) * 9
    assert len(list(biff.Stream(data, Context()).records(0))) == 9
    ctx = stopping(4)
    assert len(list(biff.Stream(data, ctx).records(0))) == 3 and not ctx.skipped["record"], ctx.skipped


def test_an_embedded_object_reads_on_the_document_clock():
    from reader import embedded
    ctx = stopping(3)
    own = embedded.of(ctx).inner()
    assert [own.late(), ctx.late(), own.late()] == [False, False, True] and own.skipped["time"] == 1


def test_messages_and_document_sequences_stop_at_the_time_limit():
    from email.message import EmailMessage
    import test_reader_msg as ms
    m = EmailMessage()
    m.set_content("Body words.\n")
    for t in words(str):
        m.add_attachment(t + "\n", disposition="inline")
    cut_mid("eml parts", at("a.eml", m.as_bytes()))
    cut_mid("msg attachments", ms.put(ms.message(atts=[ms.by_value(f"{t}.txt", t.encode()) for t in words(str)])))
    names = [f"d{i}" for i in range(60)]
    refs = "".join(f'<DocumentReference Source="/{t}.fdoc"/>' for t in names)
    members = {"_rels/.rels": xp.rels([(xp.REPR["ms"], "/S.fdseq")]),
               "S.fdseq": f"<FixedDocumentSequence>{refs}</FixedDocumentSequence>"}
    for t in names:
        members[f"{t}.fdoc"] = f'<FixedDocument><PageContent Source="/{t}.fpage"/></FixedDocument>'
        members[f"{t}.fpage"] = xp.page(xp.g(t, 1, 1))
    prompt("xps documents", xp.make_zip(tmp() / "s.xps", members, stored=()))


def test_an_object_reached_after_the_objects_time_is_not_read():
    from email.message import EmailMessage
    from reader import embedded, limits
    import test_reader_doc_objects as do
    import test_reader_embedded_docs as docs
    import test_reader_hwp_chart as hc
    import test_reader_msg as ms
    word = docs.streams(docs.old_word("Object words"))

    def ole(b):
        held = {b + ms.INNER + n: v for n, v in word.items()}
        return {**ms.store(b, 8, {0x3707: "Document"}, ints={0x3705: 6}), **held}
    m = EmailMessage()
    m.set_content("Body words.\n")
    m.add_attachment("Object words\n", filename="notes.txt")
    plain = f'<math:math {ot.NS}><math:mi>x</math:mi><math:mo>+</math:mo><math:mn>1</math:mn></math:math>'
    for label, path, inside in [
            ("doc", do.embed_doc({1: word}), "Object words"),
            ("hwp", hc.doc(hc.ole_shape(1), streams={"BIN0001.OLE": hc.native()}), "Sales 2024"),
            ("eml", at("a.eml", m.as_bytes()), "Object words"),
            ("msg", ms.put(ms.message(atts=[ole])), "Object words"),
            ("odt", ot.odt_doc(ot.P(ot.frame(f"<draw:object>{plain}</draw:object>"))), "x + 1")]:
        ctx = Context()
        assert inside in shown(reader.parse(path, ctx), ctx) and not ctx.skipped, (label, ctx.skipped)
        ctx = Context()
        embedded.of(ctx).spent = limits.EMBED_SECONDS
        out = shown(reader.parse(path, ctx), ctx)
        assert inside not in out and ctx.skipped == {"object": 1}, (label, out, ctx.skipped)


def test_vba_modules_stop_at_the_time_limit():
    import test_reader_vba as vb
    streams = vb.project({n: (vb.SUB, 0x21) for n in "ABC"})
    got, ctx = vb.read(streams)
    assert [m[0] for m in got] == ["A", "B", "C"], got
    got, ctx = vb.read(streams, stopping(2))
    assert [m[0] for m in got] == ["A"] and ctx.skipped == {"time": 1, "vba_module": 2}, (got, ctx.skipped)


def test_a_pages_body_stops_at_the_time_limit():
    import test_reader_iwork as iw
    from reader.formats import iwork
    text = chr(10).join(words(str))
    data = iw.iwork_zip({"Index/Document.iwa": iw.iwa_member(*iw.pages_doc(iw.BODY),
                                                             iw.archive(iw.BODY, 2001, iw.storage(text)))})
    mids = []
    for n in range(1, 60):
        ctx = stopping(n)
        try:
            out = shown(iwork.parse_bytes(data, ctx, "pages"), ctx)
        except ReadError:
            continue
        if not ctx.skipped["time"]:
            assert "OMEGA" in out, out
            break
        assert REST in out, out
        mids.append("ALPHA" in out and "OMEGA" not in out)
    assert True in mids, mids


def test_the_shapes_of_one_slide_or_page_stop_at_the_time_limit():
    import test_reader_vsdx as vx
    cut_mid("pptx shapes", sl.deck(["".join(sl.sp(t, id=i + 2) for i, t in enumerate(words(str)))]))
    cut_mid("vsdx shapes", vx.vsdx({"P": "".join(vx.shape(i + 1, t) for i, t in enumerate(words(str)))}))


def test_an_object_stops_inside_itself_at_its_own_time():
    import struct
    from reader import embedded, limits
    from reader.formats import biff, ptg

    class Grid:
        cut, cells, got = False, {}, []

        def formula(self, *a):
            self.got.append(a)

    ctx = Context()
    objs = embedded.of(ctx)
    data = fx.biff(0x0203, bytes(14)) * 9
    forms = [(r, 0, struct.pack("<Bd", 0x1F, 1.0 + r), b"") for r in range(5)]
    with objs.timed():
        assert not objs.over() and len(list(biff.Stream(data, ctx).records(0))) == 9
        ptg.put(Grid(), forms, {}, ptg.Env(False), ctx)
        assert len(Grid.got) == 5 and not ctx.skipped, (Grid.got, ctx.skipped)
        objs.spent = limits.EMBED_SECONDS
        assert objs.over() and list(biff.Stream(data, ctx).records(0)) == []
        ptg.put(Grid(), forms, {}, ptg.Env(False), ctx)
        assert len(Grid.got) == 5 and ctx.skipped == {"record": 1, "formula": 5}, (Grid.got, ctx.skipped)

        class Cut(Grid):
            cut, cells = True, {(r, 0): 1 for r in range(3)}

        ctx.skipped.clear()
        ptg.put(Cut(), forms + [(1, 1, b"", b"")], {}, ptg.Env(False), ctx)
        assert ctx.skipped == {"formula": 3}, ctx.skipped
    assert not objs.over() and len(list(biff.Stream(data, ctx).records(0))) == 9


def test_paged_documents_and_books_stop_at_the_time_limit():
    cut_mid("xps", xp.xps_doc(words(xp.g)))
    cut_mid("epub", ep.epub_book({f"c{i}.xhtml": f"<p>{t}</p>" for i, t in enumerate(words(str))}))
    path = tmp() / "a.mobi"
    path.write_bytes(mb._mobi(b"<html><body>" + b"<mbp:pagebreak/>".join(b"<p>%s</p>" % t.encode() for t in words(str))
                              + b"</body></html>"))
    cut_mid("mobi", path)


def test_help_files_stop_at_the_time_limit_inside_a_page_and_between_pages():
    import chm_fix
    import test_reader_chm as tc
    from reader.containers import chm, lzx
    data = tc.sample(3 * lzx.FRAME)
    packed, _ = chm_fix.lzx(data, frames=3)
    assert lzx.decode(packed, 0, 16, len(data), 0, lambda: True) == data[:lzx.FRAME]
    whole = chm_fix.chm({"#SYSTEM": chm_fix.system("T", "big.htm"), "big.htm": data}, frames=3)
    got = chm.Chm(whole, lambda: True).read("big.htm")
    assert lzx.FRAME // 2 < len(got) <= lzx.FRAME and data.startswith(got), len(got)
    pages = {f"p{i}.htm": f"<p>{t}</p>".encode() for i, t in enumerate(words(str))}
    cut_mid("chm", at("a.chm", chm_fix.chm({"#SYSTEM": chm_fix.system("T", "p0.htm"), **pages})))


def test_old_hangul_notes_mail_folders_and_xml_drawings_stop_at_the_time_limit():
    import hwp3_fix
    import one_fix
    import pst_fix
    import test_reader_one as to
    import test_reader_vdx as vx
    cut_mid("hwp 3", at("a.hwp", hwp3_fix.build([hwp3_fix.para(t) for t in words(str)])))
    root = to.Space(to.ROOT, 1)
    ids = [(one_fix.guid(10 + i), 1) for i in range(5)]
    sec = root.add(0x60007, [(0x24001C20, [root.add(0x60008, [(0x2C001D63, ids)])])])
    spaces = [one_fix.Space(to.ROOT, {1: sec}, root.objects)]
    for i, (osid, t) in enumerate(zip(ids, words(str))):
        sp = to.Space(osid, 2 + i)
        spaces.append(sp.page(t, 1, [sp.outline([sp.para(t)], 1.0)]))
    cut_mid("one", at("a.one", one_fix.native(spaces, to.ROOT)))
    S = pst_fix.STRING
    mails = [pst_fix.Msg({0x0037: (S, t), 0x1000: (S, t + "\r\n")}) for t in words(str)]
    cut_mid("pst messages", at("a.pst", pst_fix.build("Box", pst_fix.Folder("", [], [pst_fix.Folder("In", mails)]))))
    kids = [pst_fix.Folder(t, [pst_fix.Msg({0x0037: (S, "x"), 0x1000: (S, "x\r\n")})]) for t in words(str)]
    cut_mid("pst folders", at("a.pst", pst_fix.build("Box", pst_fix.Folder("", [], [pst_fix.Folder("Top", [], kids)]))))
    cut_mid("vdx", at("a.vdx", vx.vdx("".join(vx.page(i, t, vx.shape(1, vx.at(1, 1) + f"<Text>{t}</Text>"))
                                              for i, t in enumerate(words(str))))))


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

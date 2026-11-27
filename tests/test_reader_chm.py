"""Compiled HTML Help (.chm): LZX decoding of each block type across reset intervals and the E8 translation,
the ITSF directory, and the pages read in the order of the .hhc table of contents with its page-less entries as
headings, the help file's title and code page.

Run: python -I -X utf8 tests/test_reader_chm.py
"""
import random
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import reader  # noqa: E402
from reader import markdown  # noqa: E402
from reader.containers import chm as container  # noqa: E402
from reader.containers import lzx  # noqa: E402
from reader.limits import ReadError  # noqa: E402
from reader.model import Context, Heading  # noqa: E402
import chm_fix  # noqa: E402
import test_reader_odt as odt  # noqa: E402

HHC = (b'<html><body><object type="text/site properties"><param name="ImageType" value="Folder"></object><ul>'
       b'<li><object type="text/sitemap"><param name="Name" value="Guide"></object><ul>'
       b'<li><object type="text/sitemap"><param name="Name" value="Start Here">'
       b'<param name="Local" value="mk:@MSITStore:help.chm::/pages/start.htm"></object>'
       b'<li><object type="text/sitemap"><param name="Name" value="Details">'
       b'<param name="Local" value="pages/Details.htm#more"></object>'
       b'<li><object type="text/sitemap"><param name="Name" value="Elsewhere">'
       b'<param name="Local" value="ms-its:other.chm::/x.htm"></object>'
       b'</ul></ul></body></html>')
START = (b'<HTML><HEAD><TITLE>Start</TITLE><META NAME="GENERATOR" CONTENT="x"><H1>Start Here</H1>'
         b'<P>Welcome <B>reader</B>.<P><IMG SRC="../img/a.png" ALT="logo"><P><DT>term<DD>meaning</HTML>')
DETAILS = '<html><body><p>Intro</p><h2 id="more">Details</h2><p>café au lait</p></body></html>'.encode("cp1252")


def files():
    return {"#SYSTEM": chm_fix.system("My Help", "pages/start.htm", "toc.hhc"), "toc.hhc": HHC,
            "pages/start.htm": START, "pages/details.htm": DETAILS,
            "pages/extra.htm": b"<p>Not in the table.</p>", "img/a.png": odt.PNG, "$WWKeywordLinks/x": b"skip"}


def read(data, name="help.chm"):
    p = Path(tempfile.mkdtemp()) / name
    p.write_bytes(data)
    ctx = Context()
    doc = reader.parse(p, ctx)
    return doc, markdown.render(doc, p.parent / "assets", False, ctx.skipped), ctx


def sample(n=150_000, seed=7):
    rnd = random.Random(seed)
    words = [bytes(rnd.choice(b"abcdefghij") for _ in range(rnd.randint(2, 9))) for _ in range(300)]
    out = bytearray()
    while len(out) < n:
        out += rnd.choice(words) + b" "
        if rnd.random() < 0.01:
            out += bytes([0xE8]) + rnd.randrange(-2000, 2000).to_bytes(4, "little", signed=True)
    return bytes(out[:n])


def test_registered():
    assert reader.FORMATS["chm"] == "chm" and "chm" in reader.BUILT


def test_lzx_round_trip_over_reset_intervals():
    data = sample()
    for kind in (chm_fix.VERBATIM, chm_fix.ALIGNED, chm_fix.STORED):
        for filesize in (0, 12_000_000):
            packed, offsets = chm_fix.lzx(data, kind=kind, filesize=filesize)
            out = b"".join(lzx.decode(packed, offsets[k], 16, min(2 * lzx.FRAME, len(data) - k * lzx.FRAME),
                                      k * lzx.FRAME) for k in range(0, len(offsets), 2))
            assert out == data, (kind, filesize, len(out))


def test_a_match_may_run_past_the_end_of_its_frame():
    data = (b"0123456789abcdef" * 3000)[:2 * lzx.FRAME + 777]
    for kind in (chm_fix.VERBATIM, chm_fix.ALIGNED):
        packed, offsets = chm_fix.lzx(data, kind=kind, frames=3, cross=True)
        assert lzx.decode(packed, 0, 16, len(data)) == data, kind
        assert lzx.decode(packed, 0, 16, len(data) - 1) == data[:-1], kind  # its block goes on past the interval


def test_a_match_copies_a_call_from_a_frame_already_translated_back():
    data = bytearray()
    while len(data) < 2 * lzx.FRAME:  # calls to one target: the same bytes once translated, so matches copy them
        data += b"\xe8" + (5000 - len(data)).to_bytes(4, "little", signed=True) + b"abcdefghijk"
    data = bytes(data[:2 * lzx.FRAME])
    packed, _ = chm_fix.lzx(data, filesize=12_000_000)
    assert lzx.decode(packed, 0, 16, len(data)) == data


def test_lzx_damage_is_reported():
    packed, offsets = chm_fix.lzx(sample(5000))
    for cut in (packed[:40], packed[:-30]):
        try:
            lzx.decode(cut, 0, 16, 5000)
        except ReadError as e:
            assert e.kind == "damaged", e
        else:
            raise AssertionError("a cut stream decoded")
    try:
        lzx.decode(packed, 0, 14, 5000)
    except ReadError as e:
        assert "window" in str(e), e
    else:
        raise AssertionError("a 14-bit window decoded")


def test_pages_follow_the_table_of_contents():
    doc, out, ctx = read(chm_fix.chm(files()))
    assert doc.title == "My Help", doc.title
    heads = [(b.level, b.inlines[0].text) for b in doc.blocks if isinstance(b, Heading)]
    assert heads == [(1, "Guide"), (2, "Elsewhere")], heads
    order = ["# Guide", "# Start Here", "Welcome **reader**.", "![logo](assets/", "meaning", "Intro",
             "## Details", "café au lait", "## Elsewhere", "Not in the table."]
    at = [out.find(w) for w in order]
    assert -1 not in at and at == sorted(at), (list(zip(order, at)), out)
    assert "skip" not in out and not ctx.skipped["chapter"], (out, ctx.skipped)


def test_stored_sections_and_many_directory_chunks():
    many = files()
    many.update({f"pages/p{i:03}.htm": f"<p>page {i}</p>".encode() for i in range(60)})
    for data in (chm_fix.chm(many, compressed=False, chunk=0x200),
                 chm_fix.chm(many, kind=chm_fix.STORED, chunk=0x200),
                 chm_fix.chm(many, window_bits=15, frames=1)):
        help_ = container.Chm(data)
        assert help_.has("/PAGES/P059.HTM") and help_.read("pages/p007.htm") == b"<p>page 7</p>"
        _, out, _ = read(data)
        assert "page 0" in out and "page 59" in out and "café au lait" in out, out


def test_damaged_help_files():
    data = chm_fix.chm(files())
    for bad in (data[:120], b"ITSF" + bytes(200), data[:-200]):
        try:
            read(bad)
        except ReadError as e:
            assert e.kind == "damaged", e
        else:
            raise AssertionError("a damaged help file read")


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

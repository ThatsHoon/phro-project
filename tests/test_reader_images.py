"""Image sniffing, BMP to PNG, asset files and image rendering.

Run: python -I -X utf8 tests/test_reader_images.py
"""
import struct
import sys
import tempfile
import zlib
from contextlib import contextmanager
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

from metafile_fix import emf, emf_rect, emf_textw, wmf, wmf_text  # noqa: E402
from ocr_fix import ocr_stub  # noqa: E402
from reader import images, markdown, raster  # noqa: E402
from reader.model import Cell, Doc, Image, Para, Table, Text  # noqa: E402
from reader.ocr_pixels import Gray  # noqa: E402

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 24
GIF = b"GIF89a" + b"\x00" * 20
EMF = b"\x01\x00\x00\x00" + b"\x00" * 36 + b" EMF" + b"\x00" * 8
WMF = b"\xd7\xcd\xc6\x9a" + b"\x00" * 20


def bmp(w, h, bpp, pixels, palette=b"", comp=0, masks=b"", hdr=40):
    head = struct.pack("<IiiHHIIiiII", hdr, w, h, 1, bpp, comp, len(pixels), 0, 0,
                       len(palette) // 4, 0) + masks
    off = 14 + len(head) + len(palette)
    return b"BM" + struct.pack("<IHHI", off + len(pixels), 0, 0, off) + head + palette + pixels


def idat_of(png):
    pos, out = 8, b""
    while pos < len(png):
        n, tag = struct.unpack(">I4s", png[pos:pos + 8])
        if tag == b"IDAT":
            out += png[pos + 8:pos + 8 + n]
        pos += 12 + n
    return out


def test_sniff():
    assert images.sniff(PNG) == "png"
    assert images.sniff(b"\xff\xd8\xff\xe0" + b"\x00" * 12) == "jpg"
    assert images.sniff(GIF) == "gif"
    assert images.sniff(b"BM" + b"\x00" * 20) == "bmp"
    assert images.sniff(b"II*\x00" + b"\x00" * 12) == "tiff"
    assert images.sniff(b"MM\x00*" + b"\x00" * 12) == "tiff"
    assert images.sniff(b"RIFF\x00\x00\x00\x00WEBPVP8 ") == "webp"
    assert images.sniff(WMF) == "wmf"
    assert images.sniff(b"\x01\x00\x09\x00" + b"\x00" * 12) == "wmf"
    assert images.sniff(b"\x02\x00\x09\x00" + b"\x00" * 12) == "wmf"  # a disk metafile (mtType 2)
    assert images.sniff(EMF) == "emf"
    assert images.sniff(b'<?xml version="1.0"?><svg xmlns="x"/>') == "svg"
    assert images.sniff(b"<svg xmlns='x'></svg>") == "svg"
    assert images.sniff(b"hello") is None
    assert images.sniff(b"\x01\x00\x00\x00" + b"\x00" * 40) is None


def test_bmp24_to_png_pixels():
    # bottom-up: first stored row is the bottom (BL blue, BR white), rows padded to 4 bytes
    pix = b"\xff\x00\x00" + b"\xff\xff\xff" + b"\x00\x00" + b"\x00\x00\xff" + b"\x00\xff\x00" + b"\x00\x00"
    png = images.bmp_to_png(bmp(2, 2, 24, pix))
    assert png[:8] == b"\x89PNG\r\n\x1a\n"
    w, h = struct.unpack(">II", png[16:24])
    assert (w, h) == (2, 2)
    assert png[24:26] == b"\x08\x02"
    raw = zlib.decompress(idat_of(png))
    assert raw == b"\x00\xff\x00\x00\x00\xff\x00" + b"\x00\x00\x00\xff\xff\xff\xff"


def test_bmp_top_down_and_32bit_alpha():
    pix = b"\x01\x02\x03\x80" + b"\x04\x05\x06\x00"  # 2x1 BGRA
    png = images.bmp_to_png(bmp(2, -1, 32, pix))
    assert png[24:26] == b"\x08\x06"
    assert zlib.decompress(idat_of(png)) == b"\x00\x03\x02\x01\x80\x06\x05\x04\x00"
    noalpha = images.bmp_to_png(bmp(1, 1, 32, b"\x01\x02\x03\x00"))
    assert noalpha[24:26] == b"\x08\x02"
    assert zlib.decompress(idat_of(noalpha)) == b"\x00\x03\x02\x01"


def test_bmp8_palette():
    pal = b"\x01\x02\x03\x00" + b"\x00" * 4
    png = images.bmp_to_png(bmp(1, 1, 8, b"\x00\x00\x00\x00", palette=pal))
    assert zlib.decompress(idat_of(png)) == b"\x00\x03\x02\x01"


def test_bmp1_bit_palette():
    pal = b"\x00\x00\x00\x00" + b"\xff\xff\xff\x00"
    png = images.bmp_to_png(bmp(2, 1, 1, b"\x40\x00\x00\x00", palette=pal))  # bits 01
    assert zlib.decompress(idat_of(png)) == b"\x00\x00\x00\x00\xff\xff\xff"


def test_bmp_core_header_and_its_three_byte_palette():
    """An OS/2 bitmap (BITMAPCOREHEADER: 12 bytes, u16 width and height) and its RGBTRIPLE palette."""
    def core(w, h, bpp, pixels, palette=b""):
        head = struct.pack("<IHHHH", 12, w, h, 1, bpp)
        off = 14 + 12 + len(palette)
        return b"BM" + struct.pack("<IHHI", off + len(pixels), 0, 0, off) + head + palette + pixels
    png = images.bmp_to_png(core(1, 1, 24, b"\x00\x00\xff\x00"))
    assert zlib.decompress(idat_of(png)) == b"\x00\xff\x00\x00", png
    png = images.bmp_to_png(core(2, 1, 1, b"\x40\x00\x00\x00", palette=b"\x00\x00\x00" + b"\x01\x02\x03"))
    assert zlib.decompress(idat_of(png)) == b"\x00\x00\x00\x00\x03\x02\x01", png
    assert images.pixel_size(core(3, 2, 24, bytes(24))) == (3, 2)


def test_bmp16_bitfields():
    masks = struct.pack("<III", 0xF800, 0x07E0, 0x001F)
    png = images.bmp_to_png(bmp(1, 1, 16, b"\x00\xf8\x00\x00", masks=masks, comp=3))
    assert zlib.decompress(idat_of(png)) == b"\x00\xff\x00\x00"


def test_bmp_hostile_headers_and_speed():
    import time
    z8 = b"\x00" * 8
    t0 = time.process_time()
    assert images.bmp_to_png(bmp(65535, 65535, 1, z8, palette=z8)) is None
    assert images.bmp_to_png(bmp(2 ** 31 - 1, 1, 24, z8)) is None
    assert images.bmp_to_png(bmp(4097, 4096, 1, z8, palette=z8)) is None  # over the pixel cap
    data = bytearray(bmp(1, 1, 24, b"\x00" * 4))
    struct.pack_into("<I", data, 10, 10 ** 9)
    assert images.bmp_to_png(bytes(data)) is None
    assert time.process_time() - t0 < 1
    pal = b"\x09\x09\x09\x00" + b"\x01\x02\x03\x00"
    png = images.bmp_to_png(bmp(1, 1, 8, b"\x07\x00\x00\x00", palette=pal))  # index 7, 2 entries
    assert zlib.decompress(idat_of(png)) == b"\x00\x00\x00\x00"
    t0 = time.process_time()
    big = images.bmp_to_png(bmp(2000, 2000, 24, bytes(2000 * 3 * 2000)))
    assert big is not None and time.process_time() - t0 < 5
    t0 = time.process_time()
    assert images.bmp_to_png(bmp(4000, 4000, 1, bytes(500 * 4000), palette=z8)) is not None
    assert time.process_time() - t0 < 5


def test_bmp_rle_not_converted():
    data = bmp(1, 1, 8, b"\x00" * 4, palette=b"\x00" * 8, comp=1)
    assert images.bmp_to_png(data) is None
    assert images.bmp_to_png(data[:30]) is None
    assert images.bmp_to_png(bmp(1, 1, 24, b"\x00" * 4)[:-2]) is None
    with tempfile.TemporaryDirectory() as d:
        path, ok = images.Assets(Path(d)).add(data)
        assert path == "assets/img-001.bmp" and ok is False
        assert (Path(d) / "img-001.bmp").exists()


def test_assets_dedupe_and_names():
    with tempfile.TemporaryDirectory() as d:
        a = images.Assets(Path(d) / "assets")
        assert a.add(PNG) == ("assets/img-001.png", True)
        assert a.add(PNG) == ("assets/img-001.png", True)
        assert a.add(GIF) == ("assets/img-002.gif", True)
        assert a.add(EMF) == ("assets/img-003.emf", False)
        assert a.add(b"tiny") == ("", False)
        assert a.add(b"x" * 40) == ("", False)
        assert sorted(p.name for p in (Path(d) / "assets").iterdir()) == [
            "img-001.png", "img-002.gif", "img-003.emf"]
        b = images.Assets(Path(d) / "b")
        assert b.add(bmp(1, 1, 24, b"\x00" * 4)) == ("assets/img-001.png", True)


def test_render_image_links():
    with tempfile.TemporaryDirectory() as d:
        doc = Doc(blocks=[Image(PNG, alt="로고"), Image(EMF)])
        md = markdown.render(doc, Path(d))
        assert "![로고](assets/img-001.png)" in md
        assert md.rstrip().endswith("Not viewable here: assets/img-002.emf")
        assert md.count("Not viewable") == 1
        assert (Path(d) / "img-001.png").exists() and (Path(d) / "img-002.emf").exists()


def test_render_not_viewable_alt_and_list():
    with tempfile.TemporaryDirectory() as d:
        doc = Doc(blocks=[Image(EMF, alt="chart"), Image(WMF), Image(b"tiny", alt="x"), Image(b"tiny")])
        md = markdown.render(doc, Path(d))
        assert md == "[image: chart]\n\n[image: x]\n\nNot viewable here: assets/img-001.emf, assets/img-002.wmf\n"


def test_render_alt_escaping_and_cells():
    with tempfile.TemporaryDirectory() as d:
        md = markdown.render(Doc(blocks=[Image(PNG, alt="a]b\\c")]), Path(d))
        assert md == "![a\\]b\\\\c](assets/img-001.png)\n"
        t = Table([[Cell([Image(PNG, alt="p|q")]), Cell([Para([Text("z")])])]])
        md = markdown.render(Doc(blocks=[t]), Path(d))
        assert md == "![p\\|q](assets/img-001.png)|z\n-|-\n", md


def test_render_images_in_cells():
    with tempfile.TemporaryDirectory() as d:
        t = Table([[Cell([Image(PNG, alt="a")]), Cell([Para([Text("z")])])]])
        md = markdown.render(Doc(blocks=[t]), Path(d))
        assert md == "![a](assets/img-001.png)|z\n-|-\n", md
        t = Table([[Cell([Image(EMF, alt="<e>")]), Cell([Image(WMF)], colspan=2)],
                   [Cell([Para([Text("y")])]), Cell([Para([Text("w")])]), Cell([Para([Text("v")])])]])
        md = markdown.render(Doc(blocks=[t]), Path(d))
        assert md == ("|[image: <e>]|||\n-|-|-\ny|w|v\n\nMerged: B1:C1\n\n"
                      "Not viewable here: assets/img-001.emf, assets/img-002.wmf\n"), md
        inner = Table([[Cell([Image(PNG)]), Cell([Para([Text("n")])])]])
        outer = Table([[Cell([inner]), Cell([Para([Text("o")])])]])
        md = markdown.render(Doc(blocks=[outer]), Path(d))
        assert "![](assets/img-001.png) / n" in md


def test_render_no_images_creates_no_dir():
    with tempfile.TemporaryDirectory() as d:
        target = Path(d) / "assets"
        markdown.render(Doc(blocks=[Para([Text("hi")])]), target)
        assert not target.exists()


def test_truncated_output_keeps_marker_last():
    from reader import limits
    old = limits.MAX_OUTPUT
    limits.MAX_OUTPUT = 300
    try:
        with tempfile.TemporaryDirectory() as d:
            blocks = [Para([Text("line %d " % i * 5)]) for i in range(60)] + [Image(EMF)]
            doc = Doc(blocks=blocks, notes={"n": [Para([Text("note")])]})
            md = markdown.render(doc, Path(d))
    finally:
        limits.MAX_OUTPUT = old
    assert md.rstrip().endswith("(output truncated at 20 MB)")
    assert "Not viewable" not in md


def test_sniff_phase3_kinds():
    wpg = b"\xffWPC" + (16).to_bytes(4, "little") + bytes([1, 0x16, 1, 0]) + bytes(20)
    wpd = b"\xffWPC" + (16).to_bytes(4, "little") + bytes([1, 0x0A, 2, 1]) + bytes(20)
    assert images.sniff(wpg) == "wpg" and images.sniff(wpd) is None
    assert images.sniff(bytes(4) + b"ftypheic" + bytes(20)) == "heic" == images.sniff(bytes(4) + b"ftypmif1" + bytes(20))
    assert images.sniff(bytes(4) + b"ftypheix" + bytes(20)) == "heic"
    assert images.sniff(b"%PDF-1.4\n" + bytes(20)) == "pdf"
    assert not {"wpg", "heic", "pdf"} & images.VIEWABLE
    with tempfile.TemporaryDirectory() as d:
        assert images.Assets(Path(d) / "assets").add(wpg) == ("assets/img-001.wpg", False)


class fake_convert:
    """raster.convert replaced by `fn(kind, data, **kw) -> Figure`; the calls are kept."""

    def __init__(self, fn):
        self.fn, self.calls = fn, []

    def __enter__(self):
        self.old = raster.convert

        def call(kind, data, **kw):
            self.calls.append((kind, kw))
            return self.fn(kind, data, **kw)
        raster.convert = call
        return self

    def __exit__(self, *exc):
        raster.convert = self.old


def test_assets_keep_the_pixel_size_of_what_they_wrote():
    with tempfile.TemporaryDirectory() as d:
        a = images.Assets(Path(d) / "assets")
        p, _ = a.add(gray_png(300, 120))
        q, _ = a.add(bmp(2, 3, 24, b"\x00" * 24))
        e, _ = a.add(EMF)
        assert a.add(gray_png(300, 120))[0] == p and (q, e) == ("assets/img-002.png", "assets/img-003.emf")
        assert a.sizes == {p: (300, 120), q: (2, 3)}, a.sizes


def test_emf_becomes_png_with_text():
    if sys.platform != "win32" or raster.backend() != "gdiplus":
        print("skip: test_emf_becomes_png_with_text (needs Windows GDI+)")
        return
    data = emf([emf_rect(100, 100, 900, 900), emf_textw(200, 400, "Hello")])
    with tempfile.TemporaryDirectory() as d:
        a = images.Assets(Path(d) / "assets")
        path, ok = a.add(data)
        assert (path, ok) == ("assets/img-001.png", True), (path, ok)
        assert (Path(d) / "assets" / "img-001.png").read_bytes()[:8] == b"\x89PNG\r\n\x1a\n"
        assert [p.name for p in (Path(d) / "assets").iterdir()] == ["img-001.png"]
        assert a.lines[path] == ["Hello"] and a.figures == 1 and a.figures_left == 0


def test_empty_figure_is_counted_not_written():
    """A figure with nothing drawn on it is no picture: no file, no link, counted under `empty`."""
    with tempfile.TemporaryDirectory() as d:
        a = images.Assets(Path(d) / "assets")
        assert a.add(wmf([])) == ("", False) and a.add(wmf([])) == ("", False)
        assert a.empty == 1 and a.figures == 0 and a.figures_left == 0 and not (Path(d) / "assets").exists()


def test_same_bytes_convert_once():
    data = wmf([wmf_text(100, 200, b"Hi")])
    with fake_convert(lambda k, b, **kw: raster.Figure(PNG, ["Hi"], {"figure damaged"})) as fc:
        with tempfile.TemporaryDirectory() as d:
            a = images.Assets(Path(d) / "assets")
            assert a.add(data, "x") == ("assets/img-001.png", True)
            assert a.add(data) == ("assets/img-001.png", True)
            assert len(fc.calls) == 1 and a.figures == 1 and a.lines["assets/img-001.png"] == ["Hi"]
            assert a.warnings == {"figure damaged"}


def test_assets_figure_unconverted_and_codepage():
    data = wmf([wmf_text(100, 200, b"Hi")])
    with fake_convert(lambda k, b, **kw: raster.Figure(None, ["Hi"], set())) as fc:
        with tempfile.TemporaryDirectory() as d:
            a = images.Assets(Path(d) / "assets")
            assert a.add(data, codepage="cp949") == ("assets/img-001.wmf", False)
            assert fc.calls == [("wmf", {"codepage": "cp949"})], fc.calls
            assert a.lines["assets/img-001.wmf"] == ["Hi"] and a.figures == 0 and a.figures_left == 1
            assert (Path(d) / "assets" / "img-001.wmf").read_bytes() == data



def test_codepage_part_of_cache_key():
    data = wmf([wmf_text(100, 200, b"Hi")])
    with fake_convert(lambda k, b, **kw: raster.Figure(PNG, [], set())) as fc:
        with tempfile.TemporaryDirectory() as d:
            a = images.Assets(Path(d) / "assets")
            p1 = a.add(data, codepage="cp949")
            p2 = a.add(data, codepage="cp1252")
            assert len(fc.calls) == 2 and p1 != p2, (fc.calls, p1, p2)
            a.add(data, codepage="cp949")
            a.add(data, codepage="cp1252")
            assert len(fc.calls) == 2


def test_convert_error_keeps_original():
    data = wmf([wmf_text(100, 200, b"Hi")])

    def boom(k, b, **kw):
        raise RuntimeError("x")
    with fake_convert(boom):
        with tempfile.TemporaryDirectory() as d:
            a = images.Assets(Path(d) / "assets")
            assert a.add(data) == ("assets/img-001.wmf", False)
            assert (Path(d) / "assets" / "img-001.wmf").read_bytes() == data
            assert a.figures == 0 and a.figures_left == 1 and not a.lines


def png_with(png, **ihdr):
    """`png` with IHDR fields replaced (depth, ctype, interlace) and its CRC rewritten."""
    body = bytearray(png[16:29])
    for name, pos in (("depth", 8), ("ctype", 9), ("interlace", 12)):
        if name in ihdr:
            body[pos] = ihdr[name]
    return png[:8] + images._chunk(b"IHDR", bytes(body)) + png[33:]


def test_png_pixels_reads_own_png():
    rows = [bytes([1, 2, 3, 4, 5, 6, 7, 8, 9]), bytes([10, 11, 12, 13, 14, 15, 16, 17, 18])]
    png = images._png(3, 2, rows, False, 1)
    assert images.png_pixels(png) == (3, 2, 3, b"".join(rows))
    rgba = [bytes([1, 2, 3, 4, 5, 6, 7, 8])]
    assert images.png_pixels(images._png(2, 1, rgba, True)) == (2, 1, 4, rgba[0])
    from reader.ocr_pixels import Gray
    assert images.png_pixels(images.gray_png(Gray(2, 2, b"\x00\x40\x80\xff"))) == (2, 2, 1, b"\x00\x40\x80\xff")
    # a row with filter 1 (Sub) is not read
    raw = b"\x00" + rows[0] + b"\x01" + rows[1]
    sub = png[:33] + images._chunk(b"IDAT", zlib.compress(raw)) + images._chunk(b"IEND", b"")
    assert images.png_pixels(sub) is None
    assert images.png_pixels(png_with(png, interlace=1)) is None
    assert images.png_pixels(png_with(png, depth=16)) is None
    assert images.png_pixels(png_with(png, ctype=3)) is None
    short = png[:33] + images._chunk(b"IDAT", zlib.compress(raw[:-1])) + images._chunk(b"IEND", b"")
    assert images.png_pixels(short) is None
    assert images.png_pixels(b"not a png") is None and images.png_pixels(png[:20]) is None
    # IDAT that inflates past IMAGE_BYTES is cut, not inflated to the end
    from reader import limits
    big = images._png(1000, 1000, [bytes(3000)] * 1000, False)
    old = limits.IMAGE_BYTES
    limits.IMAGE_BYTES = 100_000
    try:
        assert images.png_pixels(big) is None
    finally:
        limits.IMAGE_BYTES = old
    assert images.png_pixels(big)[:3] == (1000, 1000, 3)


def test_png_crop_box():
    rows = [bytes([1, 1, 1, 2, 2, 2, 3, 3, 3, 4, 4, 4]), bytes([5, 5, 5, 6, 6, 6, 7, 7, 7, 8, 8, 8])]
    png = images._png(4, 2, rows, False)
    right = images.png_crop(png, (0.5, 0.0, 1.0, 1.0))
    assert images.png_pixels(right) == (2, 2, 3, bytes([3, 3, 3, 4, 4, 4, 7, 7, 7, 8, 8, 8]))
    one = images.png_crop(png, (0.0, 0.5, 0.25, 1.0))
    assert images.png_pixels(one) == (1, 1, 3, bytes([5, 5, 5]))
    assert images.png_crop(b"not a png", (0, 0, 1, 1)) is None
    assert images.png_crop(png, (0.9, 0.9, 0.9, 0.9)) is not None  # an empty box still keeps one pixel
    assert images.png_crop(png, (float("nan"), 0, 1, 1)) is None


# ---- which pictures OCR reads, through the stand-in worker (tests/ocr_stub_worker.py)

TWO = {"page": {"w": 200, "h": 100, "angle": 0.0, "turn": 0, "engine": "stub", "version": "1",
                "words": [{"text": t, "x": x, "y": 20, "w": 40, "h": 16, "line": 0, "conf": None}
                          for t, x in (("Total", 10), ("120", 60))]}}


@contextmanager
def reading(**conf):
    """An OCR session on the stand-in worker; yields the (w, h, kind) of every bitmap it is given."""
    with ocr_stub(**conf) as (_, sent):
        yield sent


def gray_png(w, h, shade=250):
    rows = [bytes([shade]) * w] * h
    rows[h // 2] = bytes(w)
    return images.gray_png(Gray(w, h, b"".join(rows)))


def render(*blocks):
    return markdown.render(Doc(blocks=list(blocks)), Path(tempfile.mkdtemp()))


def test_small_picture_not_read():
    with reading(answer=TWO) as sent:
        out = render(Image(gray_png(63, 20)), Image(gray_png(20, 63)))
    assert sent == [] and "Picture text" not in out, (sent, out)
    with reading(answer=TWO) as sent:
        out = render(Image(gray_png(64, 20)))
    assert sent == [(64, 20, "picture")] and "Picture text: Total 120" in out, (sent, out)


def test_pixel_size_from_header():
    png = gray_png(70, 30)
    gif = b"GIF89a" + struct.pack("<HH", 300, 20) + bytes(8)
    bmp = b"BM" + bytes(16) + struct.pack("<ii", 40, -500) + bytes(8)
    app0 = b"\xff\xe0" + struct.pack(">H", 16) + b"JFIF" + bytes(10)
    sof2 = b"\xff\xc2" + struct.pack(">HBHH", 17, 8, 90, 120) + bytes(12)
    jpg = b"\xff\xd8" + app0 + b"\xff\xdb" + struct.pack(">H", 4) + bytes(2) + sof2
    assert [images.pixel_size(x) for x in (png, gif, bmp, jpg)] == [(70, 30), (300, 20), (40, 500), (120, 90)]
    tiff = b"II*\x00" + bytes(16)
    assert [images.pixel_size(x) for x in (tiff, png[:20], jpg[:30], b"\xff\xd8\xff\xd9")] == [None] * 4

def test_metafile_not_read_as_picture():
    with reading(answer=TWO) as sent:
        out = render(Image(wmf([wmf_text(5, 5, b"Q")])), Image(EMF))
    assert sent == [] and "Picture text" not in out, (sent, out)


def test_same_picture_read_once():
    a, b = gray_png(80, 80), gray_png(80, 80, shade=240)
    with reading(answer=TWO) as sent:
        out = render(Image(a), Para([Text("x")]), Image(a, alt="again"), Image(b))
    assert sent == [(80, 80, "picture")] * 2, sent
    assert out.count("Picture text: Total 120") == 3, out


def test_page_image_not_read_again():
    with reading(answer=TWO) as sent:
        out = render(Image(gray_png(80, 80), alt="Scanned page 1", ocr="page"))
    assert sent == [] and out == "![Scanned page 1 80x80](assets/img-001.png)\n", (sent, out)


def test_bmp_picture_read():
    with reading(answer=TWO) as sent:
        row = bytes([200]) * 210 + b"\0\0"
        out = render(Image(bmp(70, 70, 24, bytes(3) + row[3:] + row * 69)))
    assert sent == [(70, 70, "picture")], sent
    assert out == "![70x70](assets/img-001.png)\n\nPicture text: Total 120\n", out


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_"):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

"""pdfnative annotations, form fields, the outline and page images: links of four schemes,
comments with replies, filled AcroForm values, outline entries, the XFA and attachment flags, and
images as JPEG bytes or a stdlib PNG.

Run: python -I -X utf8 tests/test_reader_pdf_annots.py
"""
import struct
import sys
import time
import zlib
from collections import Counter
from dataclasses import replace
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

from pdf_fix import (JPEG, Name, Ref, Stream, acroform, embedded_file, image_xobject, link_annot,  # noqa: E402
                     outline_items, popup, simple_pdf, text_annot, widget)

from reader import images as reader_images  # noqa: E402
from reader.formats.pdf_layout import Comment, PageImage  # noqa: E402
from reader.pdfnative import annotations as an  # noqa: E402
from reader.pdfnative import images as im  # noqa: E402
from reader.pdfnative.objects import PDFRef  # noqa: E402
from reader.pdfnative.structure import PDFFile  # noqa: E402

RECT = (72, 710, 120, 730)
PAGE = Ref(4)


def with_annots(annots, **kw):
    """(PDFFile, page dict) of a one-page pdf whose /Annots are objects 100 and up."""
    objects = {100 + i: a for i, a in enumerate(annots)}
    objects.update(kw.pop("extra_objects", {}))
    pf = PDFFile(simple_pdf([b""], page_extra={"Annots": [Ref(100 + i) for i in range(len(annots))]},
                            extra_objects=objects, **kw))
    return pf, pf.pages()[0][0]


def with_form(fields, **kw):
    objects = acroform(fields)
    objects.update(kw.pop("extra_objects", {}))
    catalog = dict(kw.pop("catalog", {}), AcroForm=Ref(200))
    return PDFFile(simple_pdf([b""], catalog=catalog, extra_objects=objects, **kw))


def tx(value, name="t", **more):
    return widget(RECT, PAGE, T=name, FT=Name("Tx"), V=value, **more)


def png_pixels(data):
    """(width, height, rows of (r, g, b)) of a PNG made by images._png (colour type 2, filter 0)."""
    assert data[:8] == b"\x89PNG\r\n\x1a\n"
    pos, idat, size = 8, b"", None
    while pos < len(data):
        n, tag = struct.unpack_from(">I4s", data, pos)
        body = data[pos + 8:pos + 8 + n]
        if tag == b"IHDR":
            size = struct.unpack(">II", body[:8])
            assert body[8:10] == b"\x08\x02"
        elif tag == b"IDAT":
            idat += body
        pos += 12 + n
    w, h = size
    raw = zlib.decompress(idat)
    rows = []
    for y in range(h):
        line = raw[y * (1 + 3 * w):(y + 1) * (1 + 3 * w)]
        assert line[0] == 0
        rows.append([tuple(line[1 + 3 * x:4 + 3 * x]) for x in range(w)])
    return w, h, rows


def get_image(stream, extra=None):
    objects = {100: stream}
    objects.update(extra or {})
    pf = PDFFile(simple_pdf([b""], extra_objects=objects))
    return pf, pf.resolve(PDFRef(100, 0))


def decode(stream, extra=None):
    """The PageImage of an image stream, its samples decoded and written as a PNG (flat or not) in `data`."""
    pf, s = get_image(stream, extra)
    got = im.image(pf, s)
    if got.load is not None:
        rows = im._rows_of(pf, im._direct(pf, s), *got.px)
        got = replace(got, data=None if rows is None else reader_images._png(*got.px, rows, False), load=None)
    return got


# -- links --

def test_uri_links():
    pf, page = with_annots([link_annot(RECT, "https://ex.org/a")])
    links, comments, cut = an.page_annots(pf, page)
    assert links == [(RECT, "https://ex.org/a")] and comments == [] and not cut


def test_link_schemes():
    goto = {"Type": Name("Annot"), "Subtype": Name("Link"), "Rect": list(RECT),
            "A": {"S": Name("GoTo"), "D": [PAGE, Name("Fit")]}}
    launch = {"Type": Name("Annot"), "Subtype": Name("Link"), "Rect": list(RECT),
              "A": {"S": Name("Launch"), "F": "x.exe"}}
    pf, page = with_annots([link_annot(RECT, "mailto:a@ex.org"), link_annot(RECT, "ftp://ex.org/f"),
                            link_annot(RECT, "javascript:alert(1)"), goto, launch,
                            link_annot(RECT, "java\tscript:alert(1)"),
                            link_annot(RECT, "file:///etc/passwd")])
    links, comments, cut = an.page_annots(pf, page)
    assert [u for _b, u in links] == ["mailto:a@ex.org", "ftp://ex.org/f"]
    assert comments == [] and not cut
    assert an.SCHEMES == ("http", "https", "mailto", "ftp")


# -- comments --

def test_comments_kinds():
    pf, page = with_annots([text_annot(RECT, "one", author="Ann"),
                            text_annot(RECT, "two", author="Ann", subtype="FreeText"),
                            text_annot(RECT, "three", author="Ann", subtype="Highlight")])
    links, comments, cut = an.page_annots(pf, page)
    assert comments == [Comment("Ann", "one", False), Comment("Ann", "two", False),
                        Comment("Ann", "three", False)]
    assert links == [] and not cut


def test_comment_reply_order():
    pf, page = with_annots([text_annot(RECT, "reply", author="Bo", irt=Ref(101)),
                            text_annot(RECT, "parent", author="Ann")])
    _l, comments, _c = an.page_annots(pf, page)
    assert [c.text for c in comments] == ["parent", "reply"]


def test_popup_and_hidden():
    pf, page = with_annots([text_annot(RECT, "shown", author="Ann"), popup(Ref(100)),
                            text_annot(RECT, "hid", author="Ann", flags=2)])
    _l, comments, _c = an.page_annots(pf, page)
    assert comments == [Comment("Ann", "shown", False), Comment("Ann", "hid", True)]


def test_annot_caps():
    pf, page = with_annots([text_annot(RECT, f"n{i}") for i in range(257)])
    _l, comments, cut = an.page_annots(pf, page)
    assert len(comments) == 256 and cut["annotation"] == 1 and an.PDF_ANNOTS == 256
    pf, page = with_annots([text_annot(RECT, "a" * 70_000)])
    _l, comments, cut = an.page_annots(pf, page)
    assert len(comments) == 1 and len(comments[0].text) == 65_536 and cut["annotation"] == 1


def test_order_comments_pure():
    parent, reply, other = Comment("a", "p", False), Comment("b", "r", False), Comment("c", "o", False)
    assert an.order_comments([("r", "p", reply), ("p", None, parent)]) == [parent, reply]
    # a reply to an unknown parent stays where it is; a reply cycle is listed once
    assert an.order_comments([("o", "gone", other), ("p", None, parent)]) == [other, parent]
    a, b = Comment("a", "a", False), Comment("b", "b", False)
    assert an.order_comments([("a", "b", a), ("b", "a", b)]) == [a, b]


# -- fields --

def test_field_tu_label():
    pf = with_form([{"T": "topmostSubform[0]", "Kids": [
        {"T": "Page1[0]", "Kids": [tx("Kim", "f1_01[0]", TU="Name")]}]}])
    assert an.fields(pf, Counter()) == {0: [("Name", "Kim", False, RECT)]}


def test_field_partial_name():
    pf = with_form([{"T": "topmostSubform[0]", "Kids": [
        {"T": "Page1[0]", "Kids": [tx("Kim", "f1_01[0]")]}]}])
    assert an.fields(pf, Counter()) == {0: [("f1_01[0]", "Kim", False, RECT)]}


def test_checkbox_radio():
    box = widget(RECT, PAGE, T="Agree", FT=Name("Btn"), V=Name("Yes"))
    off = widget(RECT, PAGE, T="Skip", FT=Name("Btn"), V=Name("Off"))
    radio = {"T": "Pick", "FT": Name("Btn"), "Ff": 1 << 15, "V": Name("Two"),
             "Kids": [widget(RECT, PAGE), widget(RECT, PAGE)]}
    pf = with_form([box, off, radio])
    assert an.fields(pf, Counter()) == {0: [("Agree (checkbox)", "checked", False, RECT),
                                            ("Skip (checkbox)", "not checked", False, RECT),
                                            ("Pick (radio button)", "Two", False, RECT)]}


def test_empty_sig_button():
    # an empty field is out as (empty), a signed signature as signed; a push button is no field
    sig = widget(RECT, PAGE, T="s", FT=Name("Sig"), V={"Type": Name("Sig")})
    push = widget(RECT, PAGE, T="p", FT=Name("Btn"), Ff=1 << 16, V="x")
    pf = with_form([tx("", "e"), sig, push])
    assert an.fields(pf, Counter()) == {0: [("e", "(empty)", False, RECT), ("s (signature)", "signed", False, RECT)]}


def test_field_newlines_and_cut():
    cut = Counter()
    pf = with_form([tx("a\nb", "n"), tx("c\r\nd", "m"), tx("x" * 2_500, "long")])
    got = an.fields(pf, cut)[0]
    assert got[0] == ("n", "a / b", False, RECT) and got[1] == ("m", "c / d", False, RECT)
    assert len(got[2][1]) == 2_000 and cut["field"] == 1


def test_field_entry_pure():
    assert an.field_entry("Name", "a.b", "Kim", "text") == ("Name", "Kim", False)
    assert an.field_entry(None, "a.b", "x", "text") == ("b", "x", False)
    assert an.field_entry(None, "c", "Off", "check") == ("c (checkbox)", "not checked", False)
    assert an.field_entry(None, "c", "Yes", "check") == ("c (checkbox)", "checked", False)
    assert an.field_entry(None, "s", "v", "sig") == ("s (signature)", "signed", False)
    assert an.field_entry(None, "s", None, "sig") == ("s (signature)", "(empty)", False)
    assert an.field_entry(None, "p", "v", "push") is None
    assert an.field_entry(None, "e", "", "text") == ("e", "(empty)", False)
    assert an.field_entry(None, "r", "Off", "radio") == ("r (radio button)", "(empty)", False)
    assert an.field_entry(None, "l", ["x", "y"], "choice") == ("l (choice)", "x, y", False)
    assert an.field_entry(None, "l", "a\nb", "choice") == ("l (choice)", "a / b", False)
    opts = [("x", "Ex"), ("y", "Why")]
    assert an.field_entry(None, "l", ["x", "y"], "choice", opts) == ("l (choice: Ex, Why)", "Ex, Why", False)
    many = [(str(i), "o%d" % i) for i in range(an.FIELD_OPTIONS + 1)]
    label, value, _cut = an.field_entry(None, "m", "3", "choice", many)
    assert label.endswith(", o63, …)") and value == "o3", (label, value)
    label, value, cut = an.field_entry(None, "t", "x" * 2_500, "text")
    assert len(value) == 2_000 and cut is True


def test_field_tree_cycle():
    start = time.process_time()
    objects = {200: {"Fields": [Ref(201)]},
               201: {"T": "a", "Kids": [Ref(202), Ref(203)]},
               202: {"T": "b", "Parent": Ref(201), "Kids": [Ref(201)]},
               203: widget(RECT, PAGE, T="v", FT=Name("Tx"), V="one", Parent=Ref(201))}
    pf = PDFFile(simple_pdf([b""], catalog={"AcroForm": Ref(200)}, extra_objects=objects))
    got = an.fields(pf, Counter())
    assert got == {0: [("v", "one", False, RECT)]} and time.process_time() - start < 1


def test_field_depth_cap():
    node = tx("deep", "leaf")
    for i in range(40):
        node = {"T": f"p{i}", "Kids": [node]}
    cut = Counter()
    pf = with_form([node])
    assert an.fields(pf, cut) == {} and cut["field"] >= 1


def test_field_page_scan():
    # no /P: the page whose /Annots lists the widget gets the field
    w = widget(RECT, None, T="t", FT=Name("Tx"), V="v")
    objects = acroform([w])
    pf = PDFFile(simple_pdf([b"", b""], catalog={"AcroForm": Ref(200)}, extra_objects=objects,
                            page_extra=[{}, {"Annots": [Ref(201)]}]))
    assert an.fields(pf, Counter()) == {1: [("t", "v", False, RECT)]}


def test_field_on_no_page():
    # a filled field that no page names still shows: on the first page, uncounted
    w = widget(RECT, None, T="t", FT=Name("Tx"), V="v")
    cut = Counter()
    pf = PDFFile(simple_pdf([b"", b""], catalog={"AcroForm": Ref(200)}, extra_objects=acroform([w])))
    assert an.fields(pf, cut) == {0: [("t", "v", False, None)]} and not cut


def test_field_choice_list():
    ch = widget(RECT, PAGE, T="c", FT=Name("Ch"), V=["x", "y"])
    pf = with_form([ch])
    assert an.fields(pf, Counter()) == {0: [("c (choice)", "x, y", False, RECT)]}


def test_xfa_attachment():
    pf = PDFFile(simple_pdf([b""], catalog={"AcroForm": {"Fields": [], "XFA": []}}))
    assert an.has_xfa(pf) is True and an.attachments(pf) == []
    pf = PDFFile(simple_pdf([b""], catalog={"AcroForm": {"Fields": []}}))
    assert an.has_xfa(pf) is False
    pf = PDFFile(simple_pdf([b""], catalog={"Names": {"EmbeddedFiles": {"Names": []}}}))
    assert an.attachments(pf) == [] and an.has_xfa(pf) is False
    tree = {"Kids": [{"Names": [b"b.txt", Ref(500)]}, {"Names": [b"c", Ref(502)]}]}
    files = {**embedded_file(500, "b.txt", b"hello"), **embedded_file(502, "c.csv", kind="text/csv")}
    pf = PDFFile(simple_pdf([b""], catalog={"Names": {"EmbeddedFiles": tree}}, extra_objects=files))
    assert an.attachments(pf) == [("b.txt", 5, "text/plain", None, None), ("c.csv", 3, "text/csv", None, None)]
    pf, _page = with_annots([dict(text_annot(RECT, "f", subtype="FileAttachment"), FS=Ref(500))],
                            extra_objects=embedded_file(500, "x.xlsx"))
    assert an.attachments(pf) == [("x.xlsx", 3, "text/plain", 0, RECT)]


def test_encrypted_payload():
    """An unencrypted wrapper (ISO 32000-2 7.6.7): a file of /AF with /AFRelationship /EncryptedPayload and an /EP
    dictionary names its payload's crypt filter; any other file has none."""
    wrapped = embedded_file(500, "Protected.pdf", AFRelationship=Name("EncryptedPayload"),
                            EP={"Type": Name("EncryptedPayload"), "Subtype": Name("MicrosoftIRMServices")})
    pf = PDFFile(simple_pdf([b""], catalog={"AF": [Ref(500)], "Names": {"EmbeddedFiles": {"Names": [b"p", Ref(500)]}}},
                            extra_objects=wrapped))
    assert an.encrypted_payload(pf) == "MicrosoftIRMServices"
    pf = PDFFile(simple_pdf([b""], catalog={"Names": {"EmbeddedFiles": {"Names": [b"a", Ref(500)]}}},
                            extra_objects=embedded_file(500, "a.txt")))
    assert an.encrypted_payload(pf) is None


def test_page_labels():
    """ISO 32000-1 12.4.2: each range's prefix, start and style; a page before the first range has no label."""
    labels = {"Nums": [1, {"S": Name("r")}, 3, {"S": Name("D"), "St": 45}, 5, {"P": b"A-", "S": Name("A"), "St": 26},
                       7, {"P": b"Cover"}]}
    pf = PDFFile(simple_pdf([b""] * 8, catalog={"PageLabels": labels}))
    assert an.page_labels(pf, 8) == {1: "i", 2: "ii", 3: "45", 4: "46", 5: "A-Z", 6: "A-AA", 7: "Cover"}
    pf = PDFFile(simple_pdf([b""] * 2, catalog={"PageLabels": {"Kids": [{"Nums": [0, {"S": Name("R"), "St": 4}]}]}}))
    assert an.page_labels(pf, 2) == {0: "IV", 1: "V"}


# -- outline --

def outline_pdf(items, **kw):
    objects = outline_items(items)
    mutate = kw.pop("mutate", None)
    if mutate:
        mutate(objects)
    return PDFFile(simple_pdf([b"", b""], catalog={"Outlines": Ref(300)}, extra_objects=objects, **kw))


PAGES = {PDFRef(4, 0): 0, PDFRef(6, 0): 1}


def test_outline():
    items = [(1, "Intro", 0), (2, "Part", 1)]
    assert an.outline(outline_pdf(items), PAGES) == [(*it, None) for it in items]
    items = [(1, "A", 0), (2, "A1", 1), (2, "A2", 1), (1, "B", 1)]
    assert an.outline(outline_pdf(items), PAGES) == [(*it, None) for it in items]
    assert an.outline(outline_pdf([]), PAGES) == []


def test_outline_top():
    # the y an /XYZ, /FitH or /FitBH destination shows at the top; none for /Fit
    def views(objects):
        objects[301]["Dest"] = [Ref(4), Name("XYZ"), 0, 640, 0]
        objects[302]["Dest"] = [Ref(6), Name("FitH"), 300.5]
        objects[303]["Dest"] = [Ref(6), Name("XYZ"), None, None, None]

    pf = outline_pdf([(1, "A", 0), (1, "B", 1), (1, "C", 1), (1, "D", 1)], mutate=views)
    assert an.outline(pf, PAGES) == [(1, "A", 0, 640.0), (1, "B", 1, 300.5), (1, "C", 1, None), (1, "D", 1, None)]


def test_outline_cycle():
    def loop(objects):
        objects[302]["Next"] = Ref(301)
        objects[301]["First"] = Ref(301)

    pf = outline_pdf([(1, "Intro", 0), (1, "End", 1)], mutate=loop)
    assert an.outline(pf, PAGES) == [(1, "Intro", 0, None), (1, "End", 1, None)]


def test_outline_caps():
    pf = outline_pdf([(1, f"s{i}", 0) for i in range(1_001)])
    got = an.outline(pf, PAGES)
    assert len(got) == 1_000 and pf.cuts["outline"] == 1
    assert an.OUTLINE_ITEMS == 1_000 and an.OUTLINE_DEPTH == 32
    pf = outline_pdf([(d, f"d{d}", 0) for d in range(1, 41)])
    got = an.outline(pf, PAGES)
    assert len(got) == 32 and got[-1][0] == 32 and pf.cuts["outline"] == 1


def test_outline_named_dest_and_action():
    objects = outline_items([(1, "Chap", 0), (1, "Sec", 0), (1, "Web", 0), (1, "Lost", 0),
                             (1, "Dict", 0)])
    objects[301]["Dest"] = Name("chap")  # the catalog's /Dests dictionary
    del objects[302]["Dest"]
    objects[302]["A"] = {"S": Name("GoTo"), "D": b"sec"}  # the /Names /Dests name tree
    del objects[303]["Dest"]
    objects[303]["A"] = {"S": Name("URI"), "URI": "https://ex.org"}
    objects[304]["Dest"] = b"nope"
    objects[305]["Dest"] = b"zzz"  # a name tree value that is a dictionary with /D
    objects[400] = {"Names": [b"sec", [Ref(4), Name("Fit")], b"zzz", {"D": [Ref(6), Name("Fit")]}]}
    pf = PDFFile(simple_pdf([b"", b""], extra_objects=objects, catalog={
        "Outlines": Ref(300), "Dests": {"chap": [Ref(6), Name("Fit")]}, "Names": {"Dests": Ref(400)}}))
    assert an.outline(pf, PAGES) == [(1, "Chap", 1, None), (1, "Sec", 0, None), (1, "Dict", 1, None)]
    assert pf.cuts["outline"] == 2  # the web link and the missing name have no page: dropped, counted


def test_page_index():
    pf = outline_pdf([(1, "x", 0)])
    assert an.page_index(pf) == PAGES


# -- images --

def test_image_dct_kept():
    got = decode(image_xobject(8, 8, filter="DCTDecode", data=JPEG))
    assert isinstance(got, PageImage) and got.data == JPEG and got.kind == "jpg" and got.px == (8, 8)
    assert JPEG[:3] == b"\xff\xd8\xff"


def test_image_gray_png():
    data = bytes(range(256)) * 7
    got = decode(image_xobject(40, 40, data=data[:1600]))
    assert reader_images.sniff(got.data) == "png" and got.px == (40, 40) and got.kind == "png"
    w, h, rows = png_pixels(got.data)
    assert (w, h) == (40, 40) and rows[0][3] == (3, 3, 3) and rows[1][0] == (40, 40, 40)


def test_image_gray_low_bpc():
    got = decode(image_xobject(8, 1, bpc=1, data=bytes([0b10100000])))
    assert [p[0] for p in png_pixels(got.data)[2][0]] == [255, 0, 255, 0, 0, 0, 0, 0]
    got = decode(image_xobject(3, 1, bpc=2, data=bytes([0b00011011])))
    assert [p[0] for p in png_pixels(got.data)[2][0]] == [0, 85, 170]
    got = decode(image_xobject(2, 1, bpc=4, data=bytes([0x0F])))
    assert [p[0] for p in png_pixels(got.data)[2][0]] == [0, 255]
    assert decode(image_xobject(2, 1, bpc=16, data=bytes(4))).data is None


def test_image_indexed_png():
    palette = bytes([10, 20, 30, 200, 100, 50, 7, 8, 9])
    got = decode(image_xobject(2, 1, cs="Indexed", bpc=4, palette=palette, data=bytes([0x10])))
    w, h, rows = png_pixels(got.data)
    assert rows[0] == [(200, 100, 50), (10, 20, 30)]
    got = decode(image_xobject(2, 1, cs="Indexed", bpc=8, palette=palette, data=bytes([2, 0])))
    assert png_pixels(got.data)[2][0] == [(7, 8, 9), (10, 20, 30)]
    # an index past the palette is black, not an error
    got = decode(image_xobject(1, 1, cs="Indexed", bpc=8, palette=palette, data=bytes([9])))
    assert png_pixels(got.data)[2][0] == [(0, 0, 0)]


def test_image_indexed_gray_base():
    cs = [Name("Indexed"), Name("DeviceGray"), 1, bytes([5, 250])]
    got = decode(image_xobject(2, 1, cs=cs, bpc=8, data=bytes([1, 0])))
    assert png_pixels(got.data)[2][0] == [(250, 250, 250), (5, 5, 5)]


def test_image_icc_and_cal():
    pixels = bytes([1, 2, 3, 4, 5, 6])
    got = decode(image_xobject(2, 1, cs=[Name("ICCBased"), Ref(101)], data=pixels),
                 {101: Stream({"N": 3}, b"")})
    assert png_pixels(got.data)[2][0] == [(1, 2, 3), (4, 5, 6)]
    got = decode(image_xobject(2, 1, cs=[Name("ICCBased"), Ref(101)], data=bytes([9, 8])),
                 {101: Stream({"N": 1}, b"")})
    assert png_pixels(got.data)[2][0] == [(9, 9, 9), (8, 8, 8)]
    got = decode(image_xobject(1, 1, cs=[Name("CalRGB"), {"WhitePoint": [1, 1, 1]}], data=pixels[:3]))
    assert png_pixels(got.data)[2][0] == [(1, 2, 3)]
    got = decode(image_xobject(1, 1, cs=[Name("CalGray"), {"WhitePoint": [1, 1, 1]}], data=b"\x07"))
    assert png_pixels(got.data)[2][0] == [(7, 7, 7)]
    assert decode(image_xobject(1, 1, cs=[Name("ICCBased"), Ref(101)], data=bytes(4)),
                  {101: Stream({"N": 4}, b"")}).data is None


def test_image_predictor_rgb():
    rows = [[(10, 20, 30), (11, 22, 33), (15, 25, 35)], [(0, 0, 0), (1, 1, 1), (2, 2, 2)]]
    raw = b""
    for row in rows:  # PNG filter type 1 (Sub), bytes per pixel 3
        flat = bytes(c for px in row for c in px)
        raw += b"\x01" + bytes((flat[i] - (flat[i - 3] if i >= 3 else 0)) & 255
                               for i in range(len(flat)))
    parms = {"Predictor": 15, "Columns": 3, "Colors": 3, "BitsPerComponent": 8}
    got = decode(image_xobject(3, 2, cs="DeviceRGB", data=raw, parms=parms))
    assert got.kind == "png" and png_pixels(got.data)[2] == rows


def test_image_unfiltered_and_decode_invert():
    got = decode(image_xobject(2, 1, filter=None, data=bytes([0, 255])))
    assert [p[0] for p in png_pixels(got.data)[2][0]] == [0, 255]
    s = image_xobject(2, 1, filter=None, data=bytes([0, 255]))
    s.dictionary["Decode"] = [1, 0]
    assert [p[0] for p in png_pixels(decode(s).data)[2][0]] == [255, 0]


def test_image_not_viewable():
    for name, kind in (("JPXDecode", "jpx"), ("CCITTFaxDecode", "ccitt"), ("JBIG2Decode", "jbig2")):
        got = decode(image_xobject(8, 8, filter=name, data=b"xx"))
        assert got.data is None and got.kind == kind and got.px == (8, 8), name
    got = decode(image_xobject(4, 4, cs="DeviceCMYK"))
    assert got.data is None and got.kind == "raw"
    got = decode(image_xobject(5_000, 5_000))
    assert got.data is None and got.px == (5_000, 5_000)
    got = decode(image_xobject(4, 4, data=bytes(3)))  # fewer samples than the size needs
    assert got.data is None
    got = decode(image_xobject(4, 4, cs=[Name("Separation"), Name("Spot"), Name("DeviceRGB"), {}]))
    assert got.data is None
    got = decode(image_xobject(2, 2, filter="DCTDecode", data=b"not a jpeg"))
    assert got.data is None


def test_image_indexed_base_loop():
    # an Indexed base that is the same array: no recursion, no image
    loop = [Name("Indexed"), Ref(101), 1, bytes(6)]
    got = decode(image_xobject(2, 1, cs=Ref(101), data=bytes(2)), {101: loop})
    assert got.data is None and got.kind == "raw"
    # an Indexed base that is another Indexed space, or does not resolve, gives no image either
    inner = [Name("Indexed"), Name("DeviceRGB"), 1, bytes(6)]
    outer = [Name("Indexed"), Ref(102), 1, bytes(2)]
    assert decode(image_xobject(2, 1, cs=Ref(101), data=bytes(2)), {101: outer, 102: inner}).data is None
    assert decode(image_xobject(2, 1, cs=[Name("Indexed"), Ref(150), 1, bytes(6)], data=bytes(2))).data is None


def test_image_indirect_filter():
    s = image_xobject(8, 8, filter="DCTDecode", data=JPEG)
    s.dictionary["Filter"] = Ref(101)
    got = decode(s, {101: Name("DCTDecode")})
    assert got.data == JPEG and got.kind == "jpg"
    raw = zlib.compress(bytes([0, 255]))
    s = image_xobject(2, 1, filter=None, data=raw)
    s.dictionary["Filter"] = [Ref(101)]
    got = decode(s, {101: Name("FlateDecode")})
    assert [p[0] for p in png_pixels(got.data)[2][0]] == [0, 255]
    rows = bytes([2, 7]) + bytes([2, 0])  # PNG Up filter: two rows of one gray pixel
    s = image_xobject(1, 2, filter=None, data=zlib.compress(rows))
    s.dictionary["Filter"] = Name("FlateDecode")
    s.dictionary["DecodeParms"] = Ref(102)
    got = decode(s, {102: {"Predictor": 15, "Columns": 1}})
    assert [r[0][0] for r in png_pixels(got.data)[2]] == [7, 7]


def test_field_kids_shared_array():
    # many nodes share one 100,000-entry /Kids array: the work stays bounded
    nodes = 1_000
    objects = {200: {"Fields": [Ref(1000)]}, 450: [Ref(1000 + i % nodes) for i in range(100_000)]}
    for i in range(nodes):
        objects[1000 + i] = {"T": f"n{i}", "Kids": Ref(450)}
    pf = PDFFile(simple_pdf([b""], catalog={"AcroForm": Ref(200)}, extra_objects=objects))
    cut = Counter()
    start = time.process_time()
    assert an.fields(pf, cut) == {}
    assert time.process_time() - start < 2 and cut["field"] >= 1
    # a field with more widgets than the cap reads the first ones and counts the rest
    objects = {200: {"Fields": [Ref(201)]}, 450: [Ref(202)] * 10_500,
               201: {"T": "r", "FT": Name("Btn"), "Ff": 1 << 15, "V": Name("A"), "Kids": Ref(450)},
               202: widget(RECT, PAGE)}
    pf = PDFFile(simple_pdf([b""], catalog={"AcroForm": Ref(200)}, extra_objects=objects))
    cut = Counter()
    assert an.fields(pf, cut) == {0: [("r (radio button)", "A", False, RECT)]} and cut["field"] == 1 and an.FIELD_KIDS == 10_000


def test_page_index_shared_kids():
    nodes = 1_000
    objects = {450: [Ref(4)] + [Ref(2000 + i % nodes) for i in range(99_999)]}
    for i in range(nodes):
        objects[2000 + i] = {"Type": Name("Pages"), "Kids": Ref(450)}
    pf = PDFFile(simple_pdf([b""], extra_objects=objects, catalog={"Pages": Ref(2000)}))
    pf._pages = [(pf.resolve(PDFRef(4, 0)), {})]  # skip the page walk: it is another module's work
    start = time.process_time()
    assert an.page_index(pf) == {PDFRef(4, 0): 0} and time.process_time() - start < 2


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

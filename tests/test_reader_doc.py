"""Word 97-2003 (.doc) reader: FIB, piece table, story text with code pages, special characters, fields, hostile input.

Run: python -I -X utf8 tests/test_reader_doc.py
"""
import struct
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import reader  # noqa: E402
from reader import limits, markdown  # noqa: E402
from reader.containers.cfb import Compound  # noqa: E402
from reader.formats import doc, doc_fib  # noqa: E402
from reader.limits import ReadError  # noqa: E402
from reader.model import Context  # noqa: E402
from reader_fix import DOC_EXTRA, make_cfb, make_doc, make_zip  # noqa: E402

W = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"


def tmp():
    return Path(tempfile.mkdtemp())


def u16(n):
    return struct.pack("<H", n)


def u32(n):
    return struct.pack("<I", n)


def doc_file(pieces, name="a.doc", **kw):
    return make_doc(tmp() / name, pieces, **kw)


def parse(path):
    ctx = Context()
    return doc.parse(Path(path), ctx), ctx


def md(path, hidden=False):
    d, ctx = parse(path)
    return markdown.render(d, tmp() / "assets", hidden, ctx.skipped)


def denied(path, kind):
    try:
        parse(path)
    except ReadError as e:
        assert e.kind == kind, e
        return e
    raise AssertionError(f"expected ReadError {kind}")


def streams_of(path):
    with Compound(path) as cf:
        return {n: cf.read(n) for n in cf.names()}


def clx(cps, pcds, prcs=()):
    """A Clx: Prc records (clxt 1, u16 cb, grpprl), then the Pcdt (clxt 2, u32 lcb, PlcPcd). pcds are (fc, prm)."""
    plc = b"".join(u32(c) for c in cps) + b"".join(u16(0) + u32(f) + u16(p) for f, p in pcds)
    return b"".join(b"\x01" + u16(len(g)) + g for g in prcs) + b"\x02" + u32(len(plc)) + plc


# ---- text and code pages
def test_unicode_text():
    assert md(doc_file([("안녕하세요\r두 번째\r", False)])) == "안녕하세요\n\n두 번째\n"


def test_compressed_cp1252():
    assert md(doc_file([("café\r", True)])) == "café\n"


def test_compressed_cyrillic_lid():
    assert md(doc_file([("Привет\r", True)], lid=0x0419)) == "Привет\n"
    same = "Привет\r".encode("cp1251").decode("cp1252")  # the very bytes, written under lid 0x0409
    out = md(doc_file([(same, True)], lid=0x0409))
    assert out == same.strip() + "\n" and not any("Ѐ" <= ch <= "ӿ" for ch in out), out


def test_far_east_lid():
    # a Far East document records lid as American: the language is lidFE's (anydoc), when it is single-byte
    p = doc_file([("Привет\r", True)], lid=0x0409, lid_fe=0x0419, flags=0x0200 | 0x4000)
    assert md(p) == "Привет\n"
    same = "Привет\r".encode("cp1251").decode("cp1252")  # the cp1251 bytes, in a document that is not Far East
    q = doc_file([(same, True)], lid=0x0409, lid_fe=0x0419, flags=0x0200)
    assert md(q) == same.strip() + "\n"


def test_compressed_under_double_byte_lid_is_cp1252():
    # compressed text is one byte a character (MS-DOC 2.9.73): under a double-byte code page it is cp1252 (dochan)
    text = "“Hello” – a café…\r"
    p = doc_file([(text, True)], lid=0x0409, lid_fe=0x0412, flags=0x0200 | 0x4000)  # English typed in Korean Word
    assert md(p) == "“Hello” – a café…\n"
    for lid in (0x0412, 0x0411, 0x0404, 0x0804):
        assert md(doc_file([(text, True)], lid=lid, flags=0x0200 | 0x4000)) == "“Hello” – a café…\n", hex(lid)
    raw = "한글\r".encode("cp949").decode("cp1252")  # cp949 bytes in a compressed piece are cp1252 characters
    r = doc_file([(raw, True)], lid=0x0409, lid_fe=0x0412, flags=0x0200 | 0x4000)
    assert md(r) == raw.strip() + "\n"
    assert doc_fib.compressed_codepage(0x0412) == "cp1252" and doc_fib.compressed_codepage(0x0419) == "cp1251"


def test_mixed_pieces():
    p = doc_file([("plain ", True), ("한국어 ", False), ("café\r", True), ("끝\r", False)])
    assert md(p) == "plain 한국어 café\n\n끝\n"


def test_breaks():
    d, _ = parse(doc_file([("a\x0bb\x0cc\r", False)]))
    assert len(d.blocks) == 2
    assert md(doc_file([("a\x0bb\x0cc\r", False)])) == "a\nb\n\nc\n"


def test_special_characters():
    p = doc_file([("a\x01\x02\x05\x08\x1fb\x1ec\x00\r", False)])
    assert md(p) == "ab-c\n"
    assert md(doc_file([("a\tb\r", False)])) == "a\tb\n"


def test_cell_mark_ends_a_paragraph():
    # without sprmPFInTable a cell mark ends a plain paragraph (tables: test_reader_doc_tables) and no control
    # character reaches the output
    assert md(doc_file([("a\x07b\x07\x07c\r", False)])) == "a\n\nb\n\nc\n"


def test_text_without_final_mark():
    assert md(doc_file([("a\rb", False)])) == "a\n\nb\n"


# ---- fields
def test_field_result_kept():
    assert md(doc_file([("\x13 PAGE \x14" + "3" + "\x15\r", False)])) == "3\n"
    nested = "a \x13 IF 1 = 1 \x14\x13 PAGE \x143\x15 left\x15 b\r"
    assert md(doc_file([(nested, False)])) == "a 3 left b\n"
    in_code = "\x13 IF \x13 PAGE \x143\x15 = 3 \"x\" \x14yes\x15\r"  # a field inside an instruction is instruction
    assert md(doc_file([(in_code, False)])) == "yes\n"
    assert md(doc_file([("\x13 TIME \x15x\r", False)])) == "x\n"  # no separator: no result


def test_hyperlink_field():
    p = doc_file([("\x13 HYPERLINK \"https://example.com\" \x14click\x15\r", False)])
    assert md(p) == "[click](https://example.com)\n"
    inner = "\x13 HYPERLINK \"https://a.example\" \x14go \x13 PAGE \x142\x15 now\x15\r"
    assert md(doc_file([(inner, False)])) == "[go 2 now](https://a.example)\n"
    anchor = "\x13 HYPERLINK \\l \"_Toc1\" \x14Intro\x15\r"  # a bookmark is no URL: the text stays plain
    assert md(doc_file([(anchor, False)])) == "Intro\n"


def test_unterminated_field_stays_in_its_paragraph():
    assert md(doc_file([("a\x13 PAGE \rb\x15c\r", False)])) == "a\n\nbc\n"


def test_field_depth():
    deep = "\x13 A \x14" * 70 + "deep" + "\x15" * 70 + "ok\r"
    d, ctx = parse(doc_file([(deep, False)]))
    assert ctx.skipped["depth"] == 1, ctx.skipped
    assert markdown.render(d, tmp() / "assets") == "ok\n"
    code = "\x13" * 70 + " X \x14deep" + "\x15" * 70 + "ok\r"
    d, ctx = parse(doc_file([(code, False)]))
    assert ctx.skipped["depth"] == 1 and markdown.render(d, tmp() / "assets") == "ok\n"
    assert limits.MAX_DEPTH < 70


# ---- protection, other formats
def test_encrypted():
    denied(doc_file([("x\r", False)], flags=0x0200 | 0x0100), "encrypted")
    denied(doc_file([("x\r", False)], flags=0x0200 | 0x8000), "encrypted")
    # past FibBase an encrypted FIB is ciphertext: its counts are not read, so it never reads as damaged
    p = tmp() / "e.doc"
    word = bytearray(streams_of(doc_file([("x\r", False)]))["WordDocument"])
    struct.pack_into("<H", word, 0x0A, 0x0200 | 0x0100)
    word[0x40:0x400] = b"\xff" * (0x400 - 0x40)
    make_cfb(p, {"WordDocument": bytes(word), "1Table": b""})
    denied(p, "encrypted")


def test_word95():
    # an nFib below 0xC1 is the Word 6/95 layout (test_reader_doc6 reads real ones): a Word 97 FIB under it, and a
    # Word 6 FIB of zeros, have no text range (fcMin 0, inside the FIB)
    denied(doc_file([("x\r", False)], nfib=0x0068), "damaged")
    p = tmp() / "w6.doc"
    make_cfb(p, {"WordDocument": u16(0xA5DC) + u16(0x0065) + bytes(500)})
    denied(p, "damaged")


def test_not_word():
    p = tmp() / "n.doc"
    make_cfb(p, {"Other": b"x" * 10})
    denied(p, "damaged")
    q = tmp() / "m.doc"
    make_cfb(q, {"WordDocument": b"\x00\x01" + bytes(100)})
    assert denied(q, "damaged").detail == "not a Word document"
    r = tmp() / "t.doc"
    r.write_bytes(b"\x00" * 600)
    denied(r, "damaged")


def test_encrypted_package_saved_as_doc():
    p = tmp() / "enc.doc"
    make_cfb(p, {"EncryptionInfo": b"\x04\x00\x04\x00" + bytes(60), "EncryptedPackage": bytes(64)})
    denied(p, "encrypted")


def test_other_compound_saved_as_doc():
    """An Excel or HWP compound file named .doc is read by its own parser."""
    from reader_fix import hwp_para, make_hwp, make_xls
    p = tmp() / "x.doc"
    make_xls(p, [{"name": "Data", "cells": {(0, 0): "cell text"}}])
    d, _ = parse(p)
    assert [s.title for s in d.blocks] == ["Data"], d.blocks
    q = tmp() / "h.doc"
    make_hwp(q, [hwp_para("hwp body text")])
    d, _ = parse(q)
    assert "hwp body text" in str(d.blocks), d.blocks


def _wp6_bytes(body):
    """A WordPerfect 6+ file with an empty prefix index: the head, the index header at 16 (one entry, itself), the
    body from 30."""
    head = b"\xffWPC" + u32(30) + bytes((1, 0x0A, 2, 1)) + u16(0) + u16(16)
    return head + struct.pack("<BBH10s", 2, 0, 1, b"") + body


def test_wpc_head_goes_to_wpd():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "w.doc"
        p.write_bytes(_wp6_bytes(b"WordPerfect\x80body"))
        assert md(p) == "WordPerfect body\n"


def test_wp42_doc_goes_to_wpd():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "old.doc"
        p.write_bytes(b"\xc0\x00\x00\x00\x00\xc0Four point two\x0asecond")
        assert md(p) == "Four point two\n\nsecond\n", md(p)
        q = Path(d) / "pw.doc"
        q.write_bytes(b"\xfe\xff\x61\x61\x12\x34")
        denied(q, "encrypted")
        r = Path(d) / "plain.doc"
        r.write_bytes(b"plain text, not a document")
        assert denied(r, "damaged").detail == "not a Word document"


def test_compound_with_perfectoffice_goes_to_wpd():
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "c.doc"
        make_cfb(p, {"PerfectOffice_MAIN": _wp6_bytes(b"Wrapped\x80text")})
        assert md(p) == "Wrapped text\n"


def test_rtf_saved_as_doc():
    for name, data in (("r.doc", b"{\\rtf1\\ansi hello}"), ("b.doc", b"\xef\xbb\xbf{\\rtf1\\ansi hello}"),
                       ("s.doc", b"\xef\xbb\xbf \r\n{\\rtf1 hello}")):
        p = tmp() / name
        p.write_bytes(data)
        assert md(p) == "hello\n", name


def test_doc_zip_is_word():
    members = {
        "[Content_Types].xml": '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>',
        "_rels/.rels": ('<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                        f'<Relationship Id="rId1" Type="{REL}/officeDocument" Target="word/document.xml"/>'
                        '</Relationships>'),
        "word/document.xml": (f'<w:document xmlns:w="{W}"><w:body><w:p><w:r><w:t>워드 본문</w:t></w:r></w:p>'
                              '</w:body></w:document>'),
    }
    p = make_zip(tmp() / "x.doc", members, stored=())
    assert md(p) == "워드 본문\n"
    out = tmp() / "out"
    reader.convert(p, out)
    assert (out / "out.md").read_text(encoding="utf-8") == "워드 본문\n"


# ---- the piece table and the FIB, hostile input
def test_bad_clx():
    p = doc_file([("x\r", False)], streams={"1Table": bytes(8)})  # the Clx's fc and lcb now run past the stream
    denied(p, "damaged")
    q = doc_file([("x\r", False)], fc={33: b"\x02" + u32(10**6) + bytes(16)})  # the Pcdt runs past the Clx
    denied(q, "damaged")
    r = doc_file([("x\r", False)], fc={33: b"\x02" + u32(4 + 12 + 5) + bytes(21)})  # lcb not 4 + 12n
    denied(r, "damaged")
    s = doc_file([("x\r", False)], fc={33: b"\x07" + bytes(20)})  # no Pcdt at all
    denied(s, "damaged")
    t = doc_file([("x\r", False)], fc={33: b""})  # no Clx
    denied(t, "damaged")
    out = tmp() / "out"
    try:
        reader.convert(p, out)
    except ReadError as e:
        assert e.kind == "damaged" and "Traceback" not in str(e)
    else:
        raise AssertionError("expected ReadError damaged")


def test_prc_skipped():
    at = DOC_EXTRA
    table = clx([0, 3], [(at, 0)], prcs=(b"\x35\x08\x01", b"", bytes(300)))
    p = doc_file([], fc={33: table}, word_extra="ab\r".encode("utf-16-le"), ccp={"text": 3})
    assert md(p) == "ab\n"


def test_pieces_fields():
    data = clx([0, 4, 9], [(0x40000000 | 2 * 1000, 7), (2000, 0x0101)])
    pcs = doc_fib.pieces(b"pad" + data, 3, len(data))
    assert [(p.cp, p.cp_end, p.fc, p.compressed, p.prm) for p in pcs] == [(0, 4, 1000, True, 7),
                                                                         (4, 9, 2000, False, 0x0101)]


def test_cp_decreasing():
    p = doc_file([], fc={33: clx([0, 5, 3], [(DOC_EXTRA, 0), (DOC_EXTRA, 0)])}, word_extra=bytes(20))
    denied(p, "damaged")


def test_piece_past_stream_cut():
    word_extra = "abc".encode("utf-16-le")
    p = doc_file([], fc={33: clx([0, 3, 1000], [(DOC_EXTRA, 0), (DOC_EXTRA, 0)])}, word_extra=word_extra,
                 ccp={"text": 1000})
    d, ctx = parse(p)
    assert ctx.skipped["text"] == 1, ctx.skipped  # the second piece holds 997 CPs past the end of WordDocument
    out = markdown.render(d, tmp() / "assets", False, ctx.skipped)
    assert out.startswith("(could not read: 1 text run cut short)") and "abc" in out, out
    q = doc_file([], fc={33: clx([0, 3], [(10**6, 0)])}, ccp={"text": 3})  # wholly outside
    d, ctx = parse(q)
    assert ctx.skipped["text"] == 1 and d.blocks == []


def test_overlapping_pieces_bounded():
    # 2000 pieces all naming the same 600 bytes: the text read stays within the stream's size, the rest counted
    n, size = 2000, 300
    cps = [k * size for k in range(n + 1)]
    p = doc_file([], fc={33: clx(cps, [(DOC_EXTRA, 0)] * n)}, word_extra=("x" * size).encode("utf-16-le"),
                 ccp={"text": n * size})
    d, ctx = parse(p)
    word = DOC_EXTRA + 2 * size
    text = "".join(it.text for b in d.blocks for it in b.inlines)
    assert len(text) <= word // 2 + size and ctx.skipped["text"] > 0, (len(text), ctx.skipped)


def test_story_ranges():
    # the main story is the first ccpText CPs; later stories follow it, macro included (Word 97 order)
    p = doc_file([("main\rnote\r", False)], ccp={"text": 5, "footnote": 5})
    assert md(p) == "(could not read: 1 footnotes part)\n\nmain\n", md(p)  # footnote text without its PLCs
    ranges = doc_fib.story_ranges({"text": 5, "footnote": 2, "header": 3, "macro": 1, "annotation": 4}, 100)
    assert ranges["text"] == (0, 5) and ranges["header"] == (7, 10) and ranges["annotation"] == (11, 15)
    assert ranges["header_textbox"] == (15, 15)
    assert doc_fib.story_ranges({"text": 10**9, "footnote": 10**9}, 7) == {
        **{name: (7, 7) for name in doc_fib.STORIES}, "text": (0, 7)}
    big = doc_file([("abc\r", False)], ccp={"text": 2**32 - 1})  # clamped to the text the pieces hold
    assert md(big) == "abc\n"


def test_fib_fields():
    word = streams_of(doc_file([("x\r", False)], lid=0x0419, lid_fe=0x0412, flags=0x0200 | 0x4000,
                               ccp={"text": 1, "footnote": 1}))["WordDocument"]
    f = doc_fib.fib(word)
    assert (f.nfib, f.lid, f.lid_fe, f.far_east, f.encrypted, f.obfuscated, f.table) == (
        0xC1, 0x0419, 0x0412, True, False, False, "1Table")
    assert f.ccp == {"text": 1, "footnote": 1, "header": 0, "macro": 0, "annotation": 0, "endnote": 0,
                     "textbox": 0, "header_textbox": 0}
    assert len(f.fc) == 93 and f.fc[33][1] > 0 and f.pair(33) == f.fc[33] and f.pair(500) == (0, 0)
    flags0 = bytearray(word)
    struct.pack_into("<H", flags0, 0x0A, 0)
    assert doc_fib.fib(bytes(flags0)).table == "0Table"


def test_fib_counts_bounded():
    word = bytearray(streams_of(doc_file([("x\r", False)]))["WordDocument"])
    for off, value in ((0x20, 0xFFFF), (0x3E, 0xFFFF), (0x98, 0xFFFF)):  # csw, cslw, cbRgFcLcb
        bad = bytearray(word)
        struct.pack_into("<H", bad, off, value)
        try:
            doc_fib.fib(bytes(bad[:2000]))
        except ReadError as e:
            assert e.kind == "damaged", e
        else:
            raise AssertionError(hex(off))
    for cut in (1, 20, 33, 0x3F, 0x90, 0x99, 0x200):
        try:
            doc_fib.fib(bytes(word[:cut]))
        except ReadError as e:
            assert e.kind == "damaged", (cut, e)
        else:
            raise AssertionError(cut)
    short = bytearray(word[:0x40])  # cslw 0 and cbRgFcLcb 0: no stories and no pairs, no error
    struct.pack_into("<H", short, 0x3E, 0)
    f = doc_fib.fib(bytes(short) + u16(0))
    assert set(f.ccp.values()) == {0} and f.fc == []


def test_table_stream_missing_or_other():
    p = doc_file([("x\r", False)], flags=0x0200)
    s = streams_of(p)
    q = tmp() / "q.doc"
    make_cfb(q, {"WordDocument": s["WordDocument"], "0Table": s["1Table"]})  # the flag names 1Table
    assert md(q) == "x\n"
    r = tmp() / "r.doc"
    make_cfb(r, {"WordDocument": s["WordDocument"]})
    denied(r, "damaged")


def test_story_text_slices():
    word = b"\0" * 10 + "가나다".encode("utf-16-le") + "xyz".encode("cp1251")
    pcs = [doc_fib.Piece(0, 3, 10, False, 0), doc_fib.Piece(3, 6, 16, True, 0)]
    assert doc_fib.story_text(word, pcs, 0, 6, "cp1251") == "가나다xyz"
    assert doc_fib.story_text(word, pcs, 1, 5, "cp1251") == "나다xy"
    assert doc_fib.story_text(word, pcs, 5, 99, "cp1251") == "z"
    assert doc_fib.story_text(word, pcs, 6, 6, "cp1251") == ""
    odd = "가".encode("utf-16-le") + b"A"  # a Unicode piece whose last unit is cut: the whole units only
    assert doc_fib.story_text(odd, [doc_fib.Piece(0, 2, 0, False, 0)], 0, 2, "cp1252") == "가"


# ---- the walk Tasks 10-14 extend
class _Marks(doc._Reader):
    """The reader with a \\x02 handler that records the CP it is given and the index Story maps it back to."""
    SPECIAL = {**doc._Reader.SPECIAL, "\x02": "mark"}

    def mark(self, st, cp):
        self.marks.append((cp, st.story.index_of(cp), st.story.cp_of(st.story.index_of(cp))))


def marks(path):
    with Compound(path) as cf:
        r = _Marks(cf, Context())
        r.marks = []
        r.run()
    for cp, _, back in r.marks:
        assert back == cp, r.marks
    return [cp for cp, _, _ in r.marks]


def test_handler_cp_after_emoji():
    assert marks(doc_file([("😀\x02\r", False)])) == [2]  # a surrogate pair is two CPs
    assert marks(doc_file([("a😀\x02😀😀b\x02\r", False)])) == [3, 9]


def test_handler_cp_after_compressed_piece():
    assert marks(doc_file([("ab", True), ("y\x02\r", False)])) == [3]
    # two bytes that would be one cp949 character are two CPs, as two cp1252 characters
    p = doc_file([("ÇÑ", True), ("y\x02\r", False)], lid=0x0409, lid_fe=0x0412, flags=0x0200 | 0x4000)
    assert marks(p) == [3]


def test_handler_cp_after_cut_piece():
    # CPs 3-99 are a piece wholly past the stream: the \x02 after the gap is still CP 100
    word_extra = "abc\x02\r".encode("utf-16-le")
    table = clx([0, 3, 100, 102], [(DOC_EXTRA, 0), (10**6, 0), (DOC_EXTRA + 6, 0)])
    assert marks(doc_file([], fc={33: table}, word_extra=word_extra, ccp={"text": 102})) == [100]


def test_emoji_renders_as_one_character():
    assert md(doc_file([("a😀b 𠀀\r", False)])) == "a😀b 𠀀\n"
    link = "\x13 HYPERLINK \"https://e.example/😀\" \x14go 😀\x15\r"
    assert md(doc_file([(link, False)])) == "[go 😀](https://e.example/😀)\n"
    lone = u16(0xD800) + "x\r".encode("utf-16-le")  # an unpaired surrogate becomes U+FFFD
    p = doc_file([], fc={33: clx([0, 3], [(DOC_EXTRA, 0)])}, word_extra=lone, ccp={"text": 3})
    assert md(p) == "�x\n"


def test_story_maps_index_and_cp():
    hi, lo = chr(0xD83D), chr(0xDE00)  # 😀 as the two UTF-16 units Story keeps
    word = "a😀".encode("utf-16-le") + b"xyz"
    pcs = [doc_fib.Piece(0, 3, 0, False, 0), doc_fib.Piece(10, 13, 6, True, 0)]
    s = doc_fib.story(word, pcs, 0, 13, "cp1252")
    assert s.text == "a" + hi + lo + "xyz" and doc_fib.story_text(word, pcs, 0, 13, "cp1252") == s.text
    assert [s.cp_of(i) for i in range(7)] == [0, 1, 2, 10, 11, 12, 13]
    assert [s.index_of(cp) for cp in (0, 2, 3, 5, 10, 12, 13, 99)] == [0, 2, 3, 3, 3, 5, 6, 6]
    part = doc_fib.story(word, pcs, 2, 12, "cp1252")  # starts inside the pair: one unit per CP still
    assert part.text == lo + "xy" and part.cp_of(0) == 2 and part.cp_of(1) == 10 and part.index_of(11) == 2
    empty = doc_fib.story(word, pcs, 4, 9, "cp1252")  # all in the gap
    assert empty.text == "" and empty.cp_of(0) == 4 and empty.index_of(7) == 0


def test_hyperlink_rule_shared():
    from reader.formats import ooxml_word, word_fields
    assert doc.hyperlink_url is word_fields.hyperlink_url and ooxml_word.hyperlink_url is word_fields.hyperlink_url
    assert word_fields.hyperlink_url(' HYPERLINK "https://a.example" \\o "tip"') == "https://a.example"
    assert word_fields.hyperlink_url("HYPERLINK https://b.example") == "https://b.example"
    assert word_fields.hyperlink_url(' HYPERLINK \\l "_Toc1"') == "" and word_fields.hyperlink_url(" PAGE ") == ""
    assert len(word_fields.hyperlink_url('HYPERLINK "' + "u" * 5000 + '"')) == word_fields.MAX_URL


def test_special_handlers_exist():
    for ch, name in doc._Reader.SPECIAL.items():
        assert len(ch) == 1 and ord(ch) < 0x20 and callable(getattr(doc._Reader, name, None)), (ch, name)
    for ch in "\r\x07\x0c":
        assert doc._Reader.SPECIAL[ch] == "para_end"


def test_large_text_is_linear():
    text = "".join(f"줄 {k} \x13 PAGE \x14{k}\x15 끝\r" for k in range(40_000))
    p = doc_file([(text, False)])
    t0 = time.process_time()
    d, _ = parse(p)
    assert len(d.blocks) == 40_000 and time.process_time() - t0 < 10


def test_convert_end_to_end():
    out = tmp() / "out"
    meta = reader.convert(doc_file([("본문\r", False)]), out)
    assert (out / "out.md").read_text(encoding="utf-8") == "본문\n"
    assert meta["lines"] == 1 and meta["unread"] == [], meta
    assert "doc" in reader.BUILT and reader.FORMATS["doc"] == "doc"



def handmade(text, lid, flags=0, lid_fe=0, table=None):
    """A WordDocument with no table stream, as anydoc's handmade files are: a FibBase whose fcMin..fcMac hold the
    text, lidFE at its Word 97 place, csw, cslw and cbRgFcLcb all 0; `table` is a 0Table stream to add."""
    word = bytearray(1024)
    struct.pack_into("<6H", word, 0, 0xA5EC, 0x00C1, 0, lid, 0, flags)
    struct.pack_into("<II", word, 0x18, 1024, 1024 + len(text))
    struct.pack_into("<H", word, 0x3C, lid_fe)
    struct.pack_into("<I", word, 0x4C, len(text))
    p = tmp() / "h.doc"
    make_cfb(p, {"WordDocument": bytes(word) + text, **({"0Table": table} if table else {})})
    return p


def test_no_table_stream_reads_the_main_stream():
    """A .doc without a table stream is read from what its WordDocument holds: fcMin..fcMac as one piece of 8-bit
    text in the code page of its language (lidFE in a Far East document)."""
    p = handmade("Привет, мир!\rВторой абзац.\r".encode("cp1251"), 0x0419)
    assert md(p) == "Привет, мир!\n\nВторой абзац.\n", md(p)
    p = handmade("こんにちは世界。\r日本語の段落です。\r".encode("cp932"), 0, flags=0x4000, lid_fe=0x0411)
    assert md(p) == "こんにちは世界。\n\n日本語の段落です。\n", md(p)
    p = handmade("Привет, мир!\rВторой абзац.\r".encode("utf-16-le"), 0x0419)
    assert md(p) == "Привет, мир!\n\nВторой абзац.\n", md(p)
    p = handmade("Hello, world.\rSecond.\r".encode("utf-16-le"), 0x0409)
    assert md(p) == "Hello, world.\n\nSecond.\n", md(p)
    p = handmade(b"Body before.\rA quotation.\r", 0x0409, table=bytes(64))
    assert md(p) == "Body before.\n\nA quotation.\n", md(p)
    q = tmp() / "empty.doc"
    word = bytearray(1024)
    struct.pack_into("<6H", word, 0, 0xA5EC, 0x00C1, 0, 0x0409, 0, 0)
    make_cfb(q, {"WordDocument": bytes(word)})
    denied(q, "damaged")


SUMMARY = "F29F85E0-4FF9-1068-AB91-08002B27B3D9"
DOC_SUMMARY = "D5CDD502-2E9C-101B-9397-08002B2CF9AE"
USER = "D5CDD505-2E9C-101B-9397-08002B2CF9AE"


def filetime(y, mo, d, h=0, mi=0):
    import datetime
    t = datetime.datetime(y, mo, d, h, mi) - datetime.datetime(1601, 1, 1)
    return (t.days * 86400 + t.seconds) * 10**7


def prop_stream(*sets):
    """A property set stream (MS-OLEPS PropertySetStream): one set a (FMTID, {pid: (vt, value)}, dictionary or None).
    Values: VT_I2 2, VT_I4 3, VT_LPSTR 0x1E (cp1252), VT_LPWSTR 0x1F, VT_FILETIME 0x40; the dictionary (pid 0) maps
    pids to cp1252 names."""
    import uuid

    def pad(b):
        return b + bytes(-len(b) % 4)

    def value(vt, v):
        head = struct.pack("<HH", vt, 0)
        if vt == 2:
            return head + struct.pack("<hH", v, 0)
        if vt == 3:
            return head + struct.pack("<i", v)
        if vt == 0x1E:
            raw = v.encode("cp1252") + b"\0"
            return head + pad(u32(len(raw)) + raw)
        if vt == 0x1F:
            raw = (v + "\0").encode("utf-16-le")
            return head + pad(u32(len(raw) // 2) + raw)
        return head + struct.pack("<Q", v)

    blobs = []
    for fmtid, props, names in sets:
        entries = []
        if names is not None:
            body = u32(len(names)) + b"".join(u32(pid) + u32(len(n) + 1) + n.encode("cp1252") + b"\0"
                                              for pid, n in names.items())
            entries.append((0, pad(body)))
        entries += [(pid, value(*pv)) for pid, pv in props.items()]
        at = 8 + 8 * len(entries)
        index, data = b"", b""
        for pid, raw in entries:
            index += u32(pid) + u32(at + len(data))
            data += raw
        blobs.append((uuid.UUID(fmtid).bytes_le, u32(8 + len(index) + len(data)) + u32(len(entries)) + index + data))
    head = struct.pack("<HHI", 0xFFFE, 0, 0x00020006) + bytes(16) + u32(len(blobs))
    at = len(head) + 20 * len(blobs)
    out = b""
    for fmtid, blob in blobs:
        head += fmtid + u32(at + len(out))
        out += blob
    return head + out


def test_summary_information_properties():
    """SummaryInformation's title is the title; its subject, author, last author, creation and save times, the
    DocumentSummaryInformation's company and the user-defined properties are the properties line. The template,
    application, revision and counts are not."""
    summary = prop_stream((SUMMARY, {1: (2, 1252), 2: (0x1E, "Lease"), 3: (0x1E, "Unit 4"), 4: (0x1E, "Kim"),
                                     5: (0x1E, "lease, rent"), 7: (0x1E, "Normal.dot"), 8: (0x1E, "Lee"),
                                     9: (0x1E, "3"), 12: (0x40, filetime(2024, 3, 5, 10, 30)),
                                     13: (0x40, filetime(2024, 4, 1, 8, 0)), 14: (3, 1),
                                     18: (0x1E, "Microsoft Office Word")}, None))
    extra = prop_stream((DOC_SUMMARY, {1: (2, 1252), 15: (0x1E, "ACME")}, None),
                        (USER, {1: (2, 1252), 2: (0x1F, "Hanbit"), 3: (0x1E, "")}, {2: "Client", 3: "Empty"}))
    p = doc_file([("body\r", False)], streams={"\x05SummaryInformation": summary,
                                               "\x05DocumentSummaryInformation": extra})
    assert md(p) == ("Properties: subject: Unit 4; author: Kim; last author: Lee; created: 2024-03-05 10:30; "
                     "modified: 2024-04-01 08:00; company: ACME; keywords: lease, rent; Client: Hanbit\n\n"
                     "# Lease\n\nbody\n"), md(p)
    p = doc_file([("body\r", False)], streams={"\x05SummaryInformation": summary[:60]})
    d, ctx = parse(p)
    assert markdown.render(d, tmp() / "a") == "body\n" and ctx.skipped["properties"] == 1, ctx.skipped
    p = doc_file([("body\r", False)], streams={"\x05SummaryInformation": summary})
    old = limits.PROPERTY_STREAM
    try:
        limits.PROPERTY_STREAM = len(summary) - 1
        d, ctx = parse(p)
    finally:
        limits.PROPERTY_STREAM = old
    assert markdown.render(d, tmp() / "a") == "body\n" and ctx.skipped["properties"] == 1, ctx.skipped


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

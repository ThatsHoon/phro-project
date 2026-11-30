"""Formula tokens: each token class from hand-built bytes, in BIFF8 and BIFF12 widths, and the unknown token."""
import struct
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))

from reader.formats import ptg  # noqa: E402


def env8(**kw):
    return ptg.Env(False, **kw)


def env12(**kw):
    return ptg.Env(True, **kw)


def ref8(row, col, row_rel=True, col_rel=True, ptg_id=0x24):
    return struct.pack("<BHH", ptg_id, row, col | (0x8000 if row_rel else 0) | (0x4000 if col_rel else 0))


def ref12(row, col, row_rel=True, col_rel=True, ptg_id=0x24):
    return struct.pack("<BIH", ptg_id, row, col | (0x8000 if row_rel else 0) | (0x4000 if col_rel else 0))


def area8(r1, r2, c1, c2, ptg_id=0x25):
    return struct.pack("<BHHHH", ptg_id, r1, r2, c1 | 0xC000, c2 | 0xC000)


def num(v):
    return struct.pack("<Bd", 0x1F, v)


def text(rgce, env, extra=b""):
    return ptg.text(rgce, extra, env)


def test_operands():
    assert text(ref8(0, 0), env8()) == "A1"
    assert text(ref8(4, 2, False, False), env8()) == "$C$5"
    assert text(ref8(4, 2, True, False), env8()) == "$C5"
    assert text(ref12(1_048_575, 16_383), env12()) == "XFD1048576"
    assert text(area8(0, 9, 1, 1), env8()) == "B1:B10"
    assert text(struct.pack("<BH", 0x1E, 42), env8()) == "42"
    assert text(num(2.5), env8()) == "2.5" and text(num(3.0), env8()) == "3"
    assert text(struct.pack("<BB", 0x1D, 1), env8()) == "TRUE"
    assert text(struct.pack("<BB", 0x1C, 0x07), env8()) == "#DIV/0!"
    assert text(struct.pack("<BBB", 0x17, 3, 0) + b'a"b', env8()) == '"a""b"'
    assert text(struct.pack("<BH", 0x17, 2) + "가b".encode("utf-16-le"), env12()) == '"가b"'
    assert text(struct.pack("<BHH", 0x2A, 0, 0), env8()) == "#REF!"


def test_operators_and_parentheses():
    rgce = ref8(0, 0) + ref8(0, 1) + b"\x03" + b"\x15" + num(2) + b"\x05"  # (A1+B1)*2
    assert text(rgce, env8()) == "(A1+B1)*2"
    assert text(num(5) + b"\x13", env8()) == "-5"
    assert text(num(5) + b"\x14", env8()) == "5%"
    assert text(ref8(0, 0) + ref8(1, 0) + b"\x0E", env8()) == "A1<>A2"
    assert text(ref8(0, 0) + ref8(1, 0) + b"\x08", env8()) == "A1&A2"


def test_functions():
    fixed = ref8(0, 0) + struct.pack("<BH", 0x41, 24)  # ABS(A1), value class
    assert text(fixed, env8()) == "ABS(A1)"
    var = area8(0, 3, 0, 0) + num(1) + struct.pack("<BBH", 0x42, 2, 4)  # SUM(A1:A4,1)
    assert text(var, env8()) == "SUM(A1:A4,1)"
    assert text(area8(0, 3, 0, 0) + struct.pack("<BBH", 0x19, 0x10, 0), env8()) == "SUM(A1:A4)"  # attrSum
    cond = (ref8(0, 0) + num(0) + b"\x0D" + struct.pack("<BBH", 0x19, 0x02, 9) + num(1)
            + struct.pack("<BBH", 0x19, 0x08, 3) + num(2) + struct.pack("<BBH", 0x19, 0x08, 3)
            + struct.pack("<BBH", 0x42, 3, 1))
    assert text(cond, env8()) == "IF(A1>0,1,2)"
    assert text(num(1) + struct.pack("<BBH", 0x22, 1, 4), env12()) == "SUM(1)"
    assert text(ref12(0, 0) + num(0) + struct.pack("<BH", 0x41, 480), env12()) == "IFERROR(A1,0)"


def test_shared_formula_offsets():
    # RefN and AreaN hold offsets from the cell: one shared formula gives each cell its own references
    rgce = struct.pack("<BHH", 0x2C, 0xFFFF, 0xC0FE) + struct.pack("<BHH", 0x2C, 0, 0xC0FF) + b"\x05"
    assert text(rgce, env8(row=4, col=3)) == "B4*C5"
    assert text(rgce, env8(row=9, col=3)) == "B9*C10"
    assert text(struct.pack("<BHH", 0x2C, 0xFFFF, 0xC000), env8(row=0, col=0)) == "#REF!"
    wide = struct.pack("<BIH", 0x2C, 0xFFFFFFFF, 0xC000 | 0x3FFE)
    assert text(wide, env12(row=4, col=3)) == "B4"
    assert ptg.exp(struct.pack("<BHH", 0x01, 1, 3), b"", env8()) == (1, 3)
    assert ptg.exp(struct.pack("<BI", 0x01, 7), struct.pack("<I", 3), env12()) == (7, 3)
    assert ptg.exp(struct.pack("<BI", 0x01, 7), b"", env12()) is None and ptg.exp(num(1), b"", env8()) is None
    assert ptg.exp(struct.pack("<BHB", 0x01, 1, 3), b"", old(2)) == (1, 3)
    assert ptg.exp(struct.pack("<BHH", 0x01, 1, 3), b"", old(4)) == (1, 3)


def old(biff, **kw):
    return ptg.Env(False, biff=biff, codec="cp1251", **kw)


def ref5(row, col, row_rel=True, col_rel=True, ptg_id=0x24):
    """A BIFF2-5 cell address: the row's bits 15 and 14 say a relative row and column; the column is one byte."""
    return struct.pack("<BHB", ptg_id, row | (0x8000 if row_rel else 0) | (0x4000 if col_rel else 0), col)


def test_biff2_to_5_references_strings_and_constants():
    assert text(ref5(4, 2, False, False), old(5)) == "$C$5"
    assert text(ref5(0, 1, False, True), old(5)) == "B$1"
    assert text(struct.pack("<BHHBB", 0x25, 0xC000, 0xC009, 1, 1), old(4)) == "B1:B10"
    refn = struct.pack("<BHB", 0x2C, 0xFFFF, 0xFF) + struct.pack("<BHB", 0x2C, 0xC000, 1) + b"\x05"
    assert text(refn, old(5, row=5, col=5)) == "E5*G6"
    assert text(struct.pack("<BB", 0x17, 3) + "щ\"ы".encode("cp1251"), old(5)) == '"щ""ы"'
    assert text(struct.pack("<B3x", 0x2A), old(5)) == "#REF!" and text(struct.pack("<B6x", 0x2B), old(3)) == "#REF!"
    extra = struct.pack("<BH", 2, 1) + struct.pack("<Bd", 1, 1.0) + struct.pack("<BB", 2, 1) + "ж".encode("cp1251")
    assert text(b"\x60" + bytes(7), old(5), extra) == '{1,"ж"}'
    assert text(b"\x60" + bytes(6), old(2), extra) == '{1,"ж"}'
    mem = struct.pack("<B3xB", 0x26, 7) + ref5(0, 0) + ref5(1, 1) + b"\x11"
    assert text(mem, old(2), struct.pack("<H", 1) + bytes(6)) == "A1:B2"
    assert text(struct.pack("<BB", 0x29, 7) + ref5(0, 0) + ref5(1, 1) + b"\x11", old(2)) == "A1:B2"
    assert text(struct.pack("<BH", 0x29, 7) + ref5(0, 0) + ref5(1, 1) + b"\x11", old(3)) == "A1:B2"


def test_biff2_to_5_functions():
    assert text(num(4) + struct.pack("<BB", 0x41, 20), old(3)) == "SQRT(4)"
    assert text(ref5(0, 0) + ref5(0, 1) + struct.pack("<BBB", 0x42, 2, 4), old(2)) == "SUM(A1,B1)"
    assert text(ref5(0, 0) + ref5(0, 1) + struct.pack("<BBH", 0x42, 2, 4), old(4)) == "SUM(A1,B1)"
    assert text(ref5(0, 0) + struct.pack("<BBB", 0x19, 0x10, 0), old(2)) == "SUM(A1)"
    cond = (ref5(0, 0) + num(0) + b"\x0D" + struct.pack("<BBB", 0x19, 0x02, 9) + num(1)
            + struct.pack("<BBB", 0x19, 0x08, 2) + num(2) + struct.pack("<BBB", 0x19, 0x08, 2)
            + struct.pack("<BBB", 0x42, 3, 1))
    assert text(cond, old(2)) == "IF(A1>0,1,2)"
    choose = (num(1) + struct.pack("<BBB", 0x19, 0x04, 2) + bytes(3) + num(5) + num(6)
              + struct.pack("<BBB", 0x42, 3, 100))
    assert text(choose, old(2)) == "CHOOSE(1,5,6)"
    # a function whose argument count changed: fixed (tFunc) before the version that made it variable
    weekday = num(1) + struct.pack("<BH", 0x41, 70)
    assert text(weekday, old(4)) == "WEEKDAY(1)" and text(weekday, env8()) is None
    look = ref5(0, 0) + struct.pack("<BHHBB", 0x25, 0, 9, 1, 2) + num(2) + struct.pack("<BH", 0x41, 102)
    assert text(look, old(4)) == "VLOOKUP(A1,$B$1:$C$10,2)"
    assert text(num(1) + num(2) + struct.pack("<BB", 0x41, 14), old(3)) == "FIXED(1,2)"
    assert text(num(1) + num(2) + struct.pack("<BH", 0x41, 14), old(4)) is None
    assert text(num(1) + struct.pack("<BB", 0x41, 197), old(2)) == "TRUNC(1)"
    assert text(num(1) + struct.pack("<BBB", 0x42, 1, 204), old(3)) == "YEN(1)"
    assert text(num(1) + struct.pack("<BBH", 0x42, 1, 204), old(4)) == "USDOLLAR(1)"


def test_biff2_to_5_names_and_three_d_references():
    assert text(struct.pack("<BH5x", 0x23, 1), old(2, names=["Rate"])) == "Rate"
    assert text(struct.pack("<BH8x", 0x23, 1), old(4, names=["Rate"])) == "Rate"
    assert text(struct.pack("<BH12x", 0x23, 1), old(5, names=["Rate"])) == "Rate"
    assert text(struct.pack("<BH12x", 0x23, 1), old(5)) is None
    sheets = ["Один", "Two"]
    three_d = struct.pack("<Bh8xHH", 0x3A, -1, 1, 1) + ref5(2, 3, False, False)[1:]
    assert text(three_d, old(5, sheets=sheets)) == "Two!$D$3"
    span = struct.pack("<Bh8xHH", 0x3B, -1, 0, 1) + struct.pack("<HHBB", 0, 1, 0, 0)
    assert text(span, old(5, sheets=sheets)) == "'Один:Two'!$A$1:$A$2"
    outside = struct.pack("<Bh12x", 0x3A, 1) + ref5(0, 0)[1:]
    assert text(outside, old(5, sheets=sheets)) is None
    gone = struct.pack("<Bh8xHH", 0x3A, -1, 0xFFFF, 0xFFFF) + ref5(0, 0)[1:]
    assert text(gone, old(5, sheets=sheets)) == "#REF!A1"
    assert text(struct.pack("<Bh8xHH3x", 0x3C, -1, 1, 1), old(5, sheets=sheets)) == "Two!#REF!"
    assert text(struct.pack("<Bh8xHH6x", 0x3D, -1, 0, 0), old(5, sheets=sheets)) == "'Один'!#REF!"


def test_three_d_references_and_names():
    links = [("Data!", None), ("'My Sheet'!", None), (None, [])]
    assert text(struct.pack("<BH", 0x3A, 0) + ref8(0, 0)[1:], env8(links=links)) == "Data!A1"
    assert text(struct.pack("<BH", 0x3B, 1) + area8(0, 1, 0, 0)[1:], env8(links=links)) == "'My Sheet'!A1:A2"
    assert text(struct.pack("<BH", 0x3A, 2) + ref8(0, 0)[1:], env8(links=links)) is None
    assert text(struct.pack("<BHH", 0x23, 1, 0), env8(names=["TaxRate"])) == "TaxRate"
    assert text(struct.pack("<BI", 0x23, 1), env12(names=["TaxRate"])) == "TaxRate"


def test_array_constant():
    extra = struct.pack("<BH", 1, 0) + struct.pack("<Bd", 1, 1.0) + struct.pack("<BHB", 2, 1, 0) + b"x"
    assert text(b"\x60" + bytes(7), env8(), extra) == '{1,"x"}'


def test_unknown_token_is_none():
    assert text(b"\x18\x00\x00", env8()) is None
    assert text(num(1) + struct.pack("<BH", 0x21, 9999), env8()) is None
    assert text(ref8(0, 0)[:3], env8()) is None
    assert text(num(1) + num(2), env8()) is None


def test_a_formula_longer_than_excel_writes_is_none():
    from reader import limits
    most = (limits.FORMULA_CHARS - 2) // 2
    assert len(text(ref8(0, 0) + bytes([0x15]) * most, env8())) == 2 + 2 * most
    assert text(ref8(0, 0) + bytes([0x15]) * (most + 1), env8()) is None
    assert text((ref8(0, 0) + bytes([0x15]) * most) * 2 + bytes([3]), env8()) is None
    assert len(text(ref8(0, 0) + (ref8(0, 0) + bytes([3])) * 4000, env8())) == 12002
    assert text(ref8(0, 0) + (ref8(0, 0) + bytes([3])) * 11000, env8()) is None


def test_a_formula_of_more_bytes_than_a_record_holds_is_none():
    from reader import limits
    volatile = bytes([0x19, 1, 0, 0])
    fits = (limits.FORMULA_BYTES - 5) // 4
    assert text(ref8(0, 0) + volatile * fits, env8()) == "A1"
    assert text(ref8(0, 0) + volatile * (fits + 1), env8()) is None


if __name__ == "__main__":
    import inspect
    for name, fn in list(globals().items()):
        if name.startswith("test_") and inspect.isfunction(fn):
            fn()
    print("ok")

"""Synthetic HWP 3.x files: the signature, document information, summary, fonts and styles, a paragraph list whose
paragraphs hold text runs and special characters, then the additional information blocks (Hancom's HWP 3.0 file
format document)."""
import struct
import zlib

SIGNATURE = b"HWP Document File V3.00 \x1a\x01\x02\x03\x04\x05"
_CHO = [-1, -1, *range(19)]
_JUNG = [-1, -1, -1, 0, 1, 2, 3, 4, -1, -1, 5, 6, 7, 8, 9, 10, -1, -1, 11, 12, 13, 14, 15, 16, -1, -1, 17, 18, 19, 20]
_JONG = [-1, *range(17), -1, *range(17, 28)]


def code(c: str) -> int:
    """One character as an hchar: ASCII as itself, a syllable as Johab bit fields, anything else as Johab bytes."""
    n = ord(c)
    if n < 0x80:
        return n
    if 0xAC00 <= n <= 0xD7A3:
        k = n - 0xAC00
        return 0x8000 | _CHO.index(k // 588) << 10 | _JUNG.index(k // 28 % 21) << 5 | _JONG.index(k % 28)
    b = c.encode("johab")
    return b[0] << 8 | b[1]


def hchars(s: str, size: int = 0) -> bytes:
    out = b"".join(struct.pack("<H", code(c)) for c in s)
    return out.ljust(size, b"\0") if size else out


def kchars(s: str, size: int) -> bytes:
    out = b"".join(bytes([c]) if c < 0x80 else struct.pack(">H", c) for c in map(code, s))
    return out.ljust(size, b"\0")


def shape(bold=False, size=1000) -> bytes:
    b = bytearray(31)
    b[0:2] = struct.pack("<H", size)
    b[26] = 2 if bold else 0
    return bytes(b)


class Ctrl:
    """A special character: `head` (with its code) counts toward the paragraph's characters, `tail` does not."""

    def __init__(self, head: bytes, tail: bytes = b""):
        self.head, self.tail = head, tail


def obj(ch: int, tail: bytes) -> Ctrl:
    return Ctrl(struct.pack("<HIH", ch, 0, ch), tail)


def para(*items, style=0, follow=0) -> bytes:
    """A paragraph of str (plain text), ("b", str) (bold text), (size, str) and Ctrl items, ended by its CR."""
    units, flags, body = 0, [], b""
    for it in items:
        if isinstance(it, Ctrl):
            n = len(it.head) // 2
            flags += [b"\x01"] * n
            body += it.head + it.tail
        else:
            look, s = it if isinstance(it, tuple) else ("", it)
            bold, size = look == "b", look if isinstance(look, int) else 1000
            n = len(s)
            if n:
                flags += [b"\x00" + shape(bold, size)] + [b"\x01"] * (n - 1)
            body += hchars(s)
        units += n
    units += 1
    flags.append(b"\x01")
    head = struct.pack("<BHHBBIB", follow, units, 1, 1, 0, 0, style) + shape()
    if follow == 0:
        head += bytes(187)
    return head + bytes(14) + b"".join(flags) + body + struct.pack("<H", 13)


END = bytes(43)


def plist(*paras) -> bytes:
    return b"".join(paras) + END


def table(cells, caption=(), box=0) -> Ctrl:
    """cells: (x, y, w, h, paragraph bytes...) in HWP units; box 0 table, 1 text box, 2 equation, 3 button."""
    info = bytearray(84)
    info[78:80] = struct.pack("<H", box)
    info[80:82] = struct.pack("<H", len(cells))
    grid = b""
    lists = b""
    for x, y, w, h, *ps in cells:
        c = bytearray(27)
        c[4:12] = struct.pack("<HHHH", x, y, w, h)
        grid += bytes(c)
        lists += plist(*ps)
    return obj(10, bytes(info) + grid + lists + plist(*caption))


def picture(name: str, kind=2, ext=b"", caption=()) -> Ctrl:
    info = bytearray(348)
    info[0:4] = struct.pack("<I", len(ext))
    info[74] = kind
    info[83:339] = kchars(name, 256)
    return obj(11, bytes(info) + ext + plist(*caption))


def textbox_drawing(*paras, hypertext=False) -> bytes:
    """A drawing (picture kind 3) holding one text box object; `hypertext` adds the frame's hypertext information."""
    lst = plist(*paras)
    frame = struct.pack("<III", 28 if hypertext else 24, 0, 1) + bytes(16) + (bytes(621) if hypertext else b"")
    common = struct.pack("<IHH", 88, 6, 0) + bytes(40) + bytes(44)
    return frame + common + struct.pack("<II", 0, len(lst)) + lst


def note(*paras, endnote=False) -> Ctrl:
    info = bytearray(14)
    info[10:12] = struct.pack("<H", 1 if endnote else 0)
    return obj(17, bytes(info) + plist(*paras))


def margin(*paras, footer=False) -> Ctrl:
    info = bytearray(10)
    info[8] = 1 if footer else 0
    return obj(16, bytes(info) + plist(*paras))


def comment(*paras) -> Ctrl:
    return obj(15, bytes(8) + plist(*paras))


def outline(level: int) -> Ctrl:
    b = bytearray(64)
    b[0:2] = struct.pack("<H", 28)
    b[2:4] = struct.pack("<H", 1)
    b[4] = 1
    b[5] = level
    return Ctrl(bytes(b))


def tab() -> Ctrl:
    return Ctrl(struct.pack("<H", 9) + bytes(6))


def raw(*codes: int) -> Ctrl:
    """hchars written as they are (private codes)."""
    return Ctrl(b"".join(struct.pack("<H", c) for c in codes))


def build(paras, title="", author="", styles=("바탕글",), images=(), compressed=True, encrypted=False) -> bytes:
    info = bytearray(128)
    info[96:98] = struct.pack("<H", 1 if encrypted else 0)
    info[124] = 1 if compressed else 0
    summary = hchars(title, 112) + bytes(112) + hchars(author, 112) + bytes(112 * 6)
    body = b"".join(struct.pack("<H", 1) + kchars("명조", 40) for _ in range(7))
    body += struct.pack("<H", len(styles)) + b"".join(kchars(s, 20) + shape() + bytes(187) for s in styles)
    body += plist(*paras)
    for name, data in images:
        blk = kchars(name, 16) + kchars("bmp", 16) + data
        body += struct.pack("<II", 1, len(blk)) + blk
    body += bytes(8)
    if compressed:
        z = zlib.compressobj(9, zlib.DEFLATED, -15)
        body = z.compress(body) + z.flush()
    return SIGNATURE + bytes(info) + summary + body

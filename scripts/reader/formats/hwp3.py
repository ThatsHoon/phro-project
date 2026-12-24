"""HWP 3.x (Hangul 96 and 97 binary) to the document model.

The layout is Hancom's published HWP 3.0 file format document (한글문서파일구조3.0): a 30-byte signature, 128 bytes
of document information (encryption at 96, compression at 124, the information blocks' length at 126), the 1008-byte
summary (title, subject, author, date and keywords as hchar strings), the information blocks, then the body, raw
deflate when compressed: 7 font lists, the styles, the paragraph list and the additional information blocks (an
embedded picture is block 1: its name, its format, then its bytes from offset 32).
본 제품은 한글과컴퓨터의 한글 문서 파일(.hwp) 공개 문서를 참고하여 개발하였습니다.

The sizes of the special characters, the drawing object tree (its frame header, common header attributes, per-type
details and a text box's paragraph list), the Hangul araea as old-Hangul jamo and Hancom's private code ranges for
symbols and hanja (the KS X 1001 rows at strides 96 and 94, the measured private codes) follow rhwp
src/parser/hwp3 (MIT): mod.rs, drawing.rs, johab.rs and outline_numbering.rs. Private codes rhwp maps to Hancom's
private-use characters are written as the characters they show where that is known and dropped otherwise.
"""
import struct
from bisect import bisect_left
from collections import Counter
from pathlib import Path

from .. import limits
from ..containers import flate
from ..images import sniff
from ..limits import ReadError
from ..model import Bold, Cell, Doc, Image, NoteRef, Para, Table, Text
from . import hancom_heads
from .hancom import Look, Scopes, equation, flat, heading_level, lone_equations, next_marker, paragraph, place, plain
from .hancom import style_name_level
from .hancom_chars import overlapped
from .word_fields import comment_note, properties

_HEAD, _INFO, _SUMMARY = 30, 128, 1008
_CHO = (-1, -1, *range(19), *(-1,) * 11)
_JUNG = (-1, -1, -1, 0, 1, 2, 3, 4, -1, -1, 5, 6, 7, 8, 9, 10, -1, -1, 11, 12, 13, 14, 15, 16, -1, -1, 17, 18, 19,
         20, -1, -1)
_JONG = (-1, *range(17), -1, *range(17, 28), -1, -1)
_PRIVATE = {
    0x0081: "“", 0x0082: "”", 0x0083: "‘", 0x0084: "’", 0x3404: "․", 0x3446: "→",
    0x35E1: "─", 0x3479: "▷", 0x347A: "▶", 0x3441: "■", 0x2F67: "▸", 0x2F00: "□",
    0x203B: "※", 0x2015: "―", 0x2010: "‐", 0x2013: "–", 0x2103: "℃", 0x2113: "ℓ",
    0x2190: "←", 0x2192: "→", 0x2193: "↓", 0x2219: "∙", 0x22C5: "⋅", 0x2024: "・",
    0x2058: "△", 0x205A: "○", 0x2F08: "▪", 0x2F11: "◦", 0x2F14: "◦", 0x3157: "‧",
    0x0480: "ː", 0x1F2E: "の", 0x32B0: "ｰ", 0x3067: "‘", 0x3068: "’", 0x309B: "｢",
    0x309D: "｣", 0x37ED: "═", 0x2022: "•", 0x2F17: "•", 0x2F06: "■",
    **{0x2E01 + k: chr(0x2460 + k) for k in range(7)}, **{0x2C21 + k: chr(0x24D0 + k) for k in range(6)},
    **{0x2C40 + k: chr(0x3260 + k) for k in range(3)}, **{0x37C0 + k: c for k, c in enumerate("한글과컴퓨터")},
    0x3013: "┌", 0x3014: "┬", 0x3015: "┐", 0x3019: "└", 0x301B: "┘", 0x301D: "│", 0x301C: "─", 0x301E: "┌",
    0x3024: "└", 0x3027: "─", 0x303D: "═", 0x3048: "═", 0x2BCE: "(인)", 0x3366: "□",
    **{c: "" for c in (0x2E00, 0x2E0A, 0x2E0B, 0x2E0D, 0x2E0E, 0x2E0F, 0x2E10, 0x2E11, 0x2E12, 0x25F5)},
}
_VARIANT = {"∼": "～", "⊙": "◉"}
_DEFAULT_OUTLINE = (("^1.", "ROMAN_CAPITAL"), ("^2)", "DIGIT"), ("(^3)", "DIGIT"), ("^4.", "HANGUL_SYLLABLE"),
                    ("^5)", "HANGUL_SYLLABLE"), ("(^6)", "HANGUL_SYLLABLE"), ("^7", "CIRCLED_DIGIT"))
# special characters by code: total bytes with the code, and the hchars they count
_SIMPLE = {30: 4, 31: 4, 24: 6, 25: 6, 9: 8, 23: 10, 22: 24, 26: 246, 28: 64, 1: 8, 18: 8, 19: 8, 20: 8, 21: 8}
_FIXED_TAIL = {6: 34, 7: 76, 8: 88, 14: 84}
_DRAW_DETAIL = {0: 8, 2: 8, 3: 8, 1: 12, 4: 12, 8: 24, 9: 0}


def _ks(row: int, cell: int) -> str:
    if not (0xA1 <= row <= 0xFE and 0xA1 <= cell <= 0xFE):
        return ""
    try:
        c = bytes((row, cell)).decode("euc_kr")
    except UnicodeDecodeError:
        return ""
    return _VARIANT.get(c, c) if len(c) == 1 else ""


def char(ch: int) -> str:
    """One hchar as text: ASCII, a Johab syllable (the araea as old-Hangul jamo), Latin-1, Hancom's private symbols
    and hanja; "" for a code with no known character."""
    if ch < 0x80:
        return chr(ch)
    if ch >= 0x8000:
        cho, jung, jong = _CHO[ch >> 10 & 31], _JUNG[ch >> 5 & 31], _JONG[ch & 31]
        if (ch >> 5 & 31) == 30:
            if jong < 0 or (cho < 0 and ch >> 10 & 31 != 1):
                return ""
            return (chr(0x1100 + cho) if cho >= 0 else "") + "ᆞ" + (chr(0x11A7 + jong) if jong else "")
        if cho >= 0 and jung >= 0 and jong >= 0:
            return chr(0xAC00 + cho * 588 + jung * 28 + jong)
        try:
            return bytes((ch >> 8, ch & 255)).decode("johab")
        except UnicodeDecodeError:
            return ""
    if 0xA0 <= ch <= 0xFF:
        return chr(ch)
    if 0x3590 <= ch <= 0x3599:
        return chr(0x2160 + ch - 0x3590)
    if 0x36E7 <= ch <= 0x36F0:
        return chr(0x2460 + ch - 0x36E7)
    if ch in _PRIVATE:
        return _PRIVATE[ch]
    if 0x3401 <= ch and (ch - 0x3401) // 96 <= 0xAC - 0xA1:
        return _ks(0xA1 + (ch - 0x3401) // 96, 0xA1 + (ch - 0x3401) % 96)
    if 0x4000 <= ch and (ch - 0x4000) // 94 <= 0xFD - 0xCA:
        return _ks(0xCA + (ch - 0x4000) // 94, 0xA1 + (ch - 0x4000) % 94)
    return ""


def hstr(data: bytes) -> str:
    """An hchar string up to its first 0."""
    out = []
    for (ch,) in struct.iter_unpack("<H", data[:len(data) // 2 * 2]):
        if not ch:
            break
        out.append(char(ch))
    return "".join(out).strip()


def kstr(data: bytes) -> str:
    """A kchar string (ASCII bytes and big-endian Johab pairs) up to its first 0."""
    out, i = [], 0
    while i < len(data) and data[i]:
        if data[i] < 0x80:
            out.append(chr(data[i]))
            i += 1
        else:
            out.append(char(int.from_bytes(data[i:i + 2], "big")) if i + 1 < len(data) else "")
            i += 2
    return "".join(out).strip()


class _Short(Exception):
    """The body ended inside a structure."""


class _Cur:
    def __init__(self, data: bytes, pos: int = 0):
        self.data, self.pos = data, pos

    def take(self, n: int) -> bytes:
        end = self.pos + n
        if n < 0 or end > len(self.data):
            raise _Short
        out = self.data[self.pos:end]
        self.pos = end
        return out

    def skip(self, n: int) -> None:
        if n < 0 or self.pos + n > len(self.data):
            raise _Short
        self.pos += n

    def u8(self) -> int:
        return self.take(1)[0]

    def u16(self) -> int:
        return int.from_bytes(self.take(2), "little")

    def u32(self) -> int:
        return int.from_bytes(self.take(4), "little")


def _shape(b: bytes) -> tuple[int, bool]:
    """A character shape's size and boldness."""
    return int.from_bytes(b[:2], "little"), bool(b[26] & 2)


class _Para(Look):
    """A paragraph being read: its inlines, the run's text and boldness, its equations, the blocks after it and its
    outline level and number."""

    def __init__(self, nohead):
        super().__init__(nohead)
        self.inl, self.run, self.bold, self.eqs, self.extras = [], [], False, [], []
        self.size, self.counted = 0, 0
        self.level, self.number = 0, None

    def count(self):
        self.look("".join(self.run[self.counted:]), self.bold, self.size)
        self.counted = len(self.run)

    def flush(self):
        self.count()
        self.counted = 0
        if self.run:
            t = Text("".join(self.run))
            self.inl.append(Bold([t]) if self.bold else t)
            self.run = []

    def add(self, inline):
        self.flush()
        self.inl.append(inline)


class _Reader:
    saw = Scopes.saw

    def __init__(self, ctx, doc):
        self.ctx, self.doc = ctx, doc
        self.styles: list[int] = []
        self.counters: dict = {}
        self.numbers = Counter()
        self.holder = (None, 0)  # the object whose caption is read: its kind of number and its number (hancom.Scopes.hold)
        self.notes = Counter()
        self.pictures: list = []
        self.image_bytes = 0
        self.looks, self.inner = [], {}  # hancom.Scopes.saw

    def plist(self, cur, depth, out, nohead=True) -> list:
        """Paragraphs up to the list's end (a paragraph of no characters) into `out`."""
        if depth > limits.MAX_DEPTH:
            raise ReadError("damaged", "hwp 3.x paragraphs nested too deep")
        while True:
            if depth == 0 and self.ctx.late():
                return out
            follow, n = cur.u8(), cur.u16()
            if n == 0:
                cur.skip(40)
                return out
            out.extend(self.para(cur, depth, follow, n, nohead))

    def para(self, cur, depth, follow, n, nohead) -> list:
        lines, styled = cur.u16(), cur.u8()
        cur.skip(5)
        style = cur.u8()
        st = _Para(nohead)
        st.size, st.bold = _shape(cur.take(31))
        if follow == 0:
            cur.skip(187)
        cur.skip(14 * lines)
        runs = {}
        if styled:
            for i in range(n):
                if cur.u8() != 1:
                    runs[i] = _shape(cur.take(31))
        i = 0
        while i < n:
            if i in runs and runs[i] != (st.size, st.bold):
                size, bold = runs[i]
                if bold != st.bold:
                    st.flush()
                st.count()
                st.size, st.bold = size, bold
            ch = cur.u16()
            i += 1
            if ch in (0, 13):
                continue
            if ch >= 32:
                st.run.append(char(ch))
            elif ch in _SIMPLE:
                tail = cur.take(_SIMPLE[ch] - 2)
                i += _SIMPLE[ch] // 2 - 1
                self.simple(ch, tail, st)
            else:
                head = cur.take(6)
                i += 3
                self.control(ch, int.from_bytes(head[:4], "little"), cur, depth, st)
        st.flush()
        return self.finish(st, style, nohead)

    def simple(self, ch, tail, st) -> None:
        if ch in (9, 31):
            st.run.append(" ")
        elif ch == 30:
            st.run.append(" ")
        elif ch == 23:
            st.run.append(overlapped(hstr(tail[:6]), 0))
        elif ch == 1:
            st.run.extend(chr(c) for c in struct.unpack_from("<HH", tail, 2) if 0x30 <= c <= 0x39)
        elif ch == 18:
            kind = struct.unpack_from("<H", tail)[0]
            if self.holder[0] == kind:
                st.run.append(str(self.holder[1]))
            elif 1 <= kind <= 5:
                self.numbers[kind] += 1
                st.run.append(str(self.numbers[kind]))
        elif ch == 19:
            kind, num = struct.unpack_from("<HH", tail)
            if 1 <= kind <= 5 and num:
                self.numbers[kind] = num - 1
        elif ch == 28:
            self.outline(tail, st)

    def outline(self, tail, st) -> None:
        """An outline paragraph (kind 1) at its level, numbered by its custom formats (shape 0) or the defaults."""
        kind, shape, level = struct.unpack_from("<H", tail)[0], tail[2], min(tail[3], 6)
        if kind != 1:
            return
        fmts = _DEFAULT_OUTLINE
        if shape == 0:
            codes = struct.unpack_from("<7H", tail, 18)
            if set(codes) <= {0, 5} and 5 in codes:
                fmts = tuple((f"{hstr(tail[32 + 4 * k:34 + 4 * k])}^{k + 1}{hstr(tail[34 + 4 * k:36 + 4 * k])}",
                              "HANGUL_SYLLABLE" if c == 5 else "DIGIT") for k, c in enumerate(codes))
        levels = {k + 1: (f, kind_, 1) for k, (f, kind_) in enumerate(fmts)}
        st.level, st.number = level + 1, next_marker(levels, self.counters, level)

    def control(self, ch, size, cur, depth, st) -> None:
        if ch == 10:
            self.box(cur, depth, st)
        elif ch == 11:
            self.picture(cur, depth, st)
        elif ch == 15:
            cur.skip(8)
            self.notes["cm"] += 1
            nid = f"cm-{self.notes['cm']}"
            self.doc.notes[nid] = comment_note(self.plist(cur, depth + 1, []), "")
            st.add(NoteRef(nid))
        elif ch == 16:
            info = cur.take(10)
            if text := flat(self.plist(cur, depth + 1, [])):
                (self.doc.footers if info[8] == 1 else self.doc.headers).append(text)
        elif ch == 17:
            info = cur.take(14)
            key = "en" if struct.unpack_from("<H", info, 10)[0] == 1 else "fn"
            self.notes[key] += 1
            nid = f"{key}-{self.notes[key]}"
            self.doc.notes[nid] = self.plist(cur, depth + 1, [])
            st.add(NoteRef(nid))
        elif ch in (5, 29):
            cur.skip(size)
        elif ch in _FIXED_TAIL:
            cur.skip(_FIXED_TAIL[ch])

    def numbered(self, cur, depth, kind, number) -> list:
        """An object's caption, whose number is the object's own."""
        outer, self.holder = self.holder, (kind, number)
        out = self.plist(cur, depth + 1, [])
        self.holder = outer
        return out

    def box(self, cur, depth, st) -> None:
        """A table, text box, equation or button: its cells' paragraph lists, then its caption's."""
        info = cur.take(84)
        kind, count = struct.unpack_from("<HH", info, 78)
        grid = cur.take(27 * count)
        cells = []
        own = {0: 4, 2: 5}.get(kind)
        self.numbers[own] += 1
        number = self.numbers[own]
        for k in range(count):
            x, y, w, h = struct.unpack_from("<4H", grid, 27 * k + 4)
            cells.append((x, y, w, h, self.plist(cur, depth + 1, [])))
        caption = self.numbered(cur, depth, own, number)
        if kind == 2:
            script = "\n".join(plain(b.inlines) for b in (cells[0][4] if cells else []) if isinstance(b, Para))
            eq = equation(script)
            if eq is not None:
                st.add(eq)
                if not isinstance(eq, Text):
                    st.eqs.append(eq)
            st.extras.extend(caption)
        elif kind == 0 and cells:
            st.extras.append(Table(self.grid(cells), flat(caption)))
        else:
            for *_, blocks in cells:
                st.extras.extend(blocks)
            st.extras.extend(caption)

    @staticmethod
    def grid(cells) -> list:
        """Cells at their HWP-unit boxes as rows of cells, edges within 10 units one line."""
        def lines(vals):
            out = []
            for v in sorted(set(vals)):
                if not out or v - out[-1] >= 10:
                    out.append(v)
            return out

        def at(edges, v):
            k = bisect_left(edges, v)
            return min((j for j in (k - 1, k) if 0 <= j < len(edges)), key=lambda j: abs(edges[j] - v))

        xs = lines([c[0] for c in cells] + [c[0] + c[2] for c in cells])
        ys = lines([c[1] for c in cells] + [c[1] + c[3] for c in cells])
        placed = []
        for x, y, w, h, blocks in cells:
            r, c = at(ys, y), at(xs, x)
            placed.append((r, c, max(1, at(ys, y + h) - r), max(1, at(xs, x + w) - c), Cell(blocks)))
        return place(placed)

    def picture(self, cur, depth, st) -> None:
        """A picture: an embedded one (kind 2) found by name among the additional blocks, a drawing's (kind 3) text
        boxes; an OLE object (kind 1) is counted under object. Its caption is the image's text."""
        info = cur.take(348)
        ext = cur.take(struct.unpack_from("<I", info)[0])
        self.numbers[3] += 1
        caption = self.numbered(cur, depth, 3, self.numbers[3])
        kind = info[74]
        if kind == 2:
            img = Image(b"", flat(caption), codepage="cp949")
            self.pictures.append((kstr(info[83:339]), img, st.extras))
            st.extras.append(img)
            return
        if kind == 3 and ext:
            try:
                self.drawing(_Cur(ext), depth, st.extras)
            except _Short:
                self.ctx.skipped["shape"] += 1
        elif kind == 1:
            self.ctx.skipped["object"] += 1
        st.extras.extend(caption)

    def drawing(self, cur, depth, out) -> None:
        if cur.u32() > 24:
            cur.skip(24 + 621)
        else:
            cur.skip(24)
        self.shapes(cur, depth + 1, out)

    def shapes(self, cur, depth, out) -> None:
        """Drawing objects and their children: each common header, its surplus holding a shape's text when it does,
        then the type's details, a text box's being its paragraph list."""
        if depth > limits.MAX_DEPTH:
            raise ReadError("damaged", "hwp 3.x drawing objects nested too deep")
        while True:
            start = cur.pos
            size, kind, link = struct.unpack("<IHH", cur.take(8))
            cur.skip(40)
            opts = struct.unpack_from("<I", cur.take(44), 40)[0]
            used = start + 92 + (32 if opts >> 17 & 1 else 0) + (28 if opts >> 16 & 1 else 0) + (
                278 if opts >> 18 & 1 else 0)
            end = start + 4 + size
            cur.pos = used
            if used < end <= len(cur.data) and end - used <= 65536:
                if kind != 6 and end - used >= 8:
                    n1, n2 = struct.unpack_from("<II", cur.data, used)
                    if n1 + n2 == end - used - 8 and n2:
                        self.plist(_Cur(cur.data[used + 8 + n1:end]), depth + 1, out)
                cur.pos = end
            if kind in _DRAW_DETAIL:
                cur.skip(_DRAW_DETAIL[kind])
            elif kind == 6:
                cur.skip(4)
                self.plist(_Cur(cur.take(cur.u32())), depth + 1, out)
            elif kind in (5, 7, 10, 11):
                cur.skip(4)
                count = cur.u32()
                cur.skip(4 + 8 * count + (count if kind >= 10 else 0))
            else:
                cur.skip(cur.u32())
                cur.skip(cur.u32())
            if link & 2:
                self.shapes(cur, depth + 1, out)
            if not link & 1:
                return

    def finish(self, st, style, nohead) -> list:
        out = lone_equations(st.inl, st.eqs)
        text = plain(st.inl)
        level = 0
        if not nohead:
            level = heading_level(min(st.level, 6) or (self.styles[style] if style < len(self.styles) else 0), text)
        main = paragraph(st.inl, text, level, st.number)
        self.saw(st, main)
        return ([main] if main else []) + out + st.extras

    def images(self, cur) -> None:
        """The additional information blocks: each embedded picture's bytes given to the images that name it. Every
        placement is charged against IMAGE_BYTES; one past it, or one whose bytes are not an image, is counted under
        image and left out."""
        found = {}
        while cur.pos + 8 <= len(cur.data):
            bid, size = struct.unpack("<II", cur.take(8))
            if bid == 0 and size == 0:
                break
            data = cur.take(size)
            if bid == 1 and len(data) > 32:
                found.setdefault(kstr(data[:16]), data[32:])
        for name, img, holder in self.pictures:
            data = found.get(name)
            if data is not None and sniff(data) is not None and self.image_bytes + len(data) <= limits.IMAGE_BYTES:
                self.image_bytes += len(data)
                img.data = data
            else:
                self.ctx.skipped["image"] += 1
                holder.remove(img)


def parse(path, ctx) -> Doc:
    data = Path(path).read_bytes()
    if len(data) < _HEAD + _INFO + _SUMMARY:
        raise ReadError("damaged", "hwp 3.x file cut short")
    info = data[_HEAD:_HEAD + _INFO]
    if struct.unpack_from("<H", info, 96)[0]:
        raise ReadError("encrypted")
    summary = data[_HEAD + _INFO:_HEAD + _INFO + _SUMMARY]
    field = [hstr(summary[k * 112:(k + 1) * 112]) for k in range(9)]
    doc = Doc(title=field[0])
    if kept := properties([("subject", field[1]), ("author", field[2]), ("date", field[3]),
                           ("keywords", " ".join(f for f in field[4:6] if f)),
                           ("comments", " ".join(f for f in field[6:9] if f))]):
        doc.meta["properties"] = kept
    body = data[_HEAD + _INFO + _SUMMARY + struct.unpack_from("<H", info, 126)[0]:]
    if info[124]:
        try:
            body = flate.inflate(body, flate.Budget())
        except flate.Truncated as e:
            body = e.data
        except ValueError:
            raise ReadError("damaged", "hwp 3.x body is not a deflate stream") from None
    cur = _Cur(body)
    r = _Reader(ctx, doc)
    try:
        for _ in range(7):
            cur.skip(40 * cur.u16())
        for _ in range(cur.u16()):
            r.styles.append(style_name_level(kstr(cur.take(20))))
            cur.skip(31 + 187)
    except _Short:
        raise ReadError("damaged", "hwp 3.x body cut short in its fonts or styles") from None
    with ctx.guard("document"):
        r.plist(cur, 0, doc.blocks, nohead=False)
        hancom_heads.find(doc.blocks, r.looks, r.inner)
        r.images(cur)
    for name, img, holder in r.pictures:
        if not img.data and img in holder:
            holder.remove(img)
    return doc

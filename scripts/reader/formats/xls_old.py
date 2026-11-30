"""Excel 2.x, 3.0 and 4.0 files (BIFF2, BIFF3, BIFF4): one raw record stream, not a compound file. A file is one
worksheet, or a BIFF4 workbook (BOF type 0x0100, Excel 4.0's .xlw) whose sheet substreams sit inside its own BOF and
EOF, after its globals, each behind a SHEETHDR (0x008F: the substream's length, then its name). Layouts follow the
OpenOffice.org description of the Excel file format, its BIFF2-BIFF4 parts.

A record is an id and a length as in BIFF8, CONTINUE included (`biff.Stream`). Strings are bytes in the CODEPAGE's code
page (cp1252 without one) behind a length: one byte in BIFF2 cells and in every FORMAT, two in BIFF3 and BIFF4 cells and
STRINGs. A BIFF2 cell carries three attribute bytes after its row and column, the low 6 bits of the second its number
format; a BIFF3 or BIFF4 cell carries an XF index, and the XF (0x0243, 0x0443) holds the format in its second byte. A
format is the FORMAT record at that place in the substream (BIFF4's has two unused bytes before its string); a worksheet
of a workbook without its own FORMAT and XF records uses the workbook's. Cached formula results are shown (a string one
from the STRING after it) and their tokens read by `ptg` into the sheet's formulas paragraph: a FORMULA's after its
result and BIFF2's recalc byte or the later option flags, an ARRAY's (the range, BIFF2's recalc byte or the option
flags) for the cells whose tExp names the FORMULA before it, each behind a count of one byte in BIFF2 and two later; a
ROW with fDyZero (0x20 at 12) and a COLINFO with bit 0 at 8 hide their rows and columns; a sheet's NAMEs are its names
fact and what a tName names, unless an EXTERNNAME, which shares their index, is in the stream; a NOTE (row, column,
length, text; row 0xFFFF continues the one before) is a fact of its sheet; a picture OBJ (ot 8) is the image of the
IMDATA after it (`xls_drawing.imdata`, its CONTINUEs joined), placed after the sheet's cells; another OBJ is counted as
a chart (5) or shape. Chart and macro sheets are not read, a chart counted under chart."""
import struct

from ..limits import ReadError
from ..model import Doc, Section
from ..numfmt import code_for
from . import biff, ptg, sheet_grid, xls_drawing

BOFS = {0x0009: 2, 0x0209: 3, 0x0409: 4}
_WORKSHEET, _CHART, _WORKBOOK = 0x0010, 0x0020, 0x0100
_EOF, _CODEPAGE, _DATEMODE, _NOTE, _OBJ, _ROW, _COLINFO = 0x000A, 0x0042, 0x0022, 0x001C, 0x005D, 0x0208, 0x007D
_SHEETHDR, _IMDATA = 0x008F, 0x007F
_FORMAT = {2: 0x001E, 3: 0x001E, 4: 0x041E}
_XF = {2: 0x0043, 3: 0x0243, 4: 0x0443}
_FORMULA = {2: 0x0006, 3: 0x0206, 4: 0x0406}
_STRING = {2: 0x0007, 3: 0x0207, 4: 0x0207}
_ARRAY = {2: 0x0021, 3: 0x0221, 4: 0x0221}
_NAME = {2: 0x0018, 3: 0x0218, 4: 0x0218}
_EXTERNNAME = {2: 0x0023, 3: 0x0223, 4: 0x0223}
_ERRORS = {0x00: "#NULL!", 0x07: "#DIV/0!", 0x0F: "#VALUE!", 0x17: "#REF!", 0x1D: "#NAME?", 0x24: "#NUM!", 0x2A: "#N/A"}
_OBJECTS = {5: "chart", 8: "image"}


def is_old(head: bytes) -> bool:
    """The head is a BIFF2, BIFF3 or BIFF4 BOF of a worksheet, chart, macro sheet or workbook."""
    if len(head) < 8:
        return False
    rid, size, _, dt = struct.unpack_from("<4H", head)
    return rid in BOFS and size >= 4 and dt in (_WORKSHEET, _CHART, 0x0040, _WORKBOOK)


def parse(path, ctx) -> Doc:
    with open(path, "rb") as f:
        data = f.read()
    return _Book(data, ctx).read()


class _Book:
    def __init__(self, data: bytes, ctx):
        self.data, self.ctx = data, ctx
        self.v = BOFS[struct.unpack_from("<H", data)[0]]
        self.codec, self.date1904 = "cp1252", False
        self.names: list[str] = []
        self.book = ([], [])  # the workbook's (formats, XF formats)
        self.budget = sheet_grid.Budget()
        self.found: list = []  # the sheet's pictures: each picture OBJ's IMDATA image, None when not read
        self.spent = [0, 0]  # image bytes placed, pictures placed (xls_drawing.placed)
        self.prev = None

    def read(self) -> Doc:
        out, kinds, home, grid, own, notes, forms, defs, pending = [], [], 0, None, self.book, [], ([], {}), [], None
        data = self.data
        for rec in biff.Stream(data, self.ctx).records(0):
            rid, off, size = rec.id, rec.off, rec.size
            body = data[off:off + size]
            if rid == _IMDATA:
                body += b"".join(data[o:o + n] for o, n in rec.conts)
            if rid in BOFS:
                kind = struct.unpack_from("<H", body, 2)[0] if size >= 4 else None
                if grid is not None or kind == _CHART:
                    self.ctx.skipped["chart"] += 1
                elif kind == _WORKSHEET and kinds in ([], [_WORKBOOK]):
                    name = self.names[len(out)] if len(out) < len(self.names) else f"Sheet{len(out) + 1}"
                    grid, own = sheet_grid.Grid(name, self.budget, self.ctx), ([], [])
                    notes, forms, defs, self.found = [], ([], {}), [], []
                    home, pending = len(kinds) + 1, None
                kinds.append(kind)
                continue
            if rid == _EOF:
                if grid is not None and len(kinds) == home:
                    self._finish(grid, notes, forms, defs, out)
                    grid, own = None, self.book
                if kinds:
                    kinds.pop()
                continue
            if (len(kinds) != home) if grid is not None else (kinds != [_WORKBOOK]):
                continue
            try:
                pending = self._record(rid, body, own, grid, notes, forms, defs, pending)
            except (ValueError, struct.error, IndexError):
                self.ctx.skipped["record"] += 1
            self.prev = rid
        if not out:
            raise ReadError("damaged", "no readable sheets")
        return Doc(blocks=out)

    def _finish(self, grid, notes, forms, defs, out):
        """A worksheet's formulas, names and notes into its grid, and the grid as a sheet section into `out`."""
        own_names = [] if None in defs else [d.name for d in defs]
        env = ptg.Env(False, biff=self.v, codec=self.codec, names=own_names)
        ptg.put(grid, *forms, env, self.ctx)
        grid.fact("Names", *ptg.names((d for d in defs if d), env, self.ctx))
        if notes:
            grid.fact("Notes", [(f"{sheet_grid.address(r, c)}: {t}", False) for r, c, t in notes])
        out.append(Section("sheet", grid.name,
                           blocks=grid.sheet_blocks() + xls_drawing.placed(self.found, self.spent, self.ctx)))

    def _record(self, rid, body, own, grid, notes, forms, defs, pending):
        """One record of a workbook's globals or a worksheet; the (row, col, format) of a formula waiting for its
        STRING (an ARRAY between them keeps it), else None. A FORMULA's (row, col, tokens, extra) go into forms[0],
        an ARRAY's (tokens, extra, True) into forms[1] under the cell of the FORMULA before it; a NAME's DefinedName and
        an EXTERNNAME's None into defs."""
        v = self.v
        if rid == _CODEPAGE:
            self.codec = biff.codec(struct.unpack_from("<H", body)[0])
        elif rid == _DATEMODE:
            self.date1904 = bool(struct.unpack_from("<H", body)[0])
        elif rid == _FORMAT[v]:
            at = 2 if v == 4 else 0
            own[0].append(self._text(body, at, 1))
        elif rid == _XF[v]:
            own[1].append(body[2] & 0x3F if v == 2 else body[1])
        elif rid == _SHEETHDR:
            self.names.append(self._text(body, 4, 1))
        elif grid is None:
            return None
        elif rid == _STRING[v]:
            if pending is not None:
                row, col, fmt = pending
                grid.put(row, col, self._show(self._text(body, 0, 1 if v == 2 else 2), fmt, own))
            return None
        elif rid == _NAME[v]:
            defs.append(self._defined(body))
        elif rid == _EXTERNNAME[v]:
            defs.append(None)
        elif rid == _ARRAY[v]:
            if forms[0]:
                forms[1].setdefault(forms[0][-1][:2], (*self._tokens(body, 7 if v == 2 else 8), True))
            return pending
        elif rid == _FORMULA[v]:
            row, col, fmt, at = self._place(body, own)
            if len(body) >= (17 if v == 2 else 18):
                forms[0].append((row, col, *self._tokens(body, 16)))
            res = body[at:at + 8]
            if len(res) < 8:
                raise ValueError("short FORMULA")
            if res[6:8] != b"\xff\xff":
                grid.put(row, col, self._show(struct.unpack("<d", res)[0], fmt, own))
            elif res[0] == 0:
                return row, col, fmt
            elif res[0] == 1:
                grid.put(row, col, self._show(bool(res[2]), fmt, own))
            elif res[0] == 2:
                grid.put(row, col, _ERRORS.get(res[2], "#N/A"))
        elif rid == _NOTE:
            row, col, n = struct.unpack_from("<3H", body)
            text = body[6:6 + n].decode(self.codec, "replace")
            if row != 0xFFFF:
                notes.append((row, col, text))
            elif notes:
                notes[-1] = notes[-1][:2] + (notes[-1][2] + text,)
        elif rid == _OBJ:
            kind = _OBJECTS.get(struct.unpack_from("<H", body, 4)[0], "shape")
            if kind == "image":
                self.found.append(None)
            else:
                self.ctx.skipped[kind] += 1
        elif rid == _IMDATA:
            if self.prev == _OBJ and self.found and self.found[-1] is None:
                self.found[-1] = xls_drawing.imdata(body)
        elif rid == _ROW and v > 2:
            if struct.unpack_from("<H", body, 12)[0] & 0x20:
                grid.hide_row(struct.unpack_from("<H", body)[0])
        elif rid == _COLINFO and v > 2:
            if struct.unpack_from("<H", body, 8)[0] & 1:
                grid.hide_cols(*struct.unpack_from("<HH", body))
        else:
            self._cell(rid, body, own, grid)
        return None

    def _cell(self, rid, body, own, grid):
        v = self.v
        if (rid >> 8) != (0 if v == 2 else 2) or rid & 0xFF not in (2, 3, 4, 5, 0x7E):
            return
        row, col, fmt, at = self._place(body, own)
        low = rid & 0xFF
        if low == 2 and v == 2:
            value = struct.unpack_from("<H", body, at)[0]
        elif low == 3:
            value = struct.unpack_from("<d", body, at)[0]
        elif low == 4:
            value = self._text(body, at, 1 if v == 2 else 2)
        elif low == 5:
            if body[at + 1]:
                grid.put(row, col, _ERRORS.get(body[at], "#N/A"))
                return
            value = bool(body[at])
        elif low == 0x7E:
            value = biff.rk(struct.unpack_from("<I", body, at)[0])
        else:
            return
        grid.put(row, col, self._show(value, fmt, own))

    def _place(self, body, own):
        """A cell's row, column, number format index and the offset of its value."""
        row, col = struct.unpack_from("<HH", body)
        if self.v == 2:
            return row, col, body[5] & 0x3F, 7
        xf = struct.unpack_from("<H", body, 4)[0]
        xfs = own[1] or self.book[1]
        return row, col, xfs[xf] if xf < len(xfs) else 0, 6

    def _tokens(self, body: bytes, at: int) -> tuple:
        """A formula's tokens behind their count at `at`, and the extra data after them."""
        n = body[at] if self.v == 2 else struct.unpack_from("<H", body, at)[0]
        start = at + (1 if self.v == 2 else 2)
        return body[start:start + n], body[start + n:]

    def _defined(self, body: bytes) -> biff.DefinedName:
        """A NAME: BIFF2's option flags (macro bits only), macro kind, shortcut, the name's length and the token
        count, a byte each, then the name and the tokens; BIFF3/4's flags as BIFF8's in two bytes, the shortcut, the
        length and a two-byte count. A damaged one keeps its place with an empty name."""
        if self.v == 2:
            flags, (cch, sz), start = 0, body[3:5], 5
        else:
            flags, cch, sz = struct.unpack_from("<HxBH", body)
            start = 6
        raw, rgce = body[start:start + cch], body[start + cch:start + cch + sz]
        if len(raw) != cch or len(rgce) != sz:
            return biff.DefinedName("", 0, 0, b"", b"")
        return biff.DefinedName(biff.builtin(raw.decode(self.codec, "replace"), flags), flags, 0, rgce, b"")

    def _text(self, body: bytes, at: int, width: int) -> str:
        n = body[at] if width == 1 else struct.unpack_from("<H", body, at)[0]
        raw = body[at + width:at + width + n]
        if len(raw) < n:
            raise ValueError("string past its record")
        return raw.decode(self.codec, "replace")

    def _show(self, value, fmt: int, own) -> str:
        formats = own[0] or self.book[0]
        code = formats[fmt] if fmt < len(formats) else code_for(fmt, {})
        if isinstance(value, str) and code == "General":
            return value
        return sheet_grid.shown(value, code, self.date1904)

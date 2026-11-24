"""iWork tables (`TST`) to one Table each, for Numbers sheets and for the tables Pages and Keynote place.

Ported from docling (MIT) `docling/backend/iwork/cells.py` (`iwa_cell`, `iwa_legacy_cell` with its checks,
`read_decimal128`, the version 5 cell's `style`), `docling/backend/iwork/archives.py` (`iwa_placements`,
`iwa_tile_placements`, `iwa_value_list`, `iwa_entry_string`, `iwa_entry_rich_text`, `data_picture`) and
`docling/backend/iwork/numbers_iwa.py` (`image_fill` and its use in `read_cells`), v2.150.0 (1ae470a1f4580881ed73853f64e0bf178f623c5e),
and from numbers-parser (MIT) `numbers_parser/cell.py` (`_from_storage`: the version 5 field order and the value
each cell type takes; `_unpack_decimal128`; `_custom_format`, `_format_decimal`, `_format_currency`),
`numbers_parser/model.py` (`storage_buffers`, `get_storage_buffers_for_row`, `calculate_merges_using_region_map`,
`DataLists`) and `numbers_parser/constants.py` (`FormatType`, `DECIMAL_PLACES_AUTO`, `DEFAULT_TILE_SIZE`, `EPOCH`;
the five currency symbols from `currencies.py`), v4.22.2 (f783064231a796df8ab5ef66daf7078c705df508).

Path: `TST.TableInfoArchive` (6000; in Pages `TST.WPTableInfoArchive`, 6007, whose field 1 is the 6000 message) 2 ->
model (6001: 4 the data store, 8 the name). The data store embeds 3 `TileStorage` {1 tiles {1 tileid, 2 -> Tile
6002}, 2 tile size, 256 when absent} and 1 the row headers {2 buckets -> 6006}, and names 2 the column bucket
(6006), 4 strings, 17 rich text (-> 6218 -> a text storage), 19 comments (-> 3056) and 22 formats (11 before
it) as `TableDataList`s (6005 {3 entries, 4 segments -> 6011}), and 13 the merges (6144 {1 CellRange {1 origin, 2
size}}, packed column << 16 | row). A tile row {1 tile_row_index, 6 buffer, 7 int16 offsets, 8 offsets x4} is table
row `tileid x tile size + tile_row_index` (docling adds field 1 as a first row, which is wrong past one tile); the
pre-BNC pair 3 and 4 is read only when 6 and 7 are absent. A cell is version 5 (u32 flags at 8, then the flagged
values in numbers-parser's order) or version 4, read as docling reads it.

Changes: rows are never allocated from a declared count (the model's 6 and 7 are not read); every value goes to
`sheet_grid.Grid`, whose caps stop the table, with `SHEET_SCAN` charged per unpacked cell; value lists, rich text
payloads, tiles and header buckets are read once a document by id, a tileid given twice keeps its last tile, a tile
is walked once a table and a row's offsets at most SHEET_COLS wide. Display follows the spec's table (decision 10): a number through its
format's Excel code (`format_code`, then `numfmt.display`), a date as the serial `36892 + s / 86400`, a duration as
`[h]:mm:ss`, a bool TRUE or FALSE, a formula error `#ERROR`; a format type numbers-parser renders otherwise (fraction,
scientific, base, rating, custom) shows the raw value. A cell comment becomes a footnote through the text reader's
`comment_thread`.

A cell's picture fill takes docling's route: the version 5 cell's style key (flag 0x20) -> the data store's 5 style
list (a `TableDataList`, entries {1 key, 4 -> TST.CellStyleArchive 6004}) -> 11 cell properties -> 1 fill -> 3 image
fill -> 6 TSP.DataReference -> the data member. Each style is resolved once a document; each picture is read once a
table through `Store.data` (charged against IMAGE_BYTES; a missing member counts `image`) and follows the table as an
Image, in the order its cells first name it, as a picture anchored on an xlsx sheet follows the sheet's grid. A table
whose cells hold only picture fills keeps its name as an empty Table's caption, then its pictures.

Charts (`chart_block`) are ported from docling `docling/backend/iwork/charts.py` (`iwa_chart`, `iwa_chart_grid`,
`iwa_chart_title`, `CHART_TYPES`) at the same pin: `TSCH.ChartDrawableArchive` (5021) extension 10000 ->
`ChartArchive` {1 type, 5 series direction, 7 grid, 10 -> 5023 title}, to `charts.series_table`. Changes from docling:
a grid past CHART_CELLS is read in part and counted `chart_cut` (docling drops its data), the kind is named in
charts.kind's words (stacked, 3-D and doughnut kept; docling reads them as the flat kind), a series without a name is
"Series N" as in the other formats' charts, and a non-style archive is read once a document by id.

A Numbers chart's 8 names its TN.ChartMediatorArchive (12006), whose formulas (read as numbers-parser `model.py`
`node_to_ref` reads a reference, at the same pin) give the table cells it is drawn from; `settle` names them in the
caption, as xlsx charts name their data range, and drops the rows a table read whole already shows.
"""
import collections
import math
import struct
from decimal import Decimal
from functools import lru_cache

from .. import charts, limits
from ..charts import caption, kind, series_table
from ..containers import pbwire
from ..model import Break, Cell, Hidden, Image, NoteRef, Table
from ..numfmt import MAX_CODE, display
from . import sheet_grid
from .iwork_text import ref, refs

TABLE_SEGMENTS = 100_000   # segments of one value table, with a visited set; the rest unread, counted `cells`
TILE_SIZE, TILE_SIZE_MAX = 256, 65_536  # the tile size when absent, and the largest one read (1 at least)

TABLE_INFO, PAGES_TABLE_INFO, MODEL, TILE, DATA_LIST, HEADERS, SEGMENT, MERGES, RICH_PAYLOAD, CELL_STYLE = (
    6000, 6007, 6001, 6002, 6005, 6006, 6011, 6144, 6218, 6004)
FILL_PATH = (11, 1, 3)  # TST.CellStyleArchive -> cell properties -> fill -> image fill (docling `image_fill`)

# cell types (byte 1 of a packed cell)
NUMBER, TEXT, DATE, BOOL, DURATION, ERROR, RICH, CURRENCY = 2, 3, 5, 6, 7, 8, 9, 10
NUMERIC_V4 = frozenset({NUMBER, DATE, BOOL, DURATION, CURRENCY})  # a version 4 cell carrying a double (docling)
# TSK.FormatStructArchive format types (numbers-parser FormatType)
F_BOOL, F_DECIMAL, F_CURRENCY, F_PERCENT, F_DATE, F_CHECKBOX = 1, 256, 257, 258, 261, 263
DECIMALS_AUTO = 253
SYMBOLS = {"USD": "$", "EUR": "€", "GBP": "£", "JPY": "JP¥", "KRW": "₩"}
EPOCH_SERIAL = 36892  # 2001-01-01, the iWork epoch, as a 1900-system serial
ISO_DATE, ISO_TIME = "yyyy-mm-dd", "yyyy-mm-dd hh:mm:ss"
DURATION_CODE = "[h]:mm:ss"
BOOL_CODE = '"TRUE";"FALSE";"FALSE"'  # positive TRUE, else FALSE (numbers-parser: a double above 0)
PERCENT_AUTO = "General%"  # not an Excel code: `show` scales the value by 100, shows it as General and adds "%"
DECIMAL128_BIAS = 6176
ERROR_TEXT = "#ERROR"

# version 5: (flag, width, name or None) in storage order; nothing after the comment id is read
_V5 = ((0x1, 16, "decimal"), (0x2, 8, "double"), (0x4, 8, "seconds"), (0x8, 4, "string"), (0x10, 4, "rich"),
       (0x20, 4, "style"), (0x40, 4, None), (0x80, 4, None), (0x100, 4, None), (0x200, 4, None), (0x400, 4, None),
       (0x800, 4, None), (0x1000, 4, None), (0x2000, 4, "number_format"), (0x4000, 4, "currency_format"),
       (0x8000, 4, "date_format"), (0x10000, 4, "duration_format"), (0x20000, 4, "text_format"),
       (0x40000, 4, "bool_format"), (0x80000, 4, "comment"))
_V5_MASK = 0xFFFFF
_ICU = {"yyyy": "yyyy", "yy": "yy", "MMMM": "mmmm", "MMM": "mmm", "MM": "mm", "M": "m", "dd": "dd", "d": "d",
        "EEEE": "dddd", "EEE": "ddd", "HH": "hh", "H": "h", "hh": "hh", "h": "h", "mm": "mm", "ss": "ss",
        "a": "AM/PM"}
_SIGN = bytes(1 if b < 0x80 else 0 for b in range(256))  # high byte of an int16: 1 where the value is not negative
_BROKEN = object()  # a cached part whose bytes could not be read
_LOST = object()  # a cell's string or rich key that its list does not hold


class _Cut(dict):
    """A value list read only in part (up to TABLE_SEGMENTS, or past a broken segment or entry): a key it lacks is
    already counted, `cells` or `record`, once for the list."""


def _str(v) -> str | None:
    return bytes(v).decode("utf-8", errors="replace") if isinstance(v, memoryview) else None


def decimal128(b: bytes) -> Decimal:
    """An IEEE 754-2008 decimal128 in its binary integer encoding (numbers-parser `_unpack_decimal128`, docling
    `read_decimal128`): sign bit 127, a 14-bit exponent biased by 6176, a 113-bit coefficient. ValueError for other
    than 16 bytes, or for the combination bits of an infinity or a NaN."""
    b = bytes(b)
    if len(b) != 16:
        raise ValueError("a decimal128 is 16 bytes")
    if b[15] & 0x78 == 0x78:
        raise ValueError("decimal128 infinity or NaN")
    exponent = (((b[15] & 0x7F) << 7) | (b[14] >> 1)) - DECIMAL128_BIAS
    coefficient = ((b[14] & 1) << 112) | int.from_bytes(b[:14], "little")
    if b[15] & 0x80:
        coefficient = -coefficient
    return Decimal(f"{coefficient}e{exponent}")  # scaleb would round to the context's 28 digits


def _lit(s: str) -> str:
    """Literal text in an Excel code: every character escaped."""
    return "".join("\\" + c for c in s)


def _date_code(pattern: str) -> str:
    """An ICU date pattern as an Excel code: the tokens of `_ICU`, quoted text and other characters as literals.
    Any other letter token, an unclosed quote or a code past numfmt's MAX_CODE gives ISO_DATE."""
    if len(pattern) > 2 * MAX_CODE:  # every two pattern characters give at least one code character
        return ISO_DATE
    out, i, n = [], 0, len(pattern)
    while i < n:
        ch = pattern[i]
        if ch == "'":
            if i + 1 < n and pattern[i + 1] == "'":
                out.append(_lit("'"))
                i += 2
                continue
            j, buf = i + 1, []
            while j < n:
                if pattern[j] == "'":
                    if j + 1 < n and pattern[j + 1] == "'":
                        buf.append("'")
                        j += 2
                        continue
                    break
                buf.append(pattern[j])
                j += 1
            if j >= n:
                return ISO_DATE
            out.append(_lit("".join(buf)))
            i = j + 1
        elif ch.isascii() and ch.isalpha():
            j = i
            while j < n and pattern[j] == ch:
                j += 1
            tok = _ICU.get(pattern[i:j])
            if tok is None:
                return ISO_DATE
            out.append(tok)
            i = j
        else:
            out.append(_lit(ch))
            i += 1
    code = "".join(out)
    return code if code and len(code) <= MAX_CODE else ISO_DATE


def format_code(fmt: dict) -> str | None:
    """The Excel code `numfmt.display` shows a value with, for a `TSK.FormatStructArchive` {1 type, 2 decimals,
    3 currency code, 5 thousands, 14 ICU date pattern} as `pbwire.fields`; None to show the raw value. Decimal (256)
    is `0` or `#,##0` with the decimals (253, auto, is General); currency (257) is the symbol of USD, EUR, GBP, JPY or
    KRW, else the code and a space, before the number; percent (258) adds `%` (auto decimals give PERCENT_AUTO, which
    `show` handles); a date (261) is its ICU pattern (`_date_code`), else ISO_DATE; bool (1) and checkbox (263) are
    TRUE or FALSE. Any other type gives None (decision 10)."""
    t = pbwire.one(fmt, 1)
    if t in (F_BOOL, F_CHECKBOX):
        return BOOL_CODE
    if t == F_DATE:
        pattern = _str(pbwire.one(fmt, 14))
        return _date_code(pattern) if pattern else ISO_DATE
    if t not in (F_DECIMAL, F_CURRENCY, F_PERCENT):
        return None
    dec = pbwire.one(fmt, 2, 0)
    dec = dec if isinstance(dec, int) else 0
    number = None  # auto decimals: General
    if dec != DECIMALS_AUTO and dec <= MAX_CODE:
        thousands = pbwire.one(fmt, 5, 0)
        number = ("#,##0" if isinstance(thousands, int) and thousands else "0") + ("." + "0" * dec if dec else "")
    if t == F_DECIMAL:
        return number or "General"
    if t == F_PERCENT:
        return number + "%" if number else PERCENT_AUTO
    code = (_str(pbwire.one(fmt, 3)) or "").strip()[:16]
    symbol = SYMBOLS.get(code, code + " " if code else "")
    return _lit(symbol) + (number or "General")


def show(value: float, fmt: dict | None) -> str:
    """A number (or a bool's double) through its format; the raw value (General) without one or for a format
    `format_code` does not map."""
    return _apply(value, format_code(fmt) if fmt is not None else None)


def _apply(value: float, code: str | None) -> str:
    if code is None:
        return display(value, "General")
    if code == PERCENT_AUTO:
        return display(value * 100, "General") + "%"
    return display(value, code)


@lru_cache(maxsize=1024)
def _layout(flags: int) -> tuple[dict, int]:
    """{name: offset after the 12-byte head} of the version 5 values `flags` carries, and their total width."""
    at, where = 0, {}
    for flag, width, name in _V5:
        if flags & flag:
            if name:
                where[name] = at
            at += width
    return where, at


def _v5(buf, start: int) -> dict | None:
    """The values of a version 5 cell, None when they run past the buffer. ValueError for a bad decimal128."""
    end = len(buf)
    if start + 12 > end:
        return None
    where, total = _layout(int.from_bytes(buf[start + 8:start + 12], "little") & _V5_MASK)
    base = start + 12
    if base + total > end:
        return None
    out = {}
    for name, at in where.items():
        p = base + at
        if name == "decimal":
            out[name] = decimal128(buf[p:p + 16])
        elif name in ("double", "seconds"):
            out[name] = struct.unpack_from("<d", buf, p)[0]
        else:
            out[name] = int.from_bytes(buf[p:p + 4], "little")
    return out


def _v4(buf, start: int, ctype: int) -> dict | None:
    """A version 4 cell as docling's `iwa_legacy_cell` reads it: one 4-byte identifier per bit of the u32 at 4, an
    IEEE double before the last for a numeric type, a text cell's string key as the last. A layout that does not fit
    the bytes, or a type it does not carry, gives None."""
    if start + 12 > len(buf):
        return None
    ids = bin(int.from_bytes(buf[start + 4:start + 8], "little")).count("1")
    if not ids:
        return None
    numeric = ctype in NUMERIC_V4
    length = 12 + 4 * ids + (8 if numeric else 0)
    if start + length > len(buf):
        return None
    last = start + length - 4
    if numeric:
        return {"double": struct.unpack_from("<d", buf, last - 8)[0]}
    if ctype != TEXT:
        return None
    return {"string": int.from_bytes(buf[last:last + 4], "little")}


def _present(offsets):
    """(column, start) of each cell a row's int16 offsets place (a negative offset is an empty column), found by
    a C-speed scan of the offsets' high bytes, so a long run of empty columns costs no Python steps."""
    raw = bytes(offsets)
    n = len(raw) // 2
    marks = raw[1:2 * n:2].translate(_SIGN)
    c = marks.find(1)
    while c >= 0:
        yield c, struct.unpack_from("<h", raw, 2 * c)[0]
        c = marks.find(1, c + 1)


class _Reader:
    """One table read into one Grid. The store's `cache` keeps what tables share by id (value lists, tile rows,
    header buckets, rich text inlines); `store.scan` counts the document's unpacked cells against SHEET_SCAN."""

    def __init__(self, store, ctx, budget, text, notes):
        self.store, self.ctx, self.budget, self.text, self.notes = store, ctx, budget, text, notes
        self.cache = store.cache

    # ---- shared parts, read once a document by id
    def _cached(self, key, fn):
        """fn() once a document for `key`. A part whose bytes are broken is remembered as broken: every table that
        uses it fails (`table`) without parsing it again."""
        if key not in self.cache:
            try:
                self.cache[key] = fn()
            except ValueError:
                self.cache[key] = _BROKEN
        got = self.cache[key]
        if got is _BROKEN:
            raise ValueError(f"broken table part {key!r}")
        return got

    def values(self, ds: dict, field: int, kind: str) -> dict:
        """key -> value of the TableDataList data-store field `field` names, segments followed (at most
        TABLE_SEGMENTS, each once; past it the rest unread, counted `cells` once). A segment or entry that cannot be
        read counts `record` once, and the list is then a `_Cut`, so its cells are not counted again. Missing: {}."""
        lid = ref(ds, field)
        if lid is None:
            return {}
        return self._cached((kind, lid), lambda: self._read_list(lid, kind))

    def _read_list(self, lid, kind) -> dict:
        main = self.store.get(lid, DATA_LIST)
        if main is None:
            return {}
        parts, seen, cut = [main], {lid}, False
        for s in refs(main, 4):
            if s in seen:
                continue
            if len(seen) > TABLE_SEGMENTS:
                self.ctx.skipped["cells"] += 1
                cut = True
                break
            seen.add(s)
            try:
                f = self.store.get(s, SEGMENT)
            except ValueError:
                self.ctx.skipped["record"] += 1
                cut = True  # the keys it held are counted here, not again at each cell
                continue
            if f:
                parts.append(f)
        decode = getattr(self, "_" + kind)
        found: dict = {}
        for f in parts:
            for e in f.get(3, []):
                if not isinstance(e, memoryview):
                    continue
                try:
                    ef = pbwire.fields(e)
                    key, value = pbwire.one(ef, 1), decode(ef)
                except ValueError:
                    self.ctx.skipped["record"] += 1
                    cut = True
                    continue
                if isinstance(key, int) and value is not None:
                    found[key] = value
        return _Cut(found) if cut else found

    @staticmethod
    def _string(ef):
        return _str(pbwire.one(ef, 3))

    def _rich(self, ef):
        """A rich text entry: 9 -> TST.RichTextPayloadArchive (6218) 1 -> the storage id; each payload read once a
        document, however many entries name it."""
        pid = ref(ef, 9)
        if pid is None:
            return None
        return self._cached(("rich_payload", pid), lambda: self._payload(pid))

    def _payload(self, pid):
        """The storage id a payload names; None for a missing one, or a broken one (counted `record` once)."""
        try:
            payload = self.store.get(pid, RICH_PAYLOAD)
        except ValueError:
            self.ctx.skipped["record"] += 1
            return None
        return ref(payload, 1) if payload is not None else None

    def _style(self, ef):
        """A style list entry: 4 -> TST.CellStyleArchive (6004), as the data id of the picture it fills its cells
        with (None without one); each style read once a document, however many lists and entries name it."""
        sid = ref(ef, 4)
        if sid is None:
            return None
        return self._cached(("fill", sid), lambda: self._fill(sid))

    def _fill(self, sid):
        """11 cell properties -> 1 fill -> 3 image fill -> 6 TSP.DataReference of a cell style; None for a missing
        style or one without an image fill, or a broken one (counted `record` once)."""
        try:
            f = self.store.get(sid, CELL_STYLE)
            for n in FILL_PATH:
                f = pbwire.msg(f or {}, n)
            return ref(f, 6) if f else None
        except ValueError:
            self.ctx.skipped["record"] += 1
            return None

    def pictures(self, filled: dict) -> list:
        """An Image for each data id a cell fill names (`filled`: data id -> whether only hidden cells name it), in the
        order the cells first name them, each read once a table through `Store.data` (charged against IMAGE_BYTES; a
        missing or unreadable member counts `image` there, an empty one here). One only hidden rows or columns name is
        `hidden="hidden"`, as its cells are: left out and counted by default, shown by --hidden."""
        out = []
        for d, hidden in filled.items():
            raw = self.store.data(d)
            if raw is None:
                continue
            if not raw:
                self.ctx.skipped["image"] += 1
                continue
            out.append(Image(raw, hidden="hidden" if hidden else ""))
        return out

    @staticmethod
    def _comment(ef):
        return ref(ef, 10)

    @staticmethod
    def _format(ef):
        return pbwire.msg(ef, 6) or None

    def rows(self, tile_id) -> list:
        """(tile_row_index, buffer, offsets, scale, over) of each row of a tile, by index; [] for a missing tile. A
        row's offsets are cut at SHEET_COLS columns, so a row costs at most that many offsets however often its tile is
        placed; `over` says a cell is present past the cut (found once, at C speed), and the table stops `columns`."""
        def read():
            f = self.store.get(tile_id, TILE)
            if f is None:
                self.ctx.skipped["record"] += 1
                return []
            out = []
            for v in f.get(5, []):
                if not isinstance(v, memoryview):
                    continue
                r = pbwire.fields(v)
                index = pbwire.one(r, 1)
                if not isinstance(index, int):
                    continue
                buf, offs = pbwire.one(r, 6), pbwire.one(r, 7)
                wide = pbwire.one(r, 8, 0)
                scale = 4 if isinstance(wide, int) and wide else 1
                if not isinstance(buf, memoryview) or not isinstance(offs, memoryview):
                    buf, offs, scale = pbwire.one(r, 3), pbwire.one(r, 4), 1
                if isinstance(buf, memoryview) and isinstance(offs, memoryview):
                    cut = limits.SHEET_COLS * 2
                    over = len(offs) > cut and bytes(offs[cut + 1::2]).translate(_SIGN).find(1) >= 0
                    out.append((index, buf, offs[:cut], scale, over))
            out.sort(key=lambda x: x[0])
            return out
        return self._cached(("tile", tile_id), read)

    def hidden(self, bucket_ids, limit: int) -> set:
        """The indexes below `limit` that a nonzero hidingState hides, from TST.HeaderStorageBucket (6006)
        {2 headers {1 index, 3 hidingState}} objects; a bucket named twice is joined once."""
        out = set()
        for b in dict.fromkeys(bucket_ids):
            out |= self._cached(("hidden", b, limit), lambda b=b: self._bucket(b, limit))
        return out

    def _bucket(self, b, limit) -> set:
        f = self.store.get(b, HEADERS)
        found = set()
        for h in (f or {}).get(2, []):
            if not isinstance(h, memoryview):
                continue
            e = pbwire.fields(h)
            index, state = pbwire.one(e, 1), pbwire.one(e, 3, 0)
            if isinstance(index, int) and index < limit and isinstance(state, int) and state:
                found.add(index)
        return found

    def rich_inlines(self, sid) -> list:
        """A rich text storage's blocks as one cell's inlines (paragraphs joined by Break, a hidden block kept as
        Hidden); a block without inlines (a drawable) is counted `object`. Read once a document; a storage that cannot
        be read leaves its cells empty, counted `record` once."""
        def read():
            out = []
            try:
                blocks = self.text.blocks(sid, repeat=True)  # shared with the text reader's cache: only read here
            except ValueError:
                self.ctx.skipped["record"] += 1
                return []
            for b in blocks:
                inl = getattr(b, "inlines", None)
                if inl is None:
                    self.ctx.skipped["object"] += 1
                    continue
                if out:
                    out.append(Break())
                out.extend([Hidden(list(inl), b.hidden)] if b.hidden else inl)
            return out
        return self._cached(("rich_inlines", sid), read)

    # ---- the table
    def read(self, model_id) -> list:
        model = self.store.get(model_id, MODEL)
        name = (_str(pbwire.one(model, 8)) or "").strip()
        ds = pbwire.msg(model, 4)
        tiles = pbwire.msg(ds, 3)
        size = pbwire.one(tiles, 2, TILE_SIZE)
        if not isinstance(size, int) or not 1 <= size <= TILE_SIZE_MAX:
            raise ValueError(f"tile size {size!r}")
        by_tid: dict = {}  # a tileid given twice keeps its last tile, as a repeated protobuf key does
        for v in tiles.get(1, []):
            if isinstance(v, memoryview):
                e = pbwire.fields(v)
                tid, target = pbwire.one(e, 1), ref(e, 2)
                if isinstance(tid, int) and target is not None:
                    by_tid[tid] = target
        entries = sorted(by_tid.items())

        grid = sheet_grid.Grid(name or "table", self.budget, self.ctx)
        for r in self.hidden(refs(pbwire.msg(ds, 1), 2), limits.SHEET_ROWS):
            grid.hide_row(r)
        col_bucket = ref(ds, 2)
        for c in self.hidden([col_bucket] if col_bucket is not None else [], limits.SHEET_COLS):
            grid.hide_cols(c, c)
        self._merges(ds, grid)
        strings = self.values(ds, 4, "string")
        rich = self.values(ds, 17, "rich")
        comments = self.values(ds, 19, "comment")
        formats = self.values(ds, 22, "format") if ref(ds, 22) is not None else self.values(ds, 11, "format")
        try:
            fills = self.values(ds, 5, "style")
        except ValueError:  # a broken style list costs only the pictures, counted `record` once a document
            fills = {}
            if ("style_broken", ref(ds, 5)) not in self.cache:
                self.cache[("style_broken", ref(ds, 5))] = True
                self.ctx.skipped["record"] += 1
        marks: dict = {}
        filled: dict = {}  # data id -> whether only hidden cells name it, in the order the cells first name it
        self._cells(grid, entries, size, (strings, rich, comments, formats, fills), marks, filled)
        self._place(grid, marks)
        out = grid.blocks()
        key = table_key(model)
        if self.store.tables is not None and key is not None:
            tables = self.store.tables
            tables[key] = None if key in tables else (model_id, name, self.store.sheet, grid.written())
        images = self.pictures(filled)
        if not out:
            return [Table([], caption=name), *images] if images else []
        if isinstance(out[0], Table):
            out[0].caption = f"{name} {out[0].caption}".strip()
            return [out[0], *images]
        return [Table([[Cell(out[:1])]], caption=name), *images]  # one cell: Grid gives a paragraph

    def _merges(self, ds, grid):
        """13 -> TST.MergeRegionMapArchive (6144) {1 CellRange {1 origin {1 packed}, 2 size {1 packed}}}, each packed
        value column << 16 | row (numbers-parser `calculate_merges_using_region_map`)."""
        mid = ref(ds, 13)
        f = self.store.get(mid, MERGES) if mid is not None else None
        for v in (f or {}).get(1, []):
            if not isinstance(v, memoryview):
                continue
            cr = pbwire.fields(v)
            origin, extent = _packed(pbwire.msg(cr, 1)), _packed(pbwire.msg(cr, 2))
            if origin is None or extent is None:
                continue
            row, col, rows, cols = origin & 0xFFFF, origin >> 16, extent & 0xFFFF, extent >> 16
            if rows and cols:
                grid.merge(row, row + rows - 1, col, col + cols - 1)

    def _cells(self, grid, entries, size, lists, marks, filled):
        """Each cell's value into the grid; its comment storage into `marks` and the data id of the picture its style
        fills it with into `filled` (an ordered dict: data id -> True while only cells in hidden rows or columns name
        it)."""
        store, cap = self.store, limits.SHEET_SCAN
        fills = lists[-1]
        codes: dict = {}
        walked: set = set()  # a tile placed under two tileids is read at the first only, counted `record` once
        repeated = False
        for tid, tile_id in entries:
            if tile_id in walked:
                if not repeated:
                    repeated = True
                    self.ctx.skipped["record"] += 1
                continue
            walked.add(tile_id)
            for index, buf, offs, scale, over in self.rows(tile_id):
                row = tid * size + index
                if row >= limits.SHEET_ROWS:
                    grid.stop("rows", limits.SHEET_ROWS)
                    return
                for col, start in _present(offs):
                    if store.scan >= cap:  # this cell cannot be unpacked inside the cap
                        grid.stop("unpacked cells", cap)
                        return
                    store.scan += 1
                    value, comment, style = self._cell(buf, start * scale, *lists[:4], codes)
                    if comment is not None:
                        marks.setdefault((row, col), []).append(comment)
                    if style is not None and fills:
                        data = fills.get(style)
                        if data is not None and filled.get(data, True):
                            filled[data] = row in grid.rows_h or col in grid.cols_h
                    if value and not grid.put(row, col, value):
                        return  # the grid is cut
                if over:  # a cell past SHEET_COLS, as Grid.put would stop on it
                    grid.stop("columns", limits.SHEET_COLS)
                    return

    def _cell(self, buf, start, strings, rich, comments, formats, codes):
        """(the displayed value or None, the comment storage id or None, the style key or None) of the cell at
        `start`; only a version 5 cell carries a style key (docling `iwa_current_cell`)."""
        if start >= len(buf):
            self.ctx.skipped["record"] += 1
            return None, None, None
        version, ctype = buf[start], buf[start + 1] if start + 1 < len(buf) else -1
        try:
            if version == 5:
                v = _v5(buf, start)
            elif version == 4:
                v = _v4(buf, start, ctype)
                if v is None:  # docling's checks: a layout that does not fit gives nothing
                    return None, None, None
            else:
                v = None
        except ValueError:
            v = None
        if v is None:
            self.ctx.skipped["record"] += 1
            return None, None, None
        comment = comments.get(v["comment"]) if "comment" in v else None
        value = self._value(v, ctype, strings, rich, formats, codes)
        lost = value is _LOST or ("comment" in v and comment is None and not isinstance(comments, _Cut))
        if value is _LOST:
            value = None
        if lost and version == 5:  # a key absent from its list, counted once a cell (v4 stays silent, as docling)
            self.ctx.skipped["record"] += 1
        return value, comment, v.get("style")

    @staticmethod
    def _code(key, formats, codes):
        """(format type, Excel code) of a format key, computed once a table; (None, None) without one."""
        if key is None:
            return None, None
        if key not in codes:
            f = formats.get(key)
            codes[key] = (pbwire.one(f, 1), format_code(f)) if f is not None else (None, None)
        return codes[key]

    def _value(self, v, ctype, strings, rich, formats, codes):
        """The displayed value of an unpacked cell, None, or _LOST when its string or rich key is not in its list."""
        if ctype in (NUMBER, CURRENCY):
            number = v.get("decimal", v.get("double"))
            if number is None:
                return None
            return _apply(_float(number), self._code(v.get("currency_format", v.get("number_format")), formats,
                                                     codes)[1])
        if ctype == TEXT:
            if "string" not in v:
                return None
            got = strings.get(v["string"])
            return _LOST if got is None and not isinstance(strings, _Cut) else got
        if ctype == RICH:
            if "rich" not in v:
                return None
            sid = rich.get(v["rich"])
            if sid is None:
                return None if isinstance(rich, _Cut) else _LOST
            return list(self.rich_inlines(sid)) or None
        if ctype == DATE:
            s = v.get("seconds", v.get("double"))
            if s is None:
                return None
            kind, c = self._code(v.get("date_format"), formats, codes)
            c = c if kind == F_DATE else ISO_DATE
            if c == ISO_DATE and s % 86400:
                c = ISO_TIME
            return display(EPOCH_SERIAL + s / 86400, c)
        if ctype == BOOL:
            return "TRUE" if (v.get("double") or 0) > 0 else "FALSE"
        if ctype == DURATION:
            s = v.get("double")
            if s is None:
                return None
            return ("-" if s < 0 else "") + display(abs(s) / 86400, DURATION_CODE)
        if ctype == ERROR:
            return ERROR_TEXT
        return None  # empty (0) or a type not displayed

    def _place(self, grid, marks):
        """Each cell comment as a footnote mark after its cell's value (`Grid.append`, which works on a cut grid), or
        alone in an empty cell (`Grid.put`); a mark on a merged-away cell goes to the merge's origin
        (`Grid.covers`). The note comes from the text reader's `comment_thread`, made only once its mark is sure to
        be placed; a mark that cannot be (the grid cut or its cells gone) counts `note`."""
        if not marks:
            return
        moved = grid.covers(list(marks))
        placed: set = set()
        for pos in sorted(marks):
            t = moved.get(pos, pos)
            for cid in marks[pos]:
                if (t, cid) in placed:
                    continue
                placed.add((t, cid))
                has = grid.get(*t) is not None
                if not has and (grid.cut or self.budget.cells <= 0 or t[0] >= limits.SHEET_ROWS
                                or t[1] >= limits.SHEET_COLS):
                    self.ctx.skipped["note"] += 1
                    continue
                nid = self.text.comment_thread(cid)
                if nid is None or nid not in self.notes:
                    continue
                if has:
                    grid.append(t[0], t[1], [NoteRef(nid)])
                else:
                    grid.put(t[0], t[1], [NoteRef(nid)])


def _packed(f: dict) -> int | None:
    """A CellID or TableSize packedData (field 1, fixed32; a varint is taken too)."""
    v = pbwire.one(f, 1)
    if isinstance(v, bytes) and len(v) == 4:
        return int.from_bytes(v, "little")
    return v if isinstance(v, int) and v < 2**32 else None


def _float(x) -> float:
    try:
        return float(x)
    except (OverflowError, ValueError):
        return float("nan")


def table_blocks(store, table_id: int, ctx, budget: sheet_grid.Budget, text, notes: dict) -> list:
    """The table drawable `table_id` (6000, or a Pages 6007) as one Table, captioned with its name, through
    `Grid.blocks()`, then the pictures its cells are filled with; [] for a table with neither. Its model is entered through `Store.follow`, so one placed twice
    is read once. A table that fails (not a table, no model, a tile size outside 1-65,536, broken bytes) is skipped
    and counts `table`. `text` is the document's `iwork_text.TextReader`, `notes` its Doc.notes."""
    out = []
    with ctx.guard("table"):
        item = store.objects.get(table_id)
        info = store.get(table_id, (TABLE_INFO, PAGES_TABLE_INFO))
        if info is None:
            raise ValueError("not a table")
        if item[0] == PAGES_TABLE_INFO:
            info = pbwire.msg(info, 1)
        model_id = ref(info, 2)
        if model_id is None or store.objects.get(model_id, (None,))[0] != MODEL:
            raise ValueError("no table model")
        reader = _Reader(store, ctx, budget, text, notes)
        for got in store.follow([model_id], lambda i, d: reader.read(i), store.depth):
            out.extend(got)
    return out


# ---- charts (TSCH), from docling `charts.py`
CHART_DRAWABLE, CHART_NON_STYLE = 5021, 5023  # TSCH.ChartDrawableArchive, TSCH.ChartNonStyleArchive
CHART_EXTENSION = 10000  # the drawable's ChartArchive, and the non-style archive's property map
SERIES_BY_ROW = 1        # TSCH.SeriesDirection: each grid row a series (else each column)
MAX_CHART_TITLE = 200    # characters of a chart title in its caption
CHART_KINDS = {k: kind(*v) for k, v in {
    1: ("bar",), 2: ("bar", True), 3: ("line",), 4: ("area",), 5: ("pie",), 6: ("bar", False, "stacked"),
    7: ("bar", True, "stacked"), 8: ("area", False, "stacked"), 9: ("scatter",), 10: ("mixed",), 11: ("mixed",),
    12: ("bar", False, "", True), 13: ("bar", True, "", True), 14: ("line", False, "", True),
    15: ("area", False, "", True), 16: ("pie", False, "", True), 17: ("bar", False, "stacked", True),
    18: ("bar", True, "stacked", True), 19: ("area", False, "stacked", True), 20: ("bar",), 21: ("bar", True),
    22: ("bubble",), 23: ("scatter",), 24: ("bubble",), 25: ("doughnut",), 26: ("doughnut", False, "", True),
    27: ("radar",)}.items()}


def _chart_value(v) -> str:
    """A TSCH.GridValue's numeric_value (field 1, a double) as text; "" when it has none or it is not finite."""
    if not isinstance(v, memoryview):
        return ""
    x = pbwire.one(pbwire.fields(v), 1)
    if not isinstance(x, bytes) or len(x) != 8:
        return ""
    x = pbwire.f64(x)
    if not math.isfinite(x):
        return ""
    return display(x, "General")


def _name(raw: list, i: int) -> str:
    return (_str(raw[i]) or "").strip() if i < len(raw) else ""


def _chart_title(store, nid, ctx) -> str:
    """The title a TSCH.ChartNonStyleArchive (5023) shows: its property map (10000) field 23 when field 21 (show
    title) is 1, else "". Read once a document by id; one that cannot be read counts `record` once."""
    key = ("chart_title", nid)
    if key not in store.cache:
        title = ""
        try:
            f = store.get(nid, CHART_NON_STYLE)
            if f is not None:
                props = pbwire.msg(f, CHART_EXTENSION)
                if pbwire.one(props, 21) == 1:
                    title = " ".join((_str(pbwire.one(props, 23)) or "").split())[:MAX_CHART_TITLE]
        except ValueError:
            ctx.skipped["record"] += 1
        store.cache[key] = title
    return store.cache[key]


class _Tally:
    """What one chart would count (`skipped`), added to the document's counts only once the chart is placed, so a
    chart CHART_TOTAL leaves out counts `chart` alone."""

    def __init__(self):
        self.skipped = collections.Counter()
        self.cite = None  # (kind, title, mediator formulas, series, points) of a Numbers chart


def _chart(store, chart_id, ctx, tally) -> Table:
    d = store.get(chart_id, CHART_DRAWABLE)
    if d is None or CHART_EXTENSION not in d:
        raise ValueError("no ChartArchive")
    c = pbwire.msg(d, CHART_EXTENSION)
    kind = pbwire.one(c, 1)
    kind = CHART_KINDS.get(kind, "other") if isinstance(kind, int) else "other"
    by_row = pbwire.one(c, 5) == SERIES_BY_ROW
    grid = pbwire.msg(c, 7)
    row_names, col_names = grid.get(1, []), grid.get(2, [])
    # whole rows are read until more than CHART_CELLS values are (an empty row counts one), as hwp_chart reads its
    # grid (rows_cut); one row is read to CHART_CELLS values (values_cut). A row that is not a message is passed over.
    rows, width, read, rows_cut, values_cut, bad = [], 0, 0, False, False, False
    for row in grid.get(3, []):
        if read > limits.CHART_CELLS:
            rows_cut = True
            break
        if not isinstance(row, memoryview):
            bad = True
            continue
        values = pbwire.fields(row).get(1, [])
        if len(values) > limits.CHART_CELLS:
            values, values_cut = values[:limits.CHART_CELLS], True
        rows.append([_chart_value(v) for v in values])
        width = max(width, len(rows[-1]))
        read += max(len(rows[-1]), 1)
    nid = ref(c, 10)
    title = _chart_title(store, nid, ctx) if nid is not None else ""
    # series are built only as far as series_table places them (GRID_COLS - 1 of them, points near CHART_CELLS)
    if by_row:
        n_series, names = len(rows), row_names
        cats = [_name(col_names, i) for i in range(width)]

        def column(s):
            return rows[s] + [""] * (width - len(rows[s]))
    else:
        n_series, names = width, col_names
        cats = [_name(row_names, r) for r in range(len(rows))]

        def column(s):
            return [row[s] if s < len(row) else "" for row in rows]
    series, points = [], len(cats)
    for s in range(min(n_series, limits.GRID_COLS)):
        if points > limits.CHART_CELLS:
            break
        values = column(s)
        series.append((_name(names, s) or f"Series {s + 1}", values))
        points += len(values)
    if not series:
        raise ValueError("a chart with no values")
    if bad:  # the chart is shown without those rows: counted once (a chart with no values counted only that)
        tally.skipped["chart"] += 1
    # by row a cut row list drops series and a cut row drops points; by column the other way round
    series_cut = len(series) < n_series or (rows_cut if by_row else values_cut)
    mid = ref(c, 8)
    if store.tables is not None and mid is not None and not (rows_cut or values_cut or bad):
        spec = _mediated(store, mid)
        if spec is not None:
            tally.cite = (kind, title, spec, n_series, len(cats))
    return series_table(caption(kind, title), cats, series, series_cut, values_cut if by_row else rows_cut, tally)


def chart_block(store, chart_id: int, ctx) -> Table | None:
    """A chart drawable (TSCH.ChartDrawableArchive, 5021) as one Table through `charts.series_table`: extension
    10000 is the ChartArchive {1 type, 5 series direction, 7 grid {1 row names, 2 column names, 3 rows {1 values
    {1 numeric}}}, 10 -> 5023 title}, captioned `Chart: <type> — <title>` (the type as docling's table names it).
    By column, the default, each column is a series over the row names; by row, each row over the column names. A
    grid read only in part, or cut to CHART_CELLS, counts `chart_cut` once (in series_table), its caption naming
    the points or series cut. A chart that cannot be read or holds no values counts `chart`, as does one with a grid
    row that is not a message (once, the rest shown) and one that would take the document past CHART_TOTAL table
    cells (each placement charged, as in the other formats). One chart counts once: a chart left out by CHART_TOTAL
    counts `chart` only, not also its bad row or its cut (`_Tally`). A Numbers chart whose grid was read whole and
    whose mediator (8) holds its formulas is kept in `store.cited` for `settle`."""
    table, tally = None, _Tally()
    with ctx.guard("chart"):
        table = _chart(store, chart_id, ctx, tally)
    if table is None:
        return None
    store.chart_cells += sum(len(r) for r in table.rows)
    if store.chart_cells > limits.CHART_TOTAL:
        ctx.skipped["chart"] += 1
        return None
    ctx.skipped.update(tally.skipped)
    if tally.cite is not None:
        store.cited.append((table, store.sheet, *tally.cite))
    return table


# ---- the cells a Numbers chart is drawn from, from numbers-parser `model.py` (`node_to_ref`) and its protos
MEDIATOR = 12006  # TN.ChartMediatorArchive
SERIES_BY_COLUMN = 2
FUNCTION_NODE, CHART_FUNCTION, COLON_NODE, CELL_REFERENCE_NODE = 16, 175, 29, 36


def table_key(model: dict) -> str | None:
    """A table model's table id (field 1, a UUID string) as the 32 hex digits a reference to the table names it by;
    None when it is not a UUID."""
    s = _str(pbwire.one(model, 1)) or ""
    try:
        b = bytes.fromhex(s.replace("-", ""))
    except ValueError:
        return None
    return b.hex()


def _uuid(m: dict) -> str | None:
    """A TSP.CFUUIDArchive as table_key gives it: 1 its 16 bytes, else 2-5 four words, each 4 of them little
    endian."""
    raw = pbwire.one(m, 1)
    if isinstance(raw, memoryview) and len(raw) == 16:
        return bytes(raw).hex()
    words = [pbwire.one(m, k) for k in (2, 3, 4, 5)]
    if all(isinstance(w, int) and 0 <= w < 2**32 for w in words):
        return b"".join(w.to_bytes(4, "little") for w in words).hex()
    return None


def _cell_ref(n: dict, host: tuple):
    """A CELL_REFERENCE_NODE to another table as (table key, row, column), a coordinate None when the node has
    none: 27 row and 26 column {1 sint32, 2 absolute}, a relative one counted from the formula's host cell, 28 the
    table {1 CFUUIDArchive}. False for any other node."""
    if pbwire.one(n, 1) != CELL_REFERENCE_NODE:
        return False
    key = _uuid(pbwire.msg(pbwire.msg(n, 28), 1))
    if key is None:
        return False
    out = [key]
    for field, base in zip((27, 26), host):
        if field not in n:
            out.append(None)
            continue
        a = pbwire.msg(n, field)
        k = pbwire.one(a, 1, 0)
        if not isinstance(k, int):
            return False
        k = (k >> 1) ^ -(k & 1)
        out.append(k if pbwire.one(a, 2) else base + k)
    return tuple(out) if all(v is None or v >= 0 for v in out[1:]) else False


def _target(v):
    """A chart formula (TSCE.FormulaArchive {1 nodes {1 node}, 2 host column, 3 host row}) as the cells it names,
    (table key, r1, c1, r2, c2), its rows None for a whole column: one reference, or two and a COLON_NODE, then the
    one-argument function a chart's formulas end with. False for any other formula."""
    if not isinstance(v, memoryview):
        return False
    fa = pbwire.fields(v)
    nodes = pbwire.msg(fa, 1).get(1, [])
    if not all(isinstance(x, memoryview) for x in nodes):
        return False
    nodes = [pbwire.fields(x) for x in nodes]
    host = (pbwire.one(fa, 3, 0), pbwire.one(fa, 2, 0))
    if not nodes or [pbwire.one(nodes[-1], k) for k in (1, 2, 3)] != [FUNCTION_NODE, CHART_FUNCTION, 1]:
        return False
    body = nodes[:-1]
    if len(body) == 3 and pbwire.one(body[2], 1) == COLON_NODE:
        body = body[:2]
    if len(body) not in (1, 2) or not all(isinstance(x, int) for x in host):
        return False
    ends = [_cell_ref(n, host) for n in body]
    if False in ends or len({e[0] for e in ends}) > 1:
        return False
    rows, cols = [e[1] for e in ends], [e[2] for e in ends]
    if None in cols or (None in rows and any(r is not None for r in rows)):
        return False
    if rows[0] is None:
        return ends[0][0], None, min(cols), None, max(cols)
    return ends[0][0], min(rows), min(cols), max(rows), max(cols)


def _mediated(store, mid):
    """The formulas of a TN.ChartMediatorArchive (12006) {3 storage {1 data, 3 row labels, 4 column labels, 5
    direction}}: (direction, data, row labels, column labels), each formula a `_target`; None without them or when
    they cannot be read (the chart is still shown, its grid read)."""
    try:
        f = store.get(mid, MEDIATOR)
        st = pbwire.msg(f, 3) if f is not None else {}
        return pbwire.one(st, 5), *([_target(x) for x in st.get(k, [])] for k in (1, 3, 4))
    except ValueError:
        return None


def _one_cell(t) -> bool:
    return bool(t) and t[1] is not None and t[1] == t[3] and t[2] == t[4]


def _line(ts):
    """Single cells of one table in one row or column, in order, as one range; False otherwise."""
    if not all(_one_cell(t) for t in ts) or len({t[0] for t in ts}) > 1:
        return False
    key, r, c = ts[0][:3]
    if all(t[1:3] == (r, c + i) for i, t in enumerate(ts)):
        return key, r, c, r, c + len(ts) - 1
    if all(t[1:3] == (r + i, c) for i, t in enumerate(ts)):
        return key, r, c, r + len(ts) - 1, c
    return False


def _body(store, v):
    """A whole column as the table's body rows: after its header rows (model 9), before its footer rows (11), of
    its rows (6)."""
    if not v or v[1] is not None:
        return v
    got = store.tables.get(v[0])
    model = store.get(got[0], MODEL) if got is not None else None
    if model is None:
        return False
    rows, head, foot = (pbwire.one(model, k, 0) for k in (6, 9, 11))
    if not all(isinstance(x, int) for x in (rows, head, foot)):
        return False
    return v[0], head, v[2], rows - foot - 1, v[4]


def _series(store, spec, n_series, n_points):
    """The chart's series as charts.data_block takes them, (name, categories, values) each, from its formulas: a
    data formula a series, in the chart's order; when the storage direction (5) has each series a table row, the
    row labels name the series and the column labels are the categories, when a table column the other way round.
    None when they do not give the chart's series and points."""
    direction, data, row_f, col_f = spec
    if direction not in (SERIES_BY_ROW, SERIES_BY_COLUMN) or len(data) != n_series:
        return None
    names, cats = (row_f, col_f) if direction == SERIES_BY_ROW else (col_f, row_f)
    cat = _line(cats[:n_points]) if cats else None
    out = []
    for s, v in enumerate(data):
        v = _body(store, v)
        if not v or max(v[3] - v[1], v[4] - v[2]) + 1 != n_points:
            return None
        out.append((names[s] if s < len(names) else None, cat, v))
    return out


def settle(store) -> None:
    """Once every sheet of a Numbers document is read: each chart drawn from the cells of one table it read names
    them in its caption (`. Data: Table 1::A1:C9`, the sheet before the table when another sheet has a table of
    that name and the chart is not on the table's), through charts.data_block, and keeps its caption alone when
    that table showed them whole (sheet_grid.settle). A chart cut to CHART_CELLS names them and keeps its table."""
    if not store.cited:
        return
    tables = store.tables
    names = collections.Counter(got[1] for got in tables.values() if got is not None)
    written, placed = {}, []
    for t, sheet, kinds, title, spec, n_series, n_points in store.cited:
        series = _series(store, spec, n_series, n_points)
        block = charts.data_block(series) if series else None
        got = tables.get(block[0]) if block is not None else None
        if got is None or not got[1]:
            continue
        _, name, at, wrote = got
        if names[name] == 1 or at == sheet:
            where = f"{name}::"
        elif at:
            where = f"{at}::{name}::"
        else:
            continue
        head = caption(kinds, title)
        notes = t.caption[len(head):]
        t.caption = caption(kinds, title, data=charts.data_range(block, where)) + notes
        if not notes:
            t.source = charts.source(block)
            written[block[0]] = wrote
            placed.append(t)
    sheet_grid.settle(placed, written)

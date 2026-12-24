"""Embedded objects: one dispatcher that sniffs an object's bytes and hands them to the parser the reader already has.

A caller holds an object either as bytes (`read`) or as a storage of streams (`storage`: any object with
`exists(name)`, `size(name)` and `read(name)` by stream name, as containers.cfb.Compound has; a KeyError or CfbError
from them is a stream that cannot be read). What comes back is what the object shows:

  * ("equation", TeX, lost): an `Equation Native` stream through mtef.native_tex (`lost` as mtef names it), or an
    OpenDocument formula package (its StarMath annotation, else its text);
  * ("table", [Table, ...], frozenset()): a `Workbook` or `Book` stream through xls_embedded.blocks (the active sheet, a
    chart, an MS Graph datasheet); an OOXML workbook's active sheet (an .xlsb's too); an OpenDocument chart package (one
    Table under its chart caption) or spreadsheet package (its first sheet). Only tables are kept, a lone cell or line
    as a 1x1 Table, so a caller counts and places them one way; a sheet's are captioned as its own (`sheet_tables`);
  * ("chart", [], frozenset()): a workbook or MS Graph object that gave no table. Its reads leave no count and no
    warning behind: the caller counts the chart where it shows the preview;
  * ("document", [Quote], frozenset()): a Word document (an OOXML package, or a compound file's WordDocument stream),
    a presentation (an OOXML package, or a PowerPoint Document stream) or an OpenDocument text or presentation
    package, read whole (`document`) and quoted. The caller places it where it would place tables; nothing of it is
    charged to CHART_TOTAL;
  * ("bad", "", frozenset()): an equation that cannot be read or does not convert;
    A PDF or RTF file kept in CONTENTS, and a file a packager's Ole10Native holds, are read so too when the reader takes
    their kind;
  * None: anything else (bytes that are no container, another kind of file, an object whose parser failed). The caller keeps the object's preview picture and counts it
    under object.

A document has one `Objects` (`of(ctx)`), whatever reads through it: EMBED_OBJECTS at most, the sheets of every
workbook over its one sheet_grid.Budget, the tables of all of them charged, copies counted, against CHART_TOTAL. An
OOXML package keeps its objects as parts a relationship names (`Parts`), each read once; a part it holds and does
not read is UNREAD, which a caller counts under object as it does a "bad" one, while a relationship that names no
part inside the package is None, a link. An RTF `\\objdata` holds an OLE1 object whose native data is the file
(`ole1_native`). The picture an object keeps for display is `presentation`.

An object inside an object is read under the same `Objects`, EMBED_DEPTH levels at most: a compound file's `Package`
(Office), `package_stream` or `EmbeddedOdf` (LibreOffice) stream, which holds the object's own file, and the
objects of an embedded workbook's sheet. An embedded workbook shows one sheet (an OOXML one its active sheet, an
OpenDocument one its first) and only that sheet is read; what the read counted goes to the document's counts with
the table. A stream or package over EMBED_BYTES is not read. The work objects cause is the document's too: what
their packages inflate to (EMBED_TOTAL), the XML elements built into trees while one is read (EMBED_NODES), the
BIFF records walked (BIN_RECORDS, the document's own streams with them) and the xls bytes decrypted
(EMBED_DECRYPT); an object that would pass one of them is not read. Whatever an object makes the reader do, the
objects of one document are read for EMBED_SECONDS at most: one reached after that is not read (None), as past
EMBED_OBJECTS. A document an object holds is read in its own Context (`_Reading`), late once the host's read is or
once the objects' EMBED_SECONDS are spent: it then keeps what it read, counted under object_cut. The VBA project of
an embedded document or workbook (its package's vbaProject.bin, a Word file's `Macros/`, an Excel file's
`_VBA_PROJECT_CUR/`, a presentation's own) is read over the document's VBA budget and its modules go to the
document's, each kind marked "in an embedded <what>" (`_macros`). A ReadError that
only says this object cannot be read
(damaged, too large, unsupported, encrypted) gives None, and so does any error that is no ReadError; any other
ReadError ends the document, as it does everywhere.
"""
import contextlib
import copy
import struct
import tempfile
import time
from pathlib import Path

from . import images, limits, officeart
from .containers import vba
from .containers.cfb import CfbError, Compound, is_cfb
from .containers.zipx import Package, charged
from .limits import ReadError
from .model import Cell, Context, Doc, Equation, NoteRef, Para, Quote, Section, Table, Text

NATIVE = "Equation Native"
_PACKAGES = ("Package", "package_stream", "EmbeddedOdf")
_COMP_OBJ = "\x01CompObj"
_CONTENTS, _PACKAGED = "CONTENTS", "\x01Ole10Native"
_PRESENTATION, _CF_DIB = "\x02OlePres000", 8
_COMP_OBJ_MAX = 4096  # bytes of a CompObj stream read to find MS Graph's ProgID
_SKIP = ("damaged", "too_large", "unsupported", "encrypted")
_NONE = frozenset()
CHART = ("chart", [], _NONE)
BAD = ("bad", "", _NONE)
UNREAD = ("unread", "", _NONE)


clock = time.perf_counter


def of(ctx):
    """The one `Objects` of the document `ctx` reads."""
    if ctx.embedded is None:
        ctx.embedded = Objects(ctx)
    return ctx.embedded


class Objects:
    """The embedded objects of one document."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.sheets = None  # the document's one sheet_grid.Budget, made when first asked for
        self.cells = 0      # table cells placed from charts and objects, copies counted (CHART_TOTAL)
        self.count = 0      # objects read
        self.depth = 0      # objects open around the one being read
        self.inflated = 0   # bytes the members read from embedded packages inflate to
        self.records = 0    # records walked in BIFF streams, the document's own and its objects'
        self.nodes = 0      # XML elements built into trees while objects were read
        self.decrypted = 0  # bytes of xls streams decrypted
        self.spent = 0.0    # seconds the objects read so far took
        self.since = None   # when the outermost object being read began

    def budget(self):
        """The document's one sheet_grid.Budget."""
        if self.sheets is None:
            from .formats import sheet_grid
            self.sheets = sheet_grid.Budget()
        return self.sheets

    def late(self) -> bool:
        """Whether reading the document's objects has taken EMBED_SECONDS: the ones left are not read."""
        spent = self.spent if self.since is None else self.spent + clock() - self.since
        return spent >= limits.EMBED_SECONDS

    def over(self) -> bool:
        """Whether an object is being read and the objects' time is up: its own loops stop there, as late() keeps
        the next object from being opened."""
        return self.since is not None and self.late()

    @contextlib.contextmanager
    def timed(self):
        """Counts the time one object takes; an object read inside another is in the outer one's time."""
        if self.since is not None:
            yield
            return
        self.since = clock()
        try:
            yield
        finally:
            self.spent += clock() - self.since
            self.since = None

    def inner(self):
        """A Context for the file an object holds: its own counts and warnings, this document's objects and the
        time its read may run to."""
        own = Context()
        own.embedded = self
        own.stop, own.clock = self.ctx.stop, self.ctx.clock
        own.vba_modules, own.vba_bytes = self.ctx.vba_modules, self.ctx.vba_bytes
        own.script_files, own.script_bytes = self.ctx.script_files, self.ctx.script_bytes
        return own

    def load(self, data: bytes, ctx=None):
        """What `read` gives for `data`, counted and warned in `ctx` (the document's when None); None past
        EMBED_OBJECTS or EMBED_BYTES, or when it is not read."""
        if self.count >= limits.EMBED_OBJECTS or len(data) > limits.EMBED_BYTES:
            return None
        self.count += 1
        return read(data, ctx or self.ctx, self.budget())

    def charge(self, cells: int) -> bool:
        """Charge `cells` table cells placed from a chart or an object's workbook, copies counted; False once the
        document's placed cells pass CHART_TOTAL (the caller then places none of them and counts a chart)."""
        self.cells += cells
        return self.cells <= limits.CHART_TOTAL

    def place(self, got) -> list | None:
        """Copies of a "table" object's tables for one placement, or None when they would pass CHART_TOTAL (the
        caller counts a chart, as for a workbook that gave no table); a "document" object's quote, never charged."""
        if got[0] == "document":
            return [copy.copy(b) for b in got[1]]
        if not self.charge(sum(len(row) for t in got[1] for row in t.rows)):
            return None
        return [copy.copy(t) for t in got[1]]


class _Reading(Context):
    """The Context a document an object holds is read in: the host's (`host`) objects and stop, late once the host's
    read is (counted time) or once the objects' EMBED_SECONDS are spent (counted object_cut)."""

    def __init__(self, host):
        super().__init__()
        self.host, self.embedded = host, of(host)
        self.stop, self.clock = host.stop, host.clock
        self.vba_modules, self.vba_bytes = host.vba_modules, host.vba_bytes
        self.script_files, self.script_bytes = host.script_files, host.script_bytes

    def late(self) -> bool:
        if not (self.skipped["time"] or self.skipped["object_cut"]):
            if self.host.late():
                self.skipped["time"] = 1
            elif self.embedded.late():
                self.skipped["object_cut"] = 1
        return bool(self.skipped["time"] or self.skipped["object_cut"])


class Parts:
    """The embedded objects of one OOXML package `pkg`, read through the document's `Objects`."""

    def __init__(self, pkg, ctx):
        self.pkg, self.ctx = pkg, ctx
        self.objects = of(ctx)
        self._read = {}     # part name -> what `rel` gave

    def place(self, got) -> list | None:
        return self.objects.place(got)

    def get(self, part: str, rid):
        """The object relationship `rid` of `part` names; None when it names none inside the package."""
        from .formats import ooxml_base
        return self.rel(ooxml_base.rels(self.pkg, part, self.ctx).get(rid) if rid else None)

    def rel(self, rel):
        """The object at relationship `rel`'s target, read once; None when it is external or missing, UNREAD when
        the part is over EMBED_BYTES, past EMBED_OBJECTS or not read."""
        if rel is None or rel.external or not self.pkg.has(rel.target):
            return None
        name = rel.target
        if name not in self._read:
            if self.objects.count >= limits.EMBED_OBJECTS:
                return UNREAD
            self._read[name] = UNREAD
            if self.pkg.size(name) <= limits.EMBED_BYTES:
                try:
                    self._read[name] = self.objects.load(self.pkg.read(name), self.ctx) or UNREAD
                except ReadError as e:
                    if e.kind not in _SKIP:
                        raise
        return self._read[name]


def ole1_native(data: bytes) -> bytes | None:
    """The native data of an OLE1 embedded object ([MS-OLEDS] 2.2.5 EmbeddedObject: OLEVersion, FormatID 2, three
    length-prefixed strings for class, topic and item, then NativeDataSize and the data), None for a linked object
    or a header that does not fit. For an OLE2 object the native data is its compound file."""
    try:
        if struct.unpack_from("<I", data, 4)[0] != 2:
            return None
        at = 8
        for _ in range(3):
            at += 4 + struct.unpack_from("<I", data, at)[0]
        size = struct.unpack_from("<I", data, at)[0]
    except struct.error:
        return None
    return bytes(data[at + 4:at + 4 + size])


def presentation(data: bytes) -> bytes | None:
    """The picture compound file `data`, an OLE object, keeps for display: its \x02OlePres000 ([MS-OLEDS] 2.3.4: a
    ClipboardFormatOrAnsiString, the target device's size and bytes, aspect, lindex, advf, a reserved u32, width and
    height, then the data's size and the data). A DIB (CF_DIB) comes as a BMP, a metafile as it is, whatever format
    the stream names (Excel names CF_ENHMETAFILE over a WMF); None for no stream, no format, other data, and a
    metafile whose every record was read and none draws (an empty equation's)."""
    try:
        with Compound(data) as cf:
            if not cf.exists(_PRESENTATION):
                return None
            body = cf.read(_PRESENTATION)
        mark = struct.unpack_from("<I", body)[0]
        fmt = struct.unpack_from("<I", body, 4)[0] if mark >= 0xFFFFFFFE else None
        at = 8 if fmt is not None else 4 + mark
        at += max(struct.unpack_from("<I", body, at)[0], 4)
        size = struct.unpack_from("<I", body, at + 24)[0]
    except (CfbError, ReadError, struct.error):
        return None
    pic = body[at + 28:at + 28 + size]
    if not mark or not size or len(pic) < size:
        return None
    if fmt == _CF_DIB:
        return officeart.dib_to_bmp(pic)
    if images.sniff(pic) not in ("wmf", "emf"):
        return None
    from . import metafile
    try:
        drawn = metafile.parse(pic)
    except ReadError:
        return pic
    return pic if drawn.items or drawn.skipped or drawn.damaged else None


def read(data: bytes, ctx, sheets):
    """The object held in `data` (a zip package or a compound file), as the module names it. `sheets` is the
    document's one sheet_grid.Budget."""
    objs = of(ctx)
    if objs.depth > limits.EMBED_DEPTH or len(data) > limits.EMBED_BYTES or objs.late():
        return None
    try:
        if data[:4] == b"PK\x03\x04":
            objs.depth += 1
            try:
                with objs.timed(), charged(objs):
                    return _package(data, ctx)
            finally:
                objs.depth -= 1
        if is_cfb(data[:8]):
            with objs.timed(), Compound(data) as cf:
                return storage(cf, ctx, sheets)
    except ReadError as e:
        if e.kind not in _SKIP:
            raise
    except Exception:
        pass
    return None


def storage(cf, ctx, sheets):
    """The object whose streams `cf` holds, as the module names it."""
    objs = of(ctx)
    if objs.late():
        return None
    objs.depth += 1
    try:
        with objs.timed(), charged(objs):
            return _storage(cf, ctx, sheets)
    except ReadError as e:
        if e.kind not in _SKIP:
            raise
    except Exception:
        pass
    finally:
        objs.depth -= 1
    return None


def _storage(cf, ctx, sheets):
    from .formats import mtef, xls_embedded
    if cf.exists(NATIVE):
        lost = set()
        try:
            if cf.size(NATIVE) > 0xFFFF + mtef.MAX_BYTES:
                return BAD
            tex = mtef.native_tex(cf.read(NATIVE), lost)
        except (ValueError, KeyError, CfbError):
            return BAD
        return "equation", tex, frozenset(lost)
    for name in _PACKAGES:
        if cf.exists(name):
            if cf.size(name) > limits.EMBED_BYTES:
                return None
            return read(cf.read(name), ctx, sheets)
    if cf.exists("WordDocument"):
        from .formats import doc

        def word(own):
            vba.compound(cf, own, "Macros/")
            return doc.read_compound(cf, own)
        return document(word, ctx, "Word document")
    if cf.exists("PowerPoint Document"):
        from .formats import ppt
        return document(lambda own: ppt.read_compound(cf, own), ctx, "PowerPoint presentation")
    if cf.exists(_CONTENTS) and cf.size(_CONTENTS) <= limits.EMBED_BYTES:
        data = cf.read(_CONTENTS)
        for mark, ext in ((b"%PDF-", "pdf"), (b"{\\rtf", "rtf")):
            if data.startswith(mark):
                return _file(data, ext, f"{ext.upper()} document", ctx)
    if cf.exists(_PACKAGED) and cf.size(_PACKAGED) <= limits.EMBED_BYTES:
        held = packaged(cf.read(_PACKAGED))
        return _file(held[1], Path(held[0]).suffix[1:].lower(), f"file {held[0]}", ctx) if held else None
    if cf.exists("Workbook") or cf.exists("Book"):
        own = of(ctx).inner()
        vba.compound(cf, own, "_VBA_PROJECT_CUR/")
        _macros(own, ctx, "Excel workbook")
    bank = of(ctx)
    if bank.records >= limits.BIN_RECORDS:
        return None
    before, warned, records = ctx.skipped["chart"], len(ctx.warnings), ctx.skipped["record"]
    out = xls_embedded.blocks(cf, ctx, sheets)
    if out:
        return "table", out, _NONE
    if out is not None:
        del ctx.warnings[warned:]  # the guard's warning goes with its count
        for key, n in (("chart", before), ("record", records)):
            if n:
                ctx.skipped[key] = n
            else:
                ctx.skipped.pop(key, None)
        return None if bank.records >= limits.BIN_RECORDS else CHART
    if cf.exists(_COMP_OBJ) and cf.size(_COMP_OBJ) <= _COMP_OBJ_MAX and b"MSGraph" in cf.read(_COMP_OBJ):
        return CHART
    return None


def packaged(data: bytes) -> tuple | None:
    """(name, bytes) of the file a packager object's Ole10Native stream holds: its size, u16 2, a label and the
    source path as 8-bit strings, two u16, the temporary path after its length, then the file after its. None for a
    stream laid out another way."""
    try:
        if struct.unpack_from("<H", data, 4)[0] != 2:
            return None
        at = data.index(b"\0", 6)
        label = data[6:at].decode("cp949", "replace")
        at = data.index(b"\0", at + 1) + 5
        at += 4 + struct.unpack_from("<I", data, at)[0]
        size = struct.unpack_from("<I", data, at)[0]
    except (struct.error, ValueError):
        return None
    held = data[at + 4:at + 4 + size]
    name = " ".join(label.replace("\\", "/").rsplit("/", 1)[-1].split())
    return (name, held) if name and len(held) == size else None


def _file(data: bytes, ext: str, what: str, ctx):
    """The "document" object of a whole file, read by the parser its extension names; None for one the reader does not
    take."""
    from . import BUILT, parse
    if ext not in BUILT:
        return None
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / f"object.{ext}"
        path.write_bytes(data)
        return document(lambda own: parse(path, own), ctx, what)


def _tables(blocks) -> list:
    return [b if isinstance(b, Table) else Table([[Cell([b])]]) for b in blocks if isinstance(b, (Table, Para))]


def sheet_tables(blocks, sheet: str) -> list:
    """The tables of embedded sheet `sheet`'s blocks (`_tables`), each captioned "Embedded sheet <sheet>", its own
    caption (the range) after a colon: the addresses are the embedded workbook's, not the host's."""
    out = _tables(blocks)
    for t in out:
        head = "Embedded sheet" + (f" {sheet}" if sheet else "")
        t.caption = f"{head}: {t.caption}" if t.caption else head
    return out


def _package(data, ctx):
    from .formats import zip_route
    with Package(data) as pkg:
        kind = zip_route.kind(pkg)
        if kind == "odf":
            return _odf(pkg, ctx)
        if kind == "ooxml":
            return _ooxml(pkg, ctx)
    return None


def rekey(out, notes, ctx):
    """The `notes` the blocks `out` mark go to the document (`ctx.notes`), each under a key of its own."""
    base, stack = f"embedded {len(ctx.notes)}: ", list(out)
    while stack:
        x = stack.pop()
        if isinstance(x, NoteRef):
            if x.id in notes:
                ctx.notes[base + x.id] = notes[x.id]
                x.id = base + x.id
            continue
        for name in ("inlines", "blocks"):
            stack.extend(getattr(x, name, ()))
        for row in getattr(x, "rows", ()):
            stack.extend(row)


def _shown(out, own, ctx, notes=None):
    """The tables `out`, with what reading them counted in `own`; the `notes` they mark go to the document
    (`rekey`). With no table, a chart, or UNREAD when the read counted something it left out."""
    if not out:
        return UNREAD if own.skipped else CHART
    ctx.skipped.update(own.skipped)
    if notes:
        rekey(out, notes, ctx)
    return "table", out, _NONE


def document(parse, ctx, what):
    """The "document" object `parse` reads in a `_Reading` of `ctx`: one Quote of a line naming it ("Embedded
    <what>", its title after a colon), its properties line, its header and footer lines (as markdown writes a
    document's own) and its blocks. What it counted and warned goes to `ctx`, its notes and those of its own objects
    to the document (`rekey`). None when `parse` gives no Doc."""
    from .markdown import _PAGE_ONLY
    own = _Reading(ctx)
    doc = parse(own)
    _macros(own, ctx, what)
    if not isinstance(doc, Doc):
        return None
    title = " ".join(doc.title.split())
    lines = [f"Embedded {what}" + (f": {title}" if title else "")]
    props = doc.meta.get("properties")
    if props:
        lines.append("Properties: " + "; ".join(f"{k}: {v}" for k, v in props))
    for label, items in (("Header", doc.headers), ("Footer", doc.footers)):
        kept = []
        for it in items:
            it = " ".join(it.split())
            if it and it not in kept and not _PAGE_ONLY.match(it):
                kept.append(it)
        if kept:
            lines.append(f"{label}: " + " | ".join(kept))
    quote = Quote([Para([Text(s)]) for s in lines] + doc.blocks)
    rekey([quote], {**doc.notes, **own.notes}, ctx)
    ctx.skipped.update(own.skipped)
    if own.skipped["time"]:
        ctx.skipped["time"] = 1
    ctx.warnings.extend(w for w in own.warnings if w not in ctx.warnings)
    return "document", [quote], _NONE


def _macros(own, ctx, what):
    """What the read in `own` (a Context `Objects.inner` or `_Reading` made, starting from the document's VBA and
    scripts budgets) found of VBA and other scripts goes to the document's `ctx`: its modules and scripts, each kind
    marked "in an embedded `what`", the budgets it left and its vba, vba_module and script counts."""
    ctx.vba += [(name, f"{kind}, in an embedded {what}", source) for name, kind, source in own.vba]
    ctx.vba_modules, ctx.vba_bytes = own.vba_modules, own.vba_bytes
    ctx.scripts += [(name, f"{kind}, in an embedded {what}", source, ext) for name, kind, source, ext in own.scripts]
    ctx.script_files, ctx.script_bytes = own.script_files, own.script_bytes
    for key in ("vba", "script"):
        if own.skipped.pop(key, 0):
            ctx.skipped[key] = 1
    lost = own.skipped.pop("vba_module", 0)
    if lost:
        ctx.skipped["vba_module"] += lost


def _odf(pkg, ctx):
    from .formats import odf_sheets
    from .formats.odf_base import Body, Styles, kids, local
    from .formats.odf_legacy import opendocument
    if not pkg.has("content.xml"):
        return None
    root = opendocument(pkg.xml("content.xml"))
    inner = [c for b in kids(root, "body") for c in b]
    for c in inner:
        if local(c.tag) in ("text", "presentation"):
            from .formats import odf
            what = "OpenDocument text" if local(c.tag) == "text" else "OpenDocument presentation"
            return document(lambda own: odf.read_package(pkg, own), ctx, what)
    own = of(ctx).inner()
    body = Body(pkg, own, Styles(root, None))
    if local(root.tag) == "math" or any(local(c.tag) == "chart" for c in inner):
        got = body.object_blocks(root, 0)
        if got and isinstance(got[0], Equation):
            return "equation", got[0].tex, _NONE
        if local(root.tag) == "math":
            return BAD
        return _shown(_tables(got), own, ctx)
    if any(local(c.tag) == "spreadsheet" for c in inner):
        from .formats import odf
        doc = odf_sheets.sheets(pkg, own, root, None, first=True)
        with own.guard("script"):
            odf.macros(pkg, own, odf.locked(pkg, own))
        _macros(own, ctx, "OpenDocument spreadsheet")
        sec = next((b for b in doc.blocks if isinstance(b, Section) and not b.hidden), None)
        return _shown(sheet_tables(sec.blocks, sec.title) if sec is not None else [], own, ctx, doc.notes)
    return None


def _ooxml(pkg, ctx):
    from .formats import ooxml, ooxml_base, ooxml_sheets, ooxml_slides, ooxml_word, xlsb
    part = ooxml._main_part(pkg)
    binary = part.lower().endswith(".bin")  # an .xlsb's workbook.bin
    kind = "workbook" if binary else ooxml_base.local(ooxml_base.load(pkg, part)[0].tag)
    if kind in ("document", "presentation"):
        parse, what = ((ooxml_word.parse_word, "Word document") if kind == "document" else
                       (ooxml_slides.parse_slides, "PowerPoint presentation"))

        def package(own):
            ooxml_base.macros(pkg, own)
            return parse(pkg, part, own)
        return document(package, ctx, what)
    if kind != "workbook":
        return None
    own = of(ctx).inner()
    ooxml_base.macros(pkg, own)
    _macros(own, ctx, "Excel workbook")
    sec, notes = xlsb.active_sheet(pkg, own) if binary else ooxml_sheets.active_sheet(pkg, part, own)
    return _shown(sheet_tables(sec.blocks, sec.title) if sec is not None else [], own, ctx, notes)

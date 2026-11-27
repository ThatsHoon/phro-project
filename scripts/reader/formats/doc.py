"""Word 97-2003 and Word 6/95 binary (.doc) to the document model.

A Word 6/95 file (doc_fib's old FIB) is read on the same path: its tables are in WordDocument, which is also where its
pictures' PicLocations point; its text is 8-bit (doc_fib.old_codec), a piece table when fComplex, else fcMin..fcMac;
its sprms are mapped to Word 97 ones as they are read; a comment's ATRD is 20 bytes (ibst at 10) and the authors 8-bit
Pascal strings; PlcfHdd holds only the stories the DOP's and each section's grpfIhdt name (old_hdd). It has no list
tables (its numbering, ANLD, is not read) and no OfficeArt drawings.

The text is one CP stream cut into stories (doc_fib.STORIES). A story is walked once: plain runs are text, and every
character below 0x20 other than a tab goes to its handler in _Reader.SPECIAL, paragraph marks included. Logic follows
dochan office_binary/doc_binary.py (stream checks, the table stream, story ranges) and doc_stories.py (field begin,
separator and end), and anydoc formats/doc/mod.rs (the language is lidFE in a Far East document, else lid). The FIB,
the piece table and the story text are doc_fib.py's; the HYPERLINK rule and the comment note are word_fields.py's,
shared with the docx reader.

The walk keeps one str unit a CP: a surrogate pair is two units, so a handler's CP is the Story's cp_of its index,
and the pair is joined only when a Text is built.

Formatting (doc_fib's FKPs, Prms and Styles) is mapped to CPs through the pieces once, then the walk takes a story as
segments of constant character properties: st.run is the segment's RunProps, so text, breaks and every handler see the
properties of their own CP. A paragraph's properties are its mark's: the PAPX whose FC range holds the mark's FC. Bold
text is Bold; vanished and deleted text are Hidden(..., "hidden") and Hidden(..., "deleted"), inserted text
(sprmCFRMarkIns) an Inserted, the shapes the docx reader gives w:vanish runs, w:del and w:ins; a change's author is
SttbfRMark's entry sprmCIbstRMark (sprmCIbstRMarkDel for a deletion, when set) names. Damaged formatting is counted
under styles and never costs text.

A paragraph in a list (sprmPIlfo) is a ListItem with doc_fib.Lists' marker, as the docx reader makes w:numPr ones.
Paragraphs with a table depth (sprmPFInTable, sprmPItap) are grouped into tables as their marks come (MS-DOC
"Overview of Tables", logic after dochan doc_tables.py): at depth 1 a cell ends at \\x07 and a row at its TTP mark; a
nested table's cells and rows end at marks with sprmPFInnerTableCell and sprmPFInnerTtp. The row mark's TDefTable
puts the cells on the grid of all the table's boundaries and gives the merges, the colspan and rowspan the docx
reader gives w:gridSpan and w:vMerge.

The other stories are cut into entries by their PLCs (MS-DOC 2.2.2: n + 1 CPs, then n data elements; logic after
dochan doc_stories.py: the PLC pairs, PlcfHdd's layout), each entry walked as the main story is, so bold, hidden text,
fields, lists and tables work in them too. Footnotes, endnotes and comments are Ref and Txt PLC pairs: Ref entry i is
the CP of its reference character (\\x02 for a note, \\x05 for a comment) and Txt range i its text, relative to its
story; each becomes doc.notes[id] and the reference a NoteRef where the walk meets that very CP. A comment is
word_fields.comment_note's, as in the docx reader, the author from GrpXstAtnOwners. Headers and footers are the
PlcfHdd stories after the six separators, six a section, each one line of doc.headers or doc.footers. A text box
(PlcftxbxTxt) follows the paragraph of its shape's anchor (`drawn`), hidden as the anchor's run, and one no anchor
names (a group member's) the main text, in story order; header text boxes (PlcfHdrtxbxTxt) are header lines. A story
with text (ccp > 0) whose PLCs hold no entry, left out or empty, is counted once under its kind.

Pictures are doc_pictures.py's, read through officeart.py. An inline picture is a \\x01 with fSpec whose PicLocation
is a PICF in the Data stream; a floating one is a \\x08 with fSpec in the main story whose CP has an FSPA in
PlcSpaMom, naming a shape of the DggInfo's drawings (a group's members are its pictures). A picture is an Image block
after its paragraph, in that paragraph's story, cell or note, as the docx reader puts pictures in st.extras; in
vanished or deleted text it is hidden as the text is. Each is read under guard("image") and one that cannot be read is
counted there; every deflated BLIP shares the document's flate.Budget. Header pictures are not read: a header is a
line of text, and the docx reader drops its pictures too.

The main story is one diagram scope (diagram.py). A floating shape that a connector rule of the main drawing names
(doc_pictures keeps officeart.rules; spid 0 is no shape) leaves a stand-in among the blocks after its anchor's
paragraph; one in a table waits until the outermost table closes and goes before it. After the walk each stand-in is a
slot carrying the text box whose FTXBXS lid is its spid, which is then no longer written after the main text: the
rule's connector with its arrowheads and its own text box as its label, any other shape a node with its type's kind.
Top-level floats get no box (FSPA geometry is not read), so only glue makes edges; a connector no rule names is not
registered and keeps today's output.

Embedded objects are doc_objects.py's. An EMBED (or LINK) field whose separator has fSpec and fOle2 names an
ObjectPool storage; the object goes where the field's result has its \\x01 (the preview), else at the field's end or
at a paragraph mark that cuts the field. A \\x01 with fOle2 outside such a field names one itself. An equation is Math
in its paragraph, or an Equation block when it is all the paragraph shows (hancom.lone_equations, as in hwp); a
header's objects are not read.
"""
import re
import struct
from bisect import bisect_right
from itertools import islice
from operator import gt

from .. import diagram, images, limits, officeart
from ..containers import flate, vba
from ..containers.cfb import CfbError, Compound, is_cfb
from ..limits import IMAGE_BYTES, ReadError
from ..model import Bold, Break, Cell, Doc, Heading, Hidden, Image, Inserted, Link, ListItem, NoteRef, Para, Table, Text
from . import cfb_route, doc_fib, doc_objects, doc_pictures, zip_route
from ..text import decode_8bit
from .hancom import flat, lone_equations
from .word_fields import MAX_FORM, MAX_INSTR, MAX_NAME, comment_note, form_data, hyperlink_url, properties

_ZIP = b"PK\x03\x04"
_RTF = b"{\\rtf"
_BOM = b"\xef\xbb\xbf"
_CONTROL = re.compile(r"[\x00-\x08\x0a-\x1f]")  # the characters the walk hands to a handler; a tab is text
_MARK = re.compile(r"[\r\x07\x0c]")  # the characters that end a paragraph and own its PAPX
_SURROGATE = re.compile("[\ud800-\udfff]")
_C0 = re.compile(r"[\x00-\x1f]")
_HUGE_PAPX = 0x6646
_PLAIN = doc_fib.RunProps()

# FibRgFcLcb97 indices of the stories' PLCs (MS-DOC 2.5.6) and GrpXstAtnOwners
_HDD, _ATN_OWNERS, _RMARK, _TXBX, _HDR_TXBX = 11, 36, 51, 56, 58
# the note stories: story, id prefix, Ref and Txt PLC indices (PlcffndRef/Txt, PlcfendRef/Txt, PlcfandRef/Txt), the
# size of a Ref data element (an FRD, or an ATRDPre10: xstUsrInitl, then ibst u16 at 20) and the kind a loss counts as
_NOTES = (("footnote", "fn", 2, 3, 2, "footnotes"), ("endnote", "en", 46, 47, 2, "footnotes"),
          ("annotation", "cm", 4, 5, 30, "comments"))
_ATRD6 = 20  # bytes of a Word 6 ATRD: xstUsrInitl (u8 count, 9 bytes), ibst u16 at 10, ak, grfbmc, lTagBkmk
_SED, _DOP = 6, 31  # FibRgFcLcb indices of PlcfSed and the DOP
_SED_CB = 12        # bytes of a SED: fn, fcSepx i32 at 2, fnMpr, fcMpr
_GPRF_IHDT = 153    # the Word 6 sprmSGprfIhdt: the header and footer stories a section has, one bit each
_FTXBXS = 22      # bytes of an FTXBXS: reusable01, reusable02, fReusable i16 at 8, itxbxsDest, lid, txidUndo
_SEPARATORS = 6   # PlcfHdd stories before the first section's: the footnote and endnote separators and notices
_SECTION = 6      # PlcfHdd stories a section: even header, odd header, even footer, odd footer, first header, footer
_FOOTERS = frozenset((2, 3, 5))  # their places among a section's six
_OWNERS = 0x10000  # GrpXstAtnOwners names an ibst (u16) can index
PLC_MAX = 1_000_000  # entries one story PLC may hold; past it the PLC is not read and its story is counted
_HEADER_STORIES = frozenset(("header", "header_textbox"))  # lines of text: their pictures are not read


class _Slot:
    """A stand-in, among the main story's blocks, for the floating shape `key` (its spid) that a connector rule names,
    where its anchor stands; run() turns it into a diagram slot, so it never reaches the document."""
    __slots__ = ("key",)

    def __init__(self, key):
        self.key = key


def _plc(data: bytes, cb: int) -> tuple[list[int], list[bytes]]:
    """A PLC: n + 1 u32 CPs, then n cb-byte data elements, n = (lcb - 4) / (4 + cb). ValueError when n is not whole
    or past PLC_MAX, or the CPs decrease; no CPs when there is no PLC."""
    if not data:
        return [], []
    if len(data) < 4:
        raise ValueError("PLC size")
    n, rest = divmod(len(data) - 4, 4 + cb)
    if rest or n > PLC_MAX:
        raise ValueError("PLC size")
    cps = list(struct.unpack_from("<%dI" % (n + 1), data))
    if any(map(gt, cps, islice(cps, 1, None))):
        raise ValueError("PLC CPs decrease")
    at = 4 * (n + 1)
    return cps, [data[at + cb * i:at + cb * (i + 1)] for i in range(n)] if cb else []


def _author(atrd: bytes, owners: list[str], codec: str | None = None) -> str:
    """A comment's author: GrpXstAtnOwners[ibst], else (ibst past the list, or the name empty) the initials of the
    ATRDPre10's xstUsrInitl (u16 count, at most 9 UTF-16 units). A Word 6 ATRD (`codec` its 8-bit text's) has ibst at
    10 and xstUsrInitl a u8 count and at most 9 bytes. Control characters become spaces."""
    ibst = struct.unpack_from("<H", atrd, 10 if codec else 20)[0]
    name = owners[ibst] if ibst < len(owners) else ""
    if not name and codec:
        name = atrd[1:1 + min(atrd[0], 9)].decode(codec, "replace")
    elif not name:
        name = atrd[2:2 + 2 * min(struct.unpack_from("<H", atrd)[0], 9)].decode("utf-16-le", "replace")
    return _C0.sub(" ", name)


def _joined(s: str) -> str:
    """UTF-16 units as characters: a pair becomes one, an unpaired surrogate U+FFFD."""
    if _SURROGATE.search(s):
        return s.encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")
    return s


def _shown(inlines) -> bool:
    """Whether inlines hold text outside every Hidden."""
    for it in inlines:
        if isinstance(it, Text):
            if it.text.strip():
                return True
        elif isinstance(it, (Bold, Link, Inserted)) and _shown(it.inlines):
            return True
    return False


class _Frame:
    """One open inline scope inside a paragraph: root or link."""

    def __init__(self, kind, url=""):
        self.kind, self.url, self.inl = kind, url, []


class _Field:
    """An open field: its instruction so far, whether its result has begun, the index of the link frame it opened, the
    ObjectPool id its separator names until the object is placed, what its form data shows (word_fields.form_data;
    None until its first \\x01 is met)."""

    def __init__(self):
        self.instr, self.size, self.result, self.frame, self.obj, self.form = [], 0, False, None, None, None


class _Table:
    """A table being grouped: its rows so far as (cells, the row mark's TDefTable operand or None), a cell being its
    blocks, then the cells of the open row and the blocks of the open cell."""

    def __init__(self):
        self.rows, self.cells, self.cell = [], [], []

    def end_cell(self):
        self.cells.append(self.cell)
        self.cell = []

    def end_row(self, tdef):
        """A row mark: blocks after the last cell mark make one more cell (the row mark's own text, in a damaged
        file); a row without cells is left out."""
        if self.cell:
            self.end_cell()
        if self.cells:
            self.rows.append((self.cells, tdef))
        self.cells = []

    def finish(self) -> list:
        """The rows, cells after the last row mark making one more row without a TDefTable."""
        self.end_row(None)
        return self.rows


def _table(rows) -> tuple[Table | None, int]:
    """Rows of (cells, TDefTable operand or None) as a Table, and how many operands were damaged (doc_fib.table_def
    None). The cells sit on the grid of every row's boundaries (their union, as Word's own tblGrid): a cell spans the
    grid columns between its two boundaries, a row starting right of the grid's left edge starts with an empty cell
    over the gap, and a row without a usable TDefTable has a column a cell, as do cells past those it defines. Then the
    TCGRF merges, read as Word writes them and LibreOffice reads them (ww8par2.cxx; the brief and dochan agree):
    fFirstMerged 0x0001 starts a horizontal set (with or without 0x0002) that the next cells with fMerged 0x0002 alone
    join, so adjacent merged pairs stay two sets. MS-DOC 2.9.328's horzMerge table reads the two bits the other way
    round (1 merged, 2 or 3 first), which real files contradict. fVertRestart 0x0040 starts a vertical set that the
    cell over the same grid columns in each next row with fVertMerge 0x0020 alone joins. A joined cell is left out and
    its blocks go to the set's first cell, which takes its colspan or one more rowspan. O(cells + boundaries log
    boundaries); the spans go through the renderer's GRID_COLS and GRID_SLOTS budgets."""
    defs, bad = [], 0
    for _, arg in rows:
        d = doc_fib.table_def(arg) if arg is not None else None
        bad += arg is not None and d is None
        defs.append(d)
    col_of = {e: i for i, e in enumerate(sorted({e for d in defs if d for e in d[0]}))}
    out, above = [], {}
    for (cells, _), d in zip(rows, defs):
        bounds, grf = d or ((), ())
        col = col_of[bounds[0]] if bounds else 0
        row = [Cell([], colspan=col)] if col else []
        sets = []  # [col, span, TCGRF, blocks, open to fMerged] once the horizontal merges are made
        for k, blocks in enumerate(cells):
            span = col_of[bounds[k + 1]] - col_of[bounds[k]] if k + 1 < len(bounds) else 1
            g = grf[k] if k < len(grf) else 0
            if (g & 3) == 2 and sets and sets[-1][4]:
                sets[-1][1] += span
                sets[-1][3].extend(blocks)
            else:
                sets.append([col, span, g, blocks, bool(g & 1)])
            col += span
        below = {}
        for c, span, g, blocks, _ in sets:
            key = (c, span)
            if (g & 0x60) == 0x20 and key in above:
                origin = below[key] = above[key]
                origin.rowspan += 1
                origin.blocks.extend(blocks)
                continue
            cell = Cell(blocks, colspan=span)
            row.append(cell)
            if g & 0x40:
                below[key] = cell
        above = below
        out.append(row)
    return (Table(out) if out else None), bad


class _State:
    """A story being walked: its name, its blocks so far, and the open paragraph's inline scopes and fields. Fields
    live with the paragraph: one still open at a paragraph mark ends there, so a broken field costs one paragraph.
    run and seg are the properties and the CHPX run of the segment being walked; hid is the Hidden last opened, which
    the rest of its segment (or of a deletion) joins while it is still the last inline of its scope. tables are the
    tables open around the paragraph, outermost first (tables[k] at depth k + 1); overflow is set while paragraphs nest
    past MAX_DEPTH or TABLE_NODES, so one overflowing subtree is counted once. extras are the blocks (pictures) that
    follow the open paragraph where it goes, eqs its equations (Math). held are the _Slots of paragraphs in a table,
    which go before the outermost table when it closes."""

    def __init__(self, name, story=None):
        self.name = name
        self.story = story  # the doc_fib.Story walked: CP <-> text index
        self.out = []
        self.held = []
        self.run, self.seg = _PLAIN, -1
        self.tables: list[_Table] = []
        self.overflow = False
        self.reset()

    def reset(self):
        self.frames = [_Frame("root")]
        self.fields = []
        self.codes = 0  # open fields still in their instruction: text goes to the innermost one, never out
        self.over = 0   # fields opened past MAX_DEPTH: everything up to their ends is skipped
        self.hid, self.hid_seg = None, -1
        self.extras, self.eqs = [], []


class _Reader:
    # a control character -> its handler (st, cp), cp being the character's CP; one not listed is dropped. A cell or
    # row mark (\x07) ends its paragraph too; place() gives it its table meaning.
    SPECIAL: dict[str, str] = {
        "\r": "para_end", "\x07": "para_end", "\x0c": "para_end",
        "\x0a": "line_break", "\x0b": "line_break",
        "\x02": "note_ref", "\x05": "comment_ref",
        "\x13": "field_begin", "\x14": "field_separator", "\x15": "field_end",
        "\x1e": "hyphen",
        "\x01": "picture", "\x08": "drawn",
    }

    def __init__(self, cf, ctx, budget=None):
        self.cf, self.ctx = cf, ctx
        self.budget = budget or flate.Budget()  # the one flate.Budget every deflated BLIP of the document shares
        self.image_bytes = 0  # image bytes placed so far, copies counted (IMAGE_BYTES)
        self.opened = 0  # tables opened so far in every story (TABLE_NODES)
        self.pictures = doc_pictures.Pictures(self)
        self.objects = doc_objects.Objects(self)
        self.doc = Doc()
        self.word = b""
        self.table = b""
        self.fib = None
        self.pieces = []
        self.lid = 0x0409  # the document's language
        self.codec = "cp1252"  # the codec of compressed text: doc_fib.compressed_codepage, or old_codec for Word 6
        self.old = False   # a Word 6/95 file
        self.ranges = {}   # story name -> (cp0, cp1), clamped to the CPs the pieces hold
        self.base = {}     # story name -> its first CP, unclamped: a story PLC's CPs count from it
        self.note_at = {}     # CP -> the id of the footnote or endnote whose reference (\x02) is there
        self.comment_at = {}  # CP -> the id of the comment whose reference (\x05) is there
        self.on = {ch: getattr(self, name) for ch, name in self.SPECIAL.items()}
        self.styles = doc_fib.Styles()
        self.lists = doc_fib.Lists()
        self.prc = []                # the Clx Prc grpprls a Prm1 indexes
        self.chp, self.chp_at = [], []  # (cp0, cp1, CHPX grpprl, prm) in CP order, and their cp0s
        self.pap, self.pap_at = [], []  # (cp0, cp1, PAPX, prm) in CP order, and their cp0s
        self.data = None             # the Data stream once read; False when missing or unreadable
        self.forms = {}              # place in the Data stream -> what its form field data shows
        self.form_left = limits.FORM_BYTES
        self._prm, self._runs, self._paras = {}, {}, {}  # memos: prm -> sprms; run and paragraph properties
        self._huge, self._huge_read = {}, 0  # Data offset -> the sprms of its huge PAPX; the bytes read so far
        self.glue = None      # connector spid -> (start spid, end spid), the first rule naming it winning; read once
        self.ends = set()     # the spids the connector rules name
        self.slotted = False  # whether the main story holds a _Slot
        self.rmarks = None    # SttbfRMark's names, once read
        self.previewed = set()
        self.textboxes = {}  # {lid: blocks} of the main story's text boxes not yet placed at their anchors

    # ---- streams
    def stream(self, name) -> bytes:
        try:
            return self.cf.read(name)
        except (KeyError, CfbError):  # missing, or a broken chain
            raise ReadError("damaged", f"{name} stream") from None

    def table_stream(self, name) -> bytes | None:
        """The table stream the FIB names; the other one when only that exists (dochan, anydoc); None without
        either."""
        for n in (name, "0Table" if name == "1Table" else "1Table"):
            if self.cf.exists(n):
                return self.stream(n)
        return None

    def main_only(self, why):
        """A WordDocument without a table stream or a Clx, as anydoc reads one: the bytes fcMin..fcMac (FibBase 0x18 and
        0x1C) are the main story: UTF-16 when a unit's high byte is zero (8-bit text holds no zero byte), else 8-bit
        text in the code page of the document's language, decoded whole (a double-byte code page too); either way
        held as one UTF-16 piece after the stream's bytes. The FIB's entries point into
        the missing table, so none is read. A range that is empty or outside the stream is damaged (`why`)."""
        lo, hi = struct.unpack_from("<II", self.word, 0x18)
        if not lo < hi <= len(self.word):
            raise ReadError("damaged", why)
        raw = self.word[lo:hi]
        wide = not len(raw) % 2 and 0 in raw[1::2]
        units = raw if wide else decode_8bit(raw, self.lid).encode("utf-16-le")
        at = len(self.word) + len(self.word) % 2
        self.word = self.word + bytes(at - len(self.word)) + units
        self.pieces = [doc_fib.Piece(0, len(units) // 2, at, False, 0)]
        self.fib.ccp = {**dict.fromkeys(doc_fib.STORIES, 0), "text": len(units) // 2}
        self.fib.fc = []
        self.table = b""

    def properties(self):
        """SummaryInformation's title as Doc.title; its subject, author, last author, keywords and creation and save
        times, DocumentSummaryInformation's company and its user-defined properties as Doc.meta["properties"]
        (doc_fib.summary). A stream past PROPERTY_STREAM, or one that is damaged, is counted under properties."""
        got = {}
        for name in (doc_fib.SUMMARY_STREAM, doc_fib.DOC_SUMMARY_STREAM):
            if self.cf.exists(name):
                with self.ctx.guard("properties"):
                    if self.cf.size(name) > limits.PROPERTY_STREAM:
                        raise ValueError("property stream too large")
                    got[name] = doc_fib.property_sets(self.cf.read(name))
        title, pairs = doc_fib.summary(got)
        self.doc.title = title
        if kept := properties(pairs):
            self.doc.meta["properties"] = kept

    def run(self):
        # parse() calls this only after cfb_route.route returned None, which it does only when WordDocument exists
        # (a missing one is an encrypted package, another format or damaged there), so it is not checked again here.
        self.word = self.stream("WordDocument")
        self.fib = f = doc_fib.fib(self.word)
        if f.encrypted or f.obfuscated:
            raise ReadError("encrypted")
        self.lid = f.lid_fe if f.far_east and f.lid_fe else f.lid
        self.old = f.old
        self.codec = doc_fib.old_codec(f) if f.old else doc_fib.compressed_codepage(self.lid)
        self.table = self.word if f.old else self.table_stream(f.table)
        if self.table is None:
            self.main_only("no table stream")
        elif not f.old and not f.pair(doc_fib.CLX)[1]:
            self.main_only("no piece table")
        else:
            pcs = (doc_fib.pieces(self.table, *f.pair(doc_fib.CLX), old=f.old) if f.complex or not f.old
                   else doc_fib.old_text(f))
            self.pieces, cut = doc_fib.fit(pcs, len(self.word))
            if cut:
                self.ctx.skipped["text"] += cut
        self.ranges = doc_fib.story_ranges(f.ccp, self.pieces[-1].cp_end if self.pieces else 0)
        at = 0
        for name in doc_fib.STORIES:
            self.base[name] = at
            at += f.ccp[name]
        self.props()
        self.notes()
        self.headers()
        boxes = self.textboxes = self.boxes("textbox", _TXBX, "block")
        main = []
        with self.ctx.guard("document"):
            main = self.story("text")
        self.doc.blocks.extend(self.connect(main, boxes) if self.slotted else main)
        for blocks in boxes.values():
            self.doc.blocks.extend(blocks)
        if self.styles.bad:
            self.ctx.skipped["styles"] += self.styles.bad
        self.properties()
        return self.doc

    # ---- the other stories
    def story_plc(self, index, cb) -> tuple[list[int], list[bytes]]:
        """The PLC at FibRgFcLcb97 entry `index` (see _plc); ValueError when it is outside the table stream."""
        fc, lcb = self.fib.pair(index)
        if not lcb:
            return [], []
        if fc + lcb > len(self.table):
            raise ValueError("PLC outside the table stream")
        return _plc(self.table[fc:fc + lcb], cb)

    def owners(self) -> list[str]:
        """GrpXstAtnOwners: the comment authors, an Xst (u16 count, UTF-16 units) each, or in Word 6 an 8-bit Pascal
        string (u8 count). The list ends where a name does not fit, or at as many names as an ibst can index; it is
        empty when it is outside the table stream."""
        fc, lcb = self.fib.pair(_ATN_OWNERS)
        if not lcb or fc + lcb > len(self.table):
            return []
        raw, out, pos = self.table[fc:fc + lcb], [], 0
        head, unit = (1, 1) if self.old else (2, 2)
        while pos + head <= lcb and len(out) < _OWNERS:
            count = raw[pos] if self.old else struct.unpack_from("<H", raw, pos)[0]
            end = pos + head + unit * count
            if end > lcb:
                break
            out.append(raw[pos + head:end].decode(self.codec if self.old else "utf-16-le", "replace"))
            pos = end
        return out

    def rmark(self, ibst) -> str:
        """The author SttbfRMark names at `ibst` (an extended STTB: 0xFFFF, u16 cData, u16 cbExtra, then a u16 count
        and UTF-16 units a name, MS-DOC 2.9.274; Word 6: u16 the STTB's size, then a u8 count and 8-bit text a
        name), "" past it or without one. Read once, names past an STTB that does not fit left out."""
        if self.rmarks is None:
            self.rmarks = []
            fc, lcb = self.fib.pair(_RMARK)
            raw = self.table[fc:fc + lcb] if lcb and fc + lcb <= len(self.table) else b""
            if self.old and len(raw) >= 2:
                end, pos = min(struct.unpack_from("<H", raw)[0], len(raw)), 2
                while pos < end and pos + 1 + raw[pos] <= end:
                    name = _C0.sub(" ", raw[pos + 1:pos + 1 + raw[pos]].decode(self.codec, "replace"))
                    self.rmarks.append(" ".join(name.split())[:MAX_NAME])
                    pos += 1 + raw[pos]
            elif len(raw) >= 6 and raw[:2] == b"\xff\xff":
                n, extra = struct.unpack_from("<HH", raw, 2)
                pos = 6
                while len(self.rmarks) < n and pos + 2 <= len(raw):
                    end = pos + 2 + 2 * struct.unpack_from("<H", raw, pos)[0]
                    if end + extra > len(raw):
                        break
                    name = _C0.sub(" ", raw[pos + 2:end].decode("utf-16-le", "replace"))
                    self.rmarks.append(" ".join(name.split())[:MAX_NAME])
                    pos = end + extra
        return self.rmarks[ibst] if ibst is not None and ibst < len(self.rmarks) else ""

    def storyless(self, name, kind, entries):
        """Story `name` has text (ccp > 0) but its PLCs hold no entry (`entries` false: left out, lcb 0, or empty), so
        nothing addresses its text: it is counted once under kind. A story with entries is not: its last range, the
        guard paragraph mark, is no loss."""
        if not entries and self.fib.ccp[name] > 0:
            self.ctx.skipped[kind] += 1

    def notes(self):
        """Footnotes, endnotes and comments (_NOTES). A story's Ref and Txt PLCs are read under guard(kind): one that
        is not a whole PLC, whose CPs decrease or whose texts run past the story's ccp loses that story, counted once.
        Ref entry i owns Txt range i: a reference without a range, and a range past the Ref entries other than the
        last (the story's guard paragraph mark, MS-DOC: Txt holds one CP more than Ref), are counted under kind. An
        empty range is no note. Every note's slot in doc.notes is reserved before any text is read, its id unique to
        its PLC entry, so a reference in a note's own text (to itself, to a note read later, across stories) is a
        NoteRef to that slot and nothing is read twice or recursively; then each text is read in PLC order under
        guard(kind), and one that fails gives up its slot. A story with text and neither Ref nor Txt entries is
        counted once (storyless)."""
        pending = []
        for name, prefix, ref_index, txt_index, cb, kind in _NOTES:
            comment = name == "annotation"
            with self.ctx.guard(kind):
                refs, data = self.story_plc(ref_index, _ATRD6 if comment and self.old else cb)
                txt, _ = self.story_plc(txt_index, 0)
                n, have = len(data), max(len(txt) - 1, 0)
                self.storyless(name, kind, n or have)
                k = min(n, have)
                if k and txt[k] > self.fib.ccp[name]:
                    raise ValueError("note text past its story")
                owners = self.owners() if comment and k else []
                codec = self.codec if self.old else None
                found = [(refs[i], (f"{prefix}-{i + 1}", name, txt[i], txt[i + 1], kind,
                                    _author(data[i], owners, codec) if comment else None))
                         for i in range(k) if txt[i] < txt[i + 1]]
                at = self.comment_at if comment else self.note_at
                for cp, note in found:
                    at.setdefault(cp, note[0])
                    self.doc.notes[note[0]] = []
                    pending.append(note)
                lost = n - k + max(have - n - 1, 0)
                if lost:
                    self.ctx.skipped[kind] += lost
        for nid, name, cp0, cp1, kind, author in pending:
            done = False
            with self.ctx.guard(kind):
                blocks = self.read(name, cp0, cp1)
                self.doc.notes[nid] = blocks if author is None else comment_note(blocks, author)
                done = True
            if not done:
                del self.doc.notes[nid]

    def headers(self):
        """PlcfHdd: a header story a range, relative to the header story, read under guard("header"): the separators
        are skipped, then each section's six stories (_SECTION) give one line each to doc.headers or doc.footers, read
        under guard("header") or guard("footer"). An empty range is no story; a last range left over past whole
        sections is the story's guard paragraph mark. A PLC that is not whole, whose CPs decrease or whose stories run
        past the header story's ccp loses the headers, counted once, and so does header text without a PlcfHdd entry
        (storyless). Then the header text boxes, one line each."""
        spans = []
        with self.ctx.guard("header"):
            cps, _ = self.story_plc(_HDD, 0)
            end = len(cps) - 1
            self.storyless("header", "header", end > 0)
            if self.old:
                slots = self.old_hdd(end)
            else:
                if end > _SEPARATORS and (end - _SEPARATORS) % _SECTION == 1:
                    end -= 1
                slots = [(k, (k - _SEPARATORS) % _SECTION) for k in range(_SEPARATORS, end)]
            if slots and cps[slots[-1][0] + 1] > self.fib.ccp["header"]:
                raise ValueError("header past its story")
            spans = [(slot in _FOOTERS, cps[k], cps[k + 1]) for k, slot in slots if cps[k] < cps[k + 1]]
        for footer, a, b in spans:
            with self.ctx.guard("footer" if footer else "header"):
                text = flat(self.read("header", a, b))
                if text:
                    (self.doc.footers if footer else self.doc.headers).append(text)
        for blocks in self.boxes("header_textbox", _HDR_TXBX, "header").values():
            text = flat(blocks)
            if text:
                self.doc.headers.append(text)

    def old_hdd(self, end) -> list[tuple[int, int]]:
        """(PlcfHdd entry, its place among a section's six stories) of a Word 6 file, whose PlcfHdd holds only the
        stories that exist: first one per bit of the DOP's grpfIhdt (byte 1; its six low bits are the footnote and
        endnote separators and notices), then for each section of PlcfSed (n + 1 CPs, 12-byte SEDs, fcSepx at 2
        naming a SEPX, cb u16 then a Word 6 grpprl, in WordDocument) one per bit of its sprmSGprfIhdt, bit k place k.
        The entries past `end` (the last one being the guard paragraph mark) are left out; a SED whose SEPX is not
        in the stream has no stories (fcSepx -1 is a section without a SEPX)."""
        fc, lcb = self.fib.pair(_DOP)
        dop = self.table[fc:fc + lcb] if 2 <= lcb and fc + lcb <= len(self.table) else b"\0\0"
        k = (dop[1] & 0x3F).bit_count()
        _, seds = self.story_plc(_SED, _SED_CB)
        out, seen = [], {}
        for sed in seds:
            at = struct.unpack_from("<i", sed, 2)[0]
            bits = seen.get(at)
            if bits is None:
                bits = seen[at] = 0
                if 0 <= at and at + 2 <= len(self.word):
                    grpprl = self.word[at + 2:at + 2 + struct.unpack_from("<H", self.word, at)[0]]
                    for op, arg in doc_fib.sprms(grpprl, True):
                        if op == _GPRF_IHDT:
                            bits = seen[at] = arg[0]
            for place in range(_SECTION):
                if bits >> place & 1:
                    out.append((k, place))
                    k += 1
        return [(i, place) for i, place in out if i < end]

    def boxes(self, name, index, kind) -> dict:
        """{lid: blocks} of each text box of PlcftxbxTxt or PlcfHdrtxbxTxt, in story order: a range a text box,
        relative to story `name`, with a 22-byte FTXBXS whose lid (i32 at 14) is the spid of the shape holding it; a
        lid an earlier text box has is keyed ("unkeyed", i) instead, so no text box is lost. The last FTXBXS is a dummy
        for the story's guard paragraph mark, and a reusable one (fReusable) is a text box no longer in use, so neither
        is read. The PLC is read under guard(kind), each text box too; a PLC that is not whole, whose CPs decrease or
        whose boxes run past the story's ccp loses the story, counted once, and so does story text without a PLC entry
        (storyless)."""
        spans, out = [], {}
        with self.ctx.guard(kind):
            cps, data = self.story_plc(index, _FTXBXS)
            self.storyless(name, kind, data)
            m = len(data) - 1
            if m > 0 and cps[m] > self.fib.ccp[name]:
                raise ValueError("text box past its story")
            spans = [(i, cps[i], cps[i + 1]) for i in range(max(m, 0))
                     if cps[i] < cps[i + 1] and not struct.unpack_from("<h", data[i], 8)[0]]
        for i, a, b in spans:
            with self.ctx.guard(kind):
                lid = struct.unpack_from("<i", data[i], 14)[0]
                whole = self.objects.whole
                out[lid if lid not in out else ("unkeyed", i)] = self.read(name, a, b)
                if self.objects.whole > whole:
                    self.previewed.add(lid)
        return out

    def connect(self, main, boxes) -> list:
        """The main story's blocks as one diagram scope: each _Slot a slot of its shape carrying the text box whose
        lid is its spid, taken out of `boxes` (a second _Slot of that shape carries nothing), every other block a slot
        of its own. Each shape is registered once, under guard("shape"): the connector of a rule with the rule's ends,
        its FOPT arrowheads and its own text box's text as its label (a plain line, type 20, as a line); any other
        one a node of its text box's blocks and its type's kind, with no box. place() runs under guard("shape") and
        falls back to the slots' blocks."""
        slots, seen = [], set()
        for b in main:
            if type(b) is _Slot:
                slots.append((b.key, boxes.pop(b.key, [])))
            else:
                slots.append((None, [b]))
        dia = diagram.Diagram(self.ctx, diagram.ConnectionBudget(self.ctx))  # one scope: the document's budget
        for key, blocks in slots:
            if key is None or key in seen:
                continue
            seen.add(key)
            with self.ctx.guard("shape"):
                stype, arrows = self.pictures.shape_type(key)
                if key in self.glue:
                    begin, end = self.glue[key]
                    dia.connector(key, begin, end, arrows=arrows, line=stype == officeart.LINE_TYPE,
                                  blocks=blocks)
                else:
                    dia.shape(key, blocks, officeart.KINDS.get(stype, ""))
        out = [b for _, blocks in slots for b in blocks]
        with self.ctx.guard("shape"):
            out = dia.place(slots)
        return out

    # ---- formatting
    def plc(self, index) -> bytes:
        """FibRgFcLcb97 entry `index` in the table stream; one outside it is counted under styles."""
        fc, lcb = self.fib.pair(index)
        if not lcb:
            return b""
        if fc + lcb > len(self.table):
            self.ctx.skipped["styles"] += 1
            return b""
        return self.table[fc:fc + lcb]

    def props(self):
        """The style sheet, the lists, the Prc list and the CHPX and PAPX runs by CP. Each is read under
        guard("styles") (the lists under guard("numbering")): a damaged one leaves its default (no styles, no lists, no
        runs) and costs formatting only."""
        with self.ctx.guard("styles"):
            self.styles = doc_fib.Styles(self.plc(doc_fib.STSH), self.old, self.codec)
        with self.ctx.guard("numbering"):
            self.lists = doc_fib.Lists(self.table, self.fib.pair(doc_fib.PLF_LST), self.fib.pair(doc_fib.PLF_LFO))
        if self.lists.bad:
            self.ctx.skipped["numbering"] += self.lists.bad
        with self.ctx.guard("styles"):
            self.prc = doc_fib.prcs(self.table, *self.fib.pair(doc_fib.CLX))
        old = self.fib if self.old else None
        with self.ctx.guard("styles"):
            fkp = doc_fib.fkp_runs(self.word, self.plc(doc_fib.BTE_CHPX), "chpx", self.ctx, old)
            self.chp = doc_fib.cp_runs(fkp, self.pieces)
            self.chp_at = [r[0] for r in self.chp]
        with self.ctx.guard("styles"):
            fkp = doc_fib.fkp_runs(self.word, self.plc(doc_fib.BTE_PAPX), "papx", self.ctx, old)
            self.pap = doc_fib.cp_runs(fkp, self.pieces)
            self.pap_at = [r[0] for r in self.pap]

    def prm_sprms(self, prm) -> list:
        """The sprms of a piece's Prm; a Prm1 past the Prc list is counted under styles once per value."""
        hit = self._prm.get(prm)
        if hit is None:
            hit = doc_fib.prm_sprms(prm, self.prc, self.old)
            if hit is None:
                self.ctx.skipped["styles"] += 1
                hit = []
            self._prm[prm] = hit
        return hit

    def data_stream(self):
        """The Data stream, read once; None when it is missing or cannot be read. A Word 6 file has none: what a
        PicLocation names is in WordDocument."""
        if self.old:
            return self.word
        if self.data is None:
            try:
                self.data = self.cf.read("Data")
            except (KeyError, CfbError, ReadError):
                self.data = False
        return self.data if self.data is not False else None

    def papx_sprms(self, grpprl) -> list:
        """A PAPX's sprms, cut to doc_fib.last_sprms, a sprmPHugePapx replaced where it stands by the grpprl it points
        at in the Data stream."""
        ops = doc_fib.sprms(grpprl, self.old)
        if any(op == _HUGE_PAPX for op, _ in ops):
            out = []
            for op, arg in ops:
                if op == _HUGE_PAPX:
                    out.extend(self.huge_papx(int.from_bytes(arg, "little")))
                else:
                    out.append((op, arg))
            ops = out
        return doc_fib.last_sprms(ops)

    def huge_papx(self, at) -> list:
        """The sprms of the huge PAPX at Data offset `at`, read once per offset; a sprmPHugePapx nested in it is left
        out. One that cannot be read (no Data stream, outside it) is counted under styles, and so is every one past
        len(Data) bytes read in all: the PrcData of a well-formed file never overlap, so only a hostile file reads
        more, and it reads no more than the Data stream holds."""
        hit = self._huge.get(at)
        if hit is None:
            data = self.data_stream()
            g = doc_fib.huge_papx(data, at) if data is not None else None
            if g is None or self._huge_read + len(g) > len(data):
                self.ctx.skipped["styles"] += 1
                hit = []
            else:
                self._huge_read += len(g)
                hit = doc_fib.last_sprms([x for x in doc_fib.sprms(g) if x[0] != _HUGE_PAPX])
            self._huge[at] = hit
        return hit

    def para_props(self, cp) -> doc_fib.ParaProps:
        """The properties of the paragraph whose mark is at `cp`: the PAPX run holding it (its istd, then its
        sprms), then the Prm of the piece holding it. Memoized by (PAPX, Prm)."""
        k = bisect_right(self.pap_at, cp) - 1
        data, prm = (self.pap[k][2], self.pap[k][3]) if k >= 0 and cp < self.pap[k][1] else (b"", 0)
        key = (data, prm)
        hit = self._paras.get(key)
        if hit is None:
            istd = struct.unpack_from("<H", data)[0] if len(data) >= 2 else 0
            hit = self._paras[key] = self.styles.para(istd, self.papx_sprms(data[2:]) + self.prm_sprms(prm))
        return hit

    def run_props(self, istd, data, prm) -> doc_fib.RunProps:
        """A CHPX run's properties in a paragraph of style istd, its piece's Prm applied last. Memoized."""
        key = (istd, data, prm)
        hit = self._runs.get(key)
        if hit is None:
            hit = self._runs[key] = self.styles.run(istd, doc_fib.sprms(data, self.old) + self.prm_sprms(prm))
        return hit

    def segments(self, story) -> list:
        """(i0, i1, RunProps, run) covering story.text in order: the CHPX runs inside the story (`run` is the index
        of each in self.chp), cut where a paragraph ends, each resolved over its paragraph's style, which its mark
        owns. Pieces that hold no run are runs without properties. O((runs + paragraphs) log)."""
        text = story.text
        n = len(text)
        if not n:
            return []
        cp_of, index_of = story.cp_of, story.index_of
        paras = [(m.end(), self.para_props(cp_of(m.start())).istd) for m in _MARK.finditer(text)]
        if not paras or paras[-1][0] < n:
            paras.append((n, self.para_props(cp_of(n - 1)).istd))
        runs, chp, pos = [], self.chp, 0
        k = max(bisect_right(self.chp_at, story.cp0) - 1, 0)
        while k < len(chp) and chp[k][0] < story.cp1:
            end = index_of(min(chp[k][1], story.cp1))
            if end > pos:
                runs.append((end, chp[k][2], chp[k][3], k))
                pos = end
            k += 1
        if pos < n:
            runs.append((n, b"", 0, -1))
        out, a, b, pos = [], 0, 0, 0
        while pos < n:
            end = min(paras[a][0], runs[b][0])
            _, data, prm, run = runs[b]
            props = self.run_props(paras[a][1], data, prm)
            if out and out[-1][3] == run and out[-1][2] is props:
                out[-1] = (out[-1][0], end, props, run)
            else:
                out.append((pos, end, props, run))
            pos = end
            a += paras[a][0] == end
            b += runs[b][0] == end
        return out

    def deep(self):
        self.ctx.skipped["depth"] += 1
        if self.ctx.skipped["depth"] == 1:
            self.ctx.warnings.append("depth: skipped content nested too deeply")

    # ---- the walk
    def story(self, name) -> list:
        cp0, cp1 = self.ranges[name]
        s = doc_fib.story(self.word, self.pieces, cp0, cp1, self.codec)
        return self.walk(_State(name, s))

    def read(self, name, cp0, cp1) -> list:
        """The blocks of CPs [cp0, cp1) of story `name`, counted from its start and clamped to the story's CPs the
        pieces hold."""
        a, b = self.ranges[name]
        base = self.base[name]
        s = doc_fib.story(self.word, self.pieces, min(max(base + cp0, a), b), min(max(base + cp1, a), b), self.codec)
        return self.walk(_State(name, s))

    def walk(self, st) -> list:
        """The text of st.story into blocks, one segment of constant character properties at a time (st.run):
        plain runs are text and each control character runs its handler with its CP (story.cp_of its index: exact
        past surrogate pairs and pieces cut short). A story that does not end with a paragraph mark still ends its
        last paragraph. O(len(text) + (segments + controls) * log(pieces))."""
        story = st.story
        text, cp_of = story.text, story.cp_of
        on, drop, controls = self.on, self.drop, _CONTROL.finditer
        for i0, i1, st.run, st.seg in self.segments(story):
            if self.ctx.late():
                break
            pos = i0
            for m in controls(text, i0, i1):
                i = m.start()
                if i > pos:
                    self.text(st, text[pos:i])
                on.get(text[i], drop)(st, cp_of(i))
                pos = i + 1
            if pos < i1:
                self.text(st, text[pos:i1])
        self.para_end(st, cp_of(len(text)), True)
        return st.out

    # ---- inline scopes
    @staticmethod
    def live(st) -> bool:
        """Whether what comes now is shown: outside every field instruction and under the field depth cap."""
        return not st.codes and not st.over

    def add(self, st, inline):
        """An inline into the open scope under the segment's properties: vanished goes into a Hidden, one per CHPX
        run (as one w:r with w:vanish is in docx); deleted into a Hidden("deleted") and inserted into an Inserted
        that the change's next runs by the same author join (as one w:del or w:ins is)."""
        inl = st.frames[-1].inl
        run = st.run
        if run.deleted or run.vanish or run.inserted:
            if run.deleted:
                box = Hidden([], "deleted", self.rmark(run.rmark_del if run.rmark_del is not None else run.rmark))
            elif run.vanish:
                box = Hidden([])
            else:
                box = Inserted([], self.rmark(run.rmark))
            h = st.hid
            if inl and inl[-1] is h and type(h) is type(box) and getattr(h, "kind", "") == getattr(box, "kind", "") \
                    and h.author == box.author and (not run.vanish or run.deleted or st.hid_seg == st.seg):
                h.inlines.append(inline)
                return
            box.inlines.append(inline)
            inline = st.hid = box
            st.hid_seg = st.seg
        inl.append(inline)

    def text(self, st, s):
        """Shown text, or the instruction of the field it is in (up to MAX_INSTR units), or nothing past the depth
        cap or inside a field nested in an instruction. Surrogate pairs are joined here, as the Text is built; a
        bold run's text is Bold."""
        if st.over:
            return
        if st.codes:
            f = st.fields[-1]
            if not f.result and f.size < MAX_INSTR:
                s = s[:MAX_INSTR - f.size]
                f.instr.append(s)
                f.size += len(s)
            return
        t = Text(_joined(s))
        self.add(st, Bold([t]) if st.run.bold else t)

    def push(self, st, frame) -> bool:
        if len(st.frames) < limits.MAX_DEPTH:
            st.frames.append(frame)
            return True
        self.deep()
        return False

    def close_to(self, st, n):
        """Close scopes until n are open: a link with content becomes a Link in its parent; one whose content is
        all hidden or deleted gives its parent that content alone, so its URL never shows."""
        while len(st.frames) > n:
            f = st.frames.pop()
            if f.inl:
                parent = st.frames[-1].inl
                if f.kind == "link" and not all(isinstance(it, Hidden) for it in f.inl):
                    parent.append(Link(f.url, f.inl))
                else:
                    parent.extend(f.inl)

    # ---- control character handlers: (st, cp)
    def drop(self, st, cp):
        """A control character with no meaning here."""

    def para_end(self, st, cp, last=False):
        """A paragraph mark, a cell or row mark or a page or section break: the open paragraph becomes a block (see
        block()) that place() puts in the story or in a table cell, its lone equations (hancom.lone_equations) and
        extras (pictures) after it. An object a field still open names is placed first. A deleted paragraph mark
        (\\r) joins its paragraph, extras too, to the next one. `last` ends a story's last paragraph, whose properties
        are those of its last character's paragraph mark, and closes the tables still open."""
        story = st.story
        mark = "" if last else story.text[story.index_of(cp)]
        if mark == "\r" and st.run.deleted:
            return
        for f in st.fields:
            if f.obj is not None:
                self.objects.place(st, f.obj, None)
                f.obj = None
        self.close_to(st, 1)
        inl, extras = st.frames[0].inl, st.extras
        eqs = lone_equations(inl, st.eqs)
        if inl or extras or eqs or not last:
            p = self.para_props(cp - 1 if last else cp)
            block = self.block(p, inl)
            st.reset()
            self.place(st, p, mark, eqs + extras if block is None else [block, *eqs, *extras])
        if last:
            self.close_tables(st, 0)

    def block(self, p, inl):
        """A paragraph of properties p as a block: a Heading when its style is a built-in heading or its outline level
        is 0-8 and it shows text (a list number before its text), a ListItem when it is in a list, else a Para; None
        when it has no inlines. The list marker is taken even then, as Word numbers an empty list paragraph."""
        mark = self.lists.marker(p.ilfo, p.ilvl) if p.ilfo else None
        if not inl:
            return None
        level = self.styles.heading(p.istd) or (p.outline + 1 if p.outline < 9 else 0)
        if level and _shown(inl):
            if mark and mark != "-":
                inl.insert(0, Text(mark + " "))
            return Heading(level, inl)
        if mark:
            return ListItem(min(p.ilvl, doc_fib.LEVELS - 1), mark, inl)
        return Para(inl)

    def place(self, st, p, mark, blocks):
        """A paragraph's blocks into the story, or into the open cell of the table its depth puts it in: max(itap, 1)
        with sprmPFInTable, else 0. The tables deeper than that close and the missing ones open. At depth 1 a \\x07
        ends the cell and, with sprmPFTtp, the row (its TDefTable defining the row's cells); deeper, a mark with
        sprmPFInnerTableCell ends the cell and one with sprmPFInnerTtp the row. Past MAX_DEPTH, or when the tables it
        would open pass the document's TABLE_NODES, the paragraph stays a paragraph of the innermost open cell (of the
        story when none is open and no table may open), its marks ending nothing, and each overflowing subtree is
        counted once under depth. A \\x07 outside a table ends a paragraph only. O(1) a paragraph past the tables it
        opens."""
        depth = max(p.itap, 1) if p.in_table else 0
        tables = st.tables
        room = limits.TABLE_NODES - self.opened
        if depth > limits.MAX_DEPTH or depth - len(tables) > room:
            if not st.overflow:
                st.overflow = True
                self.deep()
            depth = max(len(tables), min(room, 1))
            row_end = cell_end = False
        else:
            st.overflow = False
            row_end = p.ttp or (depth > 1 and p.inner_row)
            cell_end = mark == "\x07" or (depth > 1 and p.inner_cell)
        self.close_tables(st, depth)
        if not depth:
            st.out.extend(blocks)
            return
        if self.slotted and any(type(b) is _Slot for b in blocks):
            st.held += [b for b in blocks if type(b) is _Slot]
            blocks = [b for b in blocks if type(b) is not _Slot]
        self.opened += max(depth - len(tables), 0)
        while len(tables) < depth:
            tables.append(_Table())
        t = tables[-1]
        t.cell.extend(blocks)
        if row_end:
            t.end_row(p.tdef)
        elif cell_end:
            t.end_cell()

    def close_tables(self, st, depth):
        """Close the tables deeper than `depth`, innermost first: each goes into the open cell of the table around it,
        the outermost into the story after the _Slots its paragraphs held. Damaged TDefTable operands are counted
        under styles."""
        while len(st.tables) > depth:
            table, bad = _table(st.tables.pop().finish())
            if bad:
                self.ctx.skipped["styles"] += bad
            if not st.tables and st.held:
                st.out.extend(st.held)
                st.held = []
            if table is not None:
                (st.tables[-1].cell if st.tables else st.out).append(table)

    def line_break(self, st, cp):
        if self.live(st):
            self.add(st, Break())

    def hyphen(self, st, cp):
        """A non-breaking hyphen."""
        self.text(st, "-")

    def note_ref(self, st, cp):
        """A footnote or endnote reference: the note whose PlcffndRef or PlcfendRef entry is this very CP. Any other
        \\x02 (a note's own number, at the start of its text) is dropped."""
        self.ref(st, self.note_at.get(cp))

    def comment_ref(self, st, cp):
        """A comment reference: the comment whose PlcfandRef entry is this very CP; any other \\x05 is dropped."""
        self.ref(st, self.comment_at.get(cp))

    def ref(self, st, nid):
        """A NoteRef to note `nid` while it has a slot, through add(): in vanished or deleted text it is in a Hidden
        and its note still follows, as the docx reader gives a w:footnoteReference in a w:vanish run or in w:del. In
        a field instruction it is dropped, as text there is."""
        if nid in self.doc.notes and self.live(st):
            self.add(st, NoteRef(nid))

    def field_begin(self, st, cp):
        """A field's instruction follows. Past MAX_DEPTH open fields the field, up to its end, is skipped and counted
        once under depth (the fields nested in it are not counted again)."""
        if st.over or len(st.fields) >= limits.MAX_DEPTH:
            if not st.over:
                self.deep()
            st.over += 1
            return
        st.fields.append(_Field())
        st.codes += 1

    def field_separator(self, st, cp):
        """The instruction ends and the result, which is shown, begins; a HYPERLINK to a URL makes it a link. A shown
        separator with fSpec and fOle2 (an EMBED or LINK field's, outside a header) names the field's object: its
        ObjLocation, else its PicLocation."""
        if st.over or not st.fields or st.fields[-1].result:
            return
        f = st.fields[-1]
        f.result = True
        st.codes -= 1
        run = st.run
        if run.ole and run.special and not st.codes and st.name not in _HEADER_STORIES:
            f.obj = run.obj if run.obj is not None else run.pic or 0
        url = "" if st.codes else hyperlink_url(_joined("".join(f.instr)))
        if url and self.push(st, _Frame("link", url)):
            f.frame = len(st.frames) - 1

    def field_end(self, st, cp):
        """The innermost field ends: its object, if no \\x01 of its result put it out, is placed, and its link, if its
        result opened one, closes. A stray end is dropped."""
        if st.over:
            st.over -= 1
            return
        if not st.fields:
            return
        f = st.fields.pop()
        if not f.result:
            st.codes -= 1
        if f.obj is not None:
            self.objects.place(st, f.obj, None)
        if f.frame is not None:
            self.close_to(st, f.frame)
        if f.form:
            self.text(st, f.form)

    def form(self, at) -> str:
        """What the form field data at `at` in the Data stream shows: a NilPICFAndBinData, its FFData after the
        header its cbHeader gives, read up to MAX_FORM bytes. "" when it is not there. Each place is read once,
        and the document reads limits.FORM_BYTES of them: past that a field is counted under `form`."""
        if at in self.forms:
            return self.forms[at]
        data = self.data_stream()
        if data is None or not 0 <= at <= len(data) - 6:
            return ""
        size, head = struct.unpack_from("<IH", data, at)
        ff = data[at + head:at + min(size, MAX_FORM)]
        if len(ff) > self.form_left:
            self.ctx.skipped["form"] += 1
            return ""
        self.form_left -= len(ff)
        self.forms[at] = form_data(ff)
        return self.forms[at]

    # ---- pictures (doc_pictures.py reads them)
    def picture(self, st, cp):
        """An inline picture: a \\x01 with fSpec, its PICF at its PicLocation in the Data stream (0, the CHP's default,
        without sprmCPicLocation). In the result of a field that names an object it is that object, the PICF its preview
        (none with fOle2, which Word sets when the \\x01 shares the separator's run); elsewhere a \\x01 with fOle2 is
        the object its ObjLocation, else PicLocation, names. The first one in a FORM field's instruction is the form
        field's data (form), not a picture; one in a header is not read (a header is a line of text, as in the docx
        reader). An inline drawing object without a picture is no loss."""
        run = st.run
        if run.special and st.codes == 1 and not st.over and st.fields and not st.fields[-1].result \
                and st.fields[-1].form is None:
            named = "".join(st.fields[-1].instr).lstrip()[:4].upper()
            st.fields[-1].form = self.form(run.pic or 0) if named in ("", "FORM") else ""
        if not run.special or st.name in _HEADER_STORIES or not self.live(st):
            return
        f = st.fields[-1] if st.fields else None
        if f is not None and f.obj is not None:
            oid, f.obj = f.obj, None
            self.objects.place(st, oid, None if run.ole else run.pic or 0)
            return
        if run.ole:
            self.objects.place(st, run.obj if run.obj is not None else run.pic or 0, None)
            return
        with self.ctx.guard("image"):
            hit = self.pictures.inline(run.pic or 0)
            if hit is not doc_pictures.NOT_PICTURE:
                self.put_image(st, hit)

    def drawn(self, st, cp):
        """A floating object: a \\x08 with fSpec in the main story, the pictures of the shape its FSPA in PlcSpaMom
        names (doc_pictures.Pictures.floating), each read under guard("image"), then a _Slot when a connector rule
        names that shape, else the shape's text box, hidden as the anchor's run (as the docx reader places
        w:txbxContent). MS-DOC gives the stories other than the main and header ones no PlcfSpa, so a \\x08 there
        is not resolved, and a header's is not read. A shape whose own text box placed an object whole (boxes, read
        first) draws nothing: its picture is that object's preview, which the object stands for."""
        if not st.run.special or st.name != "text" or not self.live(st):
            return
        spid = self.pictures.drawing().anchors.get(cp)
        pibs = []
        if spid not in self.previewed:
            with self.ctx.guard("image"):
                pibs = self.pictures.floating(cp)
        for pib in pibs:
            with self.ctx.guard("image"):
                self.put_image(st, self.pictures.stored(pib))
        if spid is not None and spid in self.linked():
            st.extras.append(_Slot(spid))
            self.slotted = True
        elif spid in self.textboxes:
            hidden = "deleted" if st.run.deleted else "hidden" if st.run.vanish else ""
            for b in self.textboxes.pop(spid):
                if hidden and b.hidden != "deleted":
                    b.hidden = hidden
                st.extras.append(b)

    def linked(self) -> set:
        """The spids the main drawing's connector rules name, 0 (no shape) left out; read once, with self.glue."""
        if self.glue is None:
            self.glue = {}
            for a, b, c in self.pictures.drawing().rules:
                self.glue.setdefault(c, (a, b))
                self.ends.update((a, b, c))
            self.ends.discard(0)
        return self.ends

    def put_image(self, st, data):
        """A picture into st.extras, hidden as its run is: deleted, else vanished. It is counted under image instead
        when it could not be read, when Assets would not keep its bytes (under 16, or no kind images.sniff knows), or
        past IMAGE_BYTES placed, every copy counted."""
        if data is None or len(data) < 16 or images.sniff(data) is None:
            self.ctx.skipped["image"] += 1
            return
        self.image_bytes += len(data)
        if self.image_bytes > IMAGE_BYTES:
            self.ctx.skipped["image"] += 1
            return
        run = st.run
        st.extras.append(Image(data, hidden="deleted" if run.deleted else "hidden" if run.vanish else "",
                                codepage=doc_fib.codepage(self.lid)))


def parse(path, ctx) -> Doc:
    from . import wpd
    with open(path, "rb") as f:
        head = f.read(wpd.WP42_PROBE + 1)  # one byte more than the 4.2 check scans, so it knows the file goes on
    if head.startswith(_ZIP):  # a Word or OpenDocument package saved as .doc
        return zip_route.parse(path, ctx)
    if head[:16].removeprefix(_BOM).lstrip(b" \t\r\n\x0b\x0c\x00").startswith(_RTF):  # RTF saved as .doc
        # rtf.parse sends a compound-file or zip head to cfb_route or zip_route, never back to rtf: the heads differ, no
        # loop
        from . import rtf
        return rtf.parse(path, ctx)
    if head.startswith(b"\xffWPC"):  # a WordPerfect file saved as .doc
        return wpd.parse(path, ctx)
    if not is_cfb(head):
        if wpd.is_wp42(head):  # a WordPerfect 4.2 file, which has no head of its own
            return wpd.parse(path, ctx)
        raise ReadError("damaged", "not a Word document")
    with Compound(path) as cf:
        other = cfb_route.route(cf, "doc", "no WordDocument stream")
        if other is None:
            vba.compound(cf, ctx, "Macros/")
            return read_compound(cf, ctx)
    return cfb_route.parse(other, path, ctx)  # another format's compound file named .doc


def read_compound(cf, ctx) -> Doc:
    """The Doc of the open compound file `cf` (any object with exists, size, read and names by stream name) that
    holds a WordDocument stream, under one inflate budget."""
    return _Reader(cf, ctx, flate.Budget()).run()

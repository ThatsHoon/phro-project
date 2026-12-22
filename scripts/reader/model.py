"""The document model every format parser emits and the Markdown renderer reads.

Parsers never write Markdown. Every block and inline accepts a keyword-only
`hidden`: empty, or the reason it is hidden ("hidden" or "deleted"). A tracked deletion is a Hidden of kind
"deleted", a tracked insertion an Inserted (shown); each carries its author, "" when the format names none.
"""
import collections
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from typing import Union

from . import limits
from .limits import ReadError


def _hid():
    return field(default="", kw_only=True)


# inlines
@dataclass
class Text:
    text: str
    hidden: str = _hid()


@dataclass
class Bold:
    inlines: list
    hidden: str = _hid()


@dataclass
class Link:
    url: str
    inlines: list
    hidden: str = _hid()


@dataclass
class NoteRef:
    id: str
    hidden: str = _hid()


@dataclass
class Math:
    tex: str
    hidden: str = _hid()


@dataclass
class Break:
    hidden: str = _hid()


@dataclass
class Hidden:
    inlines: list
    kind: str = "hidden"
    author: str = ""
    hidden: str = _hid()


@dataclass
class Inserted:
    inlines: list
    author: str = ""
    hidden: str = _hid()


Inline = Union[Text, Bold, Link, NoteRef, Math, Break, Hidden, Inserted]


# blocks
@dataclass
class Heading:
    level: int
    inlines: list
    hidden: str = _hid()


@dataclass
class Para:
    inlines: list
    hidden: str = _hid()


@dataclass
class ListItem:
    level: int
    marker: str
    inlines: list
    hidden: str = _hid()


@dataclass
class Cell:
    blocks: list
    rowspan: int = 1
    colspan: int = 1
    header: bool = False
    lead: tuple = (0, 0)  # rows and columns of its merged region before it: hidden ones a sheet moved it past


@dataclass
class Table:
    rows: list  # list[list[Cell]], origin cells only
    caption: str = ""
    hidden_rows: frozenset = frozenset()
    hidden_cols: frozenset = frozenset()
    hidden: str = _hid()
    origin: str = ""  # a sheet table's top-left cell (A1), the base of its addresses; "" off a sheet
    source: tuple = ()  # a workbook chart's data: the sheet's name, then (r1, c1, r2, c2) of its charts.data_block


@dataclass
class Image:
    data: bytes
    alt: str = ""
    hidden: str = _hid()
    codepage: str = ""  # the 8-bit code page of the document's text, for metafile fonts with DEFAULT_CHARSET
    page: int = 0  # the TIFF page drawn, from 0 (a lone TIFF file gives one block a page; a document's, the first)
    ocr: str = ""  # "page": an image whose text OCR or the page's own text gave (or OCR could not), never OCRed


@dataclass
class Equation:
    tex: str
    display: bool = True
    hidden: str = _hid()


@dataclass
class Quote:
    blocks: list
    hidden: str = _hid()


@dataclass
class Code:
    text: str
    lang: str = ""
    hidden: str = _hid()


@dataclass
class Section:
    kind: str  # slide | sheet | chapter | page | table | query | master | repeated
    title: str = ""
    number: int | None = None
    blocks: list = field(default_factory=list)
    notes: list = field(default_factory=list)
    hidden: str = _hid()
    comments: list = field(default_factory=list)  # Para, one per comment, shown after the notes


Block = Union[Heading, Para, ListItem, Table, Image, Equation, Quote, Code, Section]


@dataclass
class Doc:
    title: str = ""
    meta: dict = field(default_factory=dict)
    blocks: list = field(default_factory=list)
    notes: dict = field(default_factory=dict)
    marks: dict = field(default_factory=dict)  # note id -> the number the document prints, when it is more than digits
    headers: list = field(default_factory=list)
    footers: list = field(default_factory=list)
    warnings: list = field(default_factory=list)


class Context:
    """Passed to every parse(): collects warnings and isolates per-part failures.

    `vba` holds (name, kind, source) of the VBA modules read (containers.vba), `vba_modules` how many modules were
    opened (VBA_MODULES) and `vba_bytes` the bytes decompressed for them (VBA_BYTES). `scripts` holds (name, kind,
    source, file extension) of the document's other scripts read (hancom.scripts, odf.macros), `script_files` and
    `script_bytes` what the OpenDocument ones charged (script_room). `embedded` is the document's
    embedded.Objects, made by embedded.of. `notes` holds the notes of embedded workbooks, key -> blocks, which
    reader.parse adds to Doc.notes. `stop` is the `clock()` time the read may run to (reader.convert sets it), None
    for no limit."""

    def __init__(self):
        self.warnings: list[str] = []
        self.skipped: collections.Counter = collections.Counter()
        self.stop = None
        self.clock = time.monotonic
        self.name = ""
        self.vba: list = []
        self.vba_modules = 0
        self.vba_bytes = 0
        self.scripts: list = []
        self.script_files = 0
        self.script_bytes = 0
        self.embedded = None
        self.notes: dict = {}

    def script_room(self, n: int) -> bool:
        """Whether one more macro file of `n` bytes fits the document's SCRIPT_FILES and SCRIPT_BYTES, charged to
        them when it does."""
        if self.script_files >= limits.SCRIPT_FILES or self.script_bytes + n > limits.SCRIPT_BYTES:
            return False
        self.script_files += 1
        self.script_bytes += n
        return True

    def late(self) -> bool:
        """Whether the read's time is over. A format asks before each row, record, page or part, stops reading at
        a yes and keeps what it read; the first yes is counted in skipped["time"]."""
        if self.stop is None:
            return False
        if not self.skipped["time"]:
            if self.clock() < self.stop:
                return False
            self.skipped["time"] = 1
        return True

    @contextmanager
    def guard(self, kind: str):
        try:
            yield
        except ReadError:
            raise
        except Exception:
            self.skipped[kind] += 1
            if self.skipped[kind] == 1:
                self.warnings.append(f"{kind}: skipped damaged part")

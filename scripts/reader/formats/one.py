"""OneNote sections (.one), read from the revision store (containers.onestore) as Microsoft's [MS-ONE] describes
its objects. A section lists its page series and each series its pages, each page an object space: its title (the
text a level 1 heading, a subpage's one level deeper; its date and time a line under it) and its outlines, read top
to bottom by where they sit. An outline holds outline elements, nested by indent: each element's rich text is a
paragraph, a heading for an h1 to h6 paragraph style, a quote for blockquote and cite, code for code, or a list item
when the element names a list node (numbered as MS-ONE 2.3.20 says, from 1 for each list format at an indent level
of an outline); its other content is tables, images (their alt text, or the text OneNote recognized in them) and
embedded files, read as mail attachments are. Bold runs, hidden runs and hyperlinks are kept, the note tags of a
paragraph ("To Do", done or not) lead it."""
import mimetypes
import re
import struct
from pathlib import Path

from .. import html as xhtml
from .. import limits, text
from ..containers import onestore
from ..limits import ReadError
from . import mail
from ..model import Bold, Break, Cell, Code, Doc, Heading, Hidden, Image, Link, ListItem, Para, Quote, Table, Text

SECTION, PAGE_SERIES, PAGE, TITLE = 0x60007, 0x60008, 0x6000B, 0x6002C
OUTLINE, ELEMENT, RICH_TEXT, GROUP = 0x6000C, 0x6000D, 0x6000E, 0x60019
IMAGE, TABLE, ROW, CELL, EMBEDDED = 0x60011, 0x60022, 0x60023, 0x60024, 0x60035
CHILDREN, CONTENT, LIST_NODES, STRUCTURE = 0x24001C20, 0x24001C1F, 0x24001C26, 0x24001D5F
PAGE_SPACES, NAMES = 0x2C001D63, (0x1C00349B, 0x1C001D69)
PAGE_LEVEL, CACHED_TITLE = 0x14001DFF, 0x1C001CF3
UNICODE, ASCII, LANGUAGE = 0x1C001C22, 0x1C003498, 0x10001CFE
TEXT_2007 = 0x1C001C40  # OneNote 2007's 8-bit paragraph text, in its language's code page as ASCII is
RUN_INDEX, RUN_FORMAT, STYLE, STYLE_ID = 0x1C001E12, 0x24001E13, 0x2000342C, 0x1C00345A
BOLD, HYPERLINK, HIDDEN = 0x08001C04, 0x08001E14, 0x08001E16
IS_TITLE_TEXT = 0x08001CB4
LIST_FORMAT, LIST_RESTART = 0x1C001C1A, 0x14001CB7
PICTURE, IMAGE_ALT, IMAGE_URL = 0x20001C3F, 0x1C001E58, 0x1C001E20
FILE, FILE_NAME = 0x20001D9B, 0x1C001D9C
TAGS, TAG_DEFINITION, TAG_LABEL, TAG_STATUS = 0x40003489, 0x20003488, 0x1C003468, 0x10003470
OFFSET_X, OFFSET_Y = 0x14001C14, 0x14001C15
HEADINGS = {f"h{n}": n for n in range(1, 7)}
QUOTES, CODE = frozenset({"blockquote", "cite"}), "code"
NUMBERING = "�"
LINK_MARK = re.compile('﷟HYPERLINK "([^"]*)"')
LINE_BREAKS = re.compile(r"\r\n?|[\n\v  ]")
DROPPED = dict.fromkeys(map(ord, "￼﷟\x00"))
MAX_TITLE = 300


def _string(v) -> str:
    if not isinstance(v, bytes):
        return ""
    return v[:len(v) & ~1].decode("utf-16-le", "replace").split("\0", 1)[0]


def _float(v):
    return struct.unpack("<f", struct.pack("<I", v))[0] if isinstance(v, int) else None


def _roman(n) -> str:
    out = ""
    for value, mark in ((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc"), (50, "l"),
                        (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")):
        while n >= value:
            out, n = out + mark, n - value
    return out


def _letters(n) -> str:
    out = ""
    while n > 0:
        n, r = divmod(n - 1, 26)
        out = chr(97 + r) + out
    return out


def number(n, nfc) -> str:
    """`n` as the MSONFC numbering format `nfc` writes it ([MS-OSHARED] 2.2.1.3): 1 and 2 roman, 3 and 4 letters,
    anything else decimal."""
    if nfc in (1, 2):
        s = _roman(n)
    elif nfc in (3, 4):
        s = _letters(n)
    else:
        return str(n)
    return s.upper() if nfc in (1, 3) else s


class Section:
    def __init__(self, spaces, ctx):
        self.spaces, self.ctx, self.image_bytes = spaces, ctx, 0
        self.objects, self.open = {}, set()

    def get(self, ref):
        return self.objects.get(ref) if isinstance(ref, tuple) else None

    def kids(self, obj, prop=CHILDREN) -> list:
        refs = obj.props.get(prop) if obj is not None else None
        return [o for o in (self.get(r) for r in refs or ()) if o is not None]

    def run(self, root, name) -> Doc:
        space = self.spaces[root]
        self.objects = space.objects
        section = self.get(space.roots.get(1))
        if section is None or section.jcid != SECTION:
            raise ReadError("damaged", "OneNote: no section object")
        title = next((s for s in (_string(section.props.get(p)) for p in NAMES) if s.strip()), name)
        doc = Doc(title=" ".join(title.split())[:MAX_TITLE])
        for series in self.kids(section):
            if series.jcid != PAGE_SERIES:
                continue
            for osid in series.props.get(PAGE_SPACES) or ():
                if osid in self.spaces:
                    if self.ctx.late():
                        return doc
                    doc.blocks.extend(self.page(self.spaces[osid]))
        return doc

    def page(self, space) -> list:
        self.objects = space.objects
        manifest = self.get(space.roots.get(1))
        meta = self.get(space.roots.get(2))
        page = next((o for o in self.kids(manifest, CONTENT) if o.jcid == PAGE), None)
        if page is None:
            return []
        level = meta.props.get(PAGE_LEVEL) if meta is not None else None
        level = min(max(level if isinstance(level, int) else 1, 1), 6)
        title, when = [], []
        for t in self.kids(page, STRUCTURE):
            if t.jcid != TITLE:
                continue
            for outline in self.kids(t):
                for el in self.elements(outline):
                    for c in self.kids(el, CONTENT):
                        if c.jcid == RICH_TEXT:
                            (title if c.props.get(IS_TITLE_TEXT) or not title and not when else when).append(c)
        head = self.join(title) or ([Text(s)] if (s := _string(meta.props.get(CACHED_TITLE)).strip()) else [])
        out = [Heading(level, head or [Text("Untitled page")])]
        if when:
            out.append(Para(self.join(when, " ")))
        for o in self.placed(self.kids(page)):
            out.extend(self.block(o, level, 0))
        return out

    def join(self, texts, sep="") -> list:
        out = []
        for t in texts:
            inl = self.rich(t)
            if inl and out and sep:
                out.append(Text(sep))
            out.extend(inl)
        return out

    def placed(self, objs) -> list:
        at = [(_float(o.props.get(OFFSET_Y)), _float(o.props.get(OFFSET_X))) for o in objs]
        if all(y is not None and x is not None for y, x in at):
            return [o for _, o in sorted(zip(at, objs), key=lambda p: p[0])]
        return objs

    def elements(self, obj, depth=0):
        """The outline elements under an outline or outline group, groups opened."""
        for k in self.kids(obj):
            if k.jcid == GROUP and depth < limits.MAX_DEPTH:
                yield from self.elements(k, depth + 1)
            elif k.jcid == ELEMENT:
                yield k

    def block(self, o, level, depth) -> list:
        if id(o) in self.open or depth > limits.MAX_DEPTH:
            self.ctx.skipped["depth"] += 1
            return []
        self.open.add(id(o))
        try:
            if o.jcid in (OUTLINE, GROUP):
                return self.outline(o, level, depth)
            if o.jcid == IMAGE:
                return self.image(o)
            if o.jcid == TABLE:
                return self.table(o, level, depth)
            if o.jcid == EMBEDDED:
                return self.attachment(o)
            if o.jcid == RICH_TEXT:
                return self.paragraph(o, level, depth, None)
            if o.jcid == ELEMENT:
                return self.element(o, level, depth, {}, 0)
            self.ctx.skipped["shape"] += 1
            return []
        finally:
            self.open.discard(id(o))

    def outline(self, o, level, depth) -> list:
        out, counts = [], {}
        for el in self.elements(o):
            out.extend(self.element(el, level, depth, counts, 0))
        return out

    def element(self, el, level, depth, counts, indent) -> list:
        if id(el) in self.open or indent > limits.MAX_DEPTH:
            self.ctx.skipped["depth"] += 1
            return []
        self.open.add(id(el))
        try:
            marker = self.marker(el, counts, indent)
            out = []
            for c in self.kids(el, CONTENT):
                if c.jcid == RICH_TEXT and marker is not None:
                    out.extend(self.paragraph(c, level, indent, marker))
                    marker = None
                else:
                    out.extend(self.block(c, level, depth + 1))
            for k in self.kids(el):
                if k.jcid == ELEMENT:
                    out.extend(self.element(k, level, depth + 1, counts, indent + 1))
            return out
        finally:
            self.open.discard(id(el))

    def marker(self, el, counts, indent):
        node = next(iter(self.kids(el, LIST_NODES)), None)
        if node is None:
            return None
        raw = node.props.get(LIST_FORMAT)
        fmt = raw[:len(raw) & ~1].decode("utf-16-le", "replace") if isinstance(raw, bytes) else ""
        fmt = fmt[1:1 + ord(fmt[0])] if fmt else ""
        at = fmt.find(NUMBERING)
        if at < 0:
            return "-"
        key = (indent, fmt)
        restart = node.props.get(LIST_RESTART)
        n = counts[key] = restart if isinstance(restart, int) and 0 < restart < 1 << 31 else counts.get(key, 0) + 1
        nfc = ord(fmt[at + 1]) if at + 1 < len(fmt) else 0
        s = (fmt[:at] + number(n, nfc) + fmt[at + 2:]).strip()
        return s if s.endswith(".") or s.endswith(")") else s + "."

    def paragraph(self, t, level, indent, marker) -> list:
        inl = self.tags(t) + self.rich(t)
        if not inl:
            return []
        if marker is not None:
            return [ListItem(indent, marker, inl)]
        style = _string(self.get(t.props.get(STYLE)).props.get(STYLE_ID)) if self.get(t.props.get(STYLE)) else ""
        style = style.strip().lower()
        if style in HEADINGS:
            return [Heading(min(level + HEADINGS[style], 6), inl)]
        if style == CODE:
            return [Code("".join(x.text if type(x) is Text else "\n" if type(x) is Break else _plain(x)
                                 for x in inl))]
        if style in QUOTES:
            return [Quote([Para(inl)])]
        return [Para(inl)]

    def tags(self, t) -> list:
        out = []
        for state in t.props.get(TAGS) or ():
            if not isinstance(state, dict):
                continue
            d = self.get(state.get(TAG_DEFINITION))
            label = " ".join(_string(d.props.get(TAG_LABEL)).split()) if d is not None else ""
            status = state.get(TAG_STATUS)
            done = isinstance(status, int) and status & 1
            if label:
                out.append(Text(f"[{label}{': done' if done else ''}] "))
        return out

    def rich(self, t) -> list:
        """The inlines of a rich text paragraph, run by run."""
        raw, lid = t.props.get(UNICODE), t.props.get(LANGUAGE)
        if isinstance(raw, bytes):
            raw = raw[:len(raw) & ~1]
            if raw.endswith(b"\0\0"):
                raw = raw[:-2]
            cut = lambda a, b: raw[2 * a:2 * b].decode("utf-16-le", "replace")
            size = len(raw) // 2
        elif isinstance(eight := t.props.get(ASCII, t.props.get(TEXT_2007)), bytes):
            s = text.decode_8bit(eight, lid if isinstance(lid, int) else 0x409)
            cut, size = (lambda a, b: s[a:b]), len(s)
        else:
            return []
        index = t.props.get(RUN_INDEX)
        ends = list(struct.unpack_from(f"<{len(index) // 4}I", index)) if isinstance(index, bytes) else []
        ends = [min(e, size) for e in ends] + [size]
        formats = self.kids(t, RUN_FORMAT)
        out, url, start = [], None, 0
        for k, end in enumerate(ends):
            piece = cut(start, max(start, end))
            start = max(start, end)
            fmt = formats[k].props if k < len(formats) else {}
            if fmt.get(HYPERLINK):
                m = LINK_MARK.search(piece)
                if m:
                    url, piece = m.group(1), piece[:m.start()] + piece[m.end():]
            else:
                url = None
            inl = _lines(piece.translate(DROPPED))
            if not inl:
                continue
            if fmt.get(BOLD):
                inl = [Bold(inl)]
            if url:
                inl = [Link(url, inl)]
            if fmt.get(HIDDEN):
                inl = [Hidden(inl)]
            out.extend(inl)
        return _merge(out)

    def table(self, o, level, depth) -> Table | list:
        rows = []
        for r in self.kids(o):
            if r.jcid != ROW:
                continue
            row = []
            for c in self.kids(r):
                if c.jcid != CELL:
                    continue
                blocks = []
                for el in self.kids(c):
                    if el.jcid == ELEMENT:
                        blocks.extend(self.element(el, level, depth + 1, {}, 0))
                row.append(Cell(blocks))
            if row:
                rows.append(row[:limits.GRID_COLS])
        return [Table(rows)] if rows else []

    def file(self, o, prop):
        f = self.get(o.props.get(prop))
        return (f.data, f.ext) if f is not None and f.data is not None else (None, "")

    def image(self, o) -> list:
        data, _ = self.file(o, PICTURE)
        alt = " ".join(_string(o.props.get(IMAGE_ALT)).split())
        seen = " ".join(_string(o.props.get(UNICODE)).split())
        out = []
        if data:
            self.image_bytes += len(data)
        if not data or self.image_bytes > limits.IMAGE_BYTES:
            self.ctx.skipped["image"] += 1
        else:
            out.append(Image(data, (alt or seen)[:xhtml.MAX_ALT]))
        if seen and seen != (alt or seen) or seen and not out:
            out.append(Para([Text(seen)]))
        url = _string(o.props.get(IMAGE_URL)).strip()
        if url:
            out.append(Para([Link(url, [Text(url)])]))
        return out

    def attachment(self, o) -> list:
        data, ext = self.file(o, FILE)
        name = " ".join(_string(o.props.get(FILE_NAME)).split()) or f"file{ext}"
        kind = mimetypes.guess_type(name)[0] or "application/octet-stream"
        out = []
        mail.Mail(self.ctx).attach(name, kind, data, len(data) if data is not None else None, out,
                                   lambda: (data or b"").decode("utf-8", "replace"))
        return out


def _plain(x) -> str:
    return "".join(_plain(k) if not isinstance(k, Text) else k.text for k in getattr(x, "inlines", []))


def _lines(s) -> list:
    out = []
    for i, part in enumerate(LINE_BREAKS.split(s)):
        if i:
            out.append(Break())
        if part:
            out.append(Text(part))
    return out


def _merge(inl) -> list:
    out = []
    for x in inl:
        if type(x) is Text and out and type(out[-1]) is Text:
            out[-1] = Text(out[-1].text + x.text)
        else:
            out.append(x)
    while out and type(out[-1]) is Break:
        out.pop()
    return out


def parse(path, ctx) -> Doc:
    path = Path(path)
    root, spaces = onestore.read(path.read_bytes())
    return Section(spaces, ctx).run(root, path.stem)

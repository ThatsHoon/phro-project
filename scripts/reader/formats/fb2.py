"""FictionBook 2 (.fb2; .fbz, a zip holding one .fb2), the XML book format of the gribuser.ru schema
(FictionBook.xsd). The description's title-info gives the title and properties line (authors, translators, series,
genre, language, date, keywords; publish-info's publisher, year and ISBN), its annotation a quote and its cover the
first picture. The first body is the book: its title a level 1 heading, each section's title a heading one level
deeper than its parent's, epigraphs, citations and poems quotes, subtitles lines, tables tables and pictures the
binaries they name. A body named "notes" or "comments" holds the notes: a link to one of its sections is a footnote,
its title (the note's number) left out."""
import base64
import binascii
import re
from pathlib import Path

from .. import html as xhtml
from .. import limits
from ..containers.zipx import Package, attr, kids, local, parse_xml_ns
from ..limits import ReadError
from ..model import Bold, Cell, Doc, Heading, Image, Link, NoteRef, Para, Quote, Table, Text

ROOT = re.compile(rb"<(?:[\w.-]+:)?FictionBook[\s>]")
NOTES = frozenset({"notes", "comments"})
QUOTES = frozenset({"epigraph", "cite", "annotation"})
EXTERNAL = re.compile(r"(?i)(?:https?|ftp|mailto):")
SPACE = re.compile(r"\s+")
MARKER = re.compile(r"[\s\[\](){}*†‡\d]*")  # a note link's text that only numbers or marks it
MAX_TITLE = 300
INFO = (("translator", "translator"),)
FACTS = (("genre", "genre"), ("lang", "language"), ("date", "date"), ("keywords", "keywords"))
PUBLISH = (("publisher", "publisher"), ("year", "year"), ("isbn", "isbn"))


def one(s) -> str:
    return " ".join(s.split())


def words(el) -> str:
    return one("".join(el.itertext())) if el is not None else ""


def person(el) -> str:
    name = " ".join(w for w in (words(c) for t in ("first-name", "middle-name", "last-name")
                                for c in kids(el, t)) if w)
    return name or " ".join(words(c) for c in kids(el, "nickname"))


def child(el, name):
    return next(iter(kids(el, name)), None) if el is not None else None


def starts(head: bytes) -> bool:
    """Whether the first bytes of a file name a FictionBook root element."""
    return bool(ROOT.search(head))


def book_bytes(data: bytes) -> bytes:
    """The FictionBook XML of a .fb2 or .fbz: the file itself, or the first .fb2 member of a zip."""
    if data[:4] != b"PK\x03\x04":
        return data
    with Package(data) as pkg:
        name = next((n for n in pkg.names if n.lower().endswith(".fb2")), None)
        if name is None:
            raise ReadError("damaged", "no .fb2 in the zip")
        return pkg.read(name)


class Book:
    def __init__(self, root, ctx):
        self.ctx, self.notes, self.used, self.image_bytes = ctx, {}, [], 0
        self.binaries = {attr(b, "id"): b for b in kids(root, "binary") if attr(b, "id")}

    def run(self, root) -> Doc:
        desc = child(root, "description")
        info = child(desc, "title-info")
        doc = Doc(title=xhtml.book_title(words(child(info, "book-title")), MAX_TITLE))
        doc.meta["properties"] = [p for p in self.properties(info, child(desc, "publish-info")) if p[1]]
        if not doc.meta["properties"]:
            del doc.meta["properties"]
        bodies = kids(root, "body")
        for body in bodies:
            if (attr(body, "name") or "").lower() in NOTES:
                for s in kids(body, "section"):
                    if attr(s, "id"):
                        self.notes[attr(s, "id")] = s
        for el in kids(child(info, "coverpage"), "image") if info is not None else ():
            self.picture(el, doc.blocks)
        annotation = child(info, "annotation")
        if annotation is not None:
            self.block(annotation, doc.blocks, 1, 0)
        for body in bodies:
            if (attr(body, "name") or "").lower() not in NOTES:
                self.section(body, doc.blocks, 1, 0)
        for key in self.used:
            doc.notes[key] = self.note(self.notes[key])
        self.ctx.skipped["note"] += len(self.notes) - len(self.used)
        return doc

    def properties(self, info, publish):
        if info is None:
            return []
        out = [("author", ", ".join(p for p in map(person, kids(info, "author")) if p))]
        out += [(label, ", ".join(p for p in map(person, kids(info, tag)) if p)) for tag, label in INFO]
        series = [one(f"{attr(s, 'name') or ''} {attr(s, 'number') or ''}") for s in kids(info, "sequence")]
        out.append(("series", ", ".join(s for s in series if s)))
        out += [(label, ", ".join(w for w in map(words, kids(info, tag)) if w)) for tag, label in FACTS]
        if publish is not None:
            out += [(label, words(child(publish, tag))) for tag, label in PUBLISH]
        return out

    def note(self, section) -> list:
        out = []
        for el in section:
            if local(el.tag) != "title":
                self.block(el, out, 6, 1)
        return out

    def section(self, el, out, level, depth):
        """The blocks of a body or section: its title a heading at `level`, its sections one level deeper."""
        if depth > limits.MAX_DEPTH:
            self.ctx.skipped["depth"] += 1
            return
        for k in el:
            t = local(k.tag)
            if t == "title":
                inl = self.title(k)
                if inl:
                    out.append(Heading(min(level, 6), inl))
            elif t == "section":
                self.section(k, out, level + 1, depth + 1)
            else:
                self.block(k, out, level, depth + 1)

    def title(self, el) -> list:
        inl = []
        for p in kids(el, "p"):
            got = self.inlines(p, 0)
            if got and inl:
                inl.append(Text(" "))
            inl += got
        return inl

    def block(self, el, out, level, depth):
        if depth > limits.MAX_DEPTH:
            self.ctx.skipped["depth"] += 1
            return
        t = local(el.tag)
        if t in ("p", "subtitle", "text-author", "v"):
            inl = self.inlines(el, depth)
            if inl:
                out.append(Para(inl))
        elif t in QUOTES:
            inner = []
            for k in el:
                self.block(k, inner, level, depth + 1)
            if inner:
                out.append(Quote(inner))
        elif t == "poem":
            inner = []
            for k in el:
                kt = local(k.tag)
                if kt == "title":
                    if inl := self.title(k):
                        inner.append(Para([Bold(inl)]))
                elif kt == "stanza":
                    self.stanza(k, inner, depth + 1)
                else:
                    self.block(k, inner, level, depth + 1)
            if inner:
                out.append(Quote(inner))
        elif t == "stanza":
            self.stanza(el, out, depth + 1)
        elif t == "image":
            self.picture(el, out)
        elif t == "table":
            self.table(el, out, depth)
        elif t == "section":
            self.section(el, out, level + 1, depth + 1)
        elif t == "title":
            if inl := self.title(el):
                out.append(Para([Bold(inl)]))

    def stanza(self, el, out, depth):
        """A stanza as one paragraph of its lines; its title and subtitle as lines of their own before it."""
        lines = []
        for k in el:
            t = local(k.tag)
            if t == "v":
                lines.append(self.inlines(k, depth))
            elif t in ("title", "subtitle"):
                self.block(k, out, 6, depth)
        lines = [x for x in lines if x]
        if lines:
            inl = list(lines[0])
            for x in lines[1:]:
                inl += [Text("\n")] + x
            out.append(Para(inl))

    def table(self, el, out, depth):
        rows = []
        for tr in kids(el, "tr"):
            row = []
            for c in tr:
                if local(c.tag) in ("td", "th"):
                    inl = self.inlines(c, depth)
                    row.append(Cell([Para(inl)] if inl else [], _span(c, "rowspan"), _span(c, "colspan"),
                                    local(c.tag) == "th"))
            if row:
                rows.append(row)
        if rows:
            out.append(Table(rows))

    def inlines(self, el, depth) -> list:
        out = []
        if el.text:
            out.append(Text(el.text))
        for k in el:
            if depth > limits.MAX_DEPTH:
                self.ctx.skipped["depth"] += 1
                break
            t = local(k.tag)
            if t == "strong":
                out.append(Bold(self.inlines(k, depth + 1)))
            elif t == "a":
                out += self.anchor(k, depth)
            elif t == "image":
                self.ctx.skipped["image"] += 1
            else:
                out += self.inlines(k, depth + 1)
            if k.tail:
                out.append(Text(k.tail))
        return _merge(out)

    def anchor(self, k, depth) -> list:
        href = (attr(k, "href") or "").strip()
        inner = self.inlines(k, depth + 1)
        if href.startswith("#") and href[1:] in self.notes:
            key = href[1:]
            if key not in self.used:
                self.used.append(key)
            marker = MARKER.fullmatch("".join(x.text for x in inner if type(x) is Text)) and all(
                type(x) is Text for x in inner)
            return ([] if marker else inner) + [NoteRef(key)]
        if EXTERNAL.match(href):
            return [Link(re.sub(r"[\s()<>]", lambda x: "%%%02X" % ord(x.group()), href[:xhtml.MAX_URL]), inner)]
        return inner

    def picture(self, el, out):
        href = (attr(el, "href") or "").strip()
        b = self.binaries.get(href[1:]) if href.startswith("#") else None
        data = None
        if b is not None:
            try:
                data = base64.b64decode("".join((b.text or "").split()), validate=True)
            except (binascii.Error, ValueError):
                data = None
        if data:
            self.image_bytes += len(data)
        if not data or self.image_bytes > limits.IMAGE_BYTES:
            self.ctx.skipped["image"] += 1
            return
        out.append(Image(data, one(attr(el, "alt") or attr(el, "title") or "")[:xhtml.MAX_ALT]))


def _span(c, name) -> int:
    try:
        return max(1, min(int(attr(c, name) or 1), limits.GRID_COLS))
    except ValueError:
        return 1


def _merge(inl) -> list:
    out = []
    for x in inl:
        if type(x) is Text:
            x = Text(SPACE.sub(" ", x.text))
        if type(x) is Text and out and type(out[-1]) is Text:
            out[-1] = Text(out[-1].text + x.text)
        else:
            out.append(x)
    if out and type(out[0]) is Text:
        out[0] = Text(out[0].text.lstrip())
    if out and type(out[-1]) is Text:
        out[-1] = Text(out[-1].text.rstrip())
    return [x for x in out if not (type(x) is Text and not x.text)]


def parse(path, ctx) -> Doc:
    data = book_bytes(Path(path).read_bytes())
    if not starts(data[:4096]):
        raise ReadError("damaged", "not a FictionBook")
    root = parse_xml_ns(data, xhtml.MAX_NODES)[0]
    if local(root.tag) != "FictionBook":
        raise ReadError("damaged", "not a FictionBook")
    return Book(root, ctx).run(root)

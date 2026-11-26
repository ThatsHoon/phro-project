"""Compiled HTML Help (.chm) to the document model: one chapter per page, in the order of the table of contents (the
.hhc sitemap #SYSTEM names, else the file's one .hhc), then the pages the table leaves out. The table's entries mark
headings in their pages as an EPUB's do; an entry with no page of its own is a heading between the chapters."""
import posixpath
import re
import struct
from unicodedata import normalize
from urllib.parse import unquote

from .. import html as xhtml
from .. import limits, text
from ..containers import chm
from ..limits import ReadError
from ..model import Doc, Heading, Text
from . import epub

TEXT_FILES = (".htm", ".html", ".xhtml", ".hhc", ".hhk", ".css", ".txt")
PAGES = (".htm", ".html", ".xhtml")
SYSTEM_NAMES = ("#", "$", "::")
_ITS = re.compile(r"(?i)(?:mk:@msitstore:|ms-its:|its:)(.*?)::(.*)")


class _Files:
    """The help file as epub._Book reads a package. A text file that declares no encoding and is not UTF-8 is in the
    ANSI code page of the file's locale, and is recoded to UTF-8 here."""

    def __init__(self, help_, encoding):
        self.help, self.encoding = help_, encoding

    def has(self, name) -> bool:
        return self.help.has(name)

    def read(self, name) -> bytes:
        data = self.help.read(name)
        if name.lower().endswith(TEXT_FILES) and not xhtml.declared(data):
            try:
                data.decode("utf-8")
            except UnicodeDecodeError:
                data = data.decode(self.encoding, "replace").encode("utf-8")
        return data


def system(data: bytes) -> dict:
    """{code: data} of the #SYSTEM file's records (0 contents file, 2 default topic, 3 title, 4 locale)."""
    out, at = {}, 4
    while at + 4 <= len(data):
        code, size = struct.unpack_from("<HH", data, at)
        out.setdefault(code, data[at + 4:at + 4 + size])
        at += 4 + size
    return out


def _string(raw: bytes, encoding) -> str:
    return normalize("NFC", raw.split(b"\0", 1)[0].decode(encoding, "replace")).strip()


class _Help(epub._Book):
    def __init__(self, help_, ctx, name=""):
        self.help = help_
        info = system(help_.read("#SYSTEM")) if help_.has("#SYSTEM") else {}
        lcid = struct.unpack_from("<I", info[4])[0] if len(info.get(4, b"")) >= 4 else help_.language
        self.encoding = text.codepage(lcid & 0xFFFF)
        self.info = info
        self.own = {name.lower(), _string(info.get(6, b""), self.encoding).lower() + ".chm"} - {"", ".chm"}
        super().__init__(_Files(help_, self.encoding), ctx)

    def canonical(self, name):
        found = self.help.files.get(name.lstrip("/").lower())
        return found[0] if found else None

    def page(self, local):
        """The file a table-of-contents entry's Local names, when this help file holds it."""
        m = _ITS.fullmatch(local)
        if m:
            if posixpath.basename(m.group(1).replace("\\", "/")).lower() not in self.own:
                return None
            local = m.group(2)
        part = epub._inside("", local.lstrip("/"))
        return self.canonical(part) if part else None

    def contents(self):
        named = _string(self.info.get(0, b""), self.encoding)
        if named and self.help.has(named):
            return self.canonical(named)
        return next((n for n in self.help.names if n.lower().endswith(".hhc")), None)

    def entries(self, name) -> list:
        """[(depth, label, local)] of a sitemap's text/sitemap objects, in order; depth counts the lists around."""
        root = xhtml.tree(self.pkg.read(name))
        stack, out = [(root, -1)], []
        while stack and len(out) < limits.TOC_ITEMS:
            n, depth = stack.pop()
            if n.tag == "object":
                if n.attrs.get("type", "").lower() == "text/sitemap":
                    params = {}
                    for p in n.children:
                        if isinstance(p, xhtml.Node) and p.tag == "param":
                            params.setdefault(p.attrs.get("name", "").lower(), p.attrs.get("value", ""))
                    label = " ".join(params.get("name", "").split())[:epub.MAX_TITLE]
                    out.append((max(depth, 0), label, params.get("local", "").strip()))
                continue
            depth += n.tag == "ul"
            stack.extend((c, depth) for c in reversed(n.children) if isinstance(c, xhtml.Node))
        return out

    def order(self) -> list:
        """The pages and page-less headings, in reading order: Heading blocks and page names."""
        items, seen = [], set()
        hhc = self.contents()
        entries = []
        if hhc is not None:
            try:
                entries = self.entries(hhc)
            except ReadError as e:
                if e.kind not in ("damaged", "too_large"):
                    raise
                self.warn("toc", "the table of contents could not be read; its headings are not marked")
        for depth, label, local in entries:
            part = self.page(local) if local else None
            if part is None:
                if label:
                    items.append(Heading(min(depth + 1, 6), [Text(label)]))
                continue
            if label:
                frag = unquote(local.partition("#")[2]) or None
                self.targets.setdefault(part, []).append((frag, depth, label))
            if part.lower() not in seen:
                seen.add(part.lower())
                items.append(part)
        for name in self.help.names:
            if name.lower().endswith(PAGES) and not name.startswith(SYSTEM_NAMES) and name.lower() not in seen:
                seen.add(name.lower())
                items.append(name)
        return items

    def run(self) -> Doc:
        doc = Doc()
        doc.title = xhtml.book_title(_string(self.info.get(3, b""), self.encoding), epub.MAX_TITLE)
        number = 0
        for item in self.order():
            if self.ctx.late():
                break
            if isinstance(item, Heading):
                doc.blocks.append(item)
                continue
            number += 1
            self.add(doc, item, number)
        if not any(not isinstance(b, Heading) for b in doc.blocks):
            raise ReadError("damaged", "no readable page")
        return self.finish(doc)


def parse(path, ctx) -> Doc:
    with open(path, "rb") as f:
        data = f.read()
    return _Help(chm.Chm(data, ctx.late), ctx, posixpath.basename(str(path).replace("\\", "/"))).run()

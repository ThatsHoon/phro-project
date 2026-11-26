"""Visio 2003-2010 XML drawing (.vdx; .vsx stencil, .vtx template; DatadiagramML, the
http://schemas.microsoft.com/visio/2003/core schema): one VisioDocument file read the way vsdx reads a package. Each
page's and master's shapes are rewritten into the vsdx form before vsdx._Reader reads them: a cell vsdx reads (CELLS),
an element named for it inside a section element (XForm, XForm1D, Line, Misc ...), becomes a Cell N= V= F=; the
Prop, User and Hyperlink rows become the rows of a Property, User or Hyperlink Section, named by NameU (else Name,
else ID); each Geom a Geometry Section of its vertex rows. Text keeps its cp, pp, tp and fld markers. A ForeignData
picture is its base64 data, the masters are those of the Masters element, the style sheets those of StyleSheets, the
VBA project the base64 VBProjectData, and the title DocumentProperties' Title."""
import base64
import binascii
import re
import xml.etree.ElementTree as ET
from pathlib import Path

from . import vsdx
from ..containers import vba
from ..containers.zipx import attr, kids, local, parse_xml_ns
from ..limits import ReadError
from ..model import Doc, Image

ROOT = re.compile(rb"<(?:[\w.-]+:)?VisioDocument[\s>]")
ROWS = {"Prop": "Property", "User": "User", "Hyperlink": "Hyperlink"}
KEPT = frozenset({"Text", "ForeignData"})
MAX_TITLE = 300


def starts(head: bytes) -> bool:
    """Whether the first bytes of a file name a VisioDocument root element."""
    return bool(ROOT.search(head))


def _cell(parent, el):
    c = ET.SubElement(parent, "Cell", N=local(el.tag), V=el.text or "")
    if attr(el, "F") is not None:
        c.set("F", attr(el, "F"))


def _sheet(el) -> ET.Element:
    """A shape or style sheet in the vsdx form, without its sub-shapes."""
    new = ET.Element(local(el.tag), {local(k): v for k, v in el.attrib.items()})
    sections = {}
    for k in el:
        t = local(k.tag)
        if t in KEPT:
            new.append(k)
        elif t in ROWS:
            sec = sections.get(t)
            if sec is None:
                sec = sections[t] = ET.SubElement(new, "Section", N=ROWS[t])
            row = ET.SubElement(sec, "Row", N=attr(k, "NameU") or attr(k, "Name") or attr(k, "ID") or "")
            if attr(k, "Del") is not None:
                row.set("Del", attr(k, "Del"))
            for c in k:
                _cell(row, c)
        elif t == "Geom":
            if "Geom" not in sections:
                sec = sections["Geom"] = ET.SubElement(new, "Section", N="Geometry")
                for r in k:
                    if local(r.tag) in vsdx._VERTICES:
                        row = ET.SubElement(sec, "Row", T=local(r.tag), IX=attr(r, "IX") or "")
                        if attr(r, "Del") is not None:
                            row.set("Del", attr(r, "Del"))
                        for c in r:
                            _cell(row, c)
        elif t != "Shapes":
            for c in k:
                if local(c.tag) in vsdx.CELLS:
                    _cell(new, c)
    return new


def _shapes(src) -> ET.Element:
    """The Shapes element `src` in the vsdx form, sub-shapes and all, walked without recursion."""
    top = ET.Element("Shapes")
    stack = [(src, top)]
    while stack:
        el, out = stack.pop()
        for s in kids(el, "Shape"):
            new = _sheet(s)
            out.append(new)
            sub = vsdx._kid(s, "Shapes")
            if sub is not None:
                stack.append((sub, ET.SubElement(new, "Shapes")))
    return top


def _contents(el, tag) -> ET.Element:
    """A Page or Master as the root of a vsdx page or master part: its shapes and its Connects."""
    root = ET.Element(tag)
    shapes = vsdx._kid(el, "Shapes")
    if shapes is not None:
        root.append(_shapes(shapes))
    connects = vsdx._kid(el, "Connects")
    if connects is not None:
        root.append(connects)
    return root


def _decoded(el):
    try:
        return base64.b64decode("".join((el.text or "").split()), validate=True) if el is not None else None
    except (binascii.Error, ValueError):
        return None


class _Vdx(vsdx._Reader):
    def __init__(self, root, ctx):
        super().__init__(None, ctx)
        self.root = root
        self.master_els = {}

    def run(self) -> Doc:
        root = self.root
        ctx = self.ctx
        props = vsdx._kid(root, "DocumentProperties")
        title = vsdx._kid(props, "Title") if props is not None else None
        doc = Doc(title=" ".join("".join(title.itertext()).split())[:MAX_TITLE] if title is not None else "")
        data = vsdx._kid(root, "VBProjectData")
        if data is not None:
            ctx.vba += vba.project(_decoded(data), ctx)
        pages = vsdx._kid(root, "Pages")
        entries = kids(pages, "Page") if pages is not None else []
        meta = []
        for number, entry in enumerate(entries, 1):
            if ctx.late():
                break
            name = (attr(entry, "Name") or attr(entry, "NameU") or str(number)).strip()[:vsdx.MAX_TITLE]
            with ctx.guard("page"):
                sec = self.page_of(_contents(entry, "PageContents"), name)
                doc.blocks.append(sec)
                meta.append((attr(entry, "ID"), vsdx._on(attr(entry, "Background")), attr(entry, "BackPage"), sec))
        if entries and not doc.blocks:
            raise ReadError("damaged", "no readable page")
        vsdx._backgrounds(meta)
        return doc

    def style_root(self):
        sheets = vsdx._kid(self.root, "StyleSheets")
        root = ET.Element("Document")
        if sheets is not None:
            ET.SubElement(root, "StyleSheets").extend(_sheet(s) for s in kids(sheets, "StyleSheet"))
        return root

    def master_index(self) -> dict:
        masters = vsdx._kid(self.root, "Masters")
        out = {}
        for m in kids(masters, "Master") if masters is not None else ():
            mid = attr(m, "ID")
            if mid is not None and mid not in out:
                out[mid] = mid
                self.master_els[mid] = m
                self.master_names[mid] = attr(m, "NameU") or ""
        return out

    def load_master(self, part):
        """vsdx's index of one master, its shapes rewritten into the vsdx form once."""
        root = _contents(self.master_els[part], "MasterContents")
        shapes = vsdx._kid(root, "Shapes")
        top = kids(shapes, "Shape") if shapes is not None else []
        by_id, stack = {}, list(top)
        while stack:
            el = stack.pop()
            sid = attr(el, "ID")
            if sid is not None and sid not in by_id:
                by_id[sid] = el
            sub = vsdx._kid(el, "Shapes")
            if sub is not None:
                stack.extend(kids(sub, "Shape"))
        return by_id, (top[0] if top else None)

    def picture(self, el):
        fd = vsdx._kid(el, "ForeignData")
        if fd is None:
            return []
        data = _decoded(fd)
        if data:
            self.image_bytes += len(data)
        if not data or self.image_bytes > vsdx.IMAGE_BYTES:
            self.ctx.skipped["image"] += 1
            return []
        return [Image(data)]


def parse(path, ctx) -> Doc:
    data = Path(path).read_bytes()
    if not starts(data[:4096]):
        raise ReadError("damaged", "not a Visio XML drawing")
    root = parse_xml_ns(data)[0]
    if local(root.tag) != "VisioDocument":
        raise ReadError("damaged", "not a Visio XML drawing")
    return _Vdx(root, ctx).run()

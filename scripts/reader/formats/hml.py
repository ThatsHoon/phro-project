"""Hangul's document as one XML file (.hml, HWPML 2.x) to the document model.

HWPX came out of this format: the same parts under other names, so the elements are renamed to hwpx's and read by
`hwpx._Reader`. What differs is moved: an object's caption and comment sit in its SHAPEOBJECT, a hyperlink's address is
an attribute, and the pictures are base64 in the file's tail, deflated when Compress is true, one per BINITEM, which a
picture names by its place in the list. Lines and connectors are not read as a diagram, and master pages are counted.
Names and attributes follow Hancom's published HWPML description (한글 문서 파일 형식 3.0/HWPML).
본 제품은 한글과컴퓨터의 한글 문서 파일(.hwp) 공개 문서를 참고하여 개발하였습니다.
"""
import base64
import binascii
import re
import zlib
from pathlib import Path
from xml.etree import ElementTree as ET

from .. import limits
from ..containers.zipx import attr, local, parse_xml
from ..limits import ReadError
from ..model import Doc
from . import hancom_heads
from .hwpx import _Header, _Reader

_HEAD = re.compile(rb"<HWPML[\s>]")
_DECLARED = re.compile(rb"^\s*<\?xml[^>]*encoding=[\"'](?:ks_c_5601-1987|euc-kr|cp949|ms949)[\"'][^>]*\?>", re.I)
_NAMES = {"P": "p", "TEXT": "run", "CHAR": "t", "TAB": "tab", "LINEBREAK": "lineBreak", "NBSPACE": "nbSpace",
          "FWSPACE": "fwSpace", "TABLE": "tbl", "ROW": "tr", "CELL": "tc", "PARALIST": "subList", "PICTURE": "pic",
          "IMAGE": "img", "EQUATION": "equation", "SCRIPT": "script", "FOOTNOTE": "footNote", "ENDNOTE": "endNote",
          "HEADER": "header", "FOOTER": "footer", "HIDDENCOMMENT": "hiddenComment", "FIELDBEGIN": "fieldBegin",
          "FIELDEND": "fieldEnd", "DRAWTEXT": "drawText", "CAPTION": "caption", "SHAPECOMMENT": "shapeComment",
          "TEXTART": "textart", "OLE": "ole", "DUTMAL": "dutmal", "MAINTEXT": "mainText", "SUBTEXT": "subText",
          "CONTAINER": "container", "SECDEF": "secPr", "LEFTBORDER": "leftBorder", "RIGHTBORDER": "rightBorder",
          "TOPBORDER": "topBorder", "BOTTOMBORDER": "bottomBorder", "PARASHAPE": "paraPr", "STYLE": "style",
          "NUMBERING": "numbering", "PARAHEAD": "paraHead", "BORDERFILL": "borderFill", "CHARSHAPE": "charPr", "BOLD": "bold"}
_ATTRS = {"ParaShape": "paraPrIDRef", "Style": "styleIDRef", "CharShape": "charPrIDRef", "BorderFill": "borderFillIDRef",
          "BinItem": "binaryItemIDRef", "Id": "id", "Name": "name", "Type": "type", "Level": "level", "Start": "start",
          "NumFormat": "numFormat", "Height": "height", "InstId": "id", "Text": "text", "OutlineShape": "outlineShapeIDRef",
          "Number": "number", "Dirty": "dirty"}


def starts(head: bytes) -> bool:
    """Whether a file's first bytes are an HWPML document's."""
    return bool(_HEAD.search(head.replace(b"\0", b"")))


def _add(parent, name, attrs):
    return ET.SubElement(parent, name, {k: v for k, v in attrs.items() if v is not None})


def _renamed(el, into, skipped):
    """`el`'s children added to `into` under hwpx's names and shapes, without recursion: a file may nest without end."""
    stack = [(el, into)]
    while stack:
        src, out = stack.pop()
        out.text = src.text
        for c in src:
            name = local(c.tag)
            if name == "MASTERPAGE":
                skipped["master_page"] += 1
                continue
            new = _add(out, _NAMES.get(name, name.lower() if name == "SHAPEOBJECT" else "x"), {_ATTRS.get(k, k): v for k, v in c.attrib.items()})
            new.tail = c.tail
            if name == "PARASHAPE":
                kind = (attr(c, "HeadingType") or "None").upper()
                _add(new, "heading", {"type": kind, "idRef": attr(c, "Heading") or "0", "level": attr(c, "Level")})
            elif name == "CELL":
                new.set("header", "1" if (attr(c, "Header") or "").lower() == "true" else "0")
                _add(new, "cellAddr", {"rowAddr": attr(c, "RowAddr"), "colAddr": attr(c, "ColAddr")})
                _add(new, "cellSpan", {"rowSpan": attr(c, "RowSpan"), "colSpan": attr(c, "ColSpan")})
            elif name == "FIELDBEGIN":
                new.set("type", re.sub(r"(?<=[a-z])(?=[A-Z])", "_", attr(c, "Type") or "").upper().replace("CLICKHERE", "CLICK_HERE"))
                _add(new, "stringParam", {"name": "Command"}).text = attr(c, "Command")
                continue
            stack.append((c, new))
    for parent in list(into.iter()):
        for shape in [c for c in parent if c.tag == "shapeobject"]:
            parent.extend([c for c in shape if c.tag in ("caption", "shapeComment")])
            parent.remove(shape)


class _HmlReader(_Reader):
    def __init__(self, root, ctx):
        super().__init__(None, ctx)
        self.root = root
        self.data = {attr(b, "Id"): b for b in root.iter() if local(b.tag) == "BINDATA"}
        items = [b for b in root.iter() if local(b.tag) == "BINITEM"]
        self.images = {str(i): attr(b, "BinData") for i, b in enumerate(items, 1)}

    def find(self, href):
        return href if href in self.data else None

    def part_bytes(self, href, kind):
        if href in self.cache:
            return self.cache[href]
        el, data = self.data.get(href), None
        if el is not None:
            try:
                data = base64.b64decode("".join((el.text or "").split()))
                if (attr(el, "Compress") or "").lower() == "true":
                    inflate = zlib.decompressobj(-15)
                    data = inflate.decompress(data, limits.IMAGE_BYTES + 1)
                if len(data) > limits.IMAGE_BYTES:
                    data = None
            except (binascii.Error, ValueError, zlib.error):
                data = None
        if data is None:
            self.ctx.skipped[kind] += 1
        self.cache[href] = data
        return data

    def run(self):
        top = {local(c.tag): c for c in self.root}
        head = ET.Element("head")
        if "HEAD" in top:
            _renamed(top["HEAD"], head, self.ctx.skipped)
            title = next((e.text for e in top["HEAD"].iter() if local(e.tag) == "TITLE"), None)
            self.doc.title = " ".join((title or "").split())
        self.hdr = _Header(head)
        sections = [s for s in top.get("BODY", ()) if local(s.tag) == "SECTION"]
        if local(self.root.tag) != "HWPML" or not sections:
            raise ReadError("damaged", "not an HWPML document")
        for section in sections:
            if self.ctx.late():
                break
            with self.ctx.guard("section"):
                body = ET.Element("sec")
                _renamed(section, body, self.ctx.skipped)
                self.doc.blocks.extend(self.blocks(body, 0, False))
        hancom_heads.find(self.doc.blocks, self.looks, self.inner)
        return self.doc


def parse(path, ctx) -> Doc:
    """`path`, an HWPML file; one that is a hwp or hwpx document under this name goes to its own parser."""
    data = Path(path).read_bytes()
    if data[:4] == b"PK\x03\x04":
        from . import hwpx
        return hwpx.parse(path, ctx)
    from . import hwp
    if hwp.binary(data[:32]):
        return hwp.parse(path, ctx)
    if m := _DECLARED.match(data):
        data = data[m.end():].decode("cp949", "replace").encode("utf-8")
    return _HmlReader(parse_xml(data), ctx).run()

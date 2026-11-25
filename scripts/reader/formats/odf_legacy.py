"""OpenOffice.org 1.x XML (sxw, its template stw, a global document sxg, sxc and stc, sxi and sti, sxd and std, a
formula sxm), the format OpenDocument grew out of: odf reads it once each part is rewritten into OpenDocument's
vocabulary (`opendocument`). A part whose root is in the 1.x office namespace (http://openoffice.org/2000/office) is
rewritten in place and its root moved into OpenDocument's office namespace, so a part is rewritten once however
often it is handed over; any other root (an OpenDocument part, a formula's MathML) is left as it is. The other
elements keep their namespaces, odf matching names by their local part. office:body holds what it held in the
office:spreadsheet, office:presentation or office:chart its root's office:class names; under any other class
(drawing, text, text-global, online-text) or none, in an office:drawing when it holds pages, else an office:text. A
heading's text:level (1 when it has none) is its text:outline-level, text:tab-stop a text:tab, text:ordered-list and
text:unordered-list a text:list, table:sub-table a table:table, a footnote or endnote a text:note of that note class
whose footnote-body or endnote-body is its note-body, and meta:keywords the meta:keyword elements it holds. A
comment's office:author and office:create-date, and a change's office:chg-author and office:chg-date-time (in an
office:change-info), become dc:creator and dc:date. A chart style's style:properties are its style:chart-properties.
An image, text box, object, OLE object, applet, plugin or floating frame (1.x has no draw:frame) is put in a frame
that takes a copy of its attributes (position, size, name, anchor, class, id), its svg:desc and svg:title and its
place in the text; an image's or object's link into the package loses the `#` 1.x starts it with."""
import xml.etree.ElementTree as ET

_OOO = "http://openoffice.org/2000/"
OFFICE, STYLE, TEXT, TABLE, DRAW, META = ("{" + _OOO + n + "}" for n in ("office", "style", "text", "table", "drawing",
                                                                         "meta"))
SVG = "{http://www.w3.org/2000/svg}"
DC = "{http://purl.org/dc/elements/1.1/}"
XLINK = "{http://www.w3.org/1999/xlink}"
DONE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
KEYWORDS = META + "keywords"
_TAGS = {TEXT + "tab-stop": TEXT + "tab", TEXT + "ordered-list": TEXT + "list", TEXT + "unordered-list": TEXT + "list",
         TEXT + "footnote-body": TEXT + "note-body", TEXT + "endnote-body": TEXT + "note-body",
         TABLE + "sub-table": TABLE + "table"}
_NOTES = {TEXT + "footnote": "footnote", TEXT + "endnote": "endnote"}
_CHANGES = {TEXT + "insertion", TEXT + "deletion", TEXT + "format-change"}
_FRAMED = {DRAW + n for n in ("image", "text-box", "object", "object-ole", "applet", "plugin", "floating-frame")}
_LINKED = {DRAW + "image", DRAW + "object", DRAW + "object-ole"}
_KINDS = frozenset({"spreadsheet", "presentation", "chart"})


def opendocument(root):
    """`root` rewritten in place into OpenDocument's vocabulary when it is a 1.x part; any other root (or None) as it
    is."""
    if root is None or not root.tag.startswith(OFFICE):
        return root
    root.tag = DONE + root.tag[len(OFFICE):]
    for el in list(root.iter()):
        if any(c.tag in _FRAMED or c.tag == KEYWORDS for c in el):
            el[:] = [k for c in el
                     for k in (list(c) if c.tag == KEYWORDS else [_framed(c)] if c.tag in _FRAMED else [c])]
        _rewrite(el, root)
    return root


def _framed(shape):
    fr = ET.Element(DRAW + "frame", shape.attrib)
    fr.tail, shape.tail = shape.tail, None
    fr.append(shape)
    for k in [k for k in shape if k.tag in (SVG + "desc", SVG + "title")]:
        shape.remove(k)
        fr.append(k)
    return fr


def _dated(el, who, when, into):
    for key, tag in ((when, "date"), (who, "creator")):
        v = el.attrib.pop(key, None)
        if v is not None:
            sub = ET.Element(DC + tag)
            sub.text = v
            into.insert(0, sub)


def _rewrite(el, root):
    t = el.tag
    if t in _TAGS:
        el.tag = _TAGS[t]
    elif t in _NOTES:
        el.tag = TEXT + "note"
        el.set(TEXT + "note-class", _NOTES[t])
    elif t == TEXT + "h":
        el.set(TEXT + "outline-level", el.attrib.pop(TEXT + "level", "1"))
    elif t == OFFICE + "annotation":
        _dated(el, OFFICE + "author", OFFICE + "create-date", el)
    elif t in _CHANGES:
        info = ET.Element(OFFICE + "change-info")
        _dated(el, OFFICE + "chg-author", OFFICE + "chg-date-time", info)
        el.insert(0, info)
    elif t in _LINKED:
        href = el.get(XLINK + "href") or ""
        if href.startswith("#"):
            el.set(XLINK + "href", href[1:])
    elif t == STYLE + "style" and el.get(STYLE + "family") == "chart":
        for c in el:
            if c.tag == STYLE + "properties":
                c.tag = STYLE + "chart-properties"
    elif t == OFFICE + "body":
        kind = root.get(OFFICE + "class")
        if kind not in _KINDS:
            kind = "drawing" if any(c.tag == DRAW + "page" for c in el) else "text"
        box = ET.Element(OFFICE + kind)
        box.extend(list(el))
        el[:] = [box]

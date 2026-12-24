"""HWPX (Hancom Office, zip + XML) to the document model. Elements match by local name.

A section holding an `hp:connectLine` or `hp:line` reads its drawing objects as `hancom.Obj` for `hancom.diagrams`:
keyed by `instid`, else `id`; a connect line glued by `hp:startPt` and `hp:endPt` `@subjectIDRef` (`0` is not glue)
with its arrowheads from `@type`, a line by its line shape's head and tail styles; boxes in HWPUNIT from `hp:offset`
inside an `hp:container`, and at top level from `hp:pos` only when it is relative to the paper or page, sized by
`hp:sz`, else `hp:curSz`. The element and attribute names follow kordoc's `src/hwp5/to-hwpx/shapes.ts` (MIT).
"""
import fnmatch
import re
import struct
from itertools import groupby

from .. import diagram, embedded, limits
from ..charts import chart_table
from ..containers.cfb import is_cfb
from ..containers.zipx import Package, attr, first, kids, local, parse_xml, resolve
from ..limits import ReadError
from ..model import Bold, Break, Cell, Doc, Image, NoteRef, Para, Table, Text
from . import hancom_heads
from .hancom import (
    CAPTIONS, Frame, Obj, Scopes, State, alt_text, button, cut_command, diagrams, flat, heading_level, lone_equations,
    next_marker, outline_marker, paragraph, place, plain, scripts, style_name_level,
)
from .hancom_chars import SHAPES, overlapped, shown
from .hwp_chart import Items
from .word_fields import comment_note

HPF = "Contents/content.hpf"
_MIME = "application/hwp+zip"
_CASE_NS = {"http://www.hancom.co.kr/hwpml/2016/paragraph", "http://www.hancom.co.kr/hwpml/2016/ooxmlchart"}
_BORDERS = ("leftBorder", "rightBorder", "topBorder", "bottomBorder")
_OBJECTS = frozenset(("rect", "ellipse", "arc", "polygon", "curve", "line", "connectLine", "container", "textart",
                      "pic"))
_EDGES = ("connectLine", "line")
_PAGE = ("PAPER", "PAGE")
_ARROWS = {"_NOARROW": (False, False), "_ONEWAY": (False, True), "_BOTH": (True, True)}  # connectLine@type endings
_STATES = {"CHECKED": 1, "INDETERMINATE": 2}
_BUTTONS = ("checkBtn", "radioBtn")
_LISTS = ("comboBox", "listBox")


def _pick(sw):
    """The branch of an hp:switch to read: the case for a namespace this reader knows, else the default."""
    for c in kids(sw, "case"):
        if attr(c, "required-namespace") in _CASE_NS:
            return c
    d = kids(sw, "default")
    return d[0] if d else None


def _heading(para_pr):
    """A paraPr's hh:heading, read through an hp:switch as the body is; None without one."""
    for c in para_pr:
        n = local(c.tag)
        if n == "heading":
            return c
        if n == "switch" and (chosen := _pick(c)) is not None and (h := _heading(chosen)) is not None:
            return h
    return None


def _int(s, default=0):
    try:
        return int(s)
    except (TypeError, ValueError):
        return default


def _kid(el, name):
    return next((c for c in el if local(c.tag) == name), None)


def _unit(s):
    """A HWPUNIT attribute, or None; one written as an unsigned 32-bit number reads as the signed one it is."""
    v = _int(s, None)
    return v - 2 ** 32 if v is not None and 2 ** 31 <= v < 2 ** 32 else v


def _id(el, name):
    """An id attribute, or None when absent, blank or 0."""
    v = (attr(el, name) or "").strip() if el is not None else ""
    return v if v not in ("", "0") else None


def _origin(el, inner):
    """The object's top left in its parent's frame: hp:offset in a container, hp:pos at top level when relative to
    the paper or page; else None."""
    if inner:
        at = _kid(el, "offset")
        xy = (attr(at, "x"), attr(at, "y")) if at is not None else (None, None)
    else:
        pos = _kid(el, "pos")
        if pos is None or any((attr(pos, a) or "").upper() not in _PAGE for a in ("vertRelTo", "horzRelTo")):
            return None
        xy = attr(pos, "horzOffset"), attr(pos, "vertOffset")
    x, y = (_unit(v) for v in xy)
    return None if x is None or y is None else (x, y)


def _size(el):
    """(width, height) from hp:sz, else hp:curSz, where an axis written 0 is hp:orgSz's."""
    sz = _kid(el, "sz")
    if sz is not None:
        return _unit(attr(sz, "width")), _unit(attr(sz, "height"))
    cur, org = _kid(el, "curSz"), _kid(el, "orgSz")
    out = []
    for a in ("width", "height"):
        v = _unit(attr(cur, a)) if cur is not None else None
        out.append(v if v or org is None else _unit(attr(org, a)))
    return tuple(out)


def _point(origin, pt):
    """A connector end: its own box origin plus the point's x, y; None when either is unknown."""
    if origin is None or pt is None:
        return None
    dx, dy = _unit(attr(pt, "x")), _unit(attr(pt, "y"))
    return None if dx is None or dy is None else (origin[0] + dx, origin[1] + dy)


def _arrows(el) -> tuple:
    """(start, end) arrowheads: a connect line's from its @type, else the line shape's head and tail styles (NORMAL
    is none); None where neither says."""
    kind = (attr(el, "type") or "").upper() if local(el.tag) == "connectLine" else ""
    for end, arrows in _ARROWS.items():
        if kind.endswith(end):
            return arrows
    ls = _kid(el, "lineShape")
    styles = (attr(ls, "headStyle"), attr(ls, "tailStyle")) if ls is not None else (None, None)
    return tuple(None if v is None else v.strip().upper() not in ("", "NORMAL") for v in styles)


def _obj(el, inner, blocks, kids) -> Obj:
    """A drawing object with its geometry in its parent's frame (a container's, when inner)."""
    n = local(el.tag)
    origin, (w, h) = _origin(el, inner), _size(el)
    box = origin + (origin[0] + w, origin[1] + h) if origin and w is not None and h is not None else None
    edge = None
    if n in _EDGES:
        start, end = _kid(el, "startPt"), _kid(el, "endPt")
        glue = (_id(start, "subjectIDRef"), _id(end, "subjectIDRef")) if n == "connectLine" else (None, None)
        edge = glue + (_point(origin, start), _point(origin, end), _arrows(el), n == "line")
    return Obj(_id(el, "instid") or _id(el, "id"), blocks, kids, n == "container", "circle" if n == "ellipse" else "",
               box, edge)


class _Header:
    """Lookup tables from Contents/header.xml."""

    def __init__(self, root):
        self.para, self.style, self.numbering, self.plain, self.bold = {}, {}, {}, {}, set()
        self.size = {}
        if root is None:
            return
        for el in root.iter():
            name, eid = local(el.tag), attr(el, "id")
            if eid is None:
                continue
            if name == "paraPr":
                h = _heading(el)
                self.para[eid] = ((attr(h, "type", "NONE").upper(), attr(h, "idRef", "0"), _int(attr(h, "level")))
                                  if h is not None else ("NONE", "0", 0))
            elif name == "style":
                self.style[eid] = (attr(el, "name", "").strip(), attr(el, "paraPrIDRef"))
            elif name == "numbering":
                self.numbering[eid] = {
                    _int(attr(ph, "level")): ((ph.text or "").strip(), (attr(ph, "numFormat") or "DIGIT").upper(),
                                              _int(attr(ph, "start"), 1))
                    for ph in kids(el, "paraHead")}
            elif name == "borderFill":
                types = [attr(b[0], "type", "") for n in _BORDERS if (b := kids(el, n))]
                self.plain[eid] = len(types) == 4 and all(t.upper() == "NONE" for t in types)
            elif name == "charPr":
                self.size[eid] = _int(attr(el, "height"))
                if kids(el, "bold"):
                    self.bold.add(eid)


class _Reader(Scopes):
    def __init__(self, pkg, ctx):
        self.pkg, self.ctx = pkg, ctx
        self.doc = Doc()
        self.hdr = _Header(None)
        self.images = {}
        self.counts = {"fn": 0, "en": 0, "cm": 0}
        self.numbers = {}
        self.outline = None
        self.cache = {}
        self.masters = {}  # a master page part -> (the pages it is for, its text until a section prints it)
        self.charts = {}  # a chart part's name -> (its table or None, the table's cells)
        self.looks, self.inner = [], {}  # hancom.Scopes.saw
        self.opened = 0  # tables opened so far (TABLE_NODES)
        self.image_bytes = 0  # picture bytes placed so far, copies counted (IMAGE_BYTES)
        self.items = Items(ctx)  # the OLE items read so far
        self.start_numbers({})
        self.margins = False  # walking a header or footer, whose pictures and charts are skipped
        self.budget = diagram.ConnectionBudget(ctx)  # the document's edges, shared by every section's diagrams
        self.collect = False  # reading drawing objects as hancom.Obj: in a section with a line, not in a sub-list
        self.grouped = False  # reading the objects a container holds

    # ---- package
    def find(self, href):
        for cand in (resolve("x", href or ""), resolve(HPF, href or "")):
            if href and self.pkg.has(cand):
                return cand
        return None

    def part_bytes(self, href, kind):
        name = self.find(href)
        if name is None:
            self.ctx.skipped[kind] += 1
            return None
        if name not in self.cache:
            try:
                self.cache[name] = self.pkg.read(name)
            except ReadError as e:
                if e.kind not in ("damaged", "too_large"):  # an image or object over a limit is skipped
                    raise
                self.ctx.skipped[kind] += 1
                self.cache[name] = None
        return self.cache[name]

    def run(self):
        pkg = self.pkg
        mime = pkg.read("mimetype").decode("utf-8", "replace").strip() if pkg.has("mimetype") else ""
        if mime != _MIME and not pkg.has(HPF):
            raise ReadError("damaged", "not a hwpx package")
        if pkg.has("META-INF/manifest.xml") and b"encryption-data" in pkg.read("META-INF/manifest.xml").lower():
            raise ReadError("encrypted")
        items = []
        if pkg.has(HPF):
            root = pkg.xml(HPF)
            items = [(attr(i, "id"), attr(i, "href", "")) for i in root.iter() if local(i.tag) == "item"]
        self.images = {i: h for i, h in items if i}
        hrefs = [h for _, h in items if "section" in h.lower() and h.lower().endswith(".xml")]
        names = []
        for h in hrefs:
            n = self.find(h)
            if n is None:
                self.ctx.skipped["section"] += 1
            elif n not in names:
                names.append(n)
        if not hrefs:
            names = sorted((n for n in pkg.names if fnmatch.fnmatch(n.lower(), "contents/section*.xml")),
                           key=lambda n: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", n.lower())])
        if pkg.has("Contents/header.xml"):
            try:
                head = pkg.xml("Contents/header.xml")
                self.hdr = _Header(head)
                self.first_numbers(first(head, "beginNum"))
            except ReadError as e:
                if e.kind != "damaged":
                    raise
                self.ctx.skipped["styles"] += 1  # header.xml holds the style and numbering tables
        good = 0
        for name in names:
            if self.ctx.late():
                break
            with self.ctx.guard("section"):
                self.holder = Scopes.holder
                try:
                    root = pkg.xml(name)
                except ReadError as e:
                    if e.kind != "damaged":
                        raise
                    self.ctx.skipped["section"] += 1
                    continue
                scoped = self.collect = any(local(e.tag) in _EDGES for e in root.iter())
                try:
                    blocks = self.blocks(root, 0, False)
                finally:
                    self.collect = False
                self.doc.blocks.extend(diagrams(self.ctx, self.budget, blocks) if scoped else blocks)
                good += 1
        if not good:
            raise ReadError("damaged", "no readable section")
        texts = []
        for key in ("headersc", "sourcesc"):
            href = self.images.get(key)
            name = self.find(href)
            data = None
            if name is not None and self.pkg.size(name) <= limits.SCRIPT_BYTES:
                data = self.part_bytes(href, "script")
            elif href is not None:
                self.ctx.skipped["script"] += 1
            texts.append("" if data is None else data.decode("utf-16-le", "replace"))
        self.ctx.scripts += scripts(texts)
        hancom_heads.find(self.doc.blocks, self.looks, self.inner)
        return self.doc

    def first_numbers(self, el):
        if el is not None:
            self.start_numbers({kind: _int(attr(el, k)) for kind, k in zip(CAPTIONS, ("pic", "tbl", "equation"))})

    # ---- blocks
    def deep(self):
        self.ctx.skipped["depth"] += 1
        if self.ctx.skipped["depth"] == 1:
            self.ctx.warnings.append("depth: skipped content nested too deeply")

    def blocks(self, container, d, nohead):
        if d > limits.MAX_DEPTH:
            self.deep()
            return []
        out = []
        for c in container:
            if self.ctx.late():
                break
            n = local(c.tag)
            if n == "p":
                out.extend(self.para(c, d, nohead))
            elif n == "switch":
                chosen = _pick(c)
                if chosen is not None:
                    out.extend(self.blocks(chosen, d + 1, nohead))
        return out

    def sub(self, el, d, nohead=True):
        """A text box, note, comment, header or footer: drawing objects in it read as before, with no diagram."""
        out, outer, self.collect = [], self.collect, False
        try:
            for sl in kids(el, "subList"):
                out.extend(self.blocks(sl, d + 1, nohead))
        finally:
            self.collect = outer
        return out

    def margin(self, el, d, into):
        """A header, footer or master page as one line of text: pictures and charts are skipped unread."""
        outer, self.margins = self.margins, True
        try:
            text = flat(self.sub(el, d))
        finally:
            self.margins = outer
        if text:
            into.append(text)

    def master(self, refs, d):
        """A section's master pages, printed behind its pages: their text joins the headers, each part once. One for
        both sides is not printed where the section has one for the odd and one for the even pages."""
        found = {}
        for name in [self.find(self.images.get(ref)) for ref in refs]:
            if name is None:
                self.ctx.skipped["master_page"] += 1
            elif name not in self.masters:
                self.masters[name] = ("", None)
                with self.ctx.guard("master_page"):
                    root, text = self.pkg.xml(name), []
                    self.margin(root, d, text)
                    self.masters[name] = ((attr(root, "type") or "").upper(), text)
            if name is not None:
                found[name] = self.masters[name]
        kinds = {kind for kind, _ in found.values()}
        for name, (kind, text) in found.items():
            if text and not (kind == "BOTH" and {"ODD", "EVEN"} <= kinds):
                self.doc.headers += text
                self.masters[name] = (kind, None)

    def para(self, p, d, nohead):
        st = State(nohead)
        for c in p:
            self.node(c, st, d + 1)
        self.close_to(st, 1)
        inl = st.frames[0].inl
        out = lone_equations(inl, st.eqs)
        text = plain(inl)
        htype, hid, hlvl = self.hdr.para.get(attr(p, "paraPrIDRef"), ("NONE", "0", 0))
        level = 0
        if not nohead:
            if htype == "OUTLINE":
                level = min(hlvl + 1, 6)
            else:
                level = self.style_level(attr(p, "styleIDRef"))
            level = heading_level(level, text)
        number, item = None, None
        if htype == "OUTLINE":
            number = self.outline_marker(hid, hlvl)
        elif htype == "NUMBER":
            marker = self.marker(hid, hlvl)
            item = (min(hlvl, 6), marker, marker)
        elif htype == "BULLET":
            item = (min(hlvl, 6), "-", "-")
        main = paragraph(inl, text, level, number, item)
        self.saw(st, main)
        return ([main] if main else []) + out + st.extras

    def style_level(self, sid):
        return style_name_level(self.hdr.style.get(sid, ("", None))[0])

    def marker(self, nid, lvl):
        return next_marker(self.hdr.numbering.get(nid, {}), self.numbers.setdefault(nid, {}), lvl)

    def outline_marker(self, nid, lvl):
        """An outline paragraph's number: its own numbering id, else the section's."""
        nid = nid if nid not in (None, "", "0") else self.outline
        return outline_marker(self.hdr.numbering.get(nid, {}), self.numbers.setdefault(nid, {}), lvl)

    # ---- inline scopes (add, push, close_to and close_field come from hancom.Scopes)
    def text(self, s, st):
        if s:
            s = shown(s)
            st.look(s, st.bold, st.size)
            t = Text(s)
            self.add(st, Bold([t]) if st.bold else t)

    def field_begin(self, el, st, d):
        """A field begin. A memo's sub-list is a comment note by its Author, marked after the text up to its end."""
        kind = (attr(el, "type") or "").upper()
        fid = attr(el, "id")
        params = {attr(p, "name"): (p.text or "") for p in el.iter() if local(p.tag) == "stringParam"}
        if kind == "MEMO":
            self.counts["cm"] += 1
            nid = f"cm-{self.counts['cm']}"
            self.doc.notes[nid] = comment_note(self.sub(el, d), (params.get("Author") or "").strip())
            self.memo(st, fid, nid)
        elif kind == "HYPERLINK":
            url = cut_command(params["Command"]) if params.get("Command") else (params.get("Path") or "").strip()
            self.open_field(st, fid, url)
        else:
            self.open_field(st, fid, unfilled=kind == "CLICK_HERE" and attr(el, "dirty") != "1",
                            guide=params.get("Direction") or "")

    def delete_end(self, st):
        for i in range(len(st.frames) - 1, 0, -1):
            if st.frames[i].kind == "deleted":
                self.close_to(st, i)
                return

    # ---- paragraph content
    def node(self, el, st, d):
        if d > limits.MAX_DEPTH:
            self.deep()
            return
        n, holder = local(el.tag), self.holder
        kind = attr(el, "numberingType")
        if kind is not None:
            self.hold(kind.upper(), n)
        if n == "run":
            old, st.bold, st.size = (st.bold, st.size), attr(el, "charPrIDRef") in self.hdr.bold, self.hdr.size.get(
                attr(el, "charPrIDRef"), 0)
            for c in el:
                self.node(c, st, d + 1)
            st.bold, st.size = old
        elif n == "t":
            self.text(el.text, st)
            for c in el:
                self.node(c, st, d + 1)
                self.text(c.tail, st)
        elif n == "autoNum":
            form = first(el, "autoNumFormat")
            look = [attr(form, k) if form is not None else None for k in ("type", "prefixChar", "suffixChar")]
            self.text(self.auto_number((attr(el, "numType") or "").upper(), _int(attr(el, "num")), look[0] or "DIGIT", look[1] or "", look[2] or ""), st)
        elif n == "compose":
            shape = (attr(el, "circleType") or "CHAR").upper()
            self.text(overlapped(attr(el, "composeText") or "", SHAPES.index(shape) if shape in SHAPES else len(SHAPES)), st)
        elif n == "newNum":
            self.start_numbers({(attr(el, "numType") or "").upper(): _int(attr(el, "num"))})
        elif n == "tab":
            self.text("\t", st)
        elif n == "lineBreak":
            self.add(st, Break())
        elif n in ("fwSpace", "nbSpace"):
            self.text(" ", st)
        elif n == "fieldBegin":
            self.field_begin(el, st, d)
        elif n == "fieldEnd":
            self.close_field(st, attr(el, "beginIDRef"))
        elif n == "deleteBegin":
            self.push(st, Frame("deleted"))
        elif n == "deleteEnd":
            self.delete_end(st)
        elif n == "switch":
            chosen = _pick(el)
            for c in (chosen if chosen is not None else ()):
                self.node(c, st, d + 1)
        elif n == "tbl":
            st.extras.extend(self.table(el, d))
        elif n in _OBJECTS and self.collect:
            self.drawing(el, st, d)
        elif n == "pic":
            self.picture(el, st)
        elif n == "chart":
            self.chart(el, st)
        elif n == "equation":
            s = first(el, "script")
            self.formula(st, (s.text or "") if s is not None else "")
        elif n == "dutmal":
            self.ruby(el, st)
        elif n == "textart":
            self.art(el, st)
        elif n in _BUTTONS:
            self.text(button(_STATES.get((attr(el, "value") or "").upper(), 0), attr(el, "caption") or ""), st)
        elif n in _LISTS:
            self.choice(el, st)
        elif n == "edit":
            t = first(el, "text")
            self.text(t.text if t is not None else "", st)
        elif n == "ole":
            self.ole(el, st)
        elif n in ("footNote", "endNote"):
            key = "fn" if n == "footNote" else "en"
            self.counts[key] += 1
            nid = f"{key}-{self.counts[key]}"
            self.doc.notes[nid] = self.sub(el, d)
            lead, number = _int(attr(el, "prefixChar")), _int(attr(el, "number"))
            if number and 32 < lead < 0xE000 and chr(lead).isalpha():
                self.doc.marks[nid] = f"{chr(lead)}{number}"
            self.add(st, NoteRef(nid))
        elif n == "hiddenComment":
            self.counts["cm"] += 1
            nid = f"cm-{self.counts['cm']}"
            self.doc.notes[nid] = comment_note(self.sub(el, d), "")
            self.add(st, NoteRef(nid))
        elif n in ("header", "footer"):  # a line of text, as in doc and hwp: pictures and charts are skipped unread
            self.margin(el, d, self.doc.headers if n == "header" else self.doc.footers)
        elif n == "drawText":
            st.extras.extend(self.sub(el, d, st.nohead))
        elif n == "secPr":
            self.outline = attr(el, "outlineShapeIDRef")
            self.first_numbers(next(iter(kids(el, "startNum")), None))
            self.master([attr(page, "idRef") for page in kids(el, "masterPage")], d)
        elif n != "caption":
            for c in el:
                self.node(c, st, d + 1)
        if n not in ("tbl", "caption"):
            self.caption(el, st, d)
        self.holder = holder

    def ruby(self, el, st):
        """Ruby (덧말): the base text, then the ruby text in parentheses."""
        base, ruby = (("" if (t := first(el, k)) is None else (t.text or "").strip()) for k in ("mainText", "subText"))
        self.text(f"{base}({ruby})" if base and ruby else base or ruby, st)

    def art(self, el, st):
        """Text art (글맵시): its text, as a paragraph after the one it sits in."""
        t = (attr(el, "text") or "").strip()
        if t:
            st.extras.append(Para([Text(t)]))

    def choice(self, el, st):
        """A combo or list box: the shown text of the item its selectedValue names, else that value; with no
        selected value, its list item when it has just one (Hancom writes a combo box's shown text so)."""
        v = attr(el, "selectedValue") or ""
        items = kids(el, "listItem")
        item = next((i for i in items if attr(i, "value") == v), None) if v else items[0] if len(items) == 1 else None
        self.text((attr(item, "displayText") or attr(item, "value") if item is not None else None) or v, st)

    def caption(self, el, st, d):
        """An object's caption lists, as paragraphs after what the object reads as (hwp places them so)."""
        for c in kids(el, "caption"):
            st.extras.extend(self.sub(c, d))

    def drawing(self, el, st, d):
        """A drawing object as one hancom.Obj among the paragraph's extras, holding the blocks it adds there (a
        picture's image, a text box's text); a container's objects become its kids, anything else's follow it."""
        n, inner = local(el.tag), self.grouped
        start = len(st.extras)
        if n == "pic":
            self.picture(el, st)
        else:
            if n == "textart":
                self.art(el, st)
            self.grouped = n == "container"
            try:
                for c in el:
                    self.node(c, st, d + 1)
            finally:
                self.grouped = inner
        got = st.extras[start:]
        del st.extras[start:]
        if n == "container":  # a run of other blocks is a keyless group kid, so the kids keep reading order
            kids = []
            for is_obj, run in groupby(got, lambda b: isinstance(b, Obj)):
                kids += run if is_obj else [Obj(None, list(run), group=True)]
            st.extras.append(_obj(el, inner, [], kids))
        else:
            st.extras.append(_obj(el, inner, [b for b in got if not isinstance(b, Obj)], ()))
            st.extras.extend(b for b in got if isinstance(b, Obj))

    def picture(self, pic, st):
        """Every placement is charged against IMAGE_BYTES, as in the Word readers; one past it is counted under image
        instead. In a header or footer the picture is skipped, neither read nor counted."""
        if self.margins:
            return
        img = first(pic, "img")
        data = self.part_bytes(self.images.get(attr(img, "binaryItemIDRef")), "image") if img is not None else None
        if not data:
            return
        self.image_bytes += len(data)
        if self.image_bytes > limits.IMAGE_BYTES:
            self.ctx.skipped["image"] += 1
            return
        sc = first(pic, "shapeComment")
        st.extras.append(Image(data, alt_text(sc.text or "") if sc is not None else "", codepage="cp949"))

    def chart(self, el, st):
        """A part two charts name is read once, but every placement is charged against CHART_TOTAL, as in the Word
        and slide readers; one past it is counted under chart instead."""
        if self.margins:  # in a header or footer: skipped, neither read nor counted
            return
        href = attr(el, "chartIDRef")
        name = self.find(href)
        if name not in self.charts:
            data = self.part_bytes(href, "chart")
            tbl = None
            if data:
                try:
                    tbl = chart_table(parse_xml(data), self.ctx)
                except ReadError as e:
                    if e.kind != "damaged":
                        raise
                    self.ctx.skipped["chart"] += 1
            self.charts[name] = tbl, sum(len(r) for r in tbl.rows) if tbl is not None else 0
        tbl, cells = self.charts[name]
        if tbl is None:
            return
        if not embedded.of(self.ctx).charge(cells):
            self.ctx.skipped["chart"] += 1
            return
        st.extras.append(tbl)

    def ole(self, el, st):
        """An OLE object: its BinData member read as hwp reads the item (hwp_chart.Items), whose 4-byte length is added
        to a bare compound file; what it shows stands where it sits, every placement charged against CHART_TOTAL with
        the charts. In a header or footer it is skipped, neither read nor counted."""
        if self.margins:
            return
        data = self.part_bytes(self.images.get(attr(el, "binaryItemIDRef")), "object")
        if data is None:
            return
        if is_cfb(data[:8]):
            data = struct.pack("<I", len(data)) + data
        blocks, cells = self.items.show(data)
        if blocks:
            if not embedded.of(self.ctx).charge(cells):
                self.ctx.skipped["chart"] += 1
            else:
                st.extras.extend(blocks)

    # ---- tables
    def table(self, tbl, d):
        if self.opened >= limits.TABLE_NODES:  # left out as past MAX_DEPTH
            self.deep()
            return []
        self.opened += 1
        raw = []  # (row, col, rowspan, colspan, Cell)
        plain = True
        seen = {}
        for r, tr in enumerate(kids(tbl, "tr")):
            for tc in kids(tr, "tc"):
                addr = kids(tc, "cellAddr")
                span = kids(tc, "cellSpan")
                row = _int(attr(addr[0], "rowAddr"), r) if addr else r
                col = _int(attr(addr[0], "colAddr"), seen.get(row, 0)) if addr else seen.get(row, 0)
                seen[row] = seen.get(row, 0) + 1
                cs = max(1, _int(attr(span[0], "colSpan"), 1)) if span else 1
                rs = max(1, _int(attr(span[0], "rowSpan"), 1)) if span else 1
                blocks = []
                for sl in kids(tc, "subList"):
                    blocks.extend(self.blocks(sl, d + 1, True))
                raw.append((row, col, rs, cs, Cell(blocks, header=attr(tc, "header") == "1")))
                plain = plain and self.hdr.plain.get(attr(tc, "borderFillIDRef"), False)
        caption = [b for c in kids(tbl, "caption") for b in self.sub(c, d)]
        if not raw:
            return caption
        nrows, ncols = len({x[0] for x in raw}), len({x[1] for x in raw})
        rows = place(raw)
        if plain and (nrows == 1 or ncols == 1):
            return [b for row in rows for c in row for b in c.blocks] + caption
        return [Table(rows)] + caption


def parse(path, ctx) -> Doc:
    """`path` or the package's bytes. A binary HWP file saved as .hwpx goes to hwp (imported here, as hwp imports
    this module)."""
    if not isinstance(path, (bytes, bytearray)):
        with open(path, "rb") as f:
            head = f.read(32)
        from . import hwp
        if hwp.binary(head):
            return hwp.parse(path, ctx)
    with Package(path) as pkg:
        return _Reader(pkg, ctx).run()

"""OpenDocument entry point: package checks, kind dispatch and the odt path. Shared walking lives in odf_base.

A text (odt, its template ott, a master document odm, a web template oth), a spreadsheet (ods, ots), a presentation
(odp, otp) and a drawing (odg, otg) read by their body; a chart (odc, otc) and a formula (.odf, its content root a
math:math) read as the object they are (`Body.object_blocks`). A file that is no zip is a flat one (fodt, fods, fodp,
fodg): its office:document is the package (`odf_base.Flat`), its Basic libraries in office:scripts (`_held_basic`).
A package with styles.xml and no content.xml (a template of styles alone, as LibreOffice ships them) is a text,
spreadsheet, presentation or drawing of its mimetype with nothing in its body: its title and page styles are read.
An OpenOffice.org 1.x file (sxw, sxc, sxi, sxd, sxm and their kin) reads the same once `odf_legacy` has rewritten
its content, styles, meta and object parts into OpenDocument's vocabulary.

An odt body that holds a connector is read as one diagram scope (`Body.scope`, `Body.place`); one without reads as
before. An odt's meta.xml gives its title (Doc.title) and its properties line (`_meta`). Every kind's macros, its
Basic libraries, scripts and Basic dialogs, go to the document's scripts (`macros`)."""
import json
import posixpath
import re
import xml.etree.ElementTree as ET

from .. import diagram, limits
from ..containers.zipx import Package, attr, first, kids, local, parse_xml, walk
from ..limits import ReadError
from ..model import Doc, Para
from ..text import source
from . import odf_sheets, odf_slides, odf_strings
from .odf_base import Body, Flat, Styles
from .odf_legacy import opendocument
from .word_fields import properties, when

_MIME = "application/vnd.oasis.opendocument."
_BODY_KINDS = {"text": "text", "spreadsheet": "spreadsheet", "presentation": "presentation", "graphics": "drawing",
               "drawing": "drawing", "chart": "chart", "formula": "formula"}
_ZIP = b"PK"
_STYLES_ONLY = {"text": "text", "spreadsheet": "spreadsheet", "presentation": "presentation", "drawing": "drawing"}
_META = {"subject": "subject", "initial-creator": "author", "creator": "last author", "creation-date": "created",
         "date": "modified"}
MAX_TITLE = 200
# what LibreOffice writes into a new Basic module, whitespace runs as one space: a module that is only this was not
# written
_BASIC_NEW = "REM ***** BASIC ***** Sub Main End Sub"
_LANGUAGES = {"python": ("Python", ".py"), "javascript": ("JavaScript", ".js"), "beanshell": ("BeanShell", ".bsh")}
# a DOCTYPE naming only an external DTD, as LibreOffice opens its Basic files with: the parser refuses any DOCTYPE
_EXTERNAL_DTD = re.compile(rb'\A(\s*<\?xml[^>]*\?>)?\s*<!DOCTYPE\s+[\w:.-]+\s+PUBLIC\s+"[^"<>\[]*"\s+"[^"<>\[]*"\s*>')
# a dialog's children that are not controls (xmlscript dialog.dtd), and the one container shown as its controls
_NOT_CONTROLS = frozenset({"styles", "menupopup", "title", "event", "listener-event"})
_CONTAINER = "bulletinboard"
_SCRIPT_URL = "vnd.sun.star.script:"
_IN_DOCUMENT = "?language=Basic&location=document"
# basctl names a dialog library's string resources DialogStrings_<locale>.properties, the default locale's marked
# by an empty DialogStrings_<locale>.default
_STRINGS = "DialogStrings_"


# ---- package
def locked(pkg, ctx) -> frozenset:
    """The members META-INF/manifest.xml gives encryption data. A password-protected Basic library's modules are
    encrypted with its password, the rest of the document not; any other member makes the document encrypted."""
    if not pkg.has("META-INF/manifest.xml"):
        return frozenset()
    try:
        man = pkg.read("META-INF/manifest.xml")
    except ReadError as e:
        if e.kind != "damaged":
            raise
        ctx.skipped["manifest"] += 1
        return frozenset()
    if b"encryption-data" not in man.lower():
        return frozenset()
    try:
        root = parse_xml(man)
    except ReadError as e:
        if e.kind != "damaged":
            raise
        raise ReadError("encrypted")
    paths = {attr(f, "full-path") or "" for f in walk(root, "file-entry") if first(f, "encryption-data") is not None}
    if not paths or any(posixpath.normpath(p) != p or not p.startswith("Basic/") for p in paths):
        raise ReadError("encrypted")
    return frozenset(paths)


def _open(pkg, ctx):
    """(kind, content root, styles root) after the encryption and package checks. The kind is the office body the
    content holds (a math:math root a formula); the mimetype only when the body names none."""
    content = None
    if pkg.has("content.xml"):
        try:
            content = opendocument(pkg.xml("content.xml"))
        except ReadError as e:
            if e.kind != "damaged":
                raise
            raise ReadError("damaged", "no readable content.xml")
    elif not pkg.has("styles.xml"):
        raise ReadError("damaged", "not an OpenDocument package")
    styles = None
    if pkg.has("styles.xml"):
        try:
            styles = opendocument(pkg.xml("styles.xml"))
        except ReadError as e:
            if e.kind != "damaged":
                raise
            ctx.skipped["styles"] += 1
    mime = ""
    if pkg.has("mimetype"):
        try:
            mime = pkg.read("mimetype").decode("utf-8", "replace").strip()
        except ReadError as e:
            if e.kind != "damaged":
                raise
    kind = _BODY_KINDS.get(mime[len(_MIME):].split("-")[0]) if mime.startswith(_MIME) else None
    if content is None:
        if kind not in _STYLES_ONLY:
            raise ReadError("damaged", "not an OpenDocument package")
        content = ET.Element("document-content")
        ET.SubElement(ET.SubElement(content, "body"), _STYLES_ONLY[kind])
    held = next((_BODY_KINDS[local(c.tag)] for b in kids(content, "body") for c in b if local(c.tag) in _BODY_KINDS),
                None)
    kind = "formula" if local(content.tag) == "math" else held or kind
    if kind is None:
        raise ReadError("damaged", "not an OpenDocument package")
    return kind, content, styles


def _text(pkg, ctx, content, styles_root) -> Doc:
    body = Body(pkg, ctx, Styles(content, styles_root))
    office = next((c for b in kids(content, "body") for c in b if local(c.tag) == "text"), None)
    if office is None:
        raise ReadError("damaged", "no readable body")
    with ctx.guard("shape"):
        body.scope(office)
    for c in office:
        if ctx.late():
            break
        with ctx.guard("block"):
            body.doc.blocks.extend(body.block(c, 0))
    body.doc.blocks.extend(Para([got[1]]) for got in body.changes.values() if got[0] == "deletion")
    if body.glued is not None:
        with ctx.guard("shape"):
            body.place(diagram.ConnectionBudget(ctx))
        body.glued = None
    if styles_root is not None:
        with ctx.guard("header"):
            body.master(styles_root)
    with ctx.guard("properties"):
        _meta(pkg, ctx, body.doc)
    return body.doc


def _object(pkg, ctx, content, styles_root, kind) -> Doc:
    """A chart or formula document as the object it is: its content root, or the math:math a formula's body holds."""
    body = Body(pkg, ctx, Styles(content, styles_root))
    root = content
    if kind == "formula" and local(content.tag) != "math":
        root = first(content, "math")
        if root is None:
            raise ReadError("damaged", "no readable formula")
    body.doc.blocks.extend(body.object_blocks(root, 0))
    return body.doc


def _meta(pkg, ctx, doc):
    """meta.xml's dc:title as Doc.title; its subject, initial creator (the author), dc:creator (the last author),
    creation and save dates, keywords and user-defined fields as Doc.meta["properties"]. The generator, statistics and
    editing figures are left out. A meta.xml that cannot be read is counted under properties."""
    try:
        root = opendocument(pkg.xml("meta.xml"))
    except ReadError as e:
        if e.kind == "timeout":
            raise
        ctx.skipped["properties"] += 1
        return
    meta = first(root, "meta") if root is not None else None
    if meta is None:
        return
    pairs, words = [], []
    for el in meta:
        n, text = local(el.tag), "".join(el.itertext())
        if n == "title":
            doc.title = " ".join(text.split())[:MAX_TITLE]
        elif n in _META:
            pairs.append((_META[n], when(text) if n in ("creation-date", "date") else text))
        elif n == "keyword" and text.strip():
            words.append(text.strip())
        elif n == "user-defined":
            pairs.append((attr(el, "name"), text))
    if kept := properties(pairs + [("keywords", ", ".join(words))]):
        doc.meta["properties"] = kept


def _xml(pkg, name):
    """The root of member `name`, a LibreOffice Basic file whose DOCTYPE names only its DTD; KeyError when absent."""
    if not pkg.has(name):
        raise KeyError(name)
    data = pkg.read(name)
    if m := _EXTERNAL_DTD.match(data):
        data = (m.group(1) or b"") + data[m.end():]
    return parse_xml(data)


def _module(pkg, ctx, path, lib, name):
    """The Basic module at `path` as a scripts entry, None when it is blank or what a new module holds; counted under
    script when it is missing, broken or past the document's room for scripts."""
    try:
        if not ctx.script_room(pkg.size(path)):
            ctx.skipped["script"] += 1
            return None
        root = _xml(pkg, path)
    except KeyError:
        ctx.skipped["script"] += 1
        return None
    except ReadError as e:
        if e.kind not in ("damaged", "too_large"):
            raise
        ctx.skipped["script"] += 1
        return None
    text = source("".join(root.itertext()))
    if not text or " ".join(text.split()) == _BASIC_NEW:
        return None
    kind = attr(root, "moduleType") or "normal"
    return name, f"Basic {'' if kind == 'normal' else kind + ' '}module, library {lib}", text, "bas"


def _library(pkg, ctx, lib, closed):
    """The modules Basic/<lib>/script-lb.xml lists, read in its order; a password-protected library's, or a module
    the manifest encrypts (in `closed`), named under script_locked."""
    try:
        root = _xml(pkg, f"Basic/{lib}/script-lb.xml")
    except KeyError:
        ctx.skipped["script"] += 1
        return
    except ReadError as e:
        if e.kind not in ("damaged", "too_large"):
            raise
        ctx.skipped["script"] += 1
        return
    protected = attr(root, "passwordprotected") == "true"
    for el in kids(root, "element"):
        if ctx.late():
            return
        name = attr(el, "name") or ""
        path = f"Basic/{lib}/{name}.xml"
        if protected or path in closed:
            ctx.skipped["script_locked"] = 1
        elif got := _module(pkg, ctx, path, lib, name):
            ctx.scripts.append(got)


def _script(pkg, ctx, name):
    """A file under Scripts/ as a scripts entry: Scripts/<language>/<folders>/<file> of a language LibreOffice runs
    from a document, its parcel descriptor left out; anything else, or a file past the room for scripts or broken,
    counted under script."""
    lang, _, rest = name[len("Scripts/"):].partition("/")
    folder, file = posixpath.split(rest)
    if not file or file == "parcel-descriptor.xml":
        return None
    stem, ext = posixpath.splitext(file)
    if lang not in _LANGUAGES or ext.lower() != _LANGUAGES[lang][1]:
        ctx.skipped["script"] += 1
        return None
    try:
        if not ctx.script_room(pkg.size(name)):
            ctx.skipped["script"] += 1
            return None
        data = pkg.read(name)
    except ReadError as e:
        if e.kind not in ("damaged", "too_large"):
            raise
        ctx.skipped["script"] += 1
        return None
    text = source(data.decode("utf-8", "replace"))
    if not text:
        return None
    return stem, f"{_LANGUAGES[lang][0]} script" + (f", in {folder}" if folder else ""), text, ext[1:].lower()


def _strings(pkg, ctx, lib):
    """(strings, locale, other locales) of dialog library `lib`'s string resources: the default locale's, or the
    first locale's by name when none is marked; None when it has none, and named under dialog_strings when the
    file is past the room for scripts or broken."""
    head = f"Dialogs/{lib}/{_STRINGS}"
    found = sorted(n[len(head):-len(".properties")] for n in pkg.names
                   if n.startswith(head) and n.endswith(".properties") and "/" not in n[len(head):])
    if not found:
        return None
    pick = next((f for f in found if pkg.has(f"{head}{f}.default")), found[0])
    try:
        if not ctx.script_room(pkg.size(f"{head}{pick}.properties")):
            ctx.skipped["dialog_strings"] = 1
            return None
        data = pkg.read(f"{head}{pick}.properties")
    except ReadError as e:
        if e.kind not in ("damaged", "too_large"):
            raise
        ctx.skipped["dialog_strings"] = 1
        return None
    return odf_strings.strings(data), pick, [f for f in found if f != pick]


def _macro(url: str) -> str:
    return url.removeprefix(_SCRIPT_URL).removesuffix(_IN_DOCUMENT)


def _quote(v: str) -> str:
    return json.dumps(v, ensure_ascii=False)


def _event(el):
    """(event, macro) of a dialog event element, None for any other."""
    n = local(el.tag)
    if n == "event" and attr(el, "event-name") is not None:
        return attr(el, "event-name"), _macro(attr(el, "macro-name") or "")
    if n == "listener-event":
        name = (attr(el, "listener-type") or "").rsplit(".", 1)[-1] + "." + (attr(el, "listener-method") or "")
        return name, _macro(attr(el, "macro-name") or "")
    if n == "event":
        name = (attr(el, "listener-type") or "").rsplit(".", 1)[-1] + "." + (attr(el, "event-method") or "")
        return name, _macro(attr(el, "script-code") or "")
    return None


def _outline(el, depth, out, say, ctx):
    """The lines of dialog element `el` into `out`: its kind and id, its label, text, help, link, list items and
    page, then the macros its events call and its controls a level in; a bulletinboard's controls as its own, and a
    control nested past MAX_DEPTH counted under depth."""
    if depth > limits.MAX_DEPTH:
        ctx.skipped["depth"] += 1
        return
    kind = local(el.tag)
    if kind == _CONTAINER:
        for c in el:
            if local(c.tag) not in _NOT_CONTROLS:
                _outline(c, depth, out, say, ctx)
        return
    head = " ".join(x for x in (kind, attr(el, "id")) if x)
    label = say(attr(el, "title") if kind == "window" else
                next((attr(t, "value") for t in kids(el, "title")), None) if kind == "titledbox" else attr(el, "value"))
    if label:
        head += " " + _quote(label)
    parts = [head] + [f"{word} {_quote(v)}" for key, word in (("text", "text"), ("help-text", "help"), ("url", "url"))
                      if (v := say(attr(el, key)))]
    items = [say(attr(i, "value")) or "" for m in kids(el, "menupopup") for i in kids(m, "menuitem")]
    if items:
        parts.append("items " + ", ".join(_quote(i) for i in items))
    if attr(el, "page") not in (None, "0"):
        parts.append(f"page {attr(el, 'page')}")
    out.append("  " * depth + ", ".join(parts))
    for c in el:
        if got := _event(c):
            out.append("  " * (depth + 1) + f"on {got[0]}: {got[1]}")
    for c in el:
        if local(c.tag) not in _NOT_CONTROLS:
            _outline(c, depth + 1, out, say, ctx)


def _dialog(pkg, ctx, path, lib, name, words):
    """The dialog at `path` as a scripts entry, its strings from `words` (`_strings`); counted under dialog when it is
    missing, broken or past the document's room for scripts."""
    try:
        if not ctx.script_room(pkg.size(path)):
            ctx.skipped["dialog"] += 1
            return None
        root = _xml(pkg, path)
    except KeyError:
        ctx.skipped["dialog"] += 1
        return None
    except ReadError as e:
        if e.kind not in ("damaged", "too_large"):
            raise
        ctx.skipped["dialog"] += 1
        return None
    table = words[0] if words else {}

    def say(v):
        v = table.get(v[1:], v) if v and v.startswith("&") else v
        return v if v and v.strip() else None

    out = []
    if words:
        out.append(f"(strings in {words[1]}" + (f"; also in {', '.join(words[2])})" if words[2] else ")"))
    _outline(root, 0, out, say, ctx)
    return name, f"Basic dialog, library {lib}", "\n".join(out), "txt"


def _dialogs(pkg, ctx):
    """Each dialog Dialogs/dialog-lc.xml lists, by library as Dialogs/<library>/dialog-lb.xml lists them, into
    ctx.scripts (`_dialog`). A library linked from another file is named under linked_basic, and a dialog file under
    Dialogs/ that no readable index lists is counted under dialog."""
    done = set()
    try:
        index = _xml(pkg, "Dialogs/dialog-lc.xml")
    except KeyError:
        index = None
    except ReadError as e:
        if e.kind not in ("damaged", "too_large"):
            raise
        index = None
    for lib in kids(index, "library") if index is not None else ():
        name = attr(lib, "name") or ""
        if attr(lib, "link") == "true":
            ctx.skipped["linked_basic"] = 1
            continue
        try:
            listed = _xml(pkg, f"Dialogs/{name}/dialog-lb.xml")
        except KeyError:
            continue
        except ReadError as e:
            if e.kind not in ("damaged", "too_large"):
                raise
            continue
        words = _strings(pkg, ctx, name)
        for el in kids(listed, "element"):
            if ctx.late():
                return
            path = f"Dialogs/{name}/{attr(el, 'name') or ''}.xml"
            if path not in done:
                done.add(path)
                if got := _dialog(pkg, ctx, path, name, attr(el, "name") or "", words):
                    ctx.scripts.append(got)
    for name in pkg.names:
        if (name.startswith("Dialogs/") and name.endswith(".xml") and name not in done
                and posixpath.basename(name) not in ("dialog-lc.xml", "dialog-lb.xml")):
            ctx.skipped["dialog"] += 1


def _held_basic(root, ctx):
    """The Basic libraries a flat file holds in office:scripts, as LibreOffice's XMLBasicExporter writes them
    (ooo:libraries): each ooo:library-embedded's ooo:module in order, its ooo:source-code the module; a module past
    the room for scripts counted under script, a password-protected library's named under script_locked, a library
    linked from another file under linked_basic."""
    for sc in (sc for scs in kids(root, "scripts") for sc in kids(scs, "script")):
        if (attr(sc, "language") or "").rpartition(":")[2] != "Basic":
            continue
        for libs in kids(sc, "libraries"):
            for lib in libs:
                if ctx.late():
                    return
                if local(lib.tag) == "library-linked":
                    ctx.skipped["linked_basic"] = 1
                elif local(lib.tag) != "library-embedded":
                    continue
                elif attr(lib, "passwordprotected") == "true":
                    ctx.skipped["script_locked"] = 1
                else:
                    for m in kids(lib, "module"):
                        text = source("".join(t for c in kids(m, "source-code") for t in c.itertext()))
                        if not text or " ".join(text.split()) == _BASIC_NEW:
                            continue
                        if not ctx.script_room(len(text.encode("utf-8"))):
                            ctx.skipped["script"] += 1
                            continue
                        ctx.scripts.append((attr(m, "name") or "", f"Basic module, library {attr(lib, 'name') or ''}",
                                            text, "bas"))


def macros(pkg, ctx, closed):
    """The package's macros into ctx.scripts (LibreOffice's XML Basic and script provider layouts): each library
    Basic/script-lc.xml lists, its modules as Basic/<library>/script-lb.xml lists them (`_library`), then each source
    under Scripts/ (`_script`), then the Basic dialogs (`_dialogs`). A library linked from another file is named under
    linked_basic, and Basic files without a readable index under script. `closed` is what `locked` gave. A flat file's
    macros are its office:scripts (`_held_basic`)."""
    if isinstance(pkg, Flat):
        _held_basic(pkg.root, ctx)
        return
    try:
        index = _xml(pkg, "Basic/script-lc.xml")
    except KeyError:
        index = None
        if any(n.startswith("Basic/") and not n.endswith("/") for n in pkg.names):
            ctx.skipped["script"] += 1
    except ReadError as e:
        if e.kind not in ("damaged", "too_large"):
            raise
        index = None
        ctx.skipped["script"] += 1
    for lib in kids(index, "library") if index is not None else ():
        if attr(lib, "link") == "true":
            ctx.skipped["linked_basic"] = 1
        else:
            _library(pkg, ctx, attr(lib, "name") or "", closed)
    for name in pkg.names:
        if ctx.late():
            return
        if name.startswith("Scripts/"):
            if got := _script(pkg, ctx, name):
                ctx.scripts.append(got)
    _dialogs(pkg, ctx)


def read_package(pkg, ctx) -> Doc:
    """The Doc of the open package `pkg`: its text, spreadsheet, presentation, drawing, chart or formula, and its
    macros."""
    closed = locked(pkg, ctx)
    kind, content, styles_root = _open(pkg, ctx)
    if kind == "text":
        doc = _text(pkg, ctx, content, styles_root)
    elif kind == "spreadsheet":
        doc = odf_sheets.sheets(pkg, ctx, content, styles_root)
    elif kind in ("presentation", "drawing"):
        doc = odf_slides.slides(pkg, ctx, content, styles_root, kind == "drawing")
    else:
        doc = _object(pkg, ctx, content, styles_root, kind)
    with ctx.guard("script"):
        macros(pkg, ctx, closed)
    return doc


FLAT = re.compile(rb"<[\w.-]+:document[\s>]")
OFFICE = b"urn:oasis:names:tc:opendocument:xmlns:office:1.0"


def starts(head: bytes) -> bool:
    """Whether the first bytes of a file are a flat OpenDocument file's: a document root in the office
    namespace."""
    return OFFICE in head and bool(FLAT.search(head))


def parse(path, ctx) -> Doc:
    with open(path, "rb") as f:
        zipped = f.read(len(_ZIP)) == _ZIP
    if not zipped:
        with open(path, "rb") as f:
            return read_package(Flat(parse_xml(f.read())), ctx)
    with Package(path) as pkg:
        return read_package(pkg, ctx)

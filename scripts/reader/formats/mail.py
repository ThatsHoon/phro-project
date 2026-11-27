"""Mail: an Internet message (.eml; RFC 5322 headers over MIME parts) through the standard library's email parser,
and a saved web page (.mht, .mhtml; MHTML, RFC 2557), which is one.

The Subject is the title (else the first HTML part's <title>) and From, To, Cc, Bcc, Reply-To, Date and a saved
page's Snapshot-Content-Location the properties line, each decoded (RFC 2047) and on one line. The body is read part
by part (`Mail.part`): of a multipart/alternative the last part that can be shown (the HTML one, as senders order
them), of a multipart/related its root, then the parts it does not name, text and multiparts before the rest; of
any other multipart (mixed, signed) each part in order; a signature part is no content. A part of a
multipart/related is named by its Content-ID (`cid:`) or by its Content-Location, which is resolved against the
multipart's (RFC 3986) and matched percent-decoded, as resolved or as written. Plain text is paragraphs that keep
their lines, `>` lines a Quote (`> >` a Quote in it); HTML goes through the shared walker (`html.blocks`), resolving
against its part's Content-Location, with its <style> sheets and the parts its <link rel=stylesheet> elements name.
The parts an HTML part names as pictures are its pictures; the parts its <link>, <script src> and the url() of its
sheets name are its own, no content; the parts its frames name are among those it does not name. A text part is
decoded by its charset: none, ascii or utf-8 as UTF-8 when it is valid, else as windows-1252; a legacy one as the
superset browsers read it (euc-kr as cp949).

An attachment, and an inline part that is no text or picture, is read when the reader takes its extension (its file
name's, else its media type's): written to a temporary file and read by reader.parse in an embedded read
(`embedded.document`, "Embedded attachment <name>") under the document's EMBED_OBJECTS, EMBED_DEPTH, EMBED_BYTES and
EMBED_SECONDS; one that is not read is named ("Attached file: <name> (<size> bytes, <type>)") and counted under
object. A text attachment is quoted under that line, a picture one is an Image. A forwarded message (message/rfc822)
is read as an embedded message. A part of a type the reader does not take is named and counted under attachment.
Pictures a document emits, copies counted, stop at IMAGE_BYTES. A compound file named .eml is an Outlook message
(msg.py), which reads its attachments through `Mail.attach`."""
import email
import email.policy
import mimetypes
import re
import tempfile
from pathlib import Path
from urllib.parse import unquote, urljoin

from .. import embedded, limits
from .. import html as xhtml
from ..containers.cfb import is_cfb
from ..limits import ReadError
from ..model import Doc, Image, Para, Quote, Text

HEADERS = (("from", "from"), ("to", "to"), ("cc", "cc"), ("bcc", "bcc"), ("reply-to", "reply to"), ("date", "date"))
SAVED = (("snapshot-content-location", "page"),)
PICTURES = frozenset({"image/png", "image/jpeg", "image/gif", "image/bmp", "image/webp"})
SIGNATURES = frozenset({"application/pkcs7-signature", "application/x-pkcs7-signature", "application/pgp-signature"})
SHOWN = frozenset({"text/plain", "text/html"})
LEGACY = {"euc-kr": "cp949", "ks_c_5601-1987": "cp949", "gb2312": "gb18030", "gbk": "gb18030", "big5": "big5hkscs",
          "shift_jis": "cp932", "x-sjis": "cp932", "iso-8859-1": "cp1252", "latin1": "cp1252"}
UTF8 = frozenset({"", "utf-8", "utf8", "us-ascii", "ascii"})
SKIP = ("damaged", "too_large", "unsupported", "encrypted", "drm")
FIELD = re.compile(rb"From |[!-9;-~]+:")
URL = re.compile(r"""url\(\s*(["']?)([^"')]*)\1\s*\)""", re.I)
MAX_TITLE = 300
MAX_PARTS = 32    # multiparts nested in one message that are opened
MAX_QUOTE = 32    # `>` levels of plain text read as nested quotes
MAX_SHEETS = 32   # stylesheets one HTML part may use


def one(s) -> str:
    return " ".join(str(s).split())


def header(msg, name) -> str:
    """The header `name` decoded on one line (its copies joined by commas); its raw value when the email package's
    header parser fails on it."""
    try:
        return one(", ".join(str(v) for v in msg.get_all(name) or ()))
    except Exception:  # email.policy.default's header parser raises on some malformed headers
        return one(", ".join(str(v) for k, v in msg.raw_items() if k.lower() == name))


def cid(value) -> str:
    return one(value).strip("<>").strip()


def join(base, ref) -> str:
    """`ref` resolved against `base`; `ref` as it is when either is no URL urljoin takes."""
    try:
        return urljoin(base, ref)
    except ValueError:
        return ref


def _nodes(root):
    stack = [root]
    while stack:
        n = stack.pop()
        if isinstance(n, xhtml.Node):
            yield n
            stack.extend(n.children)


def _decoded(part) -> bytes:
    try:
        data = part.get_payload(decode=True)
    except Exception:  # a broken transfer encoding the email package does not mend
        return b""
    return data if isinstance(data, bytes) else b""


def _text(part) -> str:
    return decode(_decoded(part), (part.get_content_charset() or "").lower())


def decode(data, declared) -> str:
    """Text bytes in the charset `declared` names: none, ascii or utf-8 as UTF-8 when it is valid, else as
    windows-1252; a legacy one as the superset browsers read it; an unknown one as UTF-8."""
    if declared in UTF8:
        try:
            return data.decode("utf-8")
        except UnicodeDecodeError:
            declared = "cp1252"
    try:
        return data.decode(LEGACY.get(declared, declared), errors="replace")
    except LookupError:
        return data.decode("utf-8", errors="replace")


def plain(text, depth=0) -> list:
    """Paragraphs of plain text, each keeping its lines; a run of `>` lines a Quote of what follows the marks."""
    lines = text.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    quoted = (lambda s: s.startswith(">")) if depth < MAX_QUOTE else (lambda s: False)
    out, i = [], 0
    while i < len(lines):
        j = i + 1
        if quoted(lines[i]):
            while j < len(lines) and quoted(lines[j]):
                j += 1
            out.append(Quote(plain("\n".join(s[2:] if s.startswith("> ") else s[1:] for s in lines[i:j]), depth + 1)))
        elif lines[i].strip():
            while j < len(lines) and lines[j].strip() and not quoted(lines[j]):
                j += 1
            out.append(Para([Text("\n".join(s.rstrip() for s in lines[i:j]))]))
        i = j
    return out


def attached_line(name, size, kind) -> Para:
    """The line naming an attachment that is not read; `size` None when it is not known."""
    return Para([Text(f"Attached file: {one(name)} ({'' if size is None else f'{size} bytes, '}{kind})")])


class Mail:
    def __init__(self, ctx):
        self.ctx, self.notes, self.cids, self.used, self.image_bytes = ctx, {}, {}, set(), 0
        self.located, self.base, self.title, self.sheets = {}, "", "", {}

    def doc(self, msg) -> Doc:
        doc = Doc(title=header(msg, "subject")[:MAX_TITLE])
        props = [(label, v) for name, label in HEADERS + SAVED if (v := header(msg, name))]
        if props:
            doc.meta["properties"] = props
        self.part(msg, doc.blocks, 0)
        doc.title = doc.title or self.title[:MAX_TITLE]
        doc.notes.update(self.notes)
        return doc

    def part(self, p, out, depth):
        if self.ctx.late():
            return
        kind = p.get_content_type()
        if kind == "message/rfc822":
            self.forwarded(p, out)
        elif p.is_multipart():
            if depth >= MAX_PARTS:
                self.ctx.skipped["depth"] += 1
                return
            kids = [k for k in p.get_payload() if isinstance(k, email.message.Message)]
            if p.get_content_subtype() == "alternative":
                kids = [k for k in kids if k.get_content_type() in SHOWN or k.is_multipart()][-1:]
            elif p.get_content_subtype() == "related":
                return self.related(p, kids, out, depth)
            for k in kids:
                self.part(k, out, depth + 1)
        elif kind in SIGNATURES:
            return
        elif p.get_content_disposition() != "attachment" and kind in SHOWN:
            out.extend(self.html(_text(p), join(self.base, header(p, "content-location"))) if kind == "text/html"
                       else plain(_text(p)))
        elif p.get_content_disposition() != "attachment" and kind in PICTURES:
            self.picture(_decoded(p), p.get_filename() or "", out)
        else:
            self.attachment(p, out)

    def related(self, p, kids, out, depth):
        start = cid(p.get_param("start") or "")
        root = next((k for k in kids if start and cid(header(k, "content-id")) == start), kids[0] if kids else None)
        base = join(self.base, header(p, "content-location"))
        named = {cid(header(k, "content-id")): k for k in kids if k is not root and header(k, "content-id")}
        located = {key: k for k in kids if k is not root and (at := header(k, "content-location"))
                   for key in (unquote(join(base, at)), unquote(at))}
        saved = self.cids, self.located, self.base
        self.cids, self.located, self.base = {**self.cids, **named}, {**self.located, **located}, base
        try:
            if root is not None:
                self.part(root, out, depth + 1)
            rest = sorted((k for k in kids if k is not root),
                          key=lambda k: not (k.is_multipart() or k.get_content_type() in SHOWN))
            for k in rest:
                if id(k) not in self.used:
                    self.part(k, out, depth + 1)
        finally:
            self.cids, self.located, self.base = saved

    def html(self, text, base="") -> list:
        """The blocks of an HTML part whose references resolve against `base`."""
        node = xhtml.tree(b"\xef\xbb\xbf" + text.encode("utf-8"))
        if not self.title and (t := xhtml.find(node, "title")) is not None:
            self.title = one(xhtml.text_of(t))
        for n in _nodes(node):
            if n.tag == "script":
                self.take(n.attrs.get("src") or "", base)
            elif n.tag == "style":
                self.urls("".join(c for c in n.children if isinstance(c, str)), base)
            if n.attrs.get("style"):
                self.urls(n.attrs["style"], base)
        css = xhtml.Css(xhtml.sheets(node, lambda n: self.sheet(n, base), MAX_SHEETS))
        if css.capped:
            self.ctx.skipped["css"] += 1
        return xhtml.blocks(node, css=css, load=lambda src: self.load(src, base), notes=self.notes, ctx=self.ctx)

    def sheet(self, link, base):
        """The text of the stylesheet a <link> element names, decoded once; None for any other link. The part a link
        names, whatever it is, is the page's own."""
        k = self.take(link.attrs.get("href") or "", base)
        if k is None or "stylesheet" not in (link.attrs.get("rel") or "").lower().split():
            return None
        if id(k) not in self.sheets:
            if isinstance(k, email.message.Message):
                at = header(k, "content-location")
                text, own = _text(k), join(self.base, at) if at else base
            else:
                text, own = decode(self.payload(k), ""), base
            self.urls(text[:xhtml.MAX_SHEET], own, base)
            self.sheets[id(k)] = text
        return self.sheets[id(k)]

    def at(self, ref, *bases):
        """The part `ref` names: by Content-ID (`cid:`), else by Content-Location as `ref` resolves against each of
        `bases` or as written, percent-decoded; None when it names none."""
        ref = ref.strip()
        if ref[:4].lower() == "cid:" and (k := self.cids.get(cid(unquote(ref[4:])))) is not None:
            return k
        for key in [unquote(join(b, ref)) for b in bases] + [unquote(ref)]:
            if (k := self.located.get(key)) is not None:
                return k
        return None

    def take(self, ref, *bases):
        """The part `ref` names (`at`), marked as used."""
        k = self.at(ref, *bases)
        if k is not None:
            self.used.add(id(k))
        return k

    def urls(self, sheet, *bases):
        """Mark the parts the url() references of a style sheet name as used."""
        for m in URL.finditer(sheet):
            self.take(m.group(2), *bases)

    def load(self, src, base=""):
        """The bytes of the part a picture's source names (`at`), None when it names none or past IMAGE_BYTES."""
        k = self.take(src, base)
        if k is None:
            return None
        data = self.payload(k)
        self.image_bytes += len(data)
        return data if data and self.image_bytes <= limits.IMAGE_BYTES else None

    def payload(self, k) -> bytes:
        """The bytes of what a Content-ID names: here a MIME part."""
        return _decoded(k)

    def picture(self, data, name, out):
        self.image_bytes += len(data or b"")
        if data and self.image_bytes <= limits.IMAGE_BYTES:
            out.append(Image(data, one(name)[:xhtml.MAX_ALT]))
        else:
            self.ctx.skipped["image"] += 1

    def attachment(self, p, out):
        data = _decoded(p)
        self.attach(one(p.get_filename() or ""), p.get_content_type(), data, len(data), out, lambda: _text(p))

    def attach(self, name, kind, data, size, out, text):
        """Read one attachment: its file name, media type, bytes (None when they were too many to load), their size
        and `text`, which gives them decoded as text."""
        ext = Path(name).suffix.lower().lstrip(".") or (mimetypes.guess_extension(kind) or "").lstrip(".")
        name = name or f"attachment.{ext}" if ext else name or "attachment"
        if kind in PICTURES:
            return self.picture(data, name, out)
        from .. import BUILT
        shown = kind.startswith("text/")
        if ext in BUILT and data is not None:
            got = self.embedded(lambda own, path: _parse(path, own), data, ext, f"attachment {name}")
        elif shown and data is not None:
            got = self.embedded(lambda own, path: Doc(blocks=(Mail(own).html(text()) if kind == "text/html"
                                                              else plain(text()))), b"", "", f"attachment {name}")
        else:
            got = None
            if ext not in BUILT and not shown:
                self.ctx.skipped["attachment"] = 1
        if got is not None:
            out.extend(got)
            return
        out.append(attached_line(name, size, kind))
        if ext in BUILT or shown:
            self.ctx.skipped["object"] += 1

    def forwarded(self, p, out):
        inner = p.get_payload()
        inner = inner[0] if isinstance(inner, list) and inner else None
        got = None
        if isinstance(inner, email.message.Message):
            got = self.embedded(lambda own, path: Mail(own).doc(inner), b"", "", "message")
        if got is None:
            out.append(attached_line(p.get_filename() or "message", len(p.as_bytes()), "message/rfc822"))
            self.ctx.skipped["object"] += 1
            return
        out.extend(got)

    def embedded(self, parse, data, ext, what):
        """The blocks of an embedded read of what `parse` (own Context, path of `data` written as a file with the
        extension `ext`, None with no ext) gives; None when the document's objects budget leaves no room for it or
        it cannot be read."""
        objs = embedded.of(self.ctx)
        if (objs.count >= limits.EMBED_OBJECTS or objs.depth >= limits.EMBED_DEPTH or objs.late()
                or len(data) > limits.EMBED_BYTES):
            return None
        objs.count += 1
        objs.depth += 1
        try:
            with objs.timed(), tempfile.TemporaryDirectory() as d:
                path = None
                if ext:
                    path = Path(d) / f"attachment.{ext}"
                    path.write_bytes(data)
                got = embedded.document(lambda own: parse(own, path), self.ctx, what)
        except ReadError as e:
            if e.kind not in SKIP:
                raise
            got = None
        except Exception:  # a fault of the reader on one attachment leaves the rest of the message to read
            got = None
        finally:
            objs.depth -= 1
        return got[1] if got is not None else None


def _parse(path, ctx):
    from .. import parse
    return parse(path, ctx)


def starts(head: bytes) -> bool:
    """Whether bytes start as a message does: a header field (RFC 5322: printable ASCII but the colon, then a colon),
    or the "From " line an mbox puts first; a UTF-8 BOM before either."""
    return bool(FIELD.match(head.removeprefix(b"\xef\xbb\xbf")))


def parse(path, ctx) -> Doc:
    data = Path(path).read_bytes().removeprefix(b"\xef\xbb\xbf")
    if is_cfb(data[:8]):
        from . import msg
        return msg.parse(path, ctx)
    return parse_bytes(data, ctx)


def parse_bytes(data, ctx, spent=None) -> Doc:
    """Read a message held in memory. `spent`, when given, is {"images": the picture bytes the document reading this
    message inside it (a docx altChunk) has placed}: they count against IMAGE_BYTES with this message's, and the total
    is written back."""
    if not starts(data[:256]):
        raise ReadError("damaged", "not a mail message")
    try:
        msg = email.message_from_bytes(data, policy=email.policy.default)
    except Exception as e:  # the email package's parser is lenient; anything it still raises is a damaged file
        raise ReadError("damaged", f"not a mail message: {type(e).__name__}") from None
    m = Mail(ctx)
    if spent is not None:
        m.image_bytes = spent["images"]
    try:
        return m.doc(msg)
    finally:
        if spent is not None:
            spent["images"] = m.image_bytes

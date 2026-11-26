"""Outlook message (.msg; .oft, its template): a compound file of MAPI properties (MS-OXMSG), read as mail.py reads
an Internet message.

A storage's properties are its `__properties_version1.0` stream (a header of 32 bytes for the message, 24 for a
message attached to it, 8 for a recipient or an attachment, then 16-byte entries: type, id, flags, value) for the
fixed-size ones, and one `__substg1.0_<id><type>` stream each for strings (UTF-16, or 8-bit in the message's code
page) and binary values.

The subject is the title. From, To, Cc, Bcc, Reply-To and Date are the message's transport headers (PidTagTransport-
MessageHeaders, the original fields of a received message) where it has them, else its properties: the sender's
name and SMTP address, its recipients by their type (To, Cc, Bcc), else its display lists, and the time it was sent,
else delivered. A message class other than a note's (an appointment, a meeting request, a task) is named. The body
is its HTML (PidTagBodyHtml, in its Internet code page), else its compressed RTF (`msg_rtf`): the HTML it
encapsulates, or the RTF itself read by rtf.parse_bytes unless it only repeats the plain text, else the plain text
(PidTagBody), which also stands in for an RTF that is no RTF (counted under block) or reads as nothing.

Attachments are read after the body, as mail.py reads one, by name, media type and bytes: an attachment the HTML
shows by Content-ID is its picture there and not repeated. An attached message (method 5) is read as an embedded
message, an OLE object (method 6) by embedded.storage (a document, a table, an equation); one that is not read is
named and counted under object. A compound file without a property stream is sent to the parser its streams name
(cfb_route), and a .msg that is an Internet message is read by mail.py."""
import mimetypes
import struct
from datetime import datetime, timedelta, timezone
from email import policy, utils
from email.parser import HeaderParser

from .. import embedded, limits
from ..containers.cfb import CfbError, Compound, is_cfb
from ..limits import ReadError
from ..model import Doc, Equation
from . import cfb_route, mail, msg_rtf

PROPS = "__properties_version1.0"
TOP, ATTACHED, CHILD = 32, 24, 8  # header bytes of a property stream before its entries
STRING, STRING8, BINARY, TIME, INT = 0x001F, 0x001E, 0x0102, 0x0040, 0x0003
RECIP, ATTACH, INNER = "__recip_version1.0_#", "__attach_version1.0_#", "__substg1.0_3701000D/"
KINDS = {1: "to", 2: "cc", 3: "bcc"}
NOTE = "IPM.NOTE"
CODEPAGES = {65001: "utf-8", 20127: "ascii", 1200: "utf-16-le", 1201: "utf-16-be", 28591: "cp1252",
             51949: "cp949", 51932: "euc_jp", 20932: "euc_jp", 50220: "iso2022_jp", 50221: "iso2022_jp",
             50222: "iso2022_jp", 936: "gb18030", 54936: "gb18030", 20866: "koi8_r", 21866: "koi8_u"}
EPOCH = datetime(1601, 1, 1, tzinfo=timezone.utc)


def _codec(cp) -> str:
    """The codec of a Windows code page, "" for none."""
    return CODEPAGES.get(cp) or (f"cp{cp}" if cp else "")


def filetime(ticks) -> str:
    """A FILETIME (100 ns since 1601) as an RFC 5322 date, "" for none."""
    try:
        when = EPOCH + timedelta(microseconds=ticks // 10)
    except OverflowError:
        return ""
    return utils.format_datetime(when) if when.year > 1601 else ""


class _Store:
    """The properties of one storage of `cf` (its path prefix `base`), its 8-bit strings in codec `codec`. Outlook
    reads a message from any store of this shape: its recipients, attachments, attached message and OLE object."""

    def __init__(self, cf, base, head, codec=""):
        self.cf, self.base, self.codec, self.fixed = cf, base, codec, {}
        data = self.read(base + PROPS) or b""
        for at in range(head, len(data) - 15, 16):
            typ, pid = struct.unpack_from("<HH", data, at)
            self.fixed[pid] = (typ, data[at + 8:at + 16])

    def read(self, name, cap=limits.CFB_STREAM):
        try:
            if not self.cf.exists(name) or self.cf.size(name) > cap:
                return None
            return self.cf.read(name)
        except (KeyError, CfbError):
            return None

    def stream(self, pid, typ) -> str:
        return f"{self.base}__substg1.0_{pid:04X}{typ:04X}"

    def size(self, pid) -> int:
        try:
            return self.cf.size(self.stream(pid, BINARY)) if self.cf.exists(self.stream(pid, BINARY)) else 0
        except (KeyError, CfbError):
            return 0

    def binary(self, pid, cap=limits.CFB_STREAM) -> bytes | None:
        return self.read(self.stream(pid, BINARY), cap)

    def text(self, pid) -> str:
        data = self.read(self.stream(pid, STRING))
        if data is not None:
            return data.decode("utf-16-le", "replace").split("\0", 1)[0]
        data = self.read(self.stream(pid, STRING8))
        return mail.decode(data.split(b"\0", 1)[0], self.codec) if data else ""

    def int(self, pid):
        typ, v = self.fixed.get(pid, (0, b""))
        return struct.unpack("<i", v[:4])[0] if typ == INT else None

    def time(self, pid) -> str:
        typ, v = self.fixed.get(pid, (0, b""))
        return filetime(struct.unpack("<Q", v)[0]) if typ == TIME else ""

    def recipients(self) -> list:
        return [_Store(self.cf, r, CHILD, self.codec) for r in _children(self.cf, self.base, RECIP)]

    def attachments(self) -> list:
        return [_Store(self.cf, a, CHILD, self.codec) for a in _children(self.cf, self.base, ATTACH)]

    def inner(self):
        """The message attached as this attachment's object, None for none."""
        return _Store(self.cf, self.base + INNER, ATTACHED) if self.cf.exists(self.base + INNER + PROPS) else None

    def ole(self):
        """The OLE object stored as this attachment's object, for embedded.storage; None for none."""
        view = _View(self.cf, self.base + INNER)
        return view if view.names() else None


def _children(cf, base, kind) -> list:
    """The storages named `kind`#<n> directly under `base`, in their numbers' order."""
    found, at = set(), len(base)
    for name in cf.names():
        if name[:at].lower() == base.lower() and name[at:at + len(kind)].lower() == kind.lower():
            found.add(name[at:].split("/", 1)[0])
    return [base + s + "/" for s in sorted(found, key=str.lower)]


def _address(name, addr) -> str:
    name, addr = mail.one(name), mail.one(addr)
    return f"{name} <{addr}>" if name and addr and name != addr else name or addr


def _smtp(*values) -> str:
    return next((v for v in values if "@" in v), "")


class _View:
    """The streams under one storage of a compound file, by their names inside it, for embedded.storage."""

    def __init__(self, cf, base):
        self.cf, self.base = cf, base

    def names(self) -> list:
        at = len(self.base)
        return [n[at:] for n in self.cf.names() if n[:at].lower() == self.base.lower()]

    def exists(self, name) -> bool:
        return self.cf.exists(self.base + name)

    def size(self, name) -> int:
        return self.cf.size(self.base + name)

    def read(self, name) -> bytes:
        if self.cf.size(self.base + name) > limits.EMBED_BYTES:
            raise KeyError(name)
        return self.cf.read(self.base + name)


class Outlook(mail.Mail):
    def message(self, top) -> Doc:
        top.codec = _codec(top.int(0x3FFD) or top.int(0x3FDE))
        doc = Doc(title=mail.one(top.text(0x0037))[:mail.MAX_TITLE])
        props = [(label, v) for label, v in self.fields(top) if v]
        cls = mail.one(top.text(0x001A))
        if cls and not cls.upper().startswith(NOTE):
            props.append(("message class", cls))
        if props:
            doc.meta["properties"] = props
        atts = top.attachments()
        self.cids = {c: a for a in atts if a.int(0x3705) not in (5, 6) and (c := mail.cid(a.text(0x3712)))}
        doc.blocks.extend(self.body(top))
        for a in atts:
            if id(a) not in self.used and not self.ctx.late():
                self.attached(a, doc.blocks)
        doc.notes.update(self.notes)
        return doc

    def fields(self, top):
        sent = top.text(0x007D)
        sent = HeaderParser(policy=policy.default).parsestr(sent) if sent else None
        mine = {"from": _address(top.text(0x0C1A) or top.text(0x0042),
                                 _smtp(top.text(0x5D01), top.text(0x0C1F), top.text(0x5D02), top.text(0x0065))),
                "reply to": top.text(0x0050), "date": top.time(0x0039) or top.time(0x0E06)}
        lists = {"to": [], "cc": [], "bcc": []}
        for r in top.recipients():
            who = _address(r.text(0x3001), _smtp(r.text(0x39FE), r.text(0x3003)))
            if who:
                lists[KINDS.get((r.int(0x0C15) or 1) & 0xFF, "to")].append(who)
        shown = {"to": top.text(0x0E04), "cc": top.text(0x0E03), "bcc": top.text(0x0E02)}
        for kind, who in lists.items():
            mine[kind] = ", ".join(who) or mail.one(shown[kind])
        for name, label in mail.HEADERS:
            yield label, (mail.header(sent, name) if sent is not None else "") or mine[label]

    def body(self, top) -> list:
        data = top.binary(0x1013)
        if data:
            return self.html(mail.decode(data, _codec(top.int(0x3FDE))))
        if text := top.text(0x1013):
            return self.html(text)
        rtf, text = self.rtf(top), top.text(0x1000)
        if rtf is not None and msg_rtf.encapsulates_html(rtf):
            return self.html(msg_rtf.html(rtf))
        if rtf is not None and not (text and msg_rtf.encapsulates_text(rtf)):
            got = self.rich(rtf)
            if got:
                return got
        return mail.plain(text)

    def rtf(self, top) -> bytes | None:
        data = top.binary(0x1009)
        if not data:
            return None
        try:
            return msg_rtf.decompress(data)
        except ValueError:
            self.ctx.skipped["block"] += 1
            return None

    def rich(self, rtf) -> list:
        """The blocks of an RTF body; none, counted under block, when it is no RTF."""
        from . import rtf as reader
        spent = {"images": self.image_bytes}
        try:
            doc = reader.parse_bytes(rtf, self.ctx, spent)
        except ReadError as e:
            if e.kind != "damaged":
                raise
            self.ctx.skipped["block"] += 1
            return []
        self.image_bytes = spent["images"]
        self.notes.update(doc.notes)
        return doc.blocks

    def payload(self, a) -> bytes:
        return a.binary(0x3701, limits.IMAGE_BYTES) or b""

    def attached(self, a, out):
        method = a.int(0x3705)
        name = mail.one(a.text(0x3707) or a.text(0x3704) or a.text(0x3001))
        inner = a.inner() if method == 5 else None
        if inner is not None:
            got = self.embedded(lambda own, path: Outlook(own).message(inner), b"", "", "message")
            if got is not None:
                out.extend(got)
                return
            out.append(mail.attached_line(name or "message", None, "application/vnd.ms-outlook"))
            self.ctx.skipped["object"] += 1
            return
        view = a.ole() if method == 6 else None
        if view is not None:
            return self.ole(view, name, out)
        kind = (a.text(0x370E).lower() or mimetypes.guess_type(name)[0] or "application/octet-stream").strip()
        size = a.size(0x3701)
        data = a.binary(0x3701, limits.EMBED_BYTES)
        self.attach(name, kind, data, size, out, lambda: mail.decode(data or b"", ""))

    def ole(self, view, name, out):
        objs = embedded.of(self.ctx)
        got = None
        if objs.count < limits.EMBED_OBJECTS:
            objs.count += 1
            got = embedded.storage(view, self.ctx, objs.budget())
        if got is not None and got[0] in ("document", "table") and got[1]:
            out.extend(got[1])
        elif got is not None and got[0] == "equation" and got[1]:
            out.append(Equation(got[1]))
        else:
            out.append(mail.attached_line(name or "object", None, "application/x-oleobject"))
            self.ctx.skipped["chart" if got is not None and got[0] == "chart" else "object"] += 1


def parse(path, ctx) -> Doc:
    with open(path, "rb") as f:
        head = f.read(512)
    if not is_cfb(head[:8]):
        if mail.starts(head):
            return mail.parse(path, ctx)
        raise ReadError("damaged", "not an Outlook message")
    with Compound(path) as cf:
        if cf.exists(PROPS):
            return Outlook(ctx).message(_Store(cf, "", TOP))
        other = cfb_route.route(cf, "msg", "not an Outlook message")
    return cfb_route.parse(other, path, ctx)

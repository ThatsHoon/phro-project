"""Outlook personal folders (.pst; .ost, its offline copy): a tree of folders of messages in the node database
containers/pst.py reads ([MS-PST] 2.4: the message store, folders with their hierarchy and contents tables, messages
with their recipient and attachment tables). Each message is read from its properties as msg.py reads an Outlook
message: its headers, its HTML, RTF or plain body, its attachments and the messages attached to it.

The title is the store's name. Each folder that holds messages is a heading of its path from the top of the file,
in the order of its parent's hierarchy table, and its messages follow it in the order of its contents table, each a
"message" Section as in mbox.py: its subject the head, its headers a properties line, then its body. The document's
properties line counts the messages; one that is damaged is counted under message."""
import struct
from pathlib import Path

from .. import embedded, limits
from ..containers import pst
from ..containers.cfb import CfbError, Compound, is_cfb
from ..limits import ReadError
from ..model import Doc, Heading, Para, Section, Text
from . import mail, msg

STORE, ROOT = 0x21, 0x122
HIERARCHY, CONTENTS = 0x0D, 0x0E
RECIPIENTS, ATTACHMENTS = 0x692, 0x671
STRING, STRING8, BINARY, TIME, INT, OBJECT = 0x001F, 0x001E, 0x0102, 0x0040, 0x0003, 0x000D


class Store:
    """The properties of a message, recipient or attachment, in the shape msg.Outlook reads a message from."""

    def __init__(self, props, node=None, codec=""):
        self.props, self.node, self.codec = props, node, codec

    def value(self, pid, typ, cap=limits.CFB_STREAM) -> bytes | None:
        v = self.props.get(pid)
        if v is None or v.type != typ or v.size() > cap:
            return None
        return v.data()

    def text(self, pid) -> str:
        data = self.value(pid, STRING)
        if data is not None:
            return data.decode("utf-16-le", "replace").split("\0", 1)[0]
        data = self.value(pid, STRING8)
        return mail.decode(data.split(b"\0", 1)[0], self.codec) if data else ""

    def int(self, pid):
        data = self.value(pid, INT)
        return struct.unpack("<i", data)[0] if data and len(data) == 4 else None

    def time(self, pid) -> str:
        data = self.value(pid, TIME)
        return msg.filetime(struct.unpack("<Q", data)[0]) if data and len(data) == 8 else ""

    def binary(self, pid, cap=limits.CFB_STREAM) -> bytes | None:
        return self.value(pid, BINARY, cap)

    def size(self, pid) -> int:
        v = self.props.get(pid)
        return v.size() if v is not None and v.type == BINARY else 0

    def recipients(self) -> list:
        table = self.node.sub(RECIPIENTS) if self.node else None
        return [Store(cells, None, self.codec) for _, cells in pst.table(table)] if table else []

    def attachments(self) -> list:
        table = self.node.sub(ATTACHMENTS) if self.node else None
        out = []
        for rid, _ in pst.table(table) if table else []:
            node = self.node.sub(rid)
            if node is not None:
                out.append(Store(pst.pc(node), node, self.codec))
        return out

    def object(self):
        """The subnode this attachment's object (PidTagAttachDataObject) is in, None for none."""
        data = self.value(0x3701, OBJECT)
        return self.node.sub(struct.unpack_from("<I", data)[0]) if data and len(data) >= 4 and self.node else None

    def inner(self):
        node = self.object()
        return Store(pst.pc(node), node) if node is not None else None

    def ole(self):
        node = self.object()
        if node is None or node.size() > limits.EMBED_BYTES:
            return None
        data = node.bytes()
        if not is_cfb(data[:8]):
            return None
        try:
            return Compound(data)
        except CfbError:
            return None


class Folders:
    def __init__(self, file, ctx, doc):
        self.file, self.ctx, self.doc, self.count, self.seen = file, ctx, doc, 0, set()

    def walk(self, nid, path, depth):
        if nid in self.seen or depth > limits.MAX_DEPTH or self.ctx.late():
            return
        self.seen.add(nid)
        node = self.file.node(nid)
        if node is None:
            return
        name = mail.one(Store(pst.pc(node)).text(0x3001))
        here = path + [name] if name and depth else path
        contents = self.file.node(nid & ~0x1F | CONTENTS)
        rows = pst.table(contents) if contents else []
        if rows:
            self.doc.blocks.append(Heading(1, [Text(" / ".join(here) or "Messages")]))
        for rid, _ in rows:
            if self.ctx.late():
                return
            self.message(rid)
        hierarchy = self.file.node(nid & ~0x1F | HIERARCHY)
        for rid, _ in pst.table(hierarchy) if hierarchy else []:
            self.walk(rid, here, depth + 1)

    def message(self, nid):
        self.count += 1
        node = self.file.node(nid)
        try:
            with self.ctx.guard("message"):
                if node is None:
                    raise ReadError("damaged", "a message the node B-tree does not hold")
                got = msg.Outlook(self.ctx).message(Store(pst.pc(node), node))
                props = got.meta.get("properties")
                head = [Para([Text("; ".join(f"{k}: {v}" for k, v in props))])] if props else []
                section = Section("message", title=got.title, number=self.count, blocks=head + got.blocks)
                embedded.rekey([section], got.notes, self.ctx)
                self.doc.blocks.append(section)
        except ReadError as e:
            if e.kind != "damaged":
                raise
            self.ctx.skipped["message"] += 1


def parse(path, ctx) -> Doc:
    file = pst.Pst(Path(path).read_bytes())
    store = file.node(STORE)
    if store is None:
        raise pst.damaged("no message store")
    doc = Doc(title=mail.one(Store(pst.pc(store)).text(0x3001))[:mail.MAX_TITLE])
    folders = Folders(file, ctx, doc)
    folders.walk(ROOT, [], 0)
    doc.meta["properties"] = [("messages", str(folders.count))]
    return doc

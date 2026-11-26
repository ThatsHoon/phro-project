"""Builds Outlook data files for the tests from Microsoft's [MS-PST]: the header, node and block B-trees of 512-byte
pages, encoded data blocks and their trees, subnode trees, heaps on nodes, their B-trees, property contexts and table
contexts, and the message store, folders, messages, recipients and attachments built on them. ANSI and Unicode files,
with no, permutative or cyclic encoding; `heap` and `leaf` shrink heap blocks and heap B-tree leaves so that small
files reach several of each, and the messages in `drop` keep their node but lose its data block. An attachment's
`inner` is a message attached to it or the bytes of its object."""
import struct

from reader.containers import pst

STRING, STRING8, BINARY, TIME, INT, OBJECT = 0x001F, 0x001E, 0x0102, 0x0040, 0x0003, 0x000D
INLINE = (INT, 0x000B)
EIGHT = (TIME, 0x0014)
ROW_ID = 0x67F20003
LTP_ITEM = 3580


class Msg:
    def __init__(self, props, recipients=(), attachments=()):
        self.props, self.recipients, self.attachments = dict(props), list(recipients), list(attachments)


class Att:
    def __init__(self, props, inner=None):
        self.props, self.inner = dict(props), inner


class Folder:
    def __init__(self, name, messages=(), folders=()):
        self.name, self.messages, self.folders = name, list(messages), list(folders)


class Heap:
    def __init__(self, client, limit):
        self.client, self.limit, self.blocks, self.root = client, limit, [[]], 0

    def add(self, data) -> int:
        cur = self.blocks[-1]
        if cur and self.head(len(self.blocks) - 1) + sum(map(len, cur)) + len(data) + 2 * len(cur) + 8 > self.limit:
            self.blocks.append([])
            cur = self.blocks[-1]
        cur.append(data)
        return len(cur) << 5 | (len(self.blocks) - 1) << 16

    @staticmethod
    def head(k) -> int:
        """The size of the header of heap block `k`: HNHDR, HNBITMAPHDR (blocks 8, 136, ...) or HNPAGEHDR."""
        return 12 if not k else 66 if k % 128 == 8 else 2

    def serialize(self) -> list:
        out = []
        for k, items in enumerate(self.blocks):
            head = struct.pack("<HBBI4s", 0, pst.HN, self.client, self.root, bytes(4)) if not k else bytes(self.head(k))
            ends, at = [], len(head)
            for item in items:
                ends.append(at)
                at += len(item)
            ends.append(at)
            body = head + b"".join(items)
            body += bytes(len(body) % 2)
            body = struct.pack("<H", len(body)) + body[2:]
            out.append(body + struct.pack(f"<HH{len(ends)}H", len(items), 0, *ends))
        return out


class Writer:
    def __init__(self, wide=True, crypt=1, codec="cp1251", heap=8000, leaf=LTP_ITEM, drop=()):
        self.wide, self.crypt, self.codec, self.heap, self.leaf, self.drop = wide, crypt, codec, heap, leaf, set(drop)
        self.trailer = 16 if wide else 12
        self.most = 8192 - self.trailer
        self.out = bytearray(1024)
        self.bid_next, self.ltp_next, self.att_next, self.msg_next, self.folder_next = 4, 0x100, 0x40, 0x400, 0x20
        self.blocks, self.nodes, self.dropped = [], [], set()

    def bid(self, internal=False) -> int:
        b = self.bid_next
        self.bid_next += 4
        return b | (pst.INTERNAL if internal else 0)

    def block(self, data, internal=False) -> int:
        bid = self.bid(internal)
        raw = data
        if not internal and self.crypt == 1:
            raw = data.translate(pst.R)
        elif not internal and self.crypt == 2:
            raw = pst.cyclic(data, bid & 0xFFFFFFFF)
        self.out += bytes(-len(self.out) % 64)
        ib = len(self.out)
        tail = struct.pack("<HHIQ", len(raw), 0, 0, bid) if self.wide else struct.pack("<HHII", len(raw), 0, bid, 0)
        self.out += raw + bytes(-(len(raw) + self.trailer) % 64) + tail
        self.blocks.append((bid, ib, len(raw)))
        return bid

    def data(self, chunks) -> int:
        """The data tree of the blocks `chunks`, one block each."""
        if not chunks:
            return 0
        if len(chunks) == 1:
            return self.block(chunks[0])
        total = sum(map(len, chunks))
        bids = [self.block(c) for c in chunks]
        size = 8 if self.wide else 4
        per = (self.most - 8) // size
        level = 1
        while len(bids) > 1 or level == 1:
            bids = [self.block(struct.pack("<BBHI", 1, level, len(group), total) + b"".join(
                b.to_bytes(size, "little") for b in group), True) for group in
                [bids[i:i + per] for i in range(0, len(bids), per)]]
            level += 1
        return bids[0]

    def spread(self, data) -> int:
        """The data tree of `data`, cut into the largest blocks."""
        return self.data([data[i:i + self.most] for i in range(0, len(data), self.most)])

    def subnodes(self, entries) -> int:
        if not entries:
            return 0
        fmt = "<QQQ" if self.wide else "<III"
        head = struct.pack("<BBH", 2, 0, len(entries)) + (bytes(4) if self.wide else b"")
        return self.block(head + b"".join(struct.pack(fmt, *e) for e in sorted(entries)), True)

    def ltp_nid(self) -> int:
        self.ltp_next += 1
        return self.ltp_next << 5 | 0x1F

    def encode(self, typ, value) -> bytes:
        if typ == STRING:
            return value.encode("utf-16-le")
        if typ == STRING8:
            return value.encode(self.codec)
        if typ in INLINE:
            return struct.pack("<i", value)
        if typ in EIGHT:
            return struct.pack("<Q", value)
        return value

    def typed(self, typ):
        return STRING8 if typ == STRING and not self.wide else typ

    def hnid(self, heap, typ, raw, subs) -> int:
        if typ in INLINE:
            return int.from_bytes(raw[:4], "little")
        if not raw:
            return 0
        if len(raw) <= LTP_ITEM:
            return heap.add(raw)
        nid = self.ltp_nid()
        subs.append((nid, self.spread(raw), 0))
        return nid

    def bth(self, heap, key, ent, records) -> int:
        per = max(1, self.leaf // (key + ent))
        leaves = [records[i:i + per] for i in range(0, len(records), per)]
        levels, root = 0, 0
        if len(leaves) == 1:
            root = heap.add(b"".join(k + d for k, d in leaves[0]))
        elif leaves:
            hids = [heap.add(b"".join(k + d for k, d in leaf)) for leaf in leaves]
            root = heap.add(b"".join(leaf[0][0] + struct.pack("<I", h) for leaf, h in zip(leaves, hids)))
            levels = 1
        return heap.add(struct.pack("<BBBBI", pst.BTH, key, ent, levels, root))

    def pc(self, props, subs) -> int:
        heap = Heap(pst.PC, self.heap)
        records = []
        for pid, (typ, value) in sorted(props.items()):
            typ = self.typed(typ)
            records.append((struct.pack("<H", pid), struct.pack("<HI", typ, self.hnid(
                heap, typ, self.encode(typ, value), subs))))
        heap.root = self.bth(heap, 2, 6, records)
        return self.data(heap.serialize())

    def tc(self, columns, rows) -> tuple:
        """(data BID, subnode BID) of a table context of `columns` [(pid, type)] and `rows` [(row id, {pid: value})]."""
        heap, subs = Heap(pst.TC, self.heap), []
        columns = [(pid, self.typed(typ)) for pid, typ in columns]
        descs, at = [(ROW_ID, 0, 4, 0)], 4
        for bit, (pid, typ) in enumerate(columns, 1):
            size = 8 if typ in EIGHT else 4
            descs.append((pid << 16 | typ, at, size, bit))
            at += size
        size = at + (len(descs) + 7) // 8
        matrix = []
        for rid, values in rows:
            row = bytearray(size)
            struct.pack_into("<I", row, 0, rid)
            row[at] |= 0x80
            for (pid, typ), (tag, ib, cb, bit) in zip(columns, descs[1:]):
                if pid not in values:
                    continue
                raw = self.encode(typ, values[pid])
                cell = raw if typ in EIGHT else struct.pack("<I", self.hnid(heap, typ, raw, subs))
                row[ib:ib + cb] = cell
                row[at + bit // 8] |= 0x80 >> bit % 8
            matrix.append(bytes(row))
        rows_hnid = 0
        if matrix and len(matrix) * size <= LTP_ITEM:
            rows_hnid = heap.add(b"".join(matrix))
        elif matrix:
            per = self.most // size
            rows_hnid = self.ltp_nid()
            subs.append((rows_hnid, self.data([b"".join(matrix[i:i + per]) for i in range(0, len(matrix), per)]), 0))
        index = sorted((struct.pack("<I", rid), k.to_bytes(4 if self.wide else 2, "little"))
                       for k, (rid, _) in enumerate(rows))
        hid_index = self.bth(heap, 4, 4 if self.wide else 2, index)
        info = struct.pack("<BB4HIII", pst.TC, len(descs), at, at, at, size, hid_index, rows_hnid, 0)
        heap.root = heap.add(info + b"".join(struct.pack("<IHBB", *d) for d in descs))
        return self.data(heap.serialize()), self.subnodes(subs)

    def node(self, nid, data, sub, parent=0):
        self.nodes.append((nid, data, sub, parent))

    def message(self, m) -> tuple:
        subs = []
        if m.recipients:
            data, sub = self.tc([(0x3001, STRING), (0x39FE, STRING), (0x0C15, INT)], [
                (k, {p: v for p, (_, v) in r.items()}) for k, r in enumerate(m.recipients)])
            subs.append((0x692, data, sub))
        rows = []
        for a in m.attachments:
            self.att_next += 1
            nid, asubs, props = self.att_next << 5 | 0x05, [], dict(a.props)
            if a.inner is not None:
                inner = self.ltp_nid()
                data, sub = self.message(a.inner) if isinstance(a.inner, Msg) else (self.spread(a.inner), 0)
                asubs.append((inner, data, sub))
                props[0x3701] = (OBJECT, struct.pack("<II", inner, 0))
            subs.append((nid, self.pc(props, asubs), self.subnodes(asubs)))
            rows.append((nid, {0x3705: props.get(0x3705, (INT, 1))[1]}))
        if m.attachments:
            data, sub = self.tc([(0x3705, INT)], rows)
            subs.append((0x671, data, sub))
        return self.pc(m.props, subs), self.subnodes(subs)

    def folder(self, nid, f, parent):
        self.node(nid, self.pc({0x3001: (STRING, f.name)}, []), 0, parent)
        kids = []
        for sub in f.folders:
            self.folder_next += 1
            kids.append((self.folder_next << 5 | 0x02, sub))
        self.node(nid & ~0x1F | 0x0D, *self.tc([(0x3001, STRING)], [(k, {0x3001: s.name}) for k, s in kids]), nid)
        self.msg_next += len(f.messages)
        mids = [(self.msg_next - k) << 5 | 0x04 for k in range(len(f.messages))]
        self.node(nid & ~0x1F | 0x0E, *self.tc([(0x0037, STRING)], [
            (mid, {0x0037: m.props.get(0x0037, (STRING, ""))[1]}) for mid, m in zip(mids, f.messages)]), nid)
        for mid, m in zip(mids, f.messages):
            data, sub = self.message(m)
            if m in self.drop:
                self.dropped.add(data)
            self.node(mid, data, sub, nid)
        for k, sub in kids:
            self.folder(k, sub, nid)

    def page(self, entries, size, level, kind) -> tuple:
        area = 488 if self.wide else 496
        self.out += bytes(-len(self.out) % 512)
        ib, bid = len(self.out), self.bid()
        body = b"".join(entries).ljust(area, b"\0") + struct.pack("<BBBB", len(entries), area // size, size, level)
        body += bytes(4) if self.wide else b""
        tail = struct.pack("<BBHIQ", kind, kind, 0, 0, bid) if self.wide else struct.pack(
            "<BBHII", kind, kind, 0, bid, 0)
        self.out += body + tail
        return bid, ib

    def btree(self, entries, kind) -> tuple:
        """(BID, offset) of the root page of a B-tree of `entries` [(key, entry bytes)]."""
        area = 488 if self.wide else 496
        size = len(entries[0][1])
        per = area // size
        pages = [(group[0][0],) + self.page([e for _, e in group], size, 0, kind)
                 for group in [entries[i:i + per] for i in range(0, len(entries), per)]]
        level, fmt = 1, "<QQQ" if self.wide else "<III"
        while len(pages) > 1:
            per = area // struct.calcsize(fmt)
            groups = [pages[i:i + per] for i in range(0, len(pages), per)]
            pages = [(g[0][0],) + self.page([struct.pack(fmt, *p) for p in g], struct.calcsize(fmt), level, kind)
                     for g in groups]
            level += 1
        return pages[0][1:]

    def file(self, store, root) -> bytes:
        self.node(0x21, self.pc({0x3001: (STRING, store)}, []), 0)
        self.folder(0x122, root, 0x122)
        nf = "<QQQI4x" if self.wide else "<IIII"
        nbt = self.btree(sorted((n[0], struct.pack(nf, *n)) for n in self.nodes), pst.NBT_PAGE)
        bf = "<QQHH4x" if self.wide else "<IIHH"
        bbt = self.btree(sorted((b[0], struct.pack(bf, *b, 2)) for b in self.blocks if b[0] not in self.dropped),
                         pst.BBT_PAGE)
        out = self.out
        out[0:4], out[8:10] = b"!BDN", b"SM"
        if self.wide:
            struct.pack_into("<H", out, 10, 23)
            struct.pack_into("<QQQQ", out, 216, *nbt, *bbt)
            out[513] = self.crypt
        else:
            struct.pack_into("<H", out, 10, 14)
            struct.pack_into("<IIII", out, 184, *nbt, *bbt)
            out[461] = self.crypt
        return bytes(out)


def build(store, root, **kw) -> bytes:
    return Writer(**kw).file(store, root)

"""Outlook personal folders (.pst, .ost), written from Microsoft's open specification [MS-PST]: the node database
(2.2: the header, the node and block B-trees of 512-byte pages, data blocks and their trees, subnode trees, the
permutative and cyclic encodings of 5.1 and 5.2) and the lists, tables and properties built on it (2.3: the heap on
a node, its B-trees, property contexts and table contexts). ANSI (version 14 and 15) and Unicode (23) files are read;
the 4 KiB pages of a version 36 file are not in the specification.

A `Node` is a node's data blocks and its subnodes. `pc(node)` gives its property context, `table(node)` its table
context's rows; both as {property id: Value}, a Value being the property's type and a way to its bytes."""
import struct

from .. import limits
from ..limits import ReadError

ANSI, UNICODE = (14, 15), 23
PAGE = 512
NBT_PAGE, BBT_PAGE = 0x81, 0x80
INTERNAL = 2
HN, BTH, PC, TC = 0xEC, 0xB5, 0xBC, 0x7C
HID = 0
INLINE = frozenset({0x0002, 0x0003, 0x0004, 0x000A, 0x000B})
EIGHT = frozenset({0x0005, 0x0006, 0x0007, 0x0014, 0x0040})
MAX_ENTRIES = 8_000_000
CRYPT = bytes.fromhex(
    "41361362a8216ebbf416cc047f64e85d1ef2cb2a74c55e35d295479e962d9a884c7d843fdbac31b6485ff6c4d8398be7233b388ec8c1df25"
    "b120a546604e9cfbaad35651457c550007c92b9d859b09a08fadb30f63ab894bd7a7155a716642bf264a6b98faea7753b270052cfd593a86"
    "7ece06eb827857c78d43afb41cd45bcde2e9274fc3087280cfb0eff5286dbe304d3492d50e3c2232e5e4f99fc2d10a8112e1ee918376e397"
    "e6618a1779a4b7dc907a5c8c02a6ca69de501a1193b9528758fced1d37491b6ae0293399bd6cd994f340546ff0c673b8d63e6518441fdd67"
    "10f10c19ecae03a1147ba90bfff8a3c0a201f72ebc2468750dfeba2fb5d0da3d14530f56b3c87a9ceb65481716159f02cc547c83000d0c0b"
    "a262a876dbd9edc7c5a4dcac8574d6d0a79bae9a967166c36399b8dd73928e847da55ed15d93b1575150808952944f4e0a6bbc8d7f6e4746"
    "4140440111cb033ff7f4e1a98f3c3af9fbf0193082092ec99da08649ee6f4d6dc42d813425871b88aafc06a11238fd4c4272641337246a75"
    "7743ffe6b44b365ce4d8353d45b92cecb7312b290768a30e697b189e2139be281a5b78f523ca2ab0af3efe048ce7e5983295d3f64ae8a6ea"
    "e9f3d52f7020f21f0567ad5510cecde3273bdabad7c226d4911dd21c2233f8faf15aefcf90b68bb5bdc0bf08971e6ce261e0c6c159abbb58"
    "de5fdf60797eb28a47f1b4e60b6a7248854e9eebe2f89453e0bba002e85a09abdbe3bac67cc310dd39059630f53760828cc9134a6b1df3fb"
    "8f2697ca911701c4322d6e3195ffd923d1005e79dc443b1a28c5615720903d83b943be67d2464276c06d5b7eb20f16293ca903540dda5ddf"
    "f6b7c762cd8d06d3695c86d614f7a56675acb1e94521700c879f74a4224c6fbf1f56aa2eb3783350b0a392bccf191ca763cb1e4d3e4b1b9b"
    "4fe7f0eead3ab55904ea40552551e57a893868527bfc27aed7bdfa07f4cc8e5fef359c842b15d5773449b6120a7f7188fd9d18417d93d858"
    "2ccefe24afdeb836c8a180a69998a82f0e816573e4c2a28ad4e111d0088b2af2ed9a643fc16cf9ec")
R, S, I = CRYPT[:256], CRYPT[256:512], CRYPT[512:]


def damaged(why):
    return ReadError("damaged", f"Outlook data file: {why}")


def cyclic(data: bytes, key: int) -> bytes:
    """NDB_CRYPT_CYCLIC (MS-PST 5.2), its key the low 32 bits of the block's BID."""
    w = (key ^ key >> 16) & 0xFFFF
    out = bytearray(len(data))
    for k, b in enumerate(data):
        b = R[(b + w) & 0xFF]
        b = S[(b + (w >> 8)) & 0xFF]
        b = I[(b - (w >> 8)) & 0xFF]
        out[k] = (b - w) & 0xFF
        w = (w + 1) & 0xFFFF
    return bytes(out)


class Pst:
    def __init__(self, data: bytes):
        if len(data) < PAGE or data[:4] != b"!BDN" or data[8:10] != b"SM":
            raise damaged("no header")
        ver = struct.unpack_from("<H", data, 10)[0]
        if ver in ANSI:
            self.wide, crypt, nbt, bbt = False, data[461], struct.unpack_from("<I", data, 188)[0], \
                struct.unpack_from("<I", data, 196)[0]
        elif ver == UNICODE:
            self.wide, crypt, nbt, bbt = True, data[513], struct.unpack_from("<Q", data, 224)[0], \
                struct.unpack_from("<Q", data, 240)[0]
        elif ver == 36:
            raise ReadError("unsupported", "an Outlook data file with 4 KiB pages")
        else:
            raise damaged(f"version {ver}")
        if crypt not in (0, 1, 2):
            raise ReadError("encrypted", "an Outlook data file whose blocks are encrypted")
        self.data, self.crypt, self.walked = data, crypt, 0
        self.trailer = 16 if self.wide else 12
        self.nodes, self.blocks = {}, {}
        self.tree(nbt, NBT_PAGE, self.node_entry, 0, set())
        self.tree(bbt, BBT_PAGE, self.block_entry, 0, set())

    def u(self, fmt, at):
        if at < 0 or at + struct.calcsize(fmt) > len(self.data):
            raise damaged("a structure past the end of the file")
        return struct.unpack_from(fmt, self.data, at)

    def tree(self, ib, kind, leaf, depth, seen):
        """Walk the B-tree page at `ib` (MS-PST 2.2.2.7.7), handing each leaf entry's offset to `leaf`."""
        if ib in seen or depth > limits.MAX_DEPTH:
            raise damaged("a B-tree page loops")
        seen.add(ib)
        meta = ib + (488 if self.wide else 496)
        n, _, size, level = self.u("<BBBB", meta)
        ptype, repeat = self.u("<BB", ib + PAGE - self.trailer)
        if ptype != kind or repeat != kind or not size or n * size > meta - ib:
            raise damaged("a B-tree page")
        for k in range(n):
            at = ib + k * size
            self.walked += 1
            if self.walked > MAX_ENTRIES:
                raise ReadError("too_large", f"{limits.BIG_PART}: more than {MAX_ENTRIES} B-tree entries")
            if level:
                child = self.u("<Q", at + 16)[0] if self.wide else self.u("<I", at + 8)[0]
                self.tree(child, kind, leaf, depth + 1, seen)
            else:
                leaf(at)

    def node_entry(self, at):
        if self.wide:
            nid, data, sub, parent = self.u("<QQQI", at)
        else:
            nid, data, sub, parent = self.u("<IIII", at)
        self.nodes[nid & 0xFFFFFFFF] = (data, sub, parent)

    def block_entry(self, at):
        bid, ib, cb = self.u("<QQH", at) if self.wide else self.u("<IIH", at)
        self.blocks[bid & ~1] = (ib, cb)

    def block(self, bid) -> bytes:
        found = self.blocks.get(bid & ~1)
        if found is None:
            raise damaged("a block the block B-tree does not hold")
        ib, cb = found
        if ib + cb > len(self.data):
            raise damaged("a block past the end of the file")
        raw = self.data[ib:ib + cb]
        if bid & INTERNAL or not self.crypt:
            return raw
        if self.crypt == 1:
            return raw.translate(I)
        return cyclic(raw, bid & 0xFFFFFFFF)

    def length(self, bid) -> int:
        """The size of the data the data tree at `bid` holds, read from its head alone."""
        if not bid:
            return 0
        if not bid & INTERNAL:
            found = self.blocks.get(bid & ~1)
            return found[1] if found else 0
        raw = self.block(bid)
        return struct.unpack_from("<I", raw, 4)[0] if len(raw) >= 8 else 0

    def stream(self, bid, depth=0) -> list:
        """The data blocks of the data tree at `bid` (2.2.2.8.3.2), in order."""
        if not bid:
            return []
        raw = self.block(bid)
        if not bid & INTERNAL:
            return [raw]
        if depth > 2 or len(raw) < 8 or raw[0] != 1:
            raise damaged("a data tree block")
        n, size = struct.unpack_from("<H", raw, 2)[0], 8 if self.wide else 4
        if 8 + n * size > len(raw):
            raise damaged("a data tree block")
        out = []
        for k in range(n):
            out.extend(self.stream(int.from_bytes(raw[8 + k * size:8 + (k + 1) * size], "little"), depth + 1))
        return out

    def subnodes(self, bid, depth=0) -> dict:
        """{subnode id: (data BID, subnode BID)} of the subnode tree at `bid` (2.2.2.8.3.3)."""
        if not bid:
            return {}
        raw = self.block(bid)
        if depth > 1 or len(raw) < 4 or raw[0] != 2:
            raise damaged("a subnode block")
        level, n = raw[1], struct.unpack_from("<H", raw, 2)[0]
        start, size = (8, 24 if not level else 16) if self.wide else (4, 12 if not level else 8)
        if start + n * size > len(raw):
            raise damaged("a subnode block")
        out = {}
        fmt = ("<QQQ" if not level else "<QQ") if self.wide else ("<III" if not level else "<II")
        for k in range(n):
            entry = struct.unpack_from(fmt, raw, start + k * size)
            if level:
                out.update(self.subnodes(entry[1], depth + 1))
            else:
                out[entry[0] & 0xFFFFFFFF] = entry[1:]
        return out

    def node(self, nid):
        found = self.nodes.get(nid)
        return Node(self, found[0], found[1]) if found else None


class Node:
    def __init__(self, pst, data, sub):
        self.pst, self.data_bid, self.sub_bid = pst, data, sub
        self._blocks = self._subs = None

    def blocks(self) -> list:
        if self._blocks is None:
            self._blocks = self.pst.stream(self.data_bid)
        return self._blocks

    def sub(self, nid):
        if self._subs is None:
            self._subs = self.pst.subnodes(self.sub_bid)
        found = self._subs.get(nid)
        return Node(self.pst, found[0], found[1]) if found else None

    def bytes(self) -> bytes:
        return b"".join(self.blocks())

    def size(self) -> int:
        return self.pst.length(self.data_bid)


class Heap:
    """The heap on a node (MS-PST 2.3.1)."""

    def __init__(self, node, client):
        self.node, self.blocks = node, node.blocks()
        if not self.blocks or len(self.blocks[0]) < 12:
            raise damaged("an empty heap")
        _, sig, kind, self.root = struct.unpack_from("<HBBI", self.blocks[0])
        if sig != HN or kind != client:
            raise damaged("a heap of another kind")

    def item(self, hid) -> bytes:
        if hid & 0x1F != HID:
            raise damaged("a heap reference that is a node")
        index, at = (hid >> 5) & 0x7FF, hid >> 16
        if at >= len(self.blocks) or not index:
            raise damaged("a heap item past its blocks")
        b = self.blocks[at]
        if len(b) < 2:
            raise damaged("a heap block")
        page = struct.unpack_from("<H", b)[0]
        if page + 4 > len(b):
            raise damaged("a heap page map")
        count = struct.unpack_from("<H", b, page)[0]
        if index > count or page + 6 + 2 * count > len(b):
            raise damaged("a heap item past its page map")
        a, z = struct.unpack_from("<HH", b, page + 2 + 2 * index)
        if not a <= z <= len(b):
            raise damaged("a heap item")
        return b[a:z]

    def value(self, hnid) -> bytes:
        """The bytes an HNID names: a heap item, or the data of a subnode of the heap's node."""
        if not hnid:
            return b""
        if hnid & 0x1F == HID:
            return self.item(hnid)
        sub = self.node.sub(hnid)
        if sub is None:
            raise damaged("a value in a subnode the node does not have")
        return sub.bytes()

    def records(self, hid) -> list:
        """(key, data) of the B-tree on the heap whose header is at `hid` (2.3.2)."""
        head = self.item(hid)
        if len(head) < 8 or head[0] != BTH:
            raise damaged("a heap B-tree header")
        key, size, levels, root = head[1], head[2], head[3], struct.unpack_from("<I", head, 4)[0]
        out = []
        self._records(root, key, size, levels, out, 0)
        return out

    def _records(self, hid, key, size, level, out, depth):
        if not hid:
            return
        if depth > limits.MAX_DEPTH:
            raise damaged("a heap B-tree loops")
        raw = self.item(hid)
        step = key + (4 if level else size)
        for at in range(0, len(raw) - step + 1, step):
            if level:
                self._records(struct.unpack_from("<I", raw, at + key)[0], key, size, level - 1, out, depth + 1)
            else:
                out.append((raw[at:at + key], raw[at + key:at + step]))


class Value:
    """A property's type and its bytes: those held in place, or those an HNID names in `heap`."""
    __slots__ = ("type", "raw", "heap", "hnid", "_data")

    def __init__(self, typ, raw=b"", heap=None, hnid=0):
        self.type, self.raw, self.heap, self.hnid, self._data = typ, raw, heap, hnid, None

    def size(self) -> int:
        if self.heap is None:
            return len(self.raw)
        if self.hnid & 0x1F == HID:
            return len(self.heap.item(self.hnid)) if self.hnid else 0
        sub = self.heap.node.sub(self.hnid)
        return sub.size() if sub else 0

    def data(self) -> bytes:
        if self.heap is None:
            return self.raw
        if self._data is None:
            self._data = self.heap.value(self.hnid)
        return self._data


def pc(node) -> dict:
    """{property id: Value} of the property context on `node` (2.3.3)."""
    heap = Heap(node, PC)
    out = {}
    for key, data in heap.records(heap.root):
        if len(key) != 2 or len(data) != 6:
            raise damaged("a property context record")
        pid = struct.unpack("<H", key)[0]
        typ, hnid = struct.unpack("<HI", data)
        out[pid] = Value(typ, data[2:]) if typ in INLINE else Value(typ, b"", heap, hnid)
    return out


def table(node) -> list:
    """(row id, {property id: Value}) of each row of the table context on `node` (2.3.4), in its row matrix's order."""
    heap = Heap(node, TC)
    info = heap.item(heap.root)
    if len(info) < 22 or info[0] != TC:
        raise damaged("a table context header")
    count = info[1]
    ends = struct.unpack_from("<4H", info, 2)
    index, rows = struct.unpack_from("<II", info, 10)
    if 22 + 8 * count > len(info):
        raise damaged("a table context's columns")
    cols = [struct.unpack_from("<IHBB", info, 22 + 8 * k) for k in range(count)]
    size = ends[3]
    if not rows or not size:
        return []
    if rows & 0x1F == HID:
        blocks = [heap.item(rows)]
    else:
        sub = node.sub(rows)
        if sub is None:
            raise damaged("a row matrix the node does not have")
        blocks = sub.blocks()
    per = [len(b) // size for b in blocks]
    order = []
    for key, data in heap.records(index) if index else []:
        at = int.from_bytes(data, "little")
        order.append((at, struct.unpack("<I", key)[0]))
    order.sort()
    out = []
    for at, rid in order:
        k = 0
        while k < len(per) and at >= per[k]:
            at -= per[k]
            k += 1
        if k >= len(per):
            raise damaged("a row past its row matrix")
        row = blocks[k][at * size:(at + 1) * size]
        cells = {}
        for tag, ib, cb, bit in cols:
            if ends[2] + bit // 8 >= size or not row[ends[2] + bit // 8] & 0x80 >> bit % 8 or ib + cb > size:
                continue
            typ = tag & 0xFFFF
            raw = row[ib:ib + cb]
            if typ in INLINE or typ in EIGHT:
                cells[tag >> 16] = Value(typ, raw)
            else:
                cells[tag >> 16] = Value(typ, b"", heap, int.from_bytes(raw[:4], "little"))
        out.append((rid, cells))
    return out

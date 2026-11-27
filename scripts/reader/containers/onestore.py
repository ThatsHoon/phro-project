"""The OneNote revision store (.one), written from Microsoft's open specifications [MS-ONESTORE] and, for its
alternative packaging, [MS-FSSHTTPB]. Both encodings come to one model (`read`): the object spaces by id, each holding
the objects of its current revision in the default context and its root objects by role. An object is its JCID, its
property set (MS-ONESTORE 2.6.1: {property id: value}, an object, object space or context reference given as its
extended GUID) and, for a file data object, the file's bytes and extension.

The revision store file (MS-ONESTORE 2.3 to 2.6) is a header, a transaction log that says how many file nodes of each
list are committed, and file node lists chained in fragments. A OneNote 2007 section declares its objects in the
revision itself, as a .onetoc2 does (RevisionManifestStart4FND), where 2010 puts them in object groups. The
alternative packaging (2.7, 2.8) carries the same revisions as FSSHTTPB data elements: a storage index maps cells
(object spaces) to cell manifests and revisions to revision manifests, and an object group's objects come as
declarations paired with their data, partition 4 the JCID and partition 1 the property set."""
import struct
import uuid

from .. import limits
from ..limits import ReadError

FILE_TYPE = uuid.UUID("7B5C52E4-D88C-4DA7-AEB1-5378D02996D3").bytes_le
NATIVE = uuid.UUID("109ADD3F-911B-49F5-A5D0-1791EDC8AED8").bytes_le
PACKAGE = uuid.UUID("638DE92F-A6D4-4BC1-9A36-B3FC2511A5B7").bytes_le
DEFAULT_CONTEXT = (uuid.UUID("84DEFAB9-AAA3-4A0D-A3A8-520C77AC7073").bytes_le, 1)
DATA_ROOT = (DEFAULT_CONTEXT[0], 2)
ROOT_ROLE = uuid.UUID("4A3717F8-1C14-49E7-9526-81D942DE1741").bytes_le
NIL = (bytes(16), 0)
NIL_REF = 0xFFFFFFFFFFFFFFFF
JCID_GRAPH = 0x60000  # JCID.IsPropertySet | JCID.IsGraphNode (MS-ONESTORE 2.6.14)
LIST_MAGIC = 0xA4567AB1F5F7F4C4
MAX_NODES = 4_000_000
MAX_ITEMS = 4_000_000
EXTENSION = 0x1C003424
ENCRYPTION_KEY = 3


def damaged(why):
    return ReadError("damaged", f"OneNote: {why}")


class Obj:
    __slots__ = ("jcid", "props", "data", "ext")

    def __init__(self, jcid, props, data=None, ext=""):
        self.jcid, self.props, self.data, self.ext = jcid, props, data, ext


class Space:
    def __init__(self):
        self.objects, self.roots = {}, {}


class _Refs:
    """The object, object space and context references a property set takes in order, already resolved."""

    def __init__(self, oids, osids, ctxs):
        self.lists, self.at = (oids, osids, ctxs), [0, 0, 0]

    def take(self, k, n=1):
        a = self.at[k]
        if a + n > len(self.lists[k]):
            raise damaged("a property set names more references than its object has")
        self.at[k] = a + n
        return self.lists[k][a:a + n]


def property_set(buf, at, refs, depth=0):
    """({property id: value}, end) of the PropertySet at buf[at] (MS-ONESTORE 2.6.7)."""
    if depth > limits.MAX_DEPTH:
        raise damaged("property sets nested too deeply")
    if at + 2 > len(buf):
        raise damaged("a property set past its end")
    count = struct.unpack_from("<H", buf, at)[0]
    if at + 2 + 4 * count > len(buf):
        raise damaged("a property set past its end")
    prids = struct.unpack_from(f"<{count}I", buf, at + 2)
    at += 2 + 4 * count
    out = {}

    def u32():
        nonlocal at
        if at + 4 > len(buf):
            raise damaged("a property past its end")
        at += 4
        return struct.unpack_from("<I", buf, at - 4)[0]

    for p in prids:
        kind = (p >> 26) & 0x1F
        if kind == 1:
            v = None
        elif kind == 2:
            v = bool(p >> 31)
        elif kind in (3, 4, 5, 6):
            n = (1, 2, 4, 8)[kind - 3]
            if at + n > len(buf):
                raise damaged("a property past its end")
            v = int.from_bytes(buf[at:at + n], "little")
            at += n
        elif kind == 7:
            n = u32()
            if at + n > len(buf):
                raise damaged("a property past its end")
            v = bytes(buf[at:at + n])
            at += n
        elif kind in (8, 0xA, 0xC):
            v = refs.take((kind - 8) // 2)[0]
        elif kind in (9, 0xB, 0xD):
            v = refs.take((kind - 9) // 2, u32())
        elif kind == 0x10:
            n, v = u32(), []
            if n:
                u32()
                for _ in range(n):
                    sub, at = property_set(buf, at, refs, depth + 1)
                    v.append(sub)
        elif kind == 0x11:
            v, at = property_set(buf, at, refs, depth + 1)
        else:
            raise damaged(f"property type {kind:#x}")
        out[p & 0x7FFFFFFF] = v
    return out, at


def _streams(buf):
    """The ObjectSpaceObjectPropSet's CompactID streams of objects, object spaces and contexts, and where its property
    set starts (2.6.1): the object space stream is there unless the first header's bit 31 says otherwise, the context
    stream only when the object space header's bit 30 says so."""
    at = 0

    def stream():
        nonlocal at
        if at + 4 > len(buf):
            raise damaged("an object's reference stream past its end")
        h = struct.unpack_from("<I", buf, at)[0]
        n = h & 0xFFFFFF
        if at + 4 + 4 * n > len(buf):
            raise damaged("an object's reference stream past its end")
        at += 4 + 4 * n
        return list(struct.unpack_from(f"<{n}I", buf, at - 4 * n)), h

    oids, h = stream()
    osids, ctxs = [], []
    if not h >> 31:
        osids, h = stream()
        if (h >> 30) & 1:
            ctxs, _ = stream()
    return oids, osids, ctxs, at


class _Native:
    def __init__(self, data):
        self.data = data
        self.nodes = 0
        self.counts = self._log()

    def u(self, fmt, at):
        if at < 0 or at + struct.calcsize(fmt) > len(self.data):
            raise damaged("a structure past the end of the file")
        return struct.unpack_from(fmt, self.data, at)

    def _log(self) -> dict:
        """{file node list id: committed node count} from the transaction log (2.3.3). A fragment's next reference
        follows its last whole entry, so it sits before the fragment's end when the entries leave bytes over."""
        transactions = self.u("<I", 96)[0]
        stp, cb = self.u("<QI", 160)
        counts, done, seen = {}, 0, set()
        while stp not in (0, NIL_REF) and done < transactions and stp not in seen:
            seen.add(stp)
            if cb < 12:
                raise damaged("transaction log fragment")
            n = (cb - 12) // 8
            for i in range(n):
                src, value = self.u("<II", stp + 8 * i)
                if src == 1:
                    done += 1
                    if done >= transactions:
                        break
                elif src:
                    counts[src] = value
            stp, cb = self.u("<QI", stp + 8 * n)
        return counts

    def ref(self, at, stp_form, cb_form):
        if stp_form == 0:
            stp, at = self.u("<Q", at)[0], at + 8
        elif stp_form == 1:
            stp, at = self.u("<I", at)[0], at + 4
        elif stp_form == 2:
            stp, at = self.u("<H", at)[0] * 8, at + 2
        else:
            stp, at = self.u("<I", at)[0] * 8, at + 4
        if cb_form == 0:
            cb, at = self.u("<I", at)[0], at + 4
        elif cb_form == 1:
            cb, at = self.u("<Q", at)[0], at + 8
        elif cb_form == 2:
            cb, at = self.u("<B", at)[0] * 8, at + 1
        else:
            cb, at = self.u("<H", at)[0] * 8, at + 2
        return (stp, cb), at

    def nodes_of(self, ref) -> list:
        """[(file node id, reference or None, body)] of the file node list at `ref`, its committed nodes only."""
        out, seen, list_id = [], set(), None
        stp, cb = ref
        while stp not in (0, NIL_REF) and cb and stp not in seen:
            seen.add(stp)
            magic, lid, _ = self.u("<QII", stp)
            if magic != LIST_MAGIC or (list_id is not None and lid != list_id) or cb < 36:
                raise damaged("file node list fragment")
            list_id, end, at = lid, stp + cb - 20, stp + 16
            want = self.counts.get(lid)
            while at + 4 <= end and (want is None or len(out) < want):
                h = self.u("<I", at)[0]
                fid, size = h & 0x3FF, (h >> 10) & 0x1FFF
                if fid in (0, 0xFF) or size < 4 or at + size > end:
                    break
                self.nodes += 1
                if self.nodes > MAX_NODES:
                    raise ReadError("too_large", f"{limits.BIG_PART}: more than {MAX_NODES} OneNote file nodes")
                body, r = at + 4, None
                if (h >> 27) & 0xF in (1, 2):
                    r, body = self.ref(body, (h >> 23) & 3, (h >> 25) & 3)
                out.append((fid, r, self.data[body:at + size]))
                at += size
            if want is not None and len(out) >= want:
                break
            stp, cb = self.u("<QI", stp + cb - 20)
        return out

    def chunk(self, ref) -> bytes:
        stp, cb = ref
        if stp + cb > len(self.data):
            raise damaged("a chunk past the end of the file")
        return self.data[stp:stp + cb]

    def run(self):
        root, spaces, stores = None, {}, {}
        top = self.nodes_of(self.u("<QI", 172))
        for fid, r, body in top:
            if fid == 0x090:
                for fid2, r2, body2 in self.nodes_of(r):
                    if fid2 == 0x094 and len(body2) >= 16:
                        stores[bytes(body2[:16])] = r2
        for fid, r, body in top:
            if fid == 0x004 and len(body) >= 20:
                root = _xg(body)
            elif fid == 0x008 and len(body) >= 20:
                spaces[_xg(body)] = self.space(r, stores)
        if root is None or root not in spaces:
            raise damaged("no root object space")
        return root, spaces

    def space(self, ref, stores) -> Space:
        lists = [r for fid, r, _ in self.nodes_of(ref) if fid == 0x010]
        if not lists:
            raise damaged("an object space with no revisions")
        revs, current, table, prev = {}, {}, None, {}
        last = None
        for fid, r, body in self.nodes_of(lists[-1]):
            if fid in (0x01B, 0x01E, 0x01F) and len(body) >= 46 + 8 * (fid == 0x01B):
                rid, dep = _xg(body), _xg(body[20:])
                role = struct.unpack_from("<I", body, 48 if fid == 0x01B else 40)[0]
                ctx = _xg(body[46:]) if fid == 0x01F and len(body) >= 66 else NIL
                last = revs[rid] = {"dep": dep, "roots": {}, "groups": [], "objects": []}
                current[(ctx, role)] = rid
            elif fid == 0x01C:
                last = None
            elif fid == 0x07C:
                raise ReadError("encrypted", "a password-protected OneNote section")
            elif fid == 0x05C and len(body) >= 24:
                current[(NIL, struct.unpack_from("<I", body, 20)[0])] = _xg(body)
            elif fid == 0x05D and len(body) >= 44:
                current[(_xg(body[24:]), struct.unpack_from("<I", body, 20)[0])] = _xg(body)
            elif last is None:
                continue
            elif fid == 0x0B0:
                last["groups"].append(r)
            elif fid == 0x05A and len(body) >= 24:
                last["roots"][struct.unpack_from("<I", body, 20)[0]] = _xg(body)
            elif fid in (0x021, 0x022):
                table = {}
            elif fid == 0x024 and table is not None and len(body) >= 20:
                table[struct.unpack_from("<I", body)[0]] = bytes(body[4:20])
            elif fid == 0x025 and table is not None and len(body) >= 8:
                a, b = struct.unpack_from("<II", body)
                if a in prev:
                    table[b] = prev[a]
            elif fid == 0x026 and table is not None and len(body) >= 12:
                a, n, b = struct.unpack_from("<III", body)
                for i in range(min(n, 1 << 20)):
                    if a + i in prev:
                        table[b + i] = prev[a + i]
            elif fid == 0x028 and table is not None:
                prev, table = table, None
            elif fid == 0x059 and len(body) >= 8:
                oid, role = struct.unpack_from("<II", body)
                last["roots"][role] = _compact(oid, prev)
            elif fid in (0x02D, 0x02E, 0x041, 0x042):
                last["objects"].append((fid, r, body, prev))
        out = Space()
        chain, rid, seen = [], current.get((NIL, 1)), set()
        while rid in revs and rid not in seen:
            seen.add(rid)
            chain.append(revs[rid])
            rid = revs[rid]["dep"]
        for rev in reversed(chain):
            for g in rev["groups"]:
                self.group(g, stores, out.objects)
            for fid, r, body, table in rev["objects"]:
                self.declare(fid, r, body, table, stores, out.objects)
            out.roots.update(rev["roots"])
        return out

    def group(self, ref, stores, objects):
        table = {}
        for fid, r, body in self.nodes_of(ref):
            if fid == 0x024 and len(body) >= 20:
                table[struct.unpack_from("<I", body)[0]] = bytes(body[4:20])
            else:
                self.declare(fid, r, body, table, stores, objects)

    def declare(self, fid, r, body, table, stores, objects):
        """An object declared or revised by the file node `fid`, in an object group (OneNote 2010) or in the revision
        itself (OneNote 2007, as .onetoc2 does). A 2007 declaration (2.5.23) holds the JCID's index alone; it is read
        as a property set and graph node, as every MS-ONE node a section is read from is."""
        if fid in (0x0A4, 0x0A5, 0x0C4, 0x0C5) and len(body) >= 8:
            oid, jcid = struct.unpack_from("<II", body)
            objects[_compact(oid, table)] = Obj(jcid, self.props(r, table))
        elif fid in (0x02D, 0x02E) and len(body) >= 6:
            oid, jci = struct.unpack_from("<IH", body)
            objects[_compact(oid, table)] = Obj(JCID_GRAPH | jci & 0x3FF, self.props(r, table))
        elif fid in (0x041, 0x042) and len(body) >= 4:
            oid = _compact(struct.unpack_from("<I", body)[0], table)
            if oid in objects:
                objects[oid].props = self.props(r, table)
        elif fid in (0x072, 0x073) and len(body) >= 13:
            oid, jcid = struct.unpack_from("<II", body)
            at = 9 if fid == 0x072 else 12
            ref_name, at = _string(body, at)
            ext, _ = _string(body, at)
            data = None
            if ref_name.startswith("<ifndf>"):
                key = ref_name[7:].strip("{}")
                try:
                    found = stores.get(uuid.UUID(key).bytes_le)
                except ValueError:
                    found = None
                if found is not None:
                    data = self.file_data(found)
            objects[_compact(oid, table)] = Obj(jcid, {}, data, ext)

    def props(self, ref, table) -> dict:
        buf = self.chunk(ref)
        oids, osids, ctxs, at = _streams(buf)
        return property_set(buf, at, _Refs(*([_compact(c, table) for c in s] for s in (oids, osids, ctxs))))[0]

    def file_data(self, ref) -> bytes:
        buf = self.chunk(ref)
        if len(buf) < 36:
            raise damaged("file data object")
        n = struct.unpack_from("<Q", buf, 16)[0]
        if 36 + n > len(buf):
            raise damaged("file data past its object")
        return bytes(buf[36:36 + n])


def _xg(b) -> tuple:
    return bytes(b[:16]), struct.unpack_from("<I", b, 16)[0]


def _compact(v, table) -> tuple:
    """The extended GUID of a CompactID through a global identification table."""
    if v == 0:
        return NIL
    found = table.get(v >> 8)
    if found is None:
        raise damaged("a CompactID with no global identification")
    return found, v & 0xFF


def _string(b, at):
    if at + 4 > len(b):
        raise damaged("a string past its node")
    n = struct.unpack_from("<I", b, at)[0]
    if at + 4 + 2 * n > len(b):
        raise damaged("a string past its node")
    return bytes(b[at + 4:at + 4 + 2 * n]).decode("utf-16-le", "replace"), at + 4 + 2 * n


class _Package:
    def __init__(self, data):
        self.data, self.items = data, 0

    def compact(self, at):
        d = self.data
        if at >= len(d):
            raise damaged("a number past the end of the file")
        b = d[at]
        if b == 0:
            return 0, at + 1
        if b == 0x80:
            if at + 9 > len(d):
                raise damaged("a number past the end of the file")
            return struct.unpack_from("<Q", d, at + 1)[0], at + 9
        n = (b & -b).bit_length()
        if n > 7 or at + n > len(d):
            raise damaged("a compact number")
        return int.from_bytes(d[at:at + n], "little") >> n, at + n

    def xguid(self, at):
        d = self.data
        if at >= len(d):
            raise damaged("an extended GUID past the end of the file")
        b = d[at]
        if b == 0:
            return NIL, at + 1
        if b & 7 == 4:
            n, v = 1, b >> 3
        elif b & 0x3F == 0x20:
            n, v = 2, int.from_bytes(d[at:at + 2], "little") >> 6
        elif b & 0x7F == 0x40:
            n, v = 3, int.from_bytes(d[at:at + 3], "little") >> 7
        elif b == 0x80:
            n, v = 5, int.from_bytes(d[at + 1:at + 5], "little")
        else:
            raise damaged("an extended GUID")
        if at + n + 16 > len(d):
            raise damaged("an extended GUID past the end of the file")
        return (bytes(d[at + n:at + n + 16]), v), at + n + 16

    def xguids(self, at):
        n, at = self.compact(at)
        out = []
        for _ in range(min(n, MAX_ITEMS)):
            g, at = self.xguid(at)
            out.append(g)
        return out, at

    def cells(self, at):
        n, at = self.compact(at)
        out = []
        for _ in range(min(n, MAX_ITEMS)):
            a, at = self.xguid(at)
            b, at = self.xguid(at)
            out.append((a, b))
        return out, at

    def header(self, at):
        d = self.data
        if at >= len(d):
            raise damaged("a stream object past the end of the file")
        k = d[at] & 3
        if k == 0:
            v = struct.unpack_from("<H", d, at)[0] if at + 2 <= len(d) else 0
            return True, (v >> 3) & 0x3F, (v >> 2) & 1, v >> 9, at + 2
        if k == 2:
            if at + 4 > len(d):
                raise damaged("a stream object past the end of the file")
            v = struct.unpack_from("<I", d, at)[0]
            n, body = v >> 17, at + 4
            if n == 32767:
                n, body = self.compact(body)
            return True, (v >> 3) & 0x3FFF, (v >> 2) & 1, n, body
        if k == 1:
            return False, d[at] >> 2, 0, 0, at + 1
        if at + 2 > len(d):
            raise damaged("a stream object past the end of the file")
        return False, struct.unpack_from("<H", d, at)[0] >> 2, 0, 0, at + 2

    def tree(self, at, end_type, depth=0):
        """[(type, payload start, payload end, children)] up to the end of stream object `end_type`; the end."""
        out = []
        while True:
            start, kind, compound, n, body = self.header(at)
            if not start:
                if kind != end_type:
                    raise damaged("a stream object ends out of order")
                return out, body
            self.items += 1
            if self.items > MAX_ITEMS or depth > limits.MAX_DEPTH:
                raise ReadError("too_large", f"{limits.BIG_PART}: OneNote package objects")
            if body + n > len(self.data):
                raise damaged("a stream object past the end of the file")
            kids, at = self.tree(body + n, kind, depth + 1) if compound else ([], body + n)
            out.append((kind, body, body + n, kids))

    def run(self):
        start, kind, compound, n, body = self.header(68)
        if not start or kind != 0x7A:
            raise damaged("no packaging start")
        start, kind, compound, n, body = self.header(body + n)
        if not start or kind != 0x15 or not compound:
            raise damaged("no data element package")
        elements, _ = self.tree(body + n, 0x15)
        found = {}
        for kind, a, b, kids in elements:
            if kind != 0x01:
                continue
            eid, at = self.xguid(a)
            at = at + 1 if self.data[at] == 0 else at + 25
            etype, _ = self.compact(at)
            found[eid] = (etype, kids)
        return self.model(found)

    def model(self, found):
        cells, revisions, roots = {}, {}, {}
        for etype, kids in found.values():
            for kind, a, b, _ in kids:
                if etype == 1 and kind == 0x0E:
                    c1, at = self.xguid(a)
                    c2, at = self.xguid(at)
                    cells[(c1, c2)] = self.xguid(at)[0]
                elif etype == 1 and kind == 0x0D:
                    r, at = self.xguid(a)
                    revisions[r] = self.xguid(at)[0]
                elif etype == 2 and kind == 0x07:
                    r, at = self.xguid(a)
                    c1, at = self.xguid(at)
                    roots[r] = (c1, self.xguid(at)[0])
        if DATA_ROOT not in roots:
            raise damaged("no data root")
        spaces = {}
        for (ctx, osid), manifest in cells.items():
            if ctx == DEFAULT_CONTEXT:
                spaces[osid] = self.space(found, revisions, manifest)
        root = roots[DATA_ROOT][1]
        if root not in spaces:
            raise damaged("no root object space")
        return root, spaces

    def space(self, found, revisions, manifest) -> Space:
        out, rid = Space(), None
        for kind, a, b, _ in found.get(manifest, (0, []))[1]:
            if kind == 0x0B:
                rid = self.xguid(a)[0]
        chain, seen = [], set()
        while rid in revisions and rid not in seen:
            seen.add(rid)
            rev = {"groups": [], "roots": {}, "base": NIL}
            for kind, a, b, _ in found.get(revisions[rid], (0, []))[1]:
                if kind == 0x1A:
                    rev["base"] = self.xguid(self.xguid(a)[1])[0]
                elif kind == 0x0A:
                    role, at = self.xguid(a)
                    if role[0] == ROOT_ROLE:
                        rev["roots"][role[1]] = self.xguid(at)[0]
                elif kind == 0x19:
                    rev["groups"].append(self.xguid(a)[0])
            chain.append(rev)
            rid = rev["base"]
        for rev in reversed(chain):
            if ENCRYPTION_KEY in rev["roots"]:
                raise ReadError("encrypted", "a password-protected OneNote section")
            for g in rev["groups"]:
                if g in found and found[g][0] == 5:
                    self.group(found, found[g][1], out.objects)
            out.roots.update(rev["roots"])
        return out

    def group(self, found, kids, objects):
        decls = next((k for kind, _, _, k in kids if kind == 0x1D), [])
        datas = next((k for kind, _, _, k in kids if kind == 0x1E), [])
        for (dkind, da, db, _), (kind, a, b, _) in zip(decls, datas):
            oid, at = self.xguid(da)
            if dkind == 0x05:
                blob, at = self.xguid(at)
            part, _ = self.compact(at)
            if kind == 0x1C and part == 2:
                ref = self.xguid(self.cells(self.xguids(a)[1])[1])[0]
                piece = next((self.binary(ka, kb) for kind2, ka, kb, _ in found.get(ref, (0, []))[1] if kind2 == 0x02),
                             None)
                if oid in objects:
                    objects[oid].data = piece
                else:
                    objects[oid] = Obj(0, {}, piece)
                continue
            if kind != 0x16:
                continue
            xs, at = self.xguids(a)
            cs, at = self.cells(at)
            buf = self.binary(at, b)
            obj = objects.get(oid)
            if part == 4:
                jcid = int.from_bytes(buf[:4], "little")
                if obj is None:
                    objects[oid] = Obj(jcid, {})
                else:
                    obj.jcid = jcid
            elif part == 1:
                props = self.props(buf, xs, cs)
                if obj is None:
                    objects[oid] = obj = Obj(0, props)
                else:
                    obj.props = props
                ext = props.get(EXTENSION)
                if isinstance(ext, bytes):
                    obj.ext = ext.decode("utf-16-le", "replace").rstrip("\0")

    def binary(self, at, end) -> bytes:
        """A binary item (MS-FSSHTTPB 2.2.1.3): its length as a compact number, then its bytes."""
        n, at = self.compact(at)
        if at + n > end:
            raise damaged("a binary item past its stream object")
        return bytes(self.data[at:at + n])

    def props(self, buf, xs, cs) -> dict:
        oids, osids, ctxs, at = _streams(buf)
        it = iter(xs)
        resolved = [NIL if c == 0 else next(it, NIL) for c in oids]
        spaces = [c[1] for c in cs[:len(osids)]]
        contexts = [c[0] for c in cs[len(osids):len(osids) + len(ctxs)]]
        return property_set(buf, at, _Refs(resolved, spaces, contexts))[0]


def read(data: bytes):
    """(root object space id, {object space id: Space}) of a .one file."""
    if len(data) < 1024 or data[:16] != FILE_TYPE:
        raise damaged("not a OneNote section")
    if data[48:64] == PACKAGE:
        return _Package(data).run()
    if data[48:64] != NATIVE:
        raise ReadError("unsupported", "a OneNote file format before OneNote 2010")
    return _Native(data).run()

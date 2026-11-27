"""Builds OneNote sections for the tests: one model of object spaces written both as a revision store file
([MS-ONESTORE] 2.3 to 2.6) and in the alternative packaging ([MS-FSSHTTPB] data elements)."""
import struct
import uuid

FILE_TYPE = uuid.UUID("7B5C52E4-D88C-4DA7-AEB1-5378D02996D3").bytes_le
NATIVE = uuid.UUID("109ADD3F-911B-49F5-A5D0-1791EDC8AED8").bytes_le
PACKAGE = uuid.UUID("638DE92F-A6D4-4BC1-9A36-B3FC2511A5B7").bytes_le
CONTEXT = uuid.UUID("84DEFAB9-AAA3-4A0D-A3A8-520C77AC7073").bytes_le
ROOT_ROLE = uuid.UUID("4A3717F8-1C14-49E7-9526-81D942DE1741").bytes_le
STORE_HEADER = uuid.UUID("BDE316E7-2665-4511-A4C4-8D4D0B7A9EAC").bytes_le
NIL_REF = 0xFFFFFFFFFFFFFFFF


def guid(n) -> bytes:
    return uuid.UUID(int=0x1000 + n).bytes_le


class Obj:
    def __init__(self, xg, jcid, props=(), data=None, ext=""):
        self.xg, self.jcid, self.props, self.data, self.ext = xg, jcid, list(props), data, ext


class Space:
    def __init__(self, osid, roots, objects):
        self.osid, self.roots, self.objects = osid, roots, objects


def utf16(s) -> bytes:
    return (s + "\0").encode("utf-16-le")


def prop_set(props, oids, osids) -> bytes:
    """A PropertySet (MS-ONESTORE 2.6.7), the object and object space references it takes added to `oids` and
    `osids` in order."""
    ids, data = b"", b""
    for prid, v in props:
        kind = (prid >> 26) & 0x1F
        pid = prid & 0x7FFFFFFF
        if kind == 2:
            pid |= 1 << 31 if v else 0
        elif kind in (3, 4, 5, 6):
            data += int(v).to_bytes((1, 2, 4, 8)[kind - 3], "little")
        elif kind == 7:
            data += struct.pack("<I", len(v)) + v
        elif kind == 8:
            oids.append(v)
        elif kind == 9:
            data += struct.pack("<I", len(v))
            oids.extend(v)
        elif kind == 0xA:
            osids.append(v)
        elif kind == 0xB:
            data += struct.pack("<I", len(v))
            osids.extend(v)
        elif kind == 0x10:
            data += struct.pack("<I", len(v))
            if v:
                data += struct.pack("<I", 0x14000000)
                for sub in v:
                    data += prop_set(sub, oids, osids)
        elif kind == 0x11:
            data += prop_set(v, oids, osids)
        ids += struct.pack("<I", pid)
    return struct.pack("<H", len(props)) + ids + data


def object_bytes(props, oid_code, osid_code) -> tuple:
    """The ObjectSpaceObjectPropSet of `props` (2.6.1), the CompactIDs written by `oid_code` and `osid_code`; also the
    references in order."""
    oids, osids = [], []
    body = prop_set(props, oids, osids)
    head = struct.pack("<I", len(oids) | (0 if osids else 1 << 31)) + b"".join(
        struct.pack("<I", oid_code(x)) for x in oids)
    if osids:
        head += struct.pack("<I", len(osids)) + b"".join(struct.pack("<I", osid_code(x)) for x in osids)
    return head + body, oids, osids


class _File:
    def __init__(self):
        self.out = bytearray(1024)
        self.counts = {}
        self.next_list = 0x10

    def chunk(self, data) -> tuple:
        at = len(self.out)
        self.out += data
        self.out += bytes(-len(self.out) % 8)
        return at, len(data)

    def node(self, fid, body=b"", ref=None) -> bytes:
        extra = struct.pack("<QI", *ref) if ref else b""
        size = 4 + len(extra) + len(body)
        return struct.pack("<I", fid | size << 10 | (1 if ref else 0) << 27) + extra + body

    def nodes(self, nodes) -> tuple:
        lid = self.next_list
        self.next_list += 1
        self.counts[lid] = len(nodes)
        body = b"".join(nodes)
        frag = struct.pack("<QII", 0xA4567AB1F5F7F4C4, lid, 0) + body
        frag += struct.pack("<QI", NIL_REF, 0) + struct.pack("<Q", 0x8BC215C38233BA4B)
        return self.chunk(frag)


def _xg(x) -> bytes:
    return x[0] + struct.pack("<I", x[1])


def native(spaces, root, encrypted=False, office_log=False, v2007=False) -> bytes:
    f = _File()
    stores, store_nodes = {}, []
    for sp in spaces:
        for o in sp.objects:
            if o.data is not None:
                key = uuid.uuid4().bytes_le
                stores[id(o)] = key
                ref = f.chunk(STORE_HEADER + struct.pack("<QI8s", len(o.data), 0, bytes(8)) + o.data + bytes(16))
                store_nodes.append(f.node(0x094, key, ref))
    top = [f.node(0x004, _xg(root))]
    for sp in spaces:
        guids = []
        for x in [o.xg for o in sp.objects] + [r for r in sp.roots.values()] + [s.osid for s in spaces]:
            if x[0] not in guids:
                guids.append(x[0])
        code = lambda x: 0 if x is None else guids.index(x[0]) << 8 | x[1]
        group = [f.node(0x0B4)] + [f.node(0x022)] + [f.node(0x024, struct.pack("<I", i) + g)
                                                        for i, g in enumerate(guids)] + [f.node(0x028)]
        for o in sp.objects:
            if o.data is not None:
                ext = struct.pack("<I", len(o.ext)) + o.ext.encode("utf-16-le")
                name = f"<ifndf>{{{uuid.UUID(bytes_le=stores[id(o)])}}}"
                group.append(f.node(0x072, struct.pack("<IIB", code(o.xg), o.jcid, 1) + struct.pack(
                    "<I", len(name)) + name.encode("utf-16-le") + ext))
            else:
                buf, _, _ = object_bytes(o.props, code, code)
                group.append(f.node(0x0A4, struct.pack("<IIBB", code(o.xg), o.jcid, 0, 1), f.chunk(buf)))
        group.append(f.node(0x0B8))
        rid = (guid(900 + len(top)), 1)
        if v2007:  # OneNote 2007: no object groups; the revision declares its objects by JCID index
            rev = [f.node(0x01B, _xg(rid) + bytes(20) + bytes(8) + struct.pack("<IH", 1, 0)), f.node(0x021, b"\0")]
            rev += [f.node(0x024, struct.pack("<I", i) + g) for i, g in enumerate(guids)] + [f.node(0x028)]
            for o in sp.objects:
                buf, _, _ = object_bytes(o.props, code, code)
                rev.append(f.node(0x02D, struct.pack("<IHIB", code(o.xg), o.jcid & 0x3FF, 1, 1), f.chunk(buf)))
            rev += [f.node(0x059, struct.pack("<II", code(o), role)) for role, o in sp.roots.items()]
            rev.append(f.node(0x01C))
            manifest = f.nodes([f.node(0x00C, _xg(sp.osid)), f.node(0x010, b"", f.nodes(rev))])
            top.append(f.node(0x008, _xg(sp.osid), manifest))
            continue
        rev = [f.node(0x01E, _xg(rid) + bytes(20) + struct.pack("<IH", 1, 0))]
        if encrypted:
            rev.append(f.node(0x07C, bytes(8)))
        rev.append(f.node(0x0B0, _xg((guid(800), 1)), f.nodes(group)))
        rev += [f.node(0x05A, _xg(o) + struct.pack("<I", role)) for role, o in sp.roots.items()]
        rev.append(f.node(0x01C))
        manifest = f.nodes([f.node(0x00C, _xg(sp.osid)), f.node(0x010, b"", f.nodes(rev))])
        top.append(f.node(0x008, _xg(sp.osid), manifest))
    if store_nodes:
        top.append(f.node(0x090, b"", f.nodes(store_nodes)))
    root_list = f.nodes(top)
    log = b"".join(struct.pack("<II", lid, n) for lid, n in f.counts.items()) + struct.pack("<II", 1, 0)
    log_ref = f.chunk(log + struct.pack("<QI", NIL_REF, 0))
    if office_log:  # OneNote's fragments are 1024 bytes: 126 entries, the next reference, 4 bytes over
        log_ref = f.chunk(struct.pack("<II", 1, 0) + struct.pack("<QI", *log_ref) + bytes(4))
    out = f.out
    out[0:16], out[48:64] = FILE_TYPE, NATIVE
    struct.pack_into("<4I", out, 64, *[0x1B if v2007 else 0x2A] * 4)
    struct.pack_into("<I", out, 96, 2 if office_log else 1)
    struct.pack_into("<QI", out, 160, *log_ref)
    struct.pack_into("<QI", out, 172, *root_list)
    return bytes(out)


def compact(n) -> bytes:
    if n < 1 << 7:
        return bytes([n << 1 | 1])
    if n < 1 << 14:
        return struct.pack("<H", n << 2 | 2)
    if n < 1 << 21:
        return (n << 3 | 4).to_bytes(3, "little")
    return b"\x80" + struct.pack("<Q", n)


def xguid(x) -> bytes:
    if x is None:
        return b"\0"
    g, n = x
    if n < 32:
        return bytes([n << 3 | 4]) + g
    if n < 1024:
        return struct.pack("<H", n << 6 | 0x20) + g
    return b"\x80" + struct.pack("<I", n) + g


def obj(kind, payload=b"", kids=None) -> bytes:
    head = struct.pack("<I", 2 | (4 if kids is not None else 0) | kind << 3 | min(len(payload), 32767) << 17)
    if len(payload) >= 32767:
        head += compact(len(payload))
    if kids is None:
        return head + payload
    return head + payload + b"".join(kids) + struct.pack("<H", 3 | kind << 2)


def element(eid, etype, kids) -> bytes:
    return obj(0x01, xguid(eid) + b"\0" + compact(etype), kids)


def binary(b) -> bytes:
    return compact(len(b)) + b


def package(spaces, root) -> bytes:
    n = [0]

    def eid():
        n[0] += 1
        return guid(5000 + n[0]), 1

    elements, cells, revisions = [], [], []
    for sp in spaces:
        decls, datas = [], []
        for o in sp.objects:
            decls.append(obj(0x18, xguid(o.xg) + compact(4) + compact(4) + compact(0) + compact(0)))
            datas.append(obj(0x16, compact(0) + compact(0) + binary(struct.pack("<I", o.jcid))))
            props = list(o.props)
            if o.data is not None:
                blob = eid()
                elements.append(element(blob, 0x0A, [obj(0x02, binary(o.data))]))
                decls.append(obj(0x05, xguid(o.xg) + xguid(blob) + compact(2) + compact(0) + compact(0)))
                datas.append(obj(0x1C, compact(0) + compact(0) + xguid(blob)))
                props.append((0x1C003424, o.ext.encode("utf-16-le") + b"\0\0"))
            buf, oids, osids = object_bytes(props, lambda x: 0 if x is None else 1, lambda x: 1)
            arr = compact(len([x for x in oids if x is not None])) + b"".join(xguid(x) for x in oids if x is not None)
            cell_ids = compact(len(osids)) + b"".join(xguid((CONTEXT, 1)) + xguid(x) for x in osids)
            decls.append(obj(0x18, xguid(o.xg) + compact(1) + compact(len(buf)) + compact(0) + compact(0)))
            datas.append(obj(0x16, arr + cell_ids + binary(buf)))
        group = eid()
        elements.append(element(group, 5, [obj(0x1D, b"", decls), obj(0x1E, b"", datas)]))
        rid, manifest, cell = eid(), eid(), eid()
        elements.append(element(manifest, 4, [obj(0x1A, xguid(rid) + xguid(None))] + [
            obj(0x0A, xguid((ROOT_ROLE, role)) + xguid(o)) for role, o in sp.roots.items()] + [
            obj(0x19, xguid(group))]))
        elements.append(element(cell, 3, [obj(0x0B, xguid(rid))]))
        cells.append(obj(0x0E, xguid((CONTEXT, 1)) + xguid(sp.osid) + xguid(cell) + b"\0"))
        revisions.append(obj(0x0D, xguid(rid) + xguid(manifest) + b"\0"))
    index, storage = eid(), eid()
    elements.append(element(index, 1, cells + revisions))
    elements.append(element(storage, 2, [obj(0x0C, uuid.uuid4().bytes_le),
                                         obj(0x07, xguid((CONTEXT, 2)) + xguid((CONTEXT, 1)) + xguid(root))]))
    head = bytearray(68)
    head[0:16], head[48:64] = FILE_TYPE, PACKAGE
    body = obj(0x7A, xguid(index) + uuid.uuid4().bytes_le) + obj(0x15, b"\0", elements)
    out = bytes(head) + body + struct.pack("<H", 3 | 0x7A << 2)
    return out + bytes(max(0, 1024 - len(out)))

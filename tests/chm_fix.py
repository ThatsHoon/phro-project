"""Build small Compiled HTML Help files for tests: an LZX encoder that writes verbatim, aligned-offset or stored
(uncompressed) blocks with fixed code lengths, and an ITSF writer around it."""
import struct

FRAME = 0x8000
EXTRA, BASE = [], [0]
_j = 0
for _i in range(0, 52, 2):
    EXTRA += [_j, _j]
    if _i and _j < 17:
        _j += 1
for _b in EXTRA[:-1]:
    BASE.append(BASE[-1] + (1 << _b))
SLOTS = {15: 30, 16: 32, 17: 34}
VERBATIM, ALIGNED, STORED = 1, 2, 3
ALIGNED_LENGTHS = [2, 3, 3, 3, 3, 3, 4, 4]


def canonical(lengths):
    """{symbol: (code, length)} of the canonical Huffman code of `lengths`."""
    out, code = {}, 0
    for size in range(1, 17):
        for sym, n in enumerate(lengths):
            if n == size:
                out[sym] = (code, size)
                code += 1
        code <<= 1
    return out


ALIGNED_CODES = canonical(ALIGNED_LENGTHS)


class Bits:
    def __init__(self):
        self.out, self.acc, self.n = bytearray(), 0, 0

    def put(self, v, k):
        for i in range(k - 1, -1, -1):
            self.acc = self.acc << 1 | (v >> i) & 1
            self.n += 1
            if self.n == 16:
                self.out += self.acc.to_bytes(2, "little")
                self.acc = self.n = 0

    def align(self):
        if self.n:
            self.put(0, 16 - self.n)


def _lengths(bits, count, prev, new):
    """A tree's lengths through a pretree whose 20 codes are all 5 bits long, one delta code each."""
    for _ in range(20):
        bits.put(5, 4)
    for i in range(count):
        bits.put((prev[i] - new[i]) % 17, 5)


def _header(bits, filesize):
    bits.put(bool(filesize), 1)
    if filesize:
        bits.put(filesize >> 16, 16)
        bits.put(filesize & 0xFFFF, 16)


def _stored_group(data, bits):
    bits.put(3, 3)
    bits.put(len(data) >> 8, 16)
    bits.put(len(data) & 0xFF, 8)
    if bits.n == 0:
        bits.put(0, 16)
    bits.align()
    bits.out += struct.pack("<III", 1, 1, 1) + data
    if len(data) & 1:
        bits.out += b"\0"


def _match(data, at, end, heads):
    """The longest match of 3 to 40 bytes at data[at:end] among the last 8 places its first 3 bytes were seen, at
    most 4 KiB back: (offset, length), or (0, 0)."""
    best = (0, 0)
    for p in reversed(heads.get(data[at:at + 3], [])[-8:]):
        off, n = at - p, 0
        while off <= 4096 and at + n < end and n < 40 and data[at + n] == data[p + n]:
            n += 1
        if n > best[1]:
            best = (off, n)
    return best if best[1] >= 3 else (0, 0)


def _coded_group(data, bits, window_bits, kind, cross=False):
    mains = 256 + 8 * SLOTS[window_bits]
    bits.put(kind, 3)
    bits.put(len(data) >> 8, 16)
    bits.put(len(data) & 0xFF, 8)
    if kind == ALIGNED:
        for n in ALIGNED_LENGTHS:
            bits.put(n, 3)
    _lengths(bits, 256, [0] * mains, [9] * mains)
    for _ in range(20):
        bits.put(5, 4)
    for _ in range(256, mains):
        bits.put((0 - 9) % 17, 5)
    _lengths(bits, 249, [0] * 249, [8] * 249)
    r0, at, heads, boundary = 1, 0, {}, FRAME
    while at < len(data):
        frame_end = len(data) if cross else min((at // FRAME + 1) * FRAME, len(data))
        off, n = _match(data, at, frame_end, heads)
        for i in range(at, at + max(n, 1)):
            heads.setdefault(data[i:i + 3], []).append(i)
        if n:
            head = min(n - 2, 7)
            if off == r0:
                slot = 0
            else:
                slot = max(s for s in range(3, len(BASE)) if BASE[s] <= off + 2)
            bits.put(256 + slot * 8 + head, 9)
            if head == 7:
                bits.put(n - 2 - 7, 8)
            if slot:
                v, extra = off + 2 - BASE[slot], EXTRA[slot]
                if kind == ALIGNED and extra >= 3:
                    bits.put(v >> 3, extra - 3)
                    bits.put(*ALIGNED_CODES[v & 7])
                else:
                    bits.put(v, extra)
                r0 = off
            at += n
        else:
            bits.put(data[at], 9)
            at += 1
        if at >= boundary or at == len(data):  # a frame ends where its last element ends, past its 32 KiB or not
            bits.align()
            boundary += FRAME


def e8(data, filesize):
    """The E8 call translation as a compressor applies it, frame by frame: each relative target that lands inside
    the file becomes absolute."""
    out = bytearray(data)
    for a in range(0, len(out), FRAME):
        b = min(a + FRAME, len(out))
        i = a
        while b - a > 10 and i < b - 10:
            if out[i] != 0xE8:
                i += 1
                continue
            v = int.from_bytes(out[i + 1:i + 5], "little", signed=True) + i
            if 0 <= v < filesize:
                out[i + 1:i + 5] = v.to_bytes(4, "little")
            i += 5
    return bytes(out)


def lzx(data, window_bits=16, frames=2, kind=VERBATIM, filesize=0, cross=False):
    """(compressed stream, [compressed offset of each frame]) of `data`, reset every `frames` frames; with a
    `filesize` the E8 translation is on; with `cross` a match may run on past the end of its frame."""
    bits, offsets = Bits(), []
    span = frames * FRAME
    if filesize:
        data = e8(data, filesize)
    for g in range(0, max(len(data), 1), span):
        piece = data[g:g + span]
        bits.align()
        here = len(bits.out)
        offsets += [here] * ((len(piece) + FRAME - 1) // FRAME)
        _header(bits, filesize)
        (_stored_group(piece, bits) if kind == STORED else _coded_group(piece, bits, window_bits, kind, cross))
        bits.align()
    return bytes(bits.out), offsets


def encint(v):
    out = [v & 0x7F]
    v >>= 7
    while v:
        out.append(0x80 | v & 0x7F)
        v >>= 7
    return bytes(reversed(out))


def system(title="", default="", contents="", lcid=0x0409):
    recs = [(4, struct.pack("<IIII", lcid, 0, 0, 0))]
    for code, s in ((3, title), (2, default), (0, contents)):
        if s:
            recs.append((code, s.encode("cp1252") + b"\0"))
    return struct.pack("<I", 3) + b"".join(struct.pack("<HH", c, len(d)) + d for c, d in recs)


def chm(files, compressed=True, window_bits=16, frames=2, kind=VERBATIM, chunk=0x1000, lang=0x0409):
    """A .chm of `files` ({name: bytes}): every file in section 1 when `compressed`, else in section 0."""
    sec0, sec1, entries = bytearray(), bytearray(), []
    for name, data in files.items():
        if compressed:
            entries.append(("/" + name, 1, len(sec1), len(data)))
            sec1 += data
        else:
            entries.append(("/" + name, 0, len(sec0), len(data)))
            sec0 += data
    if compressed:
        content, offsets = lzx(bytes(sec1), window_bits, frames, kind)
        table = struct.pack("<IIIIQQQ", 2, len(offsets), 8, 0x28, len(sec1), len(content), FRAME)
        table += struct.pack(f"<{len(offsets)}Q", *offsets)
        control = struct.pack("<I4sIIIII", 6, b"LZXC", 2, frames, (1 << window_bits) // FRAME, 0, 0)
        store = "::DataSpace/Storage/MSCompressed/"
        for name, data in ((store + "Content", content), (store + "ControlData", control),
                           (store + "Transform/{7FC28940-9D31-11D0-9B27-00A0C91E9C7C}/InstanceData/ResetTable",
                            table)):
            entries.append((name, 0, len(sec0), len(data)))
            sec0 += data
    chunks, cur = [], bytearray()
    for name, section, offset, length in entries:
        raw = name.encode("utf-8")
        e = encint(len(raw)) + raw + encint(section) + encint(offset) + encint(length)
        if 0x14 + len(cur) + len(e) > chunk:
            chunks.append(cur)
            cur = bytearray()
        cur += e
    chunks.append(cur)
    body = b"".join(b"PMGL" + struct.pack("<IIii", chunk - 0x14 - len(c), 0, -1, -1) + c + bytes(chunk - 0x14 - len(c))
                    for c in chunks)
    itsp = (b"ITSP" + struct.pack("<IIIIIiiiiiI", 1, 0x54, 10, chunk, 2, 1, -1, 0, len(chunks) - 1, -1, len(chunks))
            + struct.pack("<I", lang) + bytes(16) + struct.pack("<IIII", 0x54, 0, 0, 0))
    itsp = itsp.ljust(0x54, b"\0")
    directory = itsp + body
    dir_at = 0x60 + 0x18
    base = dir_at + len(directory)
    head = (b"ITSF" + struct.pack("<IIIII", 3, 0x60, 1, 0, lang) + bytes(32)
            + struct.pack("<QQQQQ", 0x60, 0x18, dir_at, len(directory), base))
    return head + bytes(0x18) + directory + bytes(sec0)

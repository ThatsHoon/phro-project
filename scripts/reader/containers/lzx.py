"""LZX decompression as Compiled HTML Help stores it: the LZX of Microsoft's Cabinet format ("Microsoft LZX Data
Compression Format", and [MS-PATCH] 2 for the same bit layout), written from those descriptions. The input is a run
of 16-bit little-endian words read from the most significant bit; the output comes in 32 KiB frames, each ending on a
16-bit boundary of the input. A CHM resets the decoder at the start of each reset interval, so one interval decodes
on its own (`decode`)."""
from ..limits import ReadError

FRAME = 0x8000
SLOTS = {15: 30, 16: 32, 17: 34, 18: 36, 19: 38, 20: 42, 21: 50}  # position slots of each window size
PRETREE = 20
LENGTHS = 249      # symbols of the length tree
ALIGNED = 8
MAX_BITS = 16
PAD = 4            # zero bytes the bit reader may look ahead past the end of the input
VERBATIM, ALIGNED_OFFSET, UNCOMPRESSED = 1, 2, 3


def _extra_bits():
    out, j = [], 0
    for i in range(0, 52, 2):
        out += [j, j]
        if i and j < 17:
            j += 1
    return out


EXTRA = _extra_bits()
BASE = [0]
for _bits in EXTRA[:-1]:
    BASE.append(BASE[-1] + (1 << _bits))


def damaged(why):
    return ReadError("damaged", f"LZX: {why}")


def table(lengths) -> list:
    """The MAX_BITS-bit lookup table of the canonical Huffman code of `lengths`: each entry the symbol plus its length
    times 65536, -1 where no code starts. A code that overfills the table is damaged; an incomplete one is kept."""
    out = [-1] * (1 << MAX_BITS)
    code = 0
    for size in range(1, MAX_BITS + 1):
        span = 1 << (MAX_BITS - size)
        for sym, n in enumerate(lengths):
            if n == size:
                at = code * span
                if at + span > len(out):
                    raise damaged("Huffman code overfills its table")
                out[at:at + span] = [sym | size << 16] * span
                code += 1
        code <<= 1
    return out


class _Bits:
    """The bit reader: `need` loads 16-bit words only while fewer bits than asked are held, as the format's
    alignment rules count them."""

    def __init__(self, data, pos):
        self.data, self.pos, self.buf, self.n = data, pos, 0, 0
        self.end = len(data) + PAD

    def need(self, k):
        while self.n < k:
            p = self.pos
            if p + 2 > self.end:
                raise damaged("input cut short")
            d = self.data
            self.buf = (self.buf << 16) | (d[p] if p < len(d) else 0) | ((d[p + 1] if p + 1 < len(d) else 0) << 8)
            self.pos = p + 2
            self.n += 16

    def read(self, k):
        if not k:
            return 0
        self.need(k)
        self.n -= k
        v = self.buf >> self.n
        self.buf &= (1 << self.n) - 1
        return v

    def sym(self, tbl):
        self.need(MAX_BITS)
        e = tbl[self.buf >> (self.n - MAX_BITS)]
        if e < 0:
            raise damaged("no such Huffman code")
        self.n -= e >> 16
        self.buf &= (1 << self.n) - 1
        return e & 0xFFFF

    def align(self):
        """To the next 16-bit boundary, as a frame ends."""
        if self.n > 0:
            self.need(16)
        self.read(self.n & 15)


def _lengths(bits, lens, first, last):
    """Lengths `first` to `last` of a tree, each coded through a pretree against its length in the block before."""
    pre = table([bits.read(4) for _ in range(PRETREE)])
    x = first
    while x < last:
        z = bits.sym(pre)
        if z == 17:
            run, v = bits.read(4) + 4, 0
        elif z == 18:
            run, v = bits.read(5) + 20, 0
        elif z == 19:
            run = bits.read(1) + 4
            v = (lens[x] - bits.sym(pre)) % 17
        else:
            run, v = 1, (lens[x] - z) % 17
        for i in range(x, min(x + run, last)):
            lens[i] = v
        x += run


def decode(data: bytes, pos: int, window_bits: int, size: int, start: int = 0, late=None) -> bytes:
    """`size` bytes of one reset interval whose compressed bytes begin at data[pos]; `start` is where the interval
    begins in the whole stream (for the E8 translation), and `late`, when given, is asked after each frame."""
    if window_bits not in SLOTS:
        raise damaged(f"window of {window_bits} bits")
    window = 1 << window_bits
    mains = 256 + 8 * SLOTS[window_bits]
    bits = _Bits(data, pos)
    main_len, len_len = [0] * mains, [0] * LENGTHS
    main_tbl = len_tbl = aligned_tbl = None
    r0 = r1 = r2 = 1
    intel = bits.read(1)
    filesize = (bits.read(16) << 16 | bits.read(16)) if intel else 0
    started = False
    out = bytearray()
    calls = []
    kind, left, odd = 0, 0, False
    frame = 0
    while len(out) < size:
        frame_start = frame * FRAME
        frame_end = min(frame_start + FRAME, size)
        while len(out) < frame_end:
            if left == 0:
                if odd:
                    bits.pos += 1
                kind = bits.read(3)
                left = bits.read(16) << 8 | bits.read(8)
                odd = False
                if kind == ALIGNED_OFFSET:
                    aligned_tbl = table([bits.read(3) for _ in range(ALIGNED)])
                if kind in (VERBATIM, ALIGNED_OFFSET):
                    _lengths(bits, main_len, 0, 256)
                    _lengths(bits, main_len, 256, mains)
                    main_tbl = table(main_len)
                    started = started or main_len[0xE8] != 0
                    _lengths(bits, len_len, 0, LENGTHS)
                    len_tbl = table(len_len)
                elif kind == UNCOMPRESSED:
                    started = True
                    if bits.n == 0:
                        bits.need(16)
                    bits.buf = bits.n = 0
                    p = bits.pos
                    if p + 12 > len(data):
                        raise damaged("input cut short")
                    r0, r1, r2 = (int.from_bytes(data[p + i:p + i + 4], "little") for i in (0, 4, 8))
                    bits.pos = p + 12
                    odd = bool(left & 1)
                else:
                    raise damaged(f"block type {kind}")
                if left == 0:
                    raise damaged("empty block")
            if kind == UNCOMPRESSED:
                take = min(left, frame_end - len(out))
                p = bits.pos
                if p + take > len(data):
                    raise damaged("input cut short")
                out += data[p:p + take]
                bits.pos = p + take
                left -= take
                continue
            before = len(out)
            r0, r1, r2 = _run(bits, out, min(frame_end, before + left), before + left, main_tbl, len_tbl,
                              aligned_tbl if kind == ALIGNED_OFFSET else None, r0, r1, r2, window)
            left -= len(out) - before
        if intel and started and start // FRAME + frame < 32768 and frame_end - frame_start > 10:
            calls.append((frame_start, frame_end))
        bits.align()
        frame += 1
        if late is not None and late():
            break
    res = out[:size]  # the window keeps the translated calls; only the output is translated back
    for a, b in calls:
        _e8(res, a, b, start + a, filesize)
    return bytes(res)


def _run(bits, out, stop, limit, main_tbl, len_tbl, aligned_tbl, r0, r1, r2, window):
    """Decode a compressed block's elements into `out` until it holds `stop` bytes (its frame's end); the last
    match may run on past it, into the next frame or past the interval's end, as far as `limit` (its block's
    end). The repeated offsets after."""
    data, end = bits.data, bits.end
    size = len(data)
    buf, n, pos = bits.buf, bits.n, bits.pos
    have = len(out)
    try:
        while have < stop:
            while n < 16:
                if pos + 2 > end:
                    raise damaged("input cut short")
                buf = (buf << 16) | (data[pos] | data[pos + 1] << 8 if pos + 1 < size else
                                     (data[pos] if pos < size else 0))
                pos += 2
                n += 16
            e = main_tbl[buf >> (n - 16)]
            if e < 0:
                raise damaged("no such Huffman code")
            n -= e >> 16
            buf &= (1 << n) - 1
            e &= 0xFFFF
            if e < 256:
                out.append(e)
                have += 1
                continue
            e -= 256
            length = e & 7
            if length == 7:
                bits.buf, bits.n, bits.pos = buf, n, pos
                length += bits.sym(len_tbl)
                buf, n, pos = bits.buf, bits.n, bits.pos
            length += 2
            slot = e >> 3
            if slot > 2:
                bits.buf, bits.n, bits.pos = buf, n, pos
                extra = EXTRA[slot]
                off = BASE[slot] - 2
                if aligned_tbl is None:
                    off = off + bits.read(extra) if slot != 3 else 1
                elif extra > 3:
                    off += (bits.read(extra - 3) << 3) + bits.sym(aligned_tbl)
                elif extra == 3:
                    off += bits.sym(aligned_tbl)
                elif extra > 0:
                    off += bits.read(extra)
                else:
                    off = 1
                buf, n, pos = bits.buf, bits.n, bits.pos
                r2, r1, r0 = r1, r0, off
            elif slot == 0:
                off = r0
            elif slot == 1:
                off, r1, r0 = r1, r0, r1
            else:
                off, r2, r0 = r2, r0, r2
            if have + length > limit:
                raise damaged("a match runs past its block")
            if off > have or off > window or off <= 0:
                raise damaged("a match reaches before the window")
            at = have - off
            if off >= length:
                out += out[at:at + length]
            else:
                out += (out[at:] * (length // off + 1))[:length]
            have += length
    finally:
        bits.buf, bits.n, bits.pos = buf, n, pos
    return r0, r1, r2


def _e8(out, a, b, offset, filesize):
    """Undo the E8 call translation in out[a:b], the frame at `offset` of the whole stream."""
    i, end = a, b - 10
    while i < end:
        if out[i] != 0xE8:
            i += 1
            continue
        here = offset + i - a
        v = int.from_bytes(out[i + 1:i + 5], "little", signed=True)
        if -here <= v < filesize:
            rel = v - here if v >= 0 else v + filesize
            out[i + 1:i + 5] = (rel & 0xFFFFFFFF).to_bytes(4, "little")
        i += 5

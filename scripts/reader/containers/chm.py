"""Compiled HTML Help (.chm, ITSF), written from the published descriptions of the format (Matthew Russotto's
"Microsoft's HTML Help (.chm) format" notes): an ITSF header, an ITSP directory of PMGL listing chunks naming each
file's section, offset and length, section 0 stored after the directory and section 1 ("MSCompressed") the LZX stream
held in section 0 at ::DataSpace/Storage/MSCompressed/Content, cut into reset intervals by its ControlData and found
by its ResetTable. A file's name is its path without the leading "/", matched without regard to case."""
import struct

from .. import limits
from ..limits import ReadError
from . import lzx

STORAGE = "::DataSpace/Storage/MSCompressed/"
RESET = STORAGE + "Transform/{7FC28940-9D31-11D0-9B27-00A0C91E9C7C}/InstanceData/ResetTable"
MAX_FILES = 1_000_000


def damaged(why):
    return ReadError("damaged", f"CHM: {why}")


def _encint(data, at, end):
    """A variable-length integer (7 bits a byte, high bit set on all but the last) at data[at]; (value, next)."""
    v = 0
    for i in range(at, min(end, at + 9)):
        b = data[i]
        v = v << 7 | b & 0x7F
        if b < 0x80:
            return v, i + 1
    raise damaged("integer runs past its chunk")


def _u(fmt, data, at):
    if at < 0 or at + struct.calcsize(fmt) > len(data):
        raise damaged("structure past the end of the file")
    return struct.unpack_from(fmt, data, at)


class Chm:
    def __init__(self, data: bytes, late=None):
        self.data, self.late = data, late
        if data[:4] != b"ITSF":
            raise damaged("no ITSF header")
        version, head = _u("<II", data, 4)
        self.language = _u("<I", data, 0x14)[0]
        dir_at, dir_len = _u("<QQ", data, 0x48)
        self.base = _u("<Q", data, 0x58)[0] if version >= 3 and head >= 0x60 else dir_at + dir_len
        self.files = {}
        self._directory(dir_at, dir_len)
        self.names = [name for name, _, _, _ in self.files.values()]
        self.groups = {}
        self.lzx = None

    def _directory(self, at, length):
        data = self.data
        if data[at:at + 4] != b"ITSP":
            raise damaged("no ITSP directory")
        head, = _u("<I", data, at + 8)
        chunk, = _u("<I", data, at + 0x10)
        count, = _u("<I", data, at + 0x2C)
        if chunk < 0x20 or head + count * chunk > length + chunk:
            raise damaged("directory chunks past the directory")
        for k in range(count):
            c = at + head + k * chunk
            if data[c:c + 4] != b"PMGL" or c + chunk > len(data):
                continue
            free, = _u("<I", data, c + 4)
            end, p = c + chunk - min(free, chunk - 0x14), c + 0x14
            while p < end:
                size, p = _encint(data, p, end)
                if p + size > end:
                    raise damaged("a name runs past its chunk")
                name = data[p:p + size].decode("utf-8", "replace")
                p += size
                section, p = _encint(data, p, end)
                offset, p = _encint(data, p, end)
                length_, p = _encint(data, p, end)
                key = name.lstrip("/").lower()
                if key and key not in self.files:
                    if len(self.files) >= MAX_FILES:
                        raise ReadError("too_large", f"{limits.BIG_PART}: more than {MAX_FILES} CHM files")
                    self.files[key] = (name.lstrip("/"), section, offset, length_)

    def has(self, name) -> bool:
        return name.lstrip("/").lower() in self.files

    def size(self, name) -> int:
        return self.files[name.lstrip("/").lower()][3]

    def read(self, name) -> bytes:
        found = self.files.get(name.lstrip("/").lower())
        if found is None:
            raise KeyError(name)
        _, section, offset, length = found
        if section == 0:
            a = self.base + offset
            if a + length > len(self.data):
                raise damaged(f"{name} past the end of the file")
            return self.data[a:a + length]
        if section != 1:
            raise damaged(f"{name} in section {section}")
        return self._compressed(offset, length)

    def _setup(self):
        """(window bits, frames a reset interval holds, [compressed offset of each frame], stream length, stream
        compressed length, the compressed stream) of section 1, read once."""
        if self.lzx is None:
            control = self.read(STORAGE + "ControlData")
            if len(control) < 24 or control[4:8] != b"LZXC":
                raise damaged("no LZXC control data")
            version, reset, window = struct.unpack_from("<III", control, 8)
            if version == 2:
                reset, window = reset * lzx.FRAME, window * lzx.FRAME
            bits = window.bit_length() - 1
            if window != 1 << bits or bits not in lzx.SLOTS or not reset or reset % lzx.FRAME:
                raise damaged("LZX window or reset interval")
            table = self.read(RESET)
            if len(table) < 0x28:
                raise damaged("no reset table")
            entries, width, start = struct.unpack_from("<III", table, 4)
            total, packed = struct.unpack_from("<QQ", table, 0x10)
            if width != 8 or start + entries * 8 > len(table):
                raise damaged("reset table")
            if total > limits.ZIP_TOTAL:
                raise ReadError("too_large", f"{limits.BIG_TOTAL}: CHM uncompressed size")
            offsets = list(struct.unpack_from(f"<{entries}Q", table, start))
            content = self.read(STORAGE + "Content")
            self.lzx = (bits, reset // lzx.FRAME, offsets, total, content)
        return self.lzx

    def _group(self, g) -> bytes:
        if g not in self.groups:
            bits, frames, offsets, total, content = self._setup()
            first = g * frames
            if first >= len(offsets):
                raise damaged("a reset interval the reset table does not list")
            size = min(frames * lzx.FRAME, total - first * lzx.FRAME)
            self.groups[g] = lzx.decode(content, offsets[first], bits, size, first * lzx.FRAME, self.late)
        return self.groups[g]

    def _compressed(self, offset, length) -> bytes:
        bits, frames, offsets, total, content = self._setup()
        if offset + length > total:
            raise damaged("a file past the end of the compressed stream")
        span = frames * lzx.FRAME
        out = bytearray()
        at = offset
        while at < offset + length:
            g, inner = divmod(at, span)
            got = self._group(g)
            if inner >= len(got):
                if self.late is not None and self.late():
                    break
                raise damaged("a reset interval read short")
            take = got[inner:inner + offset + length - at]
            out += take
            at += len(take)
        return bytes(out)

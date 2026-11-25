"""The RTF body of an Outlook message: its compression (MS-OXRTFCP) and the HTML it may encapsulate (MS-OXRTFEX).

`decompress`: a 16-byte header (compressed size, raw size, 'LZFu' or 'MELA', CRC), then for 'LZFu' runs of a
control byte, read from its low bit, and eight items: a literal byte (bit 0) or a big-endian reference (bit 1) of
12 bits of offset and 4 of length - 2 into a 4096-byte ring that starts with the 207 bytes of PREBUF and is written
from 207; a reference whose offset is the write position ends the data. 'MELA' holds the RTF as it is. The CRC is
not checked: what decompresses is read.

`html`: an RTF with `\\fromhtml1` holds its HTML as the contents of `{\\*\\htmltag ...}` groups and the text outside
`\\htmlrtf ... \\htmlrtf0` runs (both scoped to their group); `\\par` and `\\line` are line breaks, `\\tab` a tab,
`\\'hh` a byte in the code page of the font in use (its charset, else `\\ansicpg`), `\\uN` a character (its `\\uc`
fallback skipped). Other destinations (`\\*` groups such as `\\mhtmltag`, the font and color tables) are no HTML."""
import struct

from . import rtf_lex
from .rtf_lex import BIN, CLOSE, HEX, OPEN, SYM, TEXT, WORD

PREBUF = (b"{\\rtf1\\ansi\\mac\\deff0\\deftab720{\\fonttbl;}{\\f0\\fnil \\froman \\fswiss \\fmodern \\fscript "
          b"\\fdecor MS Sans SerifSymbolArialTimes New RomanCourier{\\colortbl\\red0\\green0\\blue0\r\n\\par "
          b"\\pard\\plain\\f0\\fs20\\b\\i\\u\\tab\\tx")
LZFU, MELA = 0x75465A4C, 0x414C454D
RING = 4096
_IGNORED = frozenset({"fonttbl", "colortbl", "stylesheet", "info", "pict", "listtable", "listoverridetable",
                      "rsidtbl", "generator", "header", "footer", "object"})
_WORDS = {"par": "\r\n", "line": "\r\n", "tab": "\t", "lquote": "\u2018", "rquote": "\u2019", "ldblquote": "\u201c",
          "rdblquote": "\u201d", "bullet": "\u2022", "endash": "\u2013", "emdash": "\u2014", "enspace": "\u2002",
          "emspace": "\u2003"}
_SYMS = {"~": "\xa0", "_": "\u2011", "-": "\xad", "\\": "\\", "{": "{", "}": "}", "\t": "\t"}


def decompress(data: bytes) -> bytes:
    """The RTF a compressed RTF stream holds; ValueError when it is neither form."""
    if len(data) < 16:
        raise ValueError("short compressed RTF header")
    size, raw, magic = struct.unpack_from("<III", data)
    if magic == MELA:
        return bytes(data[16:16 + raw])
    if magic != LZFU:
        raise ValueError("unknown compressed RTF type")
    ring = bytearray(PREBUF) + bytearray(RING - len(PREBUF))
    out, pos, i, end = bytearray(), len(PREBUF), 16, min(len(data), size + 4)
    while i < end and len(out) < raw:
        flags = data[i]
        i += 1
        if not flags and i + 8 <= end and pos + 8 <= RING:
            run = data[i:i + 8]
            out += run
            ring[pos:pos + 8] = run
            pos, i = (pos + 8) % RING, i + 8
            continue
        for bit in range(8):
            if i >= end:
                break
            if not flags >> bit & 1:
                out.append(data[i])
                ring[pos] = data[i]
                pos, i = (pos + 1) % RING, i + 1
                continue
            if i + 1 >= end:
                return bytes(out)
            ref = data[i] << 8 | data[i + 1]
            i += 2
            off, n = ref >> 4, (ref & 15) + 2
            if off == pos:
                return bytes(out)
            if off + n <= RING and pos + n <= RING and not off < pos < off + n:
                run = ring[off:off + n]
                out += run
                ring[pos:pos + n] = run
                pos = (pos + n) % RING
                continue
            for _ in range(n):
                c = ring[off]
                out.append(c)
                ring[pos] = c
                off, pos = (off + 1) % RING, (pos + 1) % RING
    return bytes(out[:raw])


def encapsulates_html(data: bytes) -> bool:
    return b"\\fromhtml1" in data[:1024]


def encapsulates_text(data: bytes) -> bool:
    return b"\\fromtext" in data[:1024]


class _Group:
    __slots__ = ("tag", "skip", "suppress", "font", "uc", "table")

    def __init__(self):
        self.tag = self.skip = self.suppress = self.table = False
        self.font, self.uc = None, 1

    def copy(self):
        g = _Group()
        g.tag, g.skip, g.suppress, g.font, g.uc, g.table = (self.tag, self.skip, self.suppress, self.font, self.uc,
                                                            self.table)
        return g


def html(data: bytes) -> str:
    """The HTML an RTF with `\\fromhtml1` encapsulates."""
    out, pend, stack, g = [], rtf_lex.Pending(), [], _Group()
    fonts, ansicpg, table_font, first, star, fallback = {}, None, None, False, False, 0

    def flush():
        if pend:
            out.append(pend.flush(rtf_lex.codec(fonts.get(g.font), None, ansicpg)))

    for tok in rtf_lex.tokens(data):
        kind = tok[0]
        shown = g.tag or not (g.skip or g.suppress)
        if kind == TEXT or kind == HEX:
            raw = tok[1] if kind == TEXT else bytes((tok[1],))
            if fallback:
                raw, fallback = raw[fallback:], max(0, fallback - len(raw))
            if shown and raw:
                pend.push(raw)
            first = False
            continue
        flush()
        if kind == OPEN:
            stack.append(g)
            g, first, star = g.copy(), True, False
        elif kind == CLOSE:
            g, first, star, fallback = (stack.pop() if stack else g), False, False, 0
        elif kind == SYM:
            ch = tok[1]
            if ch == "*" and first:
                star = True
                continue
            if fallback:
                fallback -= 1
            elif shown and ch in _SYMS:
                out.append(_SYMS[ch])
            first = False
        elif kind == WORD:
            name, p = tok[1], tok[2]
            if first or star:
                dest = star or name in _IGNORED
                if star and name == "htmltag":
                    g.tag, g.skip = True, False
                elif dest:
                    g.tag, g.skip, g.table = False, True, name == "fonttbl"
                first = star = False
                if dest:
                    continue
            fallback = 0
            if name == "htmlrtf":
                g.suppress = p != 0
            elif name == "f":
                if g.table:
                    table_font = p
                else:
                    g.font = p
            elif name == "fcharset" and g.table:
                fonts[table_font] = p
            elif name == "ansicpg":
                ansicpg = p
            elif name == "uc" and p is not None:
                g.uc = max(0, p)
            elif name == "u" and p is not None:
                if shown:
                    out.append(chr(p + 0x10000 if p < 0 else p))
                fallback = g.uc
            elif shown and name in _WORDS:
                out.append(_WORDS[name])
        elif kind == BIN:
            first = False
    flush()
    return "".join(out).encode("utf-16-le", "surrogatepass").decode("utf-16-le", "replace")

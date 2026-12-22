"""Hancom's private characters and overlapped characters as text that says what is printed.

A Hangul document writes many of its symbols, boxed numbers and check boxes in Unicode's private-use areas, where a reader
sees nothing. The codes above U+F0000 are those seen in Hancom's PDFs: rhwp's `hancom_pua.rs` and
`composer/pua_surface.inc.rs` (MIT, github.com/edwardkim/rhwp) and the ones looked up the same way here; the line pieces
and the digits between two seen ones follow their order. U+F020 to U+F0FF is Wingdings by its published table, about 25 of
them seen in print and corrected where the print is plainer. A code in neither stays as it is."""
import re

from .word_fields import WINGDINGS

_PRIVATE = re.compile("[\uf020-\uf0ff\uf53a\U000f0000-\U000f0fff]")
_CIRCLED = ["⓪", *map(chr, range(0x2460, 0x2474)), *map(chr, range(0x3251, 0x3260)), *map(chr, range(0x32B1, 0x32C0))]
_BLACK = ["⓿", *map(chr, range(0x2776, 0x2780)), *map(chr, range(0x24EB, 0x24F5))]
_SHOWN = {
    **{0xF000 + k: c for k, c in WINGDINGS.items()}, 0xF0B7: "•", 0xF0FE: "☑", 0xF0FD: "☒", 0xF0A8: "□", 0xF06F: "□",
    0xF06D: "❍", 0xF0A0: "·", 0xF0A1: "○", 0xF0F9: "▭", 0xF0FA: "▫",
    **{0xF000 + k: c for k, c in zip((*range(0xDF, 0xE3), *range(0xE7, 0xEB)), "←→↑↓⬅➔⬆⬇")},
    0xF53A: "ᄒᆞᆫ", 0xF007F: "⬇", 0xF0090: "✺", 0xF0095: "㉾", 0xF00C1: "(끝)", 0xF00DA: "(예)", 0xF00E1: "(인)", 0xF012B: "(인)",
    **{0xF0288 + n: _CIRCLED[n] for n in range(10)}, **{0xF029C + n: _BLACK[n] for n in range(1, 10)},
    **{0xF02B0 + n: f"[{n}]" for n in range(1, 10)}, **{0xF02CD + n: f"[{n}]" for n in range(1, 10)},
    0xF02EA: "□", 0xF02EC: "◇", 0xF02EF: "⬩", 0xF02FB: "▸", 0xF02FC: "►", 0xF031C: "■", 0xF03A0: "↵", 0xF03A7: "⊟", 0xF03A8: "⊞",
    0xF03C5: "□", 0xF03DA: "□", **{0xF03EF + k: c for k, c in enumerate("한글과컴퓨터")}, 0xF03FF: "□",
    0xF0802: "-", **{0xF0806 + k: c for k, c in enumerate("┌┬┐├┼┤└┴┘─│┏┳┓┣╋┫┗┻┛━┃")}, 0xF081C: "┈", 0xF0827: "=",
    0xF0832: "═", 0xF0848: "–", 0xF0850: "‘", 0xF0851: "’", 0xF0852: "“", 0xF0853: "”", 0xF0854: "『", 0xF0855: "』",
}
# a number of two or three digits is kept a digit a character: (the code before the first digit, digits, the shape)
_BLOCKS = ((0xF0288, 2, 1), (0xF029C, 2, 2), (0xF02B9, 2, 3), (0xF02D6, 2, 4), (0xF0490, 3, 1))
SHAPES = ("CHAR", "SHAPE_CIRCLE", "SHAPE_REVERSAL_CIRCLE", "SHAPE_RECTANGLE", "SHAPE_REVERSAL_RECTANGLE")  # by border type
_CHECK, _CROSS = "vV✓✔√∨⋎", "xX×✗✕✖"
_BORDER = "\0\u3000◯●□■△▲☼◇◆▢♲♺♻"


def shown(s: str) -> str:
    """s with its private characters as what they print."""
    return _PRIVATE.sub(lambda m: _SHOWN.get(ord(m[0]), m[0]), s) if _PRIVATE.search(s) else s


def _number(s):
    """(number, shape) of digits kept a character each, else None."""
    for base, digits, shape in _BLOCKS:
        if len(s) == digits:
            places = [ord(c) - base for c in s]
            low = [1] + [10 * k for k in range(1, digits)]
            if all(a <= p < 10 * (k + 1) for k, (a, p) in enumerate(zip(low, places))):
                return int("".join(str(p - 10 * k) for k, p in enumerate(places))), shape
    return None


def overlapped(s: str, shape: int, stored: bool = False) -> str:
    """Characters printed on top of each other (글자 겹침), within a border by `shape` (SHAPES): a number in a circle or in
    brackets, a box with a check in it as a checked box. `stored`: a hwp record's, whose first may be the border itself."""
    if stored and len(s) > 1 and s[0] in _BORDER and (shape or s[0] in "\0\u3000"):
        s = s[1:]
    found = _number(s)
    if found:
        n, shape = found[0], shape or found[1]
    elif len(s) == 1 and _PRIVATE.match(s):  # a symbol with a border of its own
        return shown(s)
    else:
        s = shown(s).strip()
        boxed = shape in (3, 10) or s[:1] in ("□", "▢", "☐")
        mark = s.lstrip("□▢☐")
        if boxed and len(mark) == 1 and mark in _CHECK + _CROSS:
            return "☑" if mark in _CHECK else "☒"
        if not shape or not s:
            return s
        n = int(s) if s.isascii() and s.isdigit() and len(s) < 3 else None
    look = {1: _CIRCLED, 2: _BLACK}.get(shape, ())
    if n is not None and n < len(look):
        return look[n]
    return f"({s if n is None else n})" if shape in (1, 2) else f"[{s if n is None else n}]"

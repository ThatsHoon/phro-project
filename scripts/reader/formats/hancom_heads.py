"""Headings of a Hangul document that has no outline or title style: the paragraphs its author set apart by size or
bold or in a box of their own, as Korean reports are written. A document with headings of its own is left as it is."""
import re
from collections import Counter
from dataclasses import dataclass

from ..model import Break, Code, Heading, Math, Para, Table, Text
from .hancom import plain

OWN = 3          # a document with this many headings of its own needs none found
LONGEST = 60     # characters of a heading
BOXED = 30       # of one that starts with a box or a diamond, which also start sentences
BOXED_LEAST = 4  # of one alone in a table with no number before it
MOST_LINES = 0.5  # above this share of the paragraphs, or that of the text, a look sets nothing apart
MOST_TEXT = 0.3
TOC_RUN = 3      # lines in a row that end in a rising page number
ATTACHED = "attached"  # an attachment's title, which starts a part of its own
KINDS = ((ATTACHED, r"(?:붙\s*임|별\s*첨|별\s*지|첨\s*부|참\s*고)\s*(?:\d+|[Ⅰ-Ⅻ])?\s*[.):]?\s"), ("part", r"제\s*\d+\s*[편부]"), ("chapter", r"제\s*\d+\s*장"), ("section", r"제\s*\d+\s*절"),
         ("article", r"제\s*\d+\s*조"), ("roman", r"(?:[Ⅰ-Ⅻ]|[IVX]+(?=[.\s]))"),
         ("n4", r"\d+(?:[.-]\d+){3}"), ("n3", r"\d+(?:[.-]\d+){2}"), ("n2", r"\d+[.-]\d+"), ("n1", r"\d+(?:[.)]|\s)"),
         ("syllable", r"[가-하][.)]"), ("circle", r"[①-⑳]"), ("paren", r"\((?:\d+|[가-하])\)"),
         ("box", r"[□■❏▣◆◇▶▷►]"))
_KIND = re.compile("|".join(f"(?P<{name}>{rx})" for name, rx in KINDS))
_CAPTION = re.compile(r"[<\[(【〈]?\s*(?:그림|표|사진|도표|서식|figure|fig|table)\s*\.?\s*[\d\[(ⅠIVX가-하]", re.I)
_CHOICES = re.compile(r"[①-⑳].*[①-⑳]")  # the answers of an exam question
_PAGE = re.compile(r"[\s.·…‥]\s*(\d{1,4})$")
_ITEM = re.compile(r"[○●◦ㅇ◎\-–―※*·•∙]|.*귀\s*[하중]$|\d{4}년\s*\d+월\s*\d+일$")  # a list item, a note, an addressee or a date
_NUMBER = re.compile(r"(?:붙\s*임|별\s*첨|별\s*지|첨\s*부|참\s*고)?\s*(?:\d{1,2}|[Ⅰ-Ⅻ]|[IVX]+|[가-하](?=[.)]))?\s*[.)]?")  # a cell that holds only a number
_WORD = re.compile(r"[^\W\d_]")


def _kind(text: str) -> str:
    m = _KIND.match(text)
    return m.lastgroup if m else ""


def _contents(texts) -> set:
    """The positions of table-of-contents lines: TOC_RUN or more in a row that end in a page number that never falls."""
    out, run, last = set(), [], 0
    for i, t in enumerate([*texts, ""]):
        m = _PAGE.search(t)
        if m and int(m[1]) >= last:
            run.append(i)
            last = int(m[1])
            continue
        if len(run) >= TOC_RUN:
            out.update(run)
        run, last = ([i], int(m[1])) if m else ([], 0)
    return out


def _set_apart(text: str) -> bool:
    return (2 <= len(text) <= LONGEST and text[-1] not in ".?!;:,。" and len(_WORD.findall(text)) >= 2
            and not _CAPTION.match(text) and not _ITEM.match(text) and not _CHOICES.search(text)
            and (len(text) <= BOXED or _kind(text) != "box"))


def numbered(text: str) -> bool:
    """Whether the only text of a box is a heading by the number it starts with (Ⅱ 추진 방향, 붙임1 신청 현황)."""
    return (_set_apart(text) and _kind(text) not in ("", "circle", "paren", "box")
            and all(text.count(a) == text.count(b) for a, b in ("()", "“”", "‘’", "「」", "｢｣")))


def _levels(found) -> list:
    """A level for each (size, kind) in reading order: a look seen above closes what it opened, a larger one closes
    the smaller, and a new one opens a level below."""
    out, stack = [], []
    for look in found:
        if look[1] == ATTACHED:
            stack = []
        elif look in stack:
            del stack[stack.index(look):]
        else:
            while stack and (stack[-1][0] < look[0] or stack[-1] == (look[0], "")):
                stack.pop()
        stack.append(look)
        out.append(min(len(stack), 6))
    return out


def _some(chosen, seen) -> bool:
    """True when the chosen paragraphs are few enough, by count and by text, for their look to set them apart."""
    return (len(chosen) <= MOST_LINES * len(seen)
            and sum(seen[i].n for i in chosen) <= MOST_TEXT * sum(s.n for s in seen))


@dataclass
class _Seen:
    """A paragraph of the body, or a one-row table that may hold a heading and nothing else (`boxed`)."""
    block: object
    inlines: list
    n: int
    size: int
    bold: bool
    boxed: bool = False

    def __post_init__(self):
        self.text = plain(self.inlines).strip()
        self.kind = _kind(self.text)

    def fits(self, body) -> bool:
        """Whether it may be a heading by its text, in a document whose text is of size `body`."""
        if not _set_apart(self.text) or any(isinstance(x, (Break, Code, Math)) for x in self.inlines):
            return False
        if not self.boxed:
            return isinstance(self.block, Para) and self.size >= body
        return numbered(self.text) if self.kind else self.size > body and self.n >= BOXED_LEAST


def _box(b, inner) -> _Seen | None:
    """The one paragraph of a one-row table, with its number when that stands in a cell before it (Ⅱ | 추진 방향)."""
    if not isinstance(b, Table) or len(b.rows) != 1 or b.caption or b.hidden:
        return None
    full = [c.blocks for c in b.rows[0] if c.blocks]
    if not 1 <= len(full) <= 2 or any(len(x) != 1 or id(x[0]) not in inner for x in full):
        return None
    first, last = full[0][0], full[-1][0]
    inlines = last.inlines
    if first is not last:
        if not _NUMBER.fullmatch(plain(first.inlines).strip()):
            return None
        inlines = [*first.inlines, Text(" "), *last.inlines]
    return _Seen(b, inlines, *inner[id(last)][1:], boxed=True)


def _in_order(blocks, looks, inner) -> list:
    """`looks` and the boxes among `blocks`, in reading order; a paragraph outside `blocks` (a text box's) keeps its
    place after the one before it."""
    at = {id(b): k for k, b in enumerate(blocks)}
    out, last = [], -1
    for b, *look in looks:
        last = at.get(id(b), last)
        out.append((last, _Seen(b, b.inlines, *look)))
    out += [(k, box) for k, b in enumerate(blocks) if (box := _box(b, inner))]
    return [s for _, s in sorted(out, key=lambda x: x[0])]


def find(blocks: list, looks: list, inner: dict) -> None:
    """Turn the paragraphs of `blocks` that read as headings, and the boxes that hold one, into Headings. `looks` and
    `inner` are what hancom.Scopes.saw kept."""
    if sum(isinstance(b, Heading) for b in blocks) >= OWN or not looks:
        return
    sizes = Counter()
    for _, n, size, _ in looks:
        sizes[size] += n
    body = sizes.most_common(1)[0][0]
    seen = _in_order(blocks, looks, inner)
    skip = _contents([s.text for s in seen])
    fit = [i for i, s in enumerate(seen) if i not in skip and s.fits(body)]
    boxed = {i for i in fit if seen[i].boxed}
    larger = {i for i in fit if seen[i].size > body} - boxed
    bold = {i for i in fit if seen[i].bold} - larger - boxed
    chosen = set()
    for group in (boxed, larger, bold):
        if _some(chosen | group, seen):
            chosen |= group
    order = sorted(chosen)
    level = {id(seen[i].block): (n, seen[i].inlines)
             for i, n in zip(order, _levels([(seen[i].size, seen[i].kind) for i in order]))}
    for k, b in enumerate(blocks):
        if id(b) in level:
            blocks[k] = Heading(*level[id(b)], hidden=b.hidden)

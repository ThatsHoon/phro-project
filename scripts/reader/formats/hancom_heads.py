"""Headings of a Hangul document that has no outline or title style: the paragraphs its author set apart by size or
bold, as Korean reports are written. A document with headings of its own is left as it is."""
import re
from collections import Counter

from ..model import Break, Code, Heading, Math, Para
from .hancom import plain

OWN = 3          # a document with this many headings of its own needs none found
LONGEST = 60     # characters of a heading
BOXED = 30       # of one that starts with a box or a diamond, which also start sentences
MOST_LINES = 0.5  # above this share of the paragraphs, or that of the text, a look sets nothing apart
MOST_TEXT = 0.3
TOC_RUN = 3      # lines in a row that end in a rising page number
KINDS = (("part", r"제\s*\d+\s*[편부]"), ("chapter", r"제\s*\d+\s*장"), ("section", r"제\s*\d+\s*절"),
         ("article", r"제\s*\d+\s*조"), ("roman", r"(?:[Ⅰ-Ⅻ]|[IVX]+(?=[.\s]))"),
         ("n4", r"\d+(?:[.-]\d+){3}"), ("n3", r"\d+(?:[.-]\d+){2}"), ("n2", r"\d+[.-]\d+"), ("n1", r"\d+(?:[.)]|\s)"),
         ("syllable", r"[가-하][.)]"), ("circle", r"[①-⑳]"), ("paren", r"\((?:\d+|[가-하])\)"),
         ("box", r"[□■❏▣◆◇▶▷►]"))
_KIND = re.compile("|".join(f"(?P<{name}>{rx})" for name, rx in KINDS))
_CAPTION = re.compile(r"[<\[(【〈]?\s*(?:그림|표|사진|도표|서식|figure|fig|table)\s*\.?\s*[\d\[(ⅠIVX가-하]", re.I)
_CHOICES = re.compile(r"[①-⑳].*[①-⑳]")  # the answers of an exam question
_PAGE = re.compile(r"[\s.·…‥]\s*(\d{1,4})$")
_ITEM = re.compile(r"[○●◦ㅇ◎\-–―※*·•∙]|.*귀\s*[하중]$")  # a list item, a note or an addressee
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


def _levels(found) -> list:
    """A level for each (size, kind) in reading order: a look seen above closes what it opened, a larger one closes
    the smaller, and a new one opens a level below."""
    out, stack = [], []
    for look in found:
        if look in stack:
            del stack[stack.index(look):]
        else:
            while stack and (stack[-1][0] < look[0] or stack[-1] == (look[0], "")):
                stack.pop()
        stack.append(look)
        out.append(min(len(stack), 6))
    return out


def _some(chosen, looks) -> bool:
    """True when the chosen paragraphs are few enough, by count and by text, for their look to set them apart."""
    return (len(chosen) <= MOST_LINES * len(looks)
            and sum(looks[i][1] for i in chosen) <= MOST_TEXT * sum(n for _, n, *_ in looks))


def find(blocks: list, looks: list) -> None:
    """Turn the paragraphs of `blocks` that read as headings into Headings. `looks` is hancom.Scopes.saw's list."""
    if sum(isinstance(b, Heading) for b in blocks) >= OWN or not looks:
        return
    sizes = Counter()
    for _, n, size, _ in looks:
        sizes[size] += n
    body = sizes.most_common(1)[0][0]
    texts = [plain(b.inlines).strip() for b, *_ in looks]
    skip = _contents(texts)
    fit = [i for i, (b, _, size, _) in enumerate(looks)
           if isinstance(b, Para) and i not in skip and size >= body and _set_apart(texts[i])
           and not any(isinstance(x, (Break, Code, Math)) for x in b.inlines)]
    larger = {i for i in fit if looks[i][2] > body}
    bold = {i for i in fit if looks[i][3]} - larger
    chosen = set()
    for group in (larger, bold):
        if _some(chosen | group, looks):
            chosen |= group
    order = sorted(chosen)
    level = {id(looks[i][0]): n for i, n in zip(order, _levels([(looks[i][2], _kind(texts[i])) for i in order]))}
    for k, b in enumerate(blocks):
        if id(b) in level:
            blocks[k] = Heading(level[id(b)], b.inlines, hidden=b.hidden)

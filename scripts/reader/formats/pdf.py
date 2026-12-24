"""pdf to the document model: one "## Page N" section per page, with its headings, paragraphs,
tables, images, fields and comments.

The caps of the pdf reader live here; callers read them as `pdf.<NAME>` at call time, so a test
patches this module alone. `parse_bytes` opens the file with pdfnative (`NativeDoc`), or with
pdfium (`pdf_pdfium.PdfiumDoc`, falling back to native), and runs the page loop over either:
each page's `PageData` goes through the hidden-text rules, the char cap, rotation into
viewer space, lines, tables, images and renders (scanned pages, vector figures), with a
PDF_PAGE_SECONDS check between the steps. Paragraphs, headings and running headers are made after
the loop, over the lines every page kept.

Counts. A page that raises counts `page` (`_page_guard`); a step that raises, or a page that
runs out of time between steps, counts `page_part` once for that page; a page whose headings,
paragraphs or placement fail after the loop is left out and counts `page`. A render that fails
puts the page on `unrendered` like one with no render. A `timeout` ReadError always propagates.
The document totals of what pdfnative's caps dropped come from `NativeDoc.cut` alone, added once
at the end, except `bad_coord` (fragments with coordinates out of range): text was lost, so the
page counts `text`, once with the char cap.

A page whose glyphs without Unicode (dropped, counted `glyphs`) outnumber its chars is offered as
an image, as a scan is: pdfium renders it; native, with no render, puts it on `unrendered` and
counts `scan`.

Scanned pages and OCR (decisions 1-4 and 6 of the OCR plan). With an OCR session open
(`ocr.session()`), a scanned or unmapped page that renders also gives its Gray8 pixels in the same
render, counted once against PDF_RENDERS: pdfium renders it at OCR_DPI, native decodes the page's
own image (`raster.gray`). The pixels go to the worker and the page's image is held. After the loop
(`_ocr`) each page's words become its text, laid out as a lone TIFF page's (`ocr_layout.read`),
after the line `_Scanned page, text by OCR._`; a trusted page drops its image (its bytes refunded),
a picture area links its crop, a doubtful page links the image after its text, and a page OCR could
not read (failed, or late at the session's stop) keeps today's image. The other images of a page
OCR read, a vector figure render holding the page's own text, and an image the page's own text
lies under (`PageImage.under`: an OCR layer's scan, wherever the page draws it), are not read again
as pictures.
With OCR_QUEUE_BYTES of pixels already waiting, a page waits for room only until PDF_DEADLINE less
PDF_PAGE_SECONDS: it then goes late, and OCR stops there for this read, every later page today's
image. doc.meta["ocr"] holds the counts, and OCR_LATE joins the warnings when a page went late.
`glyphs` leaves out the fonts first met on a page whose text OCR gave. Without a session, when the
gray cannot be made, or when its long side is under OCR_MIN_EDGE, the page is today's.

Tagged pdf (ISO 32000-1 14.8). In a tagged file (`pdfnative.tagged`, the engine's `tags`), a page
is tagged when TAG_COVER of its visible chars, artifacts aside, lie in marked content that a block
element of the tree owns (`_page_tags`). On a tagged page the visible artifact text
(running heads, decoration) is said once a document as headers and footers
(`pdf_layout.marked_running`), page numbers aside, hidden artifact text counts as hidden, and
artifact pictures are left out; the fragments under an element with
/ActualText become one fragment of that text; each block's fragments make lines of their own, the
blocks in the tree's order and the lines of no block put among them by their top
(`_tagged_lines`); ruled tables are found among the fragments of no block only (`_found`); a
picture in a Figure takes its /Alt; and `pdf_layout.tagged_place` makes the
headings, list items, tables and paragraphs from the block types. Any other page, and every page
of a file that is not tagged, is read by its layout.
"""
import math
import time
from collections import Counter, defaultdict
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path

from .. import images, limits, ocr, ocr_pixels
from ..limits import ReadError
from ..model import Doc, Heading, Image, Para, Section, Table, Text
from . import hancom_heads, pdf_layout, pdf_tables

PDF_PAGE_OBJECTS = 100_000  # page objects (text, path, image, form) interpreted per page
PDF_PAGE_IMAGES = 64        # images kept per page
PDF_PAGES = 5_000           # pages read per conversion; the rest count page_cut
# seconds from the start for the page loop; the rest count page_cut. Measured on the 384-page spike file (id
# e4bc4dca33): native 11.1 s for all 384 pages, pdfium 9.2-9.6 s in the child; both finish under it
PDF_DEADLINE = 36.0
PDF_PAGE_SECONDS = 4.0      # seconds for one page, checked between its steps
PDF_PAGE_CHARS = 200_000    # chars on one page; past it the rest of its text counts `text`
# renders per conversion, scans and figures together. Measured (test_reader_pdf measure renders, 100 Letter
# scans of 1700x2200 gray Flate with 16-level paper grain, pypdfium2 5.15.2): 100 renders took 27.2-28.2 s, over
# the 10 s budget with zlib level 6 for the PNG (0.19 s of each 0.21 s render: pdfium 0.023, rows 0.002). Renders
# now compress at level 1: 100 took 6.1-6.4 s (white noise 6.9-7.0 s), so the cap stays 100. (Level 6 would have
# needed 30: 6.9-7.3 s; 40: 10.4-10.8 s.) A flat page costs 2.9 s for 100.
PDF_RENDERS = 100
RENDER_DPI, CROP_DPI, RENDER_LONG = 110, 150, 1_568
# pdfium: image pixels decoded per page; a page whose images total more has no render, and its
# images past the budget are not decoded (each counts `image`)
PDF_PAGE_DECODE_PIXELS = 4 * images._MAX_PIXELS
SCAN_COVER = 0.5            # no chars and one image covering this share of the page: a scan
# share of a page's chars that, drawn before an image and lying on it, make the image the scan of
# the page's text layer (PageImage.under). Corpus: a scanned pdf's pages 0.82-1.0, labels an
# image's box reaches on other pages at most 0.027
TEXT_UNDER = 0.5
FIGURE_PATHS = 32           # line and curve pieces a vector figure's paths draw
FIGURE_COVER = 0.03         # share of the page the figure's paths must cover
FIGURE_CELL = 12.0          # points of the grid a page's paths are grouped on: paths this near are one figure
FIGURE_RING = 8             # pieces of a path that is a frame at most: it lies on its box's edge alone
FIGURE_SPAN = 400           # grid cells a page is across at most
FIGURE_WORK = 400_000       # grid cells the boxes of a page's paths may fill, together; lines read to merge its figures
FIGURES_PAGE = 6            # figures one page shows apart; more are tried as one
FIGURE_PAD = 6.0            # points added around the figure's union box
OUTLINE_LINES = 4            # lines in a row an outline title may be set over
FIGURE_LINE = 0.5           # lines of prose this share of a figure's width wide holding most of its text: body text
FIGURE_ADVANCE = 1.0        # ems a char of a line of prose advances at most (spread labels advance more)
FIGURE_SMALL = 4.0          # points under which a line is no prose: text nobody reads on the page (a miniature)
FIGURE_CHARS = 20           # chars a line of prose holds at least when narrower than FIGURE_LINE (a column's line)
FIGURE_SHADE = 0.75         # share of a group's pieces drawn by shading under text that makes it a table's fills
TAG_COVER = 0.8             # share of a page's visible chars in tagged blocks that makes the page read by its tags
TINY_PT = 1.0               # text under this size is hidden ("tiny")
IMAGE_MIN_PX = 32           # images under this many pixels a side are left out, uncounted
IMAGE_MIN_PT = 16.0         # images drawn under this many points a side are left out, uncounted

ENGINES = ("native", "pdfium")  # pdfium only where pypdfium2 imports (the pdf venv)


# ---- geometry

def _area(b) -> float:
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def _cover(b, page) -> float:
    """The share of `page` that box `b` covers."""
    whole = _area(page)
    if whole <= 0:
        return 0.0
    clip = (max(b[0], page[0]), max(b[1], page[1]), min(b[2], page[2]), min(b[3], page[3]))
    return _area(clip) / whole


def _outside(b, page) -> bool:
    return b[2] <= page[0] or b[0] >= page[2] or b[3] <= page[1] or b[1] >= page[3]


def _one_line(s: str) -> str:
    """A comment's text, its author or a field label on one line, its line breaks as " / " (as a
    field value's are): a line of it must not start a markdown line such as "## Page 9"."""
    return " / ".join(part for part in (p.strip() for p in s.splitlines()) if part)


def _turn(rotate) -> int:
    turn = 0
    if isinstance(rotate, (int, float)) and not isinstance(rotate, bool) and math.isfinite(rotate):
        turn = int(round(rotate)) % 360
    return turn if turn in (90, 180, 270) else 0


def _view_point(x, y, turn, crop):
    """A page-space point in viewer space, as pdf_layout.rotate_into_view maps a fragment."""
    if not turn:
        return x, y
    x0, y0, x1, y1 = crop
    px, py = x - x0, y - y0
    if turn == 90:
        return py, (x1 - x0) - px
    if turn == 180:
        return (x1 - x0) - px, (y1 - y0) - py
    return (y1 - y0) - py, px


def _framed_titles(boxes, lns) -> set:
    """The indices of the lines that stand alone in one of `boxes` and are a title by their number."""
    out = set()
    for x0, y0, x1, y1 in boxes:
        t = pdf_tables.TOLERANCE
        held = [i for i, ln in enumerate(lns) if x0 - t <= (ln.box[0] + ln.box[2]) / 2 <= x1 + t
                and y0 - t <= (ln.box[1] + ln.box[3]) / 2 <= y1 + t]
        if len(held) == 1 and hancom_heads.numbered(lns[held[0]].text.strip()):
            out.add(held[0])
    return out


def _view_box(box, turn, crop):
    if not turn:
        return tuple(box)
    pts = [_view_point(x, y, turn, crop) for x in (box[0], box[2]) for y in (box[1], box[3])]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def _page_box(box, turn, crop):
    """A viewer-space box in page space: `_view_box` undone."""
    if not turn:
        return tuple(box)
    x0, y0, x1, y1 = crop
    w, h = x1 - x0, y1 - y0

    def back(vx, vy):
        if turn == 90:
            return x0 + w - vy, y0 + vx
        if turn == 180:
            return x0 + w - vx, y0 + h - vy
        return x0 + vy, y0 + h - vx
    pts = [back(x, y) for x in (box[0], box[2]) for y in (box[1], box[3])]
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def _view_page(turn, crop):
    """The crop box in viewer space: its width and height swap on a quarter turn."""
    if not turn:
        return tuple(crop)
    w, h = crop[2] - crop[0], crop[3] - crop[1]
    return (0.0, 0.0, h, w) if turn in (90, 270) else (0.0, 0.0, w, h)


def _dpi(box, dpi) -> float:
    """`dpi`, lowered so the long side of `box` (points) renders at most RENDER_LONG pixels."""
    long_side = max(box[2] - box[0], box[3] - box[1])
    if long_side <= 0:
        return dpi
    return min(dpi, RENDER_LONG * 72.0 / long_side)


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


def _decoded(data, deadline):
    """The Gray of a page's own image, decoded by the reader (raster.gray) before `deadline`, or None."""
    from .. import raster
    got = raster.gray(data, deadline=deadline)
    return got[0] if got else None


def _text_lines(frags, width, links=()):
    """The lines of a page's own text in reading order."""
    return pdf_layout.reading_order(pdf_layout.lines(frags, links), width)


def _tagged_lines(owned, frags, width, links=()):
    """The lines of a tagged page: each block's fragments (`owned`, {mcid: (sequence, block)}) are
    lines of their own in reading order, tagged with the block, the blocks in order of their first
    sequence and all at the page's word gap; the lines of no block, in reading order, go before the
    first block whose first line's top is below theirs."""
    gap = pdf_layout.word_gap(frags)
    groups, loose = defaultdict(list), []
    for f in frags:
        got = owned.get(f.mcid)
        if got is not None and got[1] >= 0:
            groups[got[1]].append((got[0], f))
        else:
            loose.append(f)
    out = []
    for block, got in sorted(groups.items(), key=lambda kv: min(s for s, _f in kv[1])):
        out.extend(replace(ln, tag=block)
                   for ln in pdf_layout.reading_order(pdf_layout.lines([f for _s, f in got], links, gap), width))
    for ln in pdf_layout.reading_order(pdf_layout.lines(loose, links, gap), width):
        at = next((i for i, other in enumerate(out) if other.tag >= 0 and other.box[3] < ln.box[3]
                   and (i == 0 or out[i - 1].tag != other.tag)), len(out))
        out.insert(at, ln)
    return out


def _actual(frags, owned, tags):
    """The fragments with those under a structure element with /ActualText (the nearest one around
    their marked content) made one fragment of that text, at the first one's place; none when the
    text is empty."""
    out, merged, holder = [], {}, {}
    for f in frags:
        got = owned.get(f.mcid)
        if got is None:
            out.append(f)
            continue
        if got[1] not in holder:
            holder[got[1]] = next((i for i in tags.ancestors(got[1]) if tags.elements[i].actual is not None), -1)
        el = holder[got[1]]
        if el < 0:
            out.append(f)
        elif el in merged:
            merged[el][1].append(f)
        else:
            merged[el] = (len(out), [f])
            out.append(None)
    for el, (at, span) in merged.items():
        text = tags.elements[el].actual
        out[at] = replace(span[0], text=text, width=pdf_layout.span_width(span), char_offsets=(),
                          char_gaps=()) if text.strip() else None
    return [f for f in out if f is not None]


def _holds_text(frags, box) -> bool:
    """Whether the centre of a fragment with text lies in `box` (page space)."""
    for f in frags:
        if f.text.strip():
            fb = pdf_layout.box_of([f])
            cx, cy = (fb[0] + fb[2]) / 2, (fb[1] + fb[3]) / 2
            if box[0] <= cx <= box[2] and box[1] <= cy <= box[3]:
                return True
    return False


def _within(a, b) -> bool:
    return b[0] <= a[0] and b[1] <= a[1] and a[2] <= b[2] and a[3] <= b[3]


def _figure_boxes(marks, page, tables, lines) -> list:
    """The boxes of the page's vector figures among its path `marks` (pdf_tables.PathCollector.marks, in the frame of
    `page`), largest first. The paths that gave no rule, but for one covering FIGURE_WHOLE of the page (a background)
    and one inside a ruled table (`tables`, boxes, grown by pdf_tables.TOLERANCE: the squares a table's joints are
    filled with), are grouped where they lie within a FIGURE_CELL of one another or of one rule outside the ruled tables
    (`_groups_of`: a chart's bars meet on its axis); a group, with the pieces of the rules inside its box that lie in no
    ruled table, is a figure by `_is_figure` unless it is a table's fills (FIGURE_SHADE of its pieces shading under
    text and none of its rules loose, `_shading`: a ruleless table's row and cell fills, a text box's) or decor (panels
    and lines alone, a line pdf_tables.TOLERANCE thin and FIGURE_CELL long at least, the lines half the pieces in its
    box or more, with no text in its box: a band over a dotted line).
    Groups whose boxes overlap are one figure when their union is one too. When no group is a figure, or more than
    FIGURES_PAGE are, the union of all the paths is tried as one (scattered marks that make a drawing together), its
    loose rules those that reach into its box."""
    within = _within

    def union(a, b):
        return min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3])

    def whole(box, pieces):
        return pieces + sum(n for b, n in ruled if within(b, box))
    grown = [(t[0] - pdf_tables.TOLERANCE, t[1] - pdf_tables.TOLERANCE, t[2] + pdf_tables.TOLERANCE,
              t[3] + pdf_tables.TOLERANCE) for t in tables]
    paths = [(b, n, rule, panel) for b, n, rule, panel in marks
             if _cover(b, page) < limits.FIGURE_WHOLE and not any(within(b, t) for t in (tables if rule else grown))]
    if not any(not rule for _b, _n, rule, _p in paths):
        return []
    ruled = [(b, n) for b, n, rule, _p in marks if rule and not any(within(b, t) for t in tables)]
    lines = [((ln.box[0] + ln.box[2]) / 2, (ln.box[1] + ln.box[3]) / 2, len(ln.text), ln.box[2] - ln.box[0],
              ln.size >= FIGURE_SMALL and ln.box[2] - ln.box[0] <= FIGURE_ADVANCE * ln.size * len(ln.text))
             for ln in lines]
    flags = _shading(paths, lines, page)
    flat = pdf_tables.TOLERANCE

    def drawing(members, everywhere):
        box, pieces, shaded, bare, thin = None, 0, 0, True, 0
        for i in members:
            b, n, rule, panel = paths[i]
            if not rule:
                box, pieces, shaded = b if box is None else union(box, b), pieces + n, shaded + n * flags[i]
                line = min(b[2] - b[0], b[3] - b[1]) <= flat and max(b[2] - b[0], b[3] - b[1]) >= FIGURE_CELL
                bare, thin = bare and (panel or line), thin + n * line
        loose = any(flags[i] and paths[i][2] and (not everywhere or _meets(paths[i][0], box)) for i in members)
        if not loose and shaded >= FIGURE_SHADE * pieces:
            return None
        if bare and 2 * thin >= whole(box, pieces) and not any(
                box[0] <= x <= box[2] and box[1] <= y <= box[3] for x, y, *_ in lines):
            return None
        return box, pieces
    found = []
    for members in _groups_of(paths, page):
        got = drawing(members, False)
        if got and _cover(got[0], page) >= FIGURE_COVER and _is_figure(got[0], whole(*got), page, lines):
            found.append(got)
    merged, left = True, FIGURE_WORK
    while merged:
        merged = False
        for i, (a, n) in enumerate(found):
            for j in range(i + 1, len(found)):
                b, m = found[j]
                if not (a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]):
                    continue
                left -= len(lines) + 1
                if left < 0:
                    break
                if _is_figure(union(a, b), n + m, page, lines):
                    found[i] = (union(a, b), n + m)
                    del found[j]
                    merged = True
                    break
            if merged or left < 0:
                break
    found = [box for box, _n in found]
    if found and len(found) <= FIGURES_PAGE:
        return sorted(found, key=lambda f: -(f[2] - f[0]) * (f[3] - f[1]))
    got = drawing(range(len(paths)), True)
    return [got[0]] if got and _is_figure(got[0], whole(*got), page, lines) else []


def _meets(a, b) -> bool:
    return a[0] <= b[2] and b[0] <= a[2] and a[1] <= b[3] and b[1] <= a[3]


def _shading(paths, lines, page) -> list:
    """Per path of `paths` ((box, pieces, rule, panel) each): for one that gave no rule, whether it is shading under
    text; for a rule, whether it is loose, on the sides of no shading (`_lining`: a connector, a chart's grid or
    series). Shading is a panel that a line of `lines` (as `_figure_boxes` gives them) runs over, its middle height
    inside the panel and its run across reaching in, or that shares a whole side with such a panel, through others
    like it (the cells of one table), and that holds no path but shading, panels of its own box and rules on its sides.
    Panels are judged smallest first within FIGURE_WORK grid cells and lines looked at; past them a panel is no
    shading, and every rule is loose once the work is spent."""
    rows = defaultdict(list)
    for x, y, _n, width, _set in lines:
        rows[_cell(x, y, page)[1]].append((y, x - width / 2, x + width / 2))
    at = defaultdict(list)
    for i, (b, _n, _rule, _p) in enumerate(paths):
        at[_cell((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, page)].append(i)
    panels = [i for i, p in enumerate(paths) if p[3] and not p[2]]
    under, left = set(), FIGURE_WORK
    for i in panels:
        b = paths[i][0]
        y0, y1 = _cell(b[0], b[1], page)[1], _cell(b[2], b[3], page)[1]
        for row in range(y0, y1 + 1):
            for y, a, z in rows.get(row, ()):
                left -= 1
                if b[1] <= y <= b[3] and a < b[2] and b[0] < z:
                    under.add(i)
                    break
            if i in under or left < 0:
                break
        if left < 0:
            break
    sides, parent = {}, {i: i for i in panels}

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in panels:
        x0, y0, x1, y1 = (round(2 * v) for v in paths[i][0])
        for key, own in ((("x", x0, y0, y1), False), (("x", x1, y0, y1), True),
                         (("y", y0, x0, x1), False), (("y", y1, x0, x1), True)):
            j = sides.get((key, not own))
            if j is not None:
                parent[root(i)] = root(j)
            sides.setdefault((key, own), i)
    near = {root(i) for i in under}
    shade = [False] * len(paths)
    for i in sorted((i for i in panels if root(i) in near), key=lambda i: _area(paths[i][0])):
        b = paths[i][0]
        (x0, y0), (x1, y1) = _cell(b[0], b[1], page), _cell(b[2], b[3], page)
        left -= (x1 - x0 + 1) * (y1 - y0 + 1)
        if left < 0:
            break
        shade[i] = not any(
            j != i and not shade[j] and not (paths[j][3] and paths[j][0] == b) and _within(paths[j][0], b)
            and not (paths[j][2] and _lining(paths[j][0], b))
            for cx in range(x0, x1 + 1) for cy in range(y0, y1 + 1) for j in at.get((cx, cy), ()))
    sides = defaultdict(list)
    for i in panels:
        if shade[i]:
            b = paths[i][0]
            (x0, y0), (x1, y1) = _cell(b[0], b[1], page), _cell(b[2], b[3], page)
            left -= 2 * (x1 - x0 + y1 - y0) + 1
            if left < 0:
                break
            for c in ({(x, y) for x in range(x0, x1 + 1) for y in (y0, y1)}
                      | {(x, y) for y in range(y0, y1 + 1) for x in (x0, x1)}
                      | {_cell((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, page)}):
                sides[c].append(i)
    for j, (r, _n, rule, _p) in enumerate(paths):
        if rule:
            cx, cy = _cell((r[0] + r[2]) / 2, (r[1] + r[3]) / 2, page)
            shade[j] = left < 0 or not any(_lining(r, paths[i][0]) for dx in (-1, 0, 1) for dy in (-1, 0, 1)
                                           for i in sides.get((cx + dx, cy + dy), ()))
    return shade


def _lining(r, b) -> bool:
    """Whether a rule's box `r` lies on the sides of the box `b`, within twice pdf_tables.TOLERANCE: its frame, drawn
    on it or just inside, or a line along one of its edges (a cell's border, where a chart's grid and series cross the
    panel inside)."""
    t = 2 * pdf_tables.TOLERANCE
    if all(abs(u - v) <= t for u, v in zip(r, b)):
        return True
    if r[3] - r[1] <= t and (abs(r[1] - b[1]) <= t or abs(r[3] - b[3]) <= t):
        return True
    return r[2] - r[0] <= t and (abs(r[0] - b[0]) <= t or abs(r[2] - b[2]) <= t)


def _cell(x, y, page):
    return (max(0, min(int((x - page[0]) // FIGURE_CELL), FIGURE_SPAN)),
            max(0, min(int((y - page[1]) // FIGURE_CELL), FIGURE_SPAN)))


def _labels(box, lines) -> list:
    """Indexes into `lines` of the labels round a picture in `box` (viewer space): lines smaller than the page's body
    text (the size of most of its chars), of two words at most or of words that each hold a digit with chars advancing
    more than FIGURE_ADVANCE ems (a row of ticks), and no line of a paragraph (no other line less than its height, its
    size when set on a slant, above or below it), within FIGURE_CELL and their own height of the picture, or of a
    label taken, while across or along the picture's extent (a chart's ticks, its rotated dates). One such line alone
    is no labels (a page number beside a logo). Once two are taken (a chart), lines at the body's size whose words each
    hold a digit (its values) are taken the same way."""
    sizes = Counter()
    for ln in lines:
        sizes[round(ln.size, 1)] += len(ln.text)
    body = sizes.most_common(1)[0][0] if sizes else 0.0
    near = []
    for i, ln in enumerate(lines):
        b, words = ln.box, ln.text.split()
        gap = FIGURE_CELL + b[3] - b[1]
        ticks = (b[2] - b[0] > FIGURE_ADVANCE * ln.size * len(ln.text)
                 and all(any(c.isdigit() for c in w) for w in words))
        across = b[0] - gap < box[2] and box[0] - gap < b[2] or b[1] - gap < box[3] and box[1] - gap < b[3]
        size = round(ln.size, 1)
        value = size == body and all(any(c.isdigit() for c in w) for w in words)
        if words and (size < body or value) and (len(words) <= 2 or ticks) and across:
            near.append(i)
    short = set(near)

    def stacked(i):
        b = lines[i].box
        h = lines[i].size if lines[i].slanted else b[3] - b[1]
        return any(j not in short and o.box[0] < b[2] and b[0] < o.box[2]
                   and (0 <= b[1] - o.box[3] < h or 0 <= o.box[1] - b[3] < h)
                   for j, o in enumerate(lines))
    near = [i for i in near if not stacked(i)]
    got, reach = [], box

    def grow(near):
        nonlocal reach
        grew = True
        while grew:
            grew, rest = False, []
            for i in near:
                b = lines[i].box
                gap = FIGURE_CELL + b[3] - b[1]
                if (b[0] - gap <= reach[2] and reach[0] - gap <= b[2] and b[1] - gap <= reach[3]
                        and reach[1] - gap <= b[3]):
                    got.append(i)
                    reach = (min(reach[0], b[0]), min(reach[1], b[1]), max(reach[2], b[2]), max(reach[3], b[3]))
                    grew = True
                else:
                    rest.append(i)
            near = rest
        return near
    rest = grow([i for i in near if round(lines[i].size, 1) < body])
    if len(got) < 2:
        return []
    grow(rest + [i for i in near if round(lines[i].size, 1) == body])
    return sorted(got)


def _is_figure(box, pieces, page, lines) -> bool:
    """Whether a group of paths in `box` drawing `pieces` line and curve pieces is a figure: FIGURE_PATHS pieces or
    more, FIGURE_COVER of the page or more, and lines of prose (`lines` at least FIGURE_LINE of its width wide or of
    FIGURE_CHARS chars or more, whose chars advance at most FIGURE_ADVANCE ems each) hold no more than half the chars
    of the lines whose centre lies in it (else it is a box of body text, or icons beside columns of it). A line
    smaller than FIGURE_SMALL is text of the drawing and no prose."""
    if pieces < FIGURE_PATHS or _cover(box, page) < FIGURE_COVER:
        return False
    chars = wide = 0
    across = FIGURE_LINE * (box[2] - box[0])
    for x, y, n, width, set_close in lines:
        if box[0] <= x <= box[2] and box[1] <= y <= box[3]:
            chars += n
            if set_close and (width >= across or n >= FIGURE_CHARS):
                wide += n
    return wide * 2 <= chars


def _groups_of(paths, page) -> list:
    """The indexes into `paths` ((box, pieces, rule, panel) each) of each group that holds a path that is no rule. Two
    paths are in one group when their boxes, laid on a grid of FIGURE_CELL points, share a cell or hold neighbouring
    ones; a rule, and a path of up to FIGURE_RING pieces (a frame), lies on the cells of its box's edge alone. The cells
    of all the boxes are at most FIGURE_WORK; past them the paths left make one group."""
    parent = list(range(len(paths)))

    def root(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    owner, left, rest = {}, FIGURE_WORK, None
    for i, (b, n, rule, _s) in enumerate(paths):
        (x0, y0), (x1, y1) = _cell(b[0], b[1], page), _cell(b[2], b[3], page)
        ring = (rule or n <= FIGURE_RING) and x1 - x0 > 1 and y1 - y0 > 1
        left -= 2 * (x1 - x0 + y1 - y0) if ring else (x1 - x0 + 1) * (y1 - y0 + 1)
        if left < 0:
            rest = i if rest is None else rest
            parent[root(i)] = root(rest)
            continue
        if ring:
            at = ([(x, y) for x in range(x0, x1 + 1) for y in (y0, y1)]
                  + [(x, y) for y in range(y0, y1 + 1) for x in (x0, x1)])
        else:
            at = [(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)]
        for c in at:
            j = owner.setdefault(c, i)
            if j != i:
                parent[root(i)] = root(j)
    for (x, y), i in owner.items():
        for near in ((x + 1, y), (x, y + 1), (x + 1, y + 1), (x + 1, y - 1)):
            j = owner.get(near)
            if j is not None and root(i) != root(j):
                parent[root(i)] = root(j)
    groups = defaultdict(list)
    for i in range(len(paths)):
        groups[root(i)].append(i)
    return [m for m in groups.values() if any(not paths[i][2] for i in m)]


def _middle(box, turn, crop) -> float:
    """The height in viewer space of the middle of a page-space box, or -inf (the page's end) for None: a field or an
    attached file goes after the line its widget sits on."""
    if box is None:
        return -math.inf
    vb = _view_box(box, turn, crop)
    return (vb[1] + vb[3]) / 2


def _attachment(name, size, kind) -> Para:
    """`Attached file: name (size bytes, media type)` of an embedded file."""
    about = ", ".join(x for x in (f"{size} bytes" if size is not None else "", kind) if x)
    return Para([Text(f"Attached file: {_one_line(name)}" + (f" ({about})" if about else ""))])


def _label(label, number) -> str:
    """The page section's title from its page label: `p. <label>`, none when the label is the page number."""
    return f"p. {_one_line(label)}" if label and label.strip() and label.strip() != str(number) else ""


def _unturned(box, turn):
    """A fractional box (x0, y0, x1, y1), y down, of `ocr_pixels.rotate(g, turn)`, as a box of `g`."""
    x0, y0, x1, y1 = box
    if turn == 90:
        return y0, 1 - x1, y1, 1 - x0
    if turn == 180:
        return 1 - x1, 1 - y1, 1 - x0, 1 - y0
    if turn == 270:
        return 1 - y1, x0, 1 - y0, x1
    return box


# ---- one page

class _Kept:
    """What a page keeps for the pass after the loop."""

    def __init__(self, number, view):
        self.number = number
        self.view = view          # the crop box in viewer space
        self.turn, self.crop = 0, view
        self.lines = []
        self.items = []           # (top, x, seq, block): tables, images and renders
        self.boxes = []           # the one-row frames that are no table (pdf_tables.tables)
        self.hidden = []          # hidden Paras, one per text object
        self.comments = []
        self.blocks = []
        self.pending = None       # (ticket, png, alt, whole) of a page sent to OCR, its image not placed yet
        self.links = []           # the page's links, kept for its OCR text
        self.glyphs = (0, 0)      # (`glyphs` counted on this page, glyphs it showed without Unicode)
        self.tags = None          # {mcid: (sequence, block)} of a tagged page (`_page_tags`), else None
        self.artifacts = []       # the visible /Artifact lines of a tagged page, in viewer space
        self.alts = {}            # {Figure element: /Alt} of the page's figures no picture took
        self.ocr_read = False     # its text came from OCR


class _Reader:
    def __init__(self, native, ctx, clock, started, engine, seconds=None):
        self.native, self.ctx, self.clock, self.started = native, ctx, clock, started
        self.engine = engine
        self.seconds = PDF_DEADLINE if seconds is None else seconds
        self.budget = pdf_tables.TableBudget()
        self.model = pdf_layout.load_model()
        self.renders = 0
        self.image_bytes = 0
        self.unrendered = []
        self.figures = []
        self.part = False   # page_part already counted for the page being read
        self.text_cut = False  # text already counted for the page being read
        self.ocr = ocr.session()
        self.ocr_stopped = False  # a page went late at submit: no later page is sent in this read

    # -- counting

    @contextmanager
    def _page_guard(self, kind):
        """Decision 5: any exception, a non-timeout ReadError included, counts under `kind`
        ("page" or "page_part") and the loop goes on; a timeout propagates."""
        try:
            yield
        except ReadError as e:
            if e.kind == "timeout":
                raise
            self._fail(kind)
        except Exception:
            self._fail(kind)

    def _fail(self, kind):
        if kind == "page_part":
            self._part()
        else:
            self.ctx.skipped[kind] += 1
        if self.ctx.skipped[kind] == 1:
            self.ctx.warnings.append(f"{kind}: skipped damaged part")

    def _part(self):
        if not self.part:
            self.part = True
            self.ctx.skipped["page_part"] += 1

    def _lost_text(self):
        """Text of the page being read was dropped (the char cap, or fragments whose
        coordinates were not finite): `text`, once for the page."""
        if not self.text_cut:
            self.text_cut = True
            self.ctx.skipped["text"] += 1

    def _late(self, t0) -> bool:
        if self.clock() - t0 > PDF_PAGE_SECONDS:
            self._part()
            return True
        return False

    # -- the loop

    def run(self, pages) -> Doc:
        native = self.native
        count = native.page_count
        if pages is None:
            indices = range(count)
        else:
            first, last = int(pages[0]), int(pages[1])
            if first > count:
                raise ReadError("damaged", f"pages {first}-{last} past the end ({count} pages)")
            indices = range(max(0, first - 1), min(count, last))
        kept, stopped = [], False
        for n, index in enumerate(indices):
            late = self.clock() - self.started > self.seconds
            if n >= PDF_PAGES or late:
                self.ctx.skipped["page_cut"] += len(indices) - n
                if late:
                    self.ctx.warnings.append(limits.READ_LATE)
                stopped = True
                break
            got = []
            with self._page_guard("page"):
                got.append(self._page(index))
            if got:
                kept.append(got[0])
        doc = Doc()
        if self.ocr is not None:
            doc.meta["ocr"] = self._ocr(kept)
            if doc.meta["ocr"]["stopped_at"] is not None:
                doc.warnings.append(limits.OCR_LATE)
        for kind, value in native.cut.items():
            if kind == "glyphs":
                value = self._glyphs(value, kept)
            if value > 0 and kind != "bad_coord":  # bad_coord is counted `text` per page
                self.ctx.skipped[kind] += value
        if native.xfa:
            self.ctx.skipped["xfa"] = 1
        start = pages is None or int(pages[0]) <= 1
        files = [a for a in native.attachments if a[3] is None] if start else []
        if files or any(a[3] in indices for a in native.attachments):
            self.ctx.skipped["attachment"] = 1
        if not kept and not stopped:
            raise ReadError("damaged", "no readable pages")
        if kept:
            kept[0].items.extend((math.inf, -math.inf, -3 - k, _attachment(name, size, kind))
                                 for k, (name, size, kind, _page, _box) in enumerate(files))
        doc.headers, doc.footers, kept = self._after(kept)
        if not kept and not stopped:
            raise ReadError("damaged", "no readable pages")
        labels = getattr(native, "labels", {})
        doc.blocks = [Section("page", number=k.number, blocks=k.blocks, comments=k.comments,
                              title=_label(labels.get(k.number - 1), k.number))
                      for k in kept]
        doc.meta.update(engine=self.engine, pages_total=count, unrendered=self.unrendered, figures=self.figures)
        return doc

    @staticmethod
    def _glyphs(total, kept):
        """`glyphs` less the fonts first counted on pages whose text OCR gave; at least 1 while a page
        OCR did not read lost glyphs (a font is counted once per document, on its first page)."""
        left = total - sum(k.glyphs[0] for k in kept if k.ocr_read)
        lost = any(k.glyphs[1] for k in kept if not k.ocr_read)
        return max(left, 1) if lost and total > 0 else max(left, 0)

    def _page(self, index) -> _Kept:
        self.part = self.text_cut = False
        t0 = self.clock()
        pd = self.native.page(index)
        if pd.cut.get("page_part", 0) > 0:
            self.part = True  # pdfnative counted this page read in part already
        if pd.cut.get("bad_coord", 0) > 0:
            self._lost_text()
        if pd.cut.get("text", 0) > 0:
            self.text_cut = True  # the interpreter's char cap counted `text` for this page
        turn = pdf_layout.upright_turn(pd.fragments, _turn(pd.rotate))
        view = _view_page(turn, pd.box)
        keep = _Kept(pd.number, view)
        keep.turn, keep.crop = turn, pd.box
        keep.glyphs = (pd.cut.get("glyphs", 0), pd.unmapped)
        keep.comments = [Para([Text(f"Comment by {_one_line(c.author)}: {_one_line(c.text)}" if c.author
                                    else f"Comment: {_one_line(c.text)}")],
                              hidden="hidden" if c.hidden else "") for c in pd.comments]
        for k, (label, value, hidden, box) in enumerate(pd.fields):
            para = Para([Text(f"Field {_one_line(label)}: {value}")], hidden="hidden" if hidden else "")
            keep.items.append((_middle(box, turn, pd.box), 0.0, 3000 + k, para))
        files = [a for a in getattr(self.native, "attachments", ()) if a[3] == index]
        for k, (name, size, kind, _page, box) in enumerate(files):
            keep.items.append((_middle(box, turn, pd.box), 0.0, 3500 + k, _attachment(name, size, kind)))
        scan = None
        unmapped = pd.unmapped > pd.chars  # mostly glyphs without Unicode: an image, like a scan
        if pd.chars == 0 or unmapped:
            covers = [(_cover(im.box, pd.box), i) for i, im in enumerate(pd.images)]
            best = max(covers, default=(0.0, -1))
            if best[0] >= SCAN_COVER:
                scan = pd.images[best[1]]
        state = {"frags": [], "links": [], "read": _text_lines}
        steps = (lambda: self._text(pd, turn, keep, state),
                 lambda: self._tables(pd, turn, keep, state),
                 lambda: self._images(pd, turn, keep, state, scan),
                 lambda: self._renders(pd, turn, keep, scan, unmapped, state))
        for k, step in enumerate(steps):
            if k and self._late(t0):
                break
            with self._page_guard("page_part"):
                step()
        return keep

    # -- steps

    def _page_tags(self, index, frags):
        """{mcid: (walk sequence, block element)} of the page's marked content when the page is
        tagged (TAG_COVER of its visible chars, artifacts aside, in a block, and the artifacts no more
        chars than the rest: a page drawn mostly as artifacts reads by its layout), else None."""
        tags = getattr(self.native, "tags", None)
        if tags is None:
            return None
        owned = {mcid: (seq, tags.block(el)) for mcid, (seq, el) in tags.page(index).items()}
        if not owned:
            return None
        total = covered = aside = 0
        for f in frags:
            if f.hidden:
                continue
            n = sum(1 for ch in f.text if not ch.isspace())
            if f.artifact:
                aside += n
                continue
            total += n
            got = owned.get(f.mcid)
            covered += n if got is not None and got[1] >= 0 else 0
        return owned if total and covered >= TAG_COVER * total and aside <= total else None

    def _text(self, pd, turn, keep, state):
        frags = sorted(pd.fragments, key=lambda f: f.order)
        frags = self._hide(frags, pd.box, pd.images)
        frags = self._chars(frags)
        keep.tags = self._page_tags(pd.number - 1, frags)
        if keep.tags is not None:
            owned = keep.tags
            aside = [f for f in frags if f.artifact and not f.hidden]
            keep.artifacts = pdf_layout.lines(pdf_layout.rotate_into_view(aside, turn, pd.box))
            frags = _actual([f for f in frags if f.hidden or not f.artifact], owned, self.native.tags)
            state["read"] = lambda visible, width, links=(): _tagged_lines(owned, visible, width, links)
        view = pdf_layout.rotate_into_view(frags, turn, pd.box)
        state["frags"] = view
        state["links"] = [(_view_box(b, turn, pd.box), url) for b, url in pd.links]
        self._layout(keep, state)
        groups = defaultdict(list)
        for f in view:
            if f.hidden:
                groups[f.obj].append(replace(f, hidden=""))
        for obj in sorted(groups):
            text = " ".join(ln.text for ln in pdf_layout.lines(groups[obj]))
            if text.strip():
                keep.hidden.append(Para([Text(text)], hidden="hidden"))

    def _layout(self, keep, state):
        visible = [f for f in state["frags"] if not f.hidden]
        keep.lines = state["read"](visible, keep.view[2] - keep.view[0], links=state["links"])

    def _hide(self, frags, box, images):
        """The hidden rules, in page space: ocg as given, then offcrop, tiny and invisible.
        Invisible text whose centre lies on an image is read (the image is then `under` the
        page's text, an OCR layer's scan, left out by `_images`)."""
        out = []
        for f in frags:
            kind = f.hidden
            if not kind:
                fb = pdf_layout.box_of([f])
                if _outside(fb, box):
                    kind = "offcrop"
                elif abs(f.size) < TINY_PT:
                    kind = "tiny"
                elif f.invisible:
                    cx, cy = (fb[0] + fb[2]) / 2, (fb[1] + fb[3]) / 2
                    if not any(im.box[0] <= cx <= im.box[2] and im.box[1] <= cy <= im.box[3]
                               for im in images):
                        kind = "invisible"
            out.append(replace(f, hidden=kind) if kind != f.hidden else f)
        return out

    def _chars(self, frags):
        total = 0
        for k, f in enumerate(frags):
            total += sum(1 for ch in f.text if not ch.isspace())
            if total > PDF_PAGE_CHARS:
                self._lost_text()
                return frags[:k]
        return frags

    def _tables(self, pd, turn, keep, state):
        def view(items):
            return [pdf_tables.Segment(*_view_box((s.x0, s.y0, s.x1, s.y1), turn, pd.box))
                    for s in items]

        self._found(keep, state, view(pd.segments), view(pd.short))

    def _found(self, keep, state, segments, short):
        """The ruled tables of `segments` over the page's fragments, on a tagged page over those of
        no block only (the tree gives the rest its tables), placed as items; their words leave the
        lines."""
        frags = state["frags"]
        if keep.tags is not None:
            frags = [f for f in frags if keep.tags.get(f.mcid, (0, -1))[1] < 0]
        found = pdf_tables.tables(segments, frags, keep.number, self.budget,
                                  self.ctx.skipped, short=short, model=self.model, boxes=keep.boxes)
        used = set()
        for k, got in enumerate(found):
            used |= set(got.used)
            keep.items.append((got.bbox[3], got.bbox[0], k, got.table, got.bbox[2]))
            state.setdefault("tables", []).append(got.bbox)
        if used:
            state["frags"] = [f for f in state["frags"] if f.order not in used]
            self._layout(keep, state)

    def _images(self, pd, turn, keep, state, scan):
        """The page's pictures as items. Decision 8: one the page's text lies under (a scan under
        its text layer), one of a single colour and one drawn wholly outside the page's crop are
        left out, uncounted; a picture's pixels are decoded and encoded only once it is chosen."""
        shown, pictures = [], []
        crop = pd.box
        tags = self.native.tags if keep.tags is not None else None
        figures = {}
        if tags is not None:
            for _seq, el in keep.tags.values():
                figure = tags.nearest(el, ("Figure",))
                if figure >= 0 and tags.elements[figure].alt:
                    figures[figure] = tags.elements[figure].alt
        for i, im in enumerate(pd.images):
            if im is scan or im.under or (tags is not None and im.artifact):
                continue
            if im.box[2] <= crop[0] or im.box[0] >= crop[2] or im.box[3] <= crop[1] or im.box[1] >= crop[3]:
                continue
            w, h = im.box[2] - im.box[0], im.box[3] - im.box[1]
            if min(im.px) < IMAGE_MIN_PX or min(w, h) < IMAGE_MIN_PT:
                continue
            data, flat = im.picture()
            if flat:
                continue
            vb = _view_box(im.box, turn, pd.box)
            pictures.append((vb, 1000 + i))
            if data is None or self.image_bytes + len(data) > limits.IMAGE_BYTES:
                self.ctx.skipped["image"] += 1
                continue
            self.image_bytes += len(data)
            alt = ""
            if tags is not None and im.mcid in keep.tags:
                figure = tags.nearest(tags.page(pd.number - 1)[im.mcid][1], ("Figure",))
                alt = figures.pop(figure, "") if figure >= 0 else ""
            shown.append((vb[3], vb[0], 1000 + i, Image(data, alt=alt), vb[2]))
        for vb, seq in pictures:
            taken = _labels(vb, keep.lines)
            if taken:
                text = " / ".join(" ".join(keep.lines[i].text.split()) for i in taken)
                shown.append((vb[3], vb[0], seq + 0.5, Para([Text("Figure text: " + text)]), vb[2]))
                drop = set(taken)
                keep.lines = [ln for i, ln in enumerate(keep.lines) if i not in drop]
        keep.items.extend(shown)
        keep.alts = figures

    def _render(self, make):
        """Bytes of one render, or None past PDF_RENDERS or the image bytes cap, or when the
        render fails (the page then goes on `unrendered` like one with no render)."""
        if self.renders >= PDF_RENDERS:
            return None
        try:
            data = make()
        except ReadError as e:
            if e.kind == "timeout":
                raise
            return None
        except Exception:
            return None
        if not data or self.image_bytes + len(data) > limits.IMAGE_BYTES:
            return None
        self.renders += 1
        self.image_bytes += len(data)
        return data

    def _gray(self, make):
        """The Gray `make` gives, or None when it fails or gives none: the page is then today's."""
        try:
            return make()
        except ReadError as e:
            if e.kind == "timeout":
                raise
        except Exception:  # noqa: BLE001 - OCR never makes a page fail
            pass
        return None

    def _renders(self, pd, turn, keep, scan, unmapped, state):
        if scan is not None or unmapped:
            data = g = None
            if pd.render is not None:
                data = self._render(lambda: pd.render(None, _dpi(pd.box, RENDER_DPI)))
                if data and self.ocr is not None and not self.ocr_stopped:
                    g = self._gray(lambda: pd.render(None, limits.OCR_DPI, gray=True))
                box = pd.box
            elif not unmapped:
                data = self._render(lambda: scan.picture()[0])  # native: the page's own image
                if data and self.ocr is not None and not self.ocr_stopped:
                    g = self._gray(lambda: _decoded(data, self.ocr.deadline - limits.FIGURE_RESERVE))
                box = scan.box
            if not data:
                self.unrendered.append(pd.number)
                self.ctx.skipped["scan"] += 1
                return
            alt = f"Page {pd.number}, text without Unicode" if unmapped else f"Scanned page {pd.number}"
            if g is not None and max(g.w, g.h) < limits.OCR_MIN_EDGE:
                g = None
            if g is None:
                keep.items.append((math.inf, 0.0, -1, Image(data, alt=alt, ocr="page" if self.ocr is not None else "")))
                return
            dpi = 72.0 * max(g.w, g.h) / max(box[2] - box[0], box[3] - box[1])
            until = time.monotonic() + (self.started + self.seconds - PDF_PAGE_SECONDS - self.clock())
            ticket = self.ocr.submit(g, "page", dpi, until=until)
            got = self.ocr.peek(ticket)
            self.ocr_stopped = got is not None and got.status == "late"
            keep.pending = (ticket, data, alt, pd.render is not None)
            keep.links = state["links"]
            return
        crop, view = pd.box, keep.view
        marks = [(_view_box(box, turn, crop), pieces, rule, panel) for box, pieces, rule, panel in pd.marks]
        for box in _figure_boxes(marks, view, state.get("tables", ()), keep.lines):
            if self._figure(pd, turn, keep, box):
                break

    def _figure(self, pd, turn, keep, box) -> bool:
        """One of the page's vector figures (`box` in viewer space): its render placed at its top, between the lines of
        its column, and the lines whose centre lies in it moved out of the page's text into one `Figure text:` after it,
        rendered or not. A figure over FIGURE_WHOLE of the page renders the page whole and keeps the page's text: True
        then, the page's last figure."""
        crop, view = pd.box, keep.view
        grown = (max(view[0], box[0] - FIGURE_PAD), max(view[1], box[1] - FIGURE_PAD),
                 min(view[2], box[2] + FIGURE_PAD), min(view[3], box[3] + FIGURE_PAD))
        whole = _cover(grown, view) > limits.FIGURE_WHOLE or (pd.chars == 0 and not pd.images)
        target = None if whole else _page_box(grown, turn, crop)
        data = None
        if pd.render is not None:
            data = self._render(lambda: pd.render(target, _dpi(target or crop, CROP_DPI)))
        if data:
            own = self.ocr is not None and _holds_text(pd.fragments, target or crop)
            top = math.inf if whole else grown[3]
            keep.items.append((top, grown[0], -1, Image(data, ocr="page" if own else ""), grown[2]))
            self.figures.append(pd.number)
        else:
            self.unrendered.append(pd.number)
            self.ctx.skipped["figure"] += 1
        if whole:
            return True
        inside = [i for i, ln in enumerate(keep.lines)
                  if grown[0] <= (ln.box[0] + ln.box[2]) / 2 <= grown[2]
                  and grown[1] <= (ln.box[1] + ln.box[3]) / 2 <= grown[3]]
        if inside:
            text = " / ".join(" ".join(keep.lines[i].text.split()) for i in inside)
            keep.items.append((grown[3], grown[0], 0, Para([Text("Figure text: " + text)]), grown[2]))
            drop = set(inside)
            keep.lines = [ln for i, ln in enumerate(keep.lines) if i not in drop]
        return False

    # -- after the loop

    def _ocr(self, kept) -> dict:
        """Each page sent to OCR, collected: its text, and its image as the verdict says; a page OCR
        could not read keeps today's image. The counts for doc.meta["ocr"]."""
        counts = {"pages": 0, "doubtful": 0, "failed": 0, "stopped_at": None}
        for k in kept:
            if k.pending is None:
                continue
            ticket, png, alt, whole = k.pending
            k.pending = None
            r = self.ocr.wait(ticket)
            if r.status == "done":
                self.part = False
                placed = []
                with self._page_guard("page_part"):
                    self._read_page(k, r, ticket.dpi, png, whole)
                    placed.append(r.verdict.kind)
                if placed:
                    counts["pages"] += 1
                    counts["doubtful"] += placed[0] == "doubtful"
                    continue
                counts["failed"] += 1
            elif r.status == "late":
                if counts["stopped_at"] is None:
                    counts["stopped_at"] = k.number
            else:
                counts["failed"] += 1
            k.items.append((math.inf, 0.0, -1, Image(png, alt=alt, ocr="page")))
        return counts

    def _read_page(self, k, r, dpi, png, whole):
        """The OCR words of page `k` as its own text, laid out and searched for ruled tables as pdf
        text is, in the frame of the page bitmap OCR read; then its image as `r.verdict` says. Built
        aside and put on `k` at the end: a step that raises leaves `k` and the charge as they were.
        When OCR read a render of the `whole` page, the page's other images are in its text and are
        marked so; the scan image's own pixels hold none of them."""
        from .. import ocr_layout
        page, n = r.page, k.number
        w, h = page.w * 72.0 / dpi, page.h * 72.0 / dpi
        new = _Kept(n, (0.0, 0.0, w, h))
        new.items = [(*it[:3], replace(it[3], ocr="page"), *it[4:]) if whole and isinstance(it[3], Image) else it
                     for it in k.items if not isinstance(it[3], Table)]
        state = {"frags": ocr_layout.fragments(page, dpi), "links": k.links, "read": ocr_layout.read}
        self._layout(new, state)
        self._found(new, state, ocr_layout.segments(r.rules, page, dpi), [])
        new.items.append((math.inf, -math.inf, -2, Para([Text(ocr_layout.SCANNED)])))
        v, charge = r.verdict, 0
        if v.kind == "doubtful":
            new.items.append((-math.inf, 0.0, -1, Image(png, alt=f"Scanned page {n}", ocr="page")))
        else:
            charge = -len(png)
        if v.kind == "area":
            data = png
            if _cover(v.box, (0.0, 0.0, 1.0, 1.0)) <= limits.FIGURE_WHOLE:
                data = self._crop(png, _unturned(v.box, page.turn)) or png
            charge += len(data)
            new.items.append(((1 - v.box[1]) * h, v.box[0] * w, -1,
                              Image(data, alt=f"Picture on page {n}", ocr="page")))
        k.view, k.lines, k.items, k.ocr_read = new.view, new.lines, new.items, True
        self.image_bytes += charge

    def _crop(self, image, box):
        """A PNG of the fractional `box` of a page's own image: cut from the PNG itself, or, for any
        other format, from the gray the reader decodes (decision 6); None when neither reads."""
        crop = images.png_crop(image, box)
        if crop is None:
            g = _decoded(image, self.ocr.deadline - limits.FIGURE_RESERVE)
            if g is not None:
                crop = ocr_pixels.crop_png(g, box, limits.FIGURE_EDGE_TEXT)
        return crop

    def _after(self, kept):
        headers, footers, drops = pdf_layout.running([k.lines for k in kept], [k.view for k in kept])
        pdf_layout.marked_running([k.artifacts for k in kept], [k.view for k in kept], headers, footers)
        for k, drop in zip(kept, drops):
            if drop:
                k.lines = [ln for i, ln in enumerate(k.lines) if i not in drop]
        outline = defaultdict(list)
        try:
            for depth, title, page, top in self.native.outline():
                outline[page].append((depth, _norm(title), title, top))
        except ReadError as e:
            if e.kind == "timeout":
                raise
        except Exception:
            pass  # no outline: the size rule alone makes headings
        every = [ln for k in kept for ln in k.lines]
        body = pdf_layout.body_size(every)
        body = body, pdf_layout.heading_floor(every, body)
        done = []
        for k in kept:
            # a page whose headings or paragraphs fail is lost alone (`page`), as in the loop
            with self._page_guard("page"):
                k.blocks = self._page_blocks(k, outline.get(k.number - 1, ()), body)
                done.append(k)
        return headers, footers, done

    def _page_blocks(self, k, titles, body):
        """The page's blocks: an outline title that is the text of up to OUTLINE_LINES lines in a row (spaces
        aside) makes them a heading of the outline's level; one matching none is a heading of its own, where its
        destination's top is, else at the page's top."""
        levels, items = {}, list(k.items)
        if titles:
            keys = ["".join(ln.text.split()).casefold() for ln in k.lines]
            at = defaultdict(list)  # the text of up to OUTLINE_LINES lines, spaces aside -> (first, last), last first
            for i in range(len(keys) - 1, -1, -1):
                text = ""
                for j in range(i, min(i + OUTLINE_LINES, len(keys))):
                    text += keys[j]
                    at[text].append((i, j))
            for n, (depth, norm, title, top) in enumerate(titles):
                found = at.get(norm.replace(" ", ""), [])
                while found and any(i in levels for i in range(found[-1][0], found[-1][1] + 1)):
                    found.pop()
                if found:
                    first, last = found.pop()
                    levels.update(dict.fromkeys(range(first, last + 1), pdf_layout.outline_level(depth)))
                    continue
                y = math.inf
                if top is not None and not k.ocr_read:
                    y = _view_point(k.crop[0], top, k.turn, k.crop)[1] if k.turn in (0, 180) else math.inf
                heading = Heading(pdf_layout.outline_level(depth), [Text(_one_line(title))])
                items.append((y, -math.inf, -10_000 + n, heading))
        framed = _framed_titles(k.boxes, k.lines)
        for i, ln in enumerate(k.lines):
            if i not in levels:
                level = pdf_layout.heading_level(ln.text, ln.size, *body)
                if level is None and i in framed:
                    level = pdf_layout.FRAMED_LEVEL
                if level is not None:
                    levels[i] = level
        if k.tags is not None:
            order = {}
            for seq, block in k.tags.values():
                order[block] = min(seq, order.get(block, seq))
            return pdf_layout.tagged_place(k.lines, items, levels, self.model, self.native.tags, order,
                                           dict(k.alts)) + k.hidden
        return pdf_layout.place(k.lines, items, levels, self.model) + k.hidden


def parse_bytes(data, ctx, *, engine="native", pages=None, clock=time.monotonic, started=None, seconds=None) -> Doc:
    """The pdf in `data` as a Doc. `pages=(A, B)` reads pages A to B alone (1-based, numbered as
    in the file). The page loop has `seconds` (PDF_DEADLINE unless given) from `started`, which is
    `clock()` at entry unless given; pages left by the time put READ_LATE among the warnings.

    engine="pdfium" needs pypdfium2 (the pdf venv); without it the engine is not available
    (ValueError). It opens the native structure first: its `encrypted` and `drm` errors (and a
    timeout) propagate, any other failure is kept. Then pdfium opens the bytes, with the native
    document for off-layer pages (decision 3). When pdfium cannot open them (no password at
    fault), the native document is read instead, or the kept error is raised when native failed
    too. Doc.meta["engine"] says which engine read the pages."""
    if started is None:
        started = clock()
    if engine not in ENGINES:
        raise ValueError(f"pdf engine not available: {engine}")
    from ..pdfnative.document import NativeDoc
    if engine == "native":
        return _Reader(NativeDoc(data), ctx, clock, started, "native", seconds).run(pages)
    try:
        from . import pdf_pdfium
    except ImportError:
        raise ValueError(f"pdf engine not available: {engine}") from None
    native, kept = None, None
    try:
        native = NativeDoc(data)
    except ReadError as e:
        if e.kind in ("encrypted", "drm", "timeout"):
            raise
        kept = e
    except Exception as e:  # noqa: BLE001 - the native parser failed; pdfium may still read it
        kept = ReadError("damaged", f"native parser: {type(e).__name__}")
    try:
        doc = pdf_pdfium.PdfiumDoc(data, native)
    except pdf_pdfium.PdfiumOpenError:
        if native is None:
            raise kept from None
        return _Reader(native, ctx, clock, started, "native", seconds).run(pages)
    try:
        return _Reader(doc, ctx, clock, started, "pdfium", seconds).run(pages)
    finally:
        doc.close()


def parse(path, ctx, *, engine="native", pages=None, clock=time.monotonic, started=None, seconds=None) -> Doc:
    return parse_bytes(Path(path).read_bytes(), ctx, engine=engine, pages=pages, clock=clock,
                       started=started, seconds=seconds)

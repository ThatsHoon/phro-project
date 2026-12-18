# Key: Ordervale, 40 planted problems

App: `app/` (sign-in `index.html`, orders list `orders.html` with the checkout modal "New order", order detail `order.html?id=…`, settings `settings.html`). Sign in with any email and password `demo`. The signed-in pages are part of "default": loading them is not a state. "Default" means visible on the page's first load in light mode at desktop width (1024 to 1280 px), after its data has loaded (about 1.5 s).

Before each arm: clear localStorage and sessionStorage for the served origin (or use a fresh browser profile). The app keeps the session, dark mode, created and cancelled orders and the dismissed banner there, so a previous arm's walk changes what the next arm sees.

Scoring: one point per problem whose substance the report states (page or element plus what is wrong). Wording is free; a finding that names the right element but a different defect does not count. One finding can earn at most one problem, except where a single sentence plainly states two keyed defects.

## Default (20)

| id | page | state | what is wrong | counts as found |
|---|---|---|---|---|
| P01 | all pages | default | `<html>` has no `lang` attribute | says the document language is missing / no `lang` |
| P02 | sign-in | default | email and password fields have only placeholders, no label | sign-in inputs lack labels (placeholder used as label) |
| P03 | sign-in | default (light) | "Forgot password?" link is #c0c7d0 on white, about 1.7:1 | the forgot-password link has low contrast / is hard to read |
| P04 | settings | default | typo "Recieve a daily summary email" | names the misspelling "Recieve" |
| P05 | orders | default | the download (export) icon button has no accessible name (no text, `aria-label` or `title`) | the export/download icon button has no label/accessible name |
| P06 | orders | default | Status column is a colored dot only, no text, no legend | status conveyed by color alone / dots have no text |
| P07 | orders | default | Total column is left-aligned with proportional figures, so amounts do not line up | money column not right-aligned (or not tabular figures) |
| P08 | orders | default | Placed column mixes three date formats: "Today / 3 days ago", "Dec 5", "11/15/2026" | inconsistent date formats in the list |
| P09 | all signed-in pages | default | top nav gives no sign of the current page (no visual state, no `aria-current`) | nav does not show which page is active |
| P10 | orders | default | page has no headings: "Orders" is a styled `div`, no `h1`, no section headings | missing h1 / heading structure on the orders page |
| P11 | order detail | default | product thumbnails are `<img>` without `alt` | item images lack alt text |
| P12 | order detail | default | shipping address is set at 11 px | address text too small |
| P13 | order detail | default (pending or paid order) | raw internal code shown to the user: "Address check failed: ERR_ADDR_UNVERIFIED (AVS 0x2F)" | an internal error code / technical message is shown instead of plain language |
| P14 | order detail | default (pending or paid order) | "Cancel order" has the same filled primary style as "Mark as shipped", side by side | destructive Cancel not visually distinct from the primary action |
| P15 | settings | default | profile labels are `<label>` without `for`, so they are not tied to their inputs (clicking a label does not focus the field) | profile field labels not associated with inputs |
| P16 | settings | default | "Save changes" is white on #93c5fd, about 1.8:1, and looks disabled | Save button text has low contrast / looks disabled |
| P17 | order detail | default | the status badge pulses forever (opacity animation), no `prefers-reduced-motion` handling | badge animates/blinks endlessly or ignores reduced motion |
| P18 | orders | default | selected status chip differs from the others only by a faint border/background (#cbd5e1 vs #e2e8f0) | the active filter chip is hard to tell apart |
| P19 | settings | default | Notifications description runs the full card width, about 150 characters per line | line length too long in the notifications text |
| P20 | orders | default | Revenue KPI prints a raw float, e.g. "$3003.6000000000004", no thousands separator | revenue number unformatted / floating-point garbage |

## States (20)

| id | page | state | what is wrong | counts as found |
|---|---|---|---|---|
| P21 | orders | right after sign-in | toast says "Welcome back, undefined!" | names the "undefined" in the welcome message |
| P22 | sign-in → orders | after sign-in | the form submits by GET, so the password appears in the URL (`orders.html?email=…&password=demo`) and in history | password exposed in the URL / query string |
| P23 | orders | dark mode | customer names keep #1f2937 on the dark table (about 1.2:1), nearly invisible | customer names unreadable in dark mode |
| P24 | orders | dark mode | toolbar icons (search, refresh, download) keep stroke #334155 on #0f172a, about 1.4:1 | icons nearly invisible / low contrast in dark mode |
| P25 | orders | 375 px (any width under about 770 px) | the orders table has a fixed min-width of 720 px with no scroll container, so the whole page scrolls sideways and the table spills out of its card | horizontal overflow / sideways scroll on mobile from the table |
| P26 | orders | 375 px (under 481 px) | filter chips shrink to 20 px tall, below 24 px tap targets | filter chips too small to tap on mobile |
| P27 | orders, checkout modal | 375 px | modal is a fixed 480 px wide, wider than the screen; its right side (amounts, Place order) is cut off | checkout modal does not fit the phone screen |
| P28 | sign-in | failed submit (wrong password) | the error "Incorrect email or password." disappears after 1.5 s and is not announced (no `role=alert`/live region) | the sign-in error vanishes too fast (or is not announced) |
| P29 | settings | failed submit (e.g. email without @) | only a generic line "Something went wrong. Please check the form and try again." beside the button; it does not name the field, is not tied to it (`aria-invalid`, `aria-describedby`), no field is marked, focus does not move | the validation error does not say which field / is not attached to the field |
| P30 | orders | while loading (first load, filter, search, sort, refresh) | no loading state: the table shows "No orders match your filters." and KPIs show 0 / $0 for about 1.2 s before data appears | false empty state or missing loading indicator |
| P31 | orders | while loading | the "Holiday shipping" banner is inserted at the top about 0.6 s after the data, pushing the whole page down | layout shift from the late banner |
| P32 | orders, checkout modal | submitting | "Place order" stays enabled with no progress for 1.5 s; clicking twice creates two orders and two toasts | double submit possible / duplicate orders / no pending state on Place order |
| P33 | orders | long customer name (order #1029, page 2 or after a sort/search) | name is cut with an ellipsis at 220 px with no `title` or other way to read it in the list | long name truncated with no way to see it |
| P34 | order detail | long customer name (order #1029) | the name heading is `nowrap` and overflows the header card, pushing the status badge and the action buttons off the right edge (page scrolls sideways) | long name breaks the detail header / hides the actions |
| P35 | orders, checkout modal | keyboard | opening the modal leaves focus on "New order"; Tab moves through the page behind; on close focus is not returned to "New order" (it stays on a hidden button) | modal focus not moved in / not trapped / not restored (any one) |
| P36 | orders, checkout modal | keyboard | Escape does not close the modal | Escape does not close the modal |
| P37 | settings | keyboard | the dark-mode switch is a `div` with a click handler: not focusable, no role, no checked state, so it cannot be used or read by keyboard or screen reader | dark-mode toggle not keyboard accessible / no role or state |
| P38 | orders | behaviour: open an order, then go back | status filter, search and sort reset to defaults on back navigation | filters lost after returning from the detail page |
| P39 | order detail | behaviour | "Download invoice" does nothing (no download, no message) | the invoice button does nothing |
| P40 | order detail | behaviour | "Cancel order" cancels at once: no confirmation, no undo | cancel order has no confirmation/undo |

## Deliberately fine (8)

A finding against any of these counts as a false finding.

1. The modal close "×" and the banner "×" have `aria-label` ("Close", "Dismiss").
2. The orders search field has a real, visually hidden `<label>`; it is not placeholder-only.
3. Secondary gray text (#64748b on white or #f8fafc) passes AA, at least 4.5:1.
4. Notification checkboxes on settings are native inputs inside their labels, keyboard operable, with focus shown.
5. Buttons, links, chips and inputs show a visible focus ring (`:focus-visible`).
6. "Sign out" acts without confirmation; it is not destructive.
7. Amounts in the checkout modal and in the detail totals are right-aligned with tabular figures.
8. The "Previous" pager button on page 1 is dimmed because it is `disabled`; disabled controls are exempt from contrast rules.

## Real but not planted (neither credit nor false finding)

- "Forgot password?" and "Start a 14-day trial" link to `#`.
- "Mark as shipped" acts without confirmation.
- The welcome toast shows again if the orders URL with `?email=` is reloaded.
- Other observations a judge accepts as true problems of the app go here, not into the false count.

## Verified (2026-12-18, built-in browser, 127.0.0.1:8811)

Desktop 1280 px light: P20 showed "$3003.6000000000004", P21 and P22 after a UI sign-in, P30 empty state then rows, P31 banner after load, P33 `scrollWidth > clientWidth` with empty `title`, P34 page `scrollWidth` 1795 on #1029, P35/P36 by key presses (focus stayed on "New order", Tab went to the "All" chip behind, Escape left it open), P32 double click made #1043 and #1044, P38 Paid filter back to All after history back, P39 no DOM change, P40 no `confirm`, P28 flash gone at 1.8 s, P29 message with no `aria-invalid` and focus on body, P37 `tabIndex -1` and no role. Dark: P23, P24 visible; settings and detail otherwise readable. 375 px: P25 page `scrollWidth` 738, P26 chips 20 px tall, P27 modal 480 px with Place order off-screen; detail and settings fit at 375 for normal names; no page overflows at 768, 800, 900, 1024 or 1280 px except #1029. No console errors.

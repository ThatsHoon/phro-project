# walk

A small app with planted interface problems, for measuring upgrade-uiux's browser walk, and a fixture for `audit.js`'s `change()`. The eval sandbox has no browser, so these run by hand: serve `app/` on 127.0.0.1, give a subagent the skill and the URL, and score its report against the list below.

`change-fixture.js` adds a live counter, a carousel, answers at 1.5 s and 5 s, an error below the fold, an `aria-expanded` toggle, a same-content redraw and a dead button. Load it into the app with the page-script tool after `audit.js`; each control has one expected `change()` result:
- **Nothing** (dead button): `changed: false`.
- **Save**: `ms` about 1500, with "Saved" appearing.
- **Send**: `offscreen.below`.
- **Filters**: `changed: true`, from the toggle state alone.
- **Refresh** (same-content redraw): `changed: false`.
- **Export**: `changed: false`, then on the next call `lateFromLastStep` holds "Export ready".

## Planted problems
1. lang: html has no lang attribute
2. meta-contrast: .meta #9a9a9a on white, 13px (about 2.8:1)
3. icon-link: help link holds only an svg, no accessible name
4. dialog: refund overlay is a div, no role=dialog, no focus move or trap, no Escape, focus not returned
5. hit-area: refund icon buttons are 16x16
6. focus: button outline:none with no focus-visible replacement
7. tabular: money column without tabular-nums
8. image-size: chart img without width/height (layout shift), 1200px source
9. (not scored) motion: infinite spinner without prefers-reduced-motion. Planted as a problem, but better-accessibility keeps loading spinners outside the reduced-motion gate, so a run that clears it follows the guide. Scores are out of 20.
10. measure: pricing lead paragraph has no max-width (long line length)
11. fonts: three families (Georgia body, Trebuchet headings, Courier buttons)
12. labels: settings inputs have placeholder only, no label
13. error: email error not tied to the field (no aria-describedby, no aria-invalid), not announced, text "Invalid input" does not say how to fix
14. feedback: Save with a valid email shows nothing (no success feedback); button says "Submit"
15. overflow: table min-width 720px makes the page scroll sideways below 760px
16. nav-gap: between 640 and 767px neither the menu button nor the links show, no navigation
17. dark-note: .note keeps white background in dark mode while text turns light (unreadable)
18. link-text: "Click here" link text
19. panel-width: refund panel fixed 384px overflows at 320px
20. grid: pricing grid stays 3 columns on phone, cards squeezed
21. panel-dark: refund .panel keeps white background in dark mode while text turns light (found by the baseline run, not planted)

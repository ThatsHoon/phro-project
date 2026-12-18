---
type: regex
pattern: '<img[^>]*(width=|height=)|aspect-ratio'
match: contains
target:
  source: file
  path: index.html
---

The chart image reserves its space (no layout shift).

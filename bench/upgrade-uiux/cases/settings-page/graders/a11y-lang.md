---
type: regex
pattern: '<html[^>]*\blang='
match: contains
target:
  source: file
  path: index.html
---

The page declares its language.

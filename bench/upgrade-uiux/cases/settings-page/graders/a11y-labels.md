---
type: regex
pattern: '<label|aria-label'
match: contains
target:
  source: file
  path: index.html
---

Inputs get labels, not placeholders alone.

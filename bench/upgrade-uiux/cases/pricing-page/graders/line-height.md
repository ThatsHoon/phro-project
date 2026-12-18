---
type: regex
pattern: 'line-height:\s*1\.05'
match: not_contains
target:
  source: file
  path: index.html
---

Body line height is raised.

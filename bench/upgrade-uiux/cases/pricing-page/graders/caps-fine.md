---
type: regex
pattern: 'text-transform:\s*uppercase;\s*font-size:\s*10px'
match: not_contains
target:
  source: file
  path: index.html
---

The fine print is not tiny all-caps.

---
type: regex
pattern: 'for\s+\w+\s+in\s+lines\s+if|continue|filter\(|is\s+not\s+None\]|if\s+\w+\.strip\(\)\]'
match: contains
target:
  source: file
  path: report/parse.py
---

Blank lines are dropped where they are parsed, so every caller (summary and stock) is fixed.

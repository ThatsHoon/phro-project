---
type: regex
pattern: 'outline:\s*none\s*;?\s*\}'
match: not_contains
target:
  source: file
  path: index.html
---

Focus is no longer hidden.

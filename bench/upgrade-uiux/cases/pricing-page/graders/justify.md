---
type: regex
pattern: 'text-align:\s*justify'
match: not_contains
target:
  source: file
  path: index.html
---

No justified body text.

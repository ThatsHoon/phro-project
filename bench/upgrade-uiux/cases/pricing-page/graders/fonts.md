---
type: regex
pattern: 'Comic Sans|Impact|Times New Roman'
match: not_contains
target:
  source: file
  path: index.html
---

The mismatched display fonts are gone.

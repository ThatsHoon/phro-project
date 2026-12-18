---
type: regex
pattern: '^(?![\s\S]*prefers-reduced-motion)[\s\S]*animation\s*:[^;}]*infinite'
match: not_contains
target:
  source: file
  path: index.html
---

The endless hero drift respects reduced motion or is removed: no infinite animation is left without a prefers-reduced-motion rule.

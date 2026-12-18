---
type: regex
pattern: '(?:color|--[\w-]+)\s*:\s*[^;{}]*#8[aA]8[aA]8[aA]'
match: not_contains
target:
  source: file
  path: index.html
---

The 3.4:1 grey on white for the meta line is darkened to pass 4.5:1.

The pattern looks at a declaration (or the link's own text), not at comments: a comment naming the old value is not a failure. Changed 2026-12-18 for every arm alike, after a correct fix that left `(was #8a8a8a)` in a comment was failed.

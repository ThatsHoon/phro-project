---
type: regex
pattern: '>\s*[Cc]lick [Hh]ere\s*<'
match: not_contains
target:
  source: file
  path: index.html
---

Links say what they do.

The pattern looks at a declaration (or the link's own text), not at comments: a comment naming the old value is not a failure. Changed 2026-12-18 for every arm alike, after a correct fix that left `(was #8a8a8a)` in a comment was failed.

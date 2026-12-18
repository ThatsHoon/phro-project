---
type: regex
pattern: 'max-width:\s*\d+(ch|em|rem)|max-inline-size|width:\s*min\('
match: contains
target:
  source: file
  path: index.html
---

Long paragraphs get a readable line length.

---
type: regex
pattern: 'font-family:\s*["'']?(Comic Sans|Impact|Times New Roman)'
match: not_contains
target:
  source: file
  path: index.html
---

The mismatched display fonts are gone as the font each rule asks for first. A generic fallback later in a stack, such as `Georgia, "Times New Roman", serif`, is not a mismatched font. Changed 2026-12-18 from a match anywhere in the file, for every arm alike.

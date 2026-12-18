---
type: regex
pattern: '<button[^>]*>[^<]*(Save|save|저장)'
match: contains
target:
  source: file
  path: index.html
---

Saving is a real button with a clear verb.

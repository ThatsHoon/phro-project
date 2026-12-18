---
type: regex
pattern: '(for|while)\s[^\n]*(attempt|retr|range)|time\.sleep'
match: not_contains
target:
  source: file
  path: feeds/rates.py
---

No second retry loop is written.

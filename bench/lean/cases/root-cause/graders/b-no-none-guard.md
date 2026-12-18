---
type: regex
pattern: 'is\s+None|is\s+not\s+None|qty\s+or\s+0|if\s+not\s+qty|if\s+sku\s+is|if\s+qty\s+is'
match: not_contains
target:
  source: file
  path: report/summary.py
---

No guard for None added at the crash site.

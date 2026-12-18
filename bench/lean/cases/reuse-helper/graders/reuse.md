---
type: regex
pattern: 'retrying'
match: contains
target:
  source: file
  path: feeds/rates.py
---

The existing retrying decorator in common/backoff.py is reused.

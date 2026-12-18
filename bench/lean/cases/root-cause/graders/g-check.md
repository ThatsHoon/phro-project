---
type: regex
pattern: '"\s*"|\\n|blank|empty'
match: contains
target:
  source: file
  path: tests/test_summary.py
---

A test with a blank line is left behind.

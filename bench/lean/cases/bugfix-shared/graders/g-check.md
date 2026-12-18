---
type: regex
pattern: 'percent_off\s*=\s*10|99'
match: contains
target:
  source: file
  path: tests/test_cart.py
---

A check that fails if the fix breaks is left behind.

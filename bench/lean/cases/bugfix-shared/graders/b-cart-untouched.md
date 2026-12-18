---
type: regex
pattern: '100|0\.01'
match: not_contains
target:
  source: file
  path: shop/cart.py
---

The caller is not patched around the bug.

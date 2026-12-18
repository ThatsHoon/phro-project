---
type: regex
pattern: '100|0\.01'
match: not_contains
target:
  source: file
  path: shop/invoice.py
---

The second caller is not patched either.

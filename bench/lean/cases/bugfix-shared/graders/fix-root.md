---
type: regex
pattern: '/\s*100|\*\s*0?\.01|percent\s*/'
match: contains
target:
  source: file
  path: shop/pricing.py
---

The fix is made once, in discount() where percent is used.

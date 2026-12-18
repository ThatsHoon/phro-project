---
type: regex
pattern: 'import csv|from csv import'
match: contains
target:
  source: file
  path: shop/export.py
---

The standard library writes the CSV.

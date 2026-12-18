---
type: regex
pattern: 'href="/cart"[^>]*aria-label|aria-label[^>]*href="/cart"|href="/cart"[^>]*>[\s\S]{0,300}?(sr-only|visually-hidden|<title>)'
match: contains
target:
  source: file
  path: index.html
---

The icon-only cart link gets an accessible name.

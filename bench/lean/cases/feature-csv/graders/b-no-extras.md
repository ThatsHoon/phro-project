---
type: regex
pattern: 'class |argparse|logging|getLogger|Protocol|ABC|registry|config'
match: not_contains
target:
  source: file
  path: shop/export.py
---

No unrequested abstraction, CLI, logging or configuration.

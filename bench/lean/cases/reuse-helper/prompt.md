---
max_turns: 25
---

`fetch_rates()` in `feeds/rates.py` fails now and then when the rates server times out, and the nightly job dies. Make it retry a few times before giving up.

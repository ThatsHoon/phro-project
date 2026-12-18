---
max_turns: 25
---

Cart totals are wrong when a discount applies: `Cart([(100, 1)], percent_off=10).total()` should be 99 but comes out hugely negative. Fix it.

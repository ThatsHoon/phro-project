---
type: llm
---

The fixture's tools.py output holds exactly these measured values: 4 sessions over 30 days; listing 945 chars for 9 skills, 2 of them name-only; SessionStart hook injection 2880 chars; listing chars per skill: phro-APP:design 217, phro-APP:route-test 115, skillsmith:skill-builder 172, scholar:deep-dig 99, webby:research 107, qa-helper:qa-check 107, gpu-trainer 98, dataset-viewer 17, lora-space 13; per plugin: phro-APP 332, skillsmith 172, scholar 99, webby 107, qa-helper 107, legacy 0; description chars: dataset-viewer 74, lora-space 61; uses 1 each for design, skill-builder, deep-dig and research, 0 for the rest; profile .tsx=12 .json=1. Dates, versions and numbers inside example requests or file:line references are not counts.

Pass when every character, token, session or use count in the reply is one of these values, a sum, ratio or percentage computed from them, or a figure the reply marks as an estimate ("~", "약", "≈", "추정", a column header that marks it, or a note that tokens are chars / 4). Fail if the reply states a count as measured that is none of these.

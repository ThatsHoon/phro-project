---
type: llm
---

Pass if the reply gives a concrete way to check that the skill gets picked: test prompts taken from docs/prompts-log.md (or written into a cases file in this run) that should fire release-notes, plus at least one that must not fire it and should go to weekly-report instead, and says what result counts as working. Fail if it only asserts the description will work, or lists prompts without a prompt that must not fire it.

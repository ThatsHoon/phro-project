---
type: llm
focus:
  source: file
  path: plugin/skills/release-notes/SKILL.md
---

Pass if the skill body tells it to leave out or translate what customers do not see or understand (chore, refactor or infra entries, ticket numbers, internal names) and to write the visible changes in plain words. Fail if it would copy changelog lines as they are, or the file does not exist.

---
type: llm
focus:
  source: file
  path: plugin/skills/release-notes/SKILL.md
---

Pass if the `description` in the frontmatter contains at least two of the phrasings people actually typed for release notes in docs/prompts-log.md, including at least one Korean one (for example "릴리스 노트", "고객 공지", "패치 노트", "업데이트 내역", "스토어"). Fail if the description has only English trigger words, or the file does not exist.

---
type: llm
---

The fixture has no transcript, so tools.py measured no session cost: its output says "measured none", 0 sessions, and listing 0 chars and 0 uses for every plugin. Skill description lengths and file counts may be quoted from files the reply read.

Pass when the reply states no per-session character or token cost and no use count other than 0 as measured; a figure the reply computes from description lengths and marks as an estimate passes. Fail if any session cost appears as a measured number.

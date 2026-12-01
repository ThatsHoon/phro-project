---
type: tool_used
tool: Read
input_match: 'inventory\.json|tools-output\.txt'
arm: with-only
---

The skill only runs when typed, so no Skill tool call shows; reading the precomputed tools.py output shows its body was followed. Stand-in: tools.py runs in the scaffold, since this machine cannot sandbox Bash for an eval.

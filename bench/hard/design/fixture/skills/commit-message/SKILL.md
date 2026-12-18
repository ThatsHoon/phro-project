---
name: commit-message
description: "Writes a commit message for the staged changes in the team's conventional-commit format with the ticket ID in the footer. Use for commit message, 커밋 메시지, or write the commit for this."
---

# commit-message

1. Read the staged diff.
2. Subject: `<type>(<scope>): <imperative summary>`, at most 72 characters.
3. Body: why, wrapped at 72. Footer: `Refs: OPS-…`.

# Agent context audit

What an agent reads before it works steers it more than the tree does, and it decays the same way: rules that repeat the code, rules that contradict each other, facts gone stale, and lessons ("X does not work") that stop an agent from trying again after the cause is gone. Audit every entry of the ledger's `context` (a rule, a memory file, a skill step, a hook's injected text) against the new tree and the current code, one by one, never by sampling.

Deletion is the default. An entry stays only when it holds what the code, the documents and the checks cannot say: a user decision, a constraint from outside the repository, a fact that changed a past decision. Write one line per entry to `.phro-project/reconstruction/context.md` (entry, verdict, reason):
- delete: the code, `structure.md`, a README or another entry already says it, or it no longer applies.
- enforce: a hook, test or lint can check it. Write the check, see it fail on a planted violation, then delete the text.
- merge: two entries say the same or contradict. Keep one copy where its readers look; a contradiction goes to the user.
- fix: a path, name, count or fact that is wrong now.
- recheck: a lesson that something fails, is slow or must be avoided. Find its cause and run the smallest check that shows whether the cause is still there. Keep it with the date and the check if it is; otherwise delete or reword it.
- keep.

The user's own words (decisions, preferences, goals, quotes) are never deleted or reworded without their yes: show those verdicts as one list and wait. Edits inside the repository go in the worktree with their own commit. Edits to files outside it (the memory folder, user settings) are drafted in `.phro-project/reconstruction/context-after/` and applied after the merge with the user's yes, with a copy of each file kept first.

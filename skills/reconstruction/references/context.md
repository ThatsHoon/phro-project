# Agent context audit

What an agent reads before it works steers it more than the tree does, and it decays the same way: rules that repeat the code, rules that contradict each other, facts gone stale, and conclusions ("X does not work", "never touch Y") that stop an agent from trying again after the cause is gone. Left in place they also shape the target of this very run, so they are judged before it is designed.

`L` = `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/limits.py`, `O` = `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/outside.py`.

## What to read

1. Every entry of the ledger's `context` (a rule, a memory file, a skill step, a hook's injected text, a tool or agent description), one by one, never by sampling. `O draft <root>` copies the ones outside the project to `.phro-project/reconstruction/context-after/`; every edit to them is made there.
2. Every other document of the project, through `L scan <worktree>`: it lists each line that closes a path, bans something, asks for approval, caps an amount or names an old model, in `limits.tsv`. Read each `context` and `linked` line in its place. For `other`, read enough of each file to tell a record or data, such as a transcript, a log or a source someone else wrote, from a rule or conclusion an agent could find and obey. The first kind is judged by file or folder; in the second, each line.

## Who said it comes first

The verdict turns on whose rule it is, so look for the origin before judging: a quote beside it, the git log, the queue, the project's transcripts and memory.
- **The user's**: a quote or a record shows they said it. Never deleted or reworded without their yes. When it stands in the way of a better target, show them what it costs and what would replace it, and let them choose.
- **A session's or a document's own conclusion**: an attempt, whatever its wording. It binds nobody.
- **Not known**: keep it and ask, with what was searched. Never invent a quote, and never delete it as unproven.

## Verdicts

Write one line per limit to `.phro-project/reconstruction/verdicts.tsv`: the id from `limits.tsv`, or for `other` a file's path or a folder's ending in `/`, a tab, the verdict, a tab, the reason. An entry that is no limit gets its line in `context.md` beside it (entry, verdict, reason).
- `delete`: a session's text that the code, `structure.md`, a README or another entry already says, or whose cause is gone.
- `enforce`: a hook, test or lint can check it. Write the check, see it fail on a planted violation, then delete the text.
- `merge`: two entries say the same or contradict. Keep one copy where its readers look; a contradiction with the user's words goes to the user.
- `fix`: a path, name, count or fact that is wrong now.
- `convert`: a closed path that no user closed. It becomes an attempt in `docs/core/goals.md`, or in the document that owns it: what was tried, with which model or tool and when, and the fact that would change the result (`tried:` and `reopen:`). A rule a session wrote ends with `(session: <why>; drop when: <fact>)`.
- `ask`: the user has to say. It stays as it is until they do, and then gets another verdict.
- `keep`: with whose rule it is, or why the line is no limit.

A conclusion that something fails, is slow or must be avoided is tested before it is judged: find its cause and run the smallest check that shows whether the cause is still there. A number that caps the work (at most N files, N tries, N minutes) needs a reason that still holds; without one it is a session's guess.

Deletion is the default only for text a session wrote. What stays holds what the code, the documents and the checks cannot say: a user decision, a constraint from outside the repository, a fact that changed a past decision.

`L check <worktree>` at 0 closes the audit. Show the user the `ask` lines and every verdict that touches their words as one list, and wait. Edits inside the repository go in the worktree with their own commit.

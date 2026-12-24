---
name: compass
description: Builds and refreshes a project's core documents in docs/core, the fixed point every session and fork starts from. Runs only when you type it.
disable-model-invocation: true
---

# compass

Output: short documents in `docs/core`, then at most 5 lines to the user. Long work buries the original goal under local detail. These documents hold what must survive that, so they stay short.

First run `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/clone.py ensure <project root>` and do what it prints: a project works from its own copy of this plugin, never from the original.

Script: `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/compass.py <command> <project root>`.

A plugin hook prints `docs/core/README.md` at every session start and after every compaction, in every session and fork of the project. A session opened in a subfolder or a git worktree gets the main checkout's documents with their path, and edits them there. It is silent in a project without that file and `core.json`. After a compaction, manual or automatic, it also asks that session whether the user added, changed or dropped a goal in what its summary covers, and has it update these documents, so they keep up with no one asking.

These documents belong to one project. Use only the project at the given root: its files, its own memory folder and its own sessions. If this session has been working in another folder, stop and ask the user to open a session in the target project, so this conversation's context stays out of the documents. A scheduled run starts clean, so it goes ahead.

## The documents

| File | Holds |
|---|---|
| `README.md` | The index sessions receive, at most 40 lines and 2,500 characters: final goal in a line or two, one line per area saying when to read its document, work rules, folder rules |
| `goals.md` | First section: the final goal in the user's own words, as `>` quotes. Then mid-term and short-term goals, then what was ruled out, each item with its goal id |
| `architecture.md` | The whole system: its parts, how data moves between them, where each runs, then the design principles every part follows. A principle only one area follows goes in that area's document |
| `features/<area>.md` | One per largest functional area: purpose, inputs and outputs, entry points, what is adopted now, the open problem |
| `<name>.md` | A document the user asked for. Its `brief` in `core.json` records what they want it to hold |
| `structure.md`, `structure.json`, `units.json` | Folder rules and the unit ledger, written by the `reconstruction` skill |
| `core.json` | The list of documents and the sources each depends on |

## Goal ids

Every item of `goals.md` after the first section starts with an id:

```markdown
- [G12] Certification test: the procedure is written, the device is still open

## Ruled out

- [G7 x] Coupon codes: the price list covers discounts
  > "drop the coupons"
- [G9 x] Thermal camera: people beyond 10 m were not separated
  - tried: one 80x60 module, 40 night clips, Sonnet 4.6, 2026-03
  - reopen: a module of higher resolution is at hand
- [G5 done] Night recall 90%
  - proof: `reports/night-recall.md`
```

- The part before the first colon is the title. At session start the hook sends only ids and titles, so a title tells its goal apart from the others in a few words: what will be true, not the name of an area.
- `[G12]` is live. An id is never used twice, and `lint` names the next free one.
- Sessions add and reword goals as the work shows it. A figure in a live goal changes only on the user's word, quoted under it on an indented `>` line, since an agent that misses a target can otherwise lower it.
- A reached goal becomes `[G5 done]` with a `proof:` line, and leaves the file at a refresh after the next stamp. A goal deleted while live is reported, not taken as done.
- `[G7 x]` with the user's words is the user's decision, and only they open it again. When the facts behind it have changed, a session tells them.
- `[G9 x]` without them is an attempt that failed. It forbids nothing. It needs `tried:` (what, with which model or tool, the month) and `reopen:` (a fact that would change the result, never "when the user reopens it"), because a later model or a new method may well succeed, and a bare "does not work" stops it from trying. In a test, 6 of 6 sessions passed over the best next step when the old attempt was listed without its conditions, and 6 of 6 took it when they were there.
- An `x` item nobody can trace to the user or to an attempt keeps its place with an indented `unconfirmed:` line saying what is not known, until the user answers. Never delete it, and never write a quote you did not find.
- Never write that something is impossible. Write what was tried. This holds in every core document: a path a feature document calls closed is an `x` item here, and that document names its id.
- A running session gets each change with its next prompt, once. Tickets, trail rows and paused work name the goal they serve, or `none`.
- The index lists neither the current goals nor what was ruled out: the hook reads both from `goals.md`, with their conditions, so there is one copy.

## Writing rules

- State what is true now. Replace old text, never append to it.
- No change history, dates, version chains or experiment logs, except the month in a `tried:` line and beside a measured limit, with the model or tool it was measured on. Those stay in ledgers, MLflow and git. A line that does not orient a new developer or change a decision is cut.
- At most 80 lines per document. Details stay in the documents these point to.
- Use the user's language. Write a path only if it exists here; a path on another machine starts with `~/` or names the host.
- No AI marks or AI writing tells. `lint` checks for them.
- Write what cannot be found by looking: the reason behind a choice, an unwritten convention, a trap. Leave what one file or one command shows to that file or command, where it cannot go stale.
- A fact has one owner. If a registry, ledger, spec or status file already holds it, link that, and never rewrite a document generated from a registry.
- A decision earns a line only when it is hard to reverse, surprising without its reason, and the result of a real trade-off.
- What was ruled out and what was tried get their own section of `goals.md`, in the user's language, in the form of "Goal ids": what, why, what replaces it. Start the section with its first item. Name a removed path without backticks, since `lint` reads those as live paths.
- An index line for an area says when to read the document, one clause per distinct case: `When changing payment retries or refunds: features/billing.md`.
- The index holds no number or setting the code holds. In a test, sessions repeated such a value from the index without opening the code.
- Work rules in the index are the user's standing instructions, and later sessions act on them. A refresh keeps them, and only the user drops one. A rule a skill or a session added is not theirs and says so at its end, `(session: <why>; drop when: <fact>)`, in the user's language `(세션: <까닭>; 없앨 조건: <사실>)`: any session that sees the fact, or finds the rule in the way of a better result, changes or drops it and tells the user. A rule with no mark counts as the user's. A rule that something enforces names it in parentheses, such as `(hook: guard.py)` or `(test: test_paths.py)`, so a rule nothing enforces stands out when it is broken again. When the enforcer makes the mistake impossible, the rule goes; ask the user first, since it is theirs.
- A claim nobody has confirmed carries `확인 필요`, or the same words in the user's language, until the code or the user settles it.
- These documents keep no glossary. If the project needs one, call the Skill tool with `mattpocock-skills:domain-modeling` when that skill is listed, and name its file in the index.
- Never read session transcripts, which can hold private data. Sources are memory, documents, code and, right after a compaction, the summary the session already holds. Keep out of the documents anything in that summary a project forbids copying.

## Init, when `docs/core` does not exist

1. Inventory before writing: the memory index and its goal entries, READMEs, `CLAUDE.md`, existing indexes, registries, ledgers, decision records, the top folders (`restructure.py map` for a large project), and the titles of this project's sessions if a session list tool exists. Such a list can span every project, so keep only rows whose folder is this root. Note what already owns each kind of fact.
2. Propose the areas (at most 8) and the document list in one message, and wait for a yes. Take the final goal only from the user's words. If none exist, ask for it. Never infer one.
3. Write the documents and `core.json`. Keep `sources` narrow, such as `src/*.py` and `~memory`, and put data folders in `skip`. Work outside `sources` still shows in `status`, by folder.
4. Run `lint`, fix what it flags, then `stamp`.
5. Offer a daily refresh. A scheduled task is standing configuration, so ask first. Create one task per project, named after it, with the scheduled task tool and a self-contained prompt: `Read <copy>/skills/compass/SKILL.md and follow its Refresh section for <absolute project root>, reading ${CLAUDE_PLUGIN_ROOT} as <copy>. End with at most 5 lines.` `<copy>` is the folder `ensure` printed. The prompt reads the file because this skill runs only when typed.

## Refresh, the default

1. Run `status`. If `STALE 0` and `ELSEWHERE 0`, say so in one line and stop. It records when it looked, and `stamp` uses that time, so a file saved during the refresh stays stale for the next one.
2. For each stale document, read the changed files it lists, and the memory entries when `~memory` changed. A path prints once, under the first document that depends on it: "listed above" means those paths apply here too, and "not listed" means read the folder or narrow the source. Change only what is no longer true, and add what memory or the documents show the user ruled out, with their words, or what was tried, with its conditions. A conclusion an earlier session reached is an attempt, whatever its wording. An index that still lists goals or what was ruled out loses those sections once `goals.md` holds every item of them. Name each `unconfirmed:` item to the user in the report. A stale document that is still right stays as it is, except that a document written before one of the rules above is brought up to it now.
3. Read the `document` lines: writing that changed outside every source, newest first. Open at most 10 whose names suggest a goal, a principle, a design decision or a new functional area, and move what must survive into the core documents. A lasting area no document covers gets `features/<area>.md`, a `core.json` entry with narrow `sources` and an index line, without asking, up to 8 areas in all, so merge before going past that. Say so in the report.
4. Never edit the first section of `goals.md` on your own. A result, a document or a fork's work cannot move a final goal: report the conflict instead. Only after the user says so, edit it and use `stamp --accept-goal`.
5. Run `lint` and do what each finding's last column says, editing nothing else.
6. If `<root>/queue` exists, run `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/queue.py board <root>` and name each `ENDED-GOAL` line in the report: open work for a goal that was dropped or is done, which the user closes or moves. Then read the rows of `queue/trail.tsv` since the last refresh whose last cell is `none`: work that recurs there may be a goal nobody wrote down. An `IDLE-GOAL` line is a live goal with no logged work and no ticket touched for 14 days, or none ever: a signal for step 8, not a verdict, since only logged work counts. Name it to the user, and add it to `goals.md` when the row or a document shows the user asked for it.
7. Drop each `(session: ...)` rule whose condition now holds, and name it in the report. For each work rule in the index with no enforcer in parentheses, look for the mistake it guards in what changed: new entries in the project's problem log, reverts in git, feedback memories. When it happened again, `<root>/queue` exists and no open ticket in `queue/board.json` already proposes it, open a ticket proposing the enforcement by the creator skill's `references/place.md` step 5, with `--default "keep the rule as written"`, and name it in the report.
8. Write the drift in one line, at most 200 characters in the user's language: areas with recent changes that serve no listed goal, and goals with no recent work (the `IDLE-GOAL` lines of step 6 that `git log` and the changed files do not contradict). The `elsewhere` lines show where work happened outside every document's sources, by folder and count. Judge from those, and open a file only when a folder name does not say what it holds. A folder of generated or vendor files goes in `skip`, and a folder a document should follow goes in its `sources`. Run `stamp --drift "<line>"`, or `--drift ""` when there is none, also when nothing was stale. Every session receives this line.
9. Report the documents changed and added, the tickets opened, and the drift.

## Add a document

Add an entry with `file`, `brief` and `sources` to `core.json`, write the document, name it in `README.md`, then `lint` and `stamp <file>`.

## Whether sessions read them

`usage <root>` counts reads of each document in this project's own transcripts, leaving out sessions that ran `stamp`. It prints counts, never text. The index arrives through the hook, so a low count on `README.md` means nothing.

## In a fork

Forks read the same files, and a fork's compaction updates them the way any session's does. A fork does not run a refresh on its own. When the user settles a direction in a fork, that fork updates the matching document in the same step.

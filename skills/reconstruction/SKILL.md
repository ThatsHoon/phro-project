---
name: reconstruction
description: Rebuilds the whole project from its root into self-contained modules and a folder tree a senior developer grasps in 30 minutes, keeping every entry point, contract, test and check working. Clears the instructions and AI tools that hold agents back before it designs, carries the moved paths into the project's plugin copy and memory, then rebuilds the code graph and tidies the core documents. Moves files, so it runs only when you type it.
disable-model-invocation: true
---

# reconstruction

Output: a unit ledger the user confirms, an agent context and AI tools cleared of what holds the work back, an approved target, then that target in place on a branch with every unit still working, written folder rules, current development documents, a fresh code graph and a report.

First run `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/clone.py ensure <project root>` and do what it prints.

Scripts, which print paths and counts, never file contents:
- `R` = `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/restructure.py`: `map`, `ledger`, `plan`, `apply`, `verify`, `undo`.
- `M` = `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/modularize.py`: `imports`, `copytest`, `contracts`, and `alone` (imports each Python module of a package by itself in a fresh process, which shows an import cycle that only breaks in one order).
- `L` = `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/limits.py`: `scan`, `check`: every line that closes a path, bans or caps something, and whether each has a verdict.
- `O` = `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/outside.py`: `places`, `draft`, `check`, `apply`, `restore`: this project's plugin copy, memory and scheduled tasks, which name its paths from outside, and the decision queue and `.claude/settings.local.json`, which name them from inside but are on no branch.
- `S` = `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/shadow.py`: `start`, `land`, `back`: the branch and worktree of a root that is not a git repository.
- `G` = `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/graph.py`, `C` = `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/compass.py`.

## Rules for the whole run

- Scope is the whole project: the git top level, else the folder the session was opened in. Words after the command are notes, never a narrower scope; a request for one folder is refused with this rule.
- Be bold about the target and strict about the proof. Design as if the repository were new. A rule found in the project binds the design only when the user said it. Migration cost sets the order of the phases, never the shape of the target. Nothing is done until the ledger, `verify` and the baseline say so.
- No code comments. Do not add one. A comment found in moved code that records state, history, a to-do or a reason goes to the module's README, `docs/core` or the queue, and leaves the code. Keep only what a tool reads: shebangs, encoding lines, license headers, type and lint directives, docstrings that are the code's contract.
- Behaviour does not change unless the approved target names the change.
- Every write happens on a branch in a worktree: `git worktree add .worktrees/reconstruction-<date> -b reconstruction-<date>` with `.worktrees/` in `.git/info/exclude`. One commit per phase, with the repository's own author. Merging and pushing are the user's call.
- A worktree holds no untracked files. Before the baseline, make every `data` entry of the ledger reachable at the same path inside the worktree (a link, or the configured root the code reads), and run the baseline and every gate in the worktree, so both see the same files.
- A root that is not a repository gets its branch from `S`, never a move in the folder people work in (`R apply` refuses there):
  - `S start <root> --dry-run` first. It prints the size, which is held twice more on the disk, and the files left out (secrets, over `--max-mb`). Show the user the size; when it is large, lower `--max-mb`. Then `S start <root>`. Its record is a git folder of its own under `.phro-project/reconstruction/`, so the root itself does not become a repository; whether it should is decided with the user in the target.
  - Run each `nested` command it prints: a repository inside the root keeps its own history and gets its own branch, commits and merge. `R apply` moves its folder in the worktree like any other; then run `git worktree repair <its new path>` from the repository, and never add it to a commit of the root (`git add` takes the changed paths by name). In the project's folder it moves by hand right after landing, on the user's yes, since the landed files already name the new place.
  - Files left out are `data` entries. Links to them in the worktree go in the record's `info/exclude`, never in a commit.
  - Wherever this file says merge, run `S land <root>`, on the user's yes and with the programs that hold its files stopped. It refuses while the worktree has uncommitted files, and when the folder changed since, it gives the merge to run in the worktree first; run the gates again after it. `left-behind` lines are files to move by hand. Keep the `BACK` line in `progress.md`: it is the way back.
- Keep `.phro-project/reconstruction/progress.md` in the project root (not the worktree) current after every step: the stage, the user's approvals in their words, the ledger and baseline state, each finished phase with its stamp and commit, the next step and open questions. After a compaction, read it before anything else, then read again the section of this file its next step is in, since a compaction keeps only the start of a long skill; continue from that step, and never redo a finished phase.
- Nothing outside the project changes before the merge. The main checkout still has the old tree, and a plugin copy or a memory file that names the new one breaks every session working there. Edits wait as drafts (`O draft`), and `O apply` refuses until the moved files are in the main checkout.
- `<root>` is the main checkout and `<worktree>` the branch. `R`, `M`, `L` and `C` run on the worktree once it exists, `O` on the root.
- Never print a secret. Files such as `.env`, keys and tokens move by path, unread.

## 1. Freeze and start

1. Stop what writes to the project: sessions and forks working in it, scheduled tasks and jobs that write there. Readers such as servers may keep running on the main checkout. List sessions if a tool exists, list this project's scheduled tasks and running processes that use its paths, and get the user's yes. Resume them in section 11, or at a group merge in section 5.
2. If `docs/core` does not exist, run the compass skill's "Init" first (`${CLAUDE_PLUGIN_ROOT}/skills/compass/SKILL.md`); its areas need the user's yes. If it exists and `C lint <root>` prints `no-goal-id`, run that skill's "Refresh" first: without ids no unit can name the goal it serves, and no session hears a goal change.

## 2. The unit ledger

Before any proposal, write down everything that must still work afterwards. A unit is one thing the project does for someone: a feature, a model, a service, a tool, a shared format. Find each from facts, never by asking:

1. `R map <root>`. Read the clusters, hubs, cycles, duplicates and backups. Then `G index <root> --full` and `G status <root>`: the graph's subsystems group files by which symbols use each other, a second map beside the import clusters. A subsystem that crosses folders is a unit candidate, and `G impact <name>` answers who depends on a file before it is placed.
2. Entry points: every `__main__`, CLI, server route, worker, hook, scheduled task, launch config, CI job, package script and notebook someone runs.
3. Contracts: schemas, OpenAPI, message and file formats, CLI flags, environment variables, ports, model file names and versions, anything another program or person depends on.
4. Tests: every test file and how it runs; the count each runner collects (`pytest --collect-only -q` and the like).
5. Checks: linters, type checks, pre-commit, CI steps, `tests/test_structure.py`, `compass.py lint`, and project scripts that verify something.
6. Data the repository does not track under each path: `git status --ignored --short` (weights, runtime state, local data, account files).
7. Outside references: `O places <root>` finds this project's plugin copy, memory and scheduled tasks, and counts the files that name a path here. Add what it cannot find: settings, deployments, server scripts, other repositories and documents.
8. Line endings: `git ls-files --eol`. When they are mixed, every edit keeps each file's own endings.
9. Agent context: every text an agent reads to work here. `CLAUDE.md`, `AGENTS.md` and their kin at any depth, `.claude/` (skills, agents, commands, hooks, settings), `docs/core`, this project's memory folder, the plugin copy, the scheduled tasks' prompts, the descriptions of every skill, agent and MCP tool the project loads, and what hooks inject at session start. Mark which are loaded at every session start and count their lines.

Write it to `docs/core/units.json`:
```
{"units": {"<unit>": {"paths": ["src/stt/", "tools/stt_*.py"], "entry": ["python -m stt.serve (port 8091)"],
   "contracts": ["src/stt/schema.json"], "tests": ["tests/test_stt.py"], "checks": ["ruff check src/stt"],
   "goals": ["G3"]}},
 "legacy": ["old/"], "data": ["weights/stt/ (untracked)"], "outside": ["scheduled task nightly-eval runs tools/eval.py"],
 "context": ["CLAUDE.md", ".claude/", "docs/core/", "~/.claude/projects/<this project>/memory/", "~/phro-<PROJECT>/"]}
```
A path ending in `/` is a folder; others are globs. Root files such as `README.md` belong to a unit named `project`, and code the project did not write is a unit of its own. `legacy` lists what is already superseded; it is a key, not a folder name. `context` lists the agent context: patterns inside the root, absolute or `~` paths outside it.

A unit of code the project did not write carries `"outside": true`, which exempts it from the test, entry and goal checks.

`goals` names the ids in `docs/core/goals.md` the unit serves, and `[]` says it serves none. Read it from what the unit does and what the goal asks; a guess is marked as one in the table. An enabler such as a common layer serves the goals of the units that use it.

Run `R ledger <root>` until `UNCLAIMED`, `EMPTY`, `MISSING`, `UNLISTED-TEST`, `UNLISTED-ENTRY`, `UNLISTED-CONTEXT`, `UNNUMBERED-GOAL`, `UNSAID-GOAL` and `UNKNOWN-GOAL` are all 0: every file belongs to a unit, legacy or context, every pattern matches something, every listed contract, test and outside context path exists, every test file of the project's own code is in some unit's `tests`, every Python main and `package.json` with scripts is named in some unit's `entry`, and every agent instruction file, every `docs/core` file and every plugin copy, memory folder and scheduled task `O places` finds is in `context`, and every unit says which goals it serves. It reads `.gitignore` even where the root is not a repository, and lists each repository inside it by its own git.

Baseline: run every test and every check, twice for the suites, plus `M alone <root>` for Python packages, and save the outputs and collected counts under `.phro-project/reconstruction/baseline/`. A failure now is recorded, not blamed on the move; a test that differs between the two runs is marked flaky. A unit with no test gets one at its current location that pins what it does on real inputs, seen failing once by breaking the code.

Agent baseline: pick 5 tasks from the project's recent real work (its queue, recent commits, open questions in `docs/core`), each a question an agent must answer before it edits: where the change goes, which tests cover it, what it must not import or break. Write each with its right answer named by ledger unit and the file inside it, so the answer still holds after the move, to `.phro-project/reconstruction/baseline/tasks.json`. Give each to a fresh subagent with the project root and the always-loaded context files from the ledger, never this conversation or the ledger, and record whether it was right, its tool calls and its tokens as the agent tool reports them.

Show the user the ledger as a table, one row per unit with its counts of entry points, contracts, tests and checks, plus the data and outside lists, the context entries and the always-loaded lines, the ledger's goal lines (`SERVES-NO-GOAL`, `SERVES-ENDED-GOAL`, `GOAL-WITHOUT-UNIT`) and the estimate for the whole run: units, groups and phases, the baseline's run time, the hours the phases will take and the subagent rounds. Ask what is missing. Nothing goes further until the user confirms both.

## 3. Limits and tools

Before the target, so that it is not designed inside old limits. Everything here is read, judged and drafted now; what waits for the user or the merge is listed.

1. Judge every instruction and every document as `${CLAUDE_PLUGIN_ROOT}/skills/reconstruction/references/context.md` says: `L scan <worktree>`, the origin of each limit, its verdict, and `L check <worktree>` at 0. A rule of the user's stays until they change it. A session's conclusion becomes an attempt that can be tried again, or goes.
2. Measure and judge the AI tools as `${CLAUDE_PLUGIN_ROOT}/skills/reconstruction/references/tools.md` says: what each costs, what is unused or overlaps, and the walls the work keeps hitting.
3. Write to `progress.md` what this frees: each limit that no longer binds the target, and each wall the target has to remove. Section 4 answers every one.

## 4. Target

Design it as if the repository were new, for this project's domain, languages, consumers and direction, then compare. No folder name is fixed in advance: every name, including the folders for shared formats, tools, documents, superseded code and outside code, is chosen for this project. Prefer the names its languages, frameworks and team already use, and never a name a tool of the project owns (Go and PHP rewrite `vendor/`, for example).

1. One module per unit: one folder with its code, contract files, tests, requirements and a short README. Modules that import each other both ways merge; helpers several modules share become one common layer.
2. Group modules by domain or product, then by consumer where it helps (device app, back end, batch). Groups depend on each other in one direction only, or through the shared formats between them; the allowed directions are written as rules in section 7. Training, experiments and tools sit outside modules and import them, never the reverse. Data and weights live outside the source tree with a manifest in the module.
3. Experiments and runs: one folder per study or run, named by date and subject, listed one line each in an index README; their outputs and weights stay outside the source tree.
4. Python modules share one lock file through the language's workspace tool where one exists, so modules do not each pin their own copies.
5. Dependencies point one way: no folder cycles, a clear entry per module, each module testable alone.
6. Superseded code goes to one folder for it, with a line on what replaced it. A unit that serves no goal, or only ended ones, is put to the user as a question: a goal nobody wrote down, or superseded. Never decide it by the missing goal alone. A goal without a unit gets a place in the tree or a line saying why not. Each deletion needs its own yes.
7. Code the project did not write (a copied repository, a vendored library) goes to one folder for it, apart from the modules, with its source, version and any local patches in that folder's README. The rules below skip it.
8. A senior developer new to the project grasps the map in 30 minutes: `structure.md` in about 5 minutes, two or three group READMEs in about 15, and the rest locating modules from their READMEs. So:
   - At most 10 domain or product folders at the top, plus the role folders this project needs (shared formats, tools, documents, superseded, outside code), at most 14 in all, and only the standard root files.
   - Every module root sits within 3 levels of the root. Inside a module, the language's or framework's own layout (Kotlin packages, web routes) is kept and not counted.
   - At most 12 modules in a group; past that, one more grouping level, still within 3 levels.
   - Group and module names say what the code does for the product. Names that say nothing (`utils`, `misc`, `new`, `old`, `tmp`, `v2`, `final`, and the like) are not used at group or module level; inside a module the language's conventions decide.
   - Every module has the same skeleton (README, contract files, tests, an entry file named the same way across modules), so learning one module teaches all of them.
9. Copies of one piece of logic that give different results (the map's duplicates, compared on the same inputs): find which copy the project meant, from its changelog, commit messages, tests and notes. The target merges them into that copy and names the merge as a behaviour change, with the inputs whose result changes. Keeping each variant under a new name is not a merge.

Show the tree down to module roots, the move of every ledger unit (the ledger is the checklist: a unit with no line here is a gap), the names chosen for the role folders and why, changes beyond moves, the deletions, the phases and the risks. Beside it: the user's own rules the target runs into and what each costs, what section 3 freed and where the tree answers it, and the tool proposals. Wait for the user's yes.

## 5. Move, in phases

Shared formats first, then common layers, then modules from the most depended on, one group at a time. When a group is done, offer the user a merge of it; after a merge, carry it outside (section 9), rebase the branch on it and resume what section 1 paused for that group if it no longer touches moved paths. Write the import rules `M` reads (`--rules <file>`; its default path need not be used) in the first phase and keep them current. For each phase:

1. Write `moves.json`, run `R plan <root> moves.json` and fix every error.
2. `R apply <root> moves.json`. It moves files and rewrites imports, links, path strings and the `docs/core/core.json` sources. Fix every `manual` line, then every `fragile` one: replace `sys.path` hacks and `parents[N]` chains with real imports or one configured root. Edit the `units.json` patterns the rewrite could not follow, such as globs.
3. The phase's `.gitignore` lines move with their paths.
4. Gates, all required before the commit: `R verify <root> <stamp>` with `LOST`, `MISSING`, `SYNTAX`, `NO-TEST` and `WEAKER-TEST` at 0, every `TEST-EDITED` file named in the commit message with the reason, and every `OLD-MENTION` fixed or explained; `O draft <root> --from <worktree>` (with `=<folder>` for a nested repository) and `O check <root>` with `LEFT` at 0 and every `unsure` line read and settled in its draft; every hook and MCP server whose path moved started once (`tools.md`); `R ledger <root>` at 0; isolation for each module moved, by language: Python through `M imports <root> --rules <file>` at 0 and `M copytest <root> <module> --rules <file> --venv` OK and `M alone <root>` at 0 (or no worse than the baseline run, with each remaining failure named), any other language by building and testing the module alone with its own tool (a Gradle module, a workspace package) and by `forbid` patterns for banned imports, and a language with neither is reported as not isolation-checked; every test and check against the baseline, with collected counts equal or higher. A new failure means fix it or `R undo <root> <stamp>`, never move on.

Code whose logic changed, and new code, gets a test that imports it and fails if it breaks.

Comments come out in their own phase per group, after that group's moves and with its own commit and the same gates, so a move's diff stays readable.

## 6. Every unit, at the end

For each ledger unit: its entry points start, `M contracts <root> --rules <file>` reads OK, its tests and checks match or beat the baseline, and no old path is mentioned outside the superseded code, neither in the project (`R verify`) nor in the drafts (`O check`). Where a consumer is another team, write a contract document for outside readers where they will look for it, with no internal version names, run history, server paths or account names.

## 7. Development documents

Code carries no explanations, so the documents must be current. Three layers, each short enough to stay true:
1. `docs/core/structure.md`, at most 80 lines (the compass limit): two or three lines per group, the role folders and their names, the dependency direction between groups, where each kind of new file goes, and how to run things. True now, no history. Name it in `docs/core/README.md` and add it to the `docs` list in `core.json` with empty `sources`.
2. A README per group, at most 80 lines: its modules in a table (module, entry, contract, tests) and the dependency direction inside it.
3. A README per module, at most 60 lines, under the same headings everywhere: what it does, how to run it, contract, tests, what it may import. The content of comments taken out of the code goes here or to `docs/core`.
   Every path these documents name exists: `R map <worktree>` lists no `dangling` line in a file this reconstruction wrote or changed (lines in files it did not touch, such as notices naming another repository's paths, are read and left).
4. `docs/core/units.json` stays the complete machine list behind these; it is data, not a document, so it is not listed in `core.json`.
5. `docs/core/structure.json` and `tests/test_structure.py` (copy `${CLAUDE_PLUGIN_ROOT}/skills/reconstruction/references/test_structure.py`), with the top-level list as the `top` rule and the allowed directions between groups as `layers` (Python) or `forbid` patterns (other languages). Plant one violation of each rule, see the test fail, remove it. A rule that cannot fail is removed or marked not enforced. `layers` reads Python imports only; write other languages' bans as `forbid` patterns.
6. Cold read, the 30-minute check: give a fresh subagent only the tree down to module roots, `structure.md`, the group READMEs and the module READMEs, never the code or this conversation. Ask where 12 ledger units picked at random, at least one per group, have their entry, contract and tests, plus three questions a newcomer asks first: where a new feature of the commonest kind goes, what one module may import, and how to run the whole test suite. Check every answer against the ledger. A wrong or hesitant answer is a naming or document fault: fix the name or the document, not the question, and ask a fresh subagent again. At most three rounds; what is still wrong after the third goes to the user with the faults found and the fixes tried.

## 8. Goals and core documents

Read every document in `docs/core` against the new tree and follow the compass skill's "Refresh" section (`${CLAUDE_PLUGIN_ROOT}/skills/compass/SKILL.md`): fix paths and feature documents, drop what is no longer true, record what was ruled out, and write the drift line. The final goal changes only on the user's words; show where the reconstruction suggests it is out of date and ask. Then `C lint <root>` and `C stamp <root>`.

## 9. Agent context and tools, after the moves

1. Read what section 3 kept against the new tree: `L scan <worktree>` and `L check <worktree> --final`, with no question open and nothing left that was to go. New lines get a verdict too: a rule this run wrote is a session's rule, with its reason and what would drop it.
2. After the user merges, and not before: `O draft <root> --from <worktree>` once more, `O check <root>`, show the user the counts of files edited, added and deleted, and on their yes `O apply <root>`. It keeps the originals under `context-before/`, and `O restore <root> <stamp>` puts them back.
3. `O check <root>` again, now on the real files. `O apply` commits the queue's own repository; the rows of `queue/trail.tsv` are a record of the past and keep their old paths. Run the tests of the plugin copy when it has any of its own, and start its hooks once.
4. `sessions` lines name a Claude folder of a subfolder that moved: sessions opened there keep their memory under the old name. Offer to copy its `memory/` to the new name. Whether old sessions resume from the new folder is not known; say so.
5. Apply the approved tool settings and measure the start of one fresh session (`tools.md`).

Keep the worktree until this is done: its records are what `O` reads. When the merge comes later, `progress.md` and the report hold these steps as pending.

## 10. Code graph

The index is kept per folder. Run `G index <worktree> --full` and `G status <worktree>`, and compare its subsystems with the modules: a subsystem spanning two modules, or a module split over several, goes in the report as a coupling to look at. After the user merges, run `G index <root> --full` in the main checkout; if the merge comes later, `progress.md` and the report hold that command as pending.

## 11. Finish

1. Fix what else names old paths from the ledger's `outside` list, such as deployments and server scripts (`O draft --at <path>` where it is a file here); the untracked data moves after the merge, by the user's yes.
2. Resume what section 1 paused.
3. Agent check: run the tasks of the agent baseline again with fresh subagents on the worktree, the audited context and the drafted copies. A task answered worse than before is a naming, document or context fault: fix it and run that task again, at most three rounds, as in the cold read.
4. Report in the user's language: the tree before and after (top-level folders, file counts), the ledger table with each unit's state, `verify`, `ledger`, `imports`, `copytest`, `contracts` and `alone` results, tests and checks against the baseline, the cold-read answers and how many rounds they took, the verdicts by kind with the always-loaded lines before and after, the limits lifted and what each now allows, the user's rules still in the way, the tools turned off or merged with the measured start cost before and after, the outside files changed, the agent tasks before and after (right answers, tool calls, tokens), comments moved to documents, graph subsystems against modules, what was left out, and the steps waiting for the user's yes (merge, push, data moves, context edits outside the repository, deletions).

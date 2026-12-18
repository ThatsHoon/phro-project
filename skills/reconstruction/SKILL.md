---
name: reconstruction
description: Rebuilds the whole project from its root into self-contained modules and a folder tree a senior developer grasps in 30 minutes, keeping every entry point, contract, test and check working, then rebuilds the code graph and tidies the core documents. Moves files, so it runs only when you type it.
disable-model-invocation: true
---

# reconstruction

Output: a unit ledger the user confirms, an approved target, then that target in place on a branch with every unit still working, written folder rules, current development documents, an audited agent context, a fresh code graph and a report.

First run `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/clone.py ensure <project root>` and do what it prints.

Scripts, which print paths and counts, never file contents:
- `R` = `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/restructure.py`: `map`, `ledger`, `plan`, `apply`, `verify`, `undo`.
- `M` = `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/modularize.py`: `imports`, `copytest`, `contracts`.
- `G` = `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/graph.py`, `C` = `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/compass.py`.

## Rules for the whole run

- Scope is the whole project: the git top level, else the folder the session was opened in. Words after the command are notes, never a narrower scope; a request for one folder is refused with this rule.
- Be bold about the target and strict about the proof. Design as if the repository were new. Migration cost sets the order of the phases, never the shape of the target. Nothing is done until the ledger, `verify` and the baseline say so.
- No code comments. Do not add one. A comment found in moved code that records state, history, a to-do or a reason goes to the module's README, `docs/core` or the queue, and leaves the code. Keep only what a tool reads: shebangs, encoding lines, license headers, type and lint directives, docstrings that are the code's contract.
- Behaviour does not change unless the approved target names the change.
- Every write happens on a branch in a worktree: `git worktree add .worktrees/reconstruction-<date> -b reconstruction-<date>` with `.worktrees/` in `.git/info/exclude`. One commit per phase, with the repository's own author. Merging and pushing are the user's call.
- A worktree holds no untracked files. Before the baseline, make every `data` entry of the ledger reachable at the same path inside the worktree (a link, or the configured root the code reads), and run the baseline and every gate in the worktree, so both see the same files.
- A root that is not a repository: each repository inside it keeps its own history and gets its own branch and commits; moving such a repository's folder moves its `.git` with it. Whether the root becomes one repository is decided with the user in the target. Until then `undo` is the only way back for files outside those repositories, and the proposal says so.
- Keep `.phro-project/reconstruction/progress.md` in the project root (not the worktree) current after every step: the stage, the user's approvals in their words, the ledger and baseline state, each finished phase with its stamp and commit, the next step and open questions. After a compaction, read it before anything else, continue from its next step, and never redo a finished phase.
- Never print a secret. Files such as `.env`, keys and tokens move by path, unread.

## 1. Freeze and start

1. Stop what writes to the project: sessions and forks working in it, scheduled tasks and jobs that write there. Readers such as servers may keep running on the main checkout. List sessions if a tool exists, list this project's scheduled tasks and running processes that use its paths, and get the user's yes. Resume them in section 10, or at a group merge in section 4.
2. If `docs/core` does not exist, run the compass skill's "Init" first (`${CLAUDE_PLUGIN_ROOT}/skills/compass/SKILL.md`); its areas need the user's yes.

## 2. The unit ledger

Before any proposal, write down everything that must still work afterwards. A unit is one thing the project does for someone: a feature, a model, a service, a tool, a shared format. Find each from facts, never by asking:

1. `R map <root>` with `--also` for this project's memory folder and each folder of its own scheduled tasks. Read the clusters, hubs, cycles, duplicates and backups.
2. Entry points: every `__main__`, CLI, server route, worker, hook, scheduled task, launch config, CI job, package script and notebook someone runs.
3. Contracts: schemas, OpenAPI, message and file formats, CLI flags, environment variables, ports, model file names and versions, anything another program or person depends on.
4. Tests: every test file and how it runs; the count each runner collects (`pytest --collect-only -q` and the like).
5. Checks: linters, type checks, pre-commit, CI steps, `tests/test_structure.py`, `compass.py lint`, and project scripts that verify something.
6. Data the repository does not track under each path: `git status --ignored --short` (weights, runtime state, local data, account files).
7. Outside references: memory, scheduled tasks, settings, deployments, server scripts, other repositories and documents that name a path here.
8. Line endings: `git ls-files --eol`. When they are mixed, every edit keeps each file's own endings.
9. Agent context: every text an agent reads to work here. `CLAUDE.md`, `AGENTS.md` and their kin at any depth, `.claude/` (skills, agents, commands, hooks, settings), `docs/core`, this project's memory folder, plugin copies the project owns, and what hooks inject at session start. Mark which are loaded at every session start and count their lines.

Write it to `docs/core/units.json`:
```
{"units": {"<unit>": {"paths": ["src/stt/", "tools/stt_*.py"], "entry": ["python -m stt.serve (port 8091)"],
   "contracts": ["src/stt/schema.json"], "tests": ["tests/test_stt.py"], "checks": ["ruff check src/stt"]}},
 "legacy": ["old/"], "data": ["weights/stt/ (untracked)"], "outside": ["scheduled task nightly-eval runs tools/eval.py"],
 "context": ["CLAUDE.md", ".claude/", "docs/core/", "~/.claude/projects/<this project>/memory/"]}
```
A path ending in `/` is a folder; others are globs. Root files such as `README.md` belong to a unit named `project`, and code the project did not write is a unit of its own. `legacy` lists what is already superseded; it is a key, not a folder name. `context` lists the agent context: patterns inside the root, absolute or `~` paths outside it.

A unit of code the project did not write carries `"outside": true`, which exempts it from the test and entry checks.

Run `R ledger <root>` until `UNCLAIMED`, `EMPTY`, `MISSING`, `UNLISTED-TEST`, `UNLISTED-ENTRY` and `UNLISTED-CONTEXT` are all 0: every file belongs to a unit, legacy or context, every pattern matches something, every listed contract, test and outside context path exists, every test file of the project's own code is in some unit's `tests`, every Python main and `package.json` with scripts is named in some unit's `entry`, and every agent instruction file and `docs/core` file is in `context`. It reads `.gitignore` even where the root is not a repository, and lists each repository inside it by its own git.

Baseline: run every test and every check, twice for the suites, and save the outputs and collected counts under `.phro-project/reconstruction/baseline/`. A failure now is recorded, not blamed on the move; a test that differs between the two runs is marked flaky. A unit with no test gets one at its current location that pins what it does on real inputs, seen failing once by breaking the code.

Agent baseline: pick 5 tasks from the project's recent real work (its queue, recent commits, open questions in `docs/core`), each a question an agent must answer before it edits: where the change goes, which tests cover it, what it must not import or break. Write each with its right answer named by ledger unit and the file inside it, so the answer still holds after the move, to `.phro-project/reconstruction/baseline/tasks.json`. Give each to a fresh subagent with the project root and the always-loaded context files from the ledger, never this conversation or the ledger, and record whether it was right, its tool calls and its tokens as the agent tool reports them.

Show the user the ledger as a table, one row per unit with its counts of entry points, contracts, tests and checks, plus the data and outside lists, the context entries and the always-loaded lines, and the estimate for the whole run: units, groups and phases, the baseline's run time, the hours the phases will take and the subagent rounds. Ask what is missing. Nothing goes further until the user confirms both.

## 3. Target

Design it as if the repository were new, for this project's domain, languages, consumers and direction, then compare. No folder name is fixed in advance: every name, including the folders for shared formats, tools, documents, superseded code and outside code, is chosen for this project. Prefer the names its languages, frameworks and team already use, and never a name a tool of the project owns (Go and PHP rewrite `vendor/`, for example).

1. One module per unit: one folder with its code, contract files, tests, requirements and a short README. Modules that import each other both ways merge; helpers several modules share become one common layer.
2. Group modules by domain or product, then by consumer where it helps (device app, back end, batch). Groups depend on each other in one direction only, or through the shared formats between them; the allowed directions are written as rules in section 6. Training, experiments and tools sit outside modules and import them, never the reverse. Data and weights live outside the source tree with a manifest in the module.
3. Experiments and runs: one folder per study or run, named by date and subject, listed one line each in an index README; their outputs and weights stay outside the source tree.
4. Python modules share one lock file through the language's workspace tool where one exists, so modules do not each pin their own copies.
5. Dependencies point one way: no folder cycles, a clear entry per module, each module testable alone.
6. Superseded code goes to one folder for it, with a line on what replaced it. Each deletion needs its own yes.
7. Code the project did not write (a copied repository, a vendored library) goes to one folder for it, apart from the modules, with its source, version and any local patches in that folder's README. The rules below skip it.
8. A senior developer new to the project grasps the map in 30 minutes: `structure.md` in about 5 minutes, two or three group READMEs in about 15, and the rest locating modules from their READMEs. So:
   - At most 10 domain or product folders at the top, plus the role folders this project needs (shared formats, tools, documents, superseded, outside code), at most 14 in all, and only the standard root files.
   - Every module root sits within 3 levels of the root. Inside a module, the language's or framework's own layout (Kotlin packages, web routes) is kept and not counted.
   - At most 12 modules in a group; past that, one more grouping level, still within 3 levels.
   - Group and module names say what the code does for the product. Names that say nothing (`utils`, `misc`, `new`, `old`, `tmp`, `v2`, `final`, and the like) are not used at group or module level; inside a module the language's conventions decide.
   - Every module has the same skeleton (README, contract files, tests, an entry file named the same way across modules), so learning one module teaches all of them.

Show the tree down to module roots, the move of every ledger unit (the ledger is the checklist: a unit with no line here is a gap), the names chosen for the role folders and why, changes beyond moves, the deletions, the phases and the risks. Wait for the user's yes.

## 4. Move, in phases

Shared formats first, then common layers, then modules from the most depended on, one group at a time. When a group is done, offer the user a merge of it; after a merge, rebase the branch on it and resume what section 1 paused for that group if it no longer touches moved paths. Write the import rules `M` reads (`--rules <file>`; its default path need not be used) in the first phase and keep them current. For each phase:

1. Write `moves.json`, run `R plan <root> moves.json` and fix every error.
2. `R apply <root> moves.json`. It moves files and rewrites imports, links, path strings and the `docs/core/core.json` sources. Fix every `manual` line, then every `fragile` one: replace `sys.path` hacks and `parents[N]` chains with real imports or one configured root. Edit the `units.json` patterns the rewrite could not follow, such as globs.
3. The phase's `.gitignore` lines move with their paths.
4. Gates, all required before the commit: `R verify <root> <stamp>` with `LOST`, `MISSING`, `SYNTAX`, `NO-TEST` and `WEAKER-TEST` at 0, every `TEST-EDITED` file named in the commit message with the reason, and every `OLD-MENTION` fixed or explained; `R ledger <root>` at 0; isolation for each module moved, by language: Python through `M imports <root> --rules <file>` at 0 and `M copytest <root> <module> --rules <file> --venv` OK, any other language by building and testing the module alone with its own tool (a Gradle module, a workspace package) and by `forbid` patterns for banned imports, and a language with neither is reported as not isolation-checked; every test and check against the baseline, with collected counts equal or higher. A new failure means fix it or `R undo <root> <stamp>`, never move on.

Code whose logic changed, and new code, gets a test that imports it and fails if it breaks.

Comments come out in their own phase per group, after that group's moves and with its own commit and the same gates, so a move's diff stays readable.

## 5. Every unit, at the end

For each ledger unit: its entry points start, `M contracts <root> --rules <file>` reads OK, its tests and checks match or beat the baseline, and no old path is mentioned outside the superseded folder. Where a consumer is another team, write a contract document for outside readers where they will look for it, with no internal version names, run history, server paths or account names.

## 6. Development documents

Code carries no explanations, so the documents must be current. Three layers, each short enough to stay true:
1. `docs/core/structure.md`, at most 80 lines (the compass limit): two or three lines per group, the role folders and their names, the dependency direction between groups, where each kind of new file goes, and how to run things. True now, no history. Name it in `docs/core/README.md` and add it to the `docs` list in `core.json` with empty `sources`.
2. A README per group, at most 80 lines: its modules in a table (module, entry, contract, tests) and the dependency direction inside it.
3. A README per module, at most 60 lines, under the same headings everywhere: what it does, how to run it, contract, tests, what it may import. The content of comments taken out of the code goes here or to `docs/core`.
4. `docs/core/units.json` stays the complete machine list behind these; it is data, not a document, so it is not listed in `core.json`.
5. `docs/core/structure.json` and `tests/test_structure.py` (copy `${CLAUDE_PLUGIN_ROOT}/skills/reconstruction/references/test_structure.py`), with the top-level list as the `top` rule and the allowed directions between groups as `layers` (Python) or `forbid` patterns (other languages). Plant one violation of each rule, see the test fail, remove it. A rule that cannot fail is removed or marked not enforced. `layers` reads Python imports only; write other languages' bans as `forbid` patterns.
6. Cold read, the 30-minute check: give a fresh subagent only the tree down to module roots, `structure.md`, the group READMEs and the module READMEs, never the code or this conversation. Ask where 12 ledger units picked at random, at least one per group, have their entry, contract and tests, plus three questions a newcomer asks first: where a new feature of the commonest kind goes, what one module may import, and how to run the whole test suite. Check every answer against the ledger. A wrong or hesitant answer is a naming or document fault: fix the name or the document, not the question, and ask a fresh subagent again. At most three rounds; what is still wrong after the third goes to the user with the faults found and the fixes tried.

## 7. Goals and core documents

Read every document in `docs/core` against the new tree and follow the compass skill's "Refresh" section (`${CLAUDE_PLUGIN_ROOT}/skills/compass/SKILL.md`): fix paths and feature documents, drop what is no longer true, record what was ruled out, and write the drift line. The final goal changes only on the user's words; show where the reconstruction suggests it is out of date and ask. Then `C lint <root>` and `C stamp <root>`.

## 8. Agent context

What an agent reads before it works steers it more than the tree does, and it decays the same way: rules that repeat the code, rules that contradict each other, facts gone stale, and lessons ("X does not work") that stop an agent from trying again after the cause is gone. Audit every entry of the ledger's `context` (a rule, a memory file, a skill step, a hook's injected text) against the new tree and the current code, one by one, never by sampling.

Deletion is the default. An entry stays only when it holds what the code, the documents and the checks cannot say: a user decision, a constraint from outside the repository, a fact that changed a past decision. Write one line per entry to `.phro-project/reconstruction/context.md` (entry, verdict, reason):
- delete: the code, `structure.md`, a README or another entry already says it, or it no longer applies.
- enforce: a hook, test or lint can check it. Write the check, see it fail on a planted violation, then delete the text.
- merge: two entries say the same or contradict. Keep one copy where its readers look; a contradiction goes to the user.
- fix: a path, name, count or fact that is wrong now.
- recheck: a lesson that something fails, is slow or must be avoided. Find its cause and run the smallest check that shows whether the cause is still there. Keep it with the date and the check if it is; otherwise delete or reword it.
- keep.

The user's own words (decisions, preferences, goals, quotes) are never deleted or reworded without their yes: show those verdicts as one list and wait. Edits inside the repository go in the worktree with their own commit. Edits to files outside it (the memory folder, user settings) are drafted in `.phro-project/reconstruction/context-after/` and applied after the merge with the user's yes, with a copy of each file kept first.

## 9. Code graph

The index is kept per folder. Run `G index <worktree> --full` and `G status <worktree>`, and compare its subsystems with the modules: a subsystem spanning two modules, or a module split over several, goes in the report as a coupling to look at. After the user merges, run `G index <root> --full` in the main checkout; if the merge comes later, `progress.md` and the report hold that command as pending.

## 10. Finish

1. Fix what names old paths outside the repository from the ledger's `outside` list; the untracked data moves after the merge, by the user's yes.
2. Resume what section 1 paused.
3. Agent check: run the tasks of the agent baseline again with fresh subagents on the worktree, the audited context and the drafted copies. A task answered worse than before is a naming, document or context fault: fix it and run that task again, at most three rounds, as in the cold read.
4. Report in the user's language: the tree before and after (top-level folders, file counts), the ledger table with each unit's state, `verify`, `ledger`, `imports`, `copytest` and `contracts` results, tests and checks against the baseline, the cold-read answers and how many rounds they took, the context verdicts by kind with the always-loaded lines before and after, the agent tasks before and after (right answers, tool calls, tokens), comments moved to documents, graph subsystems against modules, what was left out, and the steps waiting for the user's yes (merge, push, data moves, context edits outside the repository, deletions).

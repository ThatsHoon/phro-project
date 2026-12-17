---
name: reconstruction
description: Rebuilds the whole project from its root into self-contained modules and a folder tree a senior developer grasps in 30 minutes, keeping every entry point, contract, test and check working, then rebuilds the code graph and tidies the core documents. Moves files, so it runs only when you type it.
disable-model-invocation: true
---

# reconstruction

Output: a unit ledger the user confirms, an approved target, then that target in place on a branch with every unit still working, written folder rules, current development documents, a fresh code graph and a report.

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
- Every write happens on a branch in a worktree: `git worktree add .worktrees/reconstruction-<date> -b reconstruction-<date>` with `.worktrees/` in `.git/info/exclude`. One commit per phase, with the repository's own author. Merging and pushing are the user's call. A project without git gets `git init` only after the user's yes; otherwise `undo` is the only way back, and the proposal says so.
- Never print a secret. Files such as `.env`, keys and tokens move by path, unread.

## 1. Freeze

No other session, fork, scheduled task, server or job may read or write the project until the end. List sessions if a tool exists, list this project's scheduled tasks and running processes that use its paths, and get the user's yes that they are stopped or paused. Resume them in section 9.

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

Write it to `docs/core/units.json`:
```
{"units": {"<unit>": {"paths": ["src/stt/", "tools/stt_*.py"], "entry": ["python -m stt.serve (port 8091)"],
   "contracts": ["src/stt/schema.json"], "tests": ["tests/test_stt.py"], "checks": ["ruff check src/stt"]}},
 "legacy": ["old/"], "data": ["weights/stt/ (untracked)"], "outside": ["scheduled task nightly-eval runs tools/eval.py"]}
```
A path ending in `/` is a folder; others are globs. Root files such as `README.md` belong to a unit named `project`.

Run `R ledger <root>` until it prints `UNCLAIMED 0`, `EMPTY 0` and `MISSING 0`: every file belongs to a unit or to legacy, every pattern matches something, every listed contract and test exists.

Baseline: run every test and every check, twice for the suites, and save the outputs and collected counts under `.phro-project/reconstruction/baseline/`. A failure now is recorded, not blamed on the move; a test that differs between the two runs is marked flaky. A unit with no test gets one at its current location that pins what it does on real inputs, seen failing once by breaking the code.

Show the user the ledger as a table, one row per unit with its counts of entry points, contracts, tests and checks, plus the data and outside lists, and ask what is missing. Nothing goes further until the user confirms it.

## 3. Target

Design it as if the repository were new, then compare:

1. One module per unit: one folder with its code, contract files, tests, requirements and a short README (what it does, how to run it, its contract files). Modules that import each other both ways merge; helpers several modules share become one common layer.
2. One bundle per consumer (device app, back end, batch, tools) plus `shared/` for the formats between them. Bundles never import each other. Training, experiments and tools sit outside modules and import them, never the reverse. Data and weights live outside the source tree with a manifest in the module.
3. Dependencies point one way: no folder cycles, a clear entry per module, each module testable alone.
4. Everything superseded goes to one `legacy/` with a line on what replaced it. Each deletion needs its own yes.
5. A senior developer new to the project grasps the tree in 30 minutes from the folder names, `docs/core/structure.md` and the module READMEs:
   - At most 8 top-level folders and only the standard root files. Every module's code sits within 3 levels of the root.
   - Folder names say what the code does for the product. No `utils`, `misc`, `common2`, `new`, `old`, `tmp`, `v2` or `final` outside `shared/` and `legacy/`.
   - Every module has the same skeleton (README, contract files, tests, one entry file named the same way), so learning one module teaches all of them.
   - `structure.md` reads in 10 minutes: at most 150 lines, one line per folder down to module level, where to start reading, and a table of unit, module, entry, contract and tests.
   - A module README reads in 2 minutes: at most 40 lines under the same headings everywhere (what it does, how to run it, contract, tests, what it may import).

Show the tree with one line per folder, the move of every ledger unit (the ledger is the checklist: a unit with no line here is a gap), changes beyond moves, the deletions, the phases and the risks. Wait for the user's yes.

## 4. Move, in phases

Shared formats first, then common layers, then modules from the most depended on. Write `contracts/modules.json` (the import rules `M` reads) in the first phase and keep it current. For each phase:

1. Write `moves.json`, run `R plan <root> moves.json` and fix every error.
2. `R apply <root> moves.json`. It moves files and rewrites imports, links, path strings and the `docs/core/core.json` sources. Fix every `manual` line, then every `fragile` one: replace `sys.path` hacks and `parents[N]` chains with real imports or one configured root. Edit the `units.json` patterns the rewrite could not follow, such as globs.
3. The phase's `.gitignore` lines move with their paths.
4. Gates, all required before the commit: `R verify <root> <stamp>` with `LOST`, `MISSING`, `SYNTAX` and `NO-TEST` at 0 and every `OLD-MENTION` fixed or explained; `R ledger <root>` at 0; `M imports <root>` at 0; `M copytest <root> <module> --venv` OK for each module moved; every test and check against the baseline, with collected counts equal or higher. A new failure means fix it or `R undo <root> <stamp>`, never move on.

Code whose logic changed, and new code, gets a test that imports it and fails if it breaks.

## 5. Every unit, at the end

For each ledger unit: its entry points start, `M contracts <root>` reads OK, its tests and checks match or beat the baseline, and no old path is mentioned outside `legacy/`. Where a consumer is another team, write `contracts/README.md` for outside readers, with no internal version names, run history, server paths or account names.

## 6. Development documents

Code carries no explanations, so the documents must be current:
1. `docs/core/structure.md`: the tree with one line per folder, where each kind of new file goes, how to run things and the rules (what must not import what). True now, no history. Name it in `docs/core/README.md`.
2. `docs/core/structure.json` and `tests/test_structure.py` (copy `${CLAUDE_PLUGIN_ROOT}/skills/reconstruction/references/test_structure.py`). Plant one violation of each rule, see the test fail, remove it. A rule that cannot fail is removed or marked not enforced. `layers` reads Python imports only; write other languages' bans as `forbid` patterns.
3. The module READMEs from section 3, and the comment content moved out of the code.
4. Add `structure.md` and `units.json` to the `docs` list in `core.json` with empty `sources`.
5. Cold read, the 30-minute check: give a fresh subagent only the folder tree down to module level, `structure.md` and the module READMEs, never the code or this conversation. Ask where 10 ledger units picked at random have their entry, contract and tests, plus three questions a newcomer asks first: where a new feature of the commonest kind goes, what one module may import, and how to run the whole test suite. Check every answer against the ledger. A wrong or hesitant answer is a naming or document fault: fix the name or the document, not the question, and ask a fresh subagent again until all answers are right. Write the top-level list into `structure.json` as its `top` rule.

## 7. Goals and core documents

Read every document in `docs/core` against the new tree and follow the compass skill's "Refresh" section (`${CLAUDE_PLUGIN_ROOT}/skills/compass/SKILL.md`): fix paths and feature documents, drop what is no longer true, record what was ruled out, and write the drift line. The final goal changes only on the user's words; show where the reconstruction suggests it is out of date and ask. Then `C lint <root>` and `C stamp <root>`.

## 8. Code graph

Run `G index <root> --full`, then `G status <root>`. Compare its subsystems with the modules: a subsystem spanning two modules, or a module split over several, goes in the report as a coupling to look at.

## 9. Finish

1. Fix what names old paths outside the repository from the ledger's `outside` list; the untracked data moves after the merge, by the user's yes.
2. Resume what section 1 paused.
3. Report in the user's language: the tree before and after (top-level folders, file counts), the ledger table with each unit's state, `verify`, `ledger`, `imports`, `copytest` and `contracts` results, tests and checks against the baseline, the cold-read answers and how many rounds they took, comments moved to documents, graph subsystems against modules, what was left out, and the steps waiting for the user's yes (merge, push, data moves, deletions).

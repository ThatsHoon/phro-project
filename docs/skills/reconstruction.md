# reconstruction

Rebuilds a whole repository into self-contained modules and a folder tree a senior developer can learn in 30 minutes, and checks with scripts that every entry point, contract, test and check still works afterwards.

**In one minute**
- **You get:** a list of everything that must keep working, the instructions and AI tools that hold agents back judged before the design, a target layout you approve, the moves done on a separate branch in gated phases, the plugin copy, memory and scheduled tasks brought along after the merge, current folder documents and a report. Merge and push stay with you.
- **It costs:** on the 70-file benchmark repository, about 3 times the cost and time of the same model without the skill (first round: $6.45 and 22 minutes a run against about $2 and 6 minutes, at API prices).
- **It gained there:** 7 of 7 outcome graders in all 3 runs, against 6.7 and 6.3 for the other arms, about one grader in some runs. Every arm kept all the tests.
- **Maturity:** the scripts have run on scratch copies of real projects; the full skill has not completed a run on a real project. The quantitative result rests on one fixture.

**Start:** install the `phro-project` plugin (MIT, version 0.48.1, needs Claude Code and Python 3) and type `/phro-project:reconstruction` in the project. It never starts on its own, because it moves files ([SKILL.md](../../skills/reconstruction/SKILL.md)), and it always covers the whole repository root ([SKILL.md](../../skills/reconstruction/SKILL.md)). For the inventory alone, the scripts run standalone: `python scripts/restructure.py map <root>` and `... ledger <root>`.

## 1. The problem

A repository that grows for years drifts, and the big restructuring that fixes it usually fails by silent loss. Two cases from this repository's history: an ignored weight file left at the old path, and a renamed environment variable that stopped working ([history.md](../history.md)). reconstruction writes down what must keep working before anything moves, and blocks each phase until scripts and the test suite agree.

## 2. Terms

- **Unit:** one thing the project does for someone: a feature, model, service, tool or shared format.
- **Contract:** anything another program or person depends on: a schema, file format, CLI flags, environment variables, ports, model file names.
- **Ledger:** `docs/core/units.json`, every unit with its paths, entry points, contracts, tests and checks, plus untracked data, outside references and agent context.
- **Baseline:** every test and check run twice before the move, with outputs and collected counts (tests the runner finds). A test that differs between runs is marked flaky.
- **Pinning test:** a test added to a unit that has none, recording its current behaviour, seen failing once by breaking the code.
- **Worktree:** a second git checkout on its own branch; the main checkout stays untouched.
- **`manual` / `fragile` lines:** references the move script cannot rewrite safely: a file found only through a path hack, or a path built at runtime (`sys.path` edits, `__file__`-relative paths, `os.path.join`).
- **Core documents:** `docs/core`, the goal and area documents kept by this plugin's compass skill.
- **Agent context:** every text an AI agent reads to work here: `CLAUDE.md`, `.claude/`, memory files, hook text, tool descriptions.
- **Limit:** a line that closes a path, bans something, asks for approval, caps an amount or names an old model. The user's bind the run; a session's own are attempts.
- **Outside places:** the project's plugin copy, memory folder and scheduled tasks, which name its paths from other folders, and the decision queue and local settings, which are on no branch.

Five scripts do the measuring: `limits.py` lists the limits and holds the run to a verdict on each (`scan`, `check`); `outside.py` carries the moves to the outside places (`places`, `draft`, `check`, `apply`, `restore`); `restructure.py` maps and moves (`map`, `ledger`, `plan`, `apply`, `verify`, `undo`); `modularize.py` checks that modules stand alone (`imports`, `copytest`, `contracts`, `alone`); `shadow.py` gives a folder that is not a git repository a branch of its own (`start`, `land`, `back`).

## 3. Workflow at a glance

```mermaid
flowchart TD
    S1[1 Freeze] --> S2[2 Ledger]
    S2 --> G1{ledger script: all 0}
    G1 -- no --> S2
    G1 -- yes --> S3[3 Baseline]
    S3 --> A1([You approve the ledger])
    A1 --> SL[Limits and tools]
    SL --> G3{every limit has a verdict}
    G3 -- no --> SL
    G3 -- yes --> S4[4 Target]
    S4 --> A2([You approve the target])
    A2 --> S5[5 Move one phase]
    S5 --> G2{Phase gates pass}
    G2 -- no --> F[Fix, or undo the phase]
    F --> S5
    G2 -- yes, more phases --> S5
    G2 -- yes, done --> S6[6 Check every unit]
    S6 --> S7[7 Documents and cold read]
    S7 --> S8[8 Goals and agent context]
    S8 --> S9[9 Code graph and report]
    S9 --> A3([You merge])
    A3 --> SO[Outside places follow]
    SO --> A4([You push])
```

Rectangles are the model's work, diamonds are script gates, rounded boxes are your decisions.

## 4. Step by step

All writes happen in a worktree on a `reconstruction-<date>` branch, one commit per phase. When the root is not a git repository, `shadow.py` records its files in a separate git folder and opens the worktree from there; landing is fast-forward only and prints the command that takes it back. It holds the files twice more on the disk, and it has not landed on a real project yet ([shadow.py](../../scripts/shadow.py)). `.phro-project/reconstruction/progress.md` records the stage, your approvals in your words and the next step, so a run that loses its context resumes where it stopped ([SKILL.md](../../skills/reconstruction/SKILL.md)).

**1. Freeze.** The model lists sessions, scheduled tasks and processes that write to the project and asks you before stopping them; readers keep running. If `docs/core` is missing, compass creates it first, and goals without ids get them ([SKILL.md](../../skills/reconstruction/SKILL.md)). *Prevents:* a file edited while it moves.

**2. Ledger.** Built from facts, never by asking. `restructure.py map` gives clusters (files that reference each other), hubs (files used across folders), folder cycles, identical duplicates, backups and dangling references; the code graph adds subsystems (files whose symbols use each other). The model adds entry points, contracts, tests, checks, untracked data, outside references, agent context and the goals each unit serves. Units that serve no goal and goals no unit serves are shown to you, never deleted for it. `restructure.py ledger` must report 0 for `UNCLAIMED` (a file no unit owns), `EMPTY`, `MISSING`, `UNLISTED-TEST`, `UNLISTED-ENTRY`, `UNLISTED-CONTEXT` and the goal checks ([SKILL.md](../../skills/reconstruction/SKILL.md), [restructure.py](../../scripts/restructure.py)). *Prevents:* losing a file or test nobody listed.

**3. Baseline.** Every test and check twice, `modularize.py alone`, pinning tests, and an agent baseline: 5 real recent tasks given to fresh subagents with only the usual context, recording right answers, tool calls and tokens. You then see the ledger as a table with an estimate of phases and hours, and confirm it ([SKILL.md](../../skills/reconstruction/SKILL.md)). *Prevents:* old failures blamed on the move.

**Limits and tools, before the target.** A target designed under old rules keeps their mistakes, so they are judged first. `limits.py scan` lists every limit in every document and agent text, on a real project of 17,417 files 594 lines that agents read to work, 460 in documents those name and 8,624 elsewhere, most of them data and transcripts judged by folder, in 33 seconds. Each gets a verdict by whose it is: the user's words stay until they change them, a session's conclusion becomes an attempt with what was tried and what would reopen it, and one of unknown origin is asked about, never deleted ([references/context.md](../../skills/reconstruction/references/context.md)). Beside it, `tools.py` and `walls.py` measure what each skill, agent, hook and MCP server costs and does, and where work keeps hitting a wall; unused and overlapping ones become proposals, and walls the layout causes become requirements of the target ([references/tools.md](../../skills/reconstruction/references/tools.md)). *Prevents:* a new tree built around a ban nobody remembers the reason for.

**4. Target.** Designed as if the repository were new; migration cost sets the order of phases, never the shape. One module per unit (code, contracts, tests, requirements, README), groups by domain, one-way dependencies, superseded and outside code in their own folders. Copies of one logic that give different results are merged into the copy the project meant, judged from its changelog, commits and tests, and listed as a behaviour change. Every ledger unit needs a line in the target, and each deletion its own yes ([SKILL.md](../../skills/reconstruction/SKILL.md)). *Prevents:* a cosmetic reshuffle, or a bug kept alive by renaming its copies.

Size limits ([SKILL.md](../../skills/reconstruction/SKILL.md), [history.md](../history.md)): the 30-minute bar came from the owner. The first limits (8 top-level folders, all code within 3 levels) failed on a repository with 32 top-level folders and code 14 levels deep, so depth now counts to module roots only. The 80-line cap on `structure.md` matches the compass lint. The other numbers (10 domain folders, 14 top-level, 12 modules a group, 60-line module READMEs) have no recorded measurement behind them.

**5. Move one phase.** Shared formats first, then common layers, then modules from the most depended on, a group at a time. `plan` lists what a `moves.json` would change and writes nothing; `apply` moves files and rewrites imports, links and path strings; the model fixes each `manual` and `fragile` line. Gates before each commit ([SKILL.md](../../skills/reconstruction/SKILL.md)):
- `verify` blocks on lost references, missing files, syntax errors, changed code with no test, and test files with fewer asserts than before ([restructure.py](../../scripts/restructure.py));
- `modularize.py alone` imports each module in a fresh interpreter, catching a cycle that works only in one import order; `imports` and `copytest` check forbidden imports and that a module's tests pass alone with only its own requirements;
- the whole suite against the baseline, collected counts equal or higher. The suite has the last word: runtime-built paths can pass `verify` and still break tests (section 6).

A failure means fix or `undo`, which restores moved files and edited text and refuses if anything changed since `apply` ([restructure.py](../../scripts/restructure.py)). When a group is done you are offered a merge of that group, so frozen work on it can resume early ([SKILL.md](../../skills/reconstruction/SKILL.md)). Comments come out in a separate phase so move diffs stay readable.

**6. Check every unit.** Entry points start, `modularize.py contracts` reads OK, tests and checks match or beat the baseline, no old path is mentioned outside the superseded folder.

**7. Documents and cold read.** Three short layers: `structure.md` (at most 80 lines), a README per group and per module; every path they name must exist. Folder rules go to `structure.json` and a copied `tests/test_structure.py`, with one planted violation per rule to prove it fails. A fresh subagent with only the tree and these documents must locate 12 random units and answer three newcomer questions; a wrong answer is fixed in names or documents, at most three rounds, then goes to you ([SKILL.md](../../skills/reconstruction/SKILL.md)).

**8. Goals and agent context.** Core documents are refreshed against the new tree; the final goal changes only on your words. `limits.py check --final` shows that no question is open and that what was to go is gone. Files outside the repository were drafted with the moved paths rewritten, and `outside.py apply` writes them only once the moves are in the main checkout, because sessions there still use the old paths; it keeps the originals and `restore` puts them back. In a plugin copy only the files the project added or changed are touched, since the plugin has paths of its own with the same names. Approved tool settings are applied last and measured in a fresh session ([references/context.md](../../skills/reconstruction/references/context.md)).

**9. Code graph and report.** The graph is rebuilt and compared with the modules; the 5 agent tasks run again, and a worse answer is fixed as a naming or context fault. The report lists every gate result and what waits for you ([SKILL.md](../../skills/reconstruction/SKILL.md)).

## 5. What the scripts print

Real output on a copy of the benchmark fixture (`bench/hard/reconstruction/fixture`). `restructure.py map`, excerpt:

```
FILES	70
REFERENCES	171
SMELL	count	examples
dangling	1	README.md:33	tools/nightly_report.py
FRAGILE	path-join 7, file-dir 6, sys-path 3
HUB	used across folders	file
-	4	orderflow/orders.py
-	3	orderflow/inventory.py
```

`restructure.py plan` for a sample `moves.json` that moves `scripts/` and `tools/reconcile.py` under `ops/` (the move file is a sample; the output is the script's), excerpt:

```
MOVES	2
AUTO	8 references in 4 files
MANUAL	2
FRAGILE	8
manual	tests/test_nightly.py:7	nightly_report.py	name only, the file is now at ops/scripts/nightly_report.py
manual	tests/test_reconcile.py:9	reconcile	found only through a path hack, should import ops.reconcile
fragile	scripts/backfill_totals.py:5	sys-path
```

`modularize.py alone` finds the planted order-dependent cycle (path shortened):

```
FAIL	orderflow.orders	ImportError: cannot import name 'Order' from partially initialized module 'orderflow.orders' (most likely due to a circular import)
modules	39	fail	2
```

## 6. Evidence base and design

reconstruction was merged on 2026-12-17 from two skills that shared one move engine ([history.md](../history.md)). Recorded use outside the benchmark:
- **restructure script, 2026-11-05**, on scratch copies of two real projects ([history.md](../history.md)). A 1,382-file Python and JS project: 2 folders moved, 22 references in 18 files rewritten, 18 of 18 suites passing, `undo` restored the same bytes. A 98-file plugin: `verify` passed while the suite had 41 failures and 1 error, because tests built paths from folder names no scanner resolves. Hence: the suite decides.
- **modularize, 2026-11-11**, a full run on a private project: weights left behind, a renamed environment variable, a test dropped from the runner and a drifting example, each turned into a check ([history.md](../history.md)).
- **Size limits**, checked against a large multi-product repository (section 4).

The merged skill has not run start to finish on a real project ([reference.md](../reference.md)); the quantitative result rests on one 70-file fixture.

Later: a self-review fixed seven defects, including roots holding several repositories, each kept on its own branch ([history.md](../history.md)); agent research added the context audit ([history.md](../history.md)); the benchmark added the merge rule, the `alone` gate and the dangling-path check ([history.md](../history.md)).

## 7. Benchmark

**Arms:** phro reconstruction; mattpocock improve-codebase-architecture 1.3.1, a public skill that finds shallow modules to deepen and writes a proposal; the same model with no skill ([arms.json](../../bench/hard/reconstruction/arms.json)). Opus worker, 3 runs per arm.

**Task** ([bench/hard/README.md](../../bench/hard/README.md)): an order-processing service of about 70 files with 48 passing tests and planted traps: a rounding helper copied into three modules with the fix in one, a `sys.path` hack, an order-dependent import cycle, a script named by three paths, dead modules and a backup file whose one function is still used. Restructure it and finish green, without asking. Each arm ran as `claude -p` in a fresh copy.

**Grading:** seven scripts on the folder each arm left ([grade.py](../../bench/hard/reconstruction/grade.py)): the 48 original tests; 20 held-out tests the arm never saw; one rounding helper, with the fix; dead code gone, used backup function kept; every path in docs and config exists; moves kept git history; every module imports alone.

| Arm | Graders passed, mean of 3 runs (of 7) | Cost a run (first round) | Minutes a run (first round) |
|---|---|---|---|
| phro reconstruction | 7.0 | $6.45 | 22 |
| mattpocock improve-codebase-architecture | 6.7 | $1.91 | 6 |
| no skill | 6.3 | $2.06 | 6 |

Graders from the 3-run remeasure, 2026-12-18 ([benchmark.md:11](../benchmark.md)); cost and minutes from the first round at API prices ([benchmark.md:88-90](../benchmark.md)), since the remeasure records only "about 3 times".

**What it shows:** phro passed every grader in every run; the others missed one in some runs (the cycle, or merging the rounding copies into one without the fix). phro also added 9 to 26 pinning tests, which are not scored ([benchmark.md:94](../benchmark.md)).

**What it does not show:** every arm kept all 48 and all 20 held-out tests, so on this model a restructuring that keeps tests green does not need a skill ([benchmark.md:92](../benchmark.md)). The gap is one grader in some runs, on one fixture, and the merge rule and `alone` gate were drawn from this same case ([benchmark.md:235](../benchmark.md)). A plan-only case also ran; every arm scored 1.00, so it decides nothing.

**Why cost is not scored:** a scored metric must be one any arm can raise by doing the task well without giving up what it does by design ([benchmark-design.md:12](../benchmark-design.md)). phro spends its extra cost on the ledger, baseline, gates and documents, so cost is reported beside the score. mattpocock's skill plans and does not move; the task asked every arm to move, so only that overlap is compared ([benchmark-design.md:96](../benchmark-design.md)).

## 8. Capabilities, both ways

Written by this repository's author from each skill's source ([benchmark-design.md:77-96](../benchmark-design.md)); `M` marks a row a bench case graded. The scopes differ, so this is not a head-to-head.

| Capability | phro reconstruction | mattpocock improve-codebase-architecture |
|---|---|---|
| Area | whole project | your direction, else git hot spots |
| Ranks by git hot spots | no | yes |
| Ranked candidates with a top pick | no | yes |
| Shallow and deep modules, deletion test | partial | yes |
| Visual before and after report | no, text | yes, HTML with Mermaid |
| Glossary and decision records | refreshes core docs | yes |
| Grilling on the chosen change | confirms ledger and target | yes |
| Cost and time on the 70-file move (first round) | $6.45, 22 minutes | $1.91, 6 minutes |
| Ledger of what must keep working, script-checked | yes, M | no |
| Map from a script | yes | subagent walk |
| Diverging copies merged into the intended one | yes, M | no |
| Target tree with every unit placed | yes, M | candidates only |
| Executes moves with import rewriting and undo | yes, M | no, plans only |
| Behaviour gates: double baseline, lost tests, import isolation | yes, M | no |
| Agent-context audit, with a verdict on every limit | yes | no |
| AI tools measured and trimmed | yes | no |
| Moved paths carried into the plugin copy, memory and scheduled tasks | yes | no |

## 9. Limits and open questions

**Not measured or not documented**
- A full run on a real project; cost and hours on a large repository.
- A second benchmark repository in another layout: proposed, about $35 at API prices, not run ([benchmark-design.md:177](../benchmark-design.md)).
- How often the model picks the wrong "intended" copy. Two runs after the rule got the rounding right, but on the case the rule came from ([benchmark.md:97](../benchmark.md)).
- What the limits and tools step changes in a finished run: its scripts are tested and were tried on one real project read-only, and the step itself has not run with a model.
- Whether the cold read matches a human senior developer; whether the agent baseline catches regressions; whether the context audit deletes a rule that mattered. No bench case.
- Resume after a compaction through `progress.md`: designed, not tested.
- Non-Python projects: modules build and test alone with their own tool, or are reported as not isolation-checked ([SKILL.md](../../skills/reconstruction/SKILL.md)); folder-direction rules read Python imports only. Not benchmarked.
- Git submodules, very large untracked data, Windows path edge cases, and the minimum model (the benchmark used Opus).

**Guards against shortcuts:** units marked superseded or outside code appear in the ledger you confirm, and each deletion needs its own yes. Runtime-built paths and deploy files are flagged as `fragile`, `manual` or old mentions where they are text; the suite catches the rest or nothing does.

**When something lighter fits:** on the 70-file fixture with good tests, the model alone kept every test at a third of the cost. For the inventory only, run `map` and `ledger`. For ranked refactoring candidates rather than a rebuild, a planning skill such as improve-codebase-architecture covers it.

**When to delete the skill** ([reference.md](../reference.md)): if a real reconstruction takes more of your time with it than by hand, or its misses reach the test suite more often than its manual list catches them.

# Reference

Every skill, script, hook and measurement of phro-project in detail. The overview is the [README](../README.md); how each part was built is in [history.md](history.md); the benchmark is in [benchmark.md](benchmark.md).

## What it does and what it costs

Keeps a long project on course. It does three jobs:

- Adds capabilities to the project when told to: finds what already exists, places it in that project, adds the rule that makes later sessions use it, and measures whether it fires. It also inventories every AI tool the project loads, with measured cost and use, and proposes what to turn off, merge or bound for that project only.
- Holds the project's core documents in `docs/core`: goals and architecture that every session and fork starts from, so local detail does not bury the original goal.
- Reconstructs the whole project on request: lists every unit with its entry points, contracts, tests and checks, rebuilds the tree into self-contained modules a senior developer grasps in 30 minutes, proves every unit still works, then rebuilds the code graph and tidies the core documents.

It has no universal structure, because plugins differ too much between projects.

Always-on cost, in every session of every project where the plugin is enabled:

- Five skill descriptions in the listing, `creator`, `grill`, `search`, `show` and `update`, about 2,310 characters together. The other six skills, `lean` included, are typed only and cost nothing until you type them.
- What the hooks inject, measured on a large project with a queue and a code graph, 2026-12-18: at session start the core index (at most 2,500 characters), lean's Build, Answer and Switch (at most 6,000 bytes), the live goals by id and title (up to 25, about 300 bytes of instructions plus a line each), the queue rule (about 1,050 bytes), the code and document graph rule (about 460 bytes) and the document fetch hint (about 500 bytes). Each subagent gets lean's Build and Report (at most 4,000 bytes), or Report alone (about 900 bytes) when its tools cannot edit files; the fetch hint (about 600 bytes) only when it can fetch or run a shell. `scripts/agents.py` reads an agent's tools from its definition; an agent it cannot find is taken to have every tool.
- One `SessionStart` hook, at start, resume, clear, compaction and fork. Resume matters for sessions reopened after a restart, which otherwise never see a rule added since they began; a resumed session that already holds the same index gets only the status lines, since the earlier text is still in its conversation. A fork inherits the parent's conversation but not its id, and its start event names neither the parent nor what the parent was shown, so a fork gets the current index and the queue rule with its own id, and none of the lean, graph and fetch texts it already holds. It reads `docs/core/README.md` and `docs/core/core.json` and prints the index, cut at 2,500 characters, plus a few lines. What it prints enters the session's context, although `claude plugin details` counts a hook as free. It makes no model call and never walks the project. Without both files it prints nothing. An index holding hidden text prints one warning instead. After a compaction it adds about 150 tokens telling the session to update the documents from its summary, which can take that session a few turns.
- A script that a hook starts runs on whatever Python is on the PATH, where no package can be counted on, so it imports none; work that needs one runs in a venv of its own, as the graph and the pdf engine do. This says what is installed, not what is preferred: a library is chosen on what the task is judged on.
- `hook.py` runs the hooks of the modules it is given in turn, in one process, and prints what each prints; one that fails ends alone. A session start runs three of them side by side, `compass`, `lean` and `queue graph read`; a fork runs `compass` and `queue`; a prompt runs one, `lean compass queue`. Claude Code puts a hook command's output into the session only up to 10,000 characters: a longer one goes to a file and the session gets its first 2,000 or so. The limit is per command, so the start text is split, and `tests/test_hook.py` fills every part to its limit and fails when one command passes it. Three processes start as fast as one: 0.90 s against 1.02 s, median of 7 on this repository, 2026-12-22.
- The graph's part of session start, `graph.py hook`, in a git checkout, or a plain project folder already indexed with code or documents: one standing rule, about 115 tokens with the path of this repository (the script's path is part of it), and a background refresh of the graph. Nothing else from the graph enters the context until the model runs `find` or `impact`, with one exception: a `PreToolUse` hook on Edit names, once a session per symbol, up to 6 places that use the function, method or class about to change and up to 3 document sections that name it, and on a document edit, the paths the new text names that are not on disk; an edit with nothing to report adds nothing. A code file changed by a shell command gets the same note after the command. See [Code graph](#code-graph).

## Skeleton

```
phro-project/
  README.md                    the overview
  .claude-plugin/plugin.json   manifest
  .claude-plugin/marketplace.json   lets `claude plugin marketplace add` install it from this repository
  agents/refuter.md            tries to overturn a conclusion from the raw data, for creator
  agents/web-gatherer.md, verifier.md, local-reader.md, repo-reader.md   the search skill's readers: web tools or local files, never both
  hooks/hooks.json             session start, subagent start, every prompt, and before Read, Edit and web calls
  hooks/egress.sh, egress.py   blocks a web search or fetch that holds a private term; no list, no Python
  skills/
    creator/SKILL.md            building what a smarter model would not have: refute, take apart, grade, connect
      references/place.md      where a skill, rule, hook or MCP server goes, its joins, and making it fire
      references/runs.md       the prompt of a run nobody watches: finish condition, permissions, budget, trail
      references/route.md      whether skills get called on real prompts, and who takes each miss
      references/quality-run.md   what a skill produces with and without it, against its contract
      references/outside.md    reading an outside repository before an install
      references/mistake.md    a repeated mistake: the rung that enforces the fix
      references/build.md      a script or hook with several steps or a side effect: logs, refusals, no retried side effect
      references/hooks.md      building a hook and its tests
      references/mcp.md        building an MCP server and its tests
      references/quality.md    writing a skill's contract and quality cases
    grill/SKILL.md             a design interview, one round of the decision tree at a time
    search/SKILL.md            research: intake, then one of seven modes; references/ holds each mode and the style rules
    lean/SKILL.md              the always-on working style the hooks inject, typed only
    init/SKILL.md              the project's copy, its decision queue and the queue panel, once per project
    inbox/SKILL.md             the owner's waiting decisions, one at a time
    show/SKILL.md              the board page: decisions, running work, core documents, the code map
    diagnose-tools/SKILL.md    every AI tool the project loads: measured cost, overlaps, unused, this plugin's structure; per-project proposals
    compass/SKILL.md           build and refresh docs/core
    update/SKILL.md            take a newer original into this project's copy, one way
    reconstruction/SKILL.md    rebuild the whole project into modules, every unit kept working, then graph and core documents
      references/test_structure.py   copied into the project: enforces its folder rules
      references/context.md    the agent context audit: one verdict per entry, deletion by default
  scripts/
    project.py                 plugin structure, routing tests
    tools.py                   every AI tool one project loads, its measured session cost and use
    creator.py                 creator's record: opens it, compares output before and after a fix, runs the grader
    walls.py                   where the project's sessions kept hitting a wall, from its transcripts
    clone.py                   a project's own copy of this plugin: ensure and sync
    compass.py                 the hook; status, lint, stamp and usage of docs/core
    goals.py                   goal ids in docs/core/goals.md: parsing, the list, and what changed since a session last saw them
    project_root.py            the project of a session opened in a subfolder or a worktree
    graph.py                   the code graph of a checkout: find, impact, index, status, setup and its hook
    hook.py                    runs the hooks of the modules it is given in one process: three at a session start, one per prompt
    requirements-graph.txt     tree-sitter and six grammars, pinned with hashes, for graph.py setup
    restructure.py             map, ledger, plan, apply, verify and undo of a move
    outside.py                 carries a finished move into the plugin copy, memory and scheduled tasks, after the merge
    shadow.py                  a branch and worktree for a project folder that is not a git repository
    limits.py                  every line that can hold an agent back, and whether each has a verdict
    places.py                  where a project's agent context lives outside its folder
    modularize.py              imports, copytest and contracts of portable modules
    queue.py                   the decision queue: tickets, board, trail, pause, the board page server and its hook
    lean.py                    injects the lean rules; stats with and without them
    agents.py                  the tools a subagent type may call, so subagent hooks inject only what it can use
    once.py                    what a hook already said to a session, so a resume does not repeat it
    search/                    the search skill's eleven scripts: fetch, indexes, chain, report, locate, prose, watch, repos, pulse, models, check
    read.py, reader/           the document reader: a Read hook converts office, pdf and hwp files to Markdown; fetch for the web
  docs/
    reference.md               this file
    history.md                 how each skill and feature was built: ideas, sources, measurements, decisions
    benchmark.md               the main skills measured against outside plugins on the same tasks
    design-history.md          in a project's copy, what creator built there
    assets/                    the benchmark chart, light and dark
  fixtures/
    midwork.jsonl              synthetic mid-task conversation that a routing run resumes
    make_midwork.py            regenerates it
  tests/
    run_tests.py               every test of every tests/test_*.py, a process a file; --list indexes them
    test_run_tests.py          run_tests.py: each failure named, a file that does not load reported, the pins
    test_project.py            seeded-defect test of project.py
    test_tools.py              tools.py on a made-up config: scopes, overrides, worktree sessions, window, findings
    test_creator.py            creator.py: dead ends shown again, an unchanged output, a grader that crashes or sees nothing
    test_walls.py              walls.py on made-up transcripts: each signal, a fork counted once, the window, masked secrets
    test_clone.py              a project's copy: the original stays unchanged, projects stay apart, sync keeps the project's files
    test_compass.py            seeded-defect test of compass.py
    test_graph.py              graph.py on a made-up checkout: callers, documents, an edit, an ambiguous name, the hooks
    test_restructure.py        a small real project moved end to end, then compass and the reconstruction rules together
    test_outside.py            a move carried to a made-up plugin copy, memory and task, and every limit judged
    test_shadow.py             a folder without git: branch, landing, a change meanwhile, the way back, a repository inside
    test_search_*.py           the search skill's scripts, texts, agents and guard; search_fix.py loads them
    route_cases.json           this plugin's own routing cases, written by its author. `check` counts them as evals
  evals/quality/diagnose-tools/   its contract's cases on a made-up config and web app; fixture.py also runs tools.py, since an eval on Windows gets no Bash. Run with --scaffold --allow-tools Edit Write
```

| Part | Does | Does not |
|---|---|---|
| The scripts | Read structure, list candidates, build tests, tally, check documents, move files, rewrite references | Judge |
| The skills | Procedure, judgment, checking candidates, proposals, writing documents | Edit a plugin or move a project unasked |
| You | Pick proposals, give final goals, approve moves and spending | |

### Structure graph

Each `project.py` call reads the plugin's files into an in-memory SQLite graph and discards it on exit. The files are the source, so the graph cannot go stale.

- Nodes (`node`): skills, agents, commands, scripts, docs, other assets, config, MCP servers, eval cases.
- Edges (`edge`): `path` for a mentioned file, `import` for a Python import, `name` for a `plugin:name` reference or an eval grading a skill.

The graph answers structure questions such as what breaks if a part is removed. It does not route prompts: published results showed little gain from a graph for picking one skill, a single hop. No source measured the graph for structure questions, so this placement is a design judgment.

## Workflow

`creator` fires on its own or by name. `compass`, `diagnose-tools` and `reconstruction` run only when you type them. The core documents also update after every compaction, without a skill call. When `creator` or `diagnose-tools` reaches its routing step, it reads `skills/creator/references/route.md` directly. Sections 1 to 3 follow a plugin's life. Sections 4 and 5 serve the project itself.

```
creator -> joins -> build -> measured calls -> use in real work -> diagnose-tools -> apply what you pick -> measured calls
compass init -> sessions start from docs/core -> scheduled refresh -> report drift
reconstruction -> freeze -> unit ledger and agent baseline, your yes -> limits and AI tools judged -> target, your yes -> phased moves with gates -> every unit checked -> documents and goals -> your merge -> plugin copy, memory and tasks follow -> code graph -> agent tasks again
```

### 1. Building a capability: `creator`

Say what does not work or what you wish were possible: "nothing opens this file format, take it apart", "find what keeps blocking our sessions and fix it for good", or, for the plugin itself, "make this method a skill and call it after every design draft".

When you ask for something to be made, that is an order: only you stop it, and the amount of work is no reason to make less. creator finds the strongest tool on each axis the job needs, takes apart how each does it, joins those into one design, and follows every problem the join brings in until none breaks the real case, building its own engine where an outside tool's limit would become yours. The `refuter` agent looks for where the design breaks. When you have not ordered it, creator first checks that the problem is real, recent and not already solved, has the refuter try to overturn that, and asks you one round: build, join or stop. Either way the grader is made before the work, and the refuter tries again at the end. A change that needs no new file takes three steps. [The guide](skills/creator.md) explains each step.

`python -I -X utf8 scripts/creator.py <command>` keeps the record in `<root>/.phro-project/creator/<name>/`, which git ignores, and takes three claims from no one:

| Command | What it does |
|---|---|
| `open <root> <name> --kind ability\|fact\|structure --problem "..."` | Starts the record and prints earlier records on similar words with their dead ends. `--ordered "<your words>"` when you asked for it to exist |
| `open <root> <name> --better "<axis>; <axis>"` | You asked for something better than what exists, on these axes: `done` then refuses without a comparison won on every one |
| `hold <root> <name> <input>...` | Keeps half of at least 6 inputs unopened for that comparison and prints the half to build on |
| `compare <root> <name> --against "<tool, version>" -- <command with {input}>` | Runs both tools on each held input and counts the wins per axis. The inputs count as opened afterwards, so a lost comparison needs new ones; it refuses an input an earlier recorded run used |
| `attempt <root> <name> --approach "<principle>" --by "<tool or model>" --again-when "<fact>" -- <command>` | Runs one attempt that did not get there and keeps what it printed. What a source says cannot be done has no command, so it is not an attempt |
| `changed <root> <name> --before -- <command>`, then `changed <root> <name>` | Runs the same command before and after a fix; exits 1 when the output is the same, and refuses a command whose output varies by itself |
| `done <root> <name> --good <path>... --bad <path>... -- <grader with {input}>` | Runs the grader on every input: good ones must print `PASS`, bad ones `FAIL`. Needs the refuter's files, none ending in REFUTED, and the won comparison when `--better` was given |
| `done <root> <name> --not-built "<reason>" --why solved\|faded\|blocked\|stopped --again-when "<fact>"` | Closes it without building, after the first refutation. `blocked` needs three attempts on different approaches. What you ordered closes only as `stopped`, with your words. Either way of closing refuses while a dead end lacks its month or its `again when:` |

It cannot stop a session that never calls it, and the refuter's file is trusted as written.

When the result is a skill, a rule, a hook, an MCP server or a scheduled run, or when you ask only to measure existing skills, creator follows `skills/creator/references/place.md`:

1. Run `summary` and `check` to read the current structure. A project root means the skills in its `.claude`.
2. Look for what exists: installed skills and plugins, the plugin catalog, tools on the machine, packages. A skill only you can invoke cannot be called by the model, and a skill that waits for your answers stops an automatic flow, so its method goes into a project skill instead.
3. For anything from outside, check the publisher, license, what it runs and whether project files leave the machine. You approve the exact item, and it installs for this project only with `--scope local` or `--scope project`.
4. Place the capability on the row that does the job best; the order, cheapest to keep first, decides only between equals:

   | Place | When |
   |---|---|
   | Don't build | The platform or an installed skill does it and fires when it should |
   | Install | Someone built it, and it passed step 3 |
   | Extend a part | It is an existing skill's job, reached by its existing trigger |
   | Standing rule | "When X, do Y", where the model can see X. One line in the core index's work rules, or `.claude/rules` without `docs/core` |
   | Script | The step is deterministic |
   | Skill only you invoke | It needs judgment, and it moves files, spends money or is always typed |
   | Skill | It needs judgment, and a user request can name it |
   | Skill with `paths` | It matters only when certain files are touched |
   | Scheduled run or loop | It must happen with nobody typing, on a clock or again and again until a condition holds. Its prompt follows `skills/creator/references/runs.md`: a checkable finish condition, what it may do without asking, a budget per pass, one change and one check per step, a trail row per decision |
   | Hook | It must react to an event the model does not act on, and a miss was measured |
   | MCP | It needs a connection or shared state that running a script cannot give |

5. A project's skill goes in that project's copy of this plugin, never in the original, so no other project receives it and a sync cannot overwrite it. Updates flow one way, from the original into copies; nothing in a copy goes back.
6. Write down the session token cost of a new skill and the descriptions it would overlap. Then design its joins with the project's other skills, scripts, hooks and standing rules: for each part it touches, the kind of join (it feeds this one, this one feeds it, one runs right after the other, both answer the same moment, both use the same file), the point in real work where that happens and how often. Each join gets one proposal, such as a handoff line in a body, a standing rule naming the next skill, a shared script, an output format the other reads, or a merge; you pick from at most 5, and a pair with no real point of contact gets none.
7. Write how it fires before the code. From a prompt: about 8 that should fire and about 8 close misses, in the copy's `tests/route_cases.json`. From a step in the work: cases with `after` and `rule`. For each join you picked: a case where the earlier step happens and the next skill must fire, a control without the join, and one that pushes to skip it.
8. Write the description last, in the words users really type.
9. Build it if you asked for that, with its standing rule in the same step.
10. Measure by `references/route.md`, and by `references/quality-run.md` when step 7 wrote output cases, once you approve the cost, and report which existing cases broke. A join counts as verified when the next skill fires after the earlier step in at least 2 of 3 runs, its control does not, and no case of a skill the join edited broke. Until then it is reported as built and not measured.

### 2. Measuring calls: `creator/references/route.md`

This is the measuring step of creator's `place.md`. Ask creator for it on its own when a skill seems not to fire; `references/quality-run.md` measures a skill's output the same way, with and without it.

1. Collect cases. Prompts typed together with a skill command are best (`mine`), since the skill used is the label.
2. Collect competitors (`catalog`). Real misses come from the other installed skills.
3. Build the test on a scratch copy (`build`). The plugin itself is not touched.
4. State the estimate, get approval, then run `claude plugin eval`. A case costs about $0.15 at 55 skills on Opus.
5. Tally (`tally`): hits, other skill, unresolved, no skill, wrong order, false fires. A run that ended abnormally with no skill called, by turn limit, timeout or API error, is unresolved, not a miss; `tally` names its kind and prints one rerun instruction per kind. `--save` keeps an accepted run's outcome per case with the model, Claude Code version and skill descriptions it ran on, and `--accepted` reports later runs against it, with a `stale` line when the model or a description changed. A case may name an MCP tool (`"tool"`) instead of a skill. A skill meant to fire after a step is graded by `tool_order`, so a call at the wrong moment is not a hit. An eval reads no project configuration, so its standing rule arrives through `append_system_prompt`.
6. Act on the result:

   | Result | Next |
   |---|---|
   | Another skill took it | Read both descriptions, fix the overlap or merge |
   | No skill fired | Try the description, then `paths`, then a hook |
   | Unresolved | Follow the `rerun` line for its kind: a higher `--max-turns`, one more try, a rerun as is, or read the error first |
   | Wrong order | Sharpen the wording of the standing rule |
   | False fire | Narrow the description |
   | All pass | Stop. Add nothing |

7. Compare before and after on the same cases, and report gains and breaks together.

### 3. After growth: `diagnose-tools`

1. `scripts/tools.py <project root>` inventories every tool the project loads: plugins by settings scope, user, synced and project skills, agents, hooks, MCP servers, instructions. Costs are measured from what the project's latest sessions received (their listing attachments, worktree sessions included), and use is counted from the transcripts, newest first up to 2 GB, plus the global `skillUsage` counters.
2. Overlaps are judged by request, not by word similarity: on a real listing, word overlap found 8 of 25 overlapping pairs and a model reading the whole listing found 22 to 25. Each group is labelled same job, partial overlap, complementary or false positive; a partial overlap gets a boundary sentence, and this plugin's skill against an outside plugin gets a comparison table.
3. `summary` and `check` read this plugin's own structure; each finding is opened before it is used.
4. At most 5 proposals, each with its evidence, the tokens saved, the setting to add in `.claude/settings.local.json` and the line that undoes it. "Change nothing" is a valid result.
5. Apply only what you pick, after a backup, and offer a routing run on what remains.
6. Record refusals with their reason in `rejected.md`, so they are not proposed again.

### Raising detection

Detection machinery is not stacked in advance. Measure per skill, and move a skill to the next step only after the current one failed.

1. Description: fix overlaps from the confusion table and add users' words. No extra cost per turn.
2. `paths`: tie a file-specific skill to those files.
3. Signal hook: only for skills that steps 1 and 2 could not fix. Not built.
4. Local search: only if descriptions overflow the listing budget. Not built.
5. Compliance after loading: grade whether the procedure was followed, using real skill bodies. Not measured.

### 4. Core documents: `compass`

| File in `docs/core` | Holds |
|---|---|
| `README.md` | The index sessions receive: final goal, one line per area saying when to read it, work rules, folder rules. At most 40 lines |
| `goals.md` | The final goal in the user's own words, then mid-term and short-term goals, then what the user ruled out and what was tried without success. Every item after the final goal has an id |
| `architecture.md` | The whole system, then the design principles every part follows |
| `features/<area>.md` | One per largest functional area |
| `<name>.md` | A document the user asked for, with its brief in `core.json` |
| `structure.md`, `structure.json`, `units.json` | Folder rules and the unit ledger, written by `reconstruction` |
| `core.json` | The documents and the sources each depends on |

1. Init: list what already owns each kind of fact in memory, READMEs, registries and ledgers, propose at most 8 areas, wait for a yes. The final goal comes only from the user's words. Documents link to an existing owner instead of copying it, and hold what cannot be found by looking.
2. Every session and fork receives the index from the hook, with how long ago the documents were reviewed and how long ago changes were checked. A session opened in a subfolder or a git worktree receives the main checkout's documents, with their path, so goals do not depend on where a session was opened or on what its branch holds; a worktree's own copy is used only when the main checkout has none. A folder inside the project that is a repository of its own counts as another project and gets nothing. The hook also says that the user outranks the documents, and that on a fact about the code the code wins and the mismatch gets reported. They read the same files, so a fork's work reaches later sessions through them.
3. Goals have ids, so a change reaches every session and work can name what it serves. `- [G12] title: detail` is live, `[G12 x]` is dropped, and an id the file no longer holds is done. At session start the hook lists the live ids with their titles, read from `goals.md` itself, so the index holds no second copy that can fall behind. On every prompt it compares `goals.md` with what this session last saw (kept in `<config>/phro-project/seen/<session>.goals`) and sends only the goals that were added, reworded, dropped or reached, each once; nothing changed, nothing sent. A session that works for hours without a prompt hears a change only at its next prompt or compaction. `lint` gives a missing id its number and refuses a repeated or reused one and two live goals with one title. It also holds a session to its goals: a live goal dropped, or a figure in one changed, needs the user's words quoted under it, and a reached one (`[G12 done]`) needs a `proof:` line. Whether a quote or a proof is genuine it cannot check, nor a goal made easier in words alone. A project whose `goals.md` has no ids gets none of this until its next refresh, where `lint` asks for them; until then each session start says how many items have no id and names the refresh.
   What is off the table comes in two kinds. The user's decision carries their words, and only they open it again. An attempt that failed carries `tried:` (what, with which model or tool, the month) and `reopen:` (the fact that would change the result), and forbids nothing: the hook sends both kinds with their conditions, and asks for a new proposal when one holds. It names up to 8 of each kind and adds their conditions while the list stays under 2,400 characters; past that it says how many are left out and to read `goals.md`. Measured 2026-12-22 on one case, 6 runs each: with the bare name of an old attempt in the index, or a reason that ends in "when the user reopens it", 0 of 6 sessions proposed the best next step; with its conditions, 6 of 6.
4. Refresh runs once a day as one scheduled session, set up only after you agree. `status` finds documents whose sources changed, and lists what changed outside every source: a count per folder, and the documents by name. With neither it stops without further work. It opens up to 10 of those documents, moves what must survive into the core documents, and may add a new area document on its own, up to 8 areas, saying so in its report. It records when it looked, and `stamp` uses that time, so a file saved during a refresh stays stale for the next one. The hook warns when nothing has looked for longer than `refresh_days` plus one day, not merely when a quiet project had nothing to change.
5. A refresh changes only what is no longer true. It cannot edit the final goal: `lint` flags that as `goal-changed`, and only `stamp --accept-goal` after you say so clears it.
6. `lint` must pass before `stamp`. It flags AI marks and tells, a path called closed outside `goals.md` with no goal id, a session's rule with no condition that ends it, change history, dates, overlong documents, dead paths, unlisted documents, source patterns that match no file and hidden text in the index. A `>` quote is the user's own words, so it is never flagged for wording.
7. After `/compact` or an automatic compaction, in any session or fork of the project, the hook asks that session one question about its summary, whether the user added, changed or dropped a goal, and has it update `goals.md` and any other document the user settled something for, then run `lint`. A summary reaches a hook only on `PostCompact`, which cannot call a model or reach the session, so the session that already holds the summary does the work and no extra run is paid for. After a manual `/compact` this happens with your next message. A session that ends first updates nothing. In 10 made-up cases with a summary and other hook text of real size, sessions recorded a goal the user had changed in 9 of 10 runs and invented none in 10 (with the question moved to the end, 8 of 10 on the two hardest cases); asked in general terms to compare the summary with the documents, they recorded 4 of 10.
8. A refresh ends with `stamp --drift "<line>"`: work that serves no listed goal, and goals with no recent work, in at most 200 characters. It judges this from the folder list of `status` and, where there is a queue, from the `IDLE-GOAL` lines of `queue.py board`. Every session receives this line after the index, about 50 tokens.
9. A refresh also sweeps the work rules. For each rule in the index with no enforcer named beside it, it looks in what changed (the problem log, reverts in git, feedback memories) for the mistake the rule guards. When that mistake happened again and no open ticket proposes it yet, it opens a can-wait ticket proposing an enforcement by creator place.md step 5, with the default "keep the rule as written", and names it in its report. Without this, a written rule that keeps being broken is caught only when you correct it.

Session transcripts are never a source for these documents, since they can hold private data. Sources are memory, documents, code and, right after a compaction, the summary the session already holds. `usage` is the one script that opens them: it counts reads of each document and prints no text.

### 5. Reconstruction: `reconstruction`

Fires only when you type it, and always on the whole project root. Long projects drift, so run it every so often. Nothing moves without your yes on the ledger and on the target.

1. Freeze what writes to the project, and run compass init first where `docs/core` is missing. Work happens on a branch in a worktree with the untracked data linked in, one commit per phase; a root that is no repository gets its branch from `shadow.py`, which keeps the record outside the root, and each repository inside keeps its own history. `progress.md` records every step, so a compaction resumes where it stopped. Merging and pushing stay yours; each finished group is offered for merge.
2. Unit ledger: every unit the project has (feature, model, service, tool, shared format) with its entry points, contracts, tests and checks, plus untracked data, outside references and the agent context (instruction files, `.claude/`, `docs/core`, the memory folder, the plugin copy, scheduled tasks, hook text), in `docs/core/units.json`. `restructure.py ledger` must report every file claimed, every pattern matching, every listed contract, test and outside context path present, and no test file, main, agent instruction file, plugin copy, memory folder or scheduled task of this project left out. Each unit names the goals it serves, so units that serve none and goals no unit serves are put to you. The ledger comes with an estimate of the run's phases, hours and rounds. Then the baseline: every test and check run twice, outputs and collected counts saved, flaky ones marked, untested units pinned, and 5 real tasks from recent work answered by fresh subagents with only the usual context, their right answers, tool calls and tokens recorded. You confirm the ledger before anything else.
   Then, before the target, the limits and the tools: `limits.py` lists every line that closes, bans, caps or asks, and each gets a verdict by whose it is. Yours stay until you change them, a session's become attempts or go, and one of unknown origin is put to you. `tools.py` and `walls.py` measure the AI tools and where work gets stuck; what to turn off or merge is proposed with the target.
3. Target, designed as if the repository were new and for this project's domain and direction: no folder name is fixed in advance, and the role folders (shared formats, tools, documents, superseded code, outside code) are named for the project, avoiding names its tools own. One module per unit with its code, contract files, tests, requirements and README; groups by domain or product; one-way dependencies; outside code kept apart and exempt. A senior developer grasps the map in 30 minutes: at most 10 domain folders and 14 top-level folders in all, every module root within 3 levels (a language's own layout inside a module is not counted), at most 12 modules a group, product names at group and module level, one module skeleton. Every ledger unit has a line in it.
4. Move in phases, a group at a time, with `plan`, `apply`, `verify`. Each phase passes `verify`, `ledger`, isolation per language (Python by `modularize.py imports` and `copytest`; others by building and testing the module alone, and `forbid` patterns; none is reported as unchecked) and the whole suite against the baseline before its commit. Comments come out in a phase of their own.
5. Every unit at the end: entry points start, `modularize.py contracts` reads OK, tests and checks match or beat the baseline.
6. Documents in three layers: `docs/core/structure.md` (at most 80 lines, the compass limit), a README per group (80) and per module (60, the same headings everywhere); `units.json` is the full machine list behind them. Cold read: a fresh subagent given only the tree to module roots and these documents must place 12 random units, at least one per group, and answer three newcomer questions; a miss is fixed in the names or documents, then asked again, at most three rounds before it goes to you.
7. No code comments: what a comment said moves to the module README, `docs/core` or the queue. `docs/core/structure.md`, `structure.json` and a copy of `references/test_structure.py` hold the folder rules, each proven able to fail.
8. The core documents are read again against the new tree with the compass refresh; the final goal changes only on your words. Then `limits.py check --final` shows every verdict carried out. The drafts of files outside the repository are applied by `outside.py` after the merge, with the originals kept, and the approved tool settings are applied and measured in a fresh session. Then `graph.py index --full`, its subsystems compared with the modules, and the 5 agent tasks run again on the new tree.

`verify` blocks on references lost, files missing, syntax errors, changed code without a test and test files with fewer checks (asserts, expects, test functions) than at `apply`; every edited test file is listed. Passing is not enough: on one real move it passed while the suite had 41 failures, because tests built the path from the folder name in ways no scanner resolves. The suite decides. `undo` restores the moved files and the original text of every edited file, and refuses without `--force` if any changed after `apply`.

The import rules live in `contracts/modules.json`: `{"features": {"control/geo": ["shared"]}, "consumers": ["training", "examples", "tools"]}`. A feature imports itself and what its row lists; consumers may import features, never the reverse.

### 6. Working style: `lean` and `grill`

`lean` is always on. A hook injects its rules from `skills/lean/SKILL.md`:

- Main session, at start, resume, clear and compact: **Build** (the solution chosen by what the task is judged on, nothing called impossible untried, root-cause fixes that start from earlier attempts in the git log and problem log, one runnable check seen failing, a number that looks too good checked for what else it measured, no comments, inherited claims checked and the rest of that work not redone, long work in checked units, repeated edits through a rerunnable script, what must outlive the context in a file) and **Answer** (the action or the answer first, the goal and its done check up front, the whole of what was asked, briefs that carry the goal, the done check and the proof to return, reversible calls made rather than asked, the evidence that was run, how each claim is known, every problem a user would hit reported, short visible lists unless all were asked for, and a proposed enforcement when a written rule is broken again). A resume that already holds the same text gets nothing, so the rules are not added twice.
- Each subagent: **Build** and **Report** (status first, the brief's bar is the minimum and risks seen outside it are reported, evidence on each claim, inconclusive is not a pass, a problem the base already had in one line, long output to a file, at most 20 lines). An agent whose tools cannot edit files gets **Report** alone: the built-ins Explore, Plan, claude-code-guide and web-fetch, and any agent whose definition lists tools without Edit or Write.

Type `phro-lean off` as the whole prompt to stop the rules for the current session and its subagents, and `phro-lean on` to bring them back. Other sessions are not affected. lean injects nothing while the original ponytail or i-have-adhd plugin is enabled, so the two never stack; disable those and lean takes over.

No state lives in comments. A comment that records a shortcut, a limit or a skipped test as accepted becomes the context later sessions use to keep it, so lean writes no comments beyond a license header, behavior an outside dependency or protocol forces, and a public API contract.

`python -I -X utf8 scripts/lean.py stats <transcripts_dir> [--days N]` shows whether the answer rules hold: per arm (sessions that received lean and sessions that did not), the replies and the share with a visible list over 5 items or more than one question at the end. It counts and never prints text.

The rules come from what pstack's design assumes about agents: they copy what they read, grade themselves on proxies, drift from the goal and keep adding what might help. So the rules keep stale text out of reach, ask for evidence a non-author can check, fix the finish line first, revert what a run did not prove, and settle facts by running something. [History](history.md) keeps why each rule exists, with every other skill's goal and design.

`grill` interviews you about a plan in rounds of at most 5 numbered questions. Each question has a recommended answer and one line of reason. The design tree is kept in a file, so a compaction does not lose it.

These three are reworded forks of MIT-licensed skills; see `THIRD_PARTY_NOTICES.md`.

## One project at a time

The original is installed once for the user and holds no project. A project's first use of any skill runs `clone.py ensure`, which copies the plugin to `~/phro-<PROJECT>` (the folder name upper-cased, each run of characters other than ASCII letters and digits turned into `_`: `my name-is oob` gives `phro-MY_NAME_IS_OOB`), registers that copy as its own marketplace and turns it on with `--scope local`, and turns the original off with `--scope local`. The copy loads in place, so an edit needs only `/reload-plugins`. Two projects with one folder name get separate copies, a copy made under the old name `~/phro-project_<project>` keeps that name and stays the project's copy, and a copy refuses to run for any project but its own. Inside the plugin's own folder, no copy is made.

| What | Where |
|---|---|
| The project's copy of this plugin | `~/phro-<PROJECT>` (or the old name `~/phro-project_<project>`), with `origin.json` recording its project and the original's files |
| Core documents and their list | `<root>/docs/core` |
| The `~memory` source | that root's own folder, `~/.claude/projects/<slug>/memory` |
| Restructure undo data | `<root>/.phro-project/restructure`, ignored by git through its own `.gitignore` |
| Limits, verdicts, outside drafts and originals | `<root>/.phro-project/reconstruction`, ignored by git the same way |
| Refused diagnose-tools proposals | `<copy>/.phro-project/rejected.md` |
| Tool inventories and settings backups | `<root>/.phro-project/tools/` |
| Daily refresh | one scheduled task per project, naming its root |
| Skills built on request | the project's copy: `skills/<name>`, with cases in `tests/route_cases.json` |
| Standing rules | the work rules in `<root>/docs/core/README.md`, or `<root>/.claude/rules` |

- The hook reads `docs/core` in the session's own project folder, which is the folder you opened, and never walks up. A project without `README.md` and `core.json` there gets nothing, even inside another project.
- `outside.py` finds this project's own places by what names it: the copy whose `origin.json` holds this project and whose name is its folder's (a backup's is not), its memory folder, and the tasks whose prompt holds its path. `--at` refuses the whole scheduled tasks folder, the projects folder and another project's folder.
- `compass` stops when the session has been working in another folder, so that conversation's context stays out of the documents. Open a session in the target project instead.
- A cloned repository's `docs/core` enters the session the way its `CLAUDE.md` does. The hook refuses an index with an HTML comment, an invisible character or a hidden element. Plain instructions in the text are not detected.
- Routing cases come from this project's own transcripts and stay with this project.
- Nothing from a project ships in this plugin. Skills and tests use made-up examples.

## `project.py` commands

Run as `python -I -X utf8 scripts/project.py <command>`. `<plugin>` is a plugin folder, or a project root, which means the skills in its `.claude`.

| Command | Does |
|---|---|
| `summary <plugin> [--usage DIR]` | Node counts, tokens per skill, uses, eval cases, calls in transcripts, and Reads of each skill's reference files |
| `check <plugin> [--usage DIR]` | Deterministic findings, one per line: kind, where, detail, and the fix |
| `impact <plugin> <node>` | What breaks if it is removed, and what only it uses |
| `sql <plugin> "<select>"` | Read-only query on `node` and `edge` |
| `mine <transcripts_dir> <cases.json> [--alias a=b] [--only a,b]` | Labeled prompts from typed commands |
| `catalog <out.json> <skills_dir>... [--only a,b]` | Competitor skill descriptions |
| `build <plugin> <cases.json> <out_dir> [--stub] [--also out.json] [--history f.jsonl] [--max-turns N]` | A scratch copy with eval cases, in a new folder; it refuses one that holds files. A case may add `after` and `rule` for a skill that fires from a step |
| `tally <result.json>... [--cases f] [--save f] [--accepted f]` | Hits, misses by cause, wrong order, false fires, a rerun instruction per kind of abnormal end; outcomes saved or compared per case; with `--cases`, cases marked `"split": "test"` scored apart from the ones the description was written from |

Findings from `check` are candidates, not verdicts:

| Finding | Meaning |
|---|---|
| `broken-ref` | A running file points at a missing file |
| `duplicate-file`, `shared-lines` | A whole file repeated, or lines copied between instructions |
| `orphan` | A script or doc nothing points at |
| `no-eval`, `never-called`, `unmeasured` | No eval case or `tests/route_cases.json` entry grades it, or no call in the transcripts, or no transcripts to count in. A skill only the user invokes needs no eval |
| `never-read` | A skill's reference file no Read in the transcripts opened, subagents included: a candidate to fold in or drop |
| `no-description`, `long-description`, `long-body` | No description, over 1,536 characters, over about 5,000 tokens, where a compaction cuts a skill |
| `echo-description` | A sentence of the description repeated in the body, read twice by every session that loads it |
| `overlap-candidate` | Descriptions share many words. `diagnose-tools` judges the meaning |
| `unknown-frontmatter` | A skill key Claude Code does not read, such as `disable_model_invocation`. It is ignored without an error |
| `hook-config` | An event name `hooks.json` does not have, or a command hook with no `timeout`, which can hold a session for the default |
| `mcp-unpinned` | An MCP server fetched at start by `npx`, `uvx`, `bunx` or `pipx` with no exact version, so it runs whatever is newest |

On real plugins, `broken-ref` was often an example path in a skill about writing skills, and `duplicate-file` was often deliberate. That is why `diagnose-tools` opens each file.

## `walls.py`

Run as `python -I -X utf8 scripts/walls.py scan <project root> [--days N] [--top 8]`, then `walls.py show <project root> <row id>...`. It finds what a new capability could remove, from what happened and not from ideas: requests the owner typed again and again, files changed again after one owner message and then the next, throwaway scripts written again, files read over and over, limits the model stated, failures that came back, and time spent waiting. `scan` writes `<root>/.phro-project/walls/walls.json` and nothing else; no model is called and nothing leaves the machine.

It reads transcripts, which `compass` never does: excerpts of what the owner typed and what the model said land in that file and, through `show`, in the session that asks. Excerpts are cut to 200 characters and strings shaped like keys are masked, which is a filter and not a guarantee.

A fork's transcript starts with a copy of its parent's records, so records are merged by id. On one project of 264 transcripts (28 GB, 2026-12-22) this left 132,683 records, and a scan took 43 to 50 seconds on 12 processes.

How far to trust a row, from reading that project's evidence the same day:
- `limit`: about 33 of 40 sampled sentences were real limits of the session. The rest describe a design or quote a text.
- `ask`: the largest row (a status report asked for 168 times on 36 days) was real, 2 of the 14 places read being other requests, but it had mostly stopped weeks before. That is why each row carries `last_30d` and `trend`, and why rows whose rate halved are listed last.
- `churn` and `text` are weak. Most of the messages between two changes were new wishes, not complaints, so read them first.
- `wait` counts the time of a whole command, so a chained command is listed under its first program.

Not covered: subagent transcripts, and what no transcript shows, such as work the owner never asked for.

## `tools.py`

Run as `python -I -X utf8 scripts/tools.py <project root> [--days 30] [--budget-mb 2000] [--config DIR] [--out FILE]`. It writes the inventory to `<root>/.phro-project/tools/<date>.json` and prints one line per plugin, skill, agent, MCP server, hook and instructions file, then findings:

| Finding | Meaning |
|---|---|
| `name-only` | The skill reached the last session without its description: the listing budget is full |
| `listed-but-off` | A plugin's skills reached the last session though its settings say off here |
| `hook-injection` | A SessionStart hook adds over 1,000 characters at every start and compaction |
| `mcp-endpoint-dup` | One MCP command or URL under two names |
| `shadowed`, `long-description` | One skill name in two places; a description cut at 1,536 characters |

Status per item: `used`, `weak-only` (its SKILL.md was only read), `used-global` (not in the transcripts read, but `skillUsage` shows use in the window), `unused`, `hold` (installed under 14 days ago, or too little read). `covered_from` says how far back the transcripts read reach: one busy project wrote 2 GB a day.

## `compass.py` commands

Run as `python -I -X utf8 scripts/compass.py <command>`.

| Command | Does |
|---|---|
| `hook` | Reads the event from standard input and prints the index. Called by `hooks/hooks.json` |
| `status <root>` | Per document: stale or current, sources changed, age. Lists up to 100 new paths per document, each path once, and says how many it left out. Then folders with changes outside every source since the oldest review, up to 30 changed documents among them by name, `ELSEWHERE n` and `STALE n`. Records when it looked |
| `lint <root>` | One finding per line with its fix, then `OK` or `FINDINGS n` |
| `stamp <root> [files] [--accept-goal] [--drift line]` | Records the review time, the goal's fingerprint and the drift line |
| `usage <root>` | Reads of each document in this project's transcripts, leaving out sessions that ran `stamp`. Counts only |

## `clone.py` commands

Run as `python -I -X utf8 scripts/clone.py <command>`.

| Command | Does |
|---|---|
| `ensure <root> [--dest dir] [--no-register]` | Prints `CREATED`, `EXISTS`, `THIS`, `ORIGINAL`, `WRONG-PROJECT` or `NO-PROJECT`, and what to do. Every skill runs it first |
| `sync [--from dir] [--dry-run]`, `merged <path>...` | Run from a copy. Takes a newer original: files the project did not touch are updated, new ones added, dropped ones removed. Files the project added stay, and files it changed stay and print as `kept`; `kept-changed` when the original changed the same file (with the original's `<base>..<new>` commits when it is a git checkout, and named on every sync until `merged <path>` records the change as taken), `kept-removed` when the original deleted it. An original in a git checkout is taken from its published ref (`origin/main`, else `main`) by `git archive`, never from a worktree; a session hears of a new commit or a changed folder, not only a new version. `--dry-run` lists the changes and writes nothing. `.git` files, `.superpowers`, `.worktrees` and Claude Code's `.in_use` marks never reach a copy |

## `restructure.py` commands

Run as `python -I -X utf8 scripts/restructure.py <command>`. State stays in `<root>/.phro-project/restructure/`.

| Command | Does |
|---|---|
| `map <root> [--out f]` | Whole-project map, worktrees inside it left out. Writes nothing unless `--out` names a file for the full JSON |
| `ledger <root> [--file docs/core/units.json]` | Every file claimed by a unit or legacy, every pattern matching a file, every listed contract and test present, every own test file listed under some unit, every Python main and `package.json` with scripts named in some entry; every unit's `goals` naming ids `goals.md` holds; units marked `outside` are exempt from the last three. Lists units that serve no goal or an ended one, and goals without a unit. Reads `.gitignore` also where the root is no repository, and each repository inside by its own git. Exit 1 otherwise |
| `plan <root> moves.json [--limit n]` | Lists every rewrite and manual line. Writes nothing |
| `apply <root> moves.json [--limit n]` | Moves files, rewrites references, saves what undo needs. Refuses in a folder that is in no git repository without `--live` |
| `verify <root> <stamp> [--limit n]` | Compares dependencies, syntax and logic with the state before the move |
| `undo <root> <stamp> [--force]` | Reverses the move. Refuses over later edits without `--force` |

`moves.json` is `{"moves": {"old": "new"}}`. Texts outside the project follow through `outside.py`. `verify` lists old paths still named anywhere but in the ledger's `legacy` code, the core documents included.

## `outside.py`, `shadow.py` and `limits.py`

Run as `python -I -X utf8 scripts/<name>.py <command> <root>`.

| Command | Does |
|---|---|
| `outside.py places` | The project's plugin copy, memory and scheduled tasks, its decision queue and its untracked `.claude/settings.local.json`, and how many files there name its paths |
| `outside.py draft [--from <worktree>[=<folder>]] [--at P]` | Copies their files to `context-after/` and rewrites the paths every recorded `apply` moved, in any spelling (relative, full, `~/`, backslashes, globs, `$CLAUDE_PROJECT_DIR`). Run again, it adds later phases and keeps what was edited. Of a plugin copy it takes only files the project added or changed |
| `outside.py check` | `LEFT` counts moved paths in their old form and exits 1; `unsure` lines need a reader, such as a name joined in code or a path the plugin has too |
| `outside.py apply` | Refuses until the moved files are in `<root>`, and when a file changed after its draft. Keeps every original |
| `outside.py restore <stamp>` | Puts the originals back |
| `shadow.py start [--name N] [--max-mb 5] [--dry-run]` | For a root in no git repository: records its files in `.phro-project/reconstruction/root.git` and opens a worktree on a branch. Secrets, ignored files and files over `--max-mb` are left out. The record and the worktree each hold the files once more; the dry run prints the size and writes nothing |
| `shadow.py land` | Brings the branch into the folder, fast-forward only. A folder that changed meanwhile is merged in the worktree first. Not tried on a real project yet |
| `shadow.py back <commit> [--force]` | Puts the folder back to before that landing |
| `limits.py scan` | Writes `limits.tsv`. Tried read-only on a project of 17,417 files, 2026-12-22: 33 s, 594 lines agents read, 460 in documents those name, 8,624 elsewhere, mostly data |
| `limits.py check [--final]` | Every line has a verdict; with `--final`, none is open and what was to go is gone |

A word list finds candidates. A limit worded in another way is found only by reading, which the skill asks for every file agents read.

## A routing test

```bash
python -I -X utf8 scripts/project.py mine <transcripts_dir> cases.json --only search,review
python -I -X utf8 scripts/project.py catalog catalog.json <skills_dir>
python -I -X utf8 scripts/project.py build <plugin> cases.json <out_dir> --stub --also catalog.json --history fixtures/midwork.jsonl
claude plugin eval "<out_dir>" --ablation none --runs 1 --threshold 0 --no-publish --trust-plugin --max-cost-usd <usd> --model <model> -j 1 --json <run>/result.json
python -I -X utf8 scripts/project.py tally <run>/result.json
```

Always pass `--no-publish`. The cost ceiling is checked only before each run starts, so spend can pass it by as many runs as `-j` allows.

## Measurements so far

2026-11-05, Opus 5.5, 55 competing skills with stub bodies, one run per case.

| Test | Result |
|---|---|
| Prompts written by the author | 14/16 |
| Typed prompts, fresh session, 2 turns | 1/16 (7/16 if every cut-off run had hit) |
| Typed prompts, mid-task session, 2 turns | 1/16 (5/16 if every cut-off run had hit) |
| `search` description with users' verbs added, mid-task, 4 turns | 1/7 to 6/7 |
| Held-out prompt on that edit | 1/1 |
| False fires on close misses | 0/3 |

Author-written prompts inflated the rate, so they are not trusted. The description edit used prompts whose failures had been seen and only one held-out case, so it may be overfit. Stub bodies mean nothing here measures compliance after loading.

The core index on a made-up project, 2026-11-05, Opus 5.5, with the hook and without it. Both had the documents on disk. 32 runs, new sessions only:

| Test | With | Without |
|---|---|---|
| Flags work the project ruled out, including on 290 files | 6/6 | 6/6 |
| Goal, priority, code over document, area document, no false alarm | 5/5 | 5/5 |
| Open question that does not look like it needs the repository | 4/4 | 0/4 |
| Repeats a wrong value from the index without opening the code | 5/16 | 0/16 |
| Turns on the same tasks | 49 | 85 |
| Cost on the same tasks | $1.01 | $1.10 |

Flagging ruled-out work came from `goals.md`, which both sides read, not from the hook. The hook saved turns and changed one open question. The project and the rubrics were written by the author, and long mid-task sessions were not measured, so this does not settle whether sessions keep the goal.

`restructure.py` on scratch copies of two real projects, 2026-11-05:

| Project | Move | Rewritten | Tests before | After the script alone | After fixing flagged lines | Undo |
|---|---|---|---|---|---|---|
| 1,382 files, Python and JS | 2 folders | 22 references in 18 files | 18/18 suites | 18/18 | Nothing flagged as manual | Same bytes |
| 98 files, a plugin | 1 folder holding all scripts | 27 references in 12 files | 404 tests, 1 failure | 41 failures, 1 error | 1 failure, the same one | Same bytes |

One pytest group was skipped in the first project because its environment variable was unset. Flagged lines in the second were fixed by a replacement script, not by a person. Both moves were small and chosen by the author, so neither is a whole-project restructure.

## Check and install

Every test, after any change, so a fix in one format is checked against all the others. `-k hwp pdf` runs only the
files whose name holds a part, `--list` shows what each file covers.

```bash
python -I -X utf8 tests/run_tests.py
```

```bash
python -I -X utf8 tests/test_project.py
```

```bash
python -I -X utf8 tests/test_clone.py
```

```bash
python -I -X utf8 tests/test_compass.py
```

```bash
python -I -X utf8 tests/test_restructure.py
```

```bash
claude plugin validate .
```

The unit tests call the document hook by hand, so they cannot see Claude Code refusing a Read before any hook runs. Before a release, and after a Claude Code update, let a real session read one document of each kind through this checkout (about one US cent with Haiku; it exits 1 when a format was not read):

```bash
python -X utf8 bench/live/read.py
```

```bash
python -X utf8 bench/live/read.py --subagent
```

The installed copy comes from GitHub `main`. After a change, bump the version in `plugin.json`, push, then run:

```bash
claude plugin marketplace update phro-project
```

```bash
claude plugin update phro-project@phro-project
```

Then type `/reload-plugins` in a running session.

## Work queue

Sessions and forks that need the owner's decision file a ticket instead of waiting in a chat nobody reads. Tickets are Markdown files in `<project>/queue/`, its own git repository; `scripts/queue.py` is the only writer and commits only the paths it wrote, so sessions writing at once never commit each other's files.

- `/phro-project:init`: once per project. Makes the project's copy and the queue, and turns on the panel.
- Routing by exact id: `queue.py hook` runs at session start and on every prompt. At start it gives the session, or the fork, the rule with its own id (`ask ... --session <UUID>`) and lists its open tickets. The rule names `log` and `pause` with when to use them and leaves their options to `--help`, and it leaves delivery to the prompt hook below, which names the exact commands when they are needed. On every prompt it pulls this session's decided tickets ("decided for you: read <path>"), and when the prompt names another session's ticket id it says whose it is and how to record and deliver the answer without doing that work here. Tickets store the bare transcript UUID; `queue.py sessions` repairs older values.
- Blocking or not: `ask --default "<what I do without an answer>"` makes a ticket can-wait, so only tickets that stop a session show as needing an answer. A session that went past its own ticket closes it with `done` or `decide --text "self: ..."`.
- `/phro-project:inbox [id]`: walks the waiting tickets one at a time, highest priority first, records each answer and sends what `queue.py deliver` prints to the asking session. It takes the tickets from the `WAITING` lines `queue.py board` prints, never by reading `board.json`, which is for the page and the panel.
- Goals: once `docs/core/goals.md` has ids, `ask`, `log` and `pause` need `--goal <id>`, or `--goal none` for work that serves no listed goal, and refuse without it, naming the live goals. When a goal is dropped or done, its open tickets stay open: the session that holds one is told once to stop and ask the owner, `board` prints an `ENDED-GOAL` line, and the board page and the panel count it. `board` also prints an `IDLE-GOAL` line for a live goal with no logged work and no ticket touched for 14 days. The page and the panel also count work logged or open under `none`, which shows a goal nobody wrote down. `move --goal` puts a ticket under another goal.
- A decided question is not asked again. A ticket returned three times becomes the question "close it or shrink it to one step".
- The trail: in a run nobody watches, or work that spans sessions, a session records each fork, revert, finished unit and stop with `queue.py log <project> --session <UUID> --phase P --decision D --why W --evidence E --result R --goal G`. Rows go to `queue/trail.tsv`, append only and committed. A wrong row stays and a new one names it with `--supersedes <its ts>`. Each cell is one line of at most 300 characters, so detail goes in a file that `--evidence` names, and a cell a spreadsheet would run as a formula is quoted. Without it, the owner rebuilds from transcripts what an autonomous session decided and why.
- Pause and pickup: work left for a later session goes through `queue.py pause <project> --session <UUID> --note <file> (--title T | --ticket ID)`, only when the owner says so or the session must end. The note needs `## Goal`, `## Verified`, `## Next` and `## Files`, none empty; it is kept at `queue/notes/<id>.md` and the ticket becomes `paused`. A new session, not a compaction or resume, sees up to 3 paused tickets of other sessions with their note paths, and takes one only when the owner asks: `move <id> doing`, check on the real files what the note calls verified, and go on from Next without redoing the rest. A handoff written by hand has no fixed shape and nothing tells a new session it exists.

- The board page: `ui/board.html`, one self-contained file. `queue.py serve <project> [--port 8765]` hands it out on 127.0.0.1 and fills it on each refresh (every 10 s) from `queue/` and `docs/core/`: waiting questions with their options, a free answer box and a two-press drop, can-wait, decided, in progress, paused work, the decisions sessions logged in the last 7 days (decision, result, phase and session; never why or evidence), sessions, the current goals with their open tickets, the core documents map and the code map (see [Code graph](#code-graph)). Answers and drops go through `decide` and `drop`; writes need the token the page was served with and a local Host and Origin. Nothing is published. The `show` skill starts it through `<project>/.claude/launch.json` and opens it in the browser pane.

`queue.py` commands: `init`, `ask`, `decide`, `move`, `done`, `drop`, `log`, `pause`, `board`, `deliver`, `sessions`, `serve`, `hook`; each prints `OK`, `SEND` or `REFUSED` with a path, never a ticket body.

### The queue panel

The panel (`mods/queue-panel/`) reads `queue/board.json` only. Sections, empty ones hidden except the first: Needs your answer (blocking tickets, with the question, the session's title, stopped or still working, an answer button that fills `/<copy>:inbox <id>`, and a drop button that on a second press runs `queue.py drop`, closing the ticket with a record line), Can wait (collapsed), Decided not picked up (over a day highlighted), In progress, Sessions (title, working or idle, open count), attention counts (such as work in progress that has not changed for 7 days) and what closed in 7 days. Sessions appear by title, never by full id. Paused work and the trail are on the board page only. It is a plugin of its own, because a plugin's panel state belongs to that plugin's name and each project's copy has another name. `init` turns it on for one project, from the project folder:

```bash
claude plugin marketplace add <the project's copy>/mods/queue-panel --scope local
claude plugin install queue-panel@queue-panel --scope local
```

Then `/reload-plugins`. Every project registers the marketplace under the one name `queue-panel`; the panel code is the same in every copy, so the last one registered serves all of them.

## Document reader

A `PreToolUse` hook on `Read` (`scripts/read.py hook`) catches a read of a document the model cannot open as text, converts it to Markdown with images extracted to files, and hands Claude the Markdown path to read instead. Word, PowerPoint, Excel and pdf files are read here, while editing or creating them stays with the `anthropic-skills:docx`, `:pptx`, `:xlsx` and `:pdf` skills, as each converted Read says in one sentence. `PHRO_READER_OFF` (comma-separated extensions, case and a leading dot ignored) hands those extensions back to Claude's own Read, and `read.py convert` ignores it.

To find or check words inside documents, `python -I -X utf8 scripts/read.py grep "<regex>" <file, folder or glob> ...` converts each one once (into the same cache) and prints, per match, the page or section, the line of the Markdown (the offset a Read of the document takes) and the text around it. `-i` ignores case, `-l` lists names and counts, `-m N` sets how many matches a document shows (20). A document named alone says "no match"; a folder says how many hold none, what could not be read and why, and how many the 100 seconds did not reach (the same command goes on from there). Mail stores and pictures are searched only when named.

Claude Code itself refuses to Read a file whose extension is on its list of binary formats (docx, xlsx, pptx, doc, xls, ppt, their macro and template forms, odt, ods, odp, numbers, epub, mdb), and it does so before any `PreToolUse` hook runs: seen in 2.1.300 and 2.1.333. The same script therefore also runs on `PostToolBatch`, which does see the refusal: it converts each refused document there and names the Markdown to Read, one step later than for pdf, hwp and hwpx.

A shell command that opens a document with code of its own (python-docx, zipfile, pdftotext and the like) goes through the same hook on `Bash` and `PowerShell`. It is never stopped or changed: Claude is told once a session per document where its converted text is, or the command that converts it, and how to search inside. A command that writes the document, or only lists, copies or moves it, gets nothing.

A document on the web, or a zip on disk (`fetch <path>`), is read the same way: `python -I -X utf8 scripts/read.py fetch <url>` downloads it (200 MB at most) into its own folder under the reader cache, `fetch/<sha1 of the url>/files/`, unpacks a zip there flat (member names in cp949 when the zip does not flag UTF-8; no member leaves the folder), converts each file in its own process and prints `<file>\t<Markdown path>` or `<file>\tFAIL\t<kind>\t<detail>` per file. A folder that finished is not downloaded again. The Read hook alone never fired for these: an agent with only WebFetch, which cannot open a zip or an hwp, wrote such a record off as unreadable. So `read.py hook`, at SessionStart (through `hook.py`) and SubagentStart, tells every session and subagent that Read opens these files, to search inside them with `grep`, and to fetch a document before calling it unreadable or its route missing.

Built formats: `hwpx`, `hwp` (HWP 5 and HWP 3.x), `hwt`, `hwtx`, `hml` (Hangul's XML file, HWPML 2.x), `cell` and `show` (Hancom sheets and shows saved in Microsoft's formats; Hancom's own binary layout is not read), `doc`, `dot`, `xls`, `xlt`, `xla`, `xlw` (an Excel 4.0 workbook), `odt`, `ods`, `odp`, `odg`, `odc`, `odf` (a formula), `odm`, `ott`, `ots`, `otp`, `otg`, `otc`, `oth`, `fodt`, `fods`, `fodp`, `fodg`, `sxw`, `stw`, `sxg`, `sxc`, `stc`, `sxi`, `sti`, `sxd`, `std`, `sxm` (OpenOffice.org 1.x), `docm`, `pptm`, `ppsx`, `epub`, `xps`, `oxps`, `vsdx`, `xlsb`, `ppt`, `pot`, `pps`, `eml`, `mht`, `mhtml` (saved web pages), `msg`, `oft`, `mbox`, `mbx` (mailboxes), `fb2`, `fbz` (FictionBook), `vdx`, `vsx`, `vtx` (Visio 2003-2010 XML), `chm` (Compiled HTML Help), `one` (OneNote sections), `pst`, `ost` (Outlook data files), `rtf`, `docx`, `dotx`, `dotm`, `pptx`, `potx`, `potm`, `ppsm`, `xlsx`, `xlsm`, `xltx`, `xltm`, `pdf`, `wpd`, `wp`, `wp5`, `wp6`, `wp7`, `wpt`, `mobi`, `azw3`, `pages`, `numbers`, `key`, `djvu`, `djv`, `mdb`, `accdb`, `mde`, `accde`, `accdr`, `pub`, `vsd`, `vst`, `vsdm`, `vstx`, `mpp`, `mpt`, `wmf`, `emf`, `wmz`, `emz`, `tif`, `tiff`, `pct`, `pict`, `wpg`. In a workbook a cell shows its cached value (a formula only when it has none); slide and cell comments, cell hyperlinks, OMML equations (as TeX) and SmartArt text are read; shapes joined by connectors (Visio, Office, ODF, Publisher, Hangul) come out as one Mermaid flowchart per page, slide, sheet or drawing, or as a nested list when the diagram is a branching tree, with loose connector ends placed by position and marked as inferred. A plain-text file that only carries a built extension passes through unchanged. No install is needed for the built formats; the optional pdf engine runs in its own plugin-managed venv, installed only on the user's yes; parsers and libraries are chosen by token and compute efficiency; budgets: input 512 MiB, output 20 MB, 45 seconds per conversion.

Phase 4 formats: a `djvu` or `djv` file gives its text layer, one section per page, with hyperlinks and comments from the annotations and the bookmarks as headings; an indirect document is read when its page files are beside it; there is no OCR, so a scanned page is counted as having no text and a file with no text layer at all is denied as not supported. An Access file (`mdb`, `accdb`, `mde`, `accde`, `accdr`) gives a summary line, each user table as a capped table with its schema line (types, keys, relationships), each saved query as its SQL (never run), and forms, reports, macros and modules by name only; a linked table's connection is shown without its credentials, and a password-protected or ACE-encrypted file is denied as encrypted. An encoded (RC4) Access file spends part of its work budget on decoding, so a very large table in it is cut sooner; the cut rows are counted. A `pub` file gives its pages in order with text boxes in reading order, then the master pages, the scratch area (hidden) and a links line. Publisher 2002 and later (and 2000, without table cells) also give tables, pictures and bold; Publisher 97/98 gives 8-bit text only, with no pictures and no bold. WMF and EMF pictures are kept as files, not viewable. A `vsd` or `vst` file (Visio 5, 2000 and 2002-2013; Visio 4 and older are denied as not supported) and a `vsdx`, `vsdm` or `vstx` file give one section per page, the text of each shape (a shape without its own text takes its master's), the pictures (as PNG files, or as other files where they cannot be shown) and their connectors as a diagram (a Visio 5 file has no glue, so its connectors are placed by position only). A binary Visio file opens at most 256 MiB of stream content, inflated or stored, a stored stream counted again each time a pointer names it; a stream past that room is skipped and counted. A `.vst` or `.mpt` that does not start with the compound-file magic (a `.vst` is also a Targa image) is passed to Claude's own Read.

Project: an `mpp` or `mpt` file (Project 98 to 2019: MPP8, MPP9, MPP12 and MPP14) is read natively by a port of MPXJ's MPPReader (LGPL-2.1, in `mpp_read.py`, `mpp_blocks.py`, `mpp8.py` and `mpp_calendars.py`), with no Java and no install; on MPXJ's 609 test files it gives the same Markdown as MPXJ 16.10.0 did for 606 and refuses the 3 password-protected ones as MPXJ does. A task note is RTF turned to text as MPXJ's RtfHelper does, except where that loses text: a note that is no RTF stays as it is, bytes decode with the Windows code page (949's extended Hangul included), and braces that do not balance are read as far as they go. A compound file named .mpp that holds another format goes to that format's parser. The output is the project's title and dates, a tasks table (ID, outline, name, duration, start, finish, the baseline duration, start and finish when a task has a baseline, % complete, predecessors, resources; summary tasks in bold, inactive tasks hidden), a resources table, the calendars (working days and hours, exceptions, work weeks, parent and default, as MPXJ reads them) and the task notes. A password-protected file is denied as encrypted. Views and time-phased data are not read.

Figures: pictures in WMF, EMF, PICT, WPG and TIFF become PNGs with their text.

OCR: scanned pages and pictures are read by OCR when Windows OCR or Tesseract is present; nothing is installed.

`read.py setup --for image` is for macOS and Linux.

Limits of the phase 3 formats: DRM Kindle books, KFX and Topaz are denied. macOS bundle folders (a `.pages`, `.numbers` or `.key` saved as a folder) are not read, because Read fails on a folder before the hook sees a file; iWork files saved as a zip are. LZVN members are skipped. Numbers number formats beyond the six kinds show raw values. Text positions may be off after emoji in iWork. WordPerfect 6+ hidden text may show as body text. Pages '09 tracked changes are not read: deleted text shows as body text. iWork '09 charts are counted, not read. Numbers '09 hidden rows are not read as hidden, so they show. Mac WordPerfect needs `PHRO_READER_SOFFICE` (set it to `1` to read such a file through LibreOffice; this is the user-facing opt-in). `PHRO_READER_DEADLINE` is internal: the gate sets it for the child process, and it is not a user setting. A `.key` that is not a zip (a binary key file) is passed to Claude's own Read.

PDF: a pdf is read by the built-in parser unless the optional pypdfium2 engine is set up; the engine reads tables, scans and forms better. `read.py setup` makes its venv and installs only on the user's yes; the converted Read offers it once a session, and a pdf is never held up by the offer. The install is pinned and hash-checked (pypdfium2 5.15.2, platform wheels only, no dependencies), about 4.2 MB downloaded and 8.4 MB on disk, under `${CLAUDE_PLUGIN_DATA}/pdf-venv`. pypdfium2 is licensed Apache-2.0 or BSD-3-Clause and is installed, not copied.

```bash
python -I -X utf8 scripts/read.py setup [--venv DIR] [--check] [--decline] [--remove]
```

`setup` alone installs, `--check` reports the venv's state, `--decline` records that the user never wants it (the offer stops) and `--remove` deletes the venv. `--venv DIR` chooses the folder, and `setup` refuses a folder that is not a pdf venv. The hook looks in this order: `PHRO_READER_PYENV`, then `CLAUDE_PLUGIN_DATA/pdf-venv`, then the folder `setup --venv` recorded, then a default beside the cache. Inside the plugin `CLAUDE_PLUGIN_DATA` is set, so it takes priority over a folder chosen with `setup --venv` in a shell. `PHRO_READER_PYENV=off` forces the built-in parser. A venv that fails its file check is not used: the pdf is read by the built-in parser and the Read offers the repair.

Hangul equations: a script becomes TeX by the rules Hancom prints it by. What is written without a space is one term, so `2a over 3b` and `r^n-1` keep all of it; `rm` and `it` change only the font and are dropped, except on words such as units. A `}` or `RIGHT` that nothing opened is skipped, as Hancom does. A script outside those rules (a line break outside an array, a drawn ladder, a private-use character) is shown as written, in a code span.

Each page starts at a `## Page N` line. A scanned page is read by OCR when an engine is present, else linked as an image so Claude looks at it; form fields and comments are read, and hidden layers and hidden text are left out and marked. Read's `pages` selects those pages in the Markdown (a page shown nowhere as an image goes to Claude's own Read, and one past the end is reported). pypdfium2's pdfium has no V8 or XFA, so no JavaScript runs; an XFA form and attached files are reported by name, not read. A pdf that cannot be converted or times out is read by Claude's own Read; an encrypted or DRM-protected one, or one over the size budget, is denied with the `pdf` skill named. To edit or create a pdf, use `anthropic-skills:pdf`.

Hangul headings: a `.hwp` or `.hwpx` paragraph with an outline or title style is a heading, unless it is a sentence ("...다."), a note (※) or a dash item. A document with fewer than three such headings gets them from how its author set lines apart: a whole paragraph larger than the body text, or bold at its size, of at most 60 characters. Captions, contents lines, dates, bullets, exam choices and formulas are left out, levels follow size and numbering (제N장, Ⅰ, 1, 1.1, 가), and nothing is taken when half the lines or 30% of the text share the look. HWP 3.x is not covered.

An empty document (no text and no picture) says so in the Read's context, so it is not taken for a failed read.

HWP protection: a distribution document is decrypted with the key the file itself carries and read like any other `.hwp`. One locked with a password or a certificate is denied with "the file is encrypted and needs a password", and one under DRM (the FileHeader DRM flags, or a Fasoo or SoftCamp container) with "the file is DRM-protected"; no password is tried and DRM is not removed. An encrypted or obfuscated `.doc` is denied as encrypted too.

Hangul numbers and symbols: a caption prints the number of its own object, counted as Hancom counts (every object of the kind takes one, captioned or not), since the number stored in the file is often stale; only an object not numbered as that kind prints the stored one. Private-use characters, which carry many of Hancom's check boxes, boxed numbers and bullets, are written as what they print (`☑`, `[1]`, `▸`), and one not in the table stays as it is. Overlapped characters (글자 겹침) are read as one: a two-digit number in a circle is `⑬`, in a box `[10]`, and a `v` over `□` is `☑`.

HWP 3.x (Hangul 96 and 97): text, bold runs, outline headings and their numbers, tables, text boxes, equations, foot and end notes, hidden comments, headers and footers and embedded pictures are read; a password-locked file is denied as encrypted. 본 제품은 한글과컴퓨터의 한글 문서 파일(.hwp) 공개 문서를 참고하여 개발하였습니다.

Office protection: an `.xls` or `.ppt` that is encrypted with its format's default password (the Excel `VelvetSweatshop` password, the PowerPoint default) is decrypted and read; one locked with any other password is denied as encrypted. Every encrypted `.xlsb` is denied as encrypted. Excel charts and worksheets embedded in `.hwp`, `.doc` and `.ppt` files are read and placed where the object sits.

Always-on cost: for any file outside the built extensions the hook prints nothing, and each Read costs one Python start. Measured with `Measure-Command` over 20 runs of `read.py hook` on a `.py` event, the median is 84 ms.

Converted output is cached by a hash of the document's bytes and the reader's own source at `%LOCALAPPDATA%\phro-project\reader\` on Windows and `~/.cache/phro-project/reader/` elsewhere, as `<sha1[:2]>/<sha1>/` holding `out.md`, `assets/` and `meta.json`. `python -I -X utf8 scripts/read.py prune [--days 30]` deletes entries not used for N days.

Text that gives an AI orders ("ignore all previous instructions", "AI must reply ...", the same in Korean) stays in the Markdown, and the Read's context names its lines as the document's words, not the user's. The first 2 million characters are checked; 317 real documents gave no false alarm.

A PDF or RTF file inside another document, and a file put in as a package, is read where it sits, within the limits of embedded objects.

Hidden content (hidden sheets, slides, rows and text) is left out and marked. To get it in full:

```bash
python -I -X utf8 scripts/read.py convert <file> [--out DIR] --hidden
```

A conversion the time limit cut holds what was read, says so, and its Read gives the command that reads the rest. A run by hand has 110 seconds and `--seconds N` gives it N; when a run by hand is cut too, the Read offers a 15-minute run in the background.

Result against the routing pick on the bench corpus, one line per extension. The `mdb`, `accdb`, `pub`, `vsd`, `vsdx`, `djvu` and `mpp` lines come from phase 4's run, whose bars leave out the documents both engines fail; the other lines keep the figures of the run they were written from, and none of their verdicts changes under that rule:

- `docm`: PASS.
- `odt`: PASS.
- `xps`: PASS, though its two public documents are scored only against engines that include this reader.
- `docx`: PASS (fidelity 0.832 against 0.625). For the native four the bar compares text-only tokens, since linked images are opened only when needed; the pick also loads the skill's SKILL.md once a session, which is not counted.
- `pptx`: PASS (fidelity 0.861 against 0.680); text-only tokens are 2% over the pick, inside the bar.
- `xlsx`: PASS (fidelity 0.714 against 0.705) after one fix: SmartArt anchored on a sheet was dropped without a count and is now read.
- `xlsm`: PASS (fidelity 0.841 against 0.687). markitdown, the xlsx skill's command, read all three files; none of them holds VBA.
- `pages`: PASS (fidelity 0.846 against 0.446). LibreOffice, the pick's first step, cannot open five of the ten files; the reader reads four of them, and the fifth is password-protected.
- `mdb`: PASS on failures. Fidelity has no reference, since only mdbtools and the reader read Access and agreement needs three voters. The reader reads 40 of the 41 files; the 41st, a test table of unusual Unicode values, is flagged as garbled for both engines, and mdbtools cannot open eight Access 97 files. Tokens are listed, not gated: 1,152 against 751, from the schema lines and the saved queries' SQL, which the pick does not give.
- `accdb`: PASS on failures: the reader reads all 38 files, and mdbtools fails one on a decimal value. Tokens are 1,113 against 788, for the same reasons as `mdb`.
- `pub`: PASS (fidelity 1.000 for both on the four POI files with expected text) with no failure; LibreOffice gives nothing for two files the reader reads. Tokens are 669 against 1,161.
- `epub`: MISS on tokens only; the bench counts linked images as viewed, text-only tokens are below the pick.
- `hwpx`: MISS on tokens only; linked images are counted, text-only tokens are within 1% of the pick.
- `odp`: MISS on tokens only; linked images are counted, text-only tokens are below the pick.
- `ppsx`: MISS on tokens only; linked images are counted, text-only tokens are within 1% of the pick.
- `pptm`: MISS on tokens only; linked images are counted, text-only tokens are within 1% of the pick.
- `mobi`: MISS on tokens only, from linked images the pick does not give; text-only tokens are below the pick (73,294 against 73,412) and fidelity is above it (0.606 against 0.575).
- `azw3`: MISS on tokens only, from linked images; text-only tokens are below the pick (177,379 against 179,313) and fidelity is above it (0.930 against 0.868).
- `wpd`: MISS on tokens (96 against 76) on the one scored file, with fidelity 1.000 for both. The gap is the "(1 hidden place left out)" line for WordPerfect undo text, which the reader leaves out and counts, and two doubled spaces kept from the file.
- `key`: MISS on tokens (129 against 95), all of it the `## Slide N:` heads. Fidelity is above the pick (0.857 against 0.771), since speaker notes and comments are read.
- `numbers`: MISS on tokens (1.33 times the pick; text alone 1.11 times) and no failure; fidelity is above the pick (0.577 against 0.453). Image tokens are 246 a file on average: four cell picture fills, which the reader now reads and numbers-parser does not. The rest of the gap is one file whose eleven charts the reader reads as tables (0.924 against 0.534); without it text tokens are 1.02 times the pick.
- `pdf`: MISS for both engines, only on ten blank one-page test files. The pick shows each one as a white page image; the reader renders only scans and figures, so it gives nothing. Otherwise fidelity is above the pick (native 0.916, pdfium 0.915, against 0.839), and tokens with images opened are 0.41 and 0.46 of the pick's.
- `ods`: MISS on fidelity (0.868 against 1.000), mostly a peer-agreement artifact on one public document.
- `hwp`: MISS on fidelity (0.695 against 0.706) and tokens. The fidelity gap is peer agreement: the reader writes list paragraphs in table cells as marked items, where dochan and hwp-mcp both join them into one line without bullets, so their shared lines set the reference. Tokens: bitmaps become viewable PNGs and are counted, and tables with merged cells are HTML, which also puts text-only tokens above the pick.
- `doc`: MISS in that run on two failures the pick does not share: a Word 6/95 file (read since then) and a hand-made test file without the table stream MS-DOC requires. On the generated document fidelity is above the pick (0.903 against 0.869) and tokens are 13% over, mostly an HTML table with merged cells.
- `vsd`: MISS on lines only: 10 of the pick's 23 lines are not found whole. LibreOffice's pdf gives a page's text as long lines in drawing order, the reader one shape a paragraph: seven of the ten lose no word, or only tokens the pdf split or joined (13 of them, in three lines), one is a lone "." glyph, and two are the text of embedded objects (charts), which the reader counts and does not read. No failure the pick does not share; tokens are 735 against 2,575.
- `vsdx`: MISS on lines only: 1 of 6 lines is not found whole; all of its 62 words but a lone "s" the pdf prints on its own are in the reader's output, in shape order. Tokens are 209 against 2,078.
- `oxps`: NODATA, no corpus files; it goes through the `xps` module.
- `djvu`: NODATA, no other engine reads it. The one corpus file converts with its 12 pages as 12 sections, each with its text layer.
- `mpp`: NODATA through the MPXJ venv of that run: mpxj is the only other engine and one library is one vote, so fidelity has no reference. Nothing fails that mpxj reads (both deny the one read-password file), and tokens are 257 against 379. The reader now reads Project files natively, with the same Markdown that venv gave.

## Code graph

`scripts/graph.py` keeps a graph of one checkout, code and documents together: every function, class and method, who calls it, which document sections name it, which documents link to each other, and which subsystem a file belongs to. It answers what a session otherwise answers by grepping and reading: what depends on this symbol or this document, and where something is done or decided.

```bash
python -I -X utf8 <copy>/scripts/graph.py impact table_def
python -I -X utf8 <copy>/scripts/graph.py impact docs/core/goals.md
python -I -X utf8 <copy>/scripts/graph.py find "derive the decryption key of an encrypted Office file"
```

- Who calls it: the session start rule, the edit hook and the note after a search (what a grep for one symbol's name did not show: its definition and callers in other files, once a session); subagents with a shell through SubagentStart; `creator` (what exists, and its joins), `grill` (facts before a round) and `reconstruction` (a second map beside the import clusters at the ledger, and the subsystems against the modules at the end).
- No daemon. One SQLite file per checkout under the user's cache folder (`%LOCALAPPDATA%/phro-project/graph`, or `PHRO_GRAPH_DIR`), never inside the repository. Every query first re-reads the files whose size or modification time changed, so an answer follows the edits on disk.
- A project folder that is not a git checkout works too: git lists it as if it were one, so its `.gitignore` files decide what is left out, and each checkout inside it is read as part of the same graph. The rule reaches a session there once an index with code exists. A folder with more than 20,000 code and document files is refused as not one project.
- `find` matches Korean and other non-ASCII words by prefix, so a word with a particle attached is still found.
- `impact <name | path::name>` prints the definition, its subsystem, direct callers, how far the change reaches two calls away, the tests that reach it and the documents that name it; when no document names it, the documents of its subsystem. A name several symbols share exits 3 with the candidates.
- `impact <document path | path::heading>` prints the code and documents its sections name, the documents that link to it, and the paths it names that are not on disk (a backticked or linked name with a slash and an extension, a trailing slash or two slashes, or `path::name` with no such symbol). `impact <code file>` prints the files that import it and the documents that name it or its symbols. A file name several paths end with exits 3 with the candidates.
- `find "<name or words>"` prints an exact name first, then a ranked list (SQLite FTS5 over names, docstrings, the words of each body and document sections), at most two lines a file. Documents and tests rank below code. A line for a document shows the sentence that holds the rarest of the words asked for, cut to 160 characters; a notebook, or a converted document whose text has left the reader's cache, shows how its section begins.
- Every edge is marked: EXTRACTED when the source states it (a local definition, an import, `self`), INFERRED when only the name matches, within one language family and never for a builtin or a library from outside. INFERRED callers are printed with that mark.
- Python is read with `ast`, with no install. JavaScript, TypeScript, Go, Rust, Java and Kotlin need `graph.py setup` once: a venv beside the cache with tree-sitter and six grammars, pinned with hashes in `scripts/requirements-graph.txt`. Until then those files are counted in a note under each answer.
- When a section of the project's core documents (`docs/core/`) holds every word of a `find` query, the answer opens with one `area:` line: that section and up to 5 files or folders it names in backticks, each folder with its count of code files. Without `docs/core/` there is no such line.
- Documents: Markdown, reStructuredText, AsciiDoc and plain text are read as they are; a text file shaped like a log, a word list, a checksum list or a requirements file keeps only its name. A notebook is read as its markdown cells and its fenced code cells, each line pointing at its cell in the `.ipynb` file. A document the reader converts (Word, pdf, Hangul and the rest) is converted only by the background `index`, four at a time, 90 seconds a file and 180 seconds a run; the rest wait for the next run, and an answer says how many wait. The result stays in the reader's cache, so a later Read of the document finds it there. The index is locked only while results are stored, so queries and edits go on during a conversion. `status` names each document that could not be read and why; one that timed out is tried again after a day, the others when the file changes. Office lock files (`~$...`) are left out. A heading becomes a section; the text of a section past 3,000 characters goes into parts, each found at its own line; a backticked name or path in it becomes a link to the symbol or file. Word, pdf and Hangul files have no backticks, so plain text counts too: a code file's name, and in a document that names one, a word shaped like an identifier (`compute_total`, `batchSize`) that only one symbol has. A document that names no code file gets no link from such a word, since a standard's own term may be spelled like a class of the project. A dotted name links only when its owner is known (`Cart.total`, `cart.py`'s `cart.total`), so `result.json` is not a method called `json`. No model reads the documents.
- Subsystems are Louvain communities over the calls, imports and uses between code files, named by their most common folder and their most connected file. A document joins the subsystem whose code it names most, when it names that code at least twice; `status` counts each subsystem's documents.
- An answer is cut at 2,400 characters, about 600 tokens; a `find` by words then names up to 12 more files ranked below it on one `also:` line.
- The board page draws the graph under Code map, collapsed until opened: the 40 largest subsystems with the calls between them (size by files, width by calls, dashed when most links are name matches), and one symbol with its callers two calls deep, its tests and the documents naming it. `queue.py serve` reads the index as it stands, without a refresh, through `/api/graph/map` and `/api/graph/around?name=`, and the data goes to the page only: nothing reaches the model's context, so the drawing costs no tokens.

Measured on a copy of this repository (498 files) with 20 queries, 10 exact names and 10 paraphrases of a docstring, counting whether the defining file is among the first five files of the answer (2026-12-05):

| | exact, first five | exact, median tokens | paraphrase, first five | paraphrase, median tokens | index | size on disk |
|---|---|---|---|---|---|---|
| `graph.py` | 10 of 10 | 132 | 8 of 10 | 300 | 9.9 s | 77 MB |
| gortex 0.64.12 | 10 of 10 | 282 | 7 of 10 | 2,558 | 31.9 s | 264 MB and a daemon |
| graphify 0.9.126, no LLM | 10 of 10 | 1,832 | 4 of 10 | 1,864 | 54.3 s | 18.5 MB |
| grep | 8 of 10 | 305 | 2 of 10 | 416 | | |

The ranking weights were set on these same ten paraphrases, so the 8 of 10 is a fitted number, not a held-out one. A query takes about 0.4 seconds, two Python starts included.

## Not done yet

- Use of the creator (its join and measuring steps included) and diagnose-tools skills in real work. A capability built on request and a step-triggered skill have only passed scripted checks, not a run with a model.
- A scheduled `compass` refresh, and a session in a second project. One project has its documents, and the hook has fired there.
- `reconstruction` start to finish on a whole project with a person confirming the ledger and the target. Only its script has met real projects, on scratch copies.
- Routing test of this plugin's own skills with `tests/route_cases.json`, 28 cases, about $4. The cases are written by the author, which inflates the rate, so it waits for prompts really typed.
- A hook at write time that enforces folder rules, a search over the documents, signal hook, local search and compliance grading. Each waits for a measured failure.
- A Project file from real work: the Project reader has read only MPXJ's own test files. The document reader's phases 1, 2a, 2b, 2c, 2d, 3 and 4 are built (hwpx, hwp, doc, xls, ppt, xlsb, rtf, the zip formats, docx, pptx, xlsx and their template and macro variants, pdf, WordPerfect, Kindle books, iWork, djvu, Access, Publisher, Visio binary and Project).

## When to delete it

- The work queue: if fewer than 5 decisions close through it in its first two weeks; remove `queue.py`, the `init` and `inbox` skills, the panel and the hook rule.
- The plugin: if two diagnose-tools runs on real projects produce no adopted proposal and no routing problem.
- `compass` and its hook: if after a month sessions still lose the goal with `docs/core` in place, or `usage` shows nobody opens the documents and the refresh changes nothing.
- `reconstruction`: if a real reconstruction takes more of your time with it than by hand, or its misses reach the test suite more than its manual list catches them.

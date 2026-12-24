# History

How each part of this plugin was built: its goal, which ideas came from where and how they were combined, what measuring changed, the key decisions and the dates. The main skills come first, each with an idea-lineage table; how they compare with outside plugins on the same tasks is in [benchmark.md](benchmark.md). From 2026-12-18 a score counts only graders any arm could pass by doing the task well; graders written from one skill's own method became capability tables ([benchmark-design.md](benchmark-design.md)). A score must also be independent: raising it never costs any skill a strength it has by design, so phro is expected at or above every arm on every scored metric, and a gap is a fault to fix. Measured at 3 runs per arm. Then come the other skills, the skills removed or merged, and the features that are not skills.

Condensed from the design specs, implementation plans and handoff notes written from November to December 2026; the working notes are kept outside the repository. A section marked "from commit history" had no spec and is rebuilt from its SKILL.md, README section and commit messages. Dates are commit dates. Plugin versions are quoted only where a commit message names one.

What the creator skill builds inside a project's own copy is recorded in that copy's [design-history.md](design-history.md), not here.

---

# Main skills

## creator

**Goal**
Take a request for a capability, or a mistake that keeps repeating, from start to finish: find what already exists, decide where it belongs, build it when told to, add the rule that makes later sessions use it, and measure that it fires.

**Idea lineage**

| Idea | Where it came from | How it entered creator | What measuring changed |
|---|---|---|---|
| A map of a plugin's parts and a deterministic `check` | Own, the first plugin designer (2026-11-05) | `project.py summary` and `check`, run first on every call | `check` grew to flag unknown skill keys, unknown hook events, hooks with no timeout and unpinned MCP servers (2026-11-11) |
| Measure firing on prompts people really type, with a confusion table | Own measurement: author-written prompts fired 14 of 16, typed prompts 1 of 16 | `route.md`: real prompts first, a resumed mid-task history as a second condition, a held-out split scored apart | Adding the users' own verbs to one description moved it from 1 of 7 to 6 of 7, so step 9 writes the description last, from those prompts |
| Measure the output with and without the skill, against a contract agreed first | skill-creator's with-and-without runs and graders that critique the evals; the `claude plugin eval` grader types and ablation; public eval projects that define evals before building | The quality-test skill (2026-11-11), folded into creator as `quality-run.md` and step 8b (2026-12-18) | A pilot found two grader faults and a deliberate-defect run showed the graders can fail (1.00 to 0.00) |
| Hook and MCP build steps that run what they build | plugin-dev's hook validation and test scripts and mcp-builder's Inspector step, read in the authoring-toolkits report (2026-11-20) | `references/build.md` and the `check` flags | |
| Placement before building, ordered by upkeep and listing cost | Own: every skill is listed in every session and competes with every other skill | The fixed placement table of step 5, whose first row is "don't build" | |
| A repeated mistake is placed by what enforces the fix | pstack's law that a rule is ranked by what enforces it (2026-11-18) | Step 5b and `references/mistake.md`: architecture, permission or hook, type or lint or test, written rule last | |
| Capabilities land in the project's own copy | Own (2026-11-05) | `clone.py ensure` before anything else | |
| Read an outside repository before installing it | The repo-brief skill (2026-11-19) | `references/outside.md` when repo-brief left the plugin (2026-12-18) | |
| Join a new skill to the project's other skills | The owner's restatement of the purpose (2026-12-18): a skill builder that lives inside the project | Step 7b lists every touched part with the kind of join and lets the user pick at most 5; a join counts as verified only when the next skill fires after the earlier step | |
| Report Verified, Stand-in and Not verified apart | Own lesson: measurements through stub bodies flattered the result | The report format | |
| Record every build | The owner (2026-12-18): each copy keeps the history of what creator built there | Step 12 writes `docs/design-history.md` in the copy | |

What sets the combination apart from the general skill builders: skill-creator and writing-skills assume the answer is a skill and then improve and test that skill; plugin-dev covers every component type with validators. creator first decides whether anything should be built and where (often a check or a hook, not a skill), measures firing on real prompts rather than written ones, and joins the result to the project's other skills. The benchmark compares the four on one placement case.

**How it was designed**
- Started 2026-11-05 as a plugin designer: an in-memory structure graph of a plugin's files, a deterministic `check`, and routing measurement. The graph answers structure questions such as what breaks if a part is removed. It is not used for choosing a skill, because published results showed little gain from a graph for that, and no source measured it for structure questions, so its placement is a stated judgment.
- First routing measurements (2026-11-05, Opus, 55 competing skills with stub bodies, one run per case): prompts written by the author fired 14 of 16; typed prompts, 1 of 16 in a fresh session and 1 of 16 mid-task; a description with the users' own verbs added moved one skill from 1 of 7 to 6 of 7, on cases that had already been seen. Author-written prompts flatter, so real prompts come first and a held-out split is scored apart (2026-11-11).
- On 2026-11-05 the plugin gained per-project copies, so a capability built on request lands in that project's copy and never in the original (see clone.py).
- 2026-11-11 round: hook and MCP build references written from the official documentation; `check` flags unknown skill keys, unknown hook events, command hooks with no timeout and unpinned MCP servers; practices from three public skill and eval toolkits were read and the useful ones taken. Step 8b and `quality-test` came from the output-evals spec (see quality-test).
- 2026-11-18, from the pstack study: step 5b places a repeated mistake by what enforces the fix (architecture, permission or hook, type or lint or test, written rule last), and a "scheduled run or loop" row with `references/runs.md` covers runs nobody watches (see Lessons from pstack).
- 2026-12-05: creator reads outside repositories by the repo-brief procedure before recommending an install.
- 2026-12-18: the owner restated the purpose. creator is a skill builder like the general skill-creator tools, and it lives inside the project so that a project-specific skill is designed together with its joins to the project's other skills. Step 7b now lists every part the new capability touches with the kind of join (feeds, fed, sequence, same moment, shared state), the point in real work and how often it comes up, proposes one join each (a handoff line, a standing rule naming the next skill, a shared script, an output format, a merge), and lets the user pick at most 5; each picked join gets firing cases with a control and a push to skip, and counts as verified only when the next skill fires after the earlier step in 2 of 3 runs without breaking the cases of a skill it edited. The same day the repo-brief steps it reads moved into `references/outside.md` when repo-brief left the plugin.

**Key decisions**
- Build only what the user asked for. If no one can name the real problem, recommend not building.
- Placement is the first row of a fixed table that holds: don't build, install, extend a part, standing rule, script, typed-only skill, skill, skill with `paths`, scheduled run, hook, MCP. Rows are ordered by upkeep and listing cost.
- A standing rule goes in the same step as the capability, as one line in the work rules, so later sessions use it.
- A new skill costs listing tokens in every session and adds a competitor to every other skill, so the overlapping description is named before building.
- The final report separates Verified (run on the real thing), Stand-in (measured through a substitute such as stub bodies) and Not verified.

**Added / changed**
Added 2026-11-05. Output evals and references 2026-11-11. Enforcement ladder and runs reference 2026-11-18. External repositories 2026-12-05. Joins with the project's other skills 2026-12-18. The same day step 3 looks in the project's code through the code graph, step 7b names this plugin's own parts as the usual partners, and steps 5b and 10's script rules moved to `references/mistake.md` and `references/build.md`, read only when they apply.
- 2026-12-18, hard benchmark case (a release-notes skill added to a plugin of 24 overlapping skills, 36 held-out requests sent five times each to Haiku, `bench/hard/README.md`). Tied with no skill: the new skill fired on 0.78 of its requests against 0.79, no arm let a neighbour request fall to it, and every arm, phro included, grew the listing past 15% by adding boundary lines to neighbours. One call per request had shown phro alone sparing every neighbour; five calls showed that was noise. creator's own firing check ran and reported 22 of 22 on the log's requests and 6 of 6 held back (Sonnet, stub bodies); unseen requests on Haiku gave 0.78, the same as no skill's 0.79.
- 2026-12-18, 3-run remeasure. The route table's "miss, no skill" row now names the summary or question shape in the user's verb, and step 9's description covers the shapes users ask in (write, summarize, 정리, list what changed). A Haiku probe moved "what changed for customers since v2.3.0" from 0 of 3 to 3 of 3 with no neighbour taken. On the hard case firing stays level with no skill (0.81 against 0.83, within a run's swing), and the other outcome checks lead, 0.75 against 0.50 to 0.58.
- 2026-12-22: renamed from design to creator on the owner's word, with its benchmark suites and guides. Behaviour and description are unchanged. Benchmark runs made before this date keep `design` in their run ids.
- 2026-12-22: `scripts/walls.py` added as the first part of the rebuild. The owner's finding, which the benchmark agrees with, is that skills made of instructions add little over the model alone (grill 1.00 against 0.97, creator 0.81 against 0.83), while engines do (reader on pdf 0.92 against 0.68 at 41% of the tokens). creator is to start from measured walls and build what stays useful as models improve. The skill's steps do not call the script yet. First pilot the same day, by hand on one wall: the evidence and an independent refutation changed the answer, from a new status board to one narrow gap (a detached remote job that ends or dies unseen), while outside research and reverse engineering added little there. So refutation comes before research, and the size of the problem sets how deep both go.
- 2026-12-22: rebuilt. The body now runs from a real, recent problem to a graded result: try what exists, name the kind (ability, fact, structure), have an independent agent refute the conclusion, ask the owner once, design on three different principles, take apart what is not known, make the grader first, refute again. The earlier steps, for placing a skill and making it fire, moved to `references/place.md`, read only for such a result; the body went from 13.8 KB to 7 KB. `agents/refuter.md` and `scripts/creator.py` (`open`, `changed`, `done`) are new. The code holds only what an agent cannot be trusted to say of its own work: that an output changed, and that a grader passes good input and fails bad. The design was itself refuted before it was built, which cut five planned commands to three. Two pilots had shown the filtering half; nothing had yet been built through it.
- 2026-12-22, first run, on the document reader's hwpx (see reader). It was planned as a separate hwpx checker until the owner stopped it: one engine reads documents, so an ability goes into it. What helped most was the original program's own output as the answers: a public repository held 953 documents with the PDF Hancom made from each, and the first scores showed faults no one had reported, such as an exponent cut short. Reading how another engine had measured the same program gave the rules, and in one place Hancom's print showed that engine's note wrong. A reader broken on purpose, its exponents cut to one letter, first passed the grader because the share of right scripts stayed at 0.998; counting the scripts Hancom never printed caught it. Nothing was gained from a binary. The comparison of creator with plain Opus on the same problems has not run.
- 2026-12-22, the owner's correction: creator must not settle a limit from what it read, must not weigh the amount of work, and must get to what was asked by joining what exists in new ways. What the text had: three attempts before "impossible", designs judged by what they make possible. What it lacked: not building stood as an equal result even for an order, only one best solution was studied, nothing followed the problems a join brings in, and the script closed a record as not built with no attempt in it. Now a request to make something is an order that only the owner stops; the strongest tool on each axis is taken apart and joined; each new problem goes round again, up to an engine of its own; `creator.py attempt` runs and keeps each attempt, `blocked` needs three on different approaches, and an ordered record closes only as `stopped`. The order no longer replaces the first refutation: it turns it from the need to the design, since less doubt about whether needs more about how.
- The same day, measured on paper only: one task (a tool better than graphify and gortex for code and documents), the text before and after, 3 Opus 5.6 sessions each, nothing built, scored 0 to 16 by an agent that did not know which was which, on a rubric fixed before any output was read. Before: 11, 10, 12. After: 15, 15, 14. All three before made building depend on a test of whether plain Claude Code is enough and said when they would not build; none after did, and two of the three said a missed mark means another principle and not a lower mark. The scorer noted that the item on keeping the goal can be read either way, since no design named the amount of work as its reason; without that item it is 11, 9, 11 against 13, 13, 12. The designs themselves were close: both texts dropped the daemon, read documents locally and joined the two tools, so on this task the change is in whether it gets built, not in how good the idea is. The rubric was written by the author of the text from the owner's words, so it leans toward the new text, and the proposals did not always show which tool was strongest where, which step 8 now asks for (not measured again). Whether a thing built this way works better has not been measured.
- 2026-12-23, the text checked for clean instructions and a flow that holds together; how well it builds is left to real use, on the owner's word. Five faults, two of them seen by running the script. An ordered medium build could not close: `done` wants the first refutation, and an ordered one had it only in step 7, which medium skips; it is now in step 8. `open` wants the kind in step 1, which was named in step 3; the size was set in step 8, after the steps that depend on it; both are now set in step 1. SKILL.md and place.md named different steps for an engine; place.md now opens with one table, and its step 9b is step 10. Report and record were written in both; the record is now in SKILL.md only.
- 2026-12-23, "better" has to be shown. The text asked for a result that beats the strongest tool and for half of the inputs kept unopened, but `done` closed an order with neither. Now `open --better` names the axes, `hold` keeps half of the inputs back, `compare` runs both tools on them once, and `done` refuses until every axis is won. A lost comparison uses its inputs up, since what was learned from them would make a second win on them worthless. Whether an input was read outside a recorded run cannot be seen by the script; the refuter looks at the comparison too. Not yet used on a real build.
- 2026-12-22, how creator uses search. The text named `phro-project:search` once, with no mode and no brief, so a search would have asked the user its own questions, written a report nobody needed and, run per axis, called up to 13 agents each time. Now one brief holds every axis, names the mode (scan, dig, docs or models), and search's `called.md` answers it with a table of the strongest per axis, where its inside can be read and the limits people met, each limit something to try. A scan for a caller stops after reading, since creator runs the candidates itself: 9 agent calls at most, 3 for a small one. A test keeps the two briefs the same.
- The same day, creator run for real in a fresh Opus 5.6 session on one order (restore broken Korean text better than any tool there is), stopped while the refuter was reading the design. It sent the brief by itself, in mode scan with every axis in one call; search asked nothing and handed back the table; creator took the limit "frequency without context" as something to try and its prototype, a decoder model with a character language model, got 44 of 60 held-out lines exact. 2.75 dollars. What it showed wrong: 3 of 18 picked repositories were read and the table did not say so. With reading made a rule and counted in the handback, a second run of the search alone (3.27 dollars) read 20 of 20 and brought methods from other fields, but left the first run's strongest tool, at 0 stars, unpicked in its own candidate list. Picking by what a repository does and not by stars: on that list, two picks each, the old rule took that tool once and the new one twice, at 41 and 43 picks against 20, so a reader now takes 20. Not measured: whether creator builds better things for it, and a whole scan under the last rule.
- 2026-12-22, dead ends carry the month, the model or tool and `again when:`, and a record does not close without them. Asked for three designs after reading an earlier record, 0 of 6 fresh Opus 5.5 sessions proposed the attempt that had failed on a small model, and 6 of 6 did when its conditions were there. When the prompt itself said a newer model was at hand, both arms proposed it 5 of 5. The placement table is chosen by which row does the job best, no longer by the first that holds.

---

## grill

**Goal**
Interview the user one design-tree round at a time, with a recommended answer and its reason for every question, until both sides hold the same understanding of a plan.

**Idea lineage**

| Idea | Where it came from | How it entered grill | What measuring changed |
|---|---|---|---|
| Design tree, frontier rounds, a recommended answer per question, facts looked up and never asked | mattpocock grilling, forked (2026-11-10) | The base of the skill; MIT notice kept | |
| One line of rationale drawn from facts, not a restatement | The comparison of grilling with the two rulesets that became lean | Round format | |
| The tree kept in a file so a compaction does not lose it | Same comparison | `grill-<topic>.md` in the scratchpad | 2026-12-18 benchmark: when the file could not be written, 4 of 6 runs ended on the write failure instead of the questions; the skill now asks the round anyway |
| At most 5 questions a round; one line each when 2 cheap decisions remain; restated cost when a costly round is accepted with one word | Same comparison | Round rules | |
| A question a quick run can settle is a fact | pstack lessons (2026-11-18) | Facts and decisions section | |
| Settled decisions outlast the interview | Own (2026-12-05) | Decisions go to the matching core document, unanswered ones to queue tickets | |
| Read what the project already decided before asking | Synergy review (2026-12-18) | `docs/core` and the code graph read before a round | |
| A `Later:` line naming each waiting branch and the risk it guards | Own, from the benchmark's weak spot (2026-12-18) | Round format | The cutover gap in round one went from 1 of 3 runs to 3 of 3. Written as questions, the later items cost the recommendation grader 3 of 9 runs; as bare names, the cutover risk was lost. Name and risk kept both |

The two outside skills measured against it: grilling (the parent) and superpowers brainstorming, which asks one question at a time toward a written design.

**How it was designed** (lean-and-grill spec, 2026-11-10)
- Three outside plugins were compared (a minimal-code ruleset, an answer-shaping ruleset and a design-interview skill). The interview skill was forked and its weak points fixed; the other two became `lean`.
- Fixes: one line of rationale per recommended answer, drawn from facts found rather than restating the answer; the design tree kept in a file so a compaction does not lose it; at most 5 questions a round; a one-line form when at most 2 cheap decisions remain; a restated cost when a whole round is accepted with one word and a decision in it is costly to reverse.
- 2026-11-18 (pstack lessons): a question a quick run can settle is treated as a fact, so it is settled by running and not asked.
- 2026-12-05: on confirmation, settled decisions that outlast the task go into the matching core document, and unanswered questions become queue tickets with the recommended answer as default.

**Key decisions**
- Facts go to sub-agents or lookups; decisions go to the user.
- The trigger phrases of the original skill are kept so it is called the same way. MIT notices are in `THIRD_PARTY_NOTICES.md`.
- The interview ends only when the frontier is empty and the user confirms.

**Added / changed**
Added 2026-11-10. Run-settled facts 2026-11-18. Result persistence 2026-12-05. `docs/core` and the code graph read before a round 2026-12-18, so a settled decision is not asked again. Benchmark the same day (see benchmark.md): when the tree file could not be written, 4 of 6 runs ended on the write failure instead of asking; the skill now asks the round anyway. `Later:` line the same day, after its weak spot: a gap cut from a round by the 5-question cap now shows with its risk before its round comes (score 0.97 to 0.99, phro arm only).
- 2026-12-18, independence fix. Two gap graders demanded a deferred question be asked now, which the 5-question cap forbids by design; they now pass a gap listed for a later round. Each `Later:` item now carries its risk and the answer it leans to. Common score 1.00, tied with mattpocock; a recommended answer on every question 1.00 against 0.78.

---

## lean

**Goal**
One always-on working style for every session and subagent: minimal code and answers shaped for action. It replaced three outside plugins; the injection mechanism is described under Always-on lean injection.

**Idea lineage**

| Idea | Where it came from | How it entered lean | What measuring changed |
|---|---|---|---|
| A ladder of rungs before writing code (needed? exists? stdlib? platform? dependency? one line? minimum code) | ponytail, forked (2026-11-10) | Build section | 2026-12-18 benchmark: on Opus 5.5 the no-rules baseline already reused an existing helper and fixed the root cause in every run, so the ladder showed no gain there. Removed 2026-12-22 |
| Answers shaped for action: the next action first, one question at most | i-have-adhd, forked (2026-11-10) | Answer section, main session only | 2026-12-18 benchmark: replies were about 5 to 15% shorter than the baseline and no arm met an 80-word cap |
| One stated precedence: the user, the harness, process skills, then lean | Own, from the conflicts of three rulesets | First line of Build | |
| Byte budgets (6,000 main, 4,000 subagent) and role-scoped injection | Own: the three plugins injected about 14 KB | `lean.py hook`, later the agent's own tool list | |
| Leave one runnable check behind | ponytail's minimal test rule, reworded | Build section | 2026-12-18 benchmark: the rule that separated lean from the baseline; lean left a test in every run of the root-cause case, the baseline in none |
| Shortcut markers in code, then removed | Own debt ledger (2026-11-10), dropped 2026-11-18 | See Debt ledger | |
| Rules from a model of how agents fail | pstack lessons (2026-11-18): guards are not fixes, test the premise after two failed fixes, revert what a run did not prove, a check must be seen failing | Build and Answer | |
| Remove rules that make the agent cut its own scope | Research on long-running agents (2026-12-17): instruction files that add cost without raising success | 2026-12-18: whole request delivered, every user-facing problem reported, a brief's bar is a minimum | |

The outside rulesets measured against it: ponytail (its parent), karpathy-guidelines (think before coding, simplicity, surgical changes, goal-driven execution) and caveman (a terse voice).

**How it was designed** (lean-and-grill spec, then the pstack lessons)
- 2026-11-10: a minimal-code ruleset and an action-shaped-answers ruleset were fused into one, with a stated precedence: the user's words and CLAUDE.md, the harness, process skills in use (a test-first rule beats the "one runnable check" rule), then lean. Success was set as: sessions behave as before with the originals disabled, each known weak point fixed by a stated rule, and at most 6,000 bytes injected instead of about 14 KB.
- Sections: Build (main session and subagents), Answer (main session only), Report (subagents only), Switch. Subagents get no answer-shaping rules.
- The deliberate-shortcut marker and its scan were first rule text, then removed (see Debt ledger). Build now writes no comments.
- 2026-11-18 rounds added rules from the pstack study: guards and retries are not fixes, test the premise after two failed fixes, move every caller and delete the old path, revert what a run did not prove, a check must be seen failing, inherited claims are checked on the artifact, briefs carry goal and done check, reversible calls are made and named, evidence and how each claim is known, candor, long work in checked units. Two main-only rules moved from Build to Answer to stay under the byte caps.

**Key decisions**
- The solution is chosen by what the task is judged on. The amount of code, a dependency or the effort does not count against a better result (from the owner's corrections of 2026-11-16 and 2026-11-19).
- Never simplified away: validation at trust boundaries, data-loss error handling, security, accessibility basics, anything the user asked for, a calibration knob for physical hardware.
- One intensity only; `phro-lean off` and `on` are per session, with no global off.
- The rules are English plain text without persona.

**Added / changed**
Added 2026-11-10. Renamed-copy switch 2026-11-30. 0.20.0 to 0.22.0 2026-11-18. Self-limiting rules loosened 2026-12-18 on the owner's word, after research on long-running agents: the whole request is delivered instead of a minimal version, every problem a user would hit is reported instead of one topic, a brief's bar is a minimum and risks outside it are reported, a list asked for in full is never cut, and a reason the code cannot show goes to a README or the docs. Not yet measured with and without lean. Typed only from 2026-12-18: its description cost every session, and the switch never needed the skill, since the prompt hook handles it. Measured with and without lean the same day (see benchmark.md). Every arm, lean included, opened a why-question with the missing record before the answer; rewording the answer-first rule left that at 0 of 3, so the wording was reverted.
- 2026-12-22. The ladder, "boring over clever, fewest files" and "minimal applies to the solution" were removed, and "cannot be done" became a claim that needs a different approach tried first. The standard-library rung matched a rule an agent had once copied from script docstrings into a spec and that the owner had to withdraw twice, so "Standard library only" left the scripts' docstrings too. 5 cases, 2 runs an arm, old and new rules: 0.95 each, every grader equal; the new rules took 9.4 turns against 8.0. A one-question test of library choice showed no harm from the ladder either (0 of 6 picked the standard library), so this removes a rule without benefit, not a measured harm.
- 2026-12-18. The brevity grader (a length cap) was removed: a cap fights the rule to report every problem, so it is not an independent metric. Task graders 1.00, tied; code discipline 1.00 against ponytail 0.83.

---

## reconstruction

**Goal**
A long project drifts: features spread over folders, contracts and checks get implicit, and the layout stops telling a newcomer where things are. reconstruction is the periodic reset: the whole project, from its root, rebuilt into self-contained modules and a tree a senior developer grasps in 30 minutes, with nothing that worked before lost.

**Idea lineage**

| Idea | Where it came from | How it entered reconstruction | What measuring changed |
|---|---|---|---|
| Map, plan, apply, verify, undo for moves, printing paths and counts only | restructure (2026-11-05) | `restructure.py` | On two real projects the suite, not `verify`, caught 41 failures from paths built in code, so tests decide |
| Portable feature modules with machine-checkable contracts and a copy test | modularize (2026-11-10) | Section 3 and the isolation gates | The first private run found untracked weights left behind, renamed environment variables, dropped tests and drifting examples; each became a check |
| A bold target that ignores migration cost; the whole root, never a part | The owner's requirements at the merge (2026-12-17) | Section 3 | |
| "Nothing missed" as a check, not a promise | Own | The unit ledger `units.json` and `restructure.py ledger`, which fails on any unclaimed file | |
| Readable in 30 minutes by a senior developer | The owner | Size limits and a cold read by a fresh subagent with only the tree and documents | The first limits failed on a large multi-product repository (32 top-level folders, code 14 levels deep), so depth counts to module roots |
| Seven defects found by its own review | Self-review (2026-12-17) | Untracked data, nested repositories, non-Python isolation, `progress.md` for resume, freeze only writers | |
| The agent's own context as a second subject of the reset | Research on long-running agents (2026-12-17): instruction files that add cost, agents copying stored experience and its errors, contradictory instructions | The `context` ledger list, the audit section with deletion as the default, 5 agent tasks before and after, `WEAKER-TEST` | |
| The code graph's subsystems as a second map | Synergy review (2026-12-18) | Section 2 step 1 | |

The outside skill measured against it: mattpocock improve-codebase-architecture, which looks for shallow modules to deepen and writes the change as a proposal.

**How it was designed**
- Merged on 2026-12-17 from restructure (readable layout) and modularize (portable feature folders), which already shared one move engine and whose procedures pointed at each other by section number.
- The owner set the requirements: before anything moves, a complete list of every contract, test and check, with nothing missed; a bold target that ignores migration cost; every functional unit a module; always the whole project root, never a part; typed only; afterwards a code graph rebuild and a pass over the project goals and core documents; no code comments, with what they would say kept in current development documents.
- The readability bar was first an hour for an experienced developer, then 30 minutes for a senior developer, made checkable by size limits and a cold read in which a fresh subagent with only the tree and the documents must place random units and answer three newcomer questions.
- The first limits (8 top-level folders, all code within 3 levels, a 150-line `structure.md`) failed against a large multi-product repository measured the same day: 32 top-level folders, about 3,000 code files, code up to 14 levels deep, mostly from Kotlin package paths and a copied outside repository. So the depth limit moved to module roots, with a language's own layout inside a module left alone; the top level became up to 10 domains plus role folders; documents became three layers under one 80-line limit shared with compass, whose lint would otherwise fail a longer `structure.md`; and outside code was set apart and exempt.
- Folder names are never fixed in advance: the role folders are named per project, preferring what its languages and team use and avoiding names a tool owns, because the skill must fit projects of any domain and direction.
- "Nothing missed" was made checkable instead of promised: the unit ledger `docs/core/units.json` and `restructure.py ledger`, which fails while any file is unclaimed, any pattern matches nothing, or any listed contract or test is missing.
- Kept from its two parents: the freeze of sessions and scheduled tasks, the worktree branch with a commit per phase, the test baseline run twice with collected counts, pinning untested units first, the per-phase gates (`verify`, import isolation, copy test, the suite) and the folder rules proven able to fail.

- A self-review the same day found seven defects for a real multi-repository project and fixed them: untracked data missing from the worktree, a root that is no repository with repositories inside it (the ledger now reads `.gitignore` there and lists inner repositories by their own git), isolation gates that read Python only (other languages now build alone or are reported unchecked), no way to resume after a compaction (`progress.md`), the code graph indexed under the worktree's path (rebuilt in the main checkout after the merge), a freeze lasting the whole run (now only writers, with a merge offered per group), and a missing `docs/core` (compass init first). It also added the unlisted test and entry checks, one-way dependencies between groups, a rule for experiment folders, one shared lock for Python modules, comments removed in their own phase, and an estimate shown with the ledger.
- Research the same week on what makes agents lose direction on long projects (instruction files that add cost without raising success, agents copying stored experience and its errors, failure piling up across dependent steps, contradictory instructions resolved arbitrarily) added a second subject to the reset: the agent's own context. The ledger now lists every text an agent reads (`context`, checked by `UNLISTED-CONTEXT`), a section audits each entry with deletion as the default and failure lessons rechecked against their cause, and 5 real tasks are answered by fresh subagents before and after to show whether the agent got better or cheaper. `verify` now blocks a test file that lost checks, since collected counts alone miss a weakened assertion, and the cold read stops after three rounds.

**Key decisions**
- Two confirmations from the user: the ledger, then the target. Merge and push stay with the user.
- The ledger is the checklist for the target: a unit with no line in it is a gap.
- Comments that record state, history or reasons leave the code for module READMEs, `docs/core` or the queue.
- The compass refresh runs on the new tree, and the final goal changes only on the user's words; the code graph is rebuilt in full and its subsystems are compared with the modules.

**Added / changed**
Added 2026-12-17, replacing restructure and modularize (0.36.0).
- 2026-12-18, from the hard benchmark case (an order service moved with its tests kept green, `bench/hard/reconstruction`). Every arm kept the tests; phro cost about three times as much and was not ahead. Two of its misses became rules. The target now merges copies of one piece of logic that give different results into the copy the project meant, found from its changelog, commits and tests, and names the merge as a behaviour change; one run had kept all three rounding variants under new names, so the bug stayed. And `modularize.py alone` imports each Python module of a package by itself in a fresh process: a cycle that works only in one import order passed the folder-level `imports` check in one run. It runs in the baseline and is a phase gate.
- 2026-12-18. The documents section checks that every path the documents name exists (`R map` lists no `dangling` line in a file the reconstruction wrote), after the hard case caught a README naming a moved file. The test-path grader stopped counting in-memory probe paths. Moving the 70-file repository: 7 of 7 graders in all 3 runs, against 6.7 and 6.3.
- 2026-12-22, from the owner's question whether it clears instructions that hold the AI back, follows moved paths into the project's plugin copy, and trims the AI tools. A trial move on a made-up project showed it did not: the copy was rewritten before the merge, full and `~/` paths and globs stayed old, `verify` still passed, a plugin file naming its own `scripts/graph.py` was rewritten, and the context audit came after the target. Limits and tools are now judged before the target, by whose rule each is (`limits.py`, `tools.py`, `walls.py`); outside files are drafts until the merged files are there (`outside.py`), which replaced `also` in the move plan; `map` leaves worktrees out, which had counted 11 files as 23; and old mentions are read in the core documents too.
- 2026-12-22 (0.48.0), the audit rules before and after, three fresh Opus sessions each on a made-up shop: a cap with no known author was kept as the user's by the old rules in all three and asked about by the new ones in all three; the new ones left a failed attempt with what would reopen it in all three, the old ones in none. Only the audit ran, not the whole skill. Two of the new runs found by reading a Korean ban the scan had missed, so the ban pattern now takes any verb; on a real project's agent files the old pattern had missed 54 lines.
- 2026-12-22, three gaps found by trying it on made-up projects. The decision queue and `.claude/settings.local.json` kept old paths while the checks said nothing was left: both are on no branch, so `outside.py` now carries them. A root that is no repository was moved in place, with `undo` as the only way back: `shadow.py` gives it a branch from a record kept outside the root, and `apply` refuses without it. The ledger said nothing about goals: each unit now names the ones it serves, and units without a goal and goals without a unit are put to the user. No full run with a model yet.

---

## graph (code graph: `scripts/graph.py`)

**Goal**
Answer two questions cheaply when continuing project work: what depends on this symbol (`impact`) and where is something done (`find`). Nothing from the graph is put into the context in advance; the model pays only when it queries.

**Idea lineage**

| Idea | Where it came from | How it entered graph.py | What measuring changed |
|---|---|---|---|
| Exact symbol search with short answers | gortex | `find` on names | On 10 exact queries both found every file; graph.py used a median 132 tokens, gortex 282 |
| No daemon, document links, community clustering, EXTRACTED and INFERRED edges | graphify | One SQLite file per checkout, headings as sections, Louvain subsystems, edge marks | |
| Concept search ranked without a model | Own | Ranking over names, docstrings and sections | The weights were fitted on the 10 paraphrases they were scored on; the 2026-12-18 held-out set re-measures them |
| Pay only when asked | Own: nothing enters the context in advance | One standing rule (about 115 tokens) and an Edit hook that names up to 6 users of a function about to change | In 13 days no session but its builder ran `find` or `impact`, so creator, grill and reconstruction now call it |
| Documents as first-class | The owner's question (2026-12-18) | `impact` on a document or section, dangling paths on a document edit, documents in subsystems | |

**How it was designed** (handoff and README)
- Two public code-graph tools were compared and their strengths taken: exact-search accuracy and short answers from one, and from the other a daemon-free structure, document links, community clustering and extracted-versus-inferred edge marks.
- Benchmark on a copy of this repository (498 files), 20 queries (10 exact names, 10 paraphrased docstrings), counting whether the defining file is in the first five files of the answer:

  | | exact | exact median tokens | paraphrase | paraphrase median tokens | index | disk |
  |---|---|---|---|---|---|---|
  | graph.py | 10 of 10 | 132 | 8 of 10 | 300 | 9.9 s | 77 MB |
  | one public tool, with a daemon | 10 of 10 | 282 | 7 of 10 | 2,558 | 31.9 s | 264 MB |
  | other public tool, no LLM | 10 of 10 | 1,832 | 4 of 10 | 1,864 | 54.3 s | 18.5 MB |
  | grep | 8 of 10 | 305 | 2 of 10 | 416 | | |

  The ranking weights were fitted on those same ten paraphrases, so 8 of 10 is a fitted number. Re-measured on 2026-12-18 on 15 unseen queries (see benchmark.md).
- Design choices from the handoff: one SQLite file per checkout in the user's cache folder, nothing written in the repository, only changed files re-read per query; Python parsed with `ast`, other languages with tree-sitter installed by `graph.py setup` (hash-pinned) and only on the user's yes; documents linked without a model (headings become sections, backticked names become links), with converted documents handled only by the background index; communities by Louvain clustering over calls and imports.
- Not made a skill, to avoid listing cost and call competition. The standing rule is one line (87 tokens measured); a `PreToolUse` hook on Edit names up to 6 users of a function about to change, once per symbol per session. The hook was planned to wait for a measured skip of the rule and was added on 2026-12-05 anyway.
- Visualization and wiki generation were left out of the first design (2026-12-05) and clustering kept; visualization came back on 2026-12-17 as a board page only, sent to the page and never to the model.
- Fixes found in use: background child windows on Windows, minified files and name-only edges inflating subsystems, non-terminal output lost when relaunching in the venv, symlinked interpreters on Linux.
- 2026-12-18: terminal windows still flashed on every session start. The background index was started detached, so it had no console; on Windows `isatty()` is true for the null device, so the index took the terminal branch and relaunched itself in the venv without the no-window flag, and a console-less parent's child gets a new visible console (a Windows Terminal window, seen with a window watcher). The index and the reader's daily prune now start with a hidden console instead (`CREATE_NO_WINDOW`), which every child inherits; a test keeps `DETACHED_PROCESS` out of both.

**Key decisions**
- Every edge is marked EXTRACTED (the source states it) or INFERRED (name match only); more than three same-name candidates are not linked.
- An answer is cut at 2,400 characters (about 600 tokens).
- Licensing of the compared tools was not weighed in this work, by the owner's instruction.
- Fixes go to the original and reach copies through `update`; the copy is not edited.

**Added / changed**
Added 2026-12-05. Non-git folders, Korean search, Kotlin, edit hook, area line 2026-12-05. Board Code map 2026-12-17. Subagents with a shell get the rule, and creator, grill and reconstruction call it, 2026-12-18: in 13 days no session but its builder ran `find` or `impact`, although the rule reached every session.
Documents as first-class, 2026-12-18 (0.38.0). The owner asked whether the graph catches documents as well as code; on a large project it held 2,201 documents and 41,108 sections, but `impact` on a document path failed (`goals.md` was read as a symbol named `md`), the edit hook ignored documents, subsystems held code only, the rule spoke of code only and a folder of documents alone never got it, and plain text and notebooks were not read. Added: `impact` on a document, a section or a code file; the edit hook names up to 3 document sections of the symbol and, on a document edit, the paths the new text names that are gone; documents join the subsystem whose code they name at least twice; the rule covers documents and reaches any indexed folder; `.txt` (prose only) and `.ipynb` are read. The rule grew from 87 to about 115 tokens. Gone paths count only names that look like paths, so `on/off` or a bare `SKILL.md` is never reported. Document retrieval re-measured the same day on 40 new queries from randomly sampled sections (20 to tune, 20 held out): on the held-out 20 the right document came first 10 times (grep 8) and in the first five 18 times (grep 15), with the ranking unchanged; the earlier "no better than grep" rested on 5 queries, so no document ranking change was made.
Subsystem names and a missing docstring, 2026-12-21. Writing the skill guide showed `graph.py` in a group named `tests (test_reader_gate)`: test files outnumbered code in the group and gave it their folder. The name now comes from the group's non-test files. The same run showed `find` missing `doc_extract` on a plain description of what it does, because the function had no docstring and ranking weighs names, then docstrings; it has one now.
Text past 3,000 characters and documents under conversion, 2026-12-22. An audit on a large project (1,587 code files, 372 office, pdf and Hangul files, 2,201 Markdown files) found that each section kept only its first 3,000 characters: a quarter of the Markdown text and, in small samples, 93% of hwp and about two thirds of hwpx and pptx text could not be found. Long sections are now stored in parts, each with its own line. On six-word phrases taken from past the old limit, the right file came in the first five for 18 of 20 office and pdf files (5 before) and 37 of 60 Markdown files (6 before); the 55 saved queries of the earlier benchmarks scored exactly as before. The edit hook looked symbols up at the lines of the last refresh, so after lines moved in a session it said nothing; it now reads the file as it stands. While documents were converted the index stayed locked, and an edit waited up to 17 seconds; conversion now runs outside the lock. Converted text goes to the reader's cache instead of being thrown away, a document that could not be read is named in `status` with its reason, and an answer says how many documents wait. An index built before this is read again once, its converted documents over the next few session starts. The same audit found no session that used `find` or `impact` for its own work in 17 days, so whether the graph saves tokens in real work is still not shown.
A hook that would add the graph's answer to a search was measured before building and not built, 2026-12-22. The bar was set first: an answer for 30% of searches across files, the file opened next named in half of them, and twice as many characters saved as added. Replayed on the 302 such searches of that project's sessions since 2026-12-05, against the index as it is now: an answer for 51 (17%), the next file named in 10 of 22, 19,026 characters added against at most 12,880 saved. Most searches were for phrases, numbers, Korean text or regular expressions in documents, not for symbols.
The standing rule was compared with a shorter one that names only what grep cannot do, and with no rule, 2026-12-22: 54 fresh Opus 5.6 sessions, 3 on each of 3 questions answered in one of 14 Word files and 3 lists of callers to check. Both rules led to `find` in 9 of 9 Word sessions and `impact` in 9 of 9 caller sessions; every answer was right in all three arms. Against no rule, the Word sessions took in 28% fewer characters of tool results with either rule and cost 12 to 17% less, inside the spread between runs; the caller lists showed no difference. The rule was left as it is: its wording does not explain why the long sessions of the audited project never used the graph. After `find` the sessions still opened the Word files with their own scripts, since its answer showed how a section begins and not the sentence that matched.
The matching sentence in a document's line, 2026-12-22. Measured on the same three Word questions, 9 sessions, against the 9 with the rule above: scripts run on the Word files fell from 18 to 10, calls from 5.4 to 4.3 a session and total tokens by 19%; tool result characters and cost stayed level, because a session still reads the other documents for a rule that contradicts the one found. Every answer was right. The first run showed a fault: digits split out of a Korean word (`2등급`, `1차`) were searched on their own and brought unrelated code in place of the document in 4 of 6 sessions on one question; digits and single letters are no longer split out. A note that Read opens these files was tried and left out: 12 scripts against 13 without it, and more characters.

---

## reader (document reader: `scripts/read.py`, `scripts/reader/`)

**Goal**
A `PreToolUse` hook on `Read` notices that Claude is about to read a document it cannot read as text, converts it to compact Markdown with images extracted to files, and hands Claude that file instead, spending fewer tokens than the original read. It covers more than 60 extensions, converts on the machine and installs nothing without the user's yes.

**Idea lineage**

| Idea | Where it came from | How it entered the reader | What measuring changed |
|---|---|---|---|
| Measure every engine before building | Own bench spec (2026-11-11): about 11 engines and helpers, three corpus sources, fidelity and calibrated tokens on two axes | A benchmark kept outside the repository as the yardstick | No engine won a format on every axis, so the reader was rebuilt instead of wrapping one |
| Per format, a base reader plus items taken from others | Reverse engineering of dochan, kordoc, docling, xberg, anydoc, markitdown and others (MIT, BSD, Apache and MPL code ported; GPL and AGPL as format knowledge only) | One parser per format and one renderer | Success bar per format: fidelity at least the recommended route's minus 0.01, tokens at most its plus 5% |
| Text instead of page images for pdf | Own spike on 26 files | pypdfium2 in an opt-in venv, a stdlib parser as fallback | Text alone cost about 41% of the image-plus-text read |
| Diagrams as Mermaid | A published flowchart benchmark (76.61 from the image, 82.04 from Mermaid text) | Connected shapes become a flowchart | |
| OCR text only where it is trusted | Own 30-page spike | Trusted pages as text, doubtful pages as text plus image | |
| A Read hook so nothing is called by hand | Own | `PreToolUse` on Read swaps in the Markdown | 84 ms median per read |
| A real corpus round | About 13,000 private documents | Failures classified and fixed | 55 files moved from unsupported to ok and 32 from damaged to ok |

**How it was designed**
- Measure before building (bench spec, 2026-11-11). Survey, clone and install every engine and helper (about 11 document engines, converters, a database reader and Claude's own `Read` as baseline), build a three-source corpus (generated with known answers, public test files, the user's real documents never copied into the repository), score fidelity and calibrated tokens on two axes with no blended score, and write one report per format family. Token estimates were calibrated against real Claude runs on Korean text, English text, tables, images and scanned pages.
- Decision to rebuild, not wrap (engine spec): no engine won a format on every axis, so reverse engineering of the engines' sources produced a table of a base reader per format plus items taken from others; the bench stays as the yardstick. Success bar per format: fidelity at least the recommended route's minus 0.01 and calibrated tokens at most its plus 5%.
- Phased delivery with one spec per phase: 1 zip-and-XML formats and the gate; 2a hwp and doc; 2b xls, ppt, xlsb, rtf; 2c docx, pptx, xlsx and variants (the bench showed the engine matching or beating the skills' own read routes and saving the skill load, about 2,085, 7,368 and 2,134 tokens for docx, pptx and xlsx); 2d pdf; 3 WordPerfect, Kindle books and iWork; 4 djvu, Access, Publisher, Visio binary, Project.
- pdf evidence (2d spike on 26 files): Claude's own `Read` sends every page as an image plus a text layer, about 2,600 tokens a text page; text alone cost about 41% of that (560,869 against 1,377,072 calibrated tokens), with dense English pages gaining almost nothing. Share of words found in the spike: pypdfium2 0.977, a stdlib port of one engine's parser 0.898, a third library 0.957, hence pypdfium2 as optional engine in a plugin-managed venv created only on the user's yes, with the stdlib port as fallback.
- The standard-library-only rule was dropped on 2026-11-14 and restated 2026-11-16: the bar is token efficiency, compute efficiency and AI understanding, and a library is used wherever it measurably wins, installed only with the user's yes.
- Content-gap phases after phase 4, each with its own spec: diagrams (connected shapes become a Mermaid flowchart, or a nested list for a tree; on a published flowchart benchmark one model answered 76.61 from the image and 82.04 from Mermaid text, and vision is weakest at edge direction, which connectors carry); metafiles (WMF, EMF, PICT, WPG, TIFF become PNG plus the picture's own text, because in the corpus 15 clip-art WMF pictures had no text record and 8 to 322 drawing records each, so text alone left them empty and a PNG alone forced an image open to read a label); OCR (a 30-page synthetic spike showed OCR gives exact, quotable text everywhere but saves tokens only on sparse pages, so a trusted page goes out as text only and a doubtful page as text plus its image).
- Windows OCR is called in-process through ctypes, not through a shell: the only shell that loads the WinRT types is in maintenance, execution policy can block it, and a hidden shell spawned by a hook draws security-tool attention.
- mpp: first an opt-in venv with a Java library (phase 4), then on 2026-11-23 a native port of the same library's file reader under its LGPL licence (the only format allowed an LGPL port), matching the library's output on 606 of 609 of its test files and refusing the 3 password-protected ones as it does.
- Audit and corpus rounds (2026-11-22 to 2026-12-05): six audit reports drove nine parallel streams (delivery, charts, sheets, Hangul formats, Word, slides, diagrams, pdf, OCR and e-books). Decisions included pipe tables without outer pipes (13.6% fewer sheet tokens), merged cells as a pipe table plus a `Merged:` line or a compact HTML table, one stable partial result when a time limit cuts a conversion, and VBA source kept out of the main text as an asset. A run over about 13,000 real documents from a private corpus classified failures and moved 55 files from unsupported to ok and 32 from damaged to ok.
- Lessons recorded: delegating fix rounds to a model subagent circled the same spot, so implementation was done directly and only review delegated; mutation checks must run the full tests of the mutated tree; a first guess of 3 bytes per token for the Read size limit was wrong (a numeric grid is about 1 byte per token) and was recalibrated on 30 samples; a ruling made without a sample file was re-read when the real file appeared.
- 2026-12-15: `read.py fetch <url>` downloads and converts a document on the web (and a zip of them), because an agent with only a web fetch tool wrote such documents off as unreadable.
- 2026-12-22, hwpx against Hancom's own print: 953 documents of the rhwp repository come with the PDF Hancom 2020 to 2024 made from them, so the reader was scored on what was printed, built on one half and scored on the other. The text was nearly complete already; four things were wrong or silent. Equations: a script takes everything written without a space (`4^n-1` is 4^(n-1), read before as 4^n - 1), and a command may touch what follows it (`root10`, `rmP`); scripts left as written fell from 2,649 to 16 of about 12,000, and what stands in each script now matches the print. A note lost the letter of its number, a master page's text was not read, and a nested table dropped blank cells, which moved values to other columns in 67 of 487 rows, now none. The output is 1% shorter. The equation glyphs in Hancom's PDF carry their size and place, which made the check possible without looking at pages.
- 2026-12-22, hwp the same way: 607 `.hwp` documents with Hancom's PDF. The two gaps known from hwpx were closed (master pages, the letter of a note's number). Reading what the grader could not match showed three that nobody had named, in hwpx as well: the number of a caption was dropped (`그림 1` read as `그림`), private-use characters reached the reader as nothing (`☑ 적합` lost its check mark, so which box was ticked was gone), and overlapped characters were skipped whole (the ①, ③ and ④ of a regulation's paragraphs among them). On the half kept closed, private characters left fell from 1,494 to 77 and caption numbers missing from 356 to 17, the 17 being words the PDF breaks across lines. The first grader could not see any of it, because it dropped private characters from both sides before comparing. An independent refuter then found eight faults, three of them new with the change (3.x page numbers written as 0, a half character that lost a whole file, two headings), and showed that the grader still passed a swapped symbol; the answers now stand in a list made by eye, apart from the reader's table.

**Key decisions**
- A document never reaches Claude as raw binary: the gate swaps in the Markdown or denies the Read with a reason. Failure for pdf passes through to Claude's own Read.
- Editing and creating office files stays with the built-in document skills; every converted read says so in one sentence, and `PHRO_READER_OFF` hands extensions back.
- Hidden content is left out and counted, and `--hidden` shows it. A value outside a format's specification is `unsupported`; only broken structure is `damaged`.
- Licences: MIT, BSD, Apache and MPL ports are credited in `THIRD_PARTY_NOTICES.md`; GPL and AGPL code is format knowledge only.
- One parser interface per format and one renderer, so output rules live in a single place. Output is cached by document bytes plus the reader's own source.
- Always-on cost is nothing in a session that reads no document, and one Python start per read (84 ms median measured).

**Added / changed**
Gate and first formats 2026-11-11. Phases 2a to 4 2026-11-12 to 2026-11-17. Diagrams 2026-11-18, metafiles 2026-11-18, OCR 2026-11-19, audit improvements 2026-11-22, native mpp 2026-11-23, corpus fixes and long-word rule 2026-11-27 to 2026-12-05, `fetch` 2026-12-15. A floating picture in rtf (the `\pict` in a shape's `pib` property) read 2026-12-18, found by the benchmark rerun: no earlier version had read it. The same day an epub's cover page (a spine page with no text that is the guide's cover or shows only the package's cover image) is left out instead of sent as a picture: the benchmark's generated book went from 5,010 to 1,639 tokens; its score fell from 0.97 to 0.89 because the cover had been counted as a picture the book lost (reader 0.10.1).
Search and Hangul headings, 2026-12-22. A review of the whole reader ran the 588 kept documents (53 refused, nearly all encrypted, cut or mislabelled files) and the generated documents against their answers (nothing lost that the source file holds), so parsing was not where to go on. Two gaps came from use instead. In real sessions since 2026-11-15, 60 Reads went through the reader while 244 commands opened documents with their own scripts, 138 of them to find or check a phrase: `read.py grep` does that for every format, and the session-start hint names it. Replaying 28 of those searches took commands a third as long for answers of about the same size; whether sessions choose it is not measured. And Hangul reports had no structure: of the long hwpx and hwp files in the kept set, 28 of 32 had fewer than three headings, because their authors set headings by size and bold. They are now found that way: on a report kept in both formats, 38 of the 42 found are headings of the Word copy, and of 57 Hangul files of a real project the long ones without structure fell from 12 to 2, both all-table forms, with no false note or sentence added.

The automatic path, 2026-12-22. A pilot with agents on a real project showed a Read of a docx failing with the plugin on: Claude Code (2.1.300 and 2.1.333) refuses the extensions of its own binary list before any `PreToolUse` hook, so docx, xlsx, pptx and epub never reached the reader, while pdf, hwp and hwpx did. The unit tests could not see it, since they call the hook directly. A `PostToolBatch` hook now converts what was refused. The same day a shell command that opens a document with its own code began to be told where the text is, and the graph began to link documents that have no backticks: by a code file's name, and by an identifier only when the document names such a file. The first version linked every identifier, and on a real project more than half of the new links were a telecom standard's own terms that happened to match a class; a guess from the last part of a dotted name was dropped for the same reason (364 of 534 such links were `.json` file names).

---

# Other skills

## compass

**Goal**
Long work buries a project's original goal under local detail. compass keeps goals, architecture and what was ruled out in short documents under `docs/core`, and every session and fork of the project starts from them.

**How it was designed** (from commit history, the debt spec and the pstack spec)
- Built on 2026-11-05 as a pair with restructure. A `SessionStart` hook prints the index (`docs/core/README.md`) into every session and fork; a refresh keeps the documents current.
- Closed silent failures the same day: the hook ignores a `docs/core` without `core.json`, survives an unreadable index and cuts an oversized one with a pointer. `status` records when it looked and `stamp` uses that time, so a file saved during a refresh stays stale for the next one.
- Effect test on a made-up project (32 runs, new sessions only, with the hook and without it, both with the documents on disk): an open question that does not look like it needs the repository was answered 4 of 4 with the hook and 0 of 4 without; turns 49 against 85; cost $1.01 against $1.10. Flagging ruled-out work was 6 of 6 on both sides, because both read `goals.md`.
- The same test showed a failure: sessions repeated a wrong value from the index without opening the code (5 of 16 with the hook). That produced the rule that the index holds no number or setting the code holds, and the hook text that the user outranks the documents and the code wins on facts about itself.
- Compaction handling: a summary reaches a hook only on `PostCompact`, which cannot call a model or reach the session. So the hook tells the session that already holds the summary to compare it with the documents, and no extra run is paid. In 0.21.0 this gained two clauses: documents take only what the user said or a file shows, and a claim in the summary that something passes is checked on the artifact first.
- A debt scan was added on 2026-11-10 and removed on 2026-11-18 (see Debt ledger). 0.22.0 added a rule sweep to the refresh: a work rule with no named enforcer is checked against the problem log, reverts and feedback memories, and a repeat opens a can-wait ticket proposing an enforcement.

**Key decisions**
- Runs only when typed. The daily refresh is one scheduled session per project, set up only after the user agrees.
- A refresh cannot edit the final goal; `lint` flags it as `goal-changed` and only `stamp --accept-goal` after the user says so clears it. The final goal comes only from the user's own words.
- The index is capped (40 lines, 2,500 characters); documents state what is true now, with no change history, and a fact has one owner.
- Session transcripts are never a source, since they can hold private data. `usage` is the only script that opens them, and it prints counts.
- A rule that something enforces names the enforcer in parentheses, and when the enforcer makes the mistake impossible the rule goes (with the user's yes).

**Added / changed**
Added 2026-11-05. Queue rule moved out to `queue.py` 2026-11-10. 0.20.0 to 0.22.0 on 2026-11-18. 2026-12-22: forks get the index again (Claude Code 2.1.214 gave a fork its own start source, `fork`, which the hook's matcher did not name, so a fork ran no start hook), and a session opened in a subfolder or a worktree gets the main checkout's documents (`scripts/project_root.py`). The same day, goal ids (`scripts/goals.py`): on a real project a goal the user had added on 2026-12-02 was still in neither `goals.md` nor the index 20 days later, a goal dropped in one session was unknown to the sessions already running, and nothing tied a ticket to a goal. Decided with the owner: flat numbers that are never reused, state read from the file and not from a field, edits by hand and no new command (in a month `log` ran 11 times and `pause` never), a drop only on the user's word with the quote checked by `lint`, short-term goals changed by any session, and `--goal` required with `none` allowed. The current goals left the index, since the hook reads them from `goals.md`. Not solved by this: a goal nobody writes down, apart from the count of work under `none`. That goal had been missed although its session compacted 7 times afterwards and got the update instruction each time; it reached a feature document and never `goals.md`. So the instruction after a compaction was measured, on `claude-opus-5-5`, with made-up projects: 5 cases where the user adds, changes or drops a goal while asking for something else, 5 with nothing that is a goal, 2 runs each. With a short summary (about 3,000 characters) the old text recorded 8 of 10, the text with goal ids 9, a direct question 10. At real size (a summary of 13,000 characters and 38,000 of other hook text) it was 1, 4 and 10 of 10. A checkpoint command added to the question changed nothing for the goals and ran in 15 of 20 sessions, so it was not built. The question as shipped, with the older rules on evidence and `lint` kept after it: 9 of 10, and no goal invented in 10. The cases and the question have one author, so real projects may do worse. Still open: a session that never compacts is never asked. Later on 2026-12-22 every instruction was read for rules an agent sets on itself. What was ruled out had been listed in the index by name, and `goals.md` often gave no condition or "when the user reopens it", so an old failure read as a ban: with a better sensor at hand, 0 of 6 sessions proposed the method that had failed on a worse one, and 6 of 6 did when the attempt named what was tried, when, and what would change it. `lint` made this worse, since it refused the date that lets a later session judge the attempt. So the user's decisions (their words) and failed attempts (`tried:`, `reopen:`) are now two kinds, both sent by the hook with their conditions. With the hook's real output, 6 of 6 sessions took the reopened attempt, and with a decision of the user whose facts had changed, 6 of 6 kept to it and told the user. The first goal ids had also let a session lower a figure in its own goal or delete a goal as done; both now need the user's words or a proof.
- 2026-12-22, what a session writes no longer turns into the user's word. A rule a skill added to the index read like the user's standing instruction, which only the user drops; it now ends with `(session: why; drop when: fact)`. Fresh Opus 5.5 sessions, 5 per arm, told that a hook now does what the rule asks: the old wording kept the rule 5 of 5, the marked one was dropped 5 of 5, and an unmarked rule was kept 5 of 5. `lint` told sessions to delete a dropped item with neither the user's words nor an attempt behind it, and 5 of 5 deleted one that said the user had decided it; with `unconfirmed:` 5 of 5 kept it, none with an invented quote. A closed path in a feature document is now flagged (`closed-here`): on three real projects it named 3 lines, all true.
- 2026-12-22, goals without ids no longer switch the goal functions off in silence. On a real project 23 items had none, so no session received a goal and none was told. Each session start now says so and names the refresh. `queue.py board` prints an `IDLE-GOAL` line for a live goal with no logged work for 14 days, so the drift line starts from a count; work nobody logged is not seen by it.

---

## diagnose-tools

**Goal**
As capabilities accumulate, a project loads many plugins, skills, agents, hooks and MCP servers. diagnose-tools inventories them with measured session cost and real use, finds overlaps and token leaks, and proposes what to turn off, merge or bound for that project only.

**How it was designed** (from commit history and README)
- Added 2026-12-01 and it absorbed the earlier `audit` command. `tools.py` measures cost from what the project's latest sessions actually received (listing attachments, including sessions in linked checkouts) and counts use from transcripts, newest first up to 2 GB, plus the global use counters.
- Overlaps are judged by request, not by word similarity: on a real listing, word overlap found 8 of 25 overlapping pairs and a model reading the whole listing found 22 to 25. Each group is labelled same job, partial overlap, complementary or false positive, and a partial overlap gets an "A when ...; B when ..." sentence.
- The skill has a contract (`CONTRACT.md`) agreed with the user on 2026-12-01, with free, judge and human criteria and four boundaries, and eval cases on a made-up config and web app.
- A follow-up the same day gave every partial overlap its own column for the boundary sentence and made the evals run without a shell, since an eval on Windows gets no Bash. Quality results are stored as `accepted.json`.

**Key decisions**
- Runs only when typed. At most five proposals, ranked by tokens saved, each with its evidence, the setting to add and the line that undoes it.
- Settings go only in the project's `.claude/settings.local.json`; no global setting and no file is changed before the user picks.
- "Change nothing" is a valid result. Items marked `hold` (too new or too little read) are never proposed for removal.
- Refused proposals are recorded with their reason so they are not raised again.

**Added / changed**
Added 2026-12-01; two follow-ups the same day.

---

## inbox

**Goal**
The owner answers any waiting decision from one place, one ticket at a time, and the answer reaches the session that asked, by its exact id.

**How it was designed** (work-queue and ticket-routing specs, 2026-11-10)
- Faults found before the routing spec: ticket `session` fields held three forms of the id; delivery worked only for an exact listed id, so about half of the answers never arrived; and an answer typed into another session's chat was neither recorded nor routed.
- Decision: routing is done by hooks and `queue.py` with no model in the middle. A resident broker or MCP server was rejected because it would re-read what the answering session already holds and cannot wake a session, since session messaging is a tool only a session holds.
- Delivery: `queue.py deliver` prints the exact target and message and the session sends it with its own tool. If the tool refuses the target, nothing else is needed: the asking session's hook pulls the decision on its next prompt.
- The page the inbox once published as a private page was replaced on 2026-11-10 by a local board page (see show). A `drop` answer was added for tickets no longer needed.

**Key decisions**
- One ticket per message, highest priority then oldest first. The skill never decides for the owner and never edits a ticket by hand.
- The asked session acts on the ticket file, not on the message text, because messages between sessions are data.
- Blocking and can-wait are separated by `ask --default`, so "waiting on you" means a session is really stopped.

**Added / changed**
Added 2026-11-10; routing and drop the same day. Waiting tickets from the `WAITING` lines of `board` 2026-12-18, instead of reading the whole `board.json` (15 KB on a real project) each call.

---

## init

**Goal**
Bring the plugin into a project for the first time: the project's own copy, a queue of the owner's decisions and the queue panel.

**How it was designed** (from commit history and the work-queue spec)
- Step list in the spec: make the copy, create the queue repository, publish an inbox page, install the panel. Publishing was dropped on 2026-11-10 when the page became local, so `init`, `inbox` and `show` publish nothing.
- The panel ships as a sibling plugin because a plugin's panel state belongs to that plugin's name and each project's copy has another name. `init` registers it for one project only.
- New copies write `"daily": false` into `origin.json`.

**Key decisions**
- Run once per project, only when typed.
- Nothing from the project is put into the plugin's own files; the queue lives in the project.
- Panel installation uses local scope so other projects are unaffected.

**Added / changed**
Added 2026-11-10.

---

## show

**Goal**
Open the project's board beside the chat: decisions waiting on the owner, running work and a rough map of the core documents.

**How it was designed** (from commit history and the work-queue spec)
- First a published private page; on 2026-11-10 replaced by `ui/board.html`, served from the machine by `queue.py serve` on a local address and filled on each refresh from `queue/` and `docs/core/`. Nothing is published.
- Answers and drops from the page go through the same `decide` and `drop` commands, require the token the page was served with, and check a local host and origin.
- The skill writes a `work-queue` entry into the project's launch configuration and starts it in the browser pane, falling back to a printed address in a terminal session.
- 2026-12-17: a Code map section draws the code graph's subsystems and one symbol's callers on the page only (see graph.py).

**Key decisions**
- A page costs no model tokens: it reads files and the index, and nothing from the graph enters the context.
- The final goal shows the owner's quoted words under their labels.

**Added / changed**
Added 2026-11-10. Code map 2026-12-17. The waiting count from `board` output 2026-12-18.

---

## update

**Goal**
Bring a newer original of the plugin into a project's own copy while keeping every file the project added or changed. Updates flow one way, from the original into the copy.

**How it was designed** (from commit history)
- `clone.py sync` exists since 2026-11-05; the skill was added 2026-11-11 so "`<copy> update`" is a request the model recognises. A `--dry-run` shows what would change before anything does.
- 2026-11-16: a kept file the original also changed prints as `kept-changed` with the original's commit range until `clone.py merged` records it as taken; a file the original deleted prints as `kept-removed`. This closes the case where a project's edit silently hid an upstream fix.
- 2026-12-05: `tests/route_cases.json` is merged as a union by id.

**Key decisions**
- Nothing is copied back into the original, so the original can be pushed as it is.
- Each `kept-changed` file is offered to the user for a merge; without a yes the next update names it again.

**Added / changed**
Added 2026-11-11. Kept-changed 2026-11-16. Case merge 2026-12-05.

---

# Skills removed or merged

## search

**Idea and sources**
Built as the plugin phro-search from 2026-10-30, moved in on 2026-12-22 at version 0.8.0 on the owner's word: creator researches before it builds, and a project's private terms should be guarded wherever the project's own copy runs.

**Changes**
- 2026-12-22: the skill, ten scripts (`scripts/search/`), four agents and the guard came over by script, with only names and paths changed. Of the 431 tests, the 391 of what moved run here one by one; the test runner learned unittest classes for it, since it had counted such a file as one test. The rest measure phro-search's own evals and stay there with `dev/` and `evals/`.
- The list of private terms keeps its place, `~/.claude/phro-search/forbidden.txt` and a project's `.phro/project.json`, so no list has to be written again. With a real project's list of 17 terms, the moved hook blocked all 17 in searches and in percent-encoded addresses.
- 2026-12-22: `fetch.py` reads Hangul and Office files through the document reader. Before, it refused them by type, so a Korean public body's report posted as hwp could not back a claim. The kind is told from the bytes, since such download addresses often carry no suffix.
- 2026-12-22, after a scan of 60 research tools: `indexes.py` and instruction files in the scan's digests. An earlier dig on Korean meeting speech had searched in Korean and still missed 4 of 10 core sources; its searchers had been asked for papers, and the missed ones were dataset pages and a repository. So the searcher brief now asks for data and tools by their own page, and the script asks ten indexes for four kinds.
  - Measured against three expert lists with the same queries, rows shown being equal: on meeting speech, the first 20 rows of each kind held 11 of 80 listed sources and 5 of 10 core ones, against 1 and 0 from `chain.py topic`. That took 6 queries, chosen with the list already seen; 4 of them gave 9 and 3. For papers alone at 40 rows, over three topics: 20 found against 10.
  - Fusing the lists alone lost to citation order on satellite fire detection (2 of 11 core at 40 rows against 4), because a field's canon often sits in one list; adding the citation order as one more list raised the total at 40 rows from 15 to 18 (10 by citations alone). On a fourth topic that let much cited works off the topic lead, so only a paper whose title has two thirds of a query's words gets it: 20.
  - Naver and KCI are left out: their robots.txt refuses it. Semantic Scholar often answers 429 without a key, and a failure is printed as one.
  - Not measured: a whole dig with it.
- 2026-12-23, how a scan picks repositories. `discover` kept the 300 most starred, so on a crowded topic (AI research tools, 1,381 found) 62 of the 334 repositories a model called relevant without seeing stars were left, and on a niche one (repairing broken text, 450 found) 70 of 128. Now every candidate with at least one star is kept, readers judge relevance from the name and description alone, and `repos.py rank` orders the relevant ones by the sum of the log of the stars and the BM25 match with the queries, each out of 100.
  - The floor of one star is the owner's choice. Its price on the niche topic: 253 of the 450 have no star, among them 99 of the 128 relevant ones and 4 of 6 tools known to be strong. On the crowded topic it drops 14 of 334. A floor of 20 would have left 4 of 128 and 1 of 6.
  - Run for real once: one reader over 197 lines, every line covered and every name found. The crowded topic was ranked from the earlier labels. Not measured: a whole scan with it.
- 2026-12-23, two checks by script before a report's reader is spent, tried first on 35 past reports with 1,595 cited statements. `prose.py brief` names each number its evidence does not hold: 35 statements listed (2.2%), and 319 of 402 numbers changed on purpose were caught (79%). Of 14 of those read, most were sums and differences the writer worked out, a cited work's year, or the user's own counts; so a line is something to look up, not a fault.
  - `report.py` names quoted sources that hold the same text, to be counted once. On 49 views it named 7 pairs: two versions of one paper, two patents of one family, a rule and its reprint, two pages of one site, two handbooks and two exam pages of one publisher, and one false pair, where the quote was a bibliography entry both papers have.
  - Left out after the same trial: a check of negation listed 48 statements, and every one looked at (about 40) was right as written, while it would have caught 36% of flipped ones; a check of direction (rise against fall) listed 5, all wrongly.
- 2026-12-23: `fetch.py` keeps a short source-code or settings file, since a 1,169-letter build script was refused as too short for prose; an empty one still fails. `indexes.py` asks Semantic Scholar only when `SEMANTIC_SCHOLAR_API_KEY` is set, and says it was skipped otherwise.
- Not done: phro-search stays on until every project's copy holds the guard. Whether the skill still fires as well among this plugin's own has not been measured.

## upgrade-uiux

Walked an interface in a real browser with seventeen vendored guides and a menu. Added 2026-12-05, moved on 2026-12-22, on the owner's word, to a repository of its own, phro-uiux, and rebuilt there around using the product as its user would. It had not been typed once outside its own benchmarks, and its measuring script read no color outside `rgb()`. Its design history and measurements went with it.

---

## daily

**Goal**
A short weekday morning report, written by a project's copy from its own session transcripts: what was finished since the previous weekday and what comes today, readable by a colleague who took no part in the work.

**How it was designed** (from commit history)
- Built on 2026-11-10. There is no scheduler: a hook at every session start and prompt starts the run in the background the first time after 08:00 KST on a weekday when today's file is missing.
- The style was tightened in four commits the same day, each after reading the output: two headings only, short plain items, rough items without repository, folder, server or tool names, then no digits, plus signs or question marks, then no brackets. The check that enforces the last two failed items that broke them.
- On 2026-11-16 it became opt-in per copy (`daily.py on|off`, stored in the copy's `origin.json`); copies made before the switch keep running, new ones start off. The same day a private list was added so sessions and stretches the user marks stay out of the report.
- 0.22.0 added the work queue's trail decisions as a source. That round found a defect: the titles of tickets from private sessions had reached the prompt. Tickets and trail rows now pass the same private filter as transcripts.
- 2026-12-11: the background child no longer opens a console window.

**Key decisions**
- Output is Korean list items under two headings, at most five each, ending in nouns. It states results, not process.
- The setting lives in the copy and `update` never changes it.
- The report is a status note the owner reads, not proof of work.

**Added / changed**
Added 2026-11-10. Opt-in and private list 2026-11-16. Trail source 2026-11-18. Console fix 2026-12-11. Removed 2026-12-18 on the owner's word (0.35.2): the skill, `scripts/daily.py`, its hooks and the `daily` key that `init` wrote. Reports already written in copies stay where they are.

---

## lean-review

**Goal**
Review a diff or path for over-engineering only and list what could be deleted or shrunk, one line per finding with its replacement. The best outcome is a shorter diff.

**How it was designed** (lean-and-grill spec and commit history)
- Forked from a third-party review skill on 2026-11-10, added at the user's word after that skill showed 89 calls in 30 days. Its sibling audit, debt, gain and help skills were dropped.
- It edits nothing and stays out of correctness, security and performance.
- 2026-11-18: a `comment:` tag flags every comment outside the exceptions and any `lean:`, `ponytail:`, `TODO`, `FIXME` or `HACK` marker, because a comment recording a shortcut becomes the reason later work keeps it.
- 2026-11-18: when the session wrote the diff, the review goes to a fresh subagent and the parent checks each finding, since an author defends what it wrote.
- 2026-12-05: callers are found with the code graph's `impact` when an index exists, else grep.

**Key decisions**
- Tags are `delete`, `stdlib`, `native`, `yagni`, `shrink`, `comment`, each with a replacement; the review ends with the lines it could save, or "Lean already. Ship."
- The one runnable check lean leaves behind is never flagged.

**Added / changed**
Added 2026-11-10. Comment tag and fresh reviewer 2026-11-18. Graph callers 2026-12-05. Removed 2026-12-18 on the owner's word: no call since the fork, and the built-in simplify and code-review commands do the same review.

---

## modularize

Merged into reconstruction on 2026-12-17; kept here for its history.

**Goal**
Rebuild a repository into portable feature modules that another team can drop into the app or back end it builds, each with a machine-checkable contract, then write the contract document for those teams. Where `restructure` makes a layout a newcomer can read, this makes a layout another team can lift piece by piece.

**How it was designed** (from commit history)
- Added 2026-11-10 with `modularize.py` (`imports`, `copytest`, `contracts`) and `restructure.py` for the moves. `copytest` copies a feature alone, with only its own requirements, and runs its tests; it shows why pytest failed.
- 2026-11-11, lessons from the first full run on a private project: a merge leaves ignored weights and runtime state at the old path; a renamed environment variable silently stops working; a moved test can drop out of the suite runner; an example can drift from its schema. The skill now looks for untracked files under every path that will move, keeps the old environment name as a fallback with a test that sets only the old one, counts collected tests, and the `contracts` check fails an example that names no schema or a missing one.
- The workflow is facts first (found from code, never asked), then decisions in rounds with the grill format, then a spec and a step plan, each waiting for the user's yes.

**Key decisions**
- One bundle per consumer plus `shared/`, bundles never import each other, and training code imports features, never the reverse.
- Contracts are machine-readable files beside the code; the document only indexes them.
- Nothing counts as done until a copied piece runs alone. Import rules live in `contracts/modules.json`.
- Runs only when typed, since it moves files.

**Added / changed**
Added 2026-11-10; lessons 2026-11-11.

---

## quality-test

**Goal**
Measure what a skill produces, with and without it, against its contract and graded cases. A firing rate says nothing about the output; in one earlier build a writing-style skill had its firing measured twice (72 runs) and its output never looked at.

**How it was designed** (design-output-evals spec, 2026-11-11)
- Sources read: a public skill-authoring toolkit (with-and-without runs, one verifiable statement per grader, graders that critique the evals), the plugin eval documentation (six grader types, four free: regex, tool used, tool order, file exists; two paid: llm and baseline; `--ablation with-without` gives a score for each arm and the difference), and several public skill and eval projects (define evals before building, keep capability and regression evals apart, prefer deterministic graders, agree acceptance conditions before the build, the judge is never the builder).
- Own record used as evidence: prompts written by the author fired 14 of 16 while real prompts fired 1 of 16, so real inputs come first; a self-improving loop that edited its own files landed 1 of 8 cycles at about $11 of overhead, so there is no automatic rewriting.
- Design: an output contract written before the skill body (inputs, output, 3 to 7 done-criteria marked free, judge or human, 2 to 4 boundaries, ordered steps), 3 to 5 self-contained cases per skill, and `project.py quality` reading the result deterministically (difference, non-discriminating graders, flaky graders, boundary breaks first, cost).
- Pilot on a writing-style skill in one project copy, 4 cases (2 from real inputs, 1 boundary push, 1 author-written), judge Haiku, $4.18 in all: 8 of 19 graders gained beyond noise, 5 passed in both arms and proved nothing, and two grader faults (both from reading the whole last message) were fixed. After the fix, 19 of 19 graders passed 3 of 3 and the skill fired 12 of 12.
- Deliberate-defect check: deleting the ban rules from the skill made the boundary case break in 3 of 3 runs (1.00 before, 0.00 after), so the graders can fail.

**Key decisions**
- A separate typed-only skill; `route-test` is unchanged.
- The judge model is never the builder's model; Haiku is the default.
- Failures become proposals the user approves; there is no generator-evaluator loop that rewrites skills.
- Every case needs the firing indicator grader, or a miss cannot be told from a bad output.

**Added / changed**
Added 2026-11-11, with abnormal-end handling the same day. Folded into creator on 2026-12-18 as `skills/creator/references/quality-run.md`: its only caller was creator, and it measures what creator builds.

---

## repo-brief

**Goal**
Read one public repository so the user can decide at once whether to use it and where: purpose, core features, alternatives, install commands, risks and the link to the user's own work. The full brief goes to a local Markdown file and a short table to the chat.

**How it was designed** (from commit history)
- Added 2026-11-19. A routing test on Opus found the model called it on its own in 0 of 8 repo-link prompts, so it runs only when typed.
- Install and setup scripts (an install script, a post-install hook, a piped installer) must be read before the brief is written, and if one cannot be read the risk is stated.
- Risk signals are listed in the skill: stars used as a gate, bypassed quotas, remote notices or auto-update, where credentials and prompts go, self-run benchmarks without a way to reproduce them, fake or re-uploaded packages, dual-use tools.
- Alternatives come from one or two web searches and only what results confirm.
- 2026-12-05: `creator` reads outside repositories by this skill's first two sections before recommending an install, and writes no brief file.

**Key decisions**
- No HTML page and no published page; local Markdown plus chat tables.
- Numbers a project reports about itself are marked as self-reported.

**Added / changed**
Added 2026-11-19. Reused by creator 2026-12-05. Moved out to its own plugin, phro-repo-brief, on 2026-12-18 at the owner's word; creator keeps the reading and risk-signal steps in `skills/creator/references/outside.md`.

---

## restructure

Merged into reconstruction on 2026-12-17; kept here for its history.

**Goal**
Reorganize a whole project's files and folders, from the dependency map to a working new layout, tests and written folder rules.

**How it was designed** (from commit history and README measurements)
- Built 2026-11-05 as a script (`map`, `plan`, `apply`, `verify`, `undo`) with a skill for the judgment. It prints paths and counts, never file contents, and works without git.
- Measured on scratch copies of two real projects (2026-11-05): a 1,382-file Python and JS project, 2 folders moved, 22 references in 18 files rewritten, 18 of 18 suites still passing, undo restored the same bytes. A 98-file plugin with one folder holding all scripts: after the script alone the suite had 41 failures and 1 error although `verify` passed, because tests built paths from the folder name in ways no scanner resolves; after fixing flagged lines it was back to the single baseline failure. Conclusion carried into the skill: the test suite decides, not `verify`.
- Safety fixes the same day: `apply` also moves the source patterns in `core.json`, `undo` refuses over later edits under `--also`, the scheduled-tasks folder and other projects' folders are refused, undo data ignores itself in git.
- The rules step plants one violation of each folder rule to prove the folder-rule test can fail, and a misspelled rule name fails the test.

**Key decisions**
- Design the target as if the repository were new; migration cost sets the order of work, never the shape.
- Nothing moves before the user's yes; superseded things go to `legacy/` and each deletion needs its own yes.
- Pin untested behaviour with a test that is seen failing before moving; stop other sessions and scheduled tasks during `apply`.
- Runs only when typed.

**Added / changed**
Added 2026-11-05; dot folders skipped by the folder-rule test 2026-11-11.

---

## route-test

**Goal**
Measure whether a plugin's skills get called on real prompts, and which skill takes each miss. A pass rate with no confusion table cannot say what to fix.

**How it was designed** (from commit history and README measurements)
- Built 2026-11-05 with `project.py mine`, `catalog`, `build`, `tally`, on a scratch copy so the plugin is untouched.
- The README measurements (Opus, 55 competing skills with stub bodies): author-written prompts 14 of 16, typed prompts 1 of 16, false fires 0 of 3. That is why real typed prompts are the best source and a fresh session is never the only condition: a resumed mid-task history (`midwork.jsonl`) is run too.
- Refinements: a run that ended abnormally (turn limit, timeout, API error) is `unresolved`, not a miss, and prints one rerun instruction per kind; a step-triggered skill is graded by `tool_order` and a late call counts as wrong order; accepted baselines record the model, Claude Code version and description fingerprints and print `stale` when they change; MCP tool cases are graded; `build` refuses a folder that holds files so earlier evidence is never wiped; held-out cases are scored apart.
- Cost is stated first and approved: about $0.15 per case at 55 skills.

**Key decisions**
- Runs only when typed; always `--no-publish`.
- Skills only the user can invoke are left out, since the model cannot select them.
- If everything passes, stop and add nothing.

**Added / changed**
Added 2026-11-05. Evidence and held-out split 2026-11-11. Folded into creator on 2026-12-18 as `skills/creator/references/route.md`, which creator's join check runs; creator also runs it alone when asked.

---

# Features that are not skills

## Work queue and board (`scripts/queue.py`, `ui/board.html`, `mods/queue-panel/`)

**Goal**
A project runs many sessions at once. When one needs the owner's decision it asks in its own chat, and if the owner is not looking there the question is lost and the work stalls. The queue turns each such question into a ticket in git, lets the owner answer them one at a time from one place, and shows the state of all work beside the chat.

**How it was designed** (work-queue spec, ticket-routing spec, pstack part 4)
- Success conditions set first: a question survives a session going idle, a compaction and a restart; decisions are answered from one inbox by priority; a decided question is never asked again and a ticket returned three times becomes "close it or shrink it"; two sessions writing at once never commit each other's files; the panel shows a change within 15 seconds.
- Not a scheduler, not a replacement for the records that already exist, not a team tool. Tickets hold status and who is waited on, and link to the plan or ledger.
- Storage is its own git repository (the project itself may not be one); `queue.py` is the only writer and commits only the paths it wrote, retrying on an index lock.
- Routing spec (the same day): canonical bare session UUID, filled in by the hook so a session never guesses its id; `ask --default` splits blocking from can-wait; the board reads each session's last activity from its transcript to mark "still working"; sessions are shown by title, never by full id.
- 0.22.0 added `queue.py log` (an append-only trail of decisions with evidence and results, corrected by superseding rows) and `queue.py pause` (a note with Goal, Verified, Next and Files; a new session takes it only on the owner's word). The decision log had been declined in the 0.21.0 study and reversed once unattended runs existed, because git holds what changed, not why.
- The panel is a separate plugin because panel state belongs to the plugin name; the board page later covers everything the panel shows plus paused work and the trail.
- Removal condition written into the spec: if fewer than 5 decisions close through the queue in the first two weeks, remove it.

**Key decisions**
- No resident broker or model in the middle of routing; hooks and one script only.
- The queue holds decisions, git holds the trail; evidence and risk fields are not added to tickets.
- The panel reads `board.json` only and runs no git or scripts, so it raises no permission prompts.
- Output of the script is paths and counts, never ticket bodies.

**Added / changed**
Added 2026-11-10 (script, panel, inbox, init, show, routing). Trail, pause and rule sweep 2026-11-18. Board Code map 2026-12-17. Session-start rule halved 2026-12-18 (2,176 to 1,049 bytes): one alias for the script path, delivery left to the prompt hook, `log` and `pause` options left to `--help`; in a month of use `log` ran 11 times, `pause` never. 2026-12-22: a fork gets the rule with its own id, since it had been asking under its parent's; a worktree beside the project reaches the queue; the board and the panel count work in progress that has not changed for 7 days, after a real queue held three such tickets for 25 to 33 days with every attention count at 0. The same day tickets, trail rows and notes name their goal, and work for a goal that ended is shown and handed back to the owner, never closed on its own.

---

## Project copy and update (`scripts/clone.py`)

**Goal**
What a project builds with the plugin must never enter the original, so the original can be pushed as it is. Each project works from its own copy, and a newer original reaches the copy without overwriting what the project added.

**How it was designed** (from commit history)
- 2026-11-05: a project's first use copies the plugin to its own folder, registers it as its own marketplace and turns it on with local scope, with the original off in that project. `sync` updates files the project did not touch, adds new ones, removes dropped ones, and keeps files the project added or changed.
- 2026-11-11: an original in a git checkout is taken from its published ref by `git archive`, never from a linked checkout that may hold unpublished work; a changed original is noticed without a version bump; `.git` files, working notes and the app's in-use marks never reach a copy.
- 2026-11-16: kept files the original also changed are named with the commit range until merged; deleted ones are named too.
- 2026-11-30: the copy's name became `phro-<PROJECT>` (folder name upper-cased, runs of other characters turned into one underscore); older copies are found through `origin.json` and keep their name.

**Key decisions**
- One way only: nothing in a copy goes back to the original.
- Every skill runs `clone.py ensure` first, so work never happens in the original by accident. Two projects with one folder name get separate copies.
- Per-copy settings such as `daily` live in the copy's `origin.json` and survive `update`.

**Added / changed**
Added 2026-11-05. Git-original handling 2026-11-11. Kept-changed 2026-11-16. Naming 2026-11-30. A removal takes the folders it leaves empty 2026-12-18, after a sync left five empty skill folders in a copy.

---

## Always-on lean injection (`scripts/lean.py`, `scripts/hook.py`, `scripts/once.py`)

**Goal**
Deliver the lean rules into every session and subagent without a skill call, within a byte budget, and let the user switch them off for one session.

**How it was designed** (lean-and-grill spec and commit history)
- One hook entry, `lean.py hook`, handles three events: `SessionStart` (start, resume, clear, compact) prints Build, Answer and Switch; `SubagentStart` prints Build and Report as context; `UserPromptSubmit` matches only an exact `phro-lean on` or `off` prompt and exits at once otherwise.
- Budgets: main session at most 6,000 bytes, subagent at most 4,000. Section text is read from `skills/lean/SKILL.md` and never reworded, so the skill file is the only copy.
- Off state is a marker file per session id; a session id that is not a plain token is treated as on and no file is written. Any exception exits 0 silently so a session is never blocked.
- The hook stays silent while either of the two original plugins is enabled, and takes over the moment they are disabled.
- 0.20.0: `once.py` keeps one hash per session and part, so a resumed session that already holds the same text gets nothing again; the read-only built-in subagents (Explore, Plan and similar) get Report only; `lean.py stats` counts per arm the share of replies with a visible list over 5 items or more than one question at the end, from transcripts, printing counts only.
- 2026-12-05: `hook.py` runs every module's hook for an event in one process. Measured on a large project: session start 1.08 s as five processes, 0.37 s as one; a prompt 0.65 s as three, 0.25 s as one.
- 2026-12-22 (0.44.1): the session start is three commands again, `compass`, `lean` and `queue graph read`. Claude Code's 10,000-character limit is per hook command, and one command for all five printed 10,899 on a large project, so a new session there got only the first 2,000 or so, without the work rules, lean or the queue rule. The core documents alone could pass the limit too, 16,445 characters with many closed goals, so that list is bounded. A test now fills every part and checks each command.

**Key decisions**
- Subagents get Build and Report but not the answer-shaping rules; subagents spawn no subagents.
- Off applies to the session, not globally, because several sessions run at once.
- The test suite pins the byte caps and that key rule lines reach the right roles.

**Added / changed**
Added 2026-11-10. Dedupe and role scoping 2026-11-18. One-process hook 2026-12-05. Role scoping by the agent's own tool list (`scripts/agents.py`) 2026-12-18: plugin agents that only read or search got Build, 2.5 KB each, and the fetch hint without a way to fetch.

---

## Synergy and token review (0.37.0)

**Goal**
The owner asked, 2026-12-18, that every skill be judged on two things, without subagents: whether it calls the plugin's other parts at the right moment, as the code graph had done by folding two outside tools into one engine with no daemon, and whether any structure spends tokens for nothing.

**How it was designed**
- Read every skill body and its references, measured each hook's injection per event on a real project, and counted from that project's transcripts which skills, scripts and subcommands were really called.
- Findings: no skill named the code graph, and nobody but its builder had run it; the queue rule repeated the script path six times and described delivery the prompt hook already gives; plugin agents that only read got the code rules; inbox and show read the whole board file to count; creator loaded two conditional steps on every call; lean was listed every session for a question nobody asked.

**Key decisions**
- Joins go where real work passes: creator and grill read the code graph and `docs/core` before building or asking, reconstruction uses the graph's subsystems as a second map, and creator's join step names the graph, the queue, `docs/core`, the reader and grill as the usual partners.
- What a hook injects follows what the receiving agent can use, read from its tool list; an agent whose definition is not found keeps everything.
- Nothing was cut from what a session can do: options moved behind `--help` and conditional steps behind references the body names.

**Added / changed**
2026-12-18 (0.37.0).

---

## Lessons from pstack (0.20.0 to 0.22.0)

**Goal**
Take apart why an outside agent-plugin pack's agents do better work, and change this plugin's always-on rules, skills and scripts where they fall short of that. It is explicitly not an import of that pack's skills.

**How it was designed** (pstack-lessons spec, 2026-11-18)
- Read the pack in full (README, harness notes, guide chapters, 22 playbooks, 24 principles, both agents, the code of two tools with their tests). An earlier version of the spec claimed a full read after about 40 files and was replaced.
- Distilled one model of an agent: it sees only the files it opened, copies the nearest example, takes the shortest path that compiles, defends what it wrote, grades itself on proxies, drifts over a long run and behaves differently when watched. Seven laws answer that: context is instruction; a claim is worth its evidence; the finish line is fixed before the work; one change, one measurement; autonomy ends where reversibility ends; a rule is ranked by what enforces it; memory is the record and is corrected, not narrated.
- Each law was compared with the plugin as it stood and a gap list written, then closed in three releases: 0.20.0 (no state in comments, resume dedupe, role-scoped subagents, the enforcement ladder), 0.21.0 (rules for guards, premises, evidence, briefs, candor; a fix column on every finding; comments removed from scripts), 0.22.0 (run contract, decision trail, pause and pickup, rule sweep).
- Every new test was run once on a broken copy of the code and failed there: 12 mutants of `queue.py`, 6 of `daily.py` and 6 of the skill texts in 0.22.0.

**Key decisions**
- No state in comments: a comment recording a shortcut, a limit or a skipped test becomes the context that later sessions use to keep it, which sets a ceiling on project quality. Comments are written only for a licence header, behaviour an outside dependency forces, and a public API contract.
- Not taken: the pack's own skills, multi-vendor review panels, its outward-acting autonomy defaults (posting, opening ready PRs stay on the user's word), a wip commit on pause, a ratchet baseline for `check`, naming each applied principle in every reply, and lint suppressions as a comment exception.
- The always-on text kept its byte caps; two main-only rules moved from Build to Answer to make room.

**Added / changed**
Spec and 0.20.0 to 0.22.0 on 2026-11-18.

---

## Debt ledger (designed, then dropped)

**Goal**
Keep technical debt visible and paid on time without a second system: each deliberate shortcut carries one English comment (`lean: <ceiling> | when: <trigger> | fix: <upgrade path>`), a read-only scan counts the markers and unmarked skipped tests, the daily refresh reports the trend in the drift line, and only debt needing the owner opens a queue ticket.

**How it was designed** (debt-ledger spec and plan, 2026-11-10)
- Owner decisions: debt lives in code comments, not in a separate document or one ticket per item; comments are English and short.
- Spec: `compass.py debt <root>` with a fingerprint of each item that survives line moves, `NEW` and `GONE` counts against a snapshot stored in `core.json`, at most 50 item lines, a seeded test fixture covering markers, free-form and string-literal cases, and the six existing comments of the plugin rewritten in the new form.
- Implemented and released as 0.6.0 on 2026-11-10 together with lean and lean-review changes.

**Key decisions**
- Dropped on 2026-11-18 in 0.20.0: the marker, the scan and the compass debt flow were removed. The reason came from the owner while studying the pstack lessons: recording state in comments records an agent's avoidance bias and then justifies it in later work, which caps project quality. The replacement is the rule that code carries almost no comments, plus the `comment:` tag in `lean-review` that flags markers and any comment outside the exceptions.
- A shortcut or a skipped test is now either finished or named once in the reply, never written into the code as accepted state.

**Added / changed**
Added 2026-11-10 (0.6.0). Removed 2026-11-18 (0.20.0).

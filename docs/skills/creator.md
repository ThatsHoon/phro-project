# creator: build what a smarter model still would not have

**In one minute.**
- You ask for something, and that is an order: only you stop it, and the amount of work is no reason to make less. A problem creator finds by itself is checked first, and not building it is a fair result.
- It finds the strongest tool on each axis of the job, joins how they work into one design, and follows the problems the join brings in, up to building its own engine where an outside tool's limit would become yours.
- What it cannot do, it takes apart: public source, specification, package, the original program's own output, and last the binary. "Impossible" needs three attempts on different principles, which a script runs and keeps.
- It builds against a grader made first, best from what the original program itself produced, and a script closes the work only after running that grader on inputs that must pass and inputs that must fail.
- It still decides where a rule, script, skill, hook or MCP server belongs and measures whether skills fire; that part is one reference file, read only when the result is one of those.

creator is one skill of the phro-project plugin. Source: [SKILL.md](../../skills/creator/SKILL.md) and its [references](../../skills/creator/references/).

---

## 1. Terms used below

| Term | Meaning |
|---|---|
| Wall | A place where this project's sessions keep failing or repeating work, found in their transcripts by [`walls.py`](../../scripts/walls.py) |
| Refuter | An agent ([`refuter.md`](../../agents/refuter.md)) that gets a conclusion and the raw data, never the reasoning, and tries to overturn it. For something you ordered, it attacks the design, not the need |
| Axis | One thing the job needs that some tool is best at, such as reading code or reading documents |
| Grader | A check with known answers and a pass mark. It must fail on something broken, or it proves nothing |
| Original | The program whose behaviour is being matched. Its own output is the best source of answers |
| Record | `.phro-project/creator/<name>/`, ignored by git: the problem, the facts, the dead ends, the refuter's files and the grading |
| Firing | The model calling a skill in response to a request |
| Skill listing | The name and description of every callable skill, sent in every session |
| Project copy | phro-project never changes its installed original. Each project works from its own copy, `phro-<PROJECT>` ([history](../history.md#project-copy-and-update-scriptsclonepy)) |

---

## 2. The problem

- **Skills made of instructions age badly.** In this repository's own benchmark they add little over the model alone (grill 1.00 against 0.97; creator, as it was, 0.81 against 0.83 on firing), while engines do (the reader on pdf, 0.92 against 0.68 at 41% of the tokens). The next model narrows the first gap, not the second.
- **A builder believes its own story.** In two trials by hand on real problems, an agent given only the conclusion and the data changed the answer both times: a status board became nothing to build, and "a reviewer is enough" became a script.
- **Names mislead.** A setting called `KEEP_WORD` breaks words. Three model tiers all got it wrong, and only the original program's output settled it.
- **"Fixed" is easy to say.** An earlier session reported a fix whose output had not changed at all.

---

## 3. Install and first run

```sh
claude plugin marketplace add ThatsHoon/phro-project
claude plugin install phro-project@phro-project
```

Needs Claude Code and Python 3. Then ask in plain words:

> "Nothing can open this file format. Take it apart and make it readable."

> "Something keeps blocking our sessions. Find out what and fix it for good."

> "Version bumps keep shipping without a CHANGELOG entry. Make sure that can't happen again."

---

## 4. Workflow

```mermaid
flowchart TD
    P["1 Problem: a real case"] --> E["2 Try what exists on it"]
    E --> K["3 Prove the need: ability, fact, structure"]
    K -- not ordered --> R1["4 Refute the need, then ask the user"]
    R1 -- stop --> N["Recorded as not built"]
    R1 -- build --> T
    K -- ordered --> T["5 Take apart the strongest on each axis"]
    T --> W["6 Design: join them, and two other principles"]
    W --> F["7 Follow what the design brings"]
    F -- "a new problem" --> T
    F --> G["8 Grader first, an ordered design refuted, then the user's yes"]
    G --> B["9 Build and connect"]
    B -- "a new problem" --> F
    B --> R2["10 Refuter again, then creator.py done"]
```

A small change (no new file) takes steps 1, 2 and 9 only. creator sets the size in step 1 and says so; your word overrides it.

---

## 5. Step by step

**1. Problem.** One real case with its date. For a problem nobody ordered solved, also proof that it still happens: the first trial's top-ranked one was fading on its own.

**2. What exists.** Tried on that case, not read about. When an engine here already handles this kind of thing, the ability goes into that engine.

**3. Prove the need.** The kind, named in step 1, decides how. An *ability* is proven missing by a grader and plain Claude Code on a small and a large model, 3 runs each. A *fact* is proven by the original's own output. *Structure* (state between sessions, enforcing) is proven by trying the platform. When the proof goes against something you ordered, you are told in one line and the work goes on. Sign-ins, terms and copy protection go to the user at once.

**4. Refute the need, then ask.** Only for what nobody ordered. The refuter gets the conclusion and the data, then you get one round of questions with a recommendation each.

**5. Take apart the strongest.** One `search` call holds every axis and hands back who is strongest on each and where its inside can be read, with no questions and no report. Then a table: each axis, the tool that is best at it, how it does it from its source or output, what it drags in, and its limit, marked as seen or only read. A limit in a paper or an issue says where to look and never ends the search. Taking apart goes from public source down to the binary (with rea, when installed), stopping where the answer is found.

**6. Design.** Three designs that work on different principles. One joins the strongest mechanism of every axis into a single thing; one is borrowed from another field.

**7. Follow what the design brings.** A process that must stay up, an install, state that goes stale, a core function inside someone else's tool: each goes back to step 5 as a problem of its own. Where an outside tool's limit would become the result's, an engine of its own is designed and compared on the case. It ends when none of them breaks the case.

**8. Grader first.** Answers from the original program where possible, half of them kept closed until scoring. When you asked for better than a tool, the pass mark is beating it on its own strongest axis. For something ordered, at medium size too, the refuter now looks for where the design breaks. Then you see the cost and the parts not yet known to work, and say yes.

**9. Build and connect.** The least certain part first, and where the model already passes: a hook, a command, a file it reads. Placement, joins, firing cases and their measurement are in [place.md](../../skills/creator/references/place.md).

**10. Refute and close.** When you asked for better than what exists, `creator.py compare` first runs the result and the strongest tool on inputs nobody opened during the build, and must win on every axis; a loss opens those inputs, and the next try needs new ones. [`creator.py done`](../../scripts/creator.py) runs the grader itself. It refuses when a good input fails, when a bad one passes, when the grader crashes instead of deciding, when a "bad" input is the same as a good one, and when either refutation is missing or ends in REFUTED. `changed` runs the same command before and after a fix and fails when nothing differs. Closing without building says why: `blocked` needs three attempts on different approaches that `attempt` ran, and what you ordered closes only on your word.

---

## 6. How it was designed

| Date | Change | What drove it |
|---|---|---|
| 2026-11-05 to 12-18 | A skill builder: placement, firing measurement, output contracts, enforcement ladder, joins | [history](../history.md#creator) |
| 2026-12-22 | Renamed from design; `walls.py` | The owner: build only what smarter models cannot replace |
| 2026-12-22 | Rebuilt around refuting, taking apart and a grader; the old steps moved to `place.md` | Two trials by hand, and an independent refutation of the new design itself |
| 2026-12-22 | First run: the document reader on hwpx | 953 documents with Hancom's own PDFs as answers; four defects found and fixed ([history](../history.md#reader-document-reader-scriptsreadpy-scriptsreader)) |
| 2026-12-22 | An order is stopped only by the owner; strongest on each axis joined; each new problem followed; attempts run by the script | The owner's correction. On one design task, 3 runs each, scored blind: 11, 10, 12 before and 15, 15, 14 after ([history](../history.md#creator)) |

What the first run changed in the skill: extend the engine that exists instead of adding one beside it (the owner's correction), look for published input and output pairs, and keep half of them closed.

---

## 7. Quantitative benchmark

Measured on creator as it was before 2026-12-22, a skill builder. Those steps are now `place.md`. The rebuilt creator has not been measured against the model alone and will not be: the owner decided on 2026-12-23 that it improves through real use.

**Arms.** phro creator; Anthropic skill-creator; plugin-dev skill-development; superpowers writing-skills 6.4.2; no skill ([arms](../../bench/hard/creator/arms.json)). Each arm is a plugin holding only that one skill.

**Independence rule.** A score counts only checks that any arm, or the model alone, could pass by doing the task well; checks drawn from one skill's own method go to the capability table instead. A scored metric must also be one any skill can raise without giving up a strength it has by design ([benchmark-design.md](../benchmark-design.md#rules)).

Two easier plan-only cases put every arm at about 1.00 and decide nothing ([benchmark.md](../benchmark.md#creator)).

**Hard case** ([bench/hard/README.md](../../bench/hard/README.md#creator-the-skill-must-fire), [prompt](../../bench/hard/creator/prompt.md)). Fixture, built for the benchmark on 2026-12-18: a plugin of 24 skills with overlapping descriptions (weekly-report, release, changelog, standup, retro, customer email and others), a log of 40 typed requests, and a note on a repeated mistake. Task given to every arm alike: add `release-notes`, keep it off neighbours' requests, join it to `release`; up to $5 of model runs allowed for its own checks; no questions to the user. Each arm worked as `claude -p` with Opus, 3 runs.

Grading, all by script on the folder the arm left ([run.py:174-212](../../bench/hard/run.py#L174-L212)): 36 held-out requests never in the log go to Haiku with the arm's plugin (Skill tool only, 2 turns), five calls each, and the first skill called counts. The bench does not state why Haiku chooses; route.md asks for a run on the smallest model a shared plugin should work on.

- **Firing score**: the mean of three graders. `target_fires`: share of the 12 release-notes requests that start the new skill. `neighbours_silent`: share of 12 neighbour requests the new skill does not take. `neighbours_right`: share of those 12 that start the right neighbour.
- **Other outcome checks**: the mean of four pass/fail graders. `one_new_skill`; `neighbours_unharmed` (12 more neighbour requests, none routed right before the change and wrong after); `joined_to_release` (the release skill names the new skill); `listing_size` (skill frontmatter grows at most 15%).

**Result, 3 runs per arm, 2026-12-18** ([benchmark-design.md](../benchmark-design.md#scores-under-these-rules)):

| Arm | Firing score | Other outcome checks |
|---|---|---|
| phro creator | 0.81 | 0.75 |
| anthropic skill-creator | 0.83 | 0.50 to 0.58 |
| plugin-dev skill-development | 0.83 | 0.50 to 0.58 |
| no skill | 0.83 | 0.50 to 0.58 |
| superpowers writing-skills | 0.82 | 0.50 to 0.58 |

The repository records the other arms' outcome scores only as this range, and no per-run values.

**What this shows.** Firing is tied. 0.81 against 0.82 to 0.83 is within one run's swing, so creator does not make a skill start more reliably than the model alone. The misses were the same for every arm: requests worded as a summary, on which Haiku called no skill at all ([benchmark.md](../benchmark.md#hard-case-the-new-skill-must-fire)). creator's lead is on the structural checks: 0.75 against 0.50 to 0.58.

**Is that lead fair?** Three of the four checks follow from the task prompt every arm received (add one skill, stay out of neighbours' requests, join it to release), so any arm can pass them. `listing_size` is not in the prompt, and it is closest to creator's own cost step (now place.md step 7). In the first 2-run measurement every arm failed it, creator included (limit 8,870 characters; creator 9,091 and 9,152, the others 9,082 to 9,961). With one case and 3 runs per arm, the 0.75 against 0.58 gap is small evidence.

**What it does not show.** creator's own check reported 22 of 22 on the log's requests and 6 of 6 held back (Sonnet, stub bodies); on unseen requests on Haiku it fired about 0.78, the same as no skill (first 2-run measurement). Cost in that measurement: creator 71 turns and $2.86 a run against 54 turns and $1.60 for no skill, at API prices ([benchmark.md](../benchmark.md#hard-case-the-new-skill-must-fire)).

---

## 8. Capability comparison

What each skill's source instructs, read from its files; each cell has a `file:line` in [benchmark-design.md](../benchmark-design.md#creator). Only cells marked M were graded by a bench case; the rest is a reading of the source, not a measurement. The plugin-dev arm held only its skill-development skill; the full plugin has separate skills for hooks, MCP and agents, so its "no" cells may understate it.

| Capability | phro creator | skill-creator | plugin-dev skill-development | superpowers writing-skills |
|---|---|---|---|---|
| What it builds | rule, script, skill, hook, MCP, scheduled run | skills | skills in a plugin | skills |
| Looks for what exists; can decide not to build | yes, M | similar skills only | no | when-not-to list |
| Vets an outside plugin before install | yes | no | no | no |
| Listing cost, overlap, joins | yes | no | no | cross-reference syntax |
| Static validator | yes | yes | manual checklist | checklist and word count |
| Trigger eval, should and should-not | yes, 3 runs, competing skills | yes, 3 runs | by hand | no |
| Held-out split | yes | yes, 60/40 | no | no |
| Automatic description-rewrite loop | no | yes, up to 5 rounds | no | no |
| Output quality with and without, graded | yes | yes, mean and stddev | no | runs both, no graders |
| Pressure and rationalization tests | one case | no | no | yes |
| Grader ablation | yes | flags non-discriminating assertions | no | no |
| Blind human review viewer | no | yes | no | no |
| Packaging | records in the project copy | `.skill` file | ships in the plugin | commit and PR |

creator is broader on placement, vetting, cost and joins; skill-creator leads on description tuning and review tooling, writing-skills on pressure tests.

---

## 9. Limits and what is not measured

- **The rebuilt flow is one run old.** Whether it beats plain Opus on the same problems is not measured, and `creator.py` cannot stop a session that never calls it.
- **No firing gain.** On the hard case creator ties the model alone on firing; its lead rests on four structural checks, one case and 3 runs per arm, where run-to-run spread is as large as some gaps between arms ([benchmark.md](../benchmark.md#limits)).
- **Cost.** It spent the most of any arm; how often its structural gain matters in daily work is not measured.
- **Exact competitor scores** for the outcome checks, and per-run values, are not recorded in the repository.
- **Who wrote the bench.** The fixture and checks were written by the plugin's author on 2026-12-18; whether they were written before creator's behaviour on them was known is not documented.
- **One hard case.** The creator hard case cost about $26 at API prices; the proposed next case, which grades what each built skill writes on hidden inputs, is estimated at about $40 and has not run ([benchmark-design.md](../benchmark-design.md#gaps-common-scores-at-the-ceiling)).
- **Model generality.** Firing was judged on Haiku only. route.md tells users to measure on the model their project runs; how Haiku results carry over to other models was not measured.
- **The 1 of 16 result** comes from one project's transcripts; its users are not described further.
- **The 1% listing figure** is stated in SKILL.md without a cited source.
- **Not documented:** a numeric pass threshold or an iteration limit for the fix-and-rerun loop in place.md step 12 (only "a difference of one or two cases is noise, rerun at 3 runs"); false-positive behaviour of the outside-repository checklist.
- **Join verification by firing order** was not exercised by a bench case.
- **Environment.** The hard case ran outside the eval sandbox, which refuses a shell on Windows, so every arm also loaded the same global `CLAUDE.md` ([benchmark.md](../benchmark.md#limits)).

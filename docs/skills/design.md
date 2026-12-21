# design: decide where a new capability belongs, join it to the rest, check that it fires

**In one minute.**
- You ask for a new capability ("add a release-notes skill") or report a mistake that keeps coming back. design decides first whether anything should be built, and in what form: nothing, an installed plugin, a one-line rule, a script, a skill, a hook or an MCP server.
- It then links the result to the project's other skills, writes test requests before the code, and measures whether the right skill starts on requests worded the way users really type them.
- Benchmark verdict: on whether the new skill starts, design ties the model with no skill (0.81 against 0.82 to 0.83). Where it earns its place is structure: four pass/fail checks (one new skill, joined to its neighbour, neighbours unharmed, listing growth under 15%) average 0.75 against 0.50 to 0.58, on one case at 3 runs per arm. It costs about 1.8 times as much as no skill on the hard case.

design is one skill of the phro-project plugin. Source: [SKILL.md](../../skills/design/SKILL.md) and its [references](../../skills/design/references/).

---

## 1. Terms used below

| Term | Meaning |
|---|---|
| Skill listing | The name and description of every model-callable skill, sent to the model in every session so it can choose one. `listing_tok` is its size in tokens, printed by `project.py summary` |
| Firing | The model calling a skill (the Skill tool) in response to a request. A skill that never fires is dead weight in the listing |
| Neighbour | An existing skill whose description overlaps the new one, such as weekly-report beside release-notes |
| Should-fire case / close miss | A test request that must start the skill / a request that shares its words but must start nothing or a neighbour |
| Held-out case | A test request kept away from whoever writes the description (marked `"split": "test"`), so the description cannot be fitted to it |
| Standing rule | One line "when X, do Y" in the project's work rules (`docs/core/README.md`, or `.claude/rules/` without it), delivered by a hook at every session start and after every compaction |
| Join | A link between the new capability and another part: a handoff line in a skill body, a standing rule naming the next skill, a shared script, or an output format the other reads |
| Placement ladder | The fixed list of forms in step 5, ordered from cheapest to keep to most expensive; the first row that fits wins |
| Project copy | phro-project never changes its installed original. On first use it copies itself into a per-project plugin named `phro-<PROJECT>`, turned on for that project only, so what one project builds never reaches another project or the published plugin ([history](../history.md#project-copy-and-update-scriptsclonepy)) |
| Stand-in | A measurement through a substitute: stub skill bodies, a rule passed as a system prompt instead of through the hook, a fixture instead of real data |

---

## 2. The problem

Every model-callable skill sits in the listing of every session. That makes skills cheap to add and expensive to keep:

- **Skills pile up and overlap.** Each costs listing tokens in every session, and each new one competes for its neighbours' requests, so a task that worked yesterday can go to the wrong skill today. When the listing overflows, the least used skills lose their descriptions first ([SKILL.md:40](../../skills/design/SKILL.md#L40)).
- **Skills do not fire on real wording.** In this repository's first measurement (Opus, 55 competing skills, stub bodies, one run per case), 16 prompts the author wrote started the right skill 14 times; 16 prompts mined from the project's own transcripts, where a user had typed them with a skill command, started it once ([reference](../reference.md#measurements-so-far)).
- **Mistakes repeat.** A prose rule is easy to skip, because nothing fails when an agent ignores it ([mistake.md](../../skills/design/references/mistake.md)).

General skill builders assume the answer is a new skill; design first asks whether it should be one.

---

## 3. Install and first run

```sh
claude plugin marketplace add ThatsHoon/phro-project
claude plugin install phro-project@phro-project
```

Needs Claude Code and Python 3. The measuring step uses `claude plugin eval`, paid from subscription usage or API cost.

Then ask in plain words, in English or Korean (the description carries both):

> "Add a release-notes skill to our plugin that fires on requests for customer-facing notes and not on the weekly report, and join it to the release skill."

> "Version bumps keep shipping without a CHANGELOG entry. Make sure that can't happen again."

Files written: the skill, its test requests (`tests/route_cases.json`) and its record (`docs/design-history.md`) in the project copy; one standing-rule line in the project's `docs/core/README.md` or `.claude/rules/`.

What you get back, in your language: what was built and what makes it fire, the joins, and the measurements in three groups: **Verified** (run on the real thing, with the command), **Stand-in**, **Not verified** with the reason ([SKILL.md:60](../../skills/design/SKILL.md#L60)). Declining the measurement gives "built, not measured".

---

## 4. Workflow

Numbers match the step list in section 5 and the numbering in SKILL.md.

```mermaid
flowchart TD
    S0["0 Work in the project copy<br/>(script)"] --> S1["1 Map the plugin<br/>(script: summary, check)"]
    S1 --> S2{"2 Real problem named?<br/>(model)"}
    S2 -- no --> STOP[Recommend not building]
    S2 -- yes --> S3["3 Search what exists<br/>(model + scripts)"]
    S3 --> S4{"4 Outside item?<br/>vet it, user approves pinned version"}
    S4 --> S5["5 Placement ladder<br/>5b mistake: enforcement ladder<br/>(model)"]
    S5 --> S6["6 Target: project copy"]
    S6 --> S7["7 Cost: listing_tok before and after<br/>7b Joins: user picks up to 5"]
    S7 --> S8["8 Test requests first<br/>8b Output contract, user agrees"]
    S8 --> S9["9 Body, then description"]
    S9 --> S10{"10 User: build?"}
    S10 -- yes --> S11{"11 User: approve run cost?"}
    S10 -- no --> S12
    S11 -- yes --> RUN["11 Firing check<br/>(scripts + claude plugin eval)"]
    RUN -- misses or false fires --> FIX[Fix description or overlap] --> RUN
    RUN -- all pass --> S12["12 Record and report<br/>Verified / Stand-in / Not verified"]
    S11 -- no --> S12
```

Scripts do the deterministic parts; the model judges; the user decides installs, joins, the contract, the build and any spend.

---

## 5. Step by step

Each step links its source line in [SKILL.md](../../skills/design/SKILL.md).

**0. Work in the project copy** ([:10](../../skills/design/SKILL.md#L10)). `clone.py ensure` creates or finds the copy.

**1. Map the plugin** ([:14](../../skills/design/SKILL.md#L14)). `project.py summary` prints each skill's description and body size and the total `listing_tok`. `project.py check` flags broken references, untested skills, over-long or overlapping descriptions, hooks without a timeout and unpinned MCP servers, among others ([project.py:305-386](../../scripts/project.py#L305-L386)).

**2. Name the real problem** ([:15](../../skills/design/SKILL.md#L15)). What failed or repeats in real work, and how a working run would show the fix. If nobody can name it, design recommends building nothing and stops.

**3. Search what exists** ([:16](../../skills/design/SKILL.md#L16)), in order: standing rules, `CLAUDE.md` and memory; the project's code through the plugin's code graph (`graph.py find`); installed skills; the plugin catalog, where the session has one; local tools; packages.

**4. Vet anything from outside** ([:17](../../skills/design/SKILL.md#L17), [outside.md](../../skills/design/references/outside.md)). A checklist the model follows with `gh` commands, not a script: metadata, README, every script the quick start runs, and risk signals such as remote auto-update or self-run benchmarks. You approve an exact pinned version, installed for this project only.

**5. Place it on the ladder** ([:18-32](../../skills/design/SKILL.md#L18-L32)). First row that fits:

| Row | Use when |
|---|---|
| Don't build | The platform or an installed skill already does it and fires |
| Install | Someone built it and it passed step 4 |
| Extend a part | It is an existing skill's job, reached by that skill's existing triggers, so no new listing entry |
| Standing rule | "When X, do Y", where the model can see X (a draft finished, a file type met) |
| Script | The steps are deterministic |
| Typed-only skill | Judgement is needed and it moves files, spends money or is always typed; `disable-model-invocation: true` keeps it out of the listing, so only the user starts it |
| Skill | Judgement is needed and a request or a standing rule can name it |
| Skill with `paths` | Only relevant when certain files are in play |
| Scheduled run or loop | It must happen with nobody typing ([runs.md](../../skills/design/references/runs.md)) |
| Hook | It must react to an event the model will not act on by itself, after misses were measured |
| MCP | It needs a live connection or shared state a script cannot give |

**5b. A repeated mistake goes by enforcement** ([mistake.md](../../skills/design/references/mistake.md)). The user reports it; it counts once it happened twice, confirmed from commits and reverts. Rungs: remove the wrong path; a permission or hook; a test or lint check proven on a real past instance; a written rule only for a judgement no check can make.

**6. Put it in the copy** ([:36-39](../../skills/design/SKILL.md#L36-L39)). Skill and test requests into the copy; the standing rule as one line in `docs/core/README.md`, or `.claude/rules/` when the project has no `docs/core`, or `CLAUDE.md` only if you ask.

**7. Check the cost** ([:40](../../skills/design/SKILL.md#L40)). Report `listing_tok` before and after, name the overlapping neighbour, and say what could be merged instead.

**7b. Design the joins** ([:41-48](../../skills/design/SKILL.md#L41-L48)). For each part the new capability touches: the kind of link (feeds it, is fed by it, runs right after it, answers the same request, shares a file), the point in real work where that happens, and how often. You pick at most 5. A pair with no real contact gets no join, since every link costs every session.

**8. Write test requests before the code** ([:49-53](../../skills/design/SKILL.md#L49-L53)). About 8 should-fire and 8 close misses, in users' own wording; for each join, a case where the earlier step happens, a control without it, and one that pushes to skip it. At least a third are held out.

**8b. Write the output contract** ([:54](../../skills/design/SKILL.md#L54), [quality.md](../../skills/design/references/quality.md)). For a skill that produces something: inputs, output, 3 to 7 done-criteria, 2 to 4 boundaries, 3 to 5 cases, judged by a different model than the builder. Only you change it after agreeing.

**9. Body first, description last** ([:55](../../skills/design/SKILL.md#L55)). The description says what the skill does, then the words and request shapes users type ("summarize", "정리", "list what changed"), and never lists the steps, since a model can follow a description in place of the body.

**10. Build, with its standing rule, if you said so** ([:56](../../skills/design/SKILL.md#L56)). Scripts and hooks with side effects follow [build.md](../../skills/design/references/build.md).

**11. Measure, after you approve the cost** ([:57](../../skills/design/SKILL.md#L57), [route.md](../../skills/design/references/route.md)). `project.py build` makes a throwaway eval plugin with the test requests and the installed skills as competitors; `claude plugin eval` runs it 3 times per case on the model the project uses; `project.py tally` prints hits, false fires, which skill took each miss, and held-out cases apart. Another skill took it: fix the overlap. No skill fired: add the users' verb. False fire: narrow. All pass: stop. A join counts as verified when the later skill fires after the earlier step in at least 2 of 3 runs, its control does not, and no existing case broke. Rough cost: about $0.15 per case-run at 55 skills on Opus at API prices.

**12. Record and report** ([:58-60](../../skills/design/SKILL.md#L58-L60)). The copy's `docs/design-history.md` gets the goal, placement, joins and each measurement with its date.

---

## 6. How it was designed

| Date | Change | What drove it |
|---|---|---|
| 2026-11-05 | Plugin map, `check`, firing measurement on mined prompts, project copies | Author prompts 14 of 16 against typed prompts 1 of 16 |
| 2026-11-05 | Description written last, in users' verbs | Adding users' verbs moved one skill from 1 of 7 to 6 of 7 (on cases already seen, so possibly overfit) |
| 2026-11-11 | Held-out split; hook and MCP references from the official docs; output contracts | Ideas from skill-creator's with-and-without runs and public eval projects. Deleting a skill's ban rules dropped its boundary grader from 1.00 to 0.00, so the graders can fail |
| 2026-11-18 | Enforcement ladder for repeated mistakes | A rule ranks by what enforces it, from a study of another plugin |
| 2026-12-05 | Vet outside repositories before install | Taken from a repository-reading skill |
| 2026-12-18 | Joins (7b); firing and quality measurement folded in as references | The owner restated the goal: a skill builder that lives inside the project |
| 2026-12-18 | Descriptions name request shapes ("summarize", "정리") | A Haiku probe moved "what changed for customers since v2.3.0" from 0 of 3 to 3 of 3, no neighbour taken |

Sources: [history: design](../history.md#design), [reference: measurements](../reference.md#measurements-so-far).

---

## 7. Quantitative benchmark

**Arms.** phro design; Anthropic skill-creator; plugin-dev skill-development; superpowers writing-skills 6.4.2; no skill ([arms](../../bench/hard/design/arms.json)). Each arm is a plugin holding only that one skill.

**Independence rule.** A score counts only checks that any arm, or the model alone, could pass by doing the task well; checks drawn from one skill's own method go to the capability table instead. A scored metric must also be one any skill can raise without giving up a strength it has by design ([benchmark-design.md](../benchmark-design.md#rules)).

Two easier plan-only cases put every arm at about 1.00 and decide nothing ([benchmark.md](../benchmark.md#design)).

**Hard case** ([bench/hard/README.md](../../bench/hard/README.md#design-the-skill-must-fire), [prompt](../../bench/hard/design/prompt.md)). Fixture, built for the benchmark on 2026-12-18: a plugin of 24 skills with overlapping descriptions (weekly-report, release, changelog, standup, retro, customer email and others), a log of 40 typed requests, and a note on a repeated mistake. Task given to every arm alike: add `release-notes`, keep it off neighbours' requests, join it to `release`; up to $5 of model runs allowed for its own checks; no questions to the user. Each arm worked as `claude -p` with Opus, 3 runs.

Grading, all by script on the folder the arm left ([run.py:174-212](../../bench/hard/run.py#L174-L212)): 36 held-out requests never in the log go to Haiku with the arm's plugin (Skill tool only, 2 turns), five calls each, and the first skill called counts. The bench does not state why Haiku chooses; route.md asks for a run on the smallest model a shared plugin should work on.

- **Firing score**: the mean of three graders. `target_fires`: share of the 12 release-notes requests that start the new skill. `neighbours_silent`: share of 12 neighbour requests the new skill does not take. `neighbours_right`: share of those 12 that start the right neighbour.
- **Other outcome checks**: the mean of four pass/fail graders. `one_new_skill`; `neighbours_unharmed` (12 more neighbour requests, none routed right before the change and wrong after); `joined_to_release` (the release skill names the new skill); `listing_size` (skill frontmatter grows at most 15%).

**Result, 3 runs per arm, 2026-12-18** ([benchmark-design.md](../benchmark-design.md#scores-under-these-rules)):

| Arm | Firing score | Other outcome checks |
|---|---|---|
| phro design | 0.81 | 0.75 |
| anthropic skill-creator | 0.83 | 0.50 to 0.58 |
| plugin-dev skill-development | 0.83 | 0.50 to 0.58 |
| no skill | 0.83 | 0.50 to 0.58 |
| superpowers writing-skills | 0.82 | 0.50 to 0.58 |

The repository records the other arms' outcome scores only as this range, and no per-run values.

**What this shows.** Firing is tied. 0.81 against 0.82 to 0.83 is within one run's swing, so design does not make a skill start more reliably than the model alone. The misses were the same for every arm: requests worded as a summary, on which Haiku called no skill at all ([benchmark.md](../benchmark.md#hard-case-the-new-skill-must-fire)). design's lead is on the structural checks: 0.75 against 0.50 to 0.58.

**Is that lead fair?** Three of the four checks follow from the task prompt every arm received (add one skill, stay out of neighbours' requests, join it to release), so any arm can pass them. `listing_size` is not in the prompt, and it is closest to design's own step 7. In the first 2-run measurement every arm failed it, design included (limit 8,870 characters; design 9,091 and 9,152, the others 9,082 to 9,961). With one case and 3 runs per arm, the 0.75 against 0.58 gap is small evidence.

**What it does not show.** design's own check reported 22 of 22 on the log's requests and 6 of 6 held back (Sonnet, stub bodies); on unseen requests on Haiku it fired about 0.78, the same as no skill (first 2-run measurement). Cost in that measurement: design 71 turns and $2.86 a run against 54 turns and $1.60 for no skill, at API prices ([benchmark.md](../benchmark.md#hard-case-the-new-skill-must-fire)).

---

## 8. Capability comparison

What each skill's source instructs, read from its files; each cell has a `file:line` in [benchmark-design.md](../benchmark-design.md#design). Only cells marked M were graded by a bench case; the rest is a reading of the source, not a measurement. The plugin-dev arm held only its skill-development skill; the full plugin has separate skills for hooks, MCP and agents, so its "no" cells may understate it.

| Capability | phro design | skill-creator | plugin-dev skill-development | superpowers writing-skills |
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

design is broader on placement, vetting, cost and joins; skill-creator leads on description tuning and review tooling, writing-skills on pressure tests.

---

## 9. Limits and what is not measured

- **No firing gain.** On the hard case design ties the model alone on firing; its lead rests on four structural checks, one case and 3 runs per arm, where run-to-run spread is as large as some gaps between arms ([benchmark.md](../benchmark.md#limits)).
- **Cost.** It spent the most of any arm; how often its structural gain matters in daily work is not measured.
- **Exact competitor scores** for the outcome checks, and per-run values, are not recorded in the repository.
- **Who wrote the bench.** The fixture and checks were written by the plugin's author on 2026-12-18; whether they were written before design's behaviour on them was known is not documented.
- **One hard case.** The design hard case cost about $26 at API prices; the proposed next case, which grades what each built skill writes on hidden inputs, is estimated at about $40 and has not run ([benchmark-design.md](../benchmark-design.md#gaps-common-scores-at-the-ceiling)).
- **Model generality.** Firing was judged on Haiku only. route.md tells users to measure on the model their project runs; how Haiku results carry over to other models was not measured.
- **The 1 of 16 result** comes from one project's transcripts; its users are not described further.
- **The 1% listing figure** is stated in SKILL.md without a cited source.
- **Not documented:** a numeric pass threshold or an iteration limit for the fix-and-rerun loop in step 11 (only "a difference of one or two cases is noise, rerun at 3 runs"); false-positive behaviour of the outside-repository checklist.
- **Join verification by firing order** was not exercised by a bench case.
- **Environment.** The hard case ran outside the eval sandbox, which refuses a shell on Windows, so every arm also loaded the same global `CLAUDE.md` ([benchmark.md](../benchmark.md#limits)).

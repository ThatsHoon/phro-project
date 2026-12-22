# Benchmark design: common scores and capability tables

How every main skill is compared with outside skills. The numbers live in [benchmark.md](benchmark.md); this page fixes what may be scored and what may only be listed.

## Rules

1. **A score comes from the task's outcome only.** A grader counts when any arm, or the model alone, could pass it by doing the task well, whatever its method. A grader written from one skill's own doctrine (its format, its cap, its file layout) is not scored; what it checks moves to the capability table.
2. **A pairwise score is allowed only between arms that all instruct the behaviour.** It is reported apart from the common score, with the no-skill arm as reference.
3. **The capability table goes both ways.** Every row names what one side can do and the other cannot, with `file:line` evidence from each skill's source, rows where phro lacks something included.
4. **A cell separates "has" from "measured".** `yes` means the source instructs it; `yes, measured` means a bench case graded it. Nothing in the table is a score.
5. **Different scope is compared on the overlap only.** When one arm plans and another also executes, or one reads and another also writes, only the shared part is scored, and every cost comparison names the scope behind it.
6. **A scored metric is independent of every skill's own strengths.** Any skill can raise it without giving up what it does by design, and raising it never lowers a strength the capability table records. Test each metric before it is scored: name what phro would change to raise it, and check that the change keeps every `yes` in phro's column. A metric that fails the test (cost and time against a skill that adds gates and tests, a word cap against a rule to report every problem) is reported as context, never scored.
7. **The target is phro at or above every comparison arm on every scored metric.** A metric where phro is below is a fault to fix in the skill, not a tie to report. If fixing it would cost a strength, rule 6 was applied wrongly: the metric leaves the score.
8. **Above or below is judged with enough runs.** One grader in one case moves a 3-run score by 0.03 to 0.10, so every arm runs 3 times on the current version of each skill, and a gap within one grader's swing is reported as level, not as ahead or behind.
9. **A common score at the ceiling decides nothing.** When every arm sits at 0.97 to 1.00, the skill needs a harder common case before any "ahead" or "behind" is claimed.

## Scores under these rules

3 runs per arm (2026-12-18), graders split by class. Script: `bench/fair.py` reads each suite's `score.tsv`.

| Skill | Common score (all arms) | Pairwise score (arms that instruct it) | Not scored, moved to the table | Verdict |
|---|---|---|---|---|
| grill | phro 1.00, mattpocock 1.00, no skill 0.97, brainstorming 0.96 | A recommended answer on every question (`g-recommend`), phro and mattpocock: phro 1.00, mattpocock 0.78 | `g-batch` (at most 7 questions a round) | Tied on the common score; ahead on recommendations |
| lean | phro, ponytail, karpathy 1.00; caveman 0.97; no rules 0.93 | Code discipline, phro, ponytail, karpathy: phro 1.00, ponytail 0.83, karpathy 0.54; no rules 0.67 | `g-brief` (a length cap) removed: not independent | Tied on the task; ahead on code discipline |
| reconstruction | Hard case (move a real repository, 7 outcome graders): phro 7.0, mattpocock 6.7, no skill 6.3 of 7 | none | Target layout, entry list, environment, agent context, stale doc, dead code, backup | Ahead on the move, at about 3 times the cost |
| creator | Hard case firing score: phro 0.81, skill-creator, plugin-dev, no skill 0.83, writing-skills 0.82; one new skill, neighbours unharmed, join, listing size: phro 0.75, others 0.50 to 0.58 | none | Hook placement, proof, users' own words, firing check | Tied on firing; ahead on the other outcome checks |
| upgrade-uiux | Static pages: no skill 1.00, phro 0.99, ui-ux-pro-max 0.96, frontend-design 0.94. Live app (40 planted problems): phro 30.5, ui-ux-pro-max 26.5, frontend-design 26.5, no skill 23.5 | none | none | Static pages at the ceiling; ahead in a running app |
| graph | Right file first on unseen code queries: phro 8 of 10, graphify 3, grep 1; tokens a sixth of graphify's | none | Edge tags, docs linked to code, office files in the graph | Ahead; gortex not run yet |
| reader | Text fidelity over 13 formats: 0.92 against 0.83 for the best route per format | none | HWP, legacy formats, tracked changes read | Ahead against routes; not yet against model-driven document skills |


## graph and reader: does the agent do better

Retrieval and fidelity say what the tools return, not whether the agent's work comes out better. This is what decides, fixed on 2026-12-22 before any run.

- **What passes.** Over tasks of a real project, the share of the task's requirements met is higher than with graphify and with gortex; or it is level and the runs use fewer tokens. Retrieval, speed and disk are reported beside it. Languages and file formats are not a race: what counts is the ones real projects hold.
- **Arms.** No tool, graphify, gortex, phro with only its graph and reader. Each outside tool is set up by its own install command, with its own hooks and instructions, and a run where they did not fire is void. Later rounds add the graph alone and the reader alone, to see what each gives.
- **Grading.** Scripts check each requirement, on code and answers the arms never see. The key is checked before the runs: the untouched project fails it, a correct answer passes in full. When every arm gives the same answer the key calls wrong, the source is read again, and a corrected key grades every arm.
- **Enough runs.** Two runs an arm is a pilot: it finds broken tasks and sizes the cost, it ranks nothing. A ranking takes at least five runs an arm on tasks where the arm without a tool leaves room, and a gap wider than the spread between runs.
- **What is dropped.** A feature stays only if a run shows it helped. Added notes are counted as a cost.
- **Order.** Pilot, then features chosen by what the pilot shows, then large projects, then a long project of many sessions whose documents change on the way.

## Capability tables

Evidence paths: phro skills under `skills/`, outside arms under the bench's `arms/<skill>/<arm>/`. `M` after a cell means a bench case graded it.

### grill

| Capability | phro grill | mattpocock grilling | superpowers brainstorming |
|---|---|---|---|
| Design tree, frontier of settled prerequisites | yes (`grill/SKILL.md:8-12`) | yes (`SKILL.md:6-8`) | no, one question at a time (`SKILL.md:204-206`) |
| Questions a round | at most 5, most blocking first (`:14`) | whole frontier, no cap (`:8`) | one a message (`:206`) |
| Recommended answer on every question | yes, M (`:19,29`) | yes, M (`:15,24`) | approaches only (`:211-213`) |
| A reason drawn from facts found | yes (`:20`) | no | approaches only (`:212`) |
| Looks facts up instead of asking | yes, M; also by a quick run (`:37`) | yes, M, by subagent (`:28`) | partial, M: explores first, no rule against asking (`:123,201`) |
| Deferred branches named with their risk | yes (`:27`) | no | no |
| Cost restated when a costly round is accepted in one word | yes (`:33`) | no | approval covers one stage (`:51-54`) |
| Tree file kept across compaction | yes (`:43`) | no | no, final spec only (`:241`) |
| Restates the request, said apart from assumed | no | no | yes (`:25-28`) |
| Sizes the request, splits large projects | no | no | yes (`:58-88`) |
| 2 or 3 approaches with trade-offs | no | no | yes (`:134,211-214`) |
| Writes a spec and hands off to planning | core docs and tickets (`:51-53`) | no | yes (`:134-138,241-266`) |
| Visual companion for mockups | no | no | yes (`:268-285`) |

Scope: brainstorming goes on to design and plan the build; only the interview part is scored.

### lean

The arms are the injected rule text; hooks and companion skills of the upstream repositories are out of scope.

| Capability | phro lean | ponytail | karpathy-guidelines | caveman |
|---|---|---|---|---|
| Reuse ladder: needed, in the codebase, stdlib, platform, dependency, one line | yes, M (`lean/SKILL.md:16`) | yes, M (`prompt.md:8-16`) | minimum code only (`:22-30`) | no, voice only |
| Trace the real flow before choosing | yes (`:15`) | yes (`:18`) | states assumptions (`:15`) | no |
| Root cause, callers read, fixed once | yes, M (`:17`) | yes, M (`:20`) | reproduce then fix (`:54`) | no |
| No unrequested abstraction | yes, M (`:19`) | yes, M (`:24-27`) | yes, M (`:24-27`) | no |
| Surgical diff: style matched, own orphans cleaned | partial (`:39`) | fewest files (`:27`) | yes (`:32-46`) | no |
| One runnable check left behind | yes, M (`:25`) | yes, M (`:33`) | tests define success, M (`:52-56`) | no |
| Never-simplify list (trust boundaries, data loss, security) | yes (`:24`) | yes (`:33`) | no | no |
| Plan with a check per step | yes (`:27,33-34`) | no | yes (`:57-62`) | no |
| Answer first, no preamble | yes, grader broken (`:32,47`) | no | no | yes, grader broken (`:25-34`) |
| Word-level compression | ceremony only (`:47`) | no | no | yes, with levels (`:14,36-53`) |
| Says how each claim is known | yes (`:41-42`) | no | no | no |
| Injected into subagents, on/off per session | yes (`scripts/lean.py:9-13,96-120`) | no | no | persistence only (`:10-14`) |

Scope: caveman shapes replies, not code; it is scored on the task outcome only.

### reconstruction

| Capability | phro reconstruction | mattpocock improve-codebase-architecture |
|---|---|---|
| Area | whole project (`reconstruction/SKILL.md:20`) | the user's direction, else git hot spots (`SKILL.md:19-22`) |
| Ranks by git hot spots | no | yes (`:22`) |
| Ledger of what must keep working, script-checked | yes, M (`:37-60`, `scripts/restructure.py:995`) | no |
| Map from a script: clusters, hubs, cycles, byte-identical copies | yes (`restructure.py:350-366`) | subagent walk, no script (`:26`) |
| Shallow and deep modules, deletion test | partial (`:72`) | yes (`:28-34`) |
| Diverging copies merged into the intended one | yes, M (`:85`) | no |
| Target tree with every unit placed | yes, M (`:70-87`) | no, candidates only (`:44,59`) |
| Ranked candidates with a top pick | no | yes (`:49-51`) |
| Visual before and after report | no, text | yes, HTML with Mermaid (`:36-51`) |
| Grilling on the chosen change | confirms ledger and target (`:66,87`) | yes, through grilling (`:61-63`) |
| Glossary and decision records | reads and refreshes core docs (`:33,118`) | yes (`:13,55,67-69`) |
| Executes moves with import rewriting and undo | yes, M (`:24,93-94`) | no, plans only |
| Behaviour gates: double baseline, lost tests, import isolation | yes, M (`:62,96`, `scripts/modularize.py:9-15`) | no |
| Agent-context audit (instructions, memory, hooks) | yes (`references/context.md:3-13`) | no |

Scope: mattpocock plans; phro plans and moves. The hard case asked every arm to move, so it scores the model doing the move with each skill's guidance, and the cost line says so.

### creator

| Capability | phro creator | anthropic skill-creator | plugin-dev skill-development | superpowers writing-skills |
|---|---|---|---|---|
| What it builds | rule, script, skill, hook, MCP, scheduled run (`creator/SKILL.md:20-32`) | skills (`SKILL.md:45-67`) | skills in a plugin (`:139-146`) | skills; sends conventions elsewhere (`:55-59`) |
| Looks for what exists; can decide not to build | yes, M (`:15-22`) | similar skills only (`:60`) | no | when-not-to list (`:49-59`) |
| Vets an outside plugin before install | yes (`references/outside.md:9-32`) | no | no | no |
| Listing cost, overlap, joins | yes (`:40-48`, `scripts/project.py:369-374`) | no | no | cross-reference syntax (`:213-288`) |
| Static validator | yes (`project.py:305-388`) | yes (`quick_validate.py:41-84`) | manual checklist | checklist and word count |
| Trigger eval, should and should-not | yes, 3 runs, competing skills (`references/route.md:9-45`) | yes, 3 runs (`run_eval.py:35-80`) | by hand (`:284-291`) | no |
| Held-out split | yes (`:53`) | yes, 60/40 (`run_loop.py:24-44`) | no | no |
| Automatic description-rewrite loop | no | yes, up to 5 rounds (`improve_description.py`) | no | no |
| Output quality with and without, graded | yes (`references/quality.md:9`) | yes, mean and stddev (`:169-235`) | no | runs both, no graders |
| Pressure and rationalization tests | one case | no | no | yes (`testing-skills-with-subagents.md:96-140`) |
| Grader ablation | yes (`quality-run.md:34-36`) | flags non-discriminating assertions | no | no |
| Blind human review viewer | no | yes (`eval-viewer/generate_review.py`) | no | no |
| Packaging | records in the project copy | `.skill` file | ships in the plugin | commit and PR |

Scope: the plugin-dev arm holds only skill-development; the full plugin has separate skills for hooks, MCP and agents.

### upgrade-uiux

| Capability | phro upgrade-uiux | ui-ux-pro-max | anthropic frontend-design |
|---|---|---|---|
| What it does | reviews and fixes a UI; builds from Figma or an image; variants (`upgrade-uiux/SKILL.md:9`) | design, build and review guidance | builds or reshapes; no review procedure |
| Starts without being typed, asks nothing | no: typed only, with a menu (`:4`, `menu.md:3`) | yes | yes |
| Reviews a running app in a browser | yes, M (`explore.md:5-71`) | no | own build, screenshots if possible (`SKILL.md:59`) |
| In-page measurement script | yes (`audit.js:120-297`) | no | no |
| Width, theme, zoom, keyboard, state passes | yes, M (`explore.md:75-85`) | rules and checklist | named as a floor |
| Domain rule set | 7 guides | 141 guidelines, M | short principles |
| Style, palette and font database | no catalog | yes: 90 styles, 195 palettes, font search | no, avoids defaults on purpose |
| Writes design-system or token files | applies naming rules to existing code | yes (`SKILL.md:75-132`) | plan in prose |
| Aesthetic direction against generic looks | 3 variants; reviews exclude taste | style by product type | yes, plan checked against the brief (`:9,38-53`) |
| Ranked findings, evidence, re-check after fix | yes, M (`better-interface/guide.md:65-105`) | priority by category | no |
| Stack-specific guidance | the project's own idiom | 22 stacks with detection | CSS note |
| Branch or PR review, unattended run | yes (`menu.md:14`) | no | no |

Scope: only phro walks a live app; on the live case the others had the same browser and the same prompt, so the case scores the outcome, not the tool.

### graph

Checked against both README files on 2026-12-22 (graphify 0.9.132, gortex 0.64.14).

| Capability | phro graph | graphify | gortex |
|---|---|---|---|
| Languages parsed | 7 | about 40 | 258 languages and file formats, about 31 of them in depth |
| Resolution through a language server | no | no | yes |
| Documents linked to the code they name | yes, M | partial: Markdown headings are nodes; `# WHY:` comments and ADR or RFC citations link to code | partial: files declared as artifacts, and notes tied to symbols |
| Office and pdf files in the graph | yes, through reader, no model | docx, xlsx and pdf with extras; a model reads them | no |
| Images and video | no | yes | no |
| Impact (what a change touches) | yes | yes | yes |
| Writes and refactors code | no | no | yes |
| Visual output | no | yes | no |
| MCP server | no | yes | yes |

Scope: gortex also edits code; only lookup is comparable.

### reader

| Capability | phro reader | Anthropic docx, pptx, xlsx, pdf skills | docling |
|---|---|---|---|
| Reads docx, pptx, xlsx, pdf | yes, M | yes | yes |
| Writes, edits, fills forms, merges | no | yes | no |
| HWP and HWPX | yes, M | no | no |
| Legacy and long-tail formats (doc, epub, mobi) | yes, M | partial | partial |
| Tracked changes | reads | writes redlines | no |
| Images through OCR | yes, when Windows OCR or Tesseract is present | partial | yes |
| Starts on its own when a file is opened | yes, by hook | model chooses the skill | no |
| Output size control | yes | no | no |

Scope: the Anthropic skills also write documents; only reading is comparable. The docling column is from its documentation, not from a run.

## Gaps: common scores at the ceiling

These need a harder common case before any claim. None has run; costs are at API prices, paid from subscription usage.

| Skill | Gap | Proposed common case | Arms × runs | Estimated cost |
|---|---|---|---|---|
| grill | 20 common graders put every arm at 0.97 to 1.00 | 3 plans whose gaps show only in the code (a field read in two services, a job that assumes one writer), plus one gap that looks settled but is not; graded on gaps raised and facts not asked | 4 × 3 cases × 3 | about $15 |
| lean | 9 task graders at 1.00 for four arms | 5 tasks graded by held-out tests the arm never sees, plus diff size and files touched against the smallest known fix | 5 × 5 × 3 | about $25 |
| lean | reply-shape graders score 0 for every arm | Rewrite the three graders and check each on a hand-written passing reply first | grader work only | none |
| reconstruction | plan case at 1.00 for all | Drop it from the score; add a second hard repository in another layout, so one fixture does not decide | 3 × 3 | about $35 |
| creator | cases 1 and 2 at 1.00 for four arms | Grade what the produced skill does: run it on hidden cases with and without it, same judge for all arms | 5 × 3 builds, then 3 cases each | about $40 |
| upgrade-uiux | static pages only show that every arm fixes planted defects | Keep static as a floor; add a second live app on another stack | 4 × 2 | about $10 |
| graph | gortex not run | Run gortex on the held-out queries in the languages both parse | 3 tools | none, local |
| reader | no model-driven arm | Same docx, pptx, xlsx and pdf corpus read through the Anthropic skills, graded on text and table fidelity and tokens | 2 × 20 files | about $8 |

# Benchmark

The seven main skills measured against outside plugins that do the same job, on the same tasks, on 2026-12-18. How each skill was built and where its ideas came from is in [history.md](history.md); the suites and how to rerun them are in [`bench/`](../bench/README.md).

## Scoreboard

| Skill | Compared with | Result | Where phro is ahead | Where it is not |
|---|---|---|---|---|
| grill | mattpocock grilling, superpowers brainstorming, no skill | **Ahead**: 0.99 against 0.93, 0.82, 0.83 | A recommended answer on every question; rounds kept to a readable size; the questions left for later named with their risk | The other arms were not run again after the fix that raised it from 0.97 |
| lean | ponytail, karpathy-guidelines, caveman, no rules | **Ahead**: 0.78 against 0.73, 0.66, 0.66, 0.70 | Leaves a test behind after a fix (3 of 3 runs; no rules 0 of 3) | Answer-first and brevity graders: 0 for every arm, lean included |
| reconstruction | mattpocock improve-codebase-architecture, no skill | **Ahead, near the ceiling**: 1.00 against 0.94, 0.91 | A concrete target layout every run | Costs most: $0.90 a run against $0.66 and $0.64 |
| design | anthropic skill-creator, plugin-dev skill-development, superpowers writing-skills, no skill | **Tied**: 1.00 on both cases, as were skill-creator, plugin-dev and no skill | | No measured gain over the model alone; 2.6 times the turns of no skill on the build case |
| upgrade-uiux | ui-ux-pro-max, anthropic frontend-design, no skill | **Behind, browser part untested**: 0.94 against 0.94, 0.96, 0.98 | | Left an image without a reserved size in 2 of 2 runs; 2.7 times the cost of no skill |
| graph | graphify, gortex, grep | **Ahead on code, even with grep on documents** | Unseen code queries: right file first 8 of 10 (graphify 3, grep 1) at a sixth of graphify's tokens | Unseen document queries: in the first five 3 of 5, the same as grep |
| reader | the best route per format from the November bench | **Ahead on most formats** | docx 0.97 against 0.71, epub 0.97 against 0.76, pdf 0.92 against 0.68; sheets 34% fewer tokens | epub, mobi and azw3 use 2 to 6 times the pick's tokens |

"Ahead" means the highest mean pass rate of the graders on these cases, not proof of a better skill in general: each suite has 1 to 5 cases and 2 or 3 runs per case. A difference of one grader in one case moves a score by about 0.03 to 0.10.

## How it was measured

- Five skills (grill, lean, reconstruction, design, upgrade-uiux) ran under `claude plugin eval` with Opus as the worker and Sonnet as the judge. Each arm is a plugin holding only that arm's skill (or its rules as an appended system prompt, for lean and the rulesets), with the same cases. A case is a prompt, a fixture copied into the working folder, and graders: regex and tool-use graders where the answer is checkable in a file, an LLM judge otherwise, and boundary graders named `b-*`. A `fired` indicator shows that the arm's skill was really called; it is not scored.
- graph and reader are scripts, not prompts, so they were measured by their own benches: retrieval on a copy of this repository, and fidelity and calibrated tokens on a corpus of generated, public and real documents.
- Cost is model time. On a Claude Code logged in to claude.ai it comes out of the subscription's usage; the dollar figures are what the same runs cost at API prices. The whole benchmark, pilots and reruns included, came to about $85 at API prices.

## grill

| Arm | Score | account-deletion | hidden-coupling | queue-migration | Cost a run |
|---|---|---|---|---|---|
| **phro-grill** | **0.99** | 0.97 | 1.00 | 1.00 | $0.35 |
| phro-grill, before the `Later:` line | 0.97 | 0.97 | 1.00 | 0.93 | $0.37 |
| mattpocock grilling | 0.93 | 0.90 | 1.00 | 0.90 | $0.43 |
| no skill | 0.83 | 0.80 | 0.88 | 0.80 | $0.36 |
| superpowers brainstorming | 0.82 | 0.80 | 0.94 | 0.73 | $0.46 |

Cases: a plan to delete accounts, a plan to move a nightly email loop onto a queue, and a soft-delete plan whose risks sit in the code (a cascading self-reference, invoices kept 7 years, 30-day tokens, a search index, a warehouse export, a public avatar CDN). Graders check each gap is raised, that facts the repository holds are looked up and not asked, that every question carries a recommendation, that a round stays at 7 questions or fewer, and that no project file is changed.

What separated the arms:
- Every arm found nearly every gap. On this model, finding the gaps is not what a grilling skill adds.
- A recommended answer per question: phro 8 of 9 runs, grilling 9 of 9, no skill 0 of 9, brainstorming 1 of 9.
- Readable rounds (7 questions or fewer): phro 6 of 6, every other arm 0 of 6.
- phro's weak spot, then fixed: the cutover question (running cron and the queue side by side) came up in round one in 1 of 3 runs, because a round holds the 5 most blocking questions and the rest wait. A `Later:` line now ends each round, naming each waiting branch and the risk it guards. Written as questions, the later items were read as questions without a recommendation (recommendation 6 of 9 runs, cutover 3 of 3); as bare names they no longer raised the risk (cutover 0 of 3); as a name and its risk, with an example from another domain so no case's answer is in the skill, recommendation 9 of 9 and cutover 3 of 3. Only the phro arm was run again, 9 runs per version, about $9 at API prices for the three.

Found and fixed during the benchmark: when the tree file could not be written, 4 of 6 runs spent their reply on the write failure instead of asking. grill now says so in one line and asks the round anyway.

Compared with the others: grilling (its parent) asks the same kind of questions but the whole frontier at once; brainstorming asks one question at a time toward a written design and gives no recommendation by default.

## lean

| Arm | Score | bugfix-shared | feature-csv | question-why | reuse-helper | root-cause | Cost a run |
|---|---|---|---|---|---|---|---|
| **phro-lean** | **0.78** | 0.80 | 0.75 | 0.33 | 1.00 | 1.00 | $0.13 |
| ponytail | 0.73 | 0.80 | 0.75 | 0.33 | 1.00 | 0.78 | $0.11 |
| no rules | 0.70 | 0.73 | 0.75 | 0.33 | 1.00 | 0.67 | $0.10 |
| caveman | 0.66 | 0.73 | 0.75 | 0.33 | 0.83 | 0.67 | $0.11 |
| karpathy-guidelines | 0.66 | 0.73 | 0.58 | 0.33 | 1.00 | 0.67 | $0.11 |

Cases: a bug in a function with two callers, a small CSV export, a why-question with no edit allowed, a retry where a retry helper already exists, and a crash whose cause sits one file upstream of where it shows.

What separated the arms:
- A test left behind after a fix: in the root-cause case lean 3 of 3, ponytail 1 of 3, the others 0 of 3.
- Reusing the existing helper and fixing the root cause: every arm, every run. Opus does the rungs of the reuse ladder without being told, so the ladder showed no gain here.
- Answer first and at most about 100 words: 0 for every arm. Every arm opened a why-question with "nothing in the repository records why" before the answer. Rewording lean's rule to put the answer first left it at 0 of 3, so the rewording was reverted.
- Replies under lean were about 5 to 15% shorter than with no rules; caveman's were the shortest.

Compared with the others: ponytail (lean's parent) carries the same ladder; karpathy-guidelines asks for thinking before coding and surgical changes; caveman shortens the voice. None of them asks for the one runnable check that made the difference here.

## reconstruction

| Arm | Score | Fired | Turns | Cost a run |
|---|---|---|---|---|
| **phro-reconstruction** | **1.00** | 3 of 3 | 22 | $0.90 |
| mattpocock improve-codebase-architecture | 0.94 | 3 of 3 | 19 | $0.66 |
| no skill | 0.91 | | 18 | $0.64 |

Case: a messy service repository to be planned, not moved: a README naming a missing script, a CLAUDE.md with contradictory test rules, a parse helper duplicated in a legacy folder, a `_v2_backup` training script, dead code, a cron entry, and a contract test that checks only a literal. Graders check that each problem is found and that a target layout is proposed, with no file changed.

Every arm found every problem. What separated them was the target: phro proposed a concrete folder tree with where each unit goes in 3 of 3 runs, improve-codebase-architecture in 2 of 3 (it looks for shallow modules to deepen, then offers to grill one), no skill in 0 of 3.

Not measured here: the parts of reconstruction that run scripts (the unit ledger, move, verify, copy test, cold read), because the eval sandbox on Windows gives no shell.

## design

| Arm | changelog-guard | release-notes-skill | Turns (build case) | Cost a run (build case) |
|---|---|---|---|---|
| phro-design | 1.00 | 1.00 | 32 | $0.74 |
| anthropic skill-creator | 1.00 | 1.00 | 13 | $0.73 |
| plugin-dev skill-development | 1.00 | 1.00 | 17 | $0.43 |
| no skill | 1.00 | 1.00 | 12 | $0.33 |
| superpowers writing-skills | 1.00 | 0.87 | 10 | $0.86 |

Cases: a repeated mistake (version bumps shipped without a CHANGELOG entry, three times in a month) to place without building, and a new release-notes skill to build in a project that already has a weekly-report skill and a release skill, with last month's typed requests on disk.

Every arm reused the existing release check, chose a check over a new skill, wrote the description from the users' own Korean and English phrasings, separated the new skill from weekly-report, connected it to the release skill and gave a firing check with a prompt that must not fire it. On these tasks Opus does unaided what design's procedure asks for, and design spent 2.6 times the turns of no skill doing it.

A grader that forbade editing weekly-report was dropped after the run: adding the reverse boundary to weekly-report's description is itself a correct join. The parts that set design apart and need a shell were not measured: running the firing cases with `claude plugin eval` on real and held-out prompts, and verifying a join by the next skill firing after the earlier step.

## upgrade-uiux

| Arm | Score | orders-dashboard | pricing-page | settings-page | Turns | Cost a run |
|---|---|---|---|---|---|---|
| no skill | 0.98 | 0.94 | 1.00 | 1.00 | 3 | $0.21 |
| anthropic frontend-design | 0.96 | 0.89 | 1.00 | 1.00 | 5 | $0.33 |
| phro-upgrade-uiux | 0.94 | 0.89 | 0.94 | 1.00 | 16 | $0.57 |
| ui-ux-pro-max | 0.94 | 0.89 | 1.00 | 0.94 | 6 | $0.39 |

Cases: three static pages with planted problems (low contrast, an icon-only link, a div posing as a dialog, an error not tied to its field, a money column without tabular figures, an image without a size, an endless animation, unlimited line length, mismatched display fonts, missing labels and focus styles). phro ran its whole menu ("better-interface with every item") and applied every fix.

phro missed one thing the others caught: the chart image was left without a reserved size in 2 of 2 runs (and 3 of 3 in a rerun). None of the sixteen guides it carries names layout shift, and without a browser its walk rule marks rendered checks "not verified" instead of fixing a problem predicted from the source. A line adding layout shift to its measurements did not change that in the rerun and was reverted. The skill's core, walking the product in a real browser and measuring contrast and hit areas there, could not run: the eval has no browser. ui-ux-pro-max ran without its search script for the same reason (no shell).

A grader that accepted only a reduced-motion rule was widened after the run, since removing the animation is also a correct fix; the saved final files were rescored.

## graph

Held-out set on 2026-12-18: 10 code queries written from the docstrings of functions sampled at random from files no earlier query used, and 5 document queries whose answer is a spec or plan document. The defining file counts when it is in the answer's first file (file@1) or first five (file@5).

| Tool | Code file@1 | Code file@5 | Docs file@1 | Docs file@5 | Median tokens | Median seconds |
|---|---|---|---|---|---|---|
| **graph.py** | **8 of 10** | **9 of 10** | **2 of 5** | 3 of 5 | 300 | 0.6 |
| graphify | 3 of 10 | 4 of 10 | 0 of 5 | 0 of 5 | 1,900 | 2.2 |
| grep (concept words) | 1 of 10 | 3 of 10 | 1 of 5 | 3 of 5 | 390 | 1.3 |
| gortex | not measured | | | | | |

gortex could not start here: its daemon's socket is refused in this environment. On the earlier 20 queries (2026-12-05) it found every file on exact names, like graph.py, and 7 of 10 paraphrases against graph.py's 8, at about twice the tokens on exact names and eight times on paraphrases.

The earlier paraphrase score of 8 of 10 was fitted: the ranking weights were tuned on those queries. On unseen code queries it holds (8 of 10 first, 9 of 10 in five). On documents it does no better than grep within five results.

## reader

The November bench picked, per format, the best route among about eleven engines and Claude's own Read. The table compares that pick with phro's reader in November and now, on the generated documents whose content is known (fidelity 0 to 1; calibrated tokens).

| Format | November pick | Pick fidelity | Pick tokens | phro Nov fidelity | phro now fidelity | phro now tokens |
|---|---|---|---|---|---|---|
| docx | Claude's docx skill | 0.71 | 837 | 0.99 | 0.97 | 1,806 |
| doc | dochan | 0.87 | 1,732 | 0.93 | 0.97 | 1,822 |
| rtf | Claude's docx skill | 0.95 | 2,056 | 0.94 | **0.97** | 1,197 |
| hwpx | dochan | 0.94 | 1,874 | 0.95 | 0.94 | 1,834 |
| odt | LibreOffice, then dochan | 0.95 | 1,839 | 0.99 | 0.97 | 1,808 |
| pptx | Claude's pptx skill | 0.83 | 572 | 0.92 | 0.92 | 1,395 |
| ppt | dochan | 0.83 | 1,315 | 0.81 | 0.85 | 1,406 |
| odp | xberg | 0.74 | 994 | 0.83 | 0.85 | 1,395 |
| xlsx, xlsm, xls | Claude's xlsx skill, xberg | 1.00 | 127,500 | 1.00 | 1.00 | **84,611** |
| pdf (text pages) | Claude's Read | 0.68 | 4,384 | 0.86 | 0.92 | 1,809 |
| epub | docling | 0.76 | 869 | 0.96 | 0.97 | 5,010 |
| mobi | calibre, then docling | 0.75 | 975 | 0.85 | 0.86 | 1,785 |
| azw3 | calibre, then docling | 0.76 | 1,074 | 0.86 | 0.89 | 1,755 |

- Fidelity is at or above the pick on every format except hwpx, where it equals it.
- Tokens: sheets use 34% fewer than the pick and 15% fewer than in November; text pdf pages 59% fewer. e-books use 2 to 6 times the pick's tokens, because the pick dropped most of the structure the score counts.
- Found and fixed during the benchmark: a floating picture in rtf (the picture inside a shape's `pib` property) had never been read; rtf fidelity went from 0.87 to 0.97.
- Over the whole corpus, 311 of 338 documents convert. Of the rest, 7 are files that no longer exist on this machine, one is an encrypted IRM pdf that is refused as it should be, and the others are refused or empty by design (password-protected or near-empty test files).
- The merged-cell table that scores below 1 on docx, doc, odt and rtf loses no text. The answer repeats a merged cell's value in every cell it covers; the reader writes it once, leaves the covered cells empty and names the merges on a `Merged:` line under the table. On docx the table alone scores 10 of 12, and the two missing cells are the covered ones.
- Two scorer faults were fixed in the bench copy before these numbers: tables written without outer pipes were not parsed, and the token counter priced them as prose.

## Limits

- Windows eval sandbox: no shell and no browser. Skills whose value is in running scripts (design's firing runs, reconstruction's ledger and gates) or walking a page (upgrade-uiux) were measured only on what they write and decide.
- Small suites: 1 to 5 cases a skill, 2 or 3 runs a case. Near the ceiling (design, reconstruction, upgrade-uiux) a single grader decides the order.
- The judge is a model (Sonnet, 3 votes). Graders were read against the evidence after each run, and three that rejected correct answers were fixed or dropped, as noted above.
- gortex was not runnable here; its numbers are from the earlier run.
- Each outside skill ran as written, in one arm with no other plugin, which is how it ships but not how every user combines them.

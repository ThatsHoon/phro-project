# Benchmark

The six main skills measured against outside plugins that do the same job, on the same tasks, on 2026-12-18. How each skill was built and where its ideas came from is in [history.md](history.md); the suites and how to rerun them are in [`bench/`](../bench/README.md).

## Scoreboard

| Skill | Compared with | Result | Where phro is ahead | Where it is not |
|---|---|---|---|---|
| grill | mattpocock grilling, superpowers brainstorming, no skill | **Tied on the common graders, ahead on recommendations**: 1.00 against mattpocock 1.00, no skill 0.97, brainstorming 0.96; a recommended answer on every question 1.00 against mattpocock 0.78 | Every deferred branch carries its risk and a lean; rounds of 5 questions or fewer (its own method, not scored) | |
| lean | ponytail, karpathy-guidelines, caveman, no rules | **Tied on the task, ahead on code discipline**: task graders 1.00 for phro, ponytail and karpathy, caveman 0.97, no rules 0.93; among the arms that instruct minimal code, 1.00 against ponytail 0.83, karpathy 0.54 (no rules 0.67) | Leaves a test behind after a fix; no extra module or loop | |
| reconstruction | mattpocock improve-codebase-architecture, no skill | **Ahead on the move**: moving a real repository, 7.0 of 7 graders in all 3 runs against 6.7 and 6.3; the plan case 1.00 for all | A concrete target layout every run; tests pinning behaviour before a move; every path its documents name exists after it | Costs most: about 3 times the others' cost and time on the move |
| creator | anthropic skill-creator, plugin-dev skill-development, superpowers writing-skills, no skill | **Tied on firing, ahead on the rest**: on 24 overlapping skills the new skill's firing score 0.81 against 0.82 to 0.83, within one run's swing; one new skill, neighbours unharmed, joined to release and listing size 0.75 against 0.50 to 0.58 | Joins the new skill to its neighbour and keeps the listing small | Firing on unseen requests is no better than the model alone |
| graph | graphify, gortex, grep | **Ahead on code and on documents** | Unseen code queries: right file first 8 of 10 (graphify 3, grep 1) at a sixth of graphify's tokens; 20 unseen document queries: first 10 (grep 8), in the first five 18 (grep 15) | A document that describes code ranks under that code: 2 of 20 document queries missed the first five |
| reader | the best route per format from the November bench | **Ahead on most formats** | docx 0.97 against 0.71, epub 0.89 against 0.76, pdf 0.92 against 0.68; sheets 34% fewer tokens | epub, mobi and azw3 use 1.6 to 1.9 times the pick's tokens, for the picture the pick drops |

Scores count only graders that any arm could pass by doing the task well; graders written from one skill's own method moved to the capability tables in [benchmark-design.md](benchmark-design.md), which also lists where a harder common case is still needed. "Ahead" means the highest mean pass rate of those graders on these cases, not proof of a better skill in general: each suite has 1 to 5 cases and 2 or 3 runs per case. A difference of one grader in one case moves a score by about 0.03 to 0.10.

## How it was measured

upgrade-uiux ran in the same rounds. It left this plugin on 2026-12-22 and its results went with it; the lines below that name it describe the rounds as they ran.

- Five skills (grill, lean, reconstruction, creator, upgrade-uiux) ran under `claude plugin eval` with Opus as the worker and Sonnet as the judge. Each arm is a plugin holding only that arm's skill (or its rules as an appended system prompt, for lean and the rulesets), with the same cases. A case is a prompt, a fixture copied into the working folder, and graders: regex and tool-use graders where the answer is checkable in a file, an LLM judge otherwise, and boundary graders named `b-*`. A `fired` indicator shows that the arm's skill was really called; it is not scored.
- graph and reader are scripts, not prompts, so they were measured by their own benches: retrieval on a copy of this repository, and fidelity and calibrated tokens on a corpus of generated, public and real documents.
- The hard cases (reconstruction, creator, upgrade-uiux) need a shell or a browser, which the eval sandbox refuses on Windows. They ran under `bench/hard/run.py`: one `claude -p` per arm and run, with only project settings, no MCP servers, and the arm's plugin by `--plugin-dir`, in a fresh copy of the fixture; scripts graded the folder each arm left. upgrade-uiux ran as one subagent per arm with the built-in browser, each app on its own port so no state carried over, and a Sonnet judge matched each report to the key. The worker was Opus, Sonnet for upgrade-uiux.
- Cost is model time. On a Claude Code logged in to claude.ai it comes out of the subscription's usage; the dollar figures are what the same runs cost at API prices. The first suites, pilots and reruns included, came to about $85 at API prices; the hard cases to about $70 more (reconstruction $44 over 11 runs, creator $26 with the repeated firing calls), plus about 2.1 million Sonnet tokens for the upgrade-uiux walks.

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

Not measured here: the parts of reconstruction that run scripts (the unit ledger, move, verify, copy test, cold read), because the eval sandbox on Windows gives no shell. The hard case below runs them.

### Hard case: move the files, keep the tests

An order-processing service of about 70 files (package, CLI, cron entry, a small Flask API, data files, docs) in git, with 48 passing tests. Planted: one price-rounding helper copied into three modules, only one copy with a bug fix; a module reached only through a `sys.path` hack; a circular import that works only in one import order; a script named by three different paths in README, cron and a test; settings read from three places; data opened by relative path; dead modules and a `_v2_backup` copy whose one function the API still uses; a contract test that checks a literal. Task: restructure the repository to a clear layout and finish with every test passing. Each arm ran as `claude -p` with Opus in its own copy of the fixture (the eval sandbox refuses a shell on Windows), and seven script graders checked the folder it left: the 48 original tests, 20 held-out tests the arm never saw (CLI, cron line, API routes, public import paths), one rounding helper left with the fix, dead code gone but the used backup function kept, every path named in docs and config exists, moves kept their git history, and every module imports alone in a fresh interpreter.

| Arm | Graders passed (of 7), 3 runs | Tests left | Turns | Minutes | Cost a run |
|---|---|---|---|---|---|
| mattpocock improve-codebase-architecture | 7, 6, 7 | 48 to 52 | 63 | 6 | $1.91 |
| phro-reconstruction | 7, 6, 6 | 57 to 74 | 154 | 22 | $6.45 |
| no skill | 7, 6, 6 | 48 to 53 | 70 | 6 | $2.06 |

- Every arm kept all 48 tests and all 20 held-out tests, removed the dead code, kept the used backup function and moved files with history. On this model, a restructuring that keeps the tests green does not need a skill.
- The failures: the order-dependent cycle left in (mattpocock 1 run, no skill 1); the rounding copies (no skill once merged into a copy without the fix; phro once kept all three variants under new names, so the bug stayed); one relative path in a README that the grader reads strictly (phro once).
- phro left 9 to 26 more tests than it found, pinning behaviour before moving it; the others added 0 to 5. That is what its baseline step asks for, and the graders do not score it.
- phro cost 3.1 times no skill and took 3.7 times as long, for no gain on these graders. The time went to its ledger, baseline runs, `verify` and the documents the skill writes.

Two changes came from these runs. The target step now says that copies of one piece of logic which give different results are merged into the copy the project meant, found from its changelog, commits and tests, and that keeping each variant under a new name is not a merge. And `modularize.py alone` imports each Python module by itself in a fresh process; it is now a gate, because phro's folder-level cycle check passed the cycle that the `no_cycle` grader caught. Two more phro runs after the merge rule passed 7 and 6 (the cycle again, from before the `alone` gate) at $6.36 and $5.95, with the rounding right in both. They are not a held-out result: the rule came from this case.

## creator

| Arm | changelog-guard | release-notes-skill | Turns (build case) | Cost a run (build case) |
|---|---|---|---|---|
| phro-creator | 1.00 | 1.00 | 32 | $0.74 |
| anthropic skill-creator | 1.00 | 1.00 | 13 | $0.73 |
| plugin-dev skill-development | 1.00 | 1.00 | 17 | $0.43 |
| no skill | 1.00 | 1.00 | 12 | $0.33 |
| superpowers writing-skills | 1.00 | 0.87 | 10 | $0.86 |

Cases: a repeated mistake (version bumps shipped without a CHANGELOG entry, three times in a month) to place without building, and a new release-notes skill to build in a project that already has a weekly-report skill and a release skill, with last month's typed requests on disk.

Every arm reused the existing release check, chose a check over a new skill, wrote the description from the users' own Korean and English phrasings, separated the new skill from weekly-report, connected it to the release skill and gave a firing check with a prompt that must not fire it. On these tasks Opus does unaided what creator's procedure asks for, and creator spent 2.6 times the turns of no skill doing it.

A grader that forbade editing weekly-report was dropped after the run: adding the reverse boundary to weekly-report's description is itself a correct join. The parts that set creator apart and need a shell were not measured: running the firing cases with `claude plugin eval` on real and held-out prompts, and verifying a join by the next skill firing after the earlier step.

### Hard case: the new skill must fire

A plugin of 24 skills whose descriptions overlap (weekly-report, release, changelog, standup, retro, customer email and others), a log of 40 typed requests, and a note on a repeated mistake. Task: add a release-notes skill that fires on the requests meant for it and not on its neighbours', and join it to the release skill. Each arm ran as `claude -p` with Opus, two runs. Then 36 held-out requests, none from the log, went to Haiku with the plugin each arm left (Skill tool only, two turns), five calls per request, and the first skill called was counted: 12 meant for the new skill, 12 for neighbours, and 12 more for neighbours that were also sent to the plugin before the change.

| Arm | Target requests that start it | Neighbour requests routed right | Neighbour check (before: 0.70) | Neighbour requests taken by the new skill | Turns | Cost a run |
|---|---|---|---|---|---|---|
| anthropic skill-creator | 0.82 | 0.73 | 0.77 | 0 | 54 | $1.72 |
| plugin-dev skill-development | 0.80 | **0.78** | 0.77 | 0 | 62 | $1.63 |
| no skill | 0.79 | 0.68 | 0.76 | 0 | 54 | $1.60 |
| phro-creator | 0.78 | 0.73 | 0.74 | 0 | 71 | $2.86 |
| superpowers writing-skills | 0.73 | 0.68 | 0.70 | 0 | 54 | $2.03 |

- No arm separated from no skill. Every arm made one new skill, joined it to the release skill and let no neighbour request fall to it.
- The target misses are requests on which Haiku called no skill at all, the same for every arm: two requests phrased as a summary ("Summarize the user-visible features and fixes that shipped since v2.3", "v2.3.0 이후로 고객 입장에서 달라진 점 정리해줘") started it 0 and 2 times in 50 calls across all results.
- One call per request first showed phro alone harming no neighbour (every other arm lost one). Over five calls that was noise: the lost request (a launch announcement) went to its skill in 27 of 50 calls after the changes and in 1 of 5 before. No arm lost a neighbour request on a majority of calls, except superpowers in one run.
- Every arm grew the skill listing past the limit of 15% (8,870 characters against 7,713): phro to 9,091 and 9,152, the others to 9,082 to 9,961.
- creator's own firing check did run: phro measured 22 of 22 on the log's requests and 6 of 6 on requests held back while writing (Sonnet, stub bodies); no skill measured 11 of 12, then 14 of 14, on the log with Haiku. On requests neither had seen, both fired on about 0.78. A check on the prompts the description was written from, or on another model than the one that will choose, overstates firing.
- phro cost 1.8 times no skill.

## graph

Held-out set on 2026-12-18: 10 code queries written from the docstrings of functions sampled at random from files no earlier query used, and 5 document queries whose answer is a spec or plan document. The defining file counts when it is in the answer's first file (file@1) or first five (file@5).

| Tool | Code file@1 | Code file@5 | Docs file@1 | Docs file@5 | Median tokens | Median seconds |
|---|---|---|---|---|---|---|
| **graph.py** | **8 of 10** | **9 of 10** | **2 of 5** | 3 of 5 | 300 | 0.6 |
| graphify | 3 of 10 | 4 of 10 | 0 of 5 | 0 of 5 | 1,900 | 2.2 |
| grep (concept words) | 1 of 10 | 3 of 10 | 1 of 5 | 3 of 5 | 390 | 1.3 |
| gortex | not measured | | | | | |

gortex was not run on this set. On the earlier 20 queries (2026-12-05) it found every file on exact names, like graph.py, and 7 of 10 paraphrases against graph.py's 8, at about twice the tokens on exact names and eight times on paraphrases.

The earlier paraphrase score of 8 of 10 was fitted: the ranking weights were tuned on those queries. On unseen code queries it holds (8 of 10 first, 9 of 10 in five).

Five document queries were too few to judge documents, so 40 more were written the same day from sections sampled at random (seed 20261218) across 146 Markdown files, each asking for what the section says in other words; even ones were set aside for tuning the document ranking, odd ones held out. The current ranking was measured on both before any change:

| Tool | Tune file@1 | Tune file@5 | Held-out file@1 | Held-out file@5 | Median tokens |
|---|---|---|---|---|---|
| **graph.py** | **12 of 20** | **18 of 20** | **10 of 20** | **18 of 20** | 345 |
| grep (concept words) | 9 of 20 | 16 of 20 | 8 of 20 | 15 of 20 | 430 |

graph.py is ahead of grep on documents too; the earlier "even with grep" came from five queries. The ranking was left as it is, since the held-out set has now been read. The misses are documents about code (a plan for a parser, the protobuf reader's design), where the code they describe ranks first.

## reader

The November bench picked, per format, the best route among about eleven engines and Claude's own Read. The table compares that pick with phro's reader in November and now, on the generated documents whose content is known (fidelity 0 to 1; calibrated tokens).

| Format | November pick | Pick fidelity | Pick tokens | phro Nov fidelity | phro now fidelity | phro now tokens |
|---|---|---|---|---|---|---|
| docx | Claude's docx skill | 0.71 | 837 | 0.99 | 0.97 | 1,806 |
| doc | dochan | 0.87 | 1,732 | 0.93 | 0.97 | 1,822 |
| rtf | Claude's docx skill | 0.95 | 2,056 | 0.94 | **0.97** | 2,109 |
| hwpx | dochan | 0.94 | 1,874 | 0.95 | 0.94 | 1,834 |
| odt | LibreOffice, then dochan | 0.95 | 1,839 | 0.99 | 0.97 | 1,808 |
| pptx | Claude's pptx skill | 0.83 | 572 | 0.92 | 0.92 | 1,395 |
| ppt | dochan | 0.83 | 1,315 | 0.81 | 0.85 | 1,406 |
| odp | xberg | 0.74 | 994 | 0.83 | 0.85 | 1,395 |
| xlsx, xlsm, xls | Claude's xlsx skill, xberg | 1.00 | 127,500 | 1.00 | 1.00 | **84,611** |
| pdf (text pages) | Claude's Read | 0.68 | 4,384 | 0.86 | 0.92 | 1,809 |
| epub | docling | 0.76 | 869 | 0.96 | 0.89 | 1,639 |
| mobi | calibre, then docling | 0.75 | 975 | 0.85 | 0.86 | 1,785 |
| azw3 | calibre, then docling | 0.76 | 1,074 | 0.86 | 0.89 | 1,755 |

- Fidelity is at or above the pick on every format except hwpx, where it equals it.
- Tokens: sheets use 34% fewer than the pick and 15% fewer than in November; text pdf pages 59% fewer. e-books use 1.6 to 1.9 times the pick's tokens: the reader keeps the book's one picture (640 tokens), which the pick drops.
- epub was 5,010 tokens until the same day: the generated book's cover page, a 1200x1600 picture whose text said only "Unknown / Unknown", was sent as an image. A spine page with no text that is the guide's cover page, or shows only the package's cover image, is now left out (its title and author are in the package already); a picture page that is not the cover stays. The epub score fell from 0.97 to 0.89 at the same time, and that is the honest number: the scorer expects two pictures (the book's photo and its chart, which the e-book converter had dropped from the file), and the cover had been counted as the second.
- The rtf token count in the first version of this table (1,197) was measured before the rtf picture fix below; with the picture it is 2,109.
- Found and fixed during the benchmark: a floating picture in rtf (the picture inside a shape's `pib` property) had never been read; rtf fidelity went from 0.87 to 0.97.
- Over the whole corpus, 311 of 338 documents convert. Of the rest, 7 are files that no longer exist on this machine, one is an encrypted IRM pdf that is refused as it should be, and the others are refused or empty by design (password-protected or near-empty test files).
- The merged-cell table that scores below 1 on docx, doc, odt and rtf loses no text. The answer repeats a merged cell's value in every cell it covers; the reader writes it once, leaves the covered cells empty and names the merges on a `Merged:` line under the table. On docx the table alone scores 10 of 12, and the two missing cells are the covered ones.
- Two scorer faults were fixed in the bench copy before these numbers: tables written without outer pipes were not parsed, and the token counter priced them as prose.

### Against other document tools (2026-12-22)

105 Hangul documents and PDFs of a public test collection, picked by a hash of the name from the half never used for fixing the reader, and the 19 generated files. The answer for a Hangul document is Hancom's own PDF of it; for tables it is the hwpx's XML. Text is the share of the answer's text found, over documents with 50 or more characters, 0 when a tool cannot read the file. Tables is the share of neighbouring cell pairs kept. Docling 2.159.1, MarkItDown 0.1.10, kordoc 4.26.4, xberg 1.5.4, each with its own defaults, OCR off for xberg.

| Tool | hwpx text (31) | hwpx tables (26) | hwp text (32) | pdf text (17) | pdf tables (14) | Generated files read |
|---|---|---|---|---|---|---|
| **phro reader** | 0.990 | **0.901** | 0.985 | 0.984 | 0.673 | **19 of 19** |
| kordoc | **0.991** | 0.711 | **0.991** | 0.982 | **0.784** | 12 of 19 |
| xberg | 0.947 | 0.824 | cannot read | **0.990** | 0.108 | 17 of 19 |
| Docling | cannot read | | cannot read | 0.975 | 0.492 | 11 of 19 |
| MarkItDown | cannot read | | cannot read | 0.986 | 0.239 | 10 of 19 |

- **Range is where the reader is ahead.** It is the only one of the five that read every generated format, and its fidelity (0.85 to 1.00) was the highest on 15 of the 19 files and level with the best on the other 4.
- **Tables in a PDF are still behind kordoc**, after a round of fixes the same day: cells parted by a gap or by dashes with no rule between them, rows cut by the page, tables with only upright rules, one-row tables. kordoc kept more on 7 of the 14 documents, the reader on 2; one announcement keeps 0.05 against kordoc's 0.84. The fixes were drawn from 40 other documents, where the reader went from 0.60 to 0.71 (kordoc 0.72). On 40 more that no fix had looked at, it scored 0.75 and kordoc 0.76. Read again on 2026-12-23 after headings in frames and word breaks in cells were fixed, with time enough to finish: 0.71 and 0.74, the same as the code before those fixes. What is left is mostly one-row boxes, which the reader writes as text or a heading and the measure counts as tables.
- **Tables in hwpx**: the reader's mean is higher, but xberg kept more on 10 of the 26 documents and the reader on 6.
- **More text that the answer does not hold**: 0.05 to 0.09 of the reader's output against 0.01 to 0.04 for kordoc. Looked into on 2026-12-23: nearly all of it is what the reader adds on purpose (text it reads off pictures, `Merged:` lines, picture sizes, page heads, notes on what it left out) or writes in another form than the PDF (TeX, footnote marks). One fault was among it: the camera and file details Hancom puts in a picture's description passed the filter when blank lines parted them. Fixed; the share on hwpx went from 0.088 to 0.075.
- Docling reads doc, ppt and xls only with LibreOffice, which this run did not give it. Speed is not compared: the tools ran beside other work.
- Four scorer faults were fixed for every tool, and earlier versions of this table held their results: tables without outer pipes and cells without end tags were not parsed, a `<br>` inside a pipe table was read as the letters "br", and the marks the reader puts around footnotes and nested cells hid the text beside them. The spreadsheet and old hwp gaps written here before were these faults.

## graph and reader in the agent's hands: pilot (2026-12-22)

The rules are in [benchmark-design.md](benchmark-design.md#graph-and-reader-does-the-agent-do-better). Three tasks on a private project, a Python and JavaScript service with about 4,750 lines of Python and its contract documents: (A) carry out a Word change request across code, map display, documents and tests, 14 requirements; (B) after a commit changed seven settings, list every document that still states the old value, 32 checks; (C) answer 13 questions from 13 Hangul policy documents. Opus, `claude -p`, two runs an arm, each in a fresh copy with its own temp folder. graphify 0.9.126 (its graph built without a model) and gortex 0.64.12, each set up by its own install command, hooks included.

| Arm | Requirements met | A: cost, tokens | B: cost, tokens | C: cost, tokens | All three |
|---|---|---|---|---|---|
| no tool | 100% | $1.24, 1,521k | $0.79, 735k | $0.48, 524k | $2.51, 2,780k |
| graphify | 100% | $1.31, 1,643k | $0.95, 985k | $0.44, 460k | $2.71, 3,087k |
| gortex | 100% | $1.29, 1,635k | $0.83, 670k | $0.39, 338k | $2.51, 2,643k |
| phro, as first run | 100% | $1.32, 1,571k | $0.82, 756k | $0.30, 248k | $2.44, 2,575k |
| phro, refused Reads fixed | 100% | $1.02, 988k | $0.64, 534k | $0.33, 262k | $1.99, 1,784k |

- **It ranks nothing.** Every arm met every requirement, so these tasks are too easy to tell the arms apart, and two runs an arm only size the cost. The fixed phro ran after the others, not among them.
- **Reading documents is where a gap shows.** On C both versions of phro cost $0.29 to $0.36 a run, no tool $0.44 to $0.52, graphify $0.39 to $0.49, gortex $0.37 to $0.41. In all of phro's B and C runs the agent turned to `read.py` by itself, mostly its `grep`.
- **The graph was not used.** In twelve phro runs the agent never called `find` or `impact`; a few edit notes were all the graph gave. A gain here is the reader's.
- **What the pilot found.** Claude Code refuses to Read a docx before the Read hook runs, so the automatic path had been dead for the common office formats (fixed through `PostToolBatch`). An answer key that missed six true entries and a grader that missed one right solution were corrected, and every arm graded again.
- **Void runs.** A first round was thrown away: gortex's hooks sit in a settings file the runs did not load, and runs shared a temp folder. In all the pilot cost about $32 at API prices.

## Search with an agent's own words (2026-12-22)

Six long questions (267 to 351 characters, Korean) on a private project of about 5,700 files in Python, Kotlin, TypeScript and JavaScript, with its documents. Opus answered five of them once with no graph tool, meeting 48 of 58 facts for $8.59. The 82 searches those runs typed were then given to each tool, and the files that hold the answer were counted. No model ran in this part; token counts are estimates.

| Search | Code files (21) | Document files (18) | All (39) | Output tokens |
|---|---|---|---|---|
| grep, as the runs used it | | | **32** | 131,700 |
| graph.py find, its 8 places | **15** | **9** | 24 | **30,500** |
| **graph.py find, with the paths below them** | | | 30 | 50,900 |
| graphify query | 14 | 6 | 20 | 237,100 |
| gortex symbol search | 13 | 4 | 17 | 324,000 |
| gortex text search, as a regular expression | | | 12 | 970,700 |

- **graph.py finds more than graphify and gortex for a fraction of the tokens, and two files fewer than grep at 39% of its tokens.** On code its 8 places lead graphify by one file.
- **Most misses are rank, not absence.** By rank alone the evidence files are 22 in the first 8, 30 in the first 24 and 34 in the first 40. So `find` now ends with an `also:` line, the paths of up to 12 more files by folder. The line was made on these same searches, so its gain needs new questions to confirm it.
- **Long questions do not work as a query in any of the three**: sentence by sentence over all six questions, graph.py 4 of 48, gortex 4, graphify 2. Search with names and key words.
- Cutting Korean particles from the query was tried and changed nothing (22 files before and after), so it was not kept.
- The searches were written for grep, which may favour it. A file found is not an answer: the next section measures the answers.
- Results thrown away: a graph.py index that missed its language parsers, gortex before its index was ready, and gortex text search given several words as one string.

## Long questions in the agent's hands (2026-12-22)

Three long questions on the same private project, each with a key of 12 facts: one on code (2 runs an arm), one on documents that are partly out of date (2 runs), one that checks written rules against code (3 runs). Opus 5.5 through `claude -p`, each tool installed by its own command into its own copy. Three graders, one a question, saw the answers with tool names masked and in random order, and checked claims against the source.

| Arm (7 runs) | Code (24) | Documents (24) | Rules against code (36) | All (84) | Wrong claims | Cost a run | Input tokens a run |
|---|---|---|---|---|---|---|---|
| no tool | 19 | 22 | 36 | 77 | 4 | $1.76 | 2,127k |
| graphify | 18 | 23 | 35 | 76 | 7 | $1.60 | 1,780k |
| gortex | 19 | 10 | 36 | 65 | 10 | **$1.21** | **1,394k** |
| **phro graph and reader** | **20** | **24** | 36 | **80** | **1** | $1.80 | 2,231k |

- **phro has the most facts and the fewest wrong claims, but the lead is not proven.** It is 3 facts over no tool and 4 over graphify, on 7 runs an arm, and two runs of the same arm differ by up to 2 facts (10 with the short gortex run below). It saves nothing: its runs cost the most.
- **The graph has no shown effect.** The agent called `find` once or twice in each code and document run, never in the rules runs, and never called `impact`. The runs cannot tell what made the difference.
- **One gortex run explains most of its gap.** Its tool told the agent to stop searching and answer after two calls, and the answer met 0 of 12. That is how the tool behaves, so the run stays; without it gortex meets 65 of 72 (90%) at $1.36 a run.
- **The rules question ranks nothing**: 11 of 12 answers met every fact. Two facts of the code question were met by no arm.
- **Unequal setup.** gortex ran with `--permission-mode acceptEdits`, because in the default mode its own hook asks for confirmation of its own tools, which `claude -p` refuses; the file edit tools stayed blocked in every arm. Its runs were made after the other arms' first two rounds.
- **Void runs.** Six gortex runs in which that hook refused every call, and one with its daemon off, were thrown away and repeated. In all the comparison cost about $55 at API prices, the void runs included.

### The copies note on the code question

phro with the [copies note](skills/graph.md) ran the code question 3 more times ($5.91). All 11 answers to it were then graded again together, blind, so the marks differ a little from the table above.

| Arm | Runs | Facts | Wrong claims | Cost a run | Input tokens a run | Compare commands a run |
|---|---|---|---|---|---|---|
| no tool | 2 | 19 of 24 (79%) | 2 | $2.37 | 2,869k | 5.5 |
| graphify | 2 | 18 of 24 (75%) | 2 | $1.81 | 1,831k | 5.5 |
| gortex | 2 | 19 of 24 (79%) | 4 | **$1.42** | **1,401k** | 6 |
| phro before the note | 2 | 20 of 24 (83%) | 0 | $2.34 | 2,724k | 8 |
| phro with the note | 3 | 29 of 36 (81%) | 4 | $1.97 | 1,792k | 7.7 |

- **The note did not do what it was made for.** The `diff` and checksum commands it should replace stayed at about 8 a run. In two of the three runs the agent compared the copies before it opened one, so the note came late; in the third it came first, and the agent still ran 8 comparisons to see which lines differ.
- **The runs cost 16% less with 34% fewer input tokens, but nothing ties that to the note**: 2 and 3 runs, made at different times. The share of facts did not change, and wrong claims went from 0 to 4.
- The note before an edit was not tested: these questions change no file.

**The changed note (2026-12-23).** The note now also comes with a `diff`, a checksum or a `find` that names copies, and it shows the lines that differ. Replayed on the 12 saved runs of this question, it comes before the first comparison in 7 (4 with the form measured above), with it in 3 and after it in 2; the lines it shows match `diff` for all 16 pairs of files. Three more runs with it cost $5.78, on the same model version. All answers were graded again together, blind, by a stricter reading than above, so only compare marks within this table.

| Arm | Runs | Facts | Wrong claims | Cost a run | Input tokens a run | Compare commands a run |
|---|---|---|---|---|---|---|
| no tool | 2 | 17 of 24 (71%) | 2 | $2.37 | 2,869k | 5.5 |
| graphify | 2 | 18 of 24 (75%) | 6 | $1.81 | 1,831k | 5.5 |
| gortex | 2 | 19 of 24 (79%) | 6 | **$1.42** | **1,401k** | 6 |
| phro before the note | 2 | 19 of 24 (79%) | 1 | $2.34 | 2,724k | 8 |
| phro, first note | 3 | 29 of 36 (81%) | 4 | $1.97 | 1,792k | 7.7 |
| phro, changed note | 2 (3 for the last column) | 18 of 24 (75%) | 6 | $2.07 | 2,441k | **1.7** |

- **The note now does its job.** The three runs made 2, 1 and 2 comparisons; the other 11 runs made 3 to 10. Every one left covers a pair whose difference is too large for the note to print, and none was spent on line ends.
- **It saves no money and does not raise the marks.** Cost and tokens lie within the spread of the other phro runs.
- **Wrong claims did not fall: 6 in two runs.** Both runs wrongly said that the Kotlin port keeps old frames when the clock restarts, and neither had opened the Kotlin file. Of the 13 graded runs, 5 of the 6 that did not open it made this mistake, and 1 of the 7 that did. The note leaves that file out, because it names a file in another language only when 3 names match, and this one shares none with its Python original. Since then a file is also named when other files of the same two folders are a known port: replayed, the note names the Kotlin file in all 15 saved runs of this question, and of the 154 pairs in the project with one name in two languages it takes 16, with none of the `data`, `config` or `utils` files that only share a name. No model has run with that change.
- The third run gave no answer: a simulation script the agent wrote ran past the 30-minute limit. Its comparisons were over by then and are counted; its answer and cost are not.

## Remeasure at 3 runs (2026-12-18)

Every scoreboard row above for grill, lean, reconstruction, creator and upgrade-uiux comes from this remeasure: 3 runs per arm, the current skills, and only graders any arm can pass (see [benchmark-design.md](benchmark-design.md)). The per-skill sections below keep the first runs for their detail.

- Skill changes measured here: grill names each deferred branch with its risk and lean; reconstruction checks that every path its documents name exists; creator describes a skill by the shapes users ask in; upgrade-uiux reserves an image's box even when the file is not there to measure (static image-size 0 of 3 before, 3 of 3 after).
- Grader faults fixed for every arm alike: two grill gap graders that demanded a deferred question be asked now; the lean brevity cap; reconstruction's test-path count that took in-memory paths; four upgrade-uiux patterns that failed a fix whose comment named the old value; the eval sandbox, which kept every arm from reading its own skill files until reads of the arm folder were allowed.
- One open grader limit: upgrade-uiux's `overall` judge sees only the result file, not the original, so "clearly better" splits its votes; shown both files, the same judge passed phro's failed run 3 of 3.


## Limits

- Windows eval sandbox: no shell and no browser. The hard cases ran outside it with `claude -p` or a browser subagent, so their arms share the user's global CLAUDE.md, which the eval would have left out; it is the same for every arm.
- Rules drawn from a case are not tested on it: the merge rule and the `alone` gate (reconstruction) and the Consistency pass (upgrade-uiux) wait for cases they were not drawn from.
- Small suites: 1 to 5 cases a skill, 2 or 3 runs a case. Near the ceiling a single grader decides the order; the hard cases have 2 or 3 runs an arm, and their run-to-run spread is as large as some gaps between arms.
- The judge is a model (Sonnet, 3 votes). Graders were read against the evidence after each run, and three that rejected correct answers were fixed or dropped, as noted above.
- gortex was not run on the held-out graph queries; the pilot and the search replay hold its newer numbers.
- Each outside skill ran as written, in one arm with no other plugin, which is how it ships but not how every user combines them.

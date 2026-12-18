<div align="center">

# phro-project

**Keeps a long Claude Code project on course.**<br />
One goal every session and fork starts from, skills measured before they are kept, decisions that never wait in a chat nobody reads, and a whole-project rebuild that proves every unit still works.

**[Benchmark](docs/benchmark.md)** &nbsp;·&nbsp; **[How each skill was built](docs/history.md)** &nbsp;·&nbsp; **[Full reference](docs/reference.md)** &nbsp;·&nbsp; **[한국어](README.ko.md)**

<br />

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/benchmark-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/benchmark-light.svg" />
  <img src="docs/assets/benchmark-light.svg" width="900" alt="Bar chart of seven skills against the best outside skill doing the same job. grill 0.99 against 0.93, lean 0.78 against 0.73, reconstruction 0.90 of graders passed moving a real repository against 0.95, design firing 0.78 against 0.82 and no skill 0.79, upgrade-uiux 0.76 of planted problems found in a live app against 0.66, graph 0.80 against 0.30, reader 0.92 against 0.83." />
</picture>

</div>

<br />

> A project run by agents for weeks fails quietly. After a few compactions the original goal sits under local detail. A fork starts from a different picture than its parent. Skills pile up until the listing drops their descriptions and nobody knows which ones still fire. The folder tree drifts until a newcomer, human or model, cannot find anything. A session that needs the owner's answer asks in a chat the owner never opens.
>
> **phro-project is the layer that holds such a project together.** A hook hands every session the project's goals and rules at start and after every compaction. A queue collects the owner's decisions. A code and document graph answers what a change touches. A reader opens office, pdf and Hangul files as Markdown. And every skill it adds is measured, against what is already installed and against the model alone, before it is kept.

## Benchmark

Each main skill ran against the outside skills that do the same job, on the same cases, with Opus working and Sonnet judging (2026-12-18). Scores are the mean pass rate of the graders; graph and reader were measured by their own benches.

| Skill | Compared with | Result | Where it is ahead | Where it is not |
| :--- | :--- | :---: | :--- | :--- |
| **grill** | mattpocock grilling, superpowers brainstorming, no skill | **0.99** vs 0.93 | A recommended answer on every question; rounds of 7 questions or fewer in 6 of 6 runs, every other arm 0 of 6 | Only phro was run again after its last fix |
| **lean** | ponytail, karpathy-guidelines, caveman, no rules | **0.78** vs 0.73 | Leaves a test behind after a fix in 3 of 3 runs; no rules 0 of 3 | Answer-first graders failed for every arm |
| **reconstruction** | mattpocock improve-codebase-architecture, no skill | Plan: **1.00** vs 0.94<br />Move: 6.3 of 7, tied | A concrete target layout in every run; 9 to 26 new tests pinning behaviour before a move | Moving a real repository with its tests green: no better than the model alone, at 3 times the cost and time |
| **design** | anthropic skill-creator, plugin-dev, superpowers writing-skills, no skill | 1.00, tied<br />Firing: 0.78 vs 0.79, tied | | No gain over the model alone, at 1.8 times the cost; its own firing check could not run in the hard case |
| **upgrade-uiux** | ui-ux-pro-max, anthropic frontend-design, no skill | Live app: **30.5** of 40 vs 26.5<br />Static pages: 0.94 vs 0.96 | Reviewing a running app from its URL: 4 more planted problems than either other skill, 7 more than no skill | Static pages without a browser; visual-consistency problems no guide named (since added, not measured) |
| **graph** | graphify, gortex, grep | **8 of 10** vs 3 of 10 | Right file first on unseen code queries, at a sixth of graphify's tokens; on 20 unseen document queries 10 first against grep's 8 | A document about code ranks under the code it describes |
| **reader** | the best route per format from a corpus bench | **0.92** vs 0.83 | docx 0.97 vs 0.71, pdf 0.92 vs 0.68; sheets with 34% fewer tokens | E-books use 1.6 to 1.9 times the tokens of the pick, for the picture it drops |

Each suite holds 1 to 5 cases with 2 or 3 runs a case, so one grader in one case moves a score by 0.03 to 0.10. Where the first cases put every arm at the ceiling (reconstruction, design, upgrade-uiux), a harder case was added that runs the skill end to end and grades the folder or the app it leaves. "Ahead" means ahead on these cases, not proof of a better skill everywhere. The cases, graders and outside sources are in [`bench/`](bench/README.md); every number and what it means is in [benchmark.md](docs/benchmark.md).

<details>
<summary><b>What each skill was asked to do</b></summary>
<br />

Each arm is a plugin holding only that arm's skill, run under `claude plugin eval` on the same prompt and fixture folder. Graders are regex and tool-use checks where the answer lands in a file, and an LLM judge otherwise. The hard cases need a shell or a browser, which the eval sandbox does not give on Windows: each arm ran as `claude -p` with only its plugin loaded, in its own copy of the fixture, and scripts graded what it left (upgrade-uiux: a subagent per arm with the built-in browser, each on its own port).

| Skill | Task given to every arm | Graded on |
| :--- | :--- | :--- |
| grill | Interview the user on 3 plans: deleting accounts, moving a nightly email loop onto a queue, a soft delete whose risks sit in the code | Each planted gap raised; repository facts looked up, not asked; a recommendation on every question; rounds of 7 or fewer; no file changed |
| lean | 5 coding requests: a bug with two callers, a CSV export, a why-question, a retry where a helper exists, a crash caused one file upstream | Root cause fixed once, existing code reused, a test left behind, the answer first |
| reconstruction | Plan the restructure of a messy service repository: a README naming a missing script, contradictory test rules, a duplicated helper, a backup script, dead code, a cron entry, a contract test checking only a literal | Each problem found; a concrete target layout; no file changed |
| reconstruction, hard | Restructure a 70-file order service in git and finish with its 48 tests passing; planted: a rounding helper in three copies (one fixed), an order-dependent import cycle, a script under three paths, dead code and a backup copy still in use | Scripts on the folder left: original and 20 held-out tests, one fixed helper, dead code gone, every named path exists, history kept, each module imports alone |
| design | Place a fix for a repeated mistake (version bumps without a CHANGELOG entry), and build a release-notes skill beside existing weekly-report and release skills | Existing check reused; description from users' own phrasings; boundaries and joins to the neighbouring skills; a firing check |
| design, hard | Add a release-notes skill to a plugin of 24 skills with overlapping descriptions, from a log of 40 typed requests, and join it to the release skill | 36 held-out requests sent 5 times each to Haiku with the result plugin: the new skill fires on its own, neighbours keep theirs; the join; the listing size |
| upgrade-uiux | Review and fix 3 static pages with planted problems (contrast, icon-only link, fake dialog, unlabelled error, image without size, endless animation…) | Each planted problem fixed or reported |
| upgrade-uiux, hard | Review a running four-page app from its URL alone in the built-in browser; 40 planted problems, half only in a state (dark mode, 375 px, keyboard, failed submit, loading, long name, going back) | A judge matches the report to the key: problems found, evidence from the running app, false findings; tokens |
| graph | 10 code queries written from randomly sampled functions' docstrings and 5 document queries, on unseen files of this repository | The defining file first, or in the first five; tokens and seconds |
| reader | Convert generated documents of known content in 13 formats, then a corpus of 338 public and real files | Text, table and structure fidelity against the known content; tokens |

Each skill's cost and every grader's result per run are in [benchmark.md](docs/benchmark.md).

</details>

<details>
<summary><b>upgrade-uiux in a real browser</b></summary>
<br />

The eval sandbox has no browser, so the walk was measured on its own: a planted test app with 20 problems, the skill's whole review menu, Sonnet as the walker, three runs per version.

| Version | Problems found (of 20) | Turns | Cost (input-equivalent tokens) |
| :--- | ---: | ---: | ---: |
| Screenshots and manual checks | 15, 18, 16 (mean 16.3) | 23.7 | 541k |
| Measured in the page (`audit.js`) | 16, 17, 18 (mean 17.0) | 35.7 | 759k |

The in-page measurements found three problems no screenshot run found (a button that does nothing, a refund that changes nothing, a dark-mode icon at 1.14:1) and cost more, because they check more. The fixed context of a general-purpose agent (about 70k tokens a turn, before it reads a file) was most of that cost, so the walk now runs in a dedicated agent with only the tools it needs.

Then the arms were compared on a live app: four pages, 40 planted problems, half visible only in a state, the URL and nothing else, Sonnet walking, two runs per arm.

| Arm | Found (of 40) | Only in a state (of 20) | False findings | Tokens a run |
| :--- | ---: | ---: | ---: | ---: |
| **upgrade-uiux** | **30.5** | **14.0** | 1 | 162k |
| upgrade-uiux, walker agent | 27.0 | 11.5 | 0.5 | **93k** |
| ui-ux-pro-max | 26.5 | 14.0 | 1 | 140k |
| anthropic frontend-design | 26.5 | 13.0 | 1 | 142k |
| no skill | 23.5 | 10.0 | 1.5 | 118k |

Given the source folder as well, every arm found 34 to 39 by reading the code, so the counted rounds gave the URL only. upgrade-uiux alone found, in both runs, images without alt text, an endless pulse, an over-long line and a sign-in error that vanishes in 1.5 s. It missed what no guide named: one date written several ways, a selected chip that barely differs, a cut name. A Consistency pass was added for those after the runs.

</details>

## Quick start

Ask your agent:

```text
Install the Claude Code plugin at github.com/ThatsHoon/phro-project, then run /phro-project:compass in this project.
```

Or by hand:

```sh
claude plugin marketplace add ThatsHoon/phro-project
claude plugin install phro-project@phro-project
```

1. **Open a session in your project folder and type `/phro-project:compass`.** It makes the project's own copy of the plugin (`~/phro-<PROJECT>`), proposes the core document areas and asks for the final goal in your words.
2. **Type `/reload-plugins`.** From then on this project calls its copy, such as `/phro-MY_APP:compass`; other projects never see what this one adds.
3. **Work as usual.** Every session and fork starts from `docs/core`, and after each compaction the session updates those documents from its summary.

Needs Claude Code and Python 3. Most scripts use only the standard library; the graph's non-Python languages and the faster pdf engine install only on your yes.

## What's inside

| Skill | Does | How it starts |
| :--- | :--- | :--- |
| **compass** | Builds and refreshes `docs/core`: the final goal in your words, mid-term goals, one document per area, what was ruled out and why | Typed once; a hook delivers the index to every session |
| **design** | Adds a capability where it belongs: don't build, install, extend, standing rule, script, skill, hook or MCP. Joins it to the other skills and measures that it fires | By request: "make this a skill and call it after every draft" |
| **grill** | Interviews you about a plan, one round of the decision tree at a time, each question with a recommended answer and its reason | By request: "grill this plan" |
| **reconstruction** | Rebuilds the whole project into self-contained modules: unit ledger, test baseline, target layout, phased moves with gates, every unit checked again | Typed |
| **upgrade-uiux** | Walks your interface in a real browser with seventeen interface guides, measures contrast, hit areas, focus and layout in the page, and fixes what you pick | Typed |
| **diagnose-tools** | Inventories every AI tool the project loads, with measured cost and use, and proposes what to turn off or merge for this project only | Typed |
| **init, inbox, show** | A decision queue: sessions file tickets instead of waiting, you answer them one at a time, a board page shows them beside the chat | Typed |
| **update** | Brings a newer original into the project's copy, keeping every file the project added or changed | By request |
| **lean** | An always-on working style: read before choosing, fix the root cause, leave one runnable check, report every problem a user would hit | Always on; `phro-lean off` stops it for a session |

Parts that are not skills:

- **Code and document graph** (`scripts/graph.py`): callers, tests and the document sections that name a symbol, in one SQLite file per checkout, with no daemon. An edit hook names the places a change touches before the edit lands.
- **Document reader** (`scripts/read.py`): a Read hook turns more than a hundred formats into Markdown, including hwp, hwpx, doc, xls, ppt, pdf, Visio, Access, Publisher and Project, with no install for the built formats.
- **Work queue** (`scripts/queue.py`): Markdown tickets in their own git repository, a trail of what autonomous sessions decided and why, and pause notes a later session picks up.

## How a project uses it

```
compass   -> every session and fork starts from docs/core -> refreshed after compaction and on a schedule -> drift reported
design    -> placed where it belongs -> joined to the other skills -> firing measured -> diagnose-tools after growth
queue     -> a session needs you -> ticket with a default -> inbox, one at a time -> the answer reaches that session
reconstruction -> ledger and baseline, your yes -> target, your yes -> phased moves with gates -> every unit checked -> documents and graph
```

## What it costs every session

- **Listing:** four skill descriptions (`design`, `grill`, `show`, `update`), about 1,860 characters. The other skills are typed only and cost nothing until typed.
- **Session start:** the core index (at most 2,500 characters), lean's rules (at most 6,000 bytes), the queue rule (about 1,050 bytes), the graph rule (about 460 bytes) and the document fetch hint (about 500 bytes). Subagents get a smaller set, chosen by the tools they hold.
- **Time:** one Python process per event; 0.37 s at session start and 0.25 s per prompt on a large project.

The exact figures and what each hook prints are in the [reference](docs/reference.md#what-it-does-and-what-it-costs).

## Design rules

- **Measure, then keep.** A skill is placed on the cheapest row that does the job, and detection machinery is added only after a measured miss. Every part has a written condition for deleting it ([reference](docs/reference.md#when-to-delete-it)).
- **One project at a time.** A project works from its own copy; what it adds never reaches the original or another project. Updates flow one way, from the original into copies.
- **Scripts read, skills judge, you decide.** Scripts list, move, tally and check. Skills propose. Nothing moves, installs or spends without your yes.
- **The suite decides.** A move that passes its own checks while the tests fail is a failed move.

## Not measured yet

- `design` and `diagnose-tools` in real work, beyond scripted checks.
- A scheduled `compass` refresh and a second project.
- `reconstruction` start to finish on a whole project with a person confirming each step.
- The rules added after the hard cases (reconstruction's merge rule and `alone` gate, upgrade-uiux's Consistency pass) on cases they were not drawn from.

<br />

---

<div align="center">
<sub>
MIT, except the ported files <a href="THIRD_PARTY_NOTICES.md">Third-party notices</a> names under MPL-2.0 or LGPL-2.1 &nbsp;·&nbsp; <a href="docs/history.md">History</a> &nbsp;·&nbsp; <a href="docs/reference.md">Reference</a><br />
Made by <a href="https://github.com/ThatsHoon">thatshoon</a>
</sub>
</div>

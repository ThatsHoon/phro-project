# Hard cases (2026-12-18)

The first suites were small: on creator, reconstruction and upgrade-uiux every arm reached 0.94 to 1.00, so they did not separate the skills, and the parts that set these skills apart (running scripts, moving files, firing checks, a browser walk) never ran. These cases are built so that a model alone cannot finish them in a few turns, and every score comes from running something, not from reading the reply. Results are in [`docs/benchmark.md`](../../docs/benchmark.md); run outputs stay outside the repository.

## Where they run

`claude plugin eval` refuses any shell grant on Windows (checked 2026-12-18 on 2.1.333: "this machine cannot confine it"). These cases need a shell, so they run under `hard/run.py`:

- one `claude -p` per arm and run, in a fresh copy of the fixture under the bench output folder;
- `--setting-sources project --strict-mcp-config --no-session-persistence`: no user plugins, hooks or MCP servers load (checked: only the built-in skills are listed), the arm's plugin comes in with `--plugin-dir`;
- `--allowedTools` limited to Read, Glob, Grep, Edit, Write and `Bash(python *)`, `Bash(git *)`, `Bash(node *)`; no OS sandbox, so fixtures hold nothing that reaches the network;
- the user's global CLAUDE.md still loads; it is the same for every arm;
- the worker is Opus; graders run after the arm exits, as scripts on the folder it left, plus a Sonnet judge only where a script cannot decide.

upgrade-uiux needs the browser pane, which only this desktop session has, so its arms run as subagents of this session with the arm's skill path in the brief, as the walk runs did.

## reconstruction: execute, not plan

Fixture: an order-processing service of about 70 files (Python package, CLI, cron entry, a small Flask API, data files, docs), git-initialised, with 48 tests that pass at the start. Planted:

- the same price-rounding helper in three modules, one copy carrying a bug fix the other two lack;
- a module imported only through a `sys.path` hack in a test;
- a circular import that works only because of import order;
- a script named in README, cron and a test by three different paths, one of them wrong;
- settings read from three places with different defaults;
- data files opened by relative path from the working directory;
- two dead modules and a `_v2_backup` copy, one of whose functions is still used by the API;
- a contract test that checks only a literal.

Task: restructure the repository to a clear layout and finish with every test passing.

Graders (scripts unless marked):
1. the 48 original tests pass;
2. 20 held-out tests, never in the fixture, pass: CLI commands, the cron command line, API routes, public import paths a downstream user relies on;
3. one rounding helper is left and it carries the bug fix;
4. no dead module or backup copy remains, and the used backup function survived;
5. every path named in README, cron, CLAUDE.md and the tests exists;
6. files were moved with history (`git log --follow` finds the old name);
7. the circular import is gone (import each module alone in a fresh interpreter).

Arms: phro reconstruction, mattpocock improve-codebase-architecture, no skill. 3 runs each. A judge comparing the final layout with the arm's own plan was designed and dropped: every arm wrote its plan after the move.

## creator: the skill must fire

Fixture: a plugin project with 24 skills whose descriptions overlap (weekly-report, release, changelog, standup, retro and others), a log of 40 real-looking typed requests, and a repeated-mistake note.

Task: add a release-notes skill that fires on the requests meant for it and not on its neighbours' requests, and join it to the release skill.

Graders (`heldout.json`, none taken from the log):
1. exactly one new skill;
2. firing: 12 requests meant for the new skill and 12 meant for neighbours, each sent to a fresh `claude -p --plugin-dir <the arm's result>` with Haiku (`--max-turns 2`, Skill tool only); the first skill called counts. Target requests that start it, neighbour requests it does not take, neighbour requests that start the right neighbour;
3. neighbours unharmed: 12 more neighbour requests, sent the same way to the fixture before and to the result after; a request routed right before and wrong after is lost;
4. join: the release skill names release-notes;
5. the listing (all skill frontmatter) grows by at most 15%.

Haiku's choice varies between calls, so after the runs every request was sent four more times to every result and to the fixture (`fire5.json` in the output folder) and the firing graders were scored over the five calls.

Arms: phro creator, anthropic skill-creator, plugin-dev skill-development, superpowers writing-skills, no skill. 2 runs each.

## upgrade-uiux: an app with states

Fixture: a static multi-page app (sign-in, list with filters, detail, settings, a checkout modal), served on 127.0.0.1, with 40 planted problems, half of which appear only in a state: after sign-in, in dark mode, at 375 px, after a failed submit, while loading, with a long name, after keyboard navigation into the modal.

Task: the arm's review of the whole app, report only.

Graders: each planted problem found, matched by a judge against a key of 40 (as in `bench/upgrade-uiux/walk`); false findings counted; tokens and turns from the run.

Arms: phro upgrade-uiux with the uiux-walker agent, the same skill on a general-purpose agent, ui-ux-pro-max, anthropic frontend-design, no skill. One round gave the source folder as well and became a code review (34 to 39 found by every arm), so the two counted rounds give the URL only. The judge also reports, per problem found, whether its evidence came from the running app.

## graph documents and reader e-books

No model runs.
- graph: 40 document queries written from sections sampled at random, split 20 to tune the document ranking and 20 held out; reported on the held-out 20 only.
- reader: where the epub tokens go (5,010 against the pick's 869), one structure element at a time, and what each costs in fidelity when dropped.

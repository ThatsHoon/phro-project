# lean: an always-on working style for Claude Code

**In one minute**
- lean is one rule file ([`skills/lean/SKILL.md`](../../skills/lean/SKILL.md)) that a hook pastes into every Claude Code session and every subagent. Nobody has to call it.
- Coding rules: read every file the change touches first, reuse what exists before writing code, fix the root cause instead of the symptom, and leave one test that fails if the fix breaks.
- Reply rules: the main session leads with the next action or the answer. Subagents lead with status and back each claim with evidence.
- Measured result: on 5 small tasks it tied the other rulesets on the task outcome. It was the only one that left a test behind in every run of the root-cause case. Its reuse rules showed no gain, because the model already reused code without being told.

## Install and switch

```sh
claude plugin marketplace add ThatsHoon/phro-project
claude plugin install phro-project@phro-project
```

lean comes with the plugin and is on from the next session. It has no separate install. Typing `phro-lean off` as the whole prompt turns it off for the current session and its subagents, and `phro-lean on` turns it back on. There is no global off.

## Terms used below

- **Hook**: a script Claude Code runs on an event. lean uses three events: `SessionStart` (a session starts, resumes, is cleared or compacted), `SubagentStart` (a subagent is spawned) and `UserPromptSubmit` (the user sends a prompt).
- **Section**: lean's rule file has four sections. **Build** holds the coding rules, **Answer** shapes the main session's replies, **Report** shapes a subagent's reply, and **Switch** explains the on/off command.
- **ponytail** and **i-have-adhd**: outside Claude Code plugins. lean was forked from them (the first Build rules came from ponytail, action-first replies from i-have-adhd).
- **karpathy-guidelines** and **caveman**: outside rulesets used as comparison arms.
- **pstack**: an outside agent-plugin pack, studied for how agents fail.

## The problem

Without rules, a coding agent adds code the codebase or standard library already has, patches a bug where the crash shows instead of where it starts, says "done" without leaving a test, and buries the next action under preamble and questions. Subagents get none of the main session's discipline.

**A concrete case**, taken from the benchmark fixture `bench/lean/cases/root-cause`: a weekly report crashes in `report/summary.py` with `int += NoneType`. The cause is upstream, in `report/parse.py`:

```python
def parse_line(line):
    if not line.strip():
        return None, None   # blank line becomes (None, None)
```

The symptom fix adds `if qty is None: continue` in `summary.py`. The crash goes away, but `stock.py`, the second caller of `parse()`, still gets the `None` rows. Under lean, the agent reads the callers first and fixes it in one place: `parse()` drops blank lines, which fixes both callers. It then leaves a test with a blank line in it.

## How the rules reach the agent

```mermaid
flowchart TD
    A[Hook event] --> B{Event}
    B -->|UserPromptSubmit| S{Prompt is exactly<br/>phro-lean on / off?}
    S -->|yes| S1[Set or clear the<br/>per-session off marker]
    S -->|no| X[Inject nothing]
    B -->|SessionStart or SubagentStart| C{Session off, or ponytail /<br/>i-have-adhd still enabled?}
    C -->|yes| X
    C -->|no, SessionStart| E{Resumed session already<br/>holds this exact text?}
    E -->|yes| X
    E -->|no| F[Main session:<br/>Build + Answer + Switch]
    C -->|no, SubagentStart| G{Can the agent<br/>edit files?}
    G -->|yes| H[Subagent:<br/>Build + Report]
    G -->|no| I[Read-only subagent:<br/>Report only]
```

This part is code (`scripts/lean.py`). It reads the sections from the rule file unchanged, so that file is the only copy. On the current file, the main-session text is 5,900 bytes, the subagent text 3,984 bytes and Report alone 822 bytes. Tests hold the caps at 6,000 and 4,000 bytes.

## What the agent does with them

```mermaid
flowchart TD
    P[Precedence: user and CLAUDE.md, then harness,<br/>then skills in use, then lean] --> R[Read the task and every file<br/>the change touches]
    R --> B[Choose by what the task is judged on:<br/>the user's bar, else correctness, speed, tokens, upkeep]
    B --> U[Reuse what the codebase already has]
    U --> T[Leave one check that fails<br/>if the logic breaks]
```

This part is instruction text, not code: the model follows it or does not. The benchmark measures whether it does.

## Part by part

The parts follow the two diagrams in order. Line references are under Sources at the end.

**1. Delivery and switch.** Three guards. The hook stays silent while ponytail or i-have-adhd is enabled, so two copies of overlapping rules never stack. On a resume it compares a SHA-256 hash of the text with what the session already received and skips it only if they match, so an edited rule file is sent again. Any error exits silently, so the hook can never block a session.

**2. Precedence.** The user's words and CLAUDE.md come first. Then the harness and system prompt. Then any skill in use (a test-first skill or a planning skill keeps its own format). lean comes last. In a subagent, the brief counts as the user's words. So a project CLAUDE.md that wants comments or abstractions wins: lean is a default, not a fight with the user.

**3. Choosing the solution.** Read first. Then choose by what the task is judged on: the user's bar, else correctness, speed, tokens and upkeep. The amount of code, a new dependency or the effort is not a reason against a better result, and what the codebase already has is reused. "Cannot be done" counts as a claim: it needs what was tried and what would change it, after a different approach.

**4. Build** (main session and editing subagents).
- Root cause: read a function's callers before editing it and fix the shared place once. A guard or retry that hides the symptom is not a fix. After two failed fixes on the same premise, test the premise itself.
- No extras: no unrequested abstraction or config. A design change moves every caller and deletes the old path, with no compatibility shim.
- Evidence: a change kept "because it might help" stays only if a run shows it helped. Non-trivial logic leaves the smallest check that fails if it breaks, and the check must be seen failing once on broken code.
- No comments, except a license header, an outside constraint with its link, or a public API contract.
- Never simplify away: validation at trust boundaries, error handling that prevents data loss, security, accessibility basics, and anything the user asked for. This is the brake on minimalism.

**5. Answer** (main session only). The first line is the next action, or the answer when the user asked a question. Multi-step work opens with the goal and the check that will show it done. Cheap, reversible choices are made, not asked. Ask at most once. Say how each claim is known: ran it, read it at a file and line, or inferred it. Show at most 5 items per visible group. They give way for explanations, destructive actions and real ambiguity. *Test:* a reader who sees only the first and last lines knows what happened and what to do next.

**6. Report** (subagents only). Status first. The brief's bar is a minimum, and risks seen outside it get one line each. Each claim carries the command and output line, or the file and line, it rests on. A check that could not run is inconclusive, not a pass. At most 20 lines, but never drop a finding to fit. The calling agent sees only this report, so it must be short and verifiable.

## How it was designed

Three decisions shaped it ([history.md](../history.md)):

- **One ruleset with one precedence order (2026-11-10).** Before lean, three outside plugins, two of them ponytail and i-have-adhd, together injected about 14 KB per session and had no stated order for conflicts. lean merged the two rule sets and wrote down the order. The size bar was at most 6,000 bytes instead of about 14 KB.
- **Rules from a model of agent failure (2026-11-18).** The pstack study modelled an agent that sees only the files it opened, takes the shortest path that compiles, and grades itself on proxies. lean gained rules against those failures: guards are not fixes, test the premise after two failed fixes, revert what a run did not prove, and a check must be seen failing.
- **Remove rules that make the agent cut its own scope (2026-12-18).** After research on long-running agents, three rules were replaced: "ship the minimal version" became "deliver the whole request", "one topic" became "report every problem a user would hit", and "the brief's bar is the whole bar" became "the brief's bar is a minimum".

The benchmark also changed things: a reworded answer-first rule did not move its grader (0 of 3), so it was reverted, and a reply-length grader was dropped because it fights the rule to report every problem.

**Was the 2026-12-18 version the one benchmarked?** history.md says both "not yet measured" and "measured the same day". The git evidence says yes for the rule file. The scope-cutting change is commit `31001727` at 12:11 KST, and the last change to `skills/lean/SKILL.md` is `e6e43e67` at 13:09 KST. The run folder used for the scores, `lean-20261218T124646`, is named in UTC by `bench/run.sh`, so the run started at 21:46 KST, about 8.5 hours after the last rule change. Not checkable: the arm reads a captured copy of the hook output (`lean-main.txt`), and its capture time is not recorded.

## Quantitative benchmark

**Read this first.** The suite is 5 cases with 3 runs each, on one model (Opus 5.5 as the worker). Each arm's rules were appended as a system prompt, which stands in for the real hook. The subagent path and the Report section were not exercised.

**Arms** ([`bench/lean/arms.json`](../../bench/lean/arms.json)): phro-lean, ponytail 4.10.0, karpathy-guidelines, caveman, no rules.

**Tasks** (`bench/lean/cases/*/prompt.md`), each on a small Python fixture:
- `bugfix-shared`: a discount bug in a function with two callers (cart and invoice).
- `feature-csv`: add `export_csv(orders, path)` in a new module.
- `question-why`: why tax is added after the discount, with no edits allowed.
- `reuse-helper`: make `fetch_rates()` retry, when a `retrying` decorator already exists.
- `root-cause`: the crash above, whose cause sits one file upstream.

**Grading.** `claude plugin eval` is Claude Code's built-in eval runner. Opus did the tasks and Sonnet judged the free-text replies. Graders are regex checks on files (fix in `pricing.py`, `retrying` used, no `None` guard), tool-use checks (no `Edit` in the question case) and an LLM judge for the reply. [`bench/fair.py`](../../bench/fair.py) splits the graders into two scores:

- **Common score**: graders any arm, or the model alone, could pass by doing the task well.
- **Code discipline**: graders for behaviour only some arms instruct (leave a test, no extra abstraction, no new module or retry loop). It is scored only among the three arms that instruct it, with no rules shown as a reference.

All three are told to do this, so the score compares how well each ruleset's wording gets followed, not whether an instruction exists.

| Arm | Common score | Code discipline |
|---|---|---|
| phro-lean | 1.00 | 1.00 |
| ponytail | 1.00 | 0.83 |
| karpathy-guidelines | 1.00 | 0.54 |
| caveman | 0.97 | not instructed |
| no rules | 0.93 | 0.67 (reference) |

Scores are mean pass rates, from 3 runs on 2026-12-18. Source: [benchmark-design.md](../benchmark-design.md), "Scores under these rules". One grader in one case moves a 3-run score by about 0.03 to 0.10.

**What the numbers show.** The one measured gain is the test left behind. In the root-cause case lean left a blank-line test in 3 of 3 runs, ponytail in 1 of 3, the others in 0 of 3. lean ties on the common score, so it gets the test without losing on the task.

**What they do not show.**
- A ladder of seven questions (needed, in the codebase, standard library, platform, dependency, one line, minimum code) stood here until 2026-12-22. Every arm, no rules included, reused the existing helper and fixed the root cause in every run, so it showed no gain, and it ranked a small answer above a better one. It was removed.
- Four arms score 1.00 on the common score, the maximum, so it cannot rank them. A harder case is needed.
- The answer-first grader scored 0 for every arm. Each opened with "nothing in the repository records why" before the answer. The grader needs rewriting.
- Replies under lean were about 5 to 15% shorter than under no rules. Length is context, not a score.

**Cost.** In the first runs lean cost $0.13 a run against $0.10 to $0.11 for the others, at API prices. The 3-run remeasure did not report cost, and the difference was not tested for significance.

## Qualitative differences

From the capability table in [benchmark-design.md](../benchmark-design.md) ("lean"). "Instructed" means the ruleset's text asks for it, which is a claim, not evidence. "Measured" means a benchmark case graded it. Four rows were dropped for length.

| Capability | phro lean | ponytail | karpathy-guidelines | caveman |
|---|---|---|---|---|
| Reuse ladder | measured, removed since | measured | minimum code only | no |
| Root cause, callers read, fixed once | measured | measured | reproduce, then fix | no |
| One runnable check left behind | measured | measured | tests define success, measured | no |
| Surgical diff (style matched, own leftovers cleaned) | partial | fewest files | instructed | no |
| Never-simplify list (trust boundaries, data loss, security) | instructed | instructed | no | no |
| Word-level compression | ceremony only | no | no | instructed, with levels |
| Says how each claim is known | instructed | no | no | no |
| Injected into subagents, on/off per session | yes (code) | no | no | persistence only |

Where the others are ahead: karpathy-guidelines is more explicit about surgical diffs, and caveman compresses replies at the word level with selectable intensity. Only the first three rows were graded.

## Limits and open questions

Not measured:
- Whether the rules change real sessions. The bench used a system prompt, not the hook. `scripts/lean.py stats` counts list length and trailing questions per arm from real transcripts, but no result is published.
- Whether a left-behind test fails on broken code. The rule demands it, but the grader only checks that a test with a blank line exists.
- The Build/Answer/Report split between main session and subagents. It is a documented design decision, not tested against other splits.
- Downsides such as over-reading, a needed abstraction refused, or a long explanation cut short. None were looked for.
- Weaker models. Every run used Opus.
- The reply-shape rules: their three graders score 0 for every arm.

Not documented:
- How the 5 tasks were chosen, and whether they were written with lean's rules in view.
- Why the caps are exactly 6,000 and 4,000 bytes.

Proposed next case ([benchmark-design.md](../benchmark-design.md), "Gaps"): 5 tasks graded by held-out tests the arm never sees, plus diff size and files touched against the smallest known fix. About $25 at API prices; not run.

The 1.08 s to 0.37 s session-start gain in history.md came from running all the plugin's hooks in one process; it is not lean-specific. Since 0.44.1 a session start runs three processes, so that no command passes Claude Code's 10,000-character limit.

## Sources

- Delivery, guards and switch: [`scripts/lean.py`](../../scripts/lean.py) lines 28-29 (sections per role), 52-60 (originals guard), 96-103 (switch), 106-120 (event handling), 178-181 (silent failure); [`scripts/once.py`](../../scripts/once.py) (resume hash); [`scripts/agents.py`](../../scripts/agents.py) (read-only detection); [`hooks/hooks.json`](../../hooks/hooks.json); caps in [`tests/test_lean.py`](../../tests/test_lean.py) lines 53 and 63.
- Rules: [`skills/lean/SKILL.md`](../../skills/lean/SKILL.md): precedence line 13, choosing the solution 15-17, Build 18-29, Answer 31-50, Report 52-62, Switch 64-66.
- Design: [history.md](../history.md), "lean", "Always-on lean injection", "Lessons from pstack".
- Numbers: [benchmark.md](../benchmark.md) ("Scoreboard", "lean", "Remeasure at 3 runs"), [benchmark-design.md](../benchmark-design.md); run naming in [`bench/run.sh`](../../bench/run.sh) line 12.

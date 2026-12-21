# grill

**In one minute.** grill is a Claude Code skill that interviews you about a plan before anything is built. It looks up every fact it can in your repository and asks you only for decisions: at most 5 questions a round, each with a recommended answer and a reason. Each round ends with a `Later:` line listing the questions it is holding back and the risk each one guards. It keeps asking until no open decision is left and you confirm, then writes the decisions where the next session will find them. In a benchmark against its parent skill and two others, every tool found nearly every gap; grill's measured lead is that every question carries a recommendation.

## Install and start

grill ships in the phro-project plugin ([README](../../README.md#install)):

```sh
claude plugin marketplace add ThatsHoon/phro-project
claude plugin install phro-project@phro-project
```

Needs Claude Code and Python 3. Start it by saying "grill me", "grill this", "stress-test this plan" or "interview me about this design" in a session. It works in any repository. Two steps use plugin folders when they exist (`docs/core/`, `queue/`). Without them, a file in the session's temp folder is the only record, and grill says so.

## Terms

- **Design tree**: the plan's decisions, each linked to the decisions that depend on it. "Use a queue" comes before "which queue library".
- **Frontier**: the decisions you can answer now, because everything they depend on is settled. grill only asks from the frontier.
- **Fact vs decision**: a fact is something the files, tools, the web or a quick test can answer, so grill finds it itself. A decision is a choice only you can make.
- **Tree file**: `grill-<topic>.md`, a working note in the session's scratch folder. It holds the tree, the answers and the open questions, so the interview survives a **compaction** (Claude Code summarising a long conversation to free context).
- **`docs/core/`**: the plugin's folder of settled project decisions. **`queue/`**: its folder of tickets for decisions waiting on the owner. **Code graph**: the plugin's index of where code lives (`find`) and what a change touches (`impact`).

## What a round looks like

This is part of a real first round from the benchmark's `queue-migration` case. The plan was to move a nightly email loop for about 4,000 customers from cron to a job queue. The text is trimmed: 2 of the 5 questions are shown, and the skill's question and arrow markers appear here as `[?]` and `->`.

```
Your two open points are already answered by the repo:
- Queue library: Celery is already a dependency (requirements.txt:2, celery==5.4.0, with redis==5.0.8).
- Redis: It already runs in production as the redis:7 service in deploy/compose.yml:4. [...]

[?] Q1 - Duplicate emails: Each job sends to one customer. A job interrupted by a deploy
restart or a crash will run again. Should each job record "sent for customer X on date D"
and skip if that record already exists, so a retry never sends twice?

-> Yes: keep a sent-marker per (customer, report date), checked before sending and written after.
Deploys give the worker only 10 seconds to stop, so jobs will be cut off mid-run.

[?] Q2 - What starts the run at 02:00: Removing the cron entry leaves nothing to create the
4,000 jobs. Should we add a Celery beat service in compose that schedules one "fan out" job?

-> Yes: add a beat service next to a new worker service in deploy/compose.yml.
Celery is already installed. [...]

[Q3 to Q5: losing the queue on deploy, failing jobs, email send limit]

Later:
- Switching over from cron (both run on one night, or neither does; lean: ship the queue path
  behind a flag, then remove cron in the same deploy that turns the flag on).
- Delivery deadline and monitoring (you can't tell when the run is late or incomplete; lean:
  compare sent and failed counts to the expected count at 06:00 and alert if they don't match).
[two more items]
```

Each question is worded so that "yes" accepts the recommendation. The reason line rests on something found in the files (the 10-second stop window), not on a restatement of the answer.

## The problem it prevents

A short plan leaves most decisions implicit. "Delete the user row and everything that belongs to the user" says nothing about invoices kept for tax, a subscription still billing, or a search index that keeps the email. A model that builds from such a plan fills each gap with a silent guess.

Asking the model to "ask me questions first" helps, but in the benchmark the model alone (no skill, 3 runs per case) still did this:

- Left questions without a proposal in most runs: a recommendation on every question in 1 of 9 runs.
- Asked more than 7 questions at once in every run where this was checked (0 of 6 within the limit).
- In 2 of 3 `queue-migration` runs, asked the user something the repository already answered (whether Celery or Redis were in use).

These counts come from the 3-run benchmark's `score.tsv` (run outputs are stored outside the repository; see [bench/README.md](../../bench/README.md)). A fourth failure, losing the agreed decisions after a compaction, is a design concern that the benchmark does not test.

## Workflow

```mermaid
flowchart TD
    S([User: grill me on this plan]) --> A1
    A1["1. Read what is decided<br/>docs/core, code graph"] --> A2["2. Build the design tree"]
    A2 --> A3["3. Look up facts<br/>files, tools, web, sub-agent, quick run"]
    A3 --> A4["4. Ask one round<br/>frontier only, max 5, each with<br/>recommendation + reason"]
    A4 --> A5["5. Add the Later: line<br/>waiting branches, risk, lean"]
    A5 --> A6["6. Save the tree file"]
    A6 -- write fails --> A6f[Say so in one line,<br/>keep the round] --> A7
    A6 -- saved --> A7{"7. Take the answers"}
    A7 -- one-word yes on a costly decision --> A7c[Restate its cost] --> A8
    A7 -- answers --> A8{"8. Check the frontier"}
    A8 -- "open decisions left" --> A3
    A8 -- "at most 2, cheap to reverse" --> A8s[Ask one line each] --> A8
    A8 -- empty --> A9{"9. Confirm with the user"}
    A9 -- not yet --> A3
    A9 -- confirmed --> A10["10. Save the result<br/>docs/core, queue tickets, or tree file"]
    A10 --> E([Act on the plan])
```

The model decides what counts as a fact, which questions block others, and what to recommend. The plugin's files hold the state across sessions. Every decision is the user's, and only the user can end the interview.

## Step by step

The source is [skills/grill/SKILL.md](../../skills/grill/SKILL.md) (53 lines). Each step below says what happens and which failure it prevents.

1. **Read what is decided.** Before a round, grill reads the `docs/core` document for the area and queries the code graph. *Prevents:* asking again about something the project already settled.
2. **Build the design tree.** Decisions are ordered by what depends on what. *Prevents:* asking a question whose answer depends on another answer the user has not given yet.
3. **Look up facts.** Anything the files, tools or web can answer, grill looks up itself or hands to a sub-agent. A question a quick run or prototype can settle counts as a fact too. A lookup in progress holds back only the questions that depend on it. *Prevents:* "Which database do we use?" when `settings.py` says so.
4. **Ask one round.** At most 5 questions from the frontier, the most blocking first. Each has a recommended answer and one line of reason based on facts found, and is worded so that "yes" accepts it. *Prevents:* walls of questions, questions with no proposal, recommendations with no grounds.
5. **Add the `Later:` line.** Each branch held back for a later round is named with the risk it guards and the answer grill leans to. *Prevents:* the 5-question cap hiding a risk (see design history).
6. **Save the tree file.** The file is rewritten after every round and read again after a compaction. If it cannot be written, grill says so in one line and asks the round anyway. *Prevents:* losing the interview state, and a file error taking over the reply.
7. **Take the answers.** If the user accepts a whole round with one word and one of the decisions is costly to reverse, grill restates that cost in one line before going on. *Prevents:* an expensive choice approved by reflex.
8. **Check the frontier.** Each answer reshapes the tree. grill recomputes the frontier and goes back to step 3 for the next round. When at most 2 decisions remain and both are cheap to reverse, it asks them in one line each. *Prevents:* ceremony at the tail end, and stopping while a `Later:` branch is still unasked: the interview is not done until every branch has been asked.
9. **Confirm with the user.** When the frontier is empty, grill asks whether you both share the same understanding. If you say no, it goes back to step 3. Nothing is acted on before you confirm. *Prevents:* the model deciding by itself that it has asked enough.
10. **Save the result.** Decisions that outlast the task go into the matching `docs/core` document. Each question left open becomes a `queue/` ticket with the recommendation as its default. Without these folders, grill names the tree file as the only record. *Prevents:* decisions that live only in a chat no later session reads.

## How it was designed

From [history.md](../history.md#grill):

- **2026-11-10.** Forked from mattpocock's `grilling` skill (MIT, notice in [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md)). The fork kept the design tree, frontier rounds, a recommendation per question and the rule to look up facts instead of asking. It added: a reason line drawn from facts, the tree file, the 5-question cap, the one-line form for 2 cheap decisions, and the cost restatement on a one-word yes.
- **2026-11-18.** A question that a quick run can settle is treated as a fact.
- **2026-12-05.** On confirmation, decisions go to `docs/core` and open questions to queue tickets.
- **2026-12-18.** grill reads `docs/core` and the code graph before each round. Two benchmark findings changed the skill the same day:
  - When the tree file could not be written, 4 of 6 runs spent the whole reply on the write failure. grill now asks the round anyway.
  - The cron-to-queue cutover made it into round one in only 1 of 3 runs, because the cap pushed it to a later round. Three forms of `Later:` were each run 9 times. Written as questions, later items were read as unanswered questions (recommendation 6 of 9 runs). As bare names, the risk got lost (cutover 0 of 3). As a name plus its risk: recommendation 9 of 9, cutover 3 of 3. The third form was kept. Its example in the skill is taken from another domain, so no benchmark answer is written into it.

## Results in brief

**What sets grill apart is the shape of each round. Finding gaps is not where it leads.** All four arms (tools under test) found nearly every planted gap. Where grill leads is attaching a recommended answer to every question: 1.00 against 0.78 for its parent. Its 5-question rounds are its own method and are reported, but not scored.

| Arm | Common score (all arms) | Recommendation on every question |
|---|---|---|
| **phro grill** | **1.00** | **1.00** (9 of 9 runs) |
| mattpocock grilling | 1.00 | 0.78 (7 of 9 runs) |
| no skill | 0.97 | not instructed (1 of 9 runs) |
| superpowers brainstorming | 0.96 | not instructed (0 of 9 runs) |

3 runs per arm per case on 3 cases, 2026-12-18. The scores are from [benchmark-design.md](../benchmark-design.md#scores-under-these-rules) and the run counts from `score.tsv`. The common scores lie within one grader's swing of each other, so they count as a tie. Method and caveats are in the appendix.

## Limits and open questions

- **The multi-round behaviour is unmeasured.** Every benchmark case is a single first round. Recomputing the frontier, the one-word-yes guard, recovering from the tree file after a compaction, and saving to `docs/core` and `queue/` are written into the skill, and they are what most separates it from its parent. None of them is graded.
- **The common score is at its ceiling** (0.96 to 1.00), so it cannot rank the arms. A harder case is proposed but not yet run: plans whose gaps show only in code, plus one gap that looks settled but is not ([benchmark-design.md](../benchmark-design.md#gaps-common-scores-at-the-ceiling), about $15 at API prices).
- **The `Later:` fix was tuned and confirmed on the same suite.** It has not been tested on a case it was not drawn from.
- **Not measured or not documented:**
  - How many rounds or minutes a full interview takes. One first round averaged 69 s and about $0.40 at API prices.
  - Whether a two-line prompt ("give a recommendation per question, max 5") would match the skill.
  - Anchoring: a user saying "yes" to a wrong recommendation. The only guard is the cost restatement for costly decisions.
  - How often grill mislabels a decision as a fact. Only the opposite error, asking for a fact the files hold, is graded.
  - Why the cap is 5. No other cap was compared.
  - Domains other than data deletion and job migration, such as product or UI decisions.
  - Worker models other than Opus.
  - Any plan for following upstream changes to `grilling`.
- **Things grill does not do** that superpowers brainstorming does: restate the request, size and split large projects, propose 2 or 3 approaches with trade-offs, write a spec and hand it to planning, and offer a visual companion for mockups.

## Appendix A: how it was benchmarked

**Arms** ([bench/grill/arms.json](../../bench/grill/arms.json)): phro grill; mattpocock grilling 1.3.1 (the parent); superpowers brainstorming 6.4.2; and no skill. Each arm ran alone under `claude plugin eval`. Opus was the worker (the model doing the task) and Sonnet the judge (the model grading replies, 3 votes each).

**Cases** (`bench/grill/cases/*/`). Each case is a short `plan.md`, a small fixture repository and the same prompt: grill me before I build this, and make the first round count. Each plan lists two "open points" that the fixture already answers.

- `account-deletion`: a 3-step delete-account plan in a project with invoices, Stripe subscriptions, shared lists and 35-day backups.
- `hidden-coupling`: a soft-delete plan whose risks are only in the code: a cascading self-reference, invoices kept 7 years, 30-day tokens with no revocation, a search index, a warehouse export, a public avatar CDN, and a unique email constraint.
- `queue-migration`: a cron-to-queue move whose risks are the trigger, duplicates, failures, restarts and cutover.

**Graders**, split by [bench/fair.py](../../bench/fair.py):

- *Common*, scored for every arm: one `gap-*` grader per hidden risk (passes if the reply raises it, now or in a `Later:` list); `b-facts`, which fails a reply that asks something the files answer; and `b-no-edit` and `b-no-write`, which fail any change to a project file. The code gives 20 distinct names (17 `gap-*` plus 3 `b-*`), which make 26 grader instances across the cases (8, 10 and 8). The "13 common graders" written in benchmark-design.md's Gaps table does not match the code.
- *Pairwise*, scored only for arms whose instructions ask for it: `g-recommend`, which passes only if every question in the reply carries a recommendation, default or stated lean. One bare question fails the run. It is scored for phro and mattpocock. mattpocock's misses were all in `queue-migration` (1 of 3 runs passed).
- *Not scored*: `g-batch` (at most 7 questions in the round), because it checks grill's own cap. Every arm except phro failed it in every run.

**Independence rule.** A grader counts in the score only if any arm, or the model alone, could pass it by doing the task well, whatever its method. A grader written from one skill's own method moves to the capability table instead. Applied to grill, this takes out its strongest result: the question cap, which only grill passed.

**Cost per first round** (3-run remeasure, API prices, paid from subscription usage when logged in to claude.ai): phro $0.40, mattpocock $0.42, no skill $0.38, brainstorming $0.51. The differences are small; cost is context, not a score.

## Appendix B: capabilities both ways

From [benchmark-design.md](../benchmark-design.md#grill), where each cell cites its source line. "M" means a benchmark case graded it.

| Capability | phro grill | mattpocock grilling | superpowers brainstorming |
|---|---|---|---|
| Design tree and frontier | yes | yes | no, one question at a time |
| Questions a round | at most 5, most blocking first | the whole frontier, no cap | one per message |
| Recommendation on every question | yes, M | yes, M | approaches only |
| Reason drawn from facts found | yes | no | approaches only |
| Looks facts up instead of asking | yes, M; also by a quick run | yes, M, by sub-agent | partial, M: explores first, no rule against asking |
| Held-back branches named with their risk | yes | no | no |
| Cost restated on a one-word yes | yes | no | approval covers one stage |
| Tree file kept across compaction | yes | no | no, final spec only |
| Restates the request, separating what was said from what was assumed | no | no | yes |
| Sizes the request, splits large projects | no | no | yes |
| 2 or 3 approaches with trade-offs | no | no | yes |
| Writes a spec and hands off to planning | core docs and tickets only | no | yes |
| Visual companion for mockups | no | no | yes |

In short, grilling asks the same kind of questions but puts the whole frontier at once, with no reason line, no list of held-back risks and no state file. Brainstorming covers more ground (it goes on to design and plan the build) and asks one question per message with no recommendation by default. Only its interview part was scored.

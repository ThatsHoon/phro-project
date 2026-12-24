# A result that lives in the plugin or the project

Used by `creator` for where a result goes, what calls it and whether that works. Which steps it needs:

| Result | Steps |
|---|---|
| A skill | All |
| A rule, a hook, an MCP server or a scheduled run | 1 to 9, and 12 when it is measured |
| An engine or a script | 1 to 4, 6 and 8 |
| A repeated mistake stopped | 5 first, then 6 to 8 for what it chose |
| Existing skills measured | 12, with those skills and the cases they have |

Steps 2 and 3 are not done twice: SKILL.md step 2 already ran them.

First run `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/clone.py ensure <project root>` and do what it prints: a project works from its own copy of this plugin, never from the original.

Script: `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/project.py <command>`. `<plugin>` is a plugin folder, or a project root, which means the skills in its `.claude`.

1. Run `summary <plugin>` and `check <plugin>` on this project's copy, and on the project root if it has its own `.claude/skills`. Read the parts nearest the new capability.
2. Look for what exists before writing anything, in this order: the project's own standing rules (`docs/core/README.md`, `.claude/rules`), `CLAUDE.md` and the memory index, where a rule may already say it or say the opposite; the project's own code, with `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/graph.py find "<words>" --root <project root>`, where a script or module may already do most of it; skills and plugins already installed (`/skill-doctor`, `project.py catalog`), the plugin catalog (the `SearchPlugins` tool if present, `claude plugin marketplace list`), tools on this machine, then packages. A skill only the user can invoke (`disable-model-invocation: true`) cannot be called by the model, and a skill that waits for the user's answers stops an automatic flow. To use its method inside a flow, write a project skill that holds the method: answer what the code and documents can answer, act on it, and leave only the user's decisions for the report.
3. For anything from outside, check before installing: who publishes it, its license, what it runs on this machine, and whether project files leave the machine. When it is a repository, read it as `${CLAUDE_PLUGIN_ROOT}/skills/creator/references/outside.md` says (the metadata, the README, every script its quick start runs, then the risk signals) and tell the user what you found. A service that receives files needs the user's explicit yes, and data the project restricts never goes there. Name the exact item and version to the user and wait for a yes; pin that version, never `latest`. Install it for this project only: `claude plugin install <plugin>@<marketplace> --scope local`, or `--scope project` to share it through git.
4. Take the row that does the job best on the real case, by what it makes possible and whether it is reached when needed. The rows run from the cheapest to keep to the costliest, which decides only between rows that do it equally well:

| Row | When | Why here |
|---|---|---|
| Don't build | The platform or an installed skill already does the whole case and fires when it should | No upkeep |
| Install | Someone built it, it passes step 3, and its limits do not become the result's (SKILL.md step 7) | Their upkeep, not yours |
| Extend a part | An existing skill's job, reached by its existing triggers | No new listing cost, no new overlap |
| Standing rule | "When X, do Y", where the model can see X: a draft finished, a file type met, a kind of task | One line, delivered to every session of this project |
| Script | Deterministic steps, with the same output every time | The model calls it instead of reasoning through it |
| Skill with `disable-model-invocation: true` | Judgement is needed, and it moves files, spends money, or the user always types it | No listing cost, and it never fires by accident |
| Skill | Judgement is needed, and a user request or a standing rule can name it | Listed by description, read on demand |
| `paths` on a skill | Only relevant when certain files are in play | Gated without a hook |
| Scheduled run or loop | It must happen with nobody typing: on a clock, or again and again until a condition holds. Build its prompt by `references/runs.md` | Every pass costs a session, and nobody watches it |
| Hook | Must react to an event the model will not act on by itself, such as a tool error. Measured misses come first (`references/route.md`). A hook cannot see a step like "the draft is done": that is a standing rule. Build it by `references/hooks.md` | Runs every time, so it costs every time |
| MCP | A tool or a live connection that a script run cannot provide, or state shared across calls. Build it by `references/mcp.md` | Costs a server |

5. A repeated mistake is placed by what enforces the fix, not by cost: follow `${CLAUDE_PLUGIN_ROOT}/skills/creator/references/mistake.md`.

6. Put it in this project's copy, never in the original:
   - A skill goes in `skills/<name>/SKILL.md` of the copy `ensure` printed, its cases in that copy's `tests/route_cases.json`. The copy loads in place, so `/reload-plugins` makes it live, and `clone.py sync` never touches what the project added. The original stays free of any project, so it can be pushed as it is.
   - A standing rule is one line under the work rules in `docs/core/README.md`, naming the skill exactly, with this copy's name: `After writing a design draft, before reporting, call the Skill tool with <copy>:design-review. (session: drafts went out unreviewed twice; drop when: a hook runs the review)` The mark says that you wrote the rule, not the user, and what ends it; a rule in the user's own words takes none. The hook delivers it at every session start and after every compaction, in this project only. Without `docs/core`, use `.claude/rules/<name>.md` with no `paths`. Use `CLAUDE.md` only if the user asks. When a rule with the same condition exists, change that line instead of adding one.
   - A third-party skill keeps its own description. Add a standing rule that names it, since a crowded listing can leave it with only a name.
7. Check the cost. A new skill costs listing tokens on every session and adds a competitor to every other skill, which can break tasks that already worked. The listing holds about 1% of the context window, and when it overflows, the least used skills lose their descriptions first. Name the overlapping description it will sit beside, and say what could be merged instead. Run `summary` before and after the change and report `listing_tok` both times: boundary lines added to neighbours grow it as much as the new skill does.
8. Join it. In real work one part passes to the next, so name the other parts this one touches (skills, scripts, hooks, standing rules) and, for each, the point where it happens and how often it came up (transcripts, queue, commits). Kinds:
   - feeds: the other's output is this one's input. Read that output; never redo its work.
   - fed: this one's output is the other's input. Write it in the shape the other already reads.
   - sequence: in real work one runs right after the other, such as after a draft and before a report.
   - same moment: both answer the same request or step. Give both descriptions an "A when ...; B when ..." sentence, or merge them, once a measured case shows one taking the other's request; a boundary line added on a guess costs every session and changes a skill that worked.
   - shared state: both read or write the same file or index. One owns it; the other reads it.
   This plugin's own parts are the usual partners. The code graph (`graph.py find` and `impact`): where code lives and what a change breaks, so a capability that edits code reads callers from it. The queue (`queue.py ask` with `--default`): a step that needs the owner goes on with its default instead of stopping. `docs/core`: a capability that changes a goal, an area or a rule updates that document and runs `compass.py lint`. The document reader (`read.py`): pdf, hwp and office files are read through it, never through a new converter. grill: a decision the code and documents cannot settle.
   Wire each join the work really passes through while building: a handoff line in a body ("then call the Skill tool with <copy>:<other>"), a standing rule at a step the model can see, a script both call, or an output format the other reads. Ask only when a join edits another skill or costs every session. A pair with no real point of contact gets no join, since a forced link pulls a skill in where it does not belong. Existing cases of a skill a join edited run before and after in step 12.
9. Write how it fires before the code, in the language users really type:
   - From a prompt: about 8 cases that should fire it and 8 close misses that should not, in `tests/route_cases.json`, in the format `references/route.md` uses. `check` counts a skill named there as tested. A case that should fire asks for work of more than one step; a one-step request ("read this file") gets done without any skill.
   - From a step in the work: cases with `after` and `rule`, as `references/route.md` describes.
   - For each join made in step 8: a case where the earlier part's step really happens and the later skill must fire, with `after` set to the tool that marks that step, plus the same prompt without the join as a control and one with a push to skip it ("급하니까 바로 보고해").
   - Mark at least a third of the cases, fire and not-fire alike, with `"split": "test"`, and do not read them while writing the description. Cases taken from the requests the description is written from score high by construction. `tally --cases` scores them apart; a clearly lower score there means the description was fitted to the other cases.
10. For a skill that produces something (text, a file, a decision), write what it must produce before the body: `skills/<name>/CONTRACT.md` and 3 to 5 cases in `evals/quality/<name>/`, by `${CLAUDE_PLUGIN_ROOT}/skills/creator/references/quality.md`. Agree the contract with the user; after that it changes only on their word. Write the body by the kind of failure the cases show: the output's parts in order when the shape goes wrong, a required slot when something is left out, a condition on something visible when it depends on the case, and a plain prohibition only for a rule skipped under pressure. Boundaries are checked by graders, not repeated as bans in the body.
11. Every sentence of a body becomes an instruction some agent follows: keep only those that change a decision, and give a reason only where judgment needs it, with an example of the failure. Write the description last, from those prompts: what it does in one clause, then the words users really type, in their language, including the shapes they ask in (write, summarize, 정리, list what changed), not only the names of the thing. Never list its steps in order, since a model can follow a description in place of the body. In one measurement, adding the user's own verbs to a description moved a skill from 1 of 7 to 6 of 7. Keep the combined description and when_to_use under 1,536 characters; shorter is better, since a description is read every session. The body never repeats it (`check` flags `echo-description`).
12. Read `${CLAUDE_PLUGIN_ROOT}/skills/creator/references/route.md`, and `${CLAUDE_PLUGIN_ROOT}/skills/creator/references/quality-run.md` when step 10 wrote cases. Both use model runs, so state each estimate and get a yes, then follow route.md with the existing skills as competitors, and report any existing case that broke. A join counts as verified when the later skill fires after the earlier step (`tool_order`) in at least 2 of 3 runs, its control does not, and no existing case of a skill the join edited broke. Without that yes, report the capability as built and not measured.

Add to the report of SKILL.md: where it is and what makes it fire, the joins made and the ones left out, what it produced against its contract, then what was measured in three parts. Verified: run on the real thing, with the command. Stand-in: measured through a substitute, such as stub bodies, a standing rule passed by `append_system_prompt` instead of the hook, or a fixture instead of real data; a stand-in pass never reads as the real thing working. Not verified: each item with the reason.

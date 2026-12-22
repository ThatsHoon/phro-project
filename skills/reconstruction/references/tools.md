# AI tools of the project

The tools an agent is given, the skills, agents, hooks, MCP servers and plugins, cost tokens in every session and decide which way it works. A project that is rebuilt while its tools stay as they grew keeps half of what slowed it down.

`T` = `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/tools.py`, `V` = `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/walls.py`.

## Before the target

1. `T <root> --out <root>/.phro-project/reconstruction/baseline/tools.json`: what each session loads, what it costs and what was used. `V scan <root>`: where work keeps hitting a wall. Both read this project's transcripts and can take minutes, so run them in the background.
2. Judge the inventory as sections 2 to 6 of `${CLAUDE_PLUGIN_ROOT}/skills/diagnose-tools/SKILL.md` say: cost, overlaps, unused, unfit, and the structure of the project's plugin copy. The cap of 5 proposals does not apply here. `hold` is never proposed for removal, and what a user built is named as theirs.
3. Read the evidence of the walls that are still live (`V show`). A wall whose cause is the layout, such as a file read over and over, the same script written again or a check nobody can find, becomes a requirement of the target: name the wall and what in the tree removes it. One that needs a tool nobody has goes in the report as a proposal for the creator skill, not into this run.
4. Every tool that stays gets its place in the ledger: the unit it serves, or `context`. A tool for one unit loads where that unit's work happens when the harness allows it (a nested `.claude/skills`, a path-scoped rule), not in every session.

Show the proposals with the target: the item, its evidence, the tokens saved a session, the setting and the line that undoes it. Each needs the user's yes.

## During the moves

A tool names paths too: hook commands, permission rules, `.mcp.json` arguments, launch configurations, skill and agent texts. `R apply` rewrites them as text, which does not show that they run. After a phase that touched one, start each such hook with a sample event and each such MCP server once from the worktree, and compare with the same start before the move. A permission rule that no longer matches its command makes sessions stop and ask.

## After the merge

Apply the approved settings as section 7 of diagnose-tools says, with its backup. Then open one fresh session (`claude -p` with a one-word prompt) in the main checkout and run `T` again: the session loads what it should, no hook fails, and the start cost is reported beside the baseline. A saving that is only calculated is called an estimate.

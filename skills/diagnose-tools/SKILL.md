---
name: diagnose-tools
description: Inventories every AI tool a project loads (plugins, skills, agents, hooks, MCP servers, instructions) with measured session cost and real use, finds overlaps and token leaks, reviews this plugin's own structure, and proposes what to turn off, merge or bound for this project only. Runs only when you type it.
disable-model-invocation: true
---

# diagnose-tools

Output, in the user's language, in this order: cost, overlaps, unused, proposals; then this plugin's structure. Contract: `CONTRACT.md` beside this file. "Change nothing" is a normal result.

First run `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/clone.py ensure <project root>` and do what it prints: a project works from its own copy of this plugin, never from the original.

## 1. Inventory

Run `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/tools.py <project root>` (`--days N` when the user names a period, `--config DIR` when they name a config folder). It reads transcripts newest first up to 2 GB, so it can take a minute; run it in the background if the shell times out. It prints summary lines and writes the full inventory to the path on its `inventory` line. Every number you report comes from that file or that output; a number you estimate yourself is marked as an estimate.

Read `covered_from` first. When it is later than the window start, say how many days were really read, and treat `unused` as "not seen in those days". `hold` means too new or too little read to tell: never propose removing it.

## 2. Cost

From the `measured` line and the per-item `listing_chars`, `instructions_chars`, `deferred_tools`: the session cost of each plugin and each family of user skills (tokens about chars / 4). Name the findings `name-only` (the listing budget is full, so these lost their descriptions, the least used first), `hook-injection`, `listed-but-off`, `mcp-endpoint-dup`, `shadowed`, `long-description`.

## 3. Overlaps

Read the `judge` list in the inventory. Word similarity misses most real overlaps (it found 8 of 25 on a real listing), so judge by request: group items when one realistic user request could fire either. Label each group:

| Label | When | Action |
|---|---|---|
| same job | same trigger and same output | keep one |
| partial overlap | triggers or outputs overlap but differ | a boundary sentence "A when …; B when …" |
| complementary | same domain, different stage | keep both, no change |
| false positive | only words shared | drop the group |

Report one row per group: the items, the label, the request that fires both, and for every partial overlap its sentence "A when …; B when …" in its own column, so no partial overlap goes out without one.

When a group pairs a skill of this plugin with an outside plugin's skill, open both SKILL.md files. If this plugin's skill does not cover everything the other does, give a table: what each does best, where they differ, where they overlap. Say which to use for which request, and leave the choice to the user.

## 4. Unused and unfit

Items with status `unused`, weighed by their cost. Then compare tool families with the `profile` line (file types and manifests): a family no file in this project needs, such as model-training skills in a web app, is a candidate to turn off here as one group.

## 5. Proposals

At most 5, ranked by tokens saved per session, then the rest in one line. Read `<copy>/.phro-project/rejected.md` first and do not raise a refused proposal again unless its reason no longer holds. Each proposal names its evidence (inventory field and value), the tokens saved, the exact setting to add, and the line that undoes it. Settings go only in `<root>/.claude/settings.local.json`, so other projects keep theirs:

| Item | Setting |
|---|---|
| a plugin | `"enabledPlugins": {"<key>": false}` |
| a user or project skill | `"skillOverrides": {"<name>": "off"}`, or `"name-only"` to keep it typable at less cost |
| a server in the project's `.mcp.json` | `"disabledMcpjsonServers": ["<name>"]` |
| a user-scope MCP server | none in settings: the user turns it off in `/mcp` in this project |
| a partial overlap in this plugin's copy | the boundary sentence in the copy's description, or a standing rule |

## 6. This plugin's structure

Script: `python -I -X utf8 ${CLAUDE_PLUGIN_ROOT}/scripts/project.py <command>`. Run `summary <copy> --usage <transcripts_dir>` and `check <copy> --usage <transcripts_dir>`, with the project's folder under `projects/` from the inventory's `transcript_dirs`; omit `--usage` when there is none. Do the same for the project root when it has its own `.claude/skills`. Open the file behind each finding before using it:
- `duplicate-file`: may be deliberate, such as a template copied into examples.
- `orphan`: may be a tool run by hand or a file another platform reads.
- `overlap-candidate`: word overlap only; judge it as in step 3.
- `never-called`: means nothing if the transcripts predate the skill.

Add what the script cannot see: a rule that no longer matches the code, and steps a script could do. Use `sql` and `impact <copy> <node>` for structure questions. These proposals join the list of step 5 under the same rules, with what breaks (`impact`) and how to test.

## 7. Apply

Ask which to apply. Apply only those. Before the first settings edit, copy `settings.local.json` to `<copy>/.phro-project/tools/settings.local.<timestamp>.json`. Structure changes go on a branch of the copy. Record each refused proposal in `<copy>/.phro-project/rejected.md`, one line with the reason.

After applying, offer a routing run on the skills that remain, since a removed or reworded tool can change which skill a prompt reaches: read `${CLAUDE_PLUGIN_ROOT}/skills/creator/references/route.md`, state its cost estimate, and run it only on a yes. Report what was gained and what broke.

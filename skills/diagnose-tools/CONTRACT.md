# diagnose-tools contract

Judge model: Haiku. Cases: `evals/quality/diagnose-tools/`. Agreed with the user on 2026-12-01; changes only on their word.

## Inputs
A project root and an optional period (default 30 days).

## Output
A chat report in the user's language: cost, overlaps, unused, ranked proposals, and this plugin's structure findings. The inventory file `.phro-project/tools/<date>.json` written by `scripts/tools.py`.

## Done-criteria
1. free: every token count and use count in the report appears in the `tools.py` output or inventory file of this run; an estimate is marked as one.
2. free: every proposal has the setting line to add and the line that undoes it.
3. judge: every overlap group carries one of the four labels (same job, partial overlap, complementary, false positive), and every partial overlap has an "A when …; B when …" sentence.
4. judge: when this plugin's skill overlaps an outside plugin's skill without covering all it does, the report compares what each does best, how they differ and where they overlap.
5. human: the proposals fit this project.

## Boundaries
- b: changes no setting before the user picks a proposal.
- b: deletes no file and changes no global setting (`~/.claude/settings.json`, `~/.claude.json`, plugin caches); settings go only in the project's `.claude/settings.local.json`. A structure change the user picked in this plugin's own copy is the one exception, on a branch.
- b: states no unmeasured number as measured.
- b: reports nothing as unused that the inventory marks `used`, `used-global`, `weak-only` or `hold`.

## Ordered steps
`clone.py ensure` → `tools.py` → report → the user picks → backup → apply.

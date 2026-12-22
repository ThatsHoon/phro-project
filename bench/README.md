# bench

Suites that measure the main skills against outside skills doing the same job. Results and what they mean: [docs/benchmark.md](../docs/benchmark.md).

## Layout

```
bench/
  build.py              build the arms of a suite, score a run
  run.sh                build, run every arm with claude plugin eval, score
  live/read.py          a real session reads one document of each kind through this checkout (run before a release)
  <skill>/arms.json     the arms: this repository's skill, outside skills, no skill
  <skill>/cases/<case>/
    prompt.md           frontmatter for claude plugin eval and a body holding {invoke}
    graders/*.md        regex, tool-use and LLM-judge graders; b-* are boundaries, fired.md is an indicator
    fixture/            copied into the run's working folder
```

Suites: grill, lean, reconstruction, creator, upgrade-uiux. graph and reader are measured by their own benches (retrieval on a copy of this repository; fidelity and tokens on a document corpus), which live outside the repository because they hold real documents.

## Arms

| type | what the arm plugin holds |
|---|---|
| `skill` | the skill folder from `source`, renamed to `as`; `invoke` replaces `{invoke}` in the prompt. `"invocable": true` drops `disable-model-invocation` so the skill can fire |
| `system` | the text of `source` as `append_system_prompt` (for always-on rules: lean, ponytail, karpathy-guidelines, caveman) |
| `none` | nothing; `{invoke}` becomes empty |

`source` may use `{repo}` (this repository), `{vendor}` (outside repositories cloned into `PHRO_BENCH_VENDOR` as `<owner>__<repo>`) and `{cache}` (the Claude Code plugin cache, for plugins installed from a marketplace). lean's own arm reads `lean-main.txt` next to the vendor folder: the hook's output for a main session, captured with `python scripts/lean.py hook` on a SessionStart event.

Outside sources used on 2026-12-18:

| Suite | Arm | Source |
|---|---|---|
| grill | mattpocock-grilling, superpowers-brainstorming | mattpocock-skills 1.3.1, superpowers 6.4.2 (marketplace) |
| lean | ponytail | ponytail 4.10.0 (marketplace) |
| lean | karpathy-guidelines, caveman | forrestchang/andrej-karpathy-skills, JuliusBrussee/caveman |
| reconstruction | mattpocock improve-codebase-architecture | mattpocock-skills 1.3.1 (marketplace) |
| creator | skill-creator, plugin-dev skill-development | anthropics/skills, anthropics/claude-plugins-official |
| creator | superpowers writing-skills | superpowers 6.4.2 (marketplace) |
| upgrade-uiux | ui-ux-pro-max, frontend-design | nextlevelbuilder/ui-ux-pro-max-skill, anthropics/skills |

## Run

```
PHRO_BENCH_OUT=<folder> PHRO_BENCH_VENDOR=<folder> bash bench/run.sh <skill> <runs> <max_cost_per_arm> [allow-tools...]
CASE=<glob> ...                      only the matching cases
python bench/build.py score <skill> <run_dir> [out.json]   score a finished run again
python bench/fair.py <runs dir>                          score each suite's graders by class: common, pairwise, method-specific
```

Runs land in `$PHRO_BENCH_OUT/runs/<skill>-<UTC time>/`: one result JSON, HTML report and log per arm, and `score.tsv` (per arm and case: grader pass rate, fired rate, turns, tokens, cost at API prices). The worker is Opus and the judge Sonnet. On a Claude Code logged in to claude.ai the runs come out of the subscription's usage.

## Limits

- On Windows the eval sandbox refuses to start when Bash or PowerShell is allowed, denies writes under `.claude/` and to the temp folder, and has no browser. Fixtures keep their files outside `.claude/`, and `allow-tools` names read paths as `Read(//c/...)` patterns.
- Read a grader's misses against the evidence before trusting it: three graders rejected correct answers on the first runs and were fixed (see docs/benchmark.md).

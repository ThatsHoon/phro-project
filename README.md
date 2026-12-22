<div align="center">

# phro-project

**Keeps a long Claude Code project on course.**

**[Benchmark](docs/benchmark.md)** &nbsp;·&nbsp; **[Reference](docs/reference.md)** &nbsp;·&nbsp; **[History](docs/history.md)**

<br />

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/assets/benchmark-dark.svg" />
  <source media="(prefers-color-scheme: light)" srcset="docs/assets/benchmark-light.svg" />
  <img src="docs/assets/benchmark-light.svg" width="900" alt="Bar chart of each main skill against the best outside skill doing the same job." />
</picture>

</div>

Agent-run projects drift: the goal gets buried after a few compactions, forks start from different pictures, skills pile up unmeasured, and questions for the owner wait in chats nobody reads. phro-project gives every session the same goals and rules, queues the owner's decisions, and measures every skill before it is kept.

## Install

```sh
claude plugin marketplace add ThatsHoon/phro-project
claude plugin install phro-project@phro-project
```

Then run `/phro-project:compass` in your project and `/reload-plugins`. Needs Claude Code and Python 3.

## Skills

| Skill | Does |
| :--- | :--- |
| **compass** | Keeps `docs/core`: the final goal in your words, one document per area, what was ruled out. Every session and fork starts from it |
| **creator** | Builds what a smarter model still would not have: joins the strongest tool on each axis into one design, takes apart what it cannot do, follows each new problem until none is left in the way, grades against the original program. What you order, only you stop. Also places rules, skills, hooks and MCP servers and measures that they fire |
| **grill** | Interviews you about a plan, one round at a time, each question with a recommended answer |
| **search** | Research: digs to the originals, writes checked reports, scans GitHub, reads recent reactions and docs, picks models |
| **reconstruction** | Rebuilds a project into self-contained modules with a test baseline and checked, phased moves |
| **diagnose-tools** | Lists every AI tool the project loads, with its cost and use, and what to turn off |
| **init, inbox, show** | A decision queue: sessions file tickets instead of waiting; you answer one at a time |
| **update** | Brings a newer plugin version into the project's own copy |
| **lean** | Always-on working style: read first, fix the root cause, leave one check behind |

Also: a code and document graph (`scripts/graph.py`) and a reader that opens office, pdf and Hangul files as Markdown (`scripts/read.py`).

Guides, one per main part (workflow, the intent of each step, design history, benchmark results and capability comparison): [grill](docs/skills/grill.md), [lean](docs/skills/lean.md), [reconstruction](docs/skills/reconstruction.md), [creator](docs/skills/creator.md), [search](docs/skills/search.md), [graph](docs/skills/graph.md), [reader](docs/skills/reader.md). Korean: [docs/skills/ko](docs/skills/ko/).

## Benchmark

Each skill ran against outside skills that do the same job, on the same cases (Opus working, Sonnet judging, 3 runs). Only outcomes any skill could reach are scored; method-specific strengths are listed in [capability tables](docs/benchmark-design.md).

| Skill | Compared with | Result |
| :--- | :--- | :--- |
| grill | mattpocock grilling, superpowers brainstorming | Common 1.00, tied; recommended answer on every question 1.00 vs 0.78 |
| lean | ponytail, karpathy-guidelines, caveman | Task 1.00, tied; code discipline 1.00 vs 0.83 |
| reconstruction | mattpocock improve-codebase-architecture | Moving a real repository: 7.0 vs 6.7 of 7 graders |
| creator | anthropic skill-creator, plugin-dev, superpowers writing-skills | Firing on unseen requests 0.81 vs 0.83, tied; other outcome checks 0.75 vs 0.58 |
| graph | graphify, gortex, grep | Right file first: 8 vs 3 of 10 |
| reader | best route per format | Text fidelity 0.92 vs 0.83 |

Cases, graders and sources: [`bench/`](bench/README.md).

## License

MIT, except the ported files named in [Third-party notices](THIRD_PARTY_NOTICES.md).

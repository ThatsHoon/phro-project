# search

[한국어](ko/search.md)

One research skill, `phro-project:search`. It first works out what you need, then runs one mode. It was the separate plugin phro-search (0.8.0) until 2026-12-22.

| Mode | For |
|---|---|
| dig | an unfamiliar field, down to the original sources |
| report | a decision, with its central claims checked by an independent reader |
| scan | how others built what you want to build, across many GitHub repositories |
| pulse | what people said or shipped in the last N days |
| docs | how a library or API behaves, from its documents and source |
| models | which model fits, from public leaderboards |
| watch | new posts from the venues a topic already knows |

## How it works

1. **Intake.** It reads the conversation and the project for context, asks only what would change the plan, and shows the brief before spending anything.
2. **Search.** `indexes.py` asks every keyless index at once (OpenAlex, Crossref, Europe PMC, arXiv, GitHub, Hugging Face; Semantic Scholar when its API key is set; AI Hub and data.go.kr for Korean) and merges papers, repositories, models and datasets, since a field's core is often a dataset or a tool. Subagents with web tools only gather; the main session downloads each original and keeps it under `~/research/<topic>/sources/`.
3. **Check.** Every claim points at a line of an archived original or a URL. `report.py` checks each quote against its line, and `check.py` the reply's form.
4. **Close.** It asks whether the result fit and logs the answer.

When another skill calls it with a brief, as creator does, it asks nothing, writes no report, and hands back a table: the strongest on each axis, how it works, where its inside can be read, and what limits people met. Leaving out the parts written for a reader takes a scan from at most 13 agent calls to 9, or 3 for a small one ([called.md](../../skills/search/references/called.md)).

The scripts are in `scripts/search/`, the texts in `skills/search/references/`, and the four agents (`web-gatherer`, `verifier`, `local-reader`, `repo-reader`) in `agents/`.

## Requirements

- Python 3.10 or later. The scripts use the standard library only. The skill runs them as `python3` on macOS and Linux and as `python` on Windows.
- Windows: Git Bash (it comes with Git for Windows). Claude Code runs the plugin's egress hook through it (`sh`); without it the hook cannot start, and web searches and fetches may be blocked.
- poppler, for PDFs that are not on arXiv: `pdftotext` reads their text. arXiv papers are read from their HTML version and need nothing.
- Hangul and Office files (hwp, hwpx, doc, docx, xls, xlsx, ppt, pptx, odt, ods, odp, epub) need nothing more: this plugin's document reader turns them into Markdown, and the file is kept beside it.
- tesseract and `pdftoppm` (from poppler), for scanned PDFs with no text layer. Korean and Japanese OCR need tesseract's `kor` and `jpn` language data as well.
- yt-dlp, for video captions and the pulse mode's YouTube lane.
- For the scan mode, a GitHub token: `GH_TOKEN` or `GITHUB_TOKEN`, or the GitHub CLI logged in (`gh auth login`). It is sent to api.github.com only. Without one, scan still runs repository searches, at 10 a minute, but skips code search and the facts of awesome-list links.

Without one of these tools, the run goes on: the script prints a `FAIL` line, or a skipped lane, with the install command for your system.

| Tool | macOS | Debian, Ubuntu | Windows |
|---|---|---|---|
| poppler | `brew install poppler` | `sudo apt install poppler-utils` | `scoop install poppler` |
| tesseract | `brew install tesseract` | `sudo apt install tesseract-ocr` | `winget install UB-Mannheim.TesseractOCR` |
| yt-dlp | `brew install yt-dlp` | `pipx install yt-dlp` | `winget install yt-dlp.yt-dlp` |

On other Linux systems, use your package manager's poppler, tesseract and yt-dlp packages.

### Private terms

Searches and fetches carry a generic problem statement only. To have the hook and the scripts block terms that must never leave your machine (project names, client names, code names), list them in `~/.claude/phro-search/forbidden.txt`, one term per line; lines starting with `#` are comments, and terms shorter than 2 characters are ignored. A project can add its own list in `.phro/project.json` at its root:

```json
{"egress": {"forbidden_terms": ["project-codename", "client name"]}}
```

Matching ignores case and Unicode width, and also checks percent-decoded URLs. Where no list exists, the hook lets every call through without starting Python.

### Allowing the scripts

The skill calls each script with literal paths, one command per call, so one allow rule in your Claude Code settings covers them:

```json
{"permissions": {"allow": ["Bash(python3 -I */scripts/search/*.py *)"]}}
```

On Windows the skill calls `python`, so the rule is `"Bash(python -I */scripts/search/*.py *)"`. It matches the forward-slash paths the skill writes, not backslashes.

## Waiting for subagents

dig and report close a round only when every subagent of it has reported. In interactive sessions Claude Code runs subagents in the background by default, and their results arrive in later turns; the skill keeps the round open meanwhile. To let Claude wait for them instead, set `CLAUDE_CODE_FORK_SUBAGENT=0` in the `env` of your Claude Code settings. `CLAUDE_CODE_DISABLE_BACKGROUND_TASKS=1` makes Claude always wait, which also stops the docs mode from answering while its agents read.

## Beside the old plugin

With phro-search still on, `search` is listed twice and the guard runs twice on each web call, which changes nothing but time. The guard protects only the sessions where this plugin, or a project's copy that holds it, is on: turn phro-search off after every copy has it.

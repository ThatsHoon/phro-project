# scan

A wide, shallow look at how other people built what the user wants to build: many GitHub repositories found by script, read as digests in batches, grouped into implementation patterns, a few checked for independent evidence, and a combination proposed for the user's goal. Repositories are found and digested by `repos.py`, read by `phro-project:repo-reader`, checked by `phro-project:web-gatherer`, and the combination's central claims attacked by `phro-project:verifier`.

Scan or report: when the options are already known and a decision between them is needed, report. When the user does not yet know what exists, how others built it or how well it works, scan.

## Before discovery

- The confirmed brief heads `map.md`. Its required claims are 3 to 5 key questions, always including: which implementation patterns exist; which repositories represent each; what evidence of performance exists and how strong it is; which combination fits the user's goal. The decision axes from intake become the comparison table's columns.
- Depth: a default run digests 40 to 60 repositories and checks 8 to 12 in depth. A request for a deep or thorough scan, in any language, digests up to 100 and checks up to 20.
- Budget: discover every candidate with a star, one screening reader per 250 of them, digest 40 to 60, 6 repo readers, 3 gatherers, 1 support reader, up to 3 verifier calls; ceiling 13 agent calls plus the screening readers, with one repo reader per 10 digests and one gatherer per 4 repositories checked. A deep run says 10 repo readers, 5 gatherers and ceiling 19, plus the screening readers.
- Log `discover`, `screen`, `read`, `check`, `verify` and `write` sections in the round's shape of log.md.

## 1. Discover

Write `<topic>/scan/plan.json` from the brief, in the field's terms from the probe:

```
{"queries": ["<4 to 8 searches, each 2 to 4 words>"], "topics": ["<2 to 4 GitHub topics>"],
 "awesome": ["<owner/name of 1 to 3 awesome lists>"], "code": ["<library> filename:<manifest>"]}
```

- Queries come from different angles, not rewordings: the product ("meeting notes app"), the pipeline ("transcription diarization summarization"), each core component ("speaker diarization"), the deployment ("self-hosted", "local llm"), and the user's stated constraints.
- Awesome lists: take those the probe found, or find them with one query `awesome <field term>`; a list only when its README links repositories.
- Code queries find repositories that build on a key library: one per library the field's builders use (`pyannote filename:requirements.txt`, `whisper filename:package.json`). They need a GitHub token.
- Run `repos.py discover <topic> --plan <topic>/scan/plan.json`. A FAIL or SKIP line goes to `log.md`; a SEARCH line with 0 repositories means a query to replace once.

## 2. Pick and digest

- Relevance decides first, judged without stars. Spawn one `phro-project:local-reader` per 250 lines of `<topic>/scan/screen.tsv` (the last takes the rest), at most 6 at once, and save each reply as sent to `<topic>/scan/relevant-<k>.txt`:

```
You judge which GitHub repositories are relevant to something the user wants to build.

What the user wants to build: <generic problem statement>
Decision axes: <axis: what matters on it, ...>
File: <topic>/scan/screen.tsv, lines <first> to <last> only (Read with offset and limit). Each line is a repository and its description, in any language.

Relevant: it does the object itself or a part of it, or it is a component, a model or data such a thing is built from. Not relevant: it only shares a word with the field; a list, a tutorial or course material<, unless the brief asks for them>. Read every line; do not grep for words. When the description leaves it open, count it as relevant.

Reply with nothing but:
Lines: <first>-<last>
<owner/name>, one per line, copied exactly
```

- Run `repos.py rank <topic>`. It stops when a line was read by nobody, and orders the relevant ones in `<topic>/scan/ranked.tsv` by stars on a logarithmic scale plus the match with the plan's queries, each from 0 to 100.
- Pick from the top of `ranked.tsv`, and always keep the rising ones that do the object itself (`rising` is yes: created in the last 12 months). Write the picks, one `owner/name` per line, to `<topic>/scan/picked.txt`: 40 to 60 (deep: up to 100).
- Run `repos.py digest <topic> --list <topic>/scan/picked.txt`. Digests land in `sources/repos/<owner>--<name>.md` with a row in `sources/index.tsv`; a digest already saved is reused, so a second scan on the topic costs nothing for it. A skill's or plugin's procedure is in its instruction files, not its README, so a digest also holds up to 8 of those (`## Instructions: <path>`), those that match the plan's words first; for one listed as cut or not saved that the brief turns on, `fetch.py` its raw file.
- Core components: run `repos.py deps <topic>`. It adds to the candidates the repositories of the libraries at least 3 digests depend on (the field's building blocks, which product-shaped searches miss), each found `dep:<package> in <n> digests`. Keep those specific to the field (a speech model, a diarization toolkit) and drop general-purpose ones (numpy, a web framework) unless the brief is about them; add the kept ones to `picked.txt` and run `repos.py digest` again. They count toward the digest budget. A component that runs as a service rather than a library (a model server, a hosted API) is not in manifests: look for it in the READMEs during the read.

## 3. Read

Split the digests into batches of 10 and spawn one `phro-project:repo-reader` per batch, all in one turn (at most 6 at once; a deep run sends the rest when the first finish). Save each reply to `<topic>/notes/repos-<k>.md` as sent.

```
You read repository digests for an idea scan.

What the user wants to build: <generic problem statement>
Decision axes: <axis: what matters on it, ...>
Files: <the 10 digest paths>

For each file, in order, write:
## <owner/name>
Row: does=<what it does, in a few words> | how=<how it is built: its pipeline or architecture, from the README, the tree and any `## Instructions` part, which outranks the README on how it works> | stack=<main languages, frameworks and models, from the manifests> | activity=<stars; last push> | license=<license> | fit=<high, medium or low>: <why, against the axes>
- F<n>. <one claim about performance, quality or a key capability>. Quote: "<the line of the README or of an instruction file that states it, copied exactly>" https://github.com/<owner>/<name> (first-hand)

Number the findings once, F1 onward across all files. Give 0 to 3 findings per repository: numbers and benchmarks first, then capabilities the axes care about. A repository whose README states no result gets none. Write `unknown` for a cell the digest does not show.
```

Then group the rows into 3 to 6 implementation patterns: repositories that solve the problem the same way (the same pipeline shape, or the same place a model runs), not the same feature list. Name each pattern by how it works and give its representative repositories. Log the patterns and the count of rows per fit.

## 4. Check in depth

- Pick 8 to 12 repositories to check (deep: up to 20): the most starred high-fit one in each pattern first, then high-fit ones whose README makes the strongest performance claims.
- Spawn one `phro-project:web-gatherer` per 4 repositories, all in one turn, with the report researcher brief (`references/report.md`, Research) where the subtopic is "independent evidence on <the repositories>", the key questions ask for third-party benchmarks, measured comparisons, issue threads or write-ups with numbers, and known failures, and the suggested sources are benchmark pages, papers that evaluate the tools, practitioner write-ups and the repositories' own issues. Save each reply to `<topic>/notes/check-<k>.md`.
- Fetch the pages behind findings the combination would rest on, at most 15, with `fetch.py <topic>/sources <name> <url>`, as in report's Archive and locate. Grade each performance finding: `self-reported` (the authors' own README or post), `independent` (a third party ran or published the comparison) or `measured` (a user's own measurement in an issue or a post). A reader's `measured` grade needs the person who measured named.

## 5. Combine and verify

- Write the combination for the user's goal: which pattern, which repositories or components, and why, against each decision axis. Where the evidence cannot decide, say so and name the check that would.
- `locate.py <topic>` lists every finding of `notes/` with its place in the archived digest or page. Pick the findings the scan cites into a picks file and run `locate.py <topic> scan-<date> --picks <file>`: at most 3 central claims, the ones the combination rests on, each located and from a source that is not retracted; at most 40 claims in all.
- Set each central claim's standing in the picks (`references/formats.md`).
- Support pass (`references/briefs.md`) on every located quote of the view, then verify each central claim rated full under report's Verify rules (its table, brief and vote rule), at most 3 verifier calls in all. `report.py <topic> scan-<date> --check` must print OK; two sources on a `COPY` line count as one, and an `independent` grade cannot rest on a copy of the authors' own text.

## 6. Write

Read `references/style.md` and the notes, then write `<topic>/scan-<date>.md` in the user's language, quotes in their own language:

```
# <title>
<one paragraph: the patterns found, the combination proposed, how strong its evidence is, and the as-of date (YYYY-MM-DD), citing the claims it rests on>
## <a heading that states the main finding about how this is built>: the patterns, each a short paragraph on how it works, its trade-off and its representative repositories
## <the comparison table>: one row per repository checked or high in fit, columns: repository, pattern, what it does, how it is built, stack, performance evidence and its grade, activity (stars, last push), license
## <the combination>: the proposal for the user's goal, axis by axis, citing claims
## <what this scan could not tell>: performance with no independent evidence, axes no repository addressed, repositories that failed to digest
## <next>: offer, never start: a report to compare the top 2 to 4 for a decision; a dig with one repository as the seed to read how it was built
## <evidence>: a table with the columns id, claim, grade, standing, location (sources/<file>:<line>), URL, vote
```

- Every number and performance statement cites a claim ([c3]); a table cell with no claim behind it reads unknown or names the grade from the reader's row with its digest location.
- Rising repositories are marked as such where they appear; a rising repository's stars say less about use than an older one's.
- Check the scan with `check.py <topic>/scan-<date>.md`, then build the page with `report.py <topic> scan-<date>`, which writes `evidence-scan-<date>.html` and must print OK.

## Deliver

With no lead-in: the scan's first paragraph as it stands in the file; the scan path, then `evidence-scan-<date>.html`; counts (candidates, digested, read, checked); central claims survived, refuted, unverified; what could not be read; the offer of a report or a dig; the feedback question.

## Again on the same topic

A new scan gets a new stem (`scan-<date>-2`). Digests are reused unless `--refresh`; refresh those older than the brief's recency need. Patterns from an earlier scan are a starting point to test, not a result to copy.

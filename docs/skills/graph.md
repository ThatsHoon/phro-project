# Code and document graph (`scripts/graph.py`)

**In one minute.**
- A local index of one checkout: every function, class and method, who calls it, which tests reach it, and which document sections name it.
- Two commands answer what the agent would otherwise grep for: `impact <name or path>` (what does this change touch) and `find "<words>"` (where is this done or decided). Each answer is capped at about 600 tokens.
- It reaches the agent through Claude Code hooks: one short rule at session start, a note before an edit that lands inside a symbol with callers, and a note after a grep that missed files the symbol it looked for is defined or used in.
- Measured on retrieval only: on 10 unseen code queries it put the right file first 8 times, against 3 for graphify and 1 for grep. Whether agents break fewer callers with it has not been measured.

**Terms used below.**
- *Claude Code plugin*: a package of skills, scripts and hooks that Claude Code loads. This graph is part of the phro-project plugin.
- *Hook*: a command Claude Code runs on an event (session start, subagent start, before a tool call); what it prints enters the agent's context.
- *Standing rule*: the one paragraph the session-start hook prints, telling the agent when to run `impact` and `find`.
- *Symbol*: a function, class or method. *Section*: a document heading and the text under it.
- *EXTRACTED / INFERRED edge*: a link the source states (an import, a local definition, `self.x()`) versus one guessed from a matching name only.
- *Subsystem*: a group of code files that call each other, found by clustering.
- *Gone path*: a path a document names (in backticks or a link) that is not on disk.

**When not to use it.** A tiny single-file project; a codebase in a language other than Python, JavaScript, TypeScript, Go, Rust, Java or Kotlin; a need for language-server-grade resolution or automated refactoring. For those, gortex covers more ground (see Qualitative differences).

## 1. How to use it

```bash
claude plugin marketplace add ThatsHoon/phro-project
claude plugin install phro-project@phro-project
```

After install, the session-start hook builds the index in the background. Python needs nothing more. For the other six languages, run `graph.py setup` once: it creates a separate venv with tree-sitter and six grammars, pinned by hash and installed from wheels only ([`requirements-graph.txt`](../../scripts/requirements-graph.txt)).

The script is plain Python with a command line, so it also works outside Claude Code:

```bash
python -I -X utf8 <plugin>/scripts/graph.py impact dangling              # a symbol
python -I -X utf8 <plugin>/scripts/graph.py impact docs/benchmark.md     # a document
python -I -X utf8 <plugin>/scripts/graph.py find "derive the decryption key of an encrypted Office file"
python -I -X utf8 <plugin>/scripts/graph.py status                       # what the index holds
```

**What the agent sees.** Real output on this repository (2026-12-21; the trailing note about 13 non-Python files waiting for `setup` is left out):

```text
$ graph.py impact dangling
scripts/graph.py:1086  function dangling  [subsystem: scripts/reader (__init__), 34 files]
direct callers: 2 in code, 0 in tests, all listed
  scripts/graph.py:1164  file_impact
  scripts/graph.py:1364  before_doc_edit
indirect (up to 2 calls away): 2 symbols in 1 files: scripts/graph.py
tests that reach it: none found
documents: 2 name it, 6 name its file
  docs/history.md:134  Main skills > reconstruction  (INFERRED)
  skills/reconstruction/SKILL.md:106  reconstruction > 6. Development documents  (INFERRED)
  README.md:30  phro-project > Skills
  docs/reference.md:557  Reference > Code graph
```

The two INFERRED lines are documents that use the word "dangling" without naming this function: the mark tells the agent to treat them as guesses.

```text
$ graph.py find "derive the decryption key of an encrypted Office file"
scripts/reader/pdfnative/crypto.py:31  class StandardSecurityHandler  - Key derivation and per-object decryption.
scripts/reader/formats/xls_crypt.py:102  function decrypt  - The stream decrypted with `password`, or None when it does not verify. ...
scripts/reader/pdfnative/crypto.py:1  file crypto  - The pdf standard security handler: RC4 and AES decryption ...
```

`impact` on a document lists the code and documents it names, the documents that link to it, and its gone paths. In a project with `docs/core/` (the plugin's folder of core goal and architecture documents), `find` can open with an `area:` line naming the core section that holds every query word. This repository has no `docs/core/`, so no sample is shown.

Building the index of this repository (426 code files, 301 documents) took 18.9 s and 54.1 MB on disk in the run above.

## 2. The problem

An agent asked to change a function edits it without seeing its other callers, the test that pins it, or the design note that explains it. The edit passes locally and breaks something two files away, or leaves a spec describing code that is gone.

Grep on an exact name returns every string match, comments and same-named symbols included, and the agent reads all of it. On a concept it needs the right words: on 10 unseen concept queries it found the right file first once (section 6). It cannot say which code a document section talks about.

## 3. Workflow at a glance

```mermaid
flowchart TD
    subgraph AUTO["Automatic (hooks and background)"]
        S1["1. Index<br/>one SQLite file per checkout,<br/>refreshed before every query"]
        S2["2. Edges and subsystems<br/>EXTRACTED / INFERRED"]
        S3["3. Document links<br/>sections, names, links"]
        S4["4. Standing rule<br/>session start"]
        S1 --> S2 --> S3
    end
    subgraph AGENT["Agent-chosen"]
        S5["5. Queries<br/>impact and find"]
        S6["6. Edit hook<br/>fires when the agent calls Edit"]
    end
    S4 --> S5
    S3 --> S5
    S3 --> S6
    S5 --> OUT["Agent reads the named callers,<br/>tests and sections, then edits"]
    S6 --> OUT
```

Apart from the rule, the edit note, the search note and the copies note, nothing from the graph enters the context until the agent asks.

## 4. Part by part

Source: [`scripts/graph.py`](../../scripts/graph.py) (function names given below), hooks in [`hooks/hooks.json`](../../hooks/hooks.json).

**1. Index** (`refresh`, `listing`). Lists files through git, so `.gitignore` decides what is skipped, and stores symbols, imports, uses, edges and a full-text table in one SQLite file in the user's cache folder, keyed by a hash of the checkout path. Nothing is written in the repository and no daemon runs. A first index of more than 200 files is read by four processes; the text of 4,300 files took 20 to 32 s against 68 s before. Every query first re-reads only files whose size or modification time changed, and drops files that left, so a renamed file is a delete plus a new file. *Prevents* answers about code that was already deleted. Files over 1.5 MB and minified files are skipped. A folder that is not a git checkout is read as if it were one, plus each checkout inside it; such a folder with more than 20,000 code and document files is refused as "not one project". A git checkout has no such cap.

**2. Edges and subsystems** (`link`, `cluster`). Edges are `calls`, `uses`, `inherits`, `imports` and `mentions`, each marked EXTRACTED or INFERRED. A variable whose class the text states (`c = Cart()`, `c: Cart`) and a name a package's `__init__.py` passes on are followed to the definition. A call through any other receiver of unknown type falls back to a name match within the same language family and is marked INFERRED; a name with more than three candidates gets no edge at all, and neither does a call that cannot be the project's own: a Python builtin, a function of a library from outside, a method every string, list or map has. On a repository of 1,587 code files this took the guessed calls from 21,193 to 7,751, with no stated one lost. Upper-case constants of Python modules and classes are symbols too, with their users, also when one line sets several (`LOW_LIMIT, HIGH_LIMIT = 1, 9`). *Prevents* a common name like `run` linking to every `run` in the repository and burying the real callers. Subsystems come from Louvain clustering (a standard community-detection method that groups nodes with dense links between them) over EXTRACTED edges between code files; each is labelled by its most common folder and its most connected file.

**3. Document links** (`doc_extract`). Each Markdown heading becomes a section; each backticked name or relative link in it becomes a link to the symbol or file it names. In plain text, which is all a Word or pdf file has, a code file's name links too, and in a document that names one, so does an identifier only one symbol has. No model reads the documents. reStructuredText, AsciiDoc, notebooks and prose `.txt` are read too. Office, pdf and Hangul files go through the plugin's document reader, only in the background index, four at a time, 90 s a file and 180 s a run; the rest wait for the next run and an answer says how many wait. The converted text stays in the reader's cache for a later Read. A section longer than 3,000 characters is stored in parts, each with its own line, so its whole text is searched. `status` lists documents that could not be read, with the reason. A document joins the subsystem whose code it names at least twice. *Prevents* code changing while the note that names it silently goes stale.

**Search note** (`after_batch`). After a tool batch with a `Grep` or a shell `grep`/`rg` for a name one function, class or constant has, the note gives the definition and the callers in files the search's result does not name; it says nothing when the search showed them all, and each name once a session. Agents grep and do not call the graph: in 108 sessions that had the standing rule there were 1,211 greps and 4 graph queries. Replayed on 360 names grepped in 9 real sessions, the note would have named a missed file for 182, and the agent opened one of those within its next 15 steps for 76 (42%), against 2% for random files. A definition in another language than the code the search showed, or a constant only its own file uses, is a namesake and is not told: replayed on 33 saved runs this removed 12 of 26 notes, 11 of them wrong.

**Copies note** (`copies`). When an agent opens a code file, by Read or by `cat`, `sed -n`, `head` or `tail` in a shell, compares copies with `diff` or a checksum, or gets one from `find`, the note lists the copies of it in the project and how each differs: a file of the same name with at least half its lines alike and 20 lines or more, or one of the same name in another language with 3 names in common, or with fewer when other files of the same two folders are such a pair. Up to 30 differing lines are shown with their numbers; above that, the functions they are in and the command that shows them. Copies that are alike share one entry, line ends are left out of the comparison, and the note says when CRLF would make a plain `diff` report every line. An edit is told which copies hold the same text, and `impact` lists them. *Prevents* a fix that lands in one copy of four. In the saved runs agents worked this out by hand, with 55 `diff` and checksum calls in 9 runs of one question. The first form named the copies only when a file was opened and gave only the number of lines; replayed on 33 runs it named 100 files, of which the agent later named 64 itself. Four other notes were tried the same way and left out, because only 8% to 38% of what they named was used: documents that name the opened code, documents that link to an opened document, documents that name the same code, and tests. Three runs with a model did not show that the first form helps: agents compared the copies as often as before. The present form, replayed on the 12 saved runs of that question, comes before the first comparison in 7 (4 before) and with it in 3, for about 2,000 to 3,000 tokens a run. In three runs with a model, comparisons fell from about 8 a run to 1.7; cost and the marks did not improve ([benchmark](../benchmark.md)). Every batch with a Read, a search or a shell call now loads the graph module, about 0.1 s.

**4. Standing rule** (`hook`). At session start it runs in one process with the queue and reader hooks (it never fails the session), starts the background index and prints the rule, about 115 tokens (about 460 bytes). For scale, the same session start also injects a core-document index of up to 2,500 characters and coding rules of up to 6,000 bytes ([`../reference.md`](../reference.md)). A subagent does not get the rule: of 328 that had it in the owner's sessions, none ran `impact` and two ran `find`.

**5. Queries** (`impact`, `file_impact`, `find`).
- `impact <name | path::name>`: definition and subsystem, every direct caller in code and tests (a line a file past 14, up to 80; `--all` for the rest), callers up to two calls away, tests that reach it, documents naming it. A name several symbols share exits with the candidates.
- `impact <document | path::heading | code file>`: what a document names, what links to it, its gone paths; for a code file, who imports it.
- `find "<words>"`: an exact symbol match first, then full-text ranking (SQLite FTS5 with BM25, weighted toward names, then docstrings, then body words and paths). Tests and documents rank below code, two hits per file at most. Non-ASCII words match by prefix, so a Korean word with a particle attached still hits. A document's line shows the sentence that matched (`sentence`), at most 160 characters.
- Under a `find` by words, one `also:` line names up to 12 more files ranked below the 8 places shown, grouped by folder (`by_folder`). An exact name keeps its short answer.
- Every answer is cut at 2,400 characters; the `also:` line comes after the cut.

**6. Edit hook** (`before_edit`, `before_doc_edit`). Before Claude Code runs Edit, the hook finds the innermost symbol the replaced text falls in and prints up to 6 callers and 3 document sections, once per symbol per session. On a document edit it lists gone paths in the new text. An edit with nothing to report prints nothing. A code file changed by a shell command instead of Edit (a script, `sed -i`) gets the same note after the command (`command_notes`). The index keeps a digest of each symbol's own text, so the note names the symbols whose text changed, committed or not, and the ones the command renamed or deleted, with the places that still hold the old name. A change counts when the index has not read it, or when it was made after the session's last check. One check gives at most 6 notes and takes about 5 s; files it did not reach are named and checked after the next command. Not seen: a whole file deleted or moved, and a symbol renamed when the same command also runs `find` or `impact`, since the refreshed index no longer knows the old name. The note on copies compares with the last commit, so it needs git. *Prevents* the failure the rule alone did not: the rule reached every session for 13 days and no session other than the builder's ran `find` or `impact` ([`../history.md`](../history.md)). The note puts callers in front of the agent at the moment it acts. The plugin's `creator`, `grill` and `reconstruction` skills also call it; it works without them.

## 5. How it was designed

- **Sources.** From gortex: exact symbol search with short answers. From graphify: no daemon, document links, community clustering, EXTRACTED/INFERRED marks. Own: concept ranking without a model, and paying only when asked.
- **Not a skill.** Kept out of the skill listing to avoid listing cost and competition with other skills for a call.
- **2026-12-05.** First version and the edit hook.
- **2026-12-18.** Subagents with a shell get the rule; three skills call the graph. Documents became first class (queryable with `impact`, checked on edit, placed in subsystems) after the owner asked whether the graph covers documents. On a large project of theirs it held 2,201 documents and 41,108 sections, but `impact goals.md` was read as a symbol named `md`.
- **Measurement changed the claims.** The first paraphrase score was fitted on its own queries, so a held-out set was written. An early "no better than grep on documents" rested on 5 queries; 40 new ones reversed it. The document ranking was then left alone, because the held-out set had been read.

## 6. Quantitative benchmark

**Read this first.** All results are retrieval (is the defining file at the top of the answer), on one repository, with 5 to 20 queries per set. One query moves a 10-query score by 10 points. Nothing here measures whether an agent edits more safely.

**Arms.** graph.py; graphify 0.9.126 without an LLM; gortex 0.64.12; grep. file@1 means the defining file is first in the answer, file@5 that it is in the first five.

**First run, 2026-12-05.** A copy of this repository (498 files), 10 exact names and 10 paraphrased docstrings, scored at file@5.

| Tool | Exact | Exact median tokens | Paraphrase | Paraphrase median tokens | Index time | Disk |
|---|---|---|---|---|---|---|
| graph.py | 10 of 10 | 132 | 8 of 10 | 300 | 9.9 s | 77 MB |
| gortex | 10 of 10 | 282 | 7 of 10 | 2,558 | 31.9 s | 264 MB and a daemon |
| graphify | 10 of 10 | 1,832 | 4 of 10 | 1,864 | 54.3 s | 18.5 MB |
| grep | 8 of 10 | 305 | 2 of 10 | 416 | | |

graph.py's 8 of 10 on paraphrases is fitted: its ranking weights were tuned on those ten queries.

**Held-out run, 2026-12-18.** 10 code queries written from docstrings of functions sampled at random from files no earlier query used, and 5 document queries whose answer is a spec or plan.

| Tool | Code file@1 | Code file@5 | Docs file@1 | Docs file@5 | Median tokens | Median seconds |
|---|---|---|---|---|---|---|
| graph.py | 8 of 10 | 9 of 10 | 2 of 5 | 3 of 5 | 300 | 0.6 |
| graphify | 3 of 10 | 4 of 10 | 0 of 5 | 0 of 5 | 1,900 | 2.2 |
| grep (query words) | 1 of 10 | 3 of 10 | 1 of 5 | 3 of 5 | 390 | 1.3 |
| gortex | not run: its daemon's socket was refused in this environment | | | | | |

In plain words: the fitted 8 of 10 held on unseen queries, at about a sixth of graphify's median tokens (300 against 1,900).

**Document queries, same day.** 40 queries, each restating a section sampled at random (seed 20261218) across 146 Markdown files. Even ones were kept for tuning, odd ones held out; the ranking was measured on both before any change.

| Tool | Tune file@1 | Tune file@5 | Held-out file@1 | Held-out file@5 | Median tokens |
|---|---|---|---|---|---|
| graph.py | 12 of 20 | 18 of 20 | 10 of 20 | 18 of 20 | 345 |
| grep (query words) | 9 of 20 | 16 of 20 | 8 of 20 | 15 of 20 | 430 |

In plain words: ahead of grep on documents by 2 to 3 queries in 20. The held-out misses are documents about code (a parser plan, a reader design), where the code itself ranks first.

**What it does not show.** Queries are held out from tuning, not from the people who know the code; the files do not say who wrote them, and there is no query set from another repository. gortex is missing from the held-out run. The concept-word grep baseline is weaker than an identifier grep a developer would type; grep on exact names appears only in the first run (8 of 10 at file@5).

## 7. Qualitative differences

From the capability table in [`../benchmark-design.md`](../benchmark-design.md) ("M" means a bench case graded it). The language count here is what graph.py loads: Python plus six tree-sitter grammars.

| Capability | phro graph | graphify | gortex |
|---|---|---|---|
| Languages parsed | 7 | about 40 | 258 languages and file formats, about 31 of them in depth |
| Resolution through a language server | no | no | yes |
| Documents linked to the code they name | yes, M | partial: Markdown headings are nodes; `# WHY:` comments and ADR or RFC citations link to code | partial: files declared as artifacts, and notes tied to symbols |
| Office and pdf files in the graph | yes, through reader, no model | docx, xlsx and pdf with extras; a model reads them | no |
| Images and video | no | yes | no |
| Impact (what a change touches) | yes | yes | yes |
| Writes and refactors code | no | no | yes |
| Visual output | no | yes | no |
| MCP server | no | yes | yes |

Ahead: documents and office files share one graph with code; edges carry a trust mark; no daemon; the always-on cost is one rule. Behind: far fewer languages, no language-server resolution, no refactoring, no images, and no visual output for the model (a board page draws the graph for the user only).

## 8. Limits, and what is not measured or documented

- **Outcome.** No test yet of whether agents with the rule and the edit hook break fewer callers or leave fewer stale documents. This is the main open measurement.
- **Usage.** How many sessions the 13-day finding covered, and whether usage changed after the edit hook, is not documented.
- **Edit hook cost.** Bounded by design (at most 6 callers and 3 sections, once per symbol per session), but how often it fires and how often its INFERRED lines are noise is not measured.
- **Net tokens.** The rule's cost is known (about 115 tokens); tokens saved per session against grep-and-read are not measured.
- **Other repositories.** No numbers on a repository the builder did not write, on JavaScript, TypeScript or Go code, or at ten times the size.
- **Resolution.** Calls through variables of unknown type become INFERRED name matches, or nothing past three candidates. Generated code is indexed unless minified or over 1.5 MB.
- **Subsystem labels.** Labels come from folder and file names and can mislead: in the sample above, `graph.py` sits in a subsystem labelled `scripts/reader (__init__)`, because it calls the reader to convert office files; the label names the folder most of the group's code lives in. Test files are left out of the name since 2026-12-21, after they once gave a code group the label `tests (test_reader_gate)`. Whether subsystems help the agent is not measured.
- **Office and pdf.** On a real project with 372 office and pdf files, four runs of the background index converted 338. Only 5 of them name a code file, 15 links in all: real contracts, reports and standards speak of the product, not of its functions, so names alone tie few of them to code.
- **Privacy.** The script makes no network calls. The index stores symbol names, docstrings, up to 80 body identifiers per symbol and section text in the user's cache; on SQLite 3.43 or newer the full-text table keeps no copy of the text. Secrets written into indexed files would be indexed.
- **Ranking stability.** The BM25 weights are fixed in code; there is no documented process for checking that a re-tune keeps the held-out scores.
- **MCP and platforms.** Why there is no MCP server is not documented. Fixes in the history cover Windows and Linux; a test matrix across platforms is not documented.

# Document reader

A Read hook that converts office, Hangul, legacy and e-book files to Markdown on the local machine. A Claude Code agent can then read them with tables and structure intact, usually with fewer tokens.

**In one minute**
- The agent calls `Read` on a `.hwp`, `.docx`, `.xls`, `.pdf` or one of 114 extensions. A hook converts the file, caches the result and points the Read at the Markdown. Nobody has to call anything by hand.
- It reads only. Editing and creating office files stays with Claude's built-in document skills, and every converted Read names the right one.
- On a corpus of 338 public and real files, 311 convert. On 13 generated test files (one per format, content known), fidelity averages 0.92 against 0.83 for the best other route per format.
- Costs: one Python start per Read (84 ms median), nothing else in a session that reads no document. It installs nothing without the user's yes.

## Install and requirements

- The reader is part of the phro-project plugin: `claude plugin marketplace add ThatsHoon/phro-project`, then `claude plugin install phro-project@phro-project` ([README](../../README.md)). It needs Claude Code and Python 3. The code uses `X | None` annotations, so in practice that means Python 3.10 or later.
- Every built format runs on the Python standard library alone, on Windows, macOS and Linux.
- Optional extras, never installed without asking: pypdfium2 for better pdf tables, scans and forms (`read.py setup`, a pinned 4.2 MB download into a plugin-managed venv), and an image venv that draws metafile pictures on macOS and Linux (`read.py setup --for image`). Windows draws them with the system's GDI+.
- OCR uses Windows OCR or a Tesseract already on the machine. Nothing is installed for it.
- A zip of documents on disk: `read.py fetch <zip>` unpacks it to the cache and converts each file.
- To turn the reader off for chosen extensions, set `PHRO_READER_OFF=pdf,docx`. Those files go back to Claude's own Read.

## 1. The problem

Claude Code's `Read` tool handles text, images and pdf. Other documents fail in three ways:

1. **They cannot be read.** hwp, doc, xls, ppt, Visio, Access or Project files come back as binary. An agent with only a web fetch tool once wrote off a zip of hwp files as unreadable.
2. **They are read without their structure.** Merged cells, tracked changes, speaker notes, comments, charts and diagrams get lost, or a table falls apart into loose lines.
3. **They cost too many tokens.** `Read` sends each pdf page as an image plus a text layer, about 2,600 tokens for a text page.

### What the agent gets instead

A Hangul (hwpx) table with a cell merged down two rows comes out like this. The table was built with the test helpers in [`tests/test_reader_hwpx.py`](../../tests/test_reader_hwpx.py) and the output was captured from the reader:

```
Item|Q1|Q2
-|-|-
Sales|120|135
||98|101|

Merged: A2:A3
```

The merged value is written once, the covered cell is left empty, and the `Merged:` line names the span. Rows lose their outer pipes, which cut sheet tokens by 13.6%. The one exception is a row that starts with an empty cell, which keeps them so it still parses. Claude's own Read cannot open the same `.hwpx`, which is a zip archive. Other output rules: each pdf page starts with `## Page N`, connected shapes become a Mermaid flowchart, and hidden sheets, slides and text are left out and counted (`read.py convert <file> --hidden` shows them).

## 2. Terms

- **PreToolUse hook:** a command Claude Code runs just before a tool call. It can allow the call, deny it with a reason, or rewrite its input.
- **Pick:** for each format, the route that scored best in the November bench. The bench tried about eleven document engines plus Claude's own Read.
- **Fidelity:** 0 to 1, how much of a document's text, tables and structure survives. On generated files it is measured against the known content. On public and real files it is measured against what the other engines agree on.
- **Calibrated tokens:** token estimates calibrated against real Claude runs on Korean and English text, tables, images and scanned pages.
- **Document model:** the one intermediate form (headings, paragraphs, tables, cells, hidden runs, insertions) that every parser produces and one renderer turns into Markdown.
- **dochan, kordoc, xberg, docling, anydoc:** open-source document converters whose code the reader ports in part.

## 3. Workflow at a glance

```mermaid
flowchart TD
    A[Agent calls Read] --> P1
    P1{"1 Fast path<br/>document extension?"} -- no --> Z[Read runs unchanged]
    P1 -- yes --> P2{"2 Gate<br/>a real document file?"}
    P2 -- "plain text, look-alike,<br/>or PHRO_READER_OFF" --> Z
    P2 -- "over 512 MiB,<br/>or timed out before" --> D[Deny: reason + next step]
    P2 -- yes --> P3{"3 Cache hit?"}
    P3 -- yes --> R[Allow: Read rewritten to out.md,<br/>plus one context line]
    P3 -- no --> B{"5 At least 5 s left<br/>of the 55 s hook budget?"}
    B -- no --> D
    B -- yes --> P4["4 Convert in a child process<br/>parser -> document model -> renderer<br/>45 s, partial result if cut"]
    P4 -- ok --> S[Store out.md, assets, meta.json] --> R
    P4 -- "fails, not pdf" --> D
    P4 -- "fails, pdf" --> C[Claude's own Read takes the pdf]
    U["7 read.py fetch url"] --> V[Download, unzip flat,<br/>convert each file] --> W[Print Markdown paths] --> A
```

The numbers match the parts below. Part 6 is the allow or deny reply. A run by hand after a cut, and the 15-minute background run the reader then offers, sit outside the hook and are left out of the chart.

## 4. Part by part

**1 Hook wiring and fast path** ([`read.py`](../../scripts/read.py#L123), [`hooks.json`](../../hooks/hooks.json)). `read.py hook` runs on every `Read`. Before importing anything heavy it finds `file_path` in the event and checks the extension against a data-only table ([`exts.py`](../../scripts/reader/exts.py)). For anything else it exits at once: 84 ms median over 20 runs. *Prevents:* a slow hook on every code file the agent opens.

**2 Gate** ([`gate.py`](../../scripts/reader/gate.py#L791)). The gate resolves the path and lets through files that only carry a document extension: plain text, a `.key` that is a crypto key, a `.vst` that is a Targa image. It denies files over 512 MiB and files whose conversion already timed out once. *Prevents:* binary bytes reaching the model, and the same hang happening twice.

**3 Cache** ([`cache.py`](../../scripts/reader/cache.py#L155)). The key hashes the document's bytes, the reader's version, a digest of the reader's own source, and the pdf, picture and OCR engines in use. Editing the file, updating the reader or installing an OCR engine forces a fresh conversion, so nothing goes stale. A hit needs no conversion and no budget check. *Prevents:* converting the same file twice and serving output from old code.

**4 Convert** ([`__init__.py`](../../scripts/reader/__init__.py#L47), [`markdown.py`](../../scripts/reader/markdown.py#L1453)). The conversion runs in a child process, so a crash cannot take the hook down. It refuses files that wear a document extension but are something else by their first bytes (SQLite caches, JPEGs, executables, Office lock files). It then calls the parser for the extension. 31 parser modules cover the 114 extensions:

| Family | What the agent gets |
|---|---|
| Hangul: hwp (HWP 5 and 3.x), hwpx, hml | Text, tables, notes, equations as TeX, charts. An equation is read by the rules Hancom prints it by (`4^n-1` is 4^(n-1)), a note keeps the letter of its number (`[^문1]`), and a master page's text joins the headers. A caption prints its object's number, and Hancom's private symbols and overlapped characters are written as what they print (`☑`, `[10]`). Distribution documents are decrypted with the key the file carries. Password and DRM files are denied. |
| Office: docx, pptx, xlsx and variants, plus legacy doc, xls, ppt, xlsb | Tracked changes, comments, speaker notes, equations as TeX, SmartArt text, embedded charts. A cell shows its cached value. |
| pdf | Text per page from a standard-library parser, or pypdfium2 when installed. Scanned pages go through OCR (below). |
| Long tail: OpenDocument, Visio, Access, Publisher, Project, WordPerfect, iWork, DjVu, mail stores, e-books | Access gives schemas and saved SQL, never run. Project gives tasks, resources and calendars. Visio and other connected shapes become Mermaid. |
| Pictures: WMF, EMF, PICT, WPG, TIFF | A PNG plus the text inside the picture |

A table inside a cell stays short (`a / b ; c / d`) while its cells stand in the first columns. When a blank or merged cell would move a value to another column, it is written as a table.

Every parser returns the same document model, and one renderer writes all the Markdown. Table shape, merge notation and hidden-content markers therefore live in one place.

**OCR** ([`ocr_probe.py`](../../scripts/reader/ocr_probe.py), [`ocr.py`](../../scripts/reader/ocr.py)). The probe looks for Windows OCR, called in-process through ctypes, and for a Tesseract on the absolute entries of PATH or named by `PHRO_READER_TESSERACT`. It only checks files and never starts the engines. If either engine is present, OCR runs while a pdf or picture file is parsed, and while the renderer handles a raster picture inside any other document ([`__init__.py`](../../scripts/reader/__init__.py#L132)). The result for each page is graded *trusted* (text only), *area* (text plus a crop of the doubtful box) or *doubtful* (text plus the page image). If no engine is present, a scanned page is linked as an image for Claude to look at.

**5 Time budgets** ([`limits.py`](../../scripts/reader/limits.py#L11)). Every stage has a ceiling, so a hard file cannot freeze the agent.

| Stage | Limit | When it runs out |
|---|---|---|
| Hook | 55 s, under the 60 s timeout in `hooks.json` | With less than 5 s left, deny instead of starting a conversion |
| Conversion | 45 s | Parsers stop at 80% of the time given (36 s) and the renderer at 91% (41 s); a run given longer reads longer, pdf and DjVu pages included. The partial result says it was cut and gives the command that reads the rest. |
| Run by hand | 110 s, or `--seconds N` | The reader offers a 15-minute background run |
| Size | 512 MiB in, 20 MB out | Deny, with a suggestion to ask for a smaller file |
| Read size | 20,000 tokens a Read | The Read gets a line limit and is told the offset to continue from |

**6 Reply** ([`gate.py`](../../scripts/reader/gate.py#L258)). On success the hook rewrites the Read to `out.md`. A context line, capped near 600 characters, says the view is read-only, names the skill for editing (`anthropic-skills:docx`, `:pptx`, `:xlsx`, `:pdf`), and lists what was cut, left unread or possibly garbled. On failure the hook denies with one reason and one next step: retry by hand, ask for an unprotected copy, or use a named skill. A pdf that fails goes to Claude's own Read instead.

**Search** ([`grep.py`](../../scripts/reader/grep.py)). `read.py grep "<regex>" <file or folder>` searches the converted text of any format and prints page or section, line and sentence. *Prevents:* a new unzip-and-regex script for every question about a document; in one month of real sessions 244 commands opened documents that way against 60 Reads, and 138 of them were searches.

**What changed** ([`changes.py`](../../scripts/reader/changes.py)). `read.py diff <old> <new>` compares two documents of any format through their converted text: under each heading, the changed lines with the words marked (`[-100-]{+200+}`), the added, the removed and the moved ones, each with its line for Read. With one file, the older side is the version in git (`--rev` picks one), else the text kept from the last time it was read (`--last`). When a document says otherwise than at its last Read, the Read's own note says so and gives the command. *Prevents:* reading a revised document whole again to find three changed numbers.

**OCR pace** ([`ocr_room.py`](../../scripts/reader/ocr_room.py)). Pages are read by 4 workers. More are let in, up to 16, while a quarter of the cores stand idle and memory is free; fewer when memory is short, down to one. The load is looked at again as pages finish, so the pace follows what else the PC is doing.

**Refused reads** ([`gate.py`](../../scripts/reader/gate.py), `refused`). Claude Code turns down a Read of docx, xlsx, pptx, odt, epub and other formats on its own binary list before a `PreToolUse` hook can act. A `PostToolBatch` hook sees the refusal, converts the file and names the Markdown to Read. *Prevents:* the automatic path being dead for exactly the most common office formats, as it was until this was found by running it.

**Shell hint** ([`shell.py`](../../scripts/reader/shell.py)). When a `Bash` or `PowerShell` command opens a document with its own code, the hook adds one line, once a session per document: where the converted text is, or the command that converts it. The command runs as written. *Prevents:* the agent parsing the same file by hand again and again; replayed on 57,054 past commands of one project, the hook would have spoken 56 times and left 131 commands that write a document alone.

**7 fetch** ([`read.py`](../../scripts/read.py#L381)). `read.py fetch <url>` downloads up to 200 MB into a cache folder named by the URL's hash. It unpacks a zip flat, so no member path can leave the folder, and reads Korean zip names as cp949. Each file converts in its own process. The hook tells every session, and every subagent that can fetch or run a shell, to use `fetch` before calling a web document unreadable.

## 5. Design decisions

| Decision | Evidence | Cost |
|---|---|---|
| Rebuild per format rather than wrap one engine | In the November bench no engine won any format on every axis | A large codebase: 111 reader test files keep it honest |
| Port permissive code, read GPL code only for knowledge | MIT, BSD, Apache and MPL ports are credited file by file in [THIRD_PARTY_NOTICES.md](../../THIRD_PARTY_NOTICES.md). The one LGPL port, of MPXJ's Project reader, is four files that keep their LGPL-2.1 notice and ship as replaceable Python source. | Each port is pinned to a commit and needs its own upkeep |
| pdf as text, not page images | On 26 files, text cost about 41% of Claude's image-plus-text read (560,869 against 1,377,072 calibrated tokens) | Dense English pages gain almost nothing |
| Diagrams as Mermaid | A published flowchart benchmark scored one model 76.61 from the image and 82.04 from Mermaid text | Loose connector ends are placed by position and marked as inferred |
| Drop the standard-library-only rule (2026-11-14) | The bar became tokens, compute and model understanding | Optional venvs, installed only on a yes |

The success bar for each format was fidelity no lower than the pick's minus 0.01, and tokens no higher than the pick's plus 5%. The full record is in [history.md](../history.md).

## 6. Quantitative benchmark

**Larger corpus first.** Over 338 public and real documents, 311 convert. Of the other 27, 7 files are no longer on the machine, one is an encrypted IRM pdf (rights-managed, refused as intended), and the rest are password-protected or near-empty test files, refused or empty by design. A per-extension run on that corpus compared the reader with the pick. Fidelity there is agreement with the other engines, because public files have no answer key ([reference.md](../reference.md#document-reader)):

| Extension | Reader | Pick | Verdict against the bar |
|---|---|---|---|
| docx | 0.832 | 0.625 | pass |
| pptx | 0.861 | 0.680 | pass |
| xlsx | 0.714 | 0.705 | pass |
| xlsm | 0.841 | 0.687 | pass |
| pages | 0.846 | 0.446 | pass |
| pdf | 0.916 | 0.839 | miss: ten blank test pages give nothing |
| azw3 | 0.930 | 0.868 | miss on tokens only (pictures) |
| hwp | 0.695 | 0.706 | miss: list items in cells are kept as items, while two peers join them |
| ods | 0.868 | 1.000 | miss: peer agreement on one public file |

In that run 11 extensions passed, 16 missed (most on tokens only, from pictures the pick drops), and 3 had no other engine to compare.

**Generated files, known content.** One generated document per format, 13 formats, run on 2026-12-18 ([benchmark.md](../benchmark.md#reader)). That is 13 documents in all, so treat the 0.92 against 0.83 average as an indication, not a confidence interval.

| Format | Pick | Pick fidelity | Pick tokens | Reader fidelity | Reader tokens |
|---|---|---|---|---|---|
| docx | Claude's docx skill | 0.71 | 837 | 0.97 | 1,806 |
| doc | dochan | 0.87 | 1,732 | 0.97 | 1,822 |
| rtf | Claude's docx skill | 0.95 | 2,056 | 0.97 | 2,109 |
| hwpx | dochan | 0.94 | 1,874 | 0.94 | 1,834 |
| odt | LibreOffice, then dochan | 0.95 | 1,839 | 0.97 | 1,808 |
| pptx | Claude's pptx skill | 0.83 | 572 | 0.92 | 1,395 |
| ppt | dochan | 0.83 | 1,315 | 0.85 | 1,406 |
| odp | xberg | 0.74 | 994 | 0.85 | 1,395 |
| xlsx, xlsm, xls | Claude's xlsx skill, xberg | 1.00 | 127,500 | 1.00 | 84,611 |
| pdf (text pages) | Claude's Read | 0.68 | 4,384 | 0.92 | 1,809 |
| epub | docling | 0.76 | 869 | 0.89 | 1,639 |
| mobi | calibre, then docling | 0.75 | 975 | 0.86 | 1,785 |
| azw3 | calibre, then docling | 0.76 | 1,074 | 0.89 | 1,755 |

**Why these picks.** Each pick is simply the top scorer for its format in the November bench. Where the pick is a Claude skill, the bench used that skill's own reading route, which is what an agent without the reader would run. The xlsx skill's route, for example, is markitdown. The writing tools were not used. pdf is compared with Claude's Read because that is the default an agent gets.

**What the numbers show.** Reader fidelity is at or above the pick on all 13 generated formats, and equal on hwpx. Sheets use 34% fewer tokens and text pdf pages 59% fewer. The benchmark also found a real bug: a floating picture in rtf had never been read, and fixing it raised rtf fidelity from 0.87 to 0.97.

**What they do not show.** docx, pptx and e-books cost more tokens than the pick, 1.6 to 1.9 times on e-books, because the reader keeps pictures (640 tokens for the book's one picture) and structure that the pick drops. The pick's side does not count the skill's SKILL.md, which loads once a session. The merged-cell table scores below 1 on docx, doc, odt and rtf without losing text: the answer key repeats a merged value in every covered cell. Two scorer faults were fixed before these numbers, and both involved the table style the reader writes: tables without outer pipes were not parsed, and the token counter priced them as prose. The scorer and its weights live outside the repository, because the corpus holds real documents.

## 7. Qualitative differences

From [benchmark-design.md](../benchmark-design.md#reader). `M` means a bench case graded it. The docling column comes from its documentation, not from a run.

| Capability | phro reader | Anthropic docx, pptx, xlsx, pdf skills | docling |
|---|---|---|---|
| Reads docx, pptx, xlsx, pdf | yes, M | yes | yes |
| Writes, edits, fills forms, merges | no | yes | no |
| HWP and HWPX | yes, M | no | no |
| Legacy and long-tail formats (doc, epub, mobi) | yes, M | partial | partial |
| Tracked changes | reads | writes redlines | no |
| Images through OCR | yes, when Windows OCR or Tesseract is present; not measured | partial | yes |
| Starts on its own when a file is opened | yes, by hook | model chooses the skill | no |
| Output size control | yes | no | no |

The OCR row follows the code (part 4). The table in benchmark-design.md still says "no" there and needs the same fix.

## 8. Security and privacy

- **Malformed input:** zip members are capped at 1 GiB in total and at a 200:1 expansion ratio for members over 1 MiB. Nesting depth, compound-file streams, records and sheet cells all have caps. Each conversion runs in its own process under a deadline.
- **Active content:** nothing in a document runs. VBA and other script source go to an asset file, not the main text. Access queries are shown, not executed. pdfium has no JavaScript engine.
- **Prompt injection:** hidden text, sheets and slides are left out and counted. Visible text reaches the agent as written; lines that give an AI orders are named in the Read's context as the document's words, not removed.
- **Cache:** the converted text is stored in plain form under `%LOCALAPPDATA%\phro-project\reader\` on Windows and `~/.cache/phro-project/reader/` elsewhere. Entries unused for 30 days are pruned, at most once a day. There is no encryption.
- **fetch:** the code applies no host or scheme filter to the URL. It sends a fixed generic User-Agent and caps the download at 200 MB.

## 9. Limits and what is not measured

- **No model-driven comparison.** Nobody has measured how well an agent answers questions about a document read through this reader versus the Anthropic skills. A proposed run (2 arms × 20 files, about $8 at API prices) has not happened.
- **Small generated sample:** one file per format. Sheets sit at 1.00 on both sides, which decides nothing.
- **Coverage:** about 30 of the 114 extensions have a bench line. The rest rest on the unit tests and the corpus rounds.
- **Not documented:** a comparison with pandoc; the fidelity weights; reader quality without OCR on macOS and Linux; OCR accuracy; the 84 ms fast path under slow antivirus scanning; an option to drop e-book pictures (none exists; `PHRO_READER_OFF` works per extension only).
- **Not read:** DRM Kindle books, KFX and Topaz; iWork bundles saved as folders; Project views and time-phased data; DjVu scans without a text layer. Protected files of any format: no password is tried and DRM is not removed. What is planned for these is in section 10.
- **OCR pace:** on a 14-core laptop with other programs running, letting in more than 4 workers was as fast as 4 (16 to 17 s against 14 to 18 s for the same 8 pages). A gain on a larger or idle PC has not been measured.
- **Private corpus:** a round over about 13,000 private documents moved 55 files from unsupported to ok and 32 from damaged to ok. The total failure count is not given, and those files cannot be shared to rerun.

## 10. Future work: what it cannot read yet

| What | Today | What it needs |
|---|---|---|
| `.cell` and `.show` in Hancom's own binary layout | Refused; ones saved in Microsoft's formats are read | Real sample files, then the record layout worked out from them |
| DjVu scans without a text layer | The page is counted as having no text | A decoder for the page image (JB2 and IW44), then the OCR that pdf scans already go through |
| iWork documents saved as a folder | Only the single-file form is read | The folder taken as one document by the hook, which today is given files alone |
| Files locked by a password or DRM | Refused with the reason | For a password: a way for the user to give it that keeps it out of the chat and the logs. DRM is not removed, by choice |

Read, but checked too little:

- **macOS and Linux:** the code has branches for both and the tests cover them with stand-ins; no run on a real machine.
- **`oxps` and `djvu`:** only a few documents in the corpus.
- **Macros in `.ppt`:** read, and tested on generated files; no presentation with macros is in the corpus.
- **PDF tables:** one-row boxes are written as text or headings, not as tables; see [benchmark.md](../benchmark.md).

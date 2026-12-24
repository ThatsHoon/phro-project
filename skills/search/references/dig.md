# dig

Catch up on a field, from generic words down to its original sources. Two things carry the mode: originals are archived, never summarized, and the stop is set by evidence, not by confidence.

- No summaries: the user reads the originals; the agent points at them and adds, under each quote, only how its source got there.
- With two plausible directions, branch and compare instead of committing to one.
- Chain when words fail: follow references and citations instead of describing the subject.

Why each holds: `references/theory.md`.

## Before round 0

- The confirmed brief heads `map.md` with 3 to 6 required claims (`references/intake.md`, section 7).
- Budget: round 0 and up to 4 rounds, 2 searchers per round plus round 1's disconfirm searcher, a support reader per support pass; ceiling 11 searcher calls.

## Round 0: map

- Spawn 2 searchers with different methods in one turn (brief: `references/briefs.md`). Default split: term search, and canonical surveys and textbooks. When the brief's scope adds the user's language (a topic specific to its region): English and that language.
- In the same turn run `indexes.py "<query>" ... --topic <topic>` with 3 to 6 queries: the field's term, a synonym, the core component, and 1 or 2 in the user's language whatever the scope (they cost no searcher). One web engine and one paper index each hold part of a field, and its core is often a dataset, a tool or a curated list rather than a paper. Rows that fit the brief join `map.md` by kind, each ending in (unverified). Log the queries, rows kept per kind and every FAIL line. It is not a searcher: leave it out of the saturation count, though what it found counts as known.
- When both have reported, add their terms, people, venues and sources to `map.md`, each line ending in (unverified); move their "not searched" items to Next leads. Log per searcher what was asked, what came back, and how many pages it opened.
- Seed from earlier topics in two steps, since a Sources row rarely repeats the field terms: Grep the topic root for the topics whose `map.md` matches (case-insensitive, the field terms joined with `|`, glob `*/map.md`, files only), leave out the current topic, then read the Sources rows of those maps. Show those rows at the checkpoint, each as "from earlier topic <topic>"; only those the user keeps enter `map.md`, marked the same way, and the searchers' known list. A seeded row is never used unseen: with no user to answer, log the rows and leave them out.
- Venues are found, not taken from a list: the brief asks where the field's experts write and where its canonical material is published. Log how many items each venue produced.
- Checkpoint: show the map (terms, people, venues) and the two directions; confirm the direction and the required claims in one round. Skip it when there is no user to answer, or when the brief was formalized and round 0 changed neither the directions nor the claims; log the skip and why.

## Rounds 1 to 4: follow

Pick leads with a strong scent: named again and again, surveys and textbooks, cited as canonical, recommended by several practitioners. Six moves, the same for papers and for personal posts:

| Move | Papers | Personal posts | Tools |
|---|---|---|---|
| backward | references | links in the post, "based on X's article" | `chain.py refs`, grep the downloaded text |
| forward | citing works, most cited first | posts that cite or introduce it | `chain.py cites` (`--sort recent` for the newest), a searcher |
| author | the author's other papers | the author's archive, post list, channel | `chain.py author`, a searcher |
| venue | the core conference or journal | tags, forums, curated lists | a searcher |
| neighbors | same issue, same list, related works | related posts, same tag, same playlist | `chain.py related <W id>`, a searcher |
| re-search | new terms from the map | the same, slang and abbreviations too | a searcher |

- In fields without papers the knowledge sits in practitioners' own records: do not restrict the dig to authoritative venues.
- Papers go by DOI: a DOI or id lookup costs nothing, while a title or name search, and each `chain.py topic` list, costs 10 of the about 1,000 daily credits OpenAlex gives without a key. Check `chain.py find` title candidates by year, title, type and venue before using one; a title can match a commentary or another record. A work flagged retracted never backs a required claim. For a preprint, look for its published version (`chain.py oa` lists it when OpenAlex merged the records, else `chain.py find` on the title, checking type and venue) and quote that version when it exists. A fetch marked unchecked could not ask OpenAlex: run `chain.py find` on its DOI before it backs a claim.
- OpenAlex lags: for a work under about a year old, 0 refs and 0 cites mean unknown, not none. Backward: grep the reference section of the downloaded text. Forward: a searcher looks for works citing the title.
- Two plausible directions: two searchers on two hypotheses in one turn; compare when both return, then continue.
- Disconfirm: when a required claim asks how well a method works or where it fails, spawn one disconfirm searcher in round 1, in the same turn as the round's other searchers, on the work or claim the answer rests on (the disconfirm method in `references/briefs.md`). Once per dig.
- A standard, specification or RFC behind a required claim follows the Standards section of `references/report.md`.
- Download hits with `fetch.py <topic>/sources <name> <url>`, passing a paper's DOI (an arXiv paper's published version too, once `chain.py find` shows one: the DOI reads that version first, so nothing is fetched and located twice), or `--title "<the work's title>"` with a plain URL: a link often serves another work than the one named, and the name is only what you expect. A copy marked `abstract-only` or `landing-page` is not the work yet; when a better copy turns up, `--replace` swaps it in under the same name. A free page that failed on a bot check or a 403 and would back a required claim goes to the user once per round, as one list (name, URL, the claim it matters for); each file they save comes in with `fetch.py <topic>/sources <name> <file> --from <URL or DOI>`. With no user to answer, the list goes to the delivery's walled items. Before reporting a canonical work as unreached, look for another legal copy: `chain.py oa <DOI>`, the author's or lab's page, a technical report, an institutional repository, a curated site.
- Locate: grep the downloaded text for each required claim's passage (`grep -a -n -i "<words>" <topic>/sources/<file>`, then read a few lines around it; cut the output of a `.md` copy, where a paragraph is one line) and write `file:line` plus a short quote on the claim line in `map.md`. A PDF's `.txt` copy is in reading order, which joins a word split at a line end and so also drops the hyphen of a compound split there; check the `.layout.txt` copy when a hyphen matters, and quote a table from it, since it keeps the rows. The quote matters: a line number alone is hard to find.

## End of each round (the main session decides)

Round 0 only builds the map. A round counts once leads were downloaded and at least one backward, forward or author move was made (in a field without papers, following a downloaded post's links backward counts). A round where the searchers came back empty-handed and the main session searched itself still counts, but its saturation is not counted. Empty-handed means none of the pages a searcher named turned out to be a hit once downloaded.

Ledger: a required claim worded as a question cannot be rated full, so once a passage answers it, write the answer the sources give as the claim's text and rate that. An answer in several parts is lettered, (a), (b), and each part goes to the support pass with its own quote: no single passage states the whole, so the claim is full when every part is. After each round, log one line per required claim: what is located, what is still missing (cut down to the part no quote covers yet), and the angles tried for it (method and terms). The next round's leads come from the missing parts, and a claim with nothing missing gets no more searches. "Is it covered" and "would another round help" are two questions: answer both.

Stop when one of these holds, and log which:
1. Every required claim has a source location (file:line and a short quote) that the support pass rated full. Run the support pass (`references/briefs.md`) once every claim is located; a claim rated below full keeps the dig going, and the quotes later located for it get another pass.
2. Saturation: 70 percent or more of the people and sources the searchers named this round were already in `map.md`, and few new terms appeared. Log the numbers ("11 of 14 already known"). The measure is against the map, not between searchers, so searchers sent on moves from different leads count too; hypothesis branches and the disconfirm searcher overlap little by design, so judge each by its own claims and leave it out of the count. "Known" includes what the main session found itself, and the searchers get the same known list.
3. Four rounds done: list the claims not reached and why.
4. Wall: the originals for the remaining claims are all behind logins or paywalls, with nothing left in front of the wall. A partial claim counts when its missing part is walled. Free pages blocked only by bot checks go to the user's browser first.
5. Gap: every claim still missing something was searched from two different angles in two rounds, and neither round cut its missing part down. List each as a gap with the angles tried; a third angle rarely pays.
6. Budget: a time or count limit agreed in the brief came first. Say how far each measure got (claims sourced, saturation numbers); never pretend a measure was met.

Never stop before round 1 is done, even when round 0 seems to cover every claim: stopping early and missing is the other typical error of search agents. When not stopping, write 2 to 4 leads for the next round to `log.md` first.

## Canonical audit

Once a stop holds, run `chain.py cocited <topic_dir>`: the works and the links that the archived sources themselves cite most, each marked `in` or `missing`. It needs no field terms, so it also holds in a new field and in one without papers. Mark each row in the log as core (a baseline the sources compare against, a dataset or tool they use, a method they build on, or a number the required claims lean on), background (broad history, general related work) or out of scope, with a one-line reason; a missing core row goes to Next leads. Log "audit core: k of n" and "audit background: k of n" for the works and "links: k of n" for the LINK rows (k in the map) as the run's recall estimate; the core count is the one that matters. With fewer than 5 sources resolved, log "audit: too few sources" for the works instead.

- Audit round: when 2 or more core rows are missing, run one more round on them, once, even after four rounds: download each and locate the required claims in them; send searchers for what a download cannot reach only while calls remain under the Budget line's ceiling. Then audit again and log both counts.
- A dataset, benchmark, tool or model that `map.md` names under Terms but not under Sources is a core row too when the claims lean on it: its own page (the dataset's, the repository's, the model card) is the original, and a paper that used it is not.
- In a field with papers, `chain.py topic <confirmed terms>` (`--since <year>` for recent work) lists more leads. It is no recall estimate: its terms also match works outside the field.

## Evidence page

1. Whatever the stop, first run the support pass on every located quote not yet rated, so each quote on the page carries its rating. Then write `extracts.json` (`references/formats.md`): one entry per required claim with excerpts copied verbatim from the sources, each with its support rating, qualifier and gist, translations for quotes in other languages, marks, disagreements side by side, and what was not reached. The agent writes only headings, statuses, one-line notes and translations; a gist is the support reader's line, translated.
2. Run `report.py <topic_dir>`. Fix each MISMATCH by copying the source text exactly, never by editing the source or loosening the quote into a paraphrase. Auto-caption errors stay as they are. Two sources on a `COPY` line hold the same text and count as one wherever the answer says how many agree.
3. `report.py <topic_dir> --check` passes before delivery.

## Deliver

1. The stop reason (one of the six).
2. Per required claim, its source location (`sources/<file>` and line), one or two lines each.
3. What was not reached.
4. The evidence page path first (`report.html`), then 2 to 4 originals to read, each with where to read in it.
5. Important items behind walls: URL and why it matters.
6. Process problems noticed (tool failures, searchers overstepping their brief).
7. When the map has venues with feeds, a one-line offer to watch them, worded as a statement: the feedback question is the reply's only question.
8. The feedback question.

No summary or explanation unless the user asks.

## Limits

- At most 2 searchers at once, plus round 1's disconfirm searcher: saturation is counted between two methods, and more searchers cost more and blur the overlap.
- Copies in `sources/` are for local reading only; reports quote briefly and link.

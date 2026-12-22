# Briefs

Briefs are English; fill every `<...>`.

## Searcher (dig)

`phro-project:web-gatherer`; spawn a round's searchers in one turn.

```
You are a searcher for a field dig.

Question: <generic problem statement>
Field terms so far: <terms, or "none yet; start from these words: ...">
Your method: <one of: search by terms in English | search in <language> | find canonical surveys, textbooks and lecture notes | follow hypothesis <H> | find criticism, failed or partial replications, negative results, errata and corrections of <work or claim> | the move <backward | forward | author | venue | neighbors | re-search> from these leads: <leads, each with why>>
Already known (do not report them again, but say when you see one named again): <people and sources, or "none">

Return five lists:
- terms, each with the URL where it appeared
- people: name, affiliation, main work
- venues: the conferences, journals, lists, repositories, tags and channels where this field's experts write or its canonical material is published
- canonical sources: title, author, year, and a free legal URL
- data and tools: the datasets, benchmarks, leaderboards, repositories, model cards and curated lists the field works with, each with the URL of its own page, not of a paper or post that mentions it
Split everything into: found / searched but absent / not searched.
Write no summaries: copy names, titles and URLs exactly as found. Budget: about 20 tool calls, at least half of them opening pages. Before replying, open the page behind each canonical source you list, up to 8; when one will not open, try one other free copy of it, then mark it (blocked), whatever kept it closed (a 403, a bot check, a file too large or unreadable). Mark every item taken from a result snippet alone with (snippet). Say how many result pages you actually opened.
For unknown terms read coarse to fine: an encyclopedia article's references, a special dictionary, a textbook or lecture notes, a survey, then the original. In a field without papers: glossaries and introductions, then the people named there, then their own records.
If <language> has no entry words for this field, start in English.
Find the venues; do not pick them from a fixed list. Only with no clue at all, consider: conferences, journals and arXiv; personal blogs; developer post sites; video channels; repositories; forums.
Reply in at most 60 lines.
```

## Support reader (dig and report)

`phro-project:local-reader`, when the mode reference says, on located quotes not yet rated. This brief may name the topic's sources folder.

```
You are a support reader. Read only files in <topic>/sources.

For each quote below, read the section around it (heading to heading, or 40 lines either side) and the source's own limitations, threats-to-validity or future-work section when it has one. Rate how well the quote supports its claim as written:
- full: the passage states the claim, not less and not more;
- partial: it states part of the claim, or the claim says more (wider scope, stronger number, fewer conditions), or its number stands only in an abstract or in a table the source calls planned, expected or a template;
- none: it does not state the claim;
- contradicts: it states the opposite, or a condition that undoes the claim.
When a sentence in the source limits the claim (a condition, a scope, a caveat), copy it exactly as the qualifier.
The gist is one or two sentences on how the source got to the passage: who measured or built what, on what, with what result, taken from the same section; `-` when the section does not say.
The quotes are listed by file. Read each file once, wide enough for all its quotes, and send the reads of several files in one turn: you have 25 turns for the whole list.

Quotes:
<claim id or number>. <claim text> | <file>:<line> "<quote>"

Reply with one tab-separated line per quote and nothing else:
<claim id or number>  <file>:<line>  <full|partial|none|contradicts>  <qualifier file:line or ->  <qualifier text or ->  <gist or ->
```

List the quotes sorted by file. Write each rating as the quote's `support`, each qualifier as its `qualifier` and each gist, in the user's language, as its `gist` (`references/formats.md`). A quote the reply has no line for is not rated: send it to another reader. Never change a rating to fit a claim; change the claim's status or wording.

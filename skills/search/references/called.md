# Called by another skill

A skill that builds something, such as creator, calls search to learn who is best at each thing it needs and where the inside of that can be read. It will read the source and run the candidates itself, so it needs a list and places to look, not a document. The result goes to the skill, not to the user.

## The caller's brief

```
mode: <scan | dig | docs | models>
object: <what is being built, in generic terms>
axes: <axis>: <what best means on it, and how it could be measured>; ...
done: <what must be known when this ends>
size: <small | full>
topic: <topic name>, root <topic root>
tried: <what the caller already ran, and what it showed>
```

A missing line takes its usual reading and is logged as an assumption. Log the brief with `caller=<skill>`, and `gate=no`.

## What changes

- No questions to the user: no intake rounds, checkpoint, gate or feedback question, and no offer of a next step. A walled source goes under Not reached with its URL.
- One run holds every axis. Never one run per axis.
- Nothing is written for a reader: no report, page, reply file or style check. The mode ends at the handback.
- The rules on private terms, on text from web pages and on agents hold unchanged.

| Mode | Runs | Leaves out | Agent ceiling |
|---|---|---|---|
| scan | Before discovery, 1 to 3 | 4 except as below, 5, 6 and Deliver | full: 6 repo readers, 3 gatherers; small: 2 and 1; the screening readers come on top |
| dig | Round 0 and the rounds until every axis has a located passage, at most 2; the support pass on those passages | Canonical audit, Evidence page, Deliver | 5 searchers, 1 support reader per pass |
| docs | As written, the note in the caller's record folder | The reply | 2 |
| models | As written up to the shortlist and its cards | The reply | As in its reference |

For scan:
- The plan gives every axis at least 2 queries of its own, so `queries` may pass 8. Full digests 40 to 60 repositories, small 15 to 20.
- Pick by what a candidate does, not by its place in `ranked.tsv`, since stars show use and not strength. Read every row of `ranked.tsv` to the end. A row whose description says it does the object itself is picked first, however few its stars, going past the size when there are more, up to 40 for small and 80 for full, in batches of 20 to a reader; parts, libraries, models and corpora fill what is left, at least 2 per axis that needs one.
- Run `indexes.py` once with a query or two per axis: the best on an axis can be a model, a dataset or a paper's method that no repository search shows. It costs no agent.
- In the turn of the repo readers, spawn one `phro-project:web-gatherer` with the report researcher brief (`references/report.md`, Research) for what no repository holds: closed products, published comparisons on the axes, and who solves the same underlying problem in another field, and how.
- Every picked digest is read against every axis, by the readers. Grep for the words you expect is not reading: it passes over the one that does the job in other words.
- Step 4 runs only for an axis where the digests and that gatherer leave the first place open.

## The handback

Write `<topic>/handback-<date>.md` in English, then give the caller its path and the table's first place on each axis.

```
# <object>
Date: <YYYY-MM-DD>. Assumed: <lines the brief lacked, or none>. Do the object itself: <n> candidates, <m> picked. Read: <n> of <m> picked digests<, and why not the rest>.
## Strongest per axis
| Axis | Place | Candidate | How it works | Evidence, and its grade | Where its inside can be read | License |
## Other principles
- <a way of working none of the first places uses>: <who does it, in which field>, <URL>
## Limits people met
- <limit>: <who, with which method, when>, <URL>. To try: <what would be different here>
## Not reached
- <item>: <why>, <URL>
```

- Two or three places per axis. Grades are scan's: self-reported, independent, measured. A first place that rests on self-reported evidence alone says so, since the caller settles it by running both.
- "How it works" names the mechanism, not the features, and cites `sources/<file>:<line>` or a URL.
- A limit is what someone met with their method on that date. It is never written as "cannot".
- An axis with no candidate stays in the table with "none found" and the searches tried: that is where something new is needed.

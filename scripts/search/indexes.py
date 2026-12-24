r"""Search many indexes at once for one question, and merge what they return by kind.

Usage:
  indexes.py "<query>" ["<query>" ...] [--kinds papers,repos,models,datasets] [--topic <topic_dir>] [-n N]

One index holds part of a field, and a field's core is rarely papers alone: the dataset, the tool and the curated
list have pages of their own. Each query goes to every index of the asked kinds (default: all four):
  papers     OpenAlex, Crossref, Europe PMC, arXiv; Semantic Scholar when SEMANTIC_SCHOLAR_API_KEY is set, since
             without a key its shared limit refuses most requests
  repos      GitHub repository search
  models     Hugging Face models (matches names only)
  datasets   Hugging Face datasets (names only); for a query with Hangul also AI Hub and data.go.kr
Give 2 to 6 short queries of 2 to 4 words: the field's terms, a synonym, the core component, and the same in each
language the evidence may be in. A query that is not ASCII skips the indexes that hold English names only
(Europe PMC, arXiv, Semantic Scholar, Hugging Face).

Papers merge by DOI, then by arXiv id, then by equal title; the rest by address. Within a kind, rows are ordered by
reciprocal rank fusion: the sum of 1 / (60 + rank) over every list (index and query) that holds the item, so an item
several lists agree on comes first; papers whose title has two thirds of a query's
words count their order by citations as one more list, or a field's canon, which one index finds, sinks. The order is a reading order, not a quality score.

Indexes run side by side, the requests of one index one after another; a 429 or a 5xx is tried once more, and the
whole run ends within 75 s. A failed index is named, never read as "no results". OPENALEX_API_KEY,
SEMANTIC_SCHOLAR_API_KEY and GH_TOKEN, GITHUB_TOKEN or `gh auth token` are sent to their own service when there. Every query is checked
against the egress term list first.

Output, tab-separated:
  INDEX\t<index>\t<query>\t<n rows>           or FAIL\t<index>\t<query>\t<reason>
  SKIP\t<index>\t<reason>                     an index that needs a key and has none
  # <kind>\t<shown> of <merged>
  <in or new>\t<lists>\t<title>\t<year>\t<count>\t<DOI or address>\t<indexes>
in: the topic's sources/index.tsv or its map.md above Next leads holds it (always new without --topic). lists: how
many index-and-query lists hold it. count: citations, stars, downloads or views, by kind.
Exit 0 when an index answered, 1 when none did, 2 on bad input or an egress hit.
"""
import argparse, collections, concurrent.futures, html, itertools, json, os, re, subprocess, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path

VERSION = "0.8.0"
UA = f"Mozilla/5.0 (compatible; phro-project-search/{VERSION}; +https://github.com/ThatsHoon/phro-project)"
CAP = 8 * 1024 * 1024
TIMEOUT = 20
DEADLINE = 75
ROWS = 25
RRF = 60
KINDS = ("papers", "repos", "models", "datasets")
SHOWN = {"papers": 40, "repos": 20, "models": 20, "datasets": 20}
HANGUL = re.compile(r"[\U0000ac00-\U0000d7a3]")
ATOM = "{http://www.w3.org/2005/Atom}"
HUB_PAGES = 5
_token = []

_CTRL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f-\x9f\U0000061c\U0000200b-\U0000200f\U0000202a-\U0000202e\U00002060-\U00002064\U00002066-\U00002069\U0000feff]")
_QUOTES = str.maketrans("\U00002018\U00002019\U0000201a\U0000201b\U00002032\U0000201c\U0000201d\U0000201e\U0000201f\U00002033\U0000ff02\U0000ff07", "'''''\"\"\"\"\"\"'")


def clean(s, cap=300):
    """One printable line: control, bidi and zero-width characters dropped, quote lookalikes made ASCII, whitespace collapsed."""
    return " ".join(_CTRL.sub("", str(s)).translate(_QUOTES).split())[:cap]


def egress_terms(cwd=None):
    """(term, source) pairs from ~/.claude/phro-search/forbidden.txt (under the home folder, HOME and USERPROFILE, the
    places the hook's shell looks) and the nearest .phro/project.json at or above cwd."""
    found = []
    homes = [Path.home()] + [Path(os.environ[v]) for v in ("HOME", "USERPROFILE") if os.environ.get(v)]
    for path in dict.fromkeys(h.resolve() / ".claude" / "phro-search" / "forbidden.txt" for h in homes):
        if path.is_file():
            found += [(t.strip(), str(path)) for t in path.read_text(encoding="utf-8-sig").splitlines()
                      if t.strip() and not t.lstrip().startswith("#")]
    here = Path(cwd or os.getcwd()).resolve()
    for d in (here, *here.parents):
        p = d / ".phro" / "project.json"
        if p.is_file():
            try:
                terms = json.loads(p.read_text(encoding="utf-8-sig")).get("egress", {}).get("forbidden_terms", [])
            except (ValueError, AttributeError) as e:
                raise ValueError(f"{p}: {e}") from None
            if not isinstance(terms, list) or not all(isinstance(t, str) for t in terms):
                raise ValueError(f"{p}: egress.forbidden_terms must be a list of strings")
            found += [(t.strip(), str(p)) for t in terms if t.strip()]
            break
    return [(t, s) for t, s in found if len(t) >= 2]


def _edge(c):
    return c.isascii() and c.isalnum()


def egress_hit(text, terms):
    """First (term, source) whose term appears in text, or None: NFKC and case-insensitive, also after
    percent-decoding; a term that starts or ends with an ASCII letter or digit must not touch another one there."""
    hay = {unicodedata.normalize("NFKC", h).casefold() for h in (text, urllib.parse.unquote_plus(text))}
    for term, source in terms:
        t = unicodedata.normalize("NFKC", term).casefold()
        pat = ("(?<![a-z0-9])" if _edge(t[0]) else "") + re.escape(t) + ("(?![a-z0-9])" if _edge(t[-1]) else "")
        if any(re.search(pat, h) for h in hay):
            return term, source
    return None


class Fail(Exception):
    """A request that gave no usable reply."""


def fetch(url, end, headers=None):
    """The body of url, under one retry for a 429, a 5xx or a stall."""
    req = urllib.request.Request(url, headers={"User-Agent": UA, **(headers or {})})
    for last in (False, True):
        left = end - time.monotonic()
        if left <= 0:
            raise Fail("run deadline reached")
        try:
            with urllib.request.urlopen(req, timeout=min(TIMEOUT, max(1, left))) as r:
                body = r.read(CAP + 1)
            if len(body) > CAP:
                raise Fail("too large")
            return body
        except urllib.error.HTTPError as e:
            why, again = f"http {e.code}", e.code == 429 or e.code >= 500
        except OSError as e:
            why, again = clean(getattr(e, "reason", None) or e, 80), isinstance(e, TimeoutError)
        if last or not again:
            raise Fail(why)
        time.sleep(min(4, max(0, end - time.monotonic())))


def item(title, year, count, doi=None, url=None, arxiv=None):
    doi = re.sub(r"^https?://(dx\.)?doi\.org/", "", str(doi or ""), flags=re.I).lower() or None
    if doi and doi.startswith("10.48550/arxiv."):
        doi, arxiv = None, doi.removeprefix("10.48550/arxiv.")
    return {"title": clean(re.sub(r"<[^>]+>", "", html.unescape(str(title or "-")))), "year": str(year or "-"), "count": int(count or 0),
            "doi": doi, "arxiv": re.sub(r"v\d+$", "", arxiv) if arxiv else None, "url": url}


def q(**params):
    return urllib.parse.urlencode({k: v for k, v in params.items() if v is not None})


def openalex(text, end):
    """The best matches and the most cited ones, by turns: relevance alone misses a field's canon, citations alone its new work."""
    text = " ".join(re.sub(r"[,|!]", " ", text).split())
    orders = []
    for sort in (None, "cited_by_count:desc"):
        reply = json.loads(fetch("https://api.openalex.org/works?" + q(
            filter="title_and_abstract.search:" + text, sort=sort, api_key=os.environ.get("OPENALEX_API_KEY") or None,
            select="display_name,publication_year,cited_by_count,doi,id", **{"per-page": ROWS}), end))
        orders.append([item(w.get("display_name"), w.get("publication_year"), w.get("cited_by_count"), w.get("doi"), w.get("id"))
                       for w in reply["results"]])
        time.sleep(1)
    turns = [it for pair in itertools.zip_longest(*orders) for it in pair if it]
    return list({it["url"]: it for it in reversed(turns)}.values())[::-1]


def crossref(text, end):
    reply = json.loads(fetch("https://api.crossref.org/works?" + q(
        **{"query.bibliographic": text}, rows=ROWS, select="DOI,title,issued,is-referenced-by-count"), end))
    return [item((w.get("title") or ["-"])[0], (((w.get("issued") or {}).get("date-parts") or [[None]])[0] or [None])[0],
                 w.get("is-referenced-by-count"), w.get("DOI")) for w in reply["message"]["items"]]


def semantic_scholar(text, end):
    reply = json.loads(fetch("https://api.semanticscholar.org/graph/v1/paper/search/bulk?" + q(
        query=text, fields="title,year,citationCount,externalIds,url", sort="citationCount:desc"), end, {"x-api-key": os.environ["SEMANTIC_SCHOLAR_API_KEY"]}))
    return [item(w.get("title"), w.get("year"), w.get("citationCount"), (w.get("externalIds") or {}).get("DOI"), w.get("url"),
                 (w.get("externalIds") or {}).get("ArXiv")) for w in (reply.get("data") or [])[:ROWS]]


def europe_pmc(text, end):
    reply = json.loads(fetch("https://www.ebi.ac.uk/europepmc/webservices/rest/search?" + q(
        query=text, format="json", pageSize=ROWS, resultType="lite"), end))
    return [item(w.get("title"), w.get("pubYear"), w.get("citedByCount"), w.get("doi"),
                 f"https://europepmc.org/article/{w.get('source')}/{w.get('id')}") for w in reply["resultList"]["result"]]


def arxiv(text, end):
    words = re.findall(r"[\w-]+", text)
    root = ET.fromstring(fetch("https://export.arxiv.org/api/query?" + q(
        search_query=" AND ".join("all:" + w for w in words), max_results=ROWS, sortBy="relevance"), end))
    out = []
    for e in root.findall(ATOM + "entry"):
        link = e.findtext(ATOM + "id") or ""
        out.append(item(e.findtext(ATOM + "title"), (e.findtext(ATOM + "published") or "")[:4], 0, None, link, link.rsplit("/abs/", 1)[-1]))
    return out


def token():
    """The GitHub token, or an empty string: without one GitHub allows 10 searches a minute."""
    if not _token:
        t = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN") or ""
        if not t:
            try:
                r = subprocess.run(["gh", "auth", "token"], capture_output=True, text=True, timeout=15)
                t = r.stdout.strip() if r.returncode == 0 else ""
            except (OSError, subprocess.SubprocessError):
                t = ""
        _token.append(t)
    return _token[0]


def github(text, end):
    key = token()
    reply = json.loads(fetch("https://api.github.com/search/repositories?" + q(q=text, per_page=ROWS), end,
                             {"Authorization": "Bearer " + key} if key else None))
    return [item(f"{r['full_name']}: {r.get('description') or '-'}", str(r.get("created_at") or "-")[:4], r.get("stargazers_count"),
                 url=r["html_url"]) for r in reply["items"]]


def hugging_face(kind):
    def ask(text, end):
        reply = json.loads(fetch(f"https://huggingface.co/api/{kind}?" + q(search=text, limit=ROWS, sort="downloads", direction=-1), end))
        base = "https://huggingface.co/" + ("datasets/" if kind == "datasets" else "")
        return [item(r["id"], str(r.get("createdAt") or "-")[:4], r.get("downloads"), url=base + r["id"]) for r in reply]
    return ask


def ai_hub(text, end):
    """The list comes newest first in pages of 20, so several pages are read and ordered by how many query words a title has."""
    out = {}
    for n in range(1, HUB_PAGES + 1):
        page = fetch("https://www.aihub.or.kr/aihubdata/data/list.do?" + q(
            currMenu=115, topMenu=100, searchKeyword=text, pageIndex=n), end).decode("utf-8", "replace")
        before = len(out)
        for block in page.split("<li>"):
            m = re.search(r'href="/aihubdata/data/view\.do\?[^"]*dataSetSn=(\d+)"', block)
            name = re.search(r'<p class="text">(.*?)</p>', block, re.S)
            views = re.search(r"</em></span>\s*([\d,]+)", block)
            if m and name:
                out.setdefault(m.group(1), item(name.group(1), None, (views.group(1) if views else "0").replace(",", ""),
                                                url=f"https://www.aihub.or.kr/aihubdata/data/view.do?dataSetSn={m.group(1)}"))
        if len(out) - before < 20:
            break
    words = text.split()
    return sorted(out.values(), key=lambda it: (-sum(w in it["title"] for w in words), -it["count"]))[:ROWS]


def data_go_kr(text, end):
    page = fetch("https://www.data.go.kr/tcs/dss/selectDataSetList.do?" + q(keyword=text), end).decode("utf-8", "replace")
    out = {}
    for m in re.finditer(r'<a href="(/data/\d+/(?:fileData|openapi|standard)\.do)[^"]*"[^>]*>(.*?)</a>', page, re.S):
        title = re.search(r'class="title"[^>]*>(.*?)</span>\s*(?:<|$)', m.group(2), re.S)
        text = clean(html.unescape(re.sub(r"<[^>]+>", " ", title.group(1) if title else m.group(2))))
        if text:
            out.setdefault(m.group(1), item(text, None, 0, url="https://www.data.go.kr" + m.group(1)))
    return list(out.values())[:ROWS]


# name: (kind, asker, seconds between its requests, which queries it takes)
ANY, ASCII, KOREAN = (lambda s: True), str.isascii, (lambda s: bool(HANGUL.search(s)))
INDEXES = {
    "openalex": ("papers", openalex, 1, ANY), "crossref": ("papers", crossref, 1, ANY),
    "semantic-scholar": ("papers", semantic_scholar, 1.5, ASCII), "europe-pmc": ("papers", europe_pmc, 0.5, ASCII),
    "arxiv": ("papers", arxiv, 3, ASCII), "github": ("repos", github, 1, ANY),
    "hf-models": ("models", hugging_face("models"), 0.5, ASCII), "hf-datasets": ("datasets", hugging_face("datasets"), 0.5, ASCII),
    "ai-hub": ("datasets", ai_hub, 1, KOREAN), "data-go-kr": ("datasets", data_go_kr, 1, KOREAN)}
NEEDS_KEY = {"semantic-scholar": "SEMANTIC_SCHOLAR_API_KEY"}


def ask_index(name, queries, end):
    """[(query, items or None, reason)] for one index, its requests in order."""
    _, asker, gap, takes = INDEXES[name]
    out = []
    for text in filter(takes, queries):
        if out:
            time.sleep(max(0, min(gap, end - time.monotonic())))
        try:
            out.append((text, asker(text, end), None))
        except Fail as e:
            out.append((text, None, str(e)))
        except (ValueError, KeyError, TypeError, AttributeError, ET.ParseError):
            out.append((text, None, "unexpected reply"))
    return out


def title_key(s):
    """A title as compared, or None when it is too short to tell two works apart."""
    s = re.sub(r"\W+", "", unicodedata.normalize("NFKC", s).casefold())
    return "title:" + s if len(s) >= 20 or (HANGUL.search(s) and len(s) >= 10) else None


def on_topic(title, queries):
    """True when the title has two thirds of the words of one query, compared by their first 5 letters."""
    words = re.findall(r"\w+", title.casefold())
    for query in queries:
        asked = re.findall(r"\w+", query.casefold())
        hits = sum(any(w.startswith(a[:5]) for w in words) if a.isascii() else a in title for a in asked)
        if asked and hits * 3 >= len(asked) * 2:
            return True
    return False


def merge(lists, cited=False):
    """Items of one kind from [(index, query, items)], fused and ordered; cited adds the on-topic ones' order by count
    as one more list."""
    groups, alias, queries = [], {}, {q for _, q, _ in lists}
    for index, query, items in lists:
        for rank, it in enumerate(items, 1):
            keys = [k for k in (it["doi"] and "doi:" + it["doi"], it["arxiv"] and "arxiv:" + it["arxiv"],
                                it["url"] and "url:" + it["url"].lower().rstrip("/"),
                                title_key(it["title"]) if it["doi"] or it["arxiv"] or index in ("openalex", "crossref", "europe-pmc") else None) if k]
            hit = next((alias[k] for k in keys if k in alias), None)
            if hit is None:
                hit = {**it, "lists": {}, "keys": set()}
                groups.append(hit)
            for field in ("doi", "arxiv", "url"):
                hit[field] = hit[field] or it[field]
            hit["count"] = max(hit["count"], it["count"])
            hit["lists"].setdefault((index, query), rank)
            hit["keys"].update(keys)
            for k in keys:
                alias.setdefault(k, hit)
    for g in groups:
        g["score"] = sum(1 / (RRF + r) for r in g["lists"].values())
    for rank, g in enumerate(sorted((g for g in groups if on_topic(g["title"], queries)), key=lambda g: -g["count"]) if cited else [], 1):
        g["score"] += 1 / (RRF + rank)
    return sorted(groups, key=lambda g: (-g["score"], -g["count"], g["title"]))


def held_text(topic):
    """What the topic already holds, as one lowercase text."""
    if topic is None:
        return ""
    index, notes = topic / "sources" / "index.tsv", topic / "map.md"
    parts = [index.read_text(encoding="utf-8-sig", errors="replace")] if index.is_file() else []
    if notes.is_file():
        parts.append(re.split(r"(?im)^## next leads\b", notes.read_text(encoding="utf-8-sig", errors="replace"))[0])
    return urllib.parse.unquote("\n".join(parts)).lower()


def is_held(it, held):
    urls = [re.sub(r"^https?://(www\.)?", "", it["url"]).lower().rstrip("/")] if it["url"] else []
    m = re.search(r"dataSetSn=(\d+)", it["url"] or "")
    marks = [m and m.group(0).lower(), it["doi"], it["arxiv"], *([] if m else urls)]
    return any(k and re.search(re.escape(k) + r"(?![\w-])", held) for k in marks)


def address(it):
    return it["doi"] or (it["arxiv"] and "arXiv:" + it["arxiv"]) or it["url"] or "-"


def kinds_arg(s):
    got = [k.strip() for k in s.split(",") if k.strip()]
    if not got or set(got) - set(KINDS):
        raise argparse.ArgumentTypeError("a comma-separated list of: " + ", ".join(KINDS))
    return got


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("query", nargs="+", help="2 to 4 words each; quote every query")
    ap.add_argument("--kinds", type=kinds_arg, default=list(KINDS), help="which kinds to search (default: all)")
    ap.add_argument("--topic", type=Path, help="topic folder: marks what it already holds")
    ap.add_argument("-n", type=int, help="rows shown per kind (default 40 papers, 20 of the others)")
    args = ap.parse_args(argv)
    queries = list(dict.fromkeys(" ".join(s.split()) for s in args.query if s.strip()))
    if not queries or (args.n is not None and args.n < 1):
        print("FAIL\tno query" if not queries else "FAIL\t-n must be 1 or more")
        return 2
    try:
        terms = egress_terms()
        hit = next((h for s in queries if (h := egress_hit(s, terms))), None)
    except Exception as e:
        print(f"FAIL\t{clean(f'egress: cannot read the forbidden terms: {e}')}")
        return 2
    if hit:
        print(f"FAIL\t{clean(f'egress: a query holds a term listed in {hit[1]}; use a generic problem statement')}")
        return 2
    end = time.monotonic() + DEADLINE
    names = [n for n, v in INDEXES.items() if v[0] in args.kinds]
    for n in [n for n in names if n in NEEDS_KEY and not os.environ.get(NEEDS_KEY[n])]:
        names.remove(n)
        print(f"SKIP\t{n}\tno {NEEDS_KEY[n]}")
    lists, answered = collections.defaultdict(list), 0
    with concurrent.futures.ThreadPoolExecutor(len(names)) as pool:
        for name, got in zip(names, pool.map(lambda n: ask_index(n, queries, end), names)):
            for text, items, why in got:
                if items is None:
                    print(f"FAIL\t{name}\t{clean(text)}\t{clean(why)}")
                    continue
                answered += 1
                print(f"INDEX\t{name}\t{clean(text)}\t{len(items)}")
                lists[INDEXES[name][0]].append((name, text, items))
    held = held_text(args.topic)
    for kind in args.kinds:
        rows = merge(lists[kind], cited=kind == "papers")
        n = args.n or SHOWN[kind]
        print(f"# {kind}\t{min(n, len(rows))} of {len(rows)}")
        for it in rows[:n]:
            print("\t".join(("in" if is_held(it, held) else "new", str(len(it["lists"])), it["title"][:160], it["year"], str(it["count"]),
                             address(it), ",".join(dict.fromkeys(i for i, _ in it["lists"])))))
    return 0 if answered else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stderr.reconfigure(encoding="utf-8")
    sys.exit(main())

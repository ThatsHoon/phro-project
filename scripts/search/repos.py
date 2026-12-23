r"""Find the GitHub repositories of a field and save one digest per repository, for scan mode.

Usage:
  repos.py discover <topic_dir> --plan <file>
  repos.py rank <topic_dir>
  repos.py digest <topic_dir> (<owner/name> ... | --list <file>) [--refresh]
  repos.py deps <topic_dir> [--min N] [--top K]

discover reads a plan (JSON):
  {"queries": ["speaker diarization meeting"], "topics": ["speaker-diarization"],
   "awesome": ["owner/awesome-list"], "code": ["pyannote filename:requirements.txt"]}
Every field is a list of strings; at least one search is needed. Each query is a repository search (sorted by
stars) and also a search for repositories created in the last 12 months (the rising set); a topic is a topic
search; an awesome list's README gives the github.com repositories it links; a code query is GitHub code search
(it needs a token), and the repositories of its hits are kept. Forks and repositories with no star are left out, and
the rest are merged by name, with no other cut. It writes <topic_dir>/scan/candidates.tsv: repo, stars, created, pushed, rising (yes or no), hits (how many searches found it),
found (which), license, archived, description; sorted by stars. Beside it, screen.tsv holds only
the name and the description of each, one line per candidate and no header, for the readers who judge relevance without
seeing stars. An earlier discover's relevant-*.txt and ranked.tsv are removed, since they judged another list.

rank reads the readers' replies, scan/relevant-<k>.txt: a line `Lines: <first>-<last>` naming the part of screen.tsv
that was read, then the relevant repositories, one owner/name per line. It stops when a line of screen.tsv was read by
nobody or a name is not in it. The relevant ones are scored by the sum of two values from 0 to 100, the largest among
them being 100: the logarithm of the stars, and the BM25 match of name and description with the plan's queries. It writes
scan/ranked.tsv: score, star_score, match_score, then the columns of candidates.tsv; best first.

digest saves, per repository, <topic_dir>/sources/repos/<owner>--<name>.md: the facts (description, stars,
forks, open issues and pull requests, license, created and pushed dates, topics, latest release, commit), the
README's benchmark-like headings with their line numbers, the file tree two levels deep, the root manifests
(package.json, pyproject.toml, setup.py, requirements*.txt, Cargo.toml, go.mod), the instruction files of a skill or
plugin (SKILL.md, and Markdown directly under skills/, agents/ or commands/: up to 8 files and 40,000 characters, those
whose path has the plan's words first, the rest listed by path; they need the token) and the README. Each new digest
adds a row to sources/index.tsv (url https://github.com/<owner>/<name>, extraction github-api, version
commit <sha>). A digest already saved is reused unless --refresh.

deps counts the runtime dependencies the saved digests' manifests name (PyPI, npm, crates.io, Go modules), keeps
those at least --min digests share (default 3), the --top most shared (default 30), and finds each one's GitHub
repository: the one its registry entry links (pypi.org, registry.npmjs.org, crates.io; asked without the token),
else the most starred repository with the package's name. The libraries a field's builders share are its core
components, which product-shaped searches miss. Each repository joins scan/candidates.tsv with found
dep:<ecosystem>:<name> in <n> digests; one already there gets that added. General-purpose libraries come too:
the pick leaves them out.

The token is GH_TOKEN or GITHUB_TOKEN, else `gh auth token`; it is sent to api.github.com only. Without one,
code queries and awesome-list facts are skipped and searches are limited to 10 a minute. Every query, topic and
list name is checked against the egress term list first.

Output, tab-separated:
  SEARCH\t<kind>\t<query>\t<n repositories>        (or FAIL\t<kind>\t<query>\t<reason>)
  SKIP\t<kind>\t<query>\t<reason>
  CANDIDATES\t<n>\t<rising n>\t<path>\t<n> without a star left out
  RANKED\t<relevant n>\tof <n>\t<path>     (rank)
  OK\t<owner/name>\t<file>\t<stars>[\treused]
  FAIL\t<owner/name>\t<reason>
  DIGESTS\t<ok n>\t<failed n>
  DEP\t<ecosystem>:<name>\t<digests>\t<owner/name or ->\t<new, known, no facts, no repository or lookup failed: why>
  CANDIDATES\t<n>\t<added> added\t<path>     (deps)
Exit 0 when something was written, 1 when nothing was, 2 on bad input or an egress hit.
"""
import argparse, base64, collections, datetime, json, math, os, re, subprocess, sys, time, unicodedata, urllib.error, urllib.parse, urllib.request
from pathlib import Path

VERSION = "0.8.0"
GH = "https://api.github.com"
UA = f"phro-project-search/{VERSION} (+https://github.com/ThatsHoon/phro-project)"
CAP = 32_000_000
README_CAP = 60_000
MANIFEST_CAP = 8_000
TREE_CAP = 300
RISING_DAYS = 365
MIN_STARS = 1
GUIDES, GUIDE_CAP, GUIDES_CAP = 8, 12_000, 40_000
GAP = {"core": 0.2, "search": 2.1, "code": 6.5, "graphql": 0.5}
GAP_KEYLESS = {"search": 6.5}
MANIFESTS = re.compile(r"(package\.json|pyproject\.toml|setup\.py|requirements[\w.-]*\.txt|Cargo\.toml|go\.mod)$", re.I)
GUIDE = re.compile(r"(?:^|/)(?:SKILL\.md|(?:skills|agents|commands)/[^/]+\.md)$", re.I)
BENCH = re.compile(r"(?i)\b(benchmarks?|performance|evaluations?|results?|accuracy|speed|latency|comparisons?|wer|cer|der|metrics?)\b")
REPO = re.compile(r"[A-Za-z0-9][A-Za-z0-9-]*/[A-Za-z0-9._-]+")
LINK = re.compile(r"github\.com/([A-Za-z0-9][A-Za-z0-9-]*)/([A-Za-z0-9._-]+)")
NOT_REPO = {"sponsors", "orgs", "topics", "features", "marketplace", "about", "apps", "settings", "collections", "site"}
INDEX_HEAD = ("name", "url", "final", "fetched", "published", "modified", "extraction", "version", "marks", "files")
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
    pass


class _Redirect(urllib.request.HTTPRedirectHandler):
    """Follows a redirect only within the host asked, so the token never leaves api.github.com."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if urllib.parse.urlsplit(newurl).hostname != urllib.parse.urlsplit(req.full_url).hostname:
            raise urllib.error.URLError("redirect to another host")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


OPENER = urllib.request.build_opener(_Redirect)
_last = {}
_token = []


def token():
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


def api(path, kind="core", accept="application/vnd.github+json", body=None):
    """Bytes of one GitHub API call (path under api.github.com), spaced per kind; None on 404. A 5xx or 429 is
    retried after 2, 4 and 8 s; a rate-limit 403 waits for its reset when that is 60 s or less."""
    gap = (GAP if token() else {**GAP, **GAP_KEYLESS})[kind]
    headers = {"User-Agent": UA, "Accept": accept, "X-GitHub-Api-Version": "2022-11-28"}
    if token():
        headers["Authorization"] = f"Bearer {token()}"
    data = json.dumps(body).encode() if body is not None else None
    for backoff in (2, 4, 8, None):
        wait = _last.get(kind, float("-inf")) + gap - time.monotonic()
        if wait > 0:
            time.sleep(wait)
        _last[kind] = time.monotonic()
        req = urllib.request.Request(GH + path, data=data, headers=headers, method="POST" if data else "GET")
        try:
            with OPENER.open(req, timeout=30) as r:
                return r.read(CAP)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return None
            h = e.headers or {}
            reset = str(h.get("X-RateLimit-Reset") or "")
            if e.code in (403, 429) and str(h.get("X-RateLimit-Remaining", "")) == "0" and reset.isdigit():
                left = int(reset) - time.time() + 1
                if 0 < left <= 60 and backoff is not None:
                    time.sleep(left)
                    continue
                raise Fail(f"rate limited (http {e.code}); resets in {int(left)} s") from None
            if (e.code == 429 or e.code >= 500) and backoff is not None:
                time.sleep(backoff)
                continue
            raise Fail(f"http {e.code}") from None
        except (urllib.error.URLError, TimeoutError, OSError) as e:
            if backoff is None:
                raise Fail(clean(getattr(e, "reason", e), 80)) from None
            time.sleep(backoff)
    raise Fail("gave up")


def api_json(path, kind="core"):
    raw = api(path, kind)
    return None if raw is None else json.loads(raw)


def day(s):
    return (s or "-")[:10]


def row_of(r):
    lic = (r.get("license") or {}).get("spdx_id") or "-"
    return {"repo": r["full_name"], "stars": int(r.get("stargazers_count") or 0), "created": day(r.get("created_at")),
            "pushed": day(r.get("pushed_at")), "license": lic, "archived": "yes" if r.get("archived") else "no",
            "description": clean(r.get("description") or "", 200), "fork": bool(r.get("fork")), "found": []}


def search(q, created_after=None, per_page=100):
    full = q + (f" created:>={created_after}" if created_after else "") + " fork:false"
    got = api_json(f"/search/repositories?q={urllib.parse.quote(full)}&sort=stars&order=desc&per_page={per_page}", "search")
    return [row_of(r) for r in (got or {}).get("items", [])]


def code_search(q):
    got = api_json(f"/search/code?q={urllib.parse.quote(q)}&per_page=100", "code")
    return sorted({i["repository"]["full_name"] for i in (got or {}).get("items", []) if i.get("repository")})


def awesome_links(name):
    raw = api(f"/repos/{name}/readme", accept="application/vnd.github.raw")
    if raw is None:
        raise Fail("no README")
    names = []
    for owner, repo in LINK.findall(raw.decode("utf-8", "replace")):
        repo = re.sub(r"(\.git)?[.)]*$", "", repo)
        full = f"{owner}/{repo}"
        if owner.lower() not in NOT_REPO and repo and full.lower() != name.lower() and full not in names:
            names.append(full)
    return names


QUERY = """query { %s }"""
FIELDS = ("nameWithOwner stargazerCount createdAt pushedAt isArchived isFork description "
          "licenseInfo { spdxId }")


def facts(names):
    """Rows for repository names, 50 to a GraphQL call; unknown names are left out."""
    out = []
    for i in range(0, len(names), 50):
        part = names[i:i + 50]
        q = QUERY % " ".join(f'r{k}: repository(owner: {json.dumps(n.split("/")[0])}, name: {json.dumps(n.split("/")[1])}) {{ {FIELDS} }}'
                             for k, n in enumerate(part))
        raw = api("/graphql", "graphql", body={"query": q})
        data = (json.loads(raw or b"{}").get("data") or {})
        for key, v in data.items():
            if v:
                out.append({"asked": part[int(key[1:])]} | row_of({"full_name": v["nameWithOwner"], "stargazers_count": v["stargazerCount"],
                                   "created_at": v["createdAt"], "pushed_at": v["pushedAt"], "archived": v["isArchived"],
                                   "fork": v["isFork"], "description": v.get("description"),
                                   "license": {"spdx_id": (v.get("licenseInfo") or {}).get("spdxId")}}))
    return out


def load_plan(path):
    plan = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(plan, dict):
        raise ValueError("the plan must be a JSON object")
    out = {}
    for k in ("queries", "topics", "awesome", "code"):
        v = plan.get(k, [])
        if not isinstance(v, list) or not all(isinstance(x, str) and x.strip() for x in v):
            raise ValueError(f"{k} must be a list of non-empty strings")
        out[k] = [x.strip() for x in v]
    if not any(out.values()):
        raise ValueError("the plan names no search")
    bad = [x for x in out["awesome"] if not REPO.fullmatch(x)]
    if bad:
        raise ValueError(f"awesome takes owner/name: {bad[0]}")
    return out


def discover(topic, plan, today=None):
    today = today or datetime.date.today()
    since = (today - datetime.timedelta(days=RISING_DAYS)).isoformat()
    found, wrote = {}, False

    def add(rows, how):
        for r in rows:
            if r["fork"]:
                continue
            k = r["repo"].lower()
            cur = found.setdefault(k, r)
            if how and how not in cur["found"]:
                cur["found"].append(how)

    jobs = [("query", q, lambda q=q: search(q)) for q in plan["queries"]]
    jobs += [("rising", q, lambda q=q: search(q, since, 50)) for q in plan["queries"]]
    jobs += [("topic", t, lambda t=t: search(f"topic:{t}")) for t in plan["topics"]]
    pending = []
    for kind, q, run in jobs:
        try:
            rows = run()
        except Fail as e:
            print(f"FAIL\t{kind}\t{clean(q, 80)}\t{e}")
            continue
        add(rows, f"{kind}:{q}")
        print(f"SEARCH\t{kind}\t{clean(q, 80)}\t{len(rows)}")
    for kind, items, run in (("awesome", plan["awesome"], awesome_links), ("code", plan["code"], code_search)):
        for q in items:
            if not token():
                print(f"SKIP\t{kind}\t{clean(q, 80)}\tno GitHub token (set GH_TOKEN or log in with gh)")
                continue
            try:
                names = run(q)
            except Fail as e:
                print(f"FAIL\t{kind}\t{clean(q, 80)}\t{e}")
                continue
            pending += [(n, f"{kind}:{q}") for n in names]
            print(f"SEARCH\t{kind}\t{clean(q, 80)}\t{len(names)}")
    unknown = list(dict.fromkeys(n for n, _ in pending if n.lower() not in found))
    if unknown:
        try:
            add(facts(unknown), None)
        except Fail as e:
            print(f"FAIL\tfacts\t{len(unknown)} repositories\t{e}")
    for n, how in pending:
        cur = found.get(n.lower())
        if cur and how not in cur["found"]:
            cur["found"].append(how)
    named = [r for r in found.values() if r["found"]]
    keep = [r for r in named if r["stars"] >= MIN_STARS]
    for r in keep:
        r["rising"] = r["created"] != "-" and r["created"] >= since
    keep.sort(key=lambda r: (-r["stars"], r["repo"].lower()))
    out = topic / "scan" / "candidates.tsv"
    if keep:
        out.parent.mkdir(parents=True, exist_ok=True)
        cols = ("repo", "stars", "created", "pushed", "rising", "hits", "found", "license", "archived", "description")
        lines = ["\t".join(cols)]
        for r in keep:
            vals = {**r, "rising": "yes" if r["rising"] else "no", "hits": len(r["found"]), "found": "; ".join(r["found"])}
            lines.append("\t".join(clean(vals[c], 300) or "-" for c in cols))
        out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="")
        (out.parent / "screen.tsv").write_text("".join(f"{r['repo']}\t{r['description'] or '-'}\n" for r in keep), encoding="utf-8", newline="")
        for old in [*out.parent.glob("relevant-*.txt"), out.parent / "ranked.tsv"]:
            old.unlink(missing_ok=True)
        wrote = True
    print(f"CANDIDATES\t{len(keep)}\t{sum(r['rising'] for r in keep)}\t{out if keep else '-'}\t{len(named) - len(keep)} without a star left out")
    return wrote


def tokens(text):
    return re.findall(r"[a-z0-9]+|[가-힣]+|[\u4e00-\u9fff\u3040-\u30ff]{2}", re.sub("[-_]", " ", text.lower()))


def match(docs, queries):
    """BM25 of each text against the words of the queries, a word weighing more the more queries hold it."""
    docs = [collections.Counter(tokens(d)) for d in docs]
    wanted = collections.Counter(w for q in queries for w in set(tokens(q)))
    held = collections.Counter(w for d in docs for w in d)
    mean = sum(sum(d.values()) for d in docs) / len(docs) or 1
    top = max(wanted.values(), default=1)
    return [sum(wanted[w] / top * math.log(1 + (len(docs) - held[w] + 0.5) / (held[w] + 0.5)) * d[w] * 2.2
                / (d[w] + 1.2 * (0.25 + 0.75 * sum(d.values()) / mean)) for w in wanted if w in d) for d in docs]


def rank(topic):
    scan = topic / "scan"
    try:
        screen = [line.split("\t") for line in (scan / "screen.tsv").read_text(encoding="utf-8").splitlines()]
        queries = json.loads((scan / "plan.json").read_text(encoding="utf-8-sig")).get("queries", [])
        table = [line.split("\t") for line in (scan / "candidates.tsv").read_text(encoding="utf-8").splitlines()[1:]]
    except (OSError, ValueError) as e:
        print(f"FAIL\trank\t{clean(e)}")
        return False
    place = {row[0].lower(): i for i, row in enumerate(screen)}
    unread, chosen, unknown = set(range(1, len(screen) + 1)), set(), []
    for file in sorted(scan.glob("relevant-*.txt")):
        text = file.read_text(encoding="utf-8-sig")
        for first, last in re.findall(r"(?m)^\W*Lines:\W*(\d+)\s*[-\u2013]\s*(\d+)", text):
            unread -= set(range(int(first), int(last) + 1))
        for name in REPO.findall(text):
            if name.lower() in place:
                chosen.add(name.lower())
            else:
                unknown.append(f"{file.name}: {name}")
    if unread:
        print(f"FAIL\trank\t{len(unread)} lines of screen.tsv read by nobody, from line {min(unread)} to {max(unread)}: have them read, with a `Lines: <first>-<last>` line in the reply")
        return False
    if unknown:
        print(f"FAIL\trank\tnot in screen.tsv: {clean('; '.join(unknown), 300)}")
        return False
    if not chosen:
        print(f"RANKED\t0\tof {len(screen)}\t-")
        return False
    matched = match([" ".join(row) for row in screen], queries)
    rows = [row for row in table if row[0].lower() in chosen]
    stars = [math.log1p(int(row[1])) for row in rows]
    words = [matched[place[row[0].lower()]] for row in rows]
    scored = [(100 * s / max(stars), 100 * w / (max(words) or 1), row) for s, w, row in zip(stars, words, rows)]
    scored.sort(key=lambda x: (-(x[0] + x[1]), x[2][0].lower()))
    lines = ["\t".join(("score", "star_score", "match_score") + CAND_COLS)]
    lines += ["\t".join([f"{s + w:.0f}", f"{s:.0f}", f"{w:.0f}", *row]) for s, w, row in scored]
    out = scan / "ranked.tsv"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="")
    print(f"RANKED\t{len(rows)}\tof {len(screen)}\t{out}")
    return True


def plan_words(topic):
    """The words of the scan's plan, which say what the scan is about; empty without a readable plan."""
    try:
        plan = json.loads((topic / "scan" / "plan.json").read_text(encoding="utf-8-sig"))
        text = " ".join(plan.get("queries", []) + plan.get("topics", []))
    except (OSError, ValueError, TypeError, AttributeError):
        return set()
    return {w for w in re.findall(r"[a-z0-9]{4,}", text.lower())}


def guides(files, words):
    """The instruction files to save, best first: a plugin's procedure is in them, not in its README. Those whose path
    has the plan's words lead, then the shallow ones; copies for other hosts or languages count once."""
    def label(p):
        parts = p.lower().split("/")
        return "/".join(parts[-2:]) if parts[-1] == "skill.md" and len(parts) > 1 else parts[-1]
    found = [p for p in files if GUIDE.search(p) and not re.search(r"(?i)readme\.md$|(?:^|/)(?:tests?|fixtures|examples?)/", p)]
    found.sort(key=lambda p: (-sum(w in p.lower() for w in words), not p.lower().endswith("skill.md"), p.count("/"), p))
    found = list({label(p): p for p in reversed(found)}.values())[::-1]
    return [p for p in found if any(w in p.lower() for w in words)] or found


def texts(full, branch, paths):
    """[(path, text)] of files in one GraphQL call; empty without a token, which GraphQL needs."""
    if not paths or not token():
        return []
    owner, repo = full.split("/")
    asks = " ".join(f"f{i}: object(expression: {json.dumps(f'{branch}:{p}')}) {{ ... on Blob {{ text }} }}" for i, p in enumerate(paths))
    body = {"query": QUERY % f"r: repository(owner: {json.dumps(owner)}, name: {json.dumps(repo)}) {{ {asks} }}"}
    got = (json.loads(api("/graphql", "graphql", body=body) or b"{}").get("data") or {}).get("r") or {}
    return [(p, t) for i, p in enumerate(paths) if (t := (got.get(f"f{i}") or {}).get("text"))]


def digest_text(name, words=frozenset()):
    """(markdown, stars, commit sha) of one repository; raises Fail."""
    r = api_json(f"/repos/{name}")
    if r is None:
        raise Fail("not found")
    full, branch = r["full_name"], r.get("default_branch") or "main"
    sha_raw = api(f"/repos/{full}/commits/{urllib.parse.quote(branch)}", accept="application/vnd.github.sha")
    sha = (sha_raw or b"-").decode("ascii", "replace").strip()[:40]
    readme = (api(f"/repos/{full}/readme", accept="application/vnd.github.raw") or b"").decode("utf-8", "replace")
    cut = len(readme) > README_CAP
    readme = readme[:README_CAP]
    where = f"/repos/{full}/git/trees/{urllib.parse.quote(branch)}"
    try:
        tree, whole = api_json(where + "?recursive=1") or {}, True
        if tree.get("truncated"):
            raise ValueError("truncated")
    except ValueError:
        tree, whole = api_json(where) or {}, False
    paths = [t["path"] + ("/" if t.get("type") == "tree" else "") for t in tree.get("tree", []) if t["path"].count("/") <= 1]
    rel = api_json(f"/repos/{full}/releases/latest")
    wanted = guides([t["path"] for t in tree.get("tree", []) if t.get("type") == "blob"], words)
    saved, room = [], GUIDES_CAP
    for p, text in texts(full, branch, wanted[:GUIDES]):
        if room > 0:
            saved.append((p, text[:min(GUIDE_CAP, room)], len(text)))
            room -= len(saved[-1][1])
    manifests = []
    for p in [p for p in paths if "/" not in p.rstrip("/") and MANIFESTS.search(p)][:4]:
        got = api_json(f"/repos/{full}/contents/{urllib.parse.quote(p)}?ref={urllib.parse.quote(branch)}")
        if got and got.get("encoding") == "base64":
            text = base64.b64decode(got.get("content") or "").decode("utf-8", "replace")
            manifests.append((p, text[:MANIFEST_CAP]))
    lic = (r.get("license") or {}).get("spdx_id") or "-"
    head = [f"# {full}", "", f"url: https://github.com/{full}",
            f"description: {clean(r.get('description') or '-', 500)}",
            f"stars: {r.get('stargazers_count', 0)}; forks: {r.get('forks_count', 0)}; open issues and pull requests: "
            f"{r.get('open_issues_count', 0)}; license: {lic}",
            f"created: {day(r.get('created_at'))}; pushed: {day(r.get('pushed_at'))}; archived: {'yes' if r.get('archived') else 'no'}",
            f"default branch: {branch}; commit: {sha}",
            f"topics: {', '.join(r.get('topics') or []) or '-'}",
            f"latest release: {clean(rel.get('tag_name'), 80)} ({day(rel.get('published_at'))})" if rel else "latest release: -",
            f"homepage: {clean(r.get('homepage') or '-', 200)}"]
    shape = "two levels" if whole else "top level only: the full tree is too large"
    tail_tree = ["", f"## Tree ({shape}{', cut at ' + str(TREE_CAP) if len(paths) > TREE_CAP else ''})", ""]
    tail_tree += [f"- {p}" for p in paths[:TREE_CAP]] or ["- (empty)"]
    tail_man = []
    for p, text in manifests:
        tail_man += ["", f"## Manifest: {p}", "", "```", *text.replace("```", "'''").splitlines(), "```"]
    left = [p for p in wanted if p not in {x[0] for x in saved}]
    if left:
        tail_man += ["", "## Instruction files not saved", "", *[f"- {p}" for p in left[:40]]]
        tail_man += [f"- and {len(left) - 40} more"] if len(left) > 40 else []
    for p, text, size in saved:
        cut_at = f" (cut at {len(text)} of {size} characters)" if len(text) < size else ""
        tail_man += ["", f"## Instructions: {p}{cut_at}", "", "````", *text.replace("````", "''''").splitlines(), "````"]
    pre = head + ["", "## README benchmark-like headings", ""]
    body = ["", "## README" + (f" (cut at {README_CAP} characters)" if cut else ""), ""]
    lines_readme = readme.splitlines()
    heads = [(i, l) for i, l in enumerate(lines_readme) if re.match(r"\s{0,3}(#{1,6}\s|<h[1-6]\b)", l, re.I) and BENCH.search(l)]
    marks_n = max(1, len(heads))
    start = len(pre) + marks_n + len(tail_tree) + len(tail_man) + len(body) + 1
    marks = [f"- line {start + i}: {clean(l, 120)}" for i, l in heads] or ["- none"]
    text = "\n".join(pre + marks + tail_tree + tail_man + body + lines_readme) + "\n"
    return text, int(r.get("stargazers_count") or 0), sha, r


def read_index(sources):
    path = sources / "index.tsv"
    if not path.is_file():
        return []
    lines = path.read_text(encoding="utf-8-sig", errors="replace").splitlines()[1:]
    return [dict(zip(INDEX_HEAD, c)) for c in (l.split("\t") for l in lines) if len(c) == len(INDEX_HEAD)]


def digest(topic, names, refresh=False):
    sources = topic / "sources"
    folder = sources / "repos"
    ok = failed = 0
    words = plan_words(topic)
    for name in names:
        file = folder / f"{name.replace('/', '--')}.md"
        rel = f"repos/{file.name}"
        if file.is_file() and not refresh:
            m = re.search(r"^stars: (\d+)", file.read_text(encoding="utf-8", errors="replace"), re.M)
            print(f"OK\t{name}\tsources/{rel}\t{m.group(1) if m else '-'}\treused")
            ok += 1
            continue
        try:
            text, stars, sha, r = digest_text(name, words)
        except (Fail, ValueError, KeyError) as e:
            print(f"FAIL\t{name}\t{clean(e, 120)}")
            failed += 1
            continue
        folder.mkdir(parents=True, exist_ok=True)
        index = sources / "index.tsv"
        head = "" if index.is_file() else "\t".join(INDEX_HEAD) + "\n"
        url = f"https://github.com/{r['full_name']}"
        fetched = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
        cells = [f"repo-{name.replace('/', '--').lower()}", url, url, fetched, day(r.get("created_at")), day(r.get("pushed_at")),
                 "github-api", f"commit {sha[:12]}", "self-reported", rel]
        with index.open("a", encoding="utf-8", newline="") as out:
            file.write_text(text, encoding="utf-8", newline="")
            out.write(head + "\t".join(clean(c, 500) or "-" for c in cells) + "\n")
        print(f"OK\t{name}\tsources/{rel}\t{stars}")
        ok += 1
    print(f"DIGESTS\t{ok}\t{failed}")
    return ok > 0


PY_PREFER = ("source", "repository", "code", "source code", "github", "homepage")
GH_URL = re.compile(r"github\.com[/:]([A-Za-z0-9][A-Za-z0-9-]*)/([A-Za-z0-9._-]+?)(?:\.git)?(?:[/#?]|$)")
NAME = re.compile(r"\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
_reg_last = {}


def py_name(s):
    return re.sub(r"[-_.]+", "-", s.lower())


def quoted(text):
    return re.findall(r"""["']([^"'\n]+)["']""", text)


def section(text, head):
    """The lines of a TOML table, up to the next table header."""
    m = re.search(rf"(?m)^\[{re.escape(head)}\]\s*$(.*?)(?=^\[|\Z)", text, re.S)
    return m.group(1) if m else ""


def manifest_deps(digest):
    """{"<ecosystem>:<name>"} named as runtime dependencies by the manifests of one digest."""
    out = set()
    for path, body in re.findall(r"(?m)^## Manifest: (\S+)\n\n```\n(.*?)\n```$", digest, re.S):
        base = path.rsplit("/", 1)[-1].lower()
        if base == "package.json":
            try:
                deps = json.loads(body).get("dependencies") or {}
            except (ValueError, AttributeError):
                deps = {}
            out |= {f"npm:{k.lower()}" for k in deps if isinstance(k, str)}
        elif base == "cargo.toml":
            out |= {f"cargo:{m.group(1).lower()}" for line in section(body, "dependencies").splitlines() if (m := re.match(r"([A-Za-z0-9_-]+)\s*=", line))}
        elif base == "go.mod":
            for mod in re.findall(r"(?m)^\s*(?:require\s+)?([a-z0-9.-]+\.[a-z]+/[^\s]+)\s+v\S+", body):
                g = re.match(r"(github\.com/[^/]+/[^/]+)", mod)
                out.add(f"go:{g.group(1) if g else mod}")
        else:
            items = []
            if base.startswith("requirements"):
                items = [l for l in body.splitlines() if l.strip() and not l.lstrip().startswith(("#", "-")) and "://" not in l]
            elif base == "pyproject.toml":
                for block in re.findall(r"(?ms)^\s*dependencies\s*=\s*\[(.*?)\]\s*(?:$|[,)#])", body):
                    items += quoted(block)
                items += [m.group(1) for line in section(body, "tool.poetry.dependencies").splitlines()
                          if (m := re.match(r"([A-Za-z0-9][A-Za-z0-9._-]*)\s*=", line)) and m.group(1).lower() != "python"]
            elif base == "setup.py":
                for block in re.findall(r"install_requires\s*=\s*\[(.*?)\]\s*(?:$|[,)#])", body, re.S | re.M):
                    items += quoted(block)
            out |= {f"pypi:{py_name(m.group(1))}" for i in items if (m := NAME.match(i))}
    return out


def registry(url):
    """JSON from a package registry (no token is ever sent), None on 404; raises Fail."""
    host = urllib.parse.urlsplit(url).hostname
    wait = _reg_last.get(host, float("-inf")) + 0.3 - time.monotonic()
    if wait > 0:
        time.sleep(wait)
    _reg_last[host] = time.monotonic()
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=20) as r:
            return json.loads(r.read(CAP))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise Fail(f"http {e.code}") from None
    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as e:
        raise Fail(clean(getattr(e, "reason", e), 80)) from None


def gh_repo(*urls):
    for u in urls:
        if isinstance(u, str) and (m := GH_URL.search(u)):
            return f"{m.group(1)}/{m.group(2)}"
    return None


def same_name(name):
    """The most starred GitHub repository named like a package, for a registry entry that links none."""
    short = py_name(name.rsplit("/", 1)[-1])
    return next((r["repo"] for r in search(f"{name.rsplit('/', 1)[-1]} in:name", per_page=10)
                 if py_name(r["repo"].split("/")[1]) == short), None)


def repo_of(dep):
    """owner/name of a dependency's GitHub repository: the one its registry links, else the most starred repository
    of the same name; None when there is neither."""
    kind, name = dep.split(":", 1)
    if kind == "go":
        return gh_repo(name + "/")
    return linked(kind, name) or same_name(name)


def linked(kind, name):
    """owner/name of the GitHub repository a registry entry links, or None."""
    if kind == "pypi":
        info = (registry(f"https://pypi.org/pypi/{urllib.parse.quote(name)}/json") or {}).get("info") or {}
        urls = info.get("project_urls") or {}
        ranked = sorted(urls.items(), key=lambda kv: next((i for i, k in enumerate(PY_PREFER) if kv[0].lower() == k), len(PY_PREFER)))
        return gh_repo(*[v for _, v in ranked], info.get("home_page"))
    if kind == "npm":
        doc = registry(f"https://registry.npmjs.org/{urllib.parse.quote(name, safe='@')}") or {}
        rep = doc.get("repository")
        rep = rep.get("url") if isinstance(rep, dict) else rep
        if isinstance(rep, str) and re.fullmatch(r"(github:)?[\w.-]+/[\w.-]+", rep):
            rep = "github.com/" + rep.removeprefix("github:")
        return gh_repo(rep, doc.get("homepage"))
    if kind == "cargo":
        crate = (registry(f"https://crates.io/api/v1/crates/{urllib.parse.quote(name)}") or {}).get("crate") or {}
        return gh_repo(crate.get("repository"), crate.get("homepage"))
    return None


CAND_COLS = ("repo", "stars", "created", "pushed", "rising", "hits", "found", "license", "archived", "description")


def deps(topic, least, top, terms, today=None):
    today = today or datetime.date.today()
    since = (today - datetime.timedelta(days=RISING_DAYS)).isoformat()
    counts = {}
    for f in sorted((topic / "sources" / "repos").glob("*.md")):
        for d in manifest_deps(f.read_text(encoding="utf-8", errors="replace")):
            counts[d] = counts.get(d, 0) + 1
    common = sorted(((d, n) for d, n in counts.items() if n >= least), key=lambda x: (-x[1], x[0]))[:top]
    path = topic / "scan" / "candidates.tsv"
    lines = path.read_text(encoding="utf-8").splitlines() if path.is_file() else ["\t".join(CAND_COLS)]
    rows = {c[0].lower(): dict(zip(CAND_COLS, c)) for c in (l.split("\t") for l in lines[1:]) if len(c) == len(CAND_COLS)}
    mapped = []
    for d, n in common:
        if egress_hit(d, terms):
            print(f"SKIP\t{clean(d, 80)}\t{n}\tegress term")
            continue
        try:
            repo = repo_of(d)
        except Fail as e:
            print(f"DEP\t{clean(d, 80)}\t{n}\t-\tlookup failed: {e}")
            continue
        if not repo:
            print(f"DEP\t{clean(d, 80)}\t{n}\t-\tno repository")
            continue
        mapped.append((d, n, repo))
    unknown = list(dict.fromkeys(r for _, _, r in mapped if r.lower() not in rows))
    got = {}
    if unknown:
        try:
            if token():
                found = facts(unknown)
            else:
                found = [row_of(x) for n in unknown if (x := api_json(f"/repos/{n}"))]
            got = {r.get("asked", r["repo"]).lower(): r for r in found}
        except Fail as e:
            print(f"FAIL\tfacts\t{len(unknown)} repositories\t{e}")
    added = 0
    for d, n, repo in mapped:
        how = f"dep:{d} in {n} digests"
        key = repo.lower()
        if key in got and got[key]["repo"].lower() in rows:
            key = got[key]["repo"].lower()
        if key in rows:
            status = "known"
        elif key in got:
            r = got[key]
            key = r["repo"].lower()
            rows[key] = {**{c: str(r.get(c, "-")) for c in CAND_COLS}, "rising": "yes" if r["created"] != "-" and r["created"] >= since else "no",
                         "hits": "0", "found": "", "archived": r["archived"]}
            status, added = "new", added + 1
        else:
            print(f"DEP\t{clean(d, 80)}\t{n}\t{repo}\tno facts")
            continue
        row = rows[key]
        found_list = [x for x in row["found"].split("; ") if x and x != "-"]
        if how not in found_list:
            row["found"] = "; ".join(found_list + [how])
        print(f"DEP\t{clean(d, 80)}\t{n}\t{row['repo']}\t{status}")
    if not mapped:
        print(f"CANDIDATES\t{len(rows)}\t0 added\t-")
        return False
    order = sorted(rows.values(), key=lambda r: (-int(r["stars"]) if str(r["stars"]).isdigit() else 0, r["repo"].lower()))
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(["\t".join(CAND_COLS)] + ["\t".join(clean(r[c], 300) or "-" for c in CAND_COLS) for r in order]) + "\n",
                    encoding="utf-8", newline="")
    print(f"CANDIDATES\t{len(rows)}\t{added} added\t{path}")
    return True


def main(argv=None):
    p = argparse.ArgumentParser(prog="repos.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--version", action="version", version=VERSION)
    sub = p.add_subparsers(dest="cmd", required=True)
    d = sub.add_parser("discover", help="find candidate repositories from a plan and write scan/candidates.tsv")
    d.add_argument("topic", help="topic folder")
    d.add_argument("--plan", required=True, help="plan JSON: queries, topics, awesome, code")
    k = sub.add_parser("rank", help="score the candidates the readers found relevant and write scan/ranked.tsv")
    k.add_argument("topic", help="topic folder")
    g = sub.add_parser("digest", help="save one digest per repository under sources/repos/")
    g.add_argument("topic", help="topic folder")
    g.add_argument("repos", nargs="*", help="owner/name")
    g.add_argument("--list", help="a file with one owner/name per line (the first tab-separated cell)")
    g.add_argument("--refresh", action="store_true", help="fetch again even when a digest is saved")
    e = sub.add_parser("deps", help="add the repositories of the dependencies most digests share to scan/candidates.tsv")
    e.add_argument("topic", help="topic folder")
    e.add_argument("--min", type=int, default=3, help="digests that must name a dependency (default 3)")
    e.add_argument("--top", type=int, default=30, help="most dependencies looked up (default 30)")
    a = p.parse_args(argv)
    topic = Path(a.topic).expanduser()
    if a.cmd == "rank":
        return 0 if rank(topic) else 1
    try:
        terms = egress_terms()
    except Exception as e:
        print(f"FAIL\tegress\tcannot read the term list: {clean(e)}")
        return 2
    if a.cmd == "deps":
        return 0 if deps(topic, max(1, a.min), max(1, a.top), terms) else 1
    if a.cmd == "discover":
        try:
            plan = load_plan(a.plan)
        except (OSError, ValueError) as e:
            print(f"FAIL\tplan\t{clean(e)}")
            return 2
        for text in plan["queries"] + plan["topics"] + plan["awesome"] + plan["code"]:
            hit = egress_hit(text, terms)
            if hit:
                print(f"FAIL\t{clean(text, 80)}\tegress: '{hit[0]}' is listed in {hit[1]}; use a generic problem statement")
                return 2
        return 0 if discover(topic, plan) else 1
    names = list(a.repos)
    if a.list:
        try:
            lines = Path(a.list).read_text(encoding="utf-8-sig").splitlines()
        except OSError as e:
            print(f"FAIL\tlist\t{clean(e)}")
            return 2
        names += [l.split("\t")[0].strip() for l in lines if l.strip() and not l.startswith(("#", "repo\t"))]
    names = list(dict.fromkeys(names))
    bad = [n for n in names if not REPO.fullmatch(n)]
    if bad or not names:
        print(f"FAIL\trepos\t{'not owner/name: ' + clean(bad[0], 80) if bad else 'no repositories given'}")
        return 2
    for n in names:
        hit = egress_hit(n, terms)
        if hit:
            print(f"FAIL\t{clean(n, 80)}\tegress: '{hit[0]}' is listed in {hit[1]}")
            return 2
    return 0 if digest(topic, names, a.refresh) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    sys.exit(main())

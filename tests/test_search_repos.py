import base64, contextlib, datetime, io, json, tempfile, unittest
from pathlib import Path
from unittest import mock

from search_fix import load

m = load("scripts/search/repos.py")
TODAY = datetime.date(2026, 12, 8)


def repo(name, stars, created="2020-01-01", fork=False, desc="d"):
    return {"full_name": name, "stargazers_count": stars, "created_at": f"{created}T00:00:00Z",
            "pushed_at": "2026-11-30T00:00:00Z", "license": {"spdx_id": "MIT"}, "archived": False, "fork": fork,
            "description": desc}


class Fake:
    """api() stand-in: answers by path and records the calls."""

    def __init__(self, routes):
        self.routes, self.calls = routes, []

    def __call__(self, path, kind="core", accept="application/vnd.github+json", body=None):
        self.calls.append((path, kind))
        for prefix, value in self.routes:
            if path.startswith(prefix) and (body is None or prefix == "/graphql"):
                v = value(path, body) if callable(value) else value
                return None if v is None else (v if isinstance(v, bytes) else json.dumps(v).encode())
        raise AssertionError(f"unexpected call {path}")


def run(argv):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = m.main(argv)
    return code, out.getvalue()


class DiscoverTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.plan = self.tmp / "plan.json"
        p = [mock.patch.object(m, "egress_terms", lambda cwd=None: [("secretproj", "test")]),
             mock.patch.object(m.datetime, "date", wraps=datetime.date)]
        for x in p:
            x.start()
            self.addCleanup(x.stop)
        m.datetime.date.today = lambda: TODAY

    def plan_of(self, **kw):
        self.plan.write_text(json.dumps(kw), encoding="utf-8")
        return str(self.plan)

    def graphql(self, path, body):
        return {"data": {"r0": {"nameWithOwner": "list/linked", "stargazerCount": 50, "createdAt": "2019-05-01T00:00:00Z",
                                "pushedAt": "2026-01-01T00:00:00Z", "isArchived": True, "isFork": False,
                                "description": "linked", "licenseInfo": None}}}

    def test_merges_marks_rising_and_drops_only_forks_and_the_starless(self):
        def search(path, body):
            if "created%3A%3E%3D2025-12-08" in path:
                return {"items": [repo("new/fresh", 5, "2026-03-01"), repo("big/one", 900)]}
            if "topic%3Adiarization" in path:
                return {"items": [repo("big/one", 900), repo("mid/two", 300)]}
            return {"items": [repo("big/one", 900), repo("mid/two", 300), repo("x/forked", 999, fork=True), repo("low/three", 1), repo("none/four", 0)]}
        fake = Fake([("/search/repositories", search), ("/search/code", {"items": [{"repository": {"full_name": "mid/two"}}]}),
                     ("/repos/list/awesome/readme", b"- [a](https://github.com/list/linked) [b](https://github.com/topics/x)"),
                     ("/graphql", self.graphql)])
        with mock.patch.object(m, "api", fake), mock.patch.object(m, "token", lambda: "t"):
            code, out = run(["discover", str(self.tmp), "--plan", self.plan_of(queries=["meeting diarization"], topics=["diarization"],
                                                                                  awesome=["list/awesome"], code=["pyannote filename:requirements.txt"])])
        self.assertEqual(code, 0, out)
        rows = [l.split("\t") for l in (self.tmp / "scan/candidates.tsv").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(rows[0][:6], ["repo", "stars", "created", "pushed", "rising", "hits"])
        got = {r[0]: r for r in rows[1:]}
        self.assertEqual(list(got), ["big/one", "mid/two", "list/linked", "new/fresh", "low/three"])
        self.assertEqual(got["new/fresh"][4], "yes")
        self.assertEqual(got["big/one"][5], "3")  # query, rising, topic
        self.assertIn("code:pyannote filename:requirements.txt", got["mid/two"][6])
        self.assertNotIn("x/forked", got)
        self.assertIn("CANDIDATES\t5\t1\t", out)
        self.assertIn("1 without a star left out", out)

    def ranked(self, replies, rows=(("big/other", 90000, "a chat app"), ("mid/fix", 300, "repair broken text"), ("low/fix", 2, "repair broken text encoding"))):
        fake = Fake([("/search/repositories", {"items": [repo(n, s, desc=d) for n, s, d in rows]})])
        (self.tmp / "scan").mkdir(exist_ok=True)
        self.plan = self.tmp / "scan/plan.json"
        with mock.patch.object(m, "api", fake), mock.patch.object(m, "token", lambda: "t"):
            run(["discover", str(self.tmp), "--plan", self.plan_of(queries=["repair text encoding"])])
        for i, text in enumerate(replies):
            (self.tmp / f"scan/relevant-{i}.txt").write_text(text, encoding="utf-8")
        return run(["rank", str(self.tmp)])

    def test_rank_drops_what_no_reader_chose_and_adds_two_scores_out_of_100(self):
        code, out = self.ranked(["Lines: 1-2\nmid/fix\n", "Lines: 3-3\nlow/fix\n"])
        self.assertEqual(code, 0, out)
        rows = [l.split("\t") for l in (self.tmp / "scan/ranked.tsv").read_text(encoding="utf-8").splitlines()]
        self.assertEqual(rows[0][:5], ["score", "star_score", "match_score", "repo", "stars"])
        got = {r[3]: [int(x) for x in r[:3]] for r in rows[1:]}
        self.assertEqual(set(got), {"mid/fix", "low/fix"})
        self.assertEqual((got["mid/fix"][1], got["low/fix"][2]), (100, 100))
        self.assertEqual(got["low/fix"][1], 19)  # ln 3 over ln 301
        self.assertNotIn("90000", (self.tmp / "scan/screen.tsv").read_text(encoding="utf-8"))

    def test_rank_stops_on_unread_lines_and_unknown_names(self):
        code, out = self.ranked(["Lines: 1-2\nmid/fix\n"])
        self.assertEqual(code, 1)
        self.assertIn("1 lines of screen.tsv read by nobody, from line 3", out)
        code, out = self.ranked(["Lines: 1-3\nmade/up\n"])
        self.assertEqual(code, 1)
        self.assertIn("not in screen.tsv: relevant-0.txt: made/up", out)

    def test_a_new_discover_drops_the_replies_on_the_old_list(self):
        self.ranked(["Lines: 1-3\nmid/fix\n"])
        code, out = self.ranked([])
        self.assertEqual(code, 1)
        self.assertIn("3 lines of screen.tsv read by nobody", out)
        self.assertFalse((self.tmp / "scan/ranked.tsv").exists())

    def test_awesome_links_get_their_facts(self):
        fake = Fake([("/repos/list/awesome/readme", b"see https://github.com/list/linked."), ("/graphql", self.graphql)])
        with mock.patch.object(m, "api", fake), mock.patch.object(m, "token", lambda: "t"):
            code, out = run(["discover", str(self.tmp), "--plan", self.plan_of(awesome=["list/awesome"])])
        self.assertEqual(code, 0, out)
        line = (self.tmp / "scan/candidates.tsv").read_text(encoding="utf-8").splitlines()[1].split("\t")
        self.assertEqual(line[:2] + line[6:9], ["list/linked", "50", "awesome:list/awesome", "-", "yes"])

    def test_without_a_token_code_and_awesome_are_skipped(self):
        fake = Fake([("/search/repositories", {"items": [repo("a/b", 1)]})])
        with mock.patch.object(m, "api", fake), mock.patch.object(m, "token", lambda: ""):
            code, out = run(["discover", str(self.tmp), "--plan", self.plan_of(queries=["q"], code=["lib filename:go.mod"])])
        self.assertEqual(code, 0, out)
        self.assertIn("SKIP\tcode\tlib filename:go.mod\tno GitHub token", out)
        self.assertNotIn("/search/code", " ".join(p for p, _ in fake.calls))

    def test_a_listed_term_stops_before_any_request(self):
        fake = Fake([])
        with mock.patch.object(m, "api", fake):
            code, out = run(["discover", str(self.tmp), "--plan", self.plan_of(queries=["SecretProj recorder"])])
        self.assertEqual((code, fake.calls), (2, []))
        self.assertIn("egress: 'secretproj'", out)

    def test_a_plan_with_no_search_is_refused(self):
        code, out = run(["discover", str(self.tmp), "--plan", self.plan_of(queries=[])])
        self.assertEqual(code, 2)
        self.assertIn("FAIL\tplan\tthe plan names no search", out)


README = "# Tool\n\nIntro.\n\n## Benchmarks\n\nWER 7.1 on AMI.\n\n<h2 align=\"left\">Speed results</h2>\n\n## Usage\n\nrun it\n"


class DigestTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        p = mock.patch.object(m, "egress_terms", lambda cwd=None: [])
        p.start()
        self.addCleanup(p.stop)
        info = {**repo("Own/Tool", 1234, "2024-02-02"), "default_branch": "main", "forks_count": 7, "open_issues_count": 3,
                "topics": ["asr"], "homepage": ""}
        tree = {"tree": [{"path": "src", "type": "tree"}, {"path": "src/a.py", "type": "blob"}, {"path": "src/x/deep.py", "type": "blob"},
                         {"path": "requirements.txt", "type": "blob"}, {"path": "docs/requirements.txt", "type": "blob"}]}
        self.fake = Fake([("/repos/Own/Tool/commits/main", b"abc123def4567890"), ("/repos/Own/Tool/readme", README.encode()),
                          ("/repos/Own/Tool/git/trees/main", tree), ("/repos/Own/Tool/releases/latest", {"tag_name": "v2.0", "published_at": "2026-10-01T00:00:00Z"}),
                          ("/repos/Own/Tool/contents/requirements.txt", {"encoding": "base64", "content": base64.b64encode(b"pyannote.audio>=3\n").decode()}),
                          ("/repos/Own/Tool", info), ("/repos/gone/away", None)])

    def test_digest_holds_facts_tree_manifest_and_readme_with_heading_lines(self):
        with mock.patch.object(m, "api", self.fake):
            code, out = run(["digest", str(self.tmp), "Own/Tool"])
        self.assertEqual(code, 0, out)
        text = (self.tmp / "sources/repos/Own--Tool.md").read_text(encoding="utf-8")
        lines = text.splitlines()
        for want in ("# Own/Tool", "stars: 1234; forks: 7; open issues and pull requests: 3; license: MIT",
                     "default branch: main; commit: abc123def4567890", "latest release: v2.0 (2026-10-01)", "- src/a.py",
                     "## Manifest: requirements.txt", "pyannote.audio>=3", "WER 7.1 on AMI."):
            self.assertIn(want, lines)
        self.assertNotIn("- src/x/deep.py", lines)  # deeper than two levels
        self.assertNotIn("## Manifest: docs/requirements.txt", lines)  # root manifests only
        marks = [int(l.split()[2].rstrip(":")) for l in lines if l.startswith("- line ")]
        self.assertEqual([lines[n - 1] for n in marks], ["## Benchmarks", '<h2 align="left">Speed results</h2>'])  # grep -n lines
        index = (self.tmp / "sources/index.tsv").read_text(encoding="utf-8").splitlines()
        self.assertEqual(index[0].split("\t"), list(m.INDEX_HEAD))
        row = dict(zip(m.INDEX_HEAD, index[1].split("\t")))
        self.assertEqual((row["url"], row["extraction"], row["version"], row["files"]),
                         ("https://github.com/Own/Tool", "github-api", "commit abc123def456", "repos/Own--Tool.md"))
        self.assertIn("OK\tOwn/Tool\tsources/repos/Own--Tool.md\t1234", out)

    def test_a_plugins_instruction_files_are_saved_plan_words_first_and_copies_once(self):
        blobs = ["skills/deep-research/SKILL.md", ".codex/skills/deep-research/SKILL.md", "agents/research-searcher.md", "skills/logo/SKILL.md",
                 "tests/fixtures/agents/research-x.md", "skills/README.md"]
        (self.tmp / "scan").mkdir()
        (self.tmp / "scan/plan.json").write_text('{"queries": ["deep research agent"]}', encoding="utf-8")
        asked = []

        def graphql(path, body):
            asked.append(body["query"])
            return {"data": {"r": {"f0": {"text": "Step 1\n" + "x" * m.GUIDE_CAP}, "f1": {"text": "Search twice."}}}}
        routes = [r for r in self.fake.routes if r[0] != "/repos/Own/Tool/git/trees/main"]
        routes = [("/repos/Own/Tool/git/trees/main", {"tree": [{"path": p, "type": "blob"} for p in blobs]}), ("/graphql", graphql)] + routes
        with mock.patch.object(m, "api", Fake(routes)), mock.patch.object(m, "token", lambda: "t"):
            self.assertEqual(run(["digest", str(self.tmp), "Own/Tool"])[0], 0)
        lines = (self.tmp / "sources/repos/Own--Tool.md").read_text(encoding="utf-8").splitlines()
        self.assertIn("## Instructions: skills/deep-research/SKILL.md (cut at 12000 of 12007 characters)", lines)
        self.assertIn("## Instructions: agents/research-searcher.md", lines)
        self.assertIn("Search twice.", lines)
        self.assertEqual((len(asked), "logo" in asked[0], ".codex" in asked[0], "fixtures" in asked[0]), (1, False, False, False))
        marks = [int(l.split()[2].rstrip(":")) for l in lines if l.startswith("- line ")]
        self.assertEqual(lines[marks[0] - 1], "## Benchmarks")

    def test_without_a_token_the_instruction_files_are_listed_only(self):
        routes = [("/repos/Own/Tool/git/trees/main", {"tree": [{"path": "SKILL.md", "type": "blob"}]})] + [r for r in self.fake.routes if "git/trees" not in r[0]]
        with mock.patch.object(m, "api", Fake(routes)), mock.patch.object(m, "token", lambda: ""):
            self.assertEqual(run(["digest", str(self.tmp), "Own/Tool"])[0], 0)
        text = (self.tmp / "sources/repos/Own--Tool.md").read_text(encoding="utf-8")
        self.assertIn("## Instruction files not saved\n\n- SKILL.md\n", text)

    def test_a_tree_too_large_to_read_falls_back_to_the_top_level(self):
        routes = [r for r in self.fake.routes if r[0] != "/repos/Own/Tool/git/trees/main"]
        big = b'{"sha": "x", "tree": [{"path": "a", "type": "blob"}, {"path": "unterminated'
        top = {"tree": [{"path": "src", "type": "tree"}, {"path": "requirements.txt", "type": "blob"}], "truncated": False}
        routes.insert(0, ("/repos/Own/Tool/git/trees/main", lambda path, body: big if "recursive" in path else top))
        with mock.patch.object(m, "api", Fake(routes)):
            code, out = run(["digest", str(self.tmp), "Own/Tool"])
        self.assertEqual(code, 0, out)
        lines = (self.tmp / "sources/repos/Own--Tool.md").read_text(encoding="utf-8").splitlines()
        self.assertIn("## Tree (top level only: the full tree is too large)", lines)
        self.assertIn("- src/", lines)
        self.assertIn("## Manifest: requirements.txt", lines)

    def test_a_saved_digest_is_reused_without_requests(self):
        with mock.patch.object(m, "api", self.fake):
            run(["digest", str(self.tmp), "Own/Tool"])
            self.fake.calls.clear()
            code, out = run(["digest", str(self.tmp), "Own/Tool"])
        self.assertEqual((code, self.fake.calls), (0, []))
        self.assertIn("\t1234\treused", out)
        self.assertEqual(len((self.tmp / "sources/index.tsv").read_text(encoding="utf-8").splitlines()), 2)

    def test_a_missing_repository_fails_alone(self):
        lst = self.tmp / "picked.tsv"
        lst.write_text("repo\tstars\ngone/away\t1\nOwn/Tool\t2\n", encoding="utf-8")
        with mock.patch.object(m, "api", self.fake):
            code, out = run(["digest", str(self.tmp), "--list", str(lst)])
        self.assertEqual(code, 0)
        self.assertIn("FAIL\tgone/away\tnot found", out)
        self.assertIn("DIGESTS\t1\t1", out)

    def test_bad_names_are_refused(self):
        code, out = run(["digest", str(self.tmp), "../etc"])
        self.assertEqual(code, 2)


def digest_md(name, manifests):
    parts = [f"# {name}", "", f"url: https://github.com/{name}", "stars: 1", "", "## Tree (two levels)", "", "- a"]
    for path, body in manifests:
        parts += ["", f"## Manifest: {path}", "", "```", *body.splitlines(), "```"]
    return "\n".join(parts + ["", "## README", "", "x"]) + "\n"


PYPROJECT = """[project]
name = "x"
dependencies = [
    "faster-whisper>=1.2.0",
    "pyannote.audio>=3",
    "Torch~=2.8; sys_platform == 'linux'",
]
[tool.poetry.dependencies]
python = "^3.10"
Ollama_Client = "^1"
"""

CARGO = '[package]\nname = "z"\n[dependencies]\nwhisper-rs = "0.1"\nserde = { version = "1" }\n[dev-dependencies]\ncriterion = "0.5"\n'
GOMOD = "module x\nrequire (\n\tgithub.com/ggerganov/whisper.cpp/bindings/go v0.0.0\n\tgolang.org/x/text v0.1\n)\nrequire github.com/a/b v1\n"
COLS = "repo\tstars\tcreated\tpushed\trising\thits\tfound\tlicense\tarchived\tdescription\n"


class DepsTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        p = mock.patch.object(m, "egress_terms", lambda cwd=None: [])
        p.start()
        self.addCleanup(p.stop)

    def test_manifest_parsing(self):
        got = m.manifest_deps(digest_md("a/b", [
            ("pyproject.toml", PYPROJECT),
            ("requirements.txt", "# c\n-r base.txt\nopenai-whisper==2\ngit+https://x/y\nNumPy\n"),
            ("setup.py", "setup(install_requires=['nemo_toolkit[asr]>=2', \"tqdm\"])"),
            ("package.json", '{"dependencies": {"@xenova/transformers": "^2", "ollama": "1"}, "devDependencies": {"eslint": "9"}}'),
            ("Cargo.toml", CARGO), ("go.mod", GOMOD)]))
        self.assertEqual(got, {"pypi:faster-whisper", "pypi:pyannote-audio", "pypi:torch", "pypi:ollama-client",
                               "pypi:openai-whisper", "pypi:numpy", "pypi:nemo-toolkit", "pypi:tqdm",
                               "npm:@xenova/transformers", "npm:ollama", "cargo:whisper-rs", "cargo:serde",
                               "go:github.com/ggerganov/whisper.cpp", "go:golang.org/x/text", "go:github.com/a/b"})

    def test_deps_counts_maps_and_merges_into_candidates(self):
        folder = self.tmp / "sources/repos"
        folder.mkdir(parents=True)
        for i in range(3):
            req = "faster-whisper\n" + ("pyannote.audio\n" if i else "rare-lib\n")
            (folder / f"o--r{i}.md").write_text(digest_md(f"o/r{i}", [("requirements.txt", req),
                                                                     ("go.mod", "require github.com/ggml-org/whisper.cpp v1\n")]), encoding="utf-8")
        (self.tmp / "scan").mkdir()
        (self.tmp / "scan/candidates.tsv").write_text(
            COLS + "ggml-org/whisper.cpp\t40000\t2022-09-25\t2026-12-01\tno\t1\tquery:q\tMIT\tno\tport\n", encoding="utf-8")
        pypi = {"faster-whisper": {"info": {"project_urls": {"Homepage": "https://example.org", "Source": "https://github.com/SYSTRAN/faster-whisper"}}},
                "pyannote-audio": {"info": {"project_urls": None, "home_page": "https://github.com/pyannote/pyannote-audio"}}}
        asked = []

        def registry(url):
            asked.append(url)
            return pypi.get(url.split("/pypi/")[1].split("/")[0]) if "/pypi/" in url else None
        rows = [m.row_of({"full_name": "SYSTRAN/faster-whisper", "stargazers_count": 20000, "created_at": "2023-02-11T00:00:00Z",
                          "pushed_at": "2026-11-01T00:00:00Z", "license": {"spdx_id": "MIT"}, "description": "ct2 whisper"})]
        with mock.patch.object(m, "registry", registry), mock.patch.object(m, "facts", lambda names: [r for r in rows if r["repo"] in names]), \
                mock.patch.object(m, "token", lambda: "t"):
            code, out = run(["deps", str(self.tmp), "--min", "2"])
        self.assertEqual(code, 0, out)
        self.assertIn("DEP\tpypi:faster-whisper\t3\tSYSTRAN/faster-whisper\tnew", out)
        self.assertIn("DEP\tgo:github.com/ggml-org/whisper.cpp\t3\tggml-org/whisper.cpp\tknown", out)
        self.assertIn("DEP\tpypi:pyannote-audio\t2\tpyannote/pyannote-audio\tno facts", out)
        self.assertFalse(any("rare-lib" in u for u in asked))  # under --min: never looked up
        got = {l.split("\t")[0]: l.split("\t") for l in (self.tmp / "scan/candidates.tsv").read_text(encoding="utf-8").splitlines()[1:]}
        self.assertEqual(got["SYSTRAN/faster-whisper"][6], "dep:pypi:faster-whisper in 3 digests")
        self.assertEqual(got["ggml-org/whisper.cpp"][6], "query:q; dep:go:github.com/ggml-org/whisper.cpp in 3 digests")
        self.assertEqual(list(got), ["ggml-org/whisper.cpp", "SYSTRAN/faster-whisper"])  # by stars

    def test_a_package_with_no_repository_link_is_found_by_its_name_and_a_moved_repository_by_its_old_name(self):
        folder = self.tmp / "sources/repos"
        folder.mkdir(parents=True)
        for i in range(3):
            (folder / f"o--r{i}.md").write_text(digest_md(f"o/r{i}", [("requirements.txt", "pyannote.audio\nnemo_toolkit\nlonely\n")]), encoding="utf-8")
        pypi = {"nemo-toolkit": {"info": {"project_urls": {"Source": "https://github.com/NVIDIA-NeMo/NeMo"}}},
                "pyannote-audio": {"info": {"project_urls": None, "home_page": None}}, "lonely": {"info": {}}}

        def registry(url):
            return pypi.get(url.split("/pypi/")[1].split("/")[0])

        def graphql(path, body):
            q = body["query"]
            data = {}
            for k, (owner, name) in enumerate(__import__("re").findall(r'repository\(owner: "([^"]+)", name: "([^"]+)"\)', q)):
                full = {"NVIDIA-NeMo/NeMo": "NVIDIA-NeMo/Speech"}.get(f"{owner}/{name}", f"{owner}/{name}")
                data[f"r{k}"] = {"nameWithOwner": full, "stargazerCount": 100, "createdAt": "2019-01-01T00:00:00Z", "pushedAt": "2026-11-01T00:00:00Z",
                                 "isArchived": False, "isFork": False, "description": "d", "licenseInfo": None}
            return {"data": data}
        search = {"items": [repo("someone/pyannote-audio-fork", 900), repo("pyannote/pyannote-audio", 8000), repo("x/other", 99999)]}
        fake = Fake([("/search/repositories", lambda p, b: search if "pyannote-audio" in __import__("urllib.parse").parse.unquote(p) else {"items": []}),
                     ("/graphql", graphql)])
        with mock.patch.object(m, "registry", registry), mock.patch.object(m, "api", fake), mock.patch.object(m, "token", lambda: "t"):
            code, out = run(["deps", str(self.tmp)])
        self.assertEqual(code, 0, out)
        self.assertIn("DEP\tpypi:nemo-toolkit\t3\tNVIDIA-NeMo/Speech\tnew", out)
        self.assertIn("DEP\tpypi:pyannote-audio\t3\tpyannote/pyannote-audio\tnew", out)  # same name, most stars
        self.assertIn("DEP\tpypi:lonely\t3\t-\tno repository", out)

    def test_registry_urls_by_ecosystem(self):
        seen = []

        def registry(url):
            seen.append(url)
            if "registry.npmjs.org" in url:
                return {"repository": {"url": "git+https://github.com/xenova/transformers.js.git"}}
            if "crates.io" in url:
                return {"crate": {"repository": "https://github.com/tazz4843/whisper-rs"}}
            return None
        with mock.patch.object(m, "registry", registry):
            self.assertEqual(m.repo_of("npm:@xenova/transformers"), "xenova/transformers.js")
            self.assertEqual(m.repo_of("cargo:whisper-rs"), "tazz4843/whisper-rs")
            self.assertEqual(m.repo_of("go:github.com/a/b/sub"), "a/b")
            self.assertIsNone(m.repo_of("go:golang.org/x/text"))
        self.assertIn("https://registry.npmjs.org/@xenova%2Ftransformers", seen)


if __name__ == "__main__":
    unittest.main()

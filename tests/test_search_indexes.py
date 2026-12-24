import contextlib, io, json, tempfile, time, unittest, urllib.error, urllib.parse
from pathlib import Path
from unittest import mock

from search_fix import load

m = load("scripts/search/indexes.py")


def oa(title, doi, cites, wid="W1"):
    return {"display_name": title, "publication_year": 2020, "cited_by_count": cites, "doi": doi and "https://doi.org/" + doi,
            "id": "https://openalex.org/" + wid}


def hub(*rows):
    return "".join(f'<li>\n<a href="/aihubdata/data/view.do?currMenu=115&amp;searchKeyword=x&dataSetSn={sn}">'
                   f'<p class="text">{name}</p><p><em>v</em></span>{views}</p></a></li>' for sn, name, views in rows)


class Web:
    """fetch() stand-in: answers by host and path, and records what was asked."""

    def __init__(self, **by):
        self.by, self.asked = by, []

    def __call__(self, url, end, headers=None):
        u = urllib.parse.urlsplit(url)
        args = dict(urllib.parse.parse_qsl(u.query))
        self.asked.append((u.hostname, args))
        reply = next((v for k, v in self.by.items() if k in (u.hostname + u.path).replace("-", "").replace(".", "")), None)
        reply = reply(args) if callable(reply) else reply
        if isinstance(reply, Exception):
            raise reply
        if reply is None:
            raise m.Fail("http 503")
        return reply if isinstance(reply, bytes) else reply.encode() if isinstance(reply, str) else json.dumps(reply).encode()


ATOM = ('<feed xmlns="http://www.w3.org/2005/Atom"><entry><id>http://arxiv.org/abs/2101.09624v3</id><title>A Review of\n Speaker '
        'Diarization Advances</title><published>2021-01-24T00:00:00Z</published></entry></feed>')


class IndexesTest(unittest.TestCase):
    def setUp(self):
        self.topic = Path(tempfile.mkdtemp())
        for p in (mock.patch.object(m, "egress_terms", lambda cwd=None: [("secretproj", "list.txt")]),
                  mock.patch.object(m.time, "sleep", lambda s: None), mock.patch.object(m, "token", lambda: "")):
            p.start()
            self.addCleanup(p.stop)

    def run_it(self, web, *argv):
        out = io.StringIO()
        with mock.patch.object(m, "fetch", web), contextlib.redirect_stdout(out):
            code = m.main(list(argv))
        return code, [l.split("\t") for l in out.getvalue().splitlines()]

    def rows(self, lines):
        return [l for l in lines if l[0] in ("in", "new")]

    def test_one_work_from_several_indexes_is_one_row_that_names_them(self):
        web = Web(openalex={"results": [oa("A Review of Speaker Diarization Advances", "10.1/x", 9)]},
                  crossref={"message": {"items": [{"DOI": "10.1/X", "title": ["A review of speaker diarization advances"], "is-referenced-by-count": 5}]}},
                  arxiv=ATOM)
        code, lines = self.run_it(web, "speaker diarization", "--kinds", "papers")
        self.assertEqual(code, 0)
        self.assertEqual(self.rows(lines), [["new", "3", "A Review of Speaker Diarization Advances", "2020", "9", "10.1/x", "openalex,crossref,arxiv"]])
        self.assertIn(["FAIL", "europe-pmc", "speaker diarization", "http 503"], lines)

    def test_short_equal_titles_with_other_dois_stay_apart(self):
        web = Web(openalex={"results": [oa("Editorial", "10.1/a", 1, "W1"), oa("Editorial", "10.1/b", 1, "W2")]})
        self.assertEqual(len(self.rows(self.run_it(web, "x", "--kinds", "papers")[1])), 2)

    def test_a_much_cited_work_that_one_index_holds_does_not_sink(self):
        plain = [oa(f"Some ordinary paper number {i:02d}", f"10.1/{i}", 0, f"W{i}") for i in range(20)]
        canon = oa("The canon everybody cites here", "10.1/canon", 5000, "W99")
        items = [m.item(w["display_name"], 2020, w["cited_by_count"], w["doi"], w["id"]) for w in plain + [canon]]
        place = {cited: [g["doi"] for g in m.merge([("openalex", "canon everybody", items)], cited=cited)].index("10.1/canon") for cited in (False, True)}
        self.assertEqual(place[False], 20)
        self.assertLess(place[True], 10)

    def test_citations_do_not_lift_a_work_off_the_topic(self):
        items = [m.item("Citation verification for language models", 2026, 1, "10.1/fit"), m.item("The Stroop color and word test", 1935, 90000, "10.1/off")]
        got = m.merge([("openalex", "citation verification", items), ("crossref", "citation verification", items[::-1])], cited=True)
        self.assertEqual([g["doi"] for g in got], ["10.1/fit", "10.1/off"])

    def test_openalex_is_read_by_relevance_and_by_citations(self):
        web = Web(openalex=lambda a: {"results": [oa("Old canon of the field at large", "10.1/c", 99, "W2") if "sort" in a else oa("New work that fits the words", "10.1/n", 0, "W1")]})
        self.assertEqual({r[5] for r in self.rows(self.run_it(web, "field", "--kinds", "papers")[1])}, {"10.1/c", "10.1/n"})

    def test_a_korean_query_reaches_korean_data_and_skips_english_only_indexes(self):
        web = Web(aihuborkr=hub((1, "산불 영상", "9"), (464, "주요 영역별 회의 음성", "1,234")), datagokr='<a href="/data/15001659/fileData.do"><span class="title">회의 음성정보</span> </a>')
        code, lines = self.run_it(web, "회의 음성", "--kinds", "models,datasets")
        self.assertEqual(code, 0)
        self.assertEqual({h for h, _ in web.asked}, {"www.aihub.or.kr", "www.data.go.kr"})
        self.assertEqual(self.rows(lines)[0][2:6], ["주요 영역별 회의 음성", "-", "1234", "https://www.aihub.or.kr/aihubdata/data/view.do?dataSetSn=464"])
        self.assertIn("https://www.data.go.kr/data/15001659/fileData.do", [r[5] for r in self.rows(lines)])

    def test_ai_hub_is_read_past_its_first_page(self):
        first = hub(*((1000 + i, f"새 데이터 {i}", "5") for i in range(20)))
        web = Web(aihuborkr=lambda a: first if a["pageIndex"] == "1" else hub((123, "한국어 음성", "7")))
        with mock.patch.object(m, "fetch", web):
            got = m.ai_hub("한국어 음성", time.monotonic() + 5)
        self.assertEqual((got[0]["title"], [a["pageIndex"] for _, a in web.asked]), ("한국어 음성", ["1", "2"]))

    def test_what_the_topic_holds_is_marked_in_but_not_its_next_leads(self):
        (self.topic / "sources").mkdir()
        (self.topic / "sources/index.tsv").write_text("name\turl\nx\thttps://github.com/own/tool\n", encoding="utf-8")
        (self.topic / "map.md").write_text("## Sources\n10.1/held\n## Next leads\n- 10.1/lead\n", encoding="utf-8")
        web = Web(openalex={"results": [oa("Held work with a long title", "10.1/held", 1, "W1"), oa("Lead work with a long title", "10.1/lead", 1, "W2")]},
                  github={"items": [{"full_name": "own/tool", "html_url": "https://github.com/own/tool", "stargazers_count": 3},
                                    {"full_name": "own/tool-two", "html_url": "https://github.com/own/tool-two", "stargazers_count": 2}]})
        marks = {r[5]: r[0] for r in self.rows(self.run_it(web, "q", "--topic", str(self.topic), "--kinds", "papers,repos")[1])}
        self.assertEqual(marks, {"10.1/held": "in", "10.1/lead": "new", "https://github.com/own/tool": "in", "https://github.com/own/tool-two": "new"})

    def test_a_listed_term_stops_the_run_before_any_request(self):
        web = Web()
        code, lines = self.run_it(web, "fine query", "about SecretProj")
        self.assertEqual((code, web.asked), (2, []))
        self.assertNotIn("secretproj", str(lines).lower())

    def test_no_index_answered_is_a_failure(self):
        code, lines = self.run_it(Web(), "q", "--kinds", "repos")
        self.assertEqual((code, lines[0]), (1, ["FAIL", "github", "q", "http 503"]))

    def test_semantic_scholar_is_asked_only_with_a_key(self):
        web = Web(crossref={"message": {"items": []}})
        with mock.patch.dict(m.os.environ):
            m.os.environ.pop("SEMANTIC_SCHOLAR_API_KEY", None)
            lines = self.run_it(web, "speaker diarization", "--kinds", "papers")[1]
            self.assertIn(["SKIP", "semantic-scholar", "no SEMANTIC_SCHOLAR_API_KEY"], lines)
            self.assertNotIn("api.semanticscholar.org", [host for host, _ in web.asked])
            m.os.environ["SEMANTIC_SCHOLAR_API_KEY"] = "k"
            lines = self.run_it(web, "speaker diarization", "--kinds", "papers")[1]
            self.assertNotIn("SKIP", [l[0] for l in lines])
            self.assertIn("api.semanticscholar.org", [host for host, _ in web.asked])

    def test_a_429_is_tried_once_more_and_a_404_is_not(self):
        for status, calls in ((429, 2), (404, 1)):
            opened = mock.Mock(side_effect=lambda *a, **k: (_ for _ in ()).throw(urllib.error.HTTPError("u", status, "e", {}, None)))
            with mock.patch.object(m.urllib.request, "urlopen", opened), self.assertRaises(m.Fail) as e:
                m.fetch("https://api.crossref.org/works", time.monotonic() + 30)
            self.assertEqual((str(e.exception), opened.call_count), (f"http {status}", calls))


if __name__ == "__main__":
    unittest.main()

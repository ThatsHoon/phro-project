"""read.py grep: words found inside documents, with their page or section, their line and what was not read."""
import contextlib
import io
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))
import read  # noqa: E402
from pdf_fix import simple_pdf  # noqa: E402
from reader import cache, grep  # noqa: E402
from reader_fix import make_zip  # noqa: E402

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PACKAGE = "http://schemas.openxmlformats.org/package/2006"


def docx(path, *paragraphs):
    """Each paragraph is text, or (heading, text) for one under a heading."""
    body = ""
    for p in paragraphs:
        head, text = p if isinstance(p, tuple) else ("", p)
        if head:
            body += (f'<w:p><w:pPr><w:outlineLvl w:val="0"/></w:pPr><w:r><w:t>{head}</w:t></w:r></w:p>')
        body += f"<w:p><w:r><w:t>{text}</w:t></w:r></w:p>"
    make_zip(path, {
        "[Content_Types].xml": f'<Types xmlns="{PACKAGE}/content-types"><Default Extension="rels" ContentType='
                               '"application/vnd.openxmlformats-package.relationships+xml"/><Override PartName='
                               '"/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.'
                               'wordprocessingml.document.main+xml"/></Types>',
        "_rels/.rels": f'<Relationships xmlns="{PACKAGE}/relationships"><Relationship Id="r1" Type="{REL}/officeDocument" '
                       'Target="word/document.xml"/></Relationships>',
        "word/document.xml": f"<w:document {W}><w:body>{body}</w:body></w:document>"})
    return Path(path)


@contextlib.contextmanager
def place():
    kept, folder = os.environ.get("PHRO_READER_CACHE"), Path(tempfile.mkdtemp())
    os.environ["PHRO_READER_CACHE"] = str(folder / "cache")
    (folder / "docs").mkdir()
    try:
        yield folder / "docs"
    finally:
        os.environ.pop("PHRO_READER_CACHE") if kept is None else os.environ.update(PHRO_READER_CACHE=kept)


def run(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = read.main(["grep", *map(str, args)])
    return code, out.getvalue()


def test_a_match_names_its_section_its_line_and_its_sentence():
    with place() as d:
        f = docx(d / "terms.docx", ("Scope", "General words."), ("Refunds", "A refund takes 25 days."))
        code, out = run("25 days", f)
        assert code == 0 and out.splitlines()[0] == f"{f}  1 match", out
        n = int(out.splitlines()[1].split(":")[0])
        assert out.splitlines()[1] == f"  {n}: [Refunds] A refund takes 25 days.", out
        text = (grep.cached(f) / "out.md").read_text(encoding="utf-8").split("\n")
        assert text[n - 1] == "A refund takes 25 days.", "the line is the one Read shows at that offset"


def test_a_document_named_alone_says_there_is_no_match():
    with place() as d:
        f = docx(d / "a.docx", "Old value 98.")
        assert run("99", f) == (1, f"{f}  no match\n")


def test_a_folder_is_searched_whole_and_only_its_matches_listed():
    with place() as d:
        (d / "sub").mkdir()
        docx(d / "a.docx", "Nothing here.")
        hit = docx(d / "sub/b.docx", "The wombat rule.")
        docx(d / "~$b.docx", "The wombat rule.")
        (d / "broken.docx").write_bytes(b"PK\x03\x04 not a zip")
        (d / "notes.md").write_text("The wombat rule.", encoding="utf-8")
        code, out = run("wombat", d)
        lines = out.splitlines()
        assert code == 0 and lines[0] == f"{hit}  1 match" and lines[2] == "no match in 1 of 3 documents", out
        assert lines[3].startswith(f"not read: {d / 'broken.docx'}  damaged") and len(lines) == 4, out
        code, out = run("wombat", d / "a*.docx")
        assert (code, out) == (1, f"{d / 'a.docx'}  no match\n"), "a glob takes the files it names"


def test_the_text_is_matched_as_the_document_shows_it():
    assert grep.plain(r"**Total\*** \[2\]<br>a\_b ![x](assets/img-001.png)") == "Total* [2] a_b"
    assert grep.plain("\u1100\u1161") == "\uac00" and grep.compiled("\u1100\u1161").search("\uac00")
    assert grep.compiled(r"old\|new").search("a new value") and not grep.compiled(r"a\|b|c").search("a")
    with place() as d:
        f = docx(d / "a.docx", "Rate_a is 5*3 (net).")
        assert run(r"Rate_a is 5\*3 \(net\)", f)[0] == 0


def test_a_long_line_is_cut_around_its_match_and_many_matches_are_counted():
    long = "word " * 200 + "needle " + "word " * 200
    n, _, said = grep.matches(long, grep.compiled("needle"))[0]
    assert n == 1 and "needle" in said and len(said) <= grep.LINE_CHARS + 2
    with place() as d:
        f = docx(d / "a.docx", *[f"item {i}" for i in range(30)])
        out = run("item", f, "-m", 5)[1]
        assert "30 matches" in out and out.count("item") == 5 and "(+25 more: -m 30)" in out, out
        assert run("ITEM", f)[0] == 1 and run("ITEM", f, "-i", "-l")[1] == f"{f}  30 matches\n"


def test_a_pdf_match_names_its_page():
    with place() as d:
        (d / "p.pdf").write_bytes(simple_pdf([b"BT /F1 12 Tf 72 700 Td (First page) Tj ET",
                                              b"BT /F1 12 Tf 72 700 Td (The wombat rule) Tj ET"]))
        code, out = run("wombat", d / "p.pdf")
        assert code == 0 and "[Page 2] The wombat rule" in out, out


def test_a_heading_inside_a_page_keeps_the_page():
    text = "## Page 1\n# Report\none wombat\n## Page 2\ntwo wombat\n### Costs\nthree wombat\n## Slide 3: End\nfour wombat"
    assert [(n, place) for n, place, _ in grep.matches(text, grep.compiled("wombat"))] == [
        (3, "Page 1 > Report"), (5, "Page 2"), (7, "Page 2 > Costs"), (9, "Slide 3: End")]


def test_a_document_that_holds_nothing_is_not_taken_for_a_failed_read():
    from reader import gate
    with place() as d:
        for name, body, blank in (("a", "## Page 1\n", True), ("b", "", True), ("c", "## Page 1\n\nText.\n", False),
                                  ("e", "# Title\n", False), ("f", "## Slide 1: Plan\n", False),
                                  ("g", "## Slide 1\n\n## Sheet: Sheet 1\n", True)):
            (d / f"{name}.md").write_text(body, encoding="utf-8")
            assert gate._blank({"lines": 1}, d / f"{name}.md") is blank, name
        assert not gate._blank({"lines": 0, "images": 1}, d / "b.md") and not gate._blank({"unread": [1]}, d / "b.md")
        said = gate._context(d / "b.docx", {"lines": 0}, d / "b.md")
        assert said.endswith(gate.BLANK), said


def test_a_bad_pattern_a_missing_file_and_no_time_left_are_said():
    with place() as d:
        f = docx(d / "a.docx", "Text.")
        assert run("(", f)[0] == 2
        assert run("x", d / "gone.docx") == (1, f"no document here: {d / 'gone.docx'}\n")
        code, out = run("Text", f, "--seconds", 1)
        assert code == 1 and "not searched, the time ran out: 1 of 1 documents" in out, out


def test_a_search_uses_the_entry_the_read_gate_made():
    with place() as d:
        f = docx(d / "a.docx", "Text.")
        assert grep.cached(f) is None and run("Text", f)[0] == 0
        entry = grep.cached(f)
        before = (entry / "out.md").stat().st_mtime_ns
        assert run("Text", f)[0] == 0 and (entry / "out.md").stat().st_mtime_ns == before
        assert len(list(Path(cache.root()).glob("??/*/out.md"))) == 1


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()

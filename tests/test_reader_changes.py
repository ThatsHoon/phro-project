"""read.py diff: what changed between two versions of a document, and the Read note that says one changed."""
import contextlib
import io
import json
import os
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))
import read  # noqa: E402
from reader import cache, changes, gate, grep  # noqa: E402
from test_reader_grep import docx, place  # noqa: E402

ONE = [("Fees", "The fee is 100 won per page."), ("Terms", "Refunds take 25 days."), "This clause goes away soon."]
TWO = [("Fees", "The fee is 200 won per page."), ("Terms", "Refunds take 25 days."), "A clause about storage was put in."]


def run(*args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = read.main(["diff", *map(str, args)])
    return code, out.getvalue()


def git(d, *args):
    subprocess.run(["git", "-C", str(d), "-c", "user.name=t", "-c", "user.email=t@example.com", "-c",
                    "commit.gpgsign=false", *args], check=True, capture_output=True)


def note(path, session):
    got = gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(path)}, "session_id": session})
    return got["hookSpecificOutput"]["additionalContext"]


def kinds(old, new):
    return [(k, now, was, text) for k, now, was, _, text in changes.compared(old, new)]


def test_two_files_tell_the_changed_words_under_their_heading():
    with place() as d:
        a, b = docx(d / "a.docx", *ONE), docx(d / "b.docx", *TWO)
        code, out = run(a, b)
        lines = out.splitlines()
        assert code == 0 and lines[0] == f"old: {a}" and lines[1] == f"new: {b}", out
        assert lines[3] == "1 changed, 1 added, 1 removed" and lines[4] == "[Fees]", out
        n = int(lines[5].split(":")[0])
        assert lines[5] == f"  {n}: ~ The fee is [-100-]{{+200+}} won per page.", out
        md = (grep.cached(b) / "out.md").read_text(encoding="utf-8").split("\n")
        assert md[n - 1] == "The fee is 200 won per page.", "the number is Read's offset"
        assert "  (old " in out and "- This clause goes away soon." in out and "+ A clause about storage" in out, out
        assert run(a, a)[1].splitlines()[-1] == "no change in the text"


def test_pages_and_blank_lines_are_no_change_and_a_moved_line_is_told_once():
    old = "## Page 1\n\nAlpha is the first line.\n\nBeta is the second line.\n\nGamma is the third line."
    new = "## Page 1\n\nAlpha is the first line.\n\n## Page 2\n\nBeta is the second line.\nGamma is the third line."
    assert kinds(old, new) == []
    new = "## Page 1\n\nBeta is the second line.\n\nGamma is the third line.\n\nAlpha is the first line."
    got = kinds(old, new)
    assert len(got) == 1 and got[0][0] == "moved", got
    assert kinds("| a | b |\n|---|---|\n| 1 | 2 |", "| a | b |\n|:--|--:|\n| 1 | 3 |") == \
        [("changed", 3, 3, "| 1 | [-2-]{+3+} |")]


def test_a_long_line_shows_only_the_words_round_the_change():
    said = changes.marked("word " * 200 + "1,000" + " tail" * 200, "word " * 200 + "1,200" + " tail" * 200)
    assert "[-1,000-]{+1,200+}" in said and len(said) < 120, said


def test_a_long_answer_goes_on_where_it_stopped():
    old = "\n".join(f"Row number {i} holds the value {i * 7}." for i in range(600))
    new = "\n".join(f"Row number {i} holds the value {i * 7 + 1}." for i in range(600))
    found = changes.compared(old, new)
    seen, skip = 0, 0
    while True:
        said = changes.told(found, skip)
        assert len(said) < grep.OUT_CHARS + 500, len(said)
        seen += sum(line.startswith("  ") for line in said.split("\n"))
        if "--skip" not in said:
            break
        skip = int(said.rsplit("--skip ", 1)[1].rstrip(")"))
    assert seen == len(found) >= 600, (seen, len(found))


def test_a_large_rewrite_is_compared_in_seconds():
    old = "\n".join(f"Line {i} of the first text, about {i % 97}." for i in range(20_000))
    new = "\n".join(f"Line {i} of the first text, about {i % 97 + (i % 50 == 0)}." for i in range(20_000))
    t = time.process_time()
    assert len(changes.compared(old, new)) == 400
    assert time.process_time() - t < 20


def test_one_file_is_compared_with_git():
    with place() as d:
        git(d, "init", "-q")
        f = docx(d / "plan.docx", *ONE)
        git(d, "add", "."), git(d, "commit", "-qm", "first")
        assert run(f)[0] == 1, "one version, never read before"
        docx(f, *TWO)
        code, out = run(f)
        assert code == 0 and "first" in out.splitlines()[0] and "[-100-]{+200+}" in out, out
        git(d, "add", "."), git(d, "commit", "-qm", "second")
        out = run(f)[1]
        assert "first" in out.splitlines()[0] and "[-100-]{+200+}" in out, "committed: against the version before"
        git(d, "mv", "plan.docx", "renamed.docx"), git(d, "commit", "-qm", "third")
        assert run(d / "renamed.docx", "--rev", "HEAD")[1].splitlines()[-1] == "no change in the text"
        assert run(d / "renamed.docx", "--rev", "nowhere")[0] == 1
        assert run(d / "renamed.docx", "--rev=--help")[0] == 1


def test_read_says_a_document_changed_since_it_was_read():
    with place() as d:
        f = docx(d / "plan.docx", *ONE)
        assert "It changed" not in note(f, "s1") and "It changed" not in note(f, "s2")
        docx(f, *TWO)
        said = note(f, "s1")
        assert "It changed since it was last read" in said and "diff --last" in said and len(said) < gate.CONTEXT_MAX, said
        assert "It changed" not in note(f, "s1"), "said once a session"
        assert "It changed" in note(f, "s2") and "It changed" not in note(f, "s3")
        out = run(f, "--last")[1]
        assert out.startswith("old: the version read 20") and "[-100-]{+200+}" in out, out
        st = f.stat()
        os.utime(f, (st.st_atime, st.st_mtime + 100))
        assert "It changed" not in note(f, "s1"), "saved again with the same bytes"


def test_prune_forgets_a_document_not_read_for_the_days():
    with place() as d:
        f = docx(d / "plan.docx", *ONE)
        note(f, "s1")
        record = next((cache.root() / cache.HISTORY).glob("*/*/record.json"))
        assert json.loads(record.read_text(encoding="utf-8"))["readers"] == ["s1"]
        cache.prune(30)
        assert record.is_file()
        old = time.time() - 31 * 86400
        os.utime(record, (old, old))
        cache.prune(30)
        assert not record.parent.exists()


def test_what_cannot_be_read_is_said():
    with place() as d:
        (d / "notes.xyz").write_text("x", encoding="utf-8")
        (d / "broken.docx").write_bytes(b"PK\x03\x04 not a zip")
        a = docx(d / "a.docx", "One line.")
        assert run(d / "none.docx") == (1, f"FAIL\tno such file: {d / 'none.docx'}\n")
        assert run(d / "notes.xyz", a)[0] == 1
        code, out = run(a, d / "broken.docx")
        assert code == 1 and "not read" in out and "damaged" in out, out


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print(f"  ok   {name}")

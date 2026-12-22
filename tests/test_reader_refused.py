"""Claude Code refuses to Read a docx, xlsx or pptx before any PreToolUse hook runs; only PostToolBatch sees it."""
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))
from test_reader_grep import docx, place  # noqa: E402

REFUSED = ("<tool_use_error>This tool cannot read binary files. The file appears to be a binary .docx file. Use a skill for "
           "this file type if one is available, or a shell command or script that can read the format.</tool_use_error>")


def batch(cwd, *calls):
    event = {"hook_event_name": "PostToolBatch", "session_id": "s1", "cwd": str(cwd), "tool_calls": [
        {"tool_name": name, "tool_input": given, "tool_use_id": f"t{i}", "tool_response": said}
        for i, (name, given, said) in enumerate(calls)]}
    r = subprocess.run([sys.executable, "-I", "-S", "-X", "utf8", str(HERE / "scripts/read.py"), "hook"],
                       input=json.dumps(event).encode(), capture_output=True)
    assert r.returncode == 0 and not r.stderr, r.stderr
    return json.loads(r.stdout)["hookSpecificOutput"] if r.stdout.strip() else None


def test_a_refused_document_is_converted_and_its_markdown_named():
    with place() as docs:
        p, q = docx(docs / "보고서 1.docx", "hello world"), docx(docs / "b.docx", "second")
        said = batch(docs, ("Read", {"file_path": str(p)}, REFUSED), ("Read", {"file_path": "b.docx"}, REFUSED))
        assert said["hookEventName"] == "PostToolBatch", said
        paths = [line.split("Read this file instead: ")[1] for line in said["additionalContext"].splitlines() if "Read this file instead: " in line]
        assert [("hello world" in Path(x).read_text(encoding="utf-8"), "second" in Path(x).read_text(encoding="utf-8")) for x in paths] \
            == [(True, False), (False, True)], said
        assert "보고서 1.docx was converted to Markdown" in said["additionalContext"], said


def test_a_refused_document_that_does_not_convert_says_why():
    with place() as docs:
        (docs / "bad.docx").write_bytes(b"not a zip at all, only words\x00\x01")
        said = batch(docs, ("Read", {"file_path": str(docs / "bad.docx")}, REFUSED))
        assert "bad.docx:" in said["additionalContext"] and "instead: " not in said["additionalContext"], said


def test_other_batches_are_left_alone():
    with place() as docs:
        p = docx(docs / "a.docx", "hello")
        assert batch(docs, ("Read", {"file_path": str(p)}, "1\thello")) is None
        assert batch(docs, ("Bash", {"command": f"cat {p}"}, REFUSED)) is None
        assert batch(docs, ("Read", {"file_path": str(docs / "x.png")}, REFUSED)) is None
        os.environ["PHRO_READER_OFF"] = "docx"
        try:
            assert batch(docs, ("Read", {"file_path": str(p)}, REFUSED)) is None
        finally:
            del os.environ["PHRO_READER_OFF"]


def test_the_plugin_listens_to_the_batch():
    groups = json.loads((HERE / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]["PostToolBatch"]
    assert [h["command"].endswith('read.py" hook') and h["timeout"] == 60 for g in groups for h in g["hooks"]] == [True]

"""The shell hook: a command that opens a document with its own code is told where the text is, once, and never stopped."""
import json
import os
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))
from reader import shell  # noqa: E402
from test_reader_grep import docx, place  # noqa: E402


def hook(command, cwd, session="s1", tool="Bash"):
    event = {"hook_event_name": "PreToolUse", "tool_name": tool, "session_id": session, "cwd": str(cwd),
             "tool_input": {"command": command}}
    r = subprocess.run([sys.executable, "-I", "-S", "-X", "utf8", str(HERE / "scripts/read.py"), "hook"],
                       input=json.dumps(event).encode(), capture_output=True)
    assert r.returncode == 0, r.stderr
    return json.loads(r.stdout)["hookSpecificOutput"] if r.stdout.strip() else None


def test_a_script_that_reads_a_document_is_told_where_its_text_is():
    with place() as docs:
        folder = docs.parent
        p = docx(folder / "docs/spec one.docx", "hello")
        command = f"python - <<'E'\nimport docx\nprint(docx.Document(r'{p}').paragraphs)\nE"
        said = hook(command, folder)
        assert "permissionDecision" not in said and "updatedInput" not in said, said
        assert f'convert "{p}"` prints the path of its Markdown to Read' in said["additionalContext"], said
        assert hook(command, folder) is None, "said once a session"
        made = subprocess.run([sys.executable, "-I", "-X", "utf8", str(HERE / "scripts/read.py"), "convert", str(p)],
                              capture_output=True, text=True, encoding="utf-8").stdout.strip()
        assert made and made in hook(command, folder, "s2")["additionalContext"]


def test_a_name_is_found_from_the_folder_the_command_moves_to():
    with place() as docs:
        folder = docs.parent
        docx(folder / "docs/a.docx", "hello")
        assert [p.name for p in shell.opened("cd docs && unzip -p a.docx word/document.xml", str(folder))] == ["a.docx"]
        assert [p.name for p in shell.opened('Set-Location "docs"; Expand-Archive a.docx out', str(folder))] == ["a.docx"]
        if os.name == "nt":
            unix = "/" + str(folder)[0].lower() + str(folder)[2:].replace("\\", "/")
            assert shell.opened(f"unzip -p '{unix}/docs/a.docx' word/document.xml", "C:/")


def test_commands_that_write_move_or_only_name_a_document_are_left_alone():
    with place() as docs:
        folder = docs.parent
        docx(folder / "docs/a.docx", "hello")
        for command in ("python -c \"import docx; d=docx.Document('docs/a.docx'); d.save('docs/a.docx')\"",
                        "cp docs/a.docx b.docx", "ls -la docs/a.docx", "soffice --headless --convert-to pdf docs/a.docx",
                        "python read.py grep docx docs/a.docx", "python -c \"import docx; docx.Document('docs/gone.docx')\"",
                        "git status"):
            assert hook(command, folder) is None, command


def test_an_extension_handed_back_to_read_is_left_alone():
    with place() as docs:
        folder = docs.parent
        docx(folder / "docs/a.docx", "hello")
        os.environ["PHRO_READER_OFF"] = "docx"
        try:
            assert shell.opened("unzip -p docs/a.docx", str(folder)) == []
        finally:
            del os.environ["PHRO_READER_OFF"]


def test_the_plugin_runs_the_hook_on_both_shells():
    groups = json.loads((HERE / "hooks/hooks.json").read_text(encoding="utf-8"))["hooks"]["PreToolUse"]
    entry = next(g for g in groups if g["matcher"] == "^(Bash|PowerShell)$")["hooks"]
    assert len(entry) == 1 and entry[0]["command"].endswith('read.py" hook') and entry[0]["timeout"] <= 10

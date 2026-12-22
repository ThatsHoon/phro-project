"""Does a real Claude Code session read each kind of document through this checkout of the plugin?

  python -X utf8 bench/live/read.py [--model haiku] [--subagent]

The unit tests call the hook by hand, so they cannot see Claude Code turning a Read down before any hook runs, as it does
for docx, xlsx and pptx. Run this before a release and after a Claude Code update. One short `claude -p` session holding only
this plugin is asked for a word hidden in each document, with the Read tool alone; --subagent has a subagent read them.
Prints one line per format, exits 1 when one was not read. About one US cent with Haiku.
"""
import argparse
import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO / "scripts"))
sys.path.insert(0, str(REPO / "tests"))
from pdf_fix import simple_pdf, text_ops  # noqa: E402
from reader_fix import hwp_para, make_hwp, make_xlsx, xlsx_cell, xlsx_row  # noqa: E402
from test_reader_epub import epub_book  # noqa: E402
from test_reader_grep import docx  # noqa: E402
from test_reader_hwpx import P as hwpx_p, hwpx_doc  # noqa: E402
from test_reader_odt import P as odt_p, odt_doc  # noqa: E402
from test_reader_slides import deck  # noqa: E402

WORDS = {"docx": "PLUMDOOR", "xlsx": "FERNCLOCK", "pptx": "MOSSLADDER", "odt": "PEARLWAGON", "epub": "CEDARSPOON", "hwp": "IVORYKETTLE",
         "hwpx": "AMBERFENCE", "pdf": "COPPERLEAF"}


def documents(folder):
    def put(ext, made):
        (folder / f"note.{ext}").write_bytes(made if isinstance(made, bytes) else Path(made).read_bytes())
    say = {k: f"The code word is {w}." for k, w in WORDS.items()}
    docx(folder / "note.docx", say["docx"])
    put("xlsx", make_xlsx(None, [{"name": "S", "rows": xlsx_row(1, xlsx_cell("A1", inline=f"<t>{say['xlsx']}</t>"))}]))
    put("pptx", deck([f"<p:sp><p:txBody><a:p><a:r><a:t>{say['pptx']}</a:t></a:r></a:p></p:txBody></p:sp>"]))
    put("odt", odt_doc(odt_p(say["odt"])))
    put("epub", epub_book({"a.xhtml": f"<p>{say['epub']}</p>"}))
    put("hwpx", hwpx_doc(hwpx_p(say["hwpx"])))
    make_hwp(folder / "note.hwp", [hwp_para(say["hwp"])])
    put("pdf", simple_pdf([text_ops(say["pdf"])]))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--subagent", action="store_true")
    a = ap.parse_args()
    top = Path(tempfile.mkdtemp(prefix="phro-live-"))
    try:
        work = top / "work"
        work.mkdir()
        documents(work)
        names = ", ".join(f"note.{k}" for k in WORDS)
        ask = (f"Each of these files in {work} holds a sentence with a code word: {names}. Open each with the Read tool and no other way, "
               "and answer with one line per file: the file name, a colon, its code word, or NOT READ.")
        if a.subagent:
            ask = "Start one general-purpose subagent with the Agent tool and give it this task word for word, then repeat its answer: " + ask
        env = {k: v for k, v in os.environ.items() if not k.startswith("CLAUDE")}
        env.update(TEMP=str(top), TMP=str(top), TMPDIR=str(top), PHRO_READER_CACHE=str(top / "reader"), PHRO_GRAPH_DIR=str(top / "graph"))
        r = subprocess.run([shutil.which("claude") or "claude", "-p", "--model", a.model, "--setting-sources", "project", "--strict-mcp-config",
                            "--plugin-dir", str(REPO), "--no-session-persistence", "--output-format", "json", "--max-turns", "40",
                            "--max-budget-usd", "1", "--allowedTools", "Read", "Agent", "Task", "--disallowedTools", "Bash", "PowerShell"],
                           input=ask.encode("utf-8"), capture_output=True, cwd=work, env=env, timeout=600)
        try:
            out = json.loads(r.stdout)
        except ValueError:
            print(r.stdout.decode("utf-8", "replace")[-800:], r.stderr.decode("utf-8", "replace")[-800:])
            return 1
        said = str(out.get("result"))
        for k, w in WORDS.items():
            print(f"{'read' if w in said else 'NOT READ'}\t{k}")
        version = subprocess.run([shutil.which("claude") or "claude", "--version"], capture_output=True, text=True).stdout.strip()
        print(f"Claude Code {version}\t${out.get('total_cost_usd') or 0:.4f}\t{'subagent' if a.subagent else 'main session'}")
        return 0 if all(w in said for w in WORDS.values()) else 1
    finally:
        shutil.rmtree(top, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())

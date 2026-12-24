"""A zip of documents on this machine: `read.py fetch <zip>` converts what it holds, and a refused Read of one says so."""
import os
import subprocess
import sys
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(Path(__file__).parent))
from test_reader_grep import docx, place  # noqa: E402
from test_reader_refused import batch  # noqa: E402

ZIP_REFUSED = "<tool_use_error>This tool cannot read binary files. The file appears to be a binary .zip file.</tool_use_error>"


def run(*args):
    r = subprocess.run([sys.executable, "-I", "-X", "utf8", str(HERE / "scripts/read.py"), *map(str, args)], capture_output=True,
                       text=True, encoding="utf-8")
    return r.returncode, [line.split("\t") for line in r.stdout.splitlines()]


def bundle(folder, name="자료.zip", text="inside words"):
    inner = docx(folder / "inner.docx", text)
    with zipfile.ZipFile(folder / name, "w") as z:
        z.write(inner, "문서/보고서.docx")
        z.writestr("문서/메모.txt", "plain memo")
    inner.unlink()
    return folder / name


def test_a_zip_on_disk_is_unpacked_and_converted():
    with place() as docs:
        path = bundle(docs)
        code, rows = run("fetch", path)
        found = {r[0]: r[1] for r in rows}
        assert code == 0 and set(found) == {"보고서.docx", "메모.txt"}, rows
        assert "inside words" in Path(found["보고서.docx"]).read_text(encoding="utf-8"), rows
        assert Path(found["메모.txt"]).read_text(encoding="utf-8") == "plain memo", rows
        assert path.is_file() and sorted(p.name for p in docs.iterdir()) == ["자료.zip"], "nothing is written beside it"
        path.unlink()
        bundle(docs, text="changed words here")
        os.utime(path, (1, 1))
        found = {r[0]: r[1] for r in run("fetch", path)[1]}
        assert "changed words here" in Path(found["보고서.docx"]).read_text(encoding="utf-8"), "a changed zip is read again"


def test_a_refused_zip_names_the_command():
    with place() as docs:
        path = bundle(docs)
        said = batch(docs, ("Read", {"file_path": str(path)}, ZIP_REFUSED))
        assert f'fetch "{path}"' in said["additionalContext"], said
        assert batch(docs, ("Read", {"file_path": str(docs / "none.zip")}, ZIP_REFUSED)) is None


def test_hancom_sheet_and_show_names_are_read_by_what_they_hold():
    import reader
    from reader.model import Context
    from reader_fix import make_xlsx, xlsx_cell, xlsx_row
    from test_reader_embedded_docs import deck
    with place() as docs:
        make_xlsx(docs / "a.cell", [{"name": "표", "rows": xlsx_row(1, xlsx_cell("A1", t="inlineStr", inline="<t>칸 하나</t>"))}])
        (docs / "a.show").write_bytes(deck())
        for name, word in (("a.cell", "칸 하나"), ("a.show", "INNER SLIDE")):
            doc = reader.parse(docs / name, Context())
            assert word in str(doc.blocks), (name, doc.blocks)

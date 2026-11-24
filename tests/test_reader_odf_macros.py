"""Tests for OpenDocument macros: Basic libraries (Basic/), scripts (Scripts/) and dialogs (Dialogs/), read into the
document's scripts and kept out of the main text.

Run: python -I -X utf8 tests/test_reader_odf_macros.py
"""
import json
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import reader  # noqa: E402
from reader import gate, limits, markdown  # noqa: E402
from reader.limits import ReadError  # noqa: E402
from reader.model import Context  # noqa: E402
import test_reader_embedded as emb  # noqa: E402
import test_reader_docm as in_docm  # noqa: E402
import test_reader_ods_odp as in_ods  # noqa: E402
import test_reader_odt as odt  # noqa: E402

DTD = ('<?xml version="1.0" encoding="UTF-8"?>\n'
       '<!DOCTYPE {0} PUBLIC "-//OpenOffice.org//DTD OfficeDocument 1.0//EN" "{1}">\n')
LIB_NS = 'xmlns:library="http://openoffice.org/2000/library"'
SCRIPT_NS = 'xmlns:script="http://openoffice.org/2000/script"'
DLG_NS = 'xmlns:dlg="http://openoffice.org/2000/dialog" ' + SCRIPT_NS
POS = 'dlg:left="1" dlg:top="1" dlg:width="9" dlg:height="9"'
MAN_NS = 'xmlns:manifest="urn:oasis:names:tc:opendocument:xmlns:manifest:1.0"'
SHELL = 'Sub Main\r\n  Shell(&quot;calc.exe&quot;)\r\nEnd Sub\r\n\r\n      '
SHOWN = 'Sub Main\n  Shell("calc.exe")\nEnd Sub'
NEW = "REM  *****  BASIC  *****\n\nSub Main\n\nEnd Sub\n"


def lc(*libs):
    """Basic/script-lc.xml listing `libs`, each a name or (name, link)."""
    rows = "".join(f'<library:library library:name="{n}" library:link="{link}"/>'
                   for n, link in ((x, "false") if isinstance(x, str) else x for x in libs))
    return DTD.format("library:libraries", "libraries.dtd") + f'<library:libraries {LIB_NS}>{rows}</library:libraries>'


def lb(name, *modules, protected=False):
    rows = "".join(f'<library:element library:name="{m}"/>' for m in modules)
    return (DTD.format("library:library", "library.dtd") + f'<library:library {LIB_NS} library:name="{name}" '
            f'library:readonly="false" library:passwordprotected="{str(protected).lower()}">{rows}</library:library>')


def module(name, text, kind=None):
    t = f' script:moduleType="{kind}"' if kind else ""
    return (DTD.format("script:module", "module.dtd") + f'<script:module {SCRIPT_NS} script:name="{name}" '
            f'script:language="StarBasic"{t}>{text}</script:module>')


def basic(**libs):
    """Members of a document's Basic container: each library `name=[(module, text, kind?)]`."""
    out = {"Basic/script-lc.xml": lc(*libs)}
    for lib, mods in libs.items():
        out[f"Basic/{lib}/script-lb.xml"] = lb(lib, *(m[0] for m in mods))
        out.update({f"Basic/{lib}/{m[0]}.xml": module(*m) for m in mods})
    return out


def manifest(*encrypted):
    rows = "".join(f'<manifest:file-entry manifest:full-path="{p}"><manifest:encryption-data/></manifest:file-entry>'
                   for p in encrypted)
    return f'<manifest:manifest {MAN_NS}>{rows}</manifest:manifest>'


def scripts_of(path):
    ctx = Context()
    doc = reader.parse(Path(path), ctx)
    return doc.meta.get("scripts", []), ctx


def test_basic_modules_of_a_text_document_are_read():
    p = odt.odt_doc(odt.P("body"), extra=basic(Standard=[("test", SHELL), ("blank", " \r\n ")],
                                               Tools=[("Calc", "\r\n \r\nFunction F()\nF = 1\nEnd Function", "class"),
                                                      ("Module1", NEW.replace("\n", "\r\n"))]))
    got, ctx = scripts_of(p)
    assert got == [("test", "Basic module, library Standard", SHOWN, "bas"),
                   ("Calc", "Basic class module, library Tools", "Function F()\nF = 1\nEnd Function", "bas")], got
    assert not ctx.skipped, ctx.skipped
    assert "Sub Main" not in odt.md(p), odt.md(p)


def test_spreadsheets_and_presentations_read_theirs():
    extra = basic(Standard=[("test1", SHELL)])
    for p in (in_ods.ods(in_ods.sheet("S", [in_ods.row(in_ods.c("x"))]), extra=extra),
              in_ods.odp(in_ods.page("p1", in_ods.frame("x")), extra=extra)):
        got, ctx = scripts_of(p)
        assert got == [("test1", "Basic module, library Standard", SHOWN, "bas")] and not ctx.skipped, (got, ctx)


def test_a_module_or_library_that_cannot_be_read_is_named():
    entity = module("test", "x", "normal").replace("<script:module", "<!ENTITY a 'b'><script:module")
    cases = (("Basic/Standard/test.xml", None, ["more"]),
             ("Basic/Standard/test.xml", "<script:module", ["more"]),
             ("Basic/Standard/test.xml", entity, ["more"]),
             ("Basic/Standard/script-lb.xml", None, []),
             ("Basic/Standard/script-lb.xml", "<library:library", []),
             ("Basic/script-lc.xml", None, []),
             ("Basic/script-lc.xml", "<library:libraries", []),
             ("Basic/script-lc.xml", lc("Standard", "Gone"), ["test", "more"]))
    for member, value, kept in cases:
        members = basic(Standard=[("test", SHELL), ("more", "Sub B\nEnd Sub")])
        if value is None:
            del members[member]
        else:
            members[member] = value
        got, ctx = scripts_of(odt.odt_doc(odt.P("body"), extra=members))
        assert [g[0] for g in got] == kept and dict(ctx.skipped) == {"script": 1}, (member, got, ctx.skipped)


def test_a_module_s_xml_declaration_gives_its_encoding():
    members = basic(Standard=[("test", SHELL)])
    members["Basic/Standard/test.xml"] = module("test", "Sub Caf\u00e9\nEnd Sub").replace(
        'encoding="UTF-8"', 'encoding="windows-1252"').encode("cp1252")
    got, ctx = scripts_of(odt.odt_doc(odt.P("body"), extra=members))
    assert got == [("test", "Basic module, library Standard", "Sub Caf\u00e9\nEnd Sub", "bas")], (got, ctx.skipped)


def test_password_protected_and_linked_libraries_are_named_and_the_document_still_reads():
    members = basic(Standard=[("test", SHELL)], Secret=[("hidden", "x")])
    members["Basic/Secret/script-lb.xml"] = lb("Secret", "hidden", protected=True)
    members["META-INF/manifest.xml"] = manifest("Basic/Secret/hidden.xml")
    members["Basic/script-lc.xml"] = lc("Standard", "Secret", ("Shared", "true"))
    p = odt.odt_doc(odt.P("body"), extra=members)
    got, ctx = scripts_of(p)
    assert [g[0] for g in got] == ["test"], got
    assert dict(ctx.skipped) == {"script_locked": 1, "linked_basic": 1}, ctx.skipped
    assert "body" in odt.md(p)
    members["Basic/Secret/script-lb.xml"] = lb("Secret", "hidden")
    got, ctx = scripts_of(odt.odt_doc(odt.P("body"), extra=members))
    assert [g[0] for g in got] == ["test"] and ctx.skipped["script_locked"] == 1, (got, ctx.skipped)
    members["Basic/Secret/script-lb.xml"] = lb("Secret", "hidden", protected=True)
    del members["META-INF/manifest.xml"]
    got, ctx = scripts_of(odt.odt_doc(odt.P("body"), extra=members))
    assert [g[0] for g in got] == ["test"] and ctx.skipped["script_locked"] == 1, (got, ctx.skipped)
    for man in (f'<manifest:manifest {MAN_NS}><manifest:encryption-data/>',
                f'<manifest:manifest {MAN_NS}><manifest:encryption-data/></manifest:manifest>'):
        members["META-INF/manifest.xml"] = man
        try:
            scripts_of(odt.odt_doc(odt.P("body"), extra=members))
            raise AssertionError(man)
        except ReadError as e:
            assert e.kind == "encrypted", (man, e)
    for locked in ("content.xml", "Basic/../content.xml", "Pictures/a.png", ""):
        members["META-INF/manifest.xml"] = manifest("Basic/Secret/hidden.xml", locked)
        try:
            scripts_of(odt.odt_doc(odt.P("body"), extra=members))
            raise AssertionError(locked)
        except ReadError as e:
            assert e.kind == "encrypted", (locked, e)


def test_scripts_of_other_languages_are_read_and_other_files_named():
    members = {"Scripts/python/tools.py": "def go(*a):\r\n    pass\r\n",
               "Scripts/python/pkg/deep.py": "﻿X = 1\n",
               "Scripts/javascript/Lib1/hello.js": "print('hi');\n",
               "Scripts/javascript/Lib1/parcel-descriptor.xml": "<parcel/>",
               "Scripts/beanshell/Lib2/run.bsh": "return 0;\n"}
    got, ctx = scripts_of(odt.odt_doc(odt.P("body"), extra=members))
    assert sorted(got) == [("deep", "Python script, in pkg", "X = 1", "py"),
                           ("hello", "JavaScript script, in Lib1", "print('hi');", "js"),
                           ("run", "BeanShell script, in Lib2", "return 0;", "bsh"),
                           ("tools", "Python script", "def go(*a):\n    pass", "py")], got
    assert not ctx.skipped, ctx.skipped
    for other in ("Scripts/java/Lib3/Run.class", "Scripts/python/notes.txt"):
        _, ctx = scripts_of(odt.odt_doc(odt.P("body"), extra={**members, other: b"\xca\xfe\xba\xbe"}))
        assert dict(ctx.skipped) == {"script": 1}, (other, ctx.skipped)


def dlc(*libs):
    """Dialogs/dialog-lc.xml listing `libs`, each a name or (name, link)."""
    return lc(*libs)


def window(body, title="Ask", events=""):
    t = f' dlg:title="{title}"' if title is not None else ""
    return (DTD.format("dlg:window", "dialog.dtd") + f'<dlg:window {DLG_NS} dlg:id="Dialog1" {POS}{t}>{events}'
            f'<dlg:styles><dlg:style dlg:style-id="0" dlg:font-name="Sans"/></dlg:styles>'
            f'<dlg:bulletinboard>{body}</dlg:bulletinboard></dlg:window>')


def dialogs(**libs):
    """Members of a document's dialog container: each library `name=[(dialog, window xml)]`."""
    out = {"Dialogs/dialog-lc.xml": dlc(*libs)}
    for lib, wins in libs.items():
        out[f"Dialogs/{lib}/dialog-lb.xml"] = lb(lib, *(w[0] for w in wins)).replace("library.dtd", "dialog-lb.dtd")
        out.update({f"Dialogs/{lib}/{w[0]}.xml": w[1] for w in wins})
    return out


def event(name, macro):
    return (f'<script:event script:event-name="{name}" script:macro-name="{macro}" script:language="Script"/>')


RUN = "vnd.sun.star.script:Standard.Module1.Run?language=Basic&amp;location=document"
INIT = "vnd.sun.star.script:Standard.Module1.Init?language=Basic&amp;location=application"
ASK = (f'<dlg:text dlg:id="Label1" {POS} dlg:value="Name:"/>'
       f'<dlg:textfield dlg:id="Field1" {POS} dlg:help-text="Your name" dlg:value=" "/>'
       f'<dlg:menulist dlg:id="List1" {POS}><dlg:menupopup><dlg:menuitem dlg:value="Red"/>'
       f'<dlg:menuitem dlg:value="Blue"/></dlg:menupopup>{event("on-itemstatechange", RUN)}</dlg:menulist>'
       f'<dlg:titledbox dlg:id="Box1" {POS}><dlg:title dlg:value="Choose"/><dlg:radio dlg:id="Yes" {POS} '
       f'dlg:value="Yes"/><dlg:checkbox dlg:id="Check1" {POS} dlg:value="Again" dlg:page="2"/></dlg:titledbox>'
       f'<dlg:radiogroup><dlg:radio dlg:id="R1" {POS} dlg:value="One" dlg:page="0"/>'
       f'<dlg:radio dlg:id="R2" {POS} dlg:value="Two"/></dlg:radiogroup>'
       f'<dlg:linklabel dlg:id="Link1" {POS} dlg:value="Site" dlg:url="https://example.org"/>'
       f'<dlg:datefield dlg:id="When" {POS} dlg:text="today"/>'
       f'<dlg:button dlg:id="OK" {POS} dlg:value="OK &amp; go&#10;now" dlg:button-type="ok">{event("on-performaction", RUN)}'
       f'<script:listener-event script:listener-type="com.sun.star.awt.XMouseListener" '
       f'script:listener-method="mousePressed" script:macro-name="{INIT}" script:language="Script"/>'
       f'<dlg:event dlg:listener-type="com.sun.star.awt.XFocusListener" dlg:event-method="focusGained" '
       f'dlg:script-type="StarBasic" dlg:script-code="Standard.Module1.Old"/></dlg:button>'
       f'<dlg:scrollbar dlg:id="Bar1" {POS}/>')
ASKED = """window Dialog1 "Ask"
  on XTopWindowListener.windowOpened: Standard.Module1.Init?language=Basic&location=application
  text Label1 "Name:"
  textfield Field1, help "Your name"
  menulist List1, items "Red", "Blue"
    on on-itemstatechange: Standard.Module1.Run
  titledbox Box1 "Choose"
    radio Yes "Yes"
    checkbox Check1 "Again", page 2
  radiogroup
    radio R1 "One"
    radio R2 "Two"
  linklabel Link1 "Site", url "https://example.org"
  datefield When, text "today"
  button OK "OK & go\\nnow"
    on on-performaction: Standard.Module1.Run
    on XMouseListener.mousePressed: Standard.Module1.Init?language=Basic&location=application
    on XFocusListener.focusGained: Standard.Module1.Old
  scrollbar Bar1"""
OPENED = (f'<script:listener-event script:listener-type="com.sun.star.awt.XTopWindowListener" '
          f'script:listener-method="windowOpened" script:macro-name="{INIT}" script:language="Script"/>')


def test_dialogs_are_read_as_an_outline_of_their_controls_and_the_macros_they_call():
    members = {**basic(Standard=[("Module1", "Sub Run\nEnd Sub")]),
               **dialogs(Standard=[("Dialog1", window(ASK, events=OPENED)), ("Blank", window("", title=None))],
                         Tools=[("Pick", window(f'<dlg:button dlg:id="Go" {POS} dlg:value="Go"/>', "Pick"))])}
    members["Dialogs/Standard/"] = ""
    p = odt.odt_doc(odt.P("body"), extra=members)
    got, ctx = scripts_of(p)
    assert got == [("Module1", "Basic module, library Standard", "Sub Run\nEnd Sub", "bas"),
                   ("Dialog1", "Basic dialog, library Standard", ASKED, "txt"),
                   ("Blank", "Basic dialog, library Standard", "window Dialog1", "txt"),
                   ("Pick", "Basic dialog, library Tools", 'window Dialog1 "Pick"\n  button Go "Go"', "txt")], got
    assert not ctx.skipped, ctx.skipped
    assert "Choose" not in odt.md(p), odt.md(p)
    for p in (in_ods.ods(in_ods.sheet("S", [in_ods.row(in_ods.c("x"))]), extra=members),
              in_ods.odp(in_ods.page("p1", in_ods.frame("x")), extra=members)):
        got, ctx = scripts_of(p)
        assert [g[0] for g in got] == ["Module1", "Dialog1", "Blank", "Pick"] and not ctx.skipped, (got, ctx)


def test_localized_dialogs_show_their_default_locale_s_strings():
    body = (f'<dlg:text dlg:id="Label1" {POS} dlg:value="&amp;2.Dialog1.Label1.Label"/>'
            f'<dlg:menulist dlg:id="List1" {POS}><dlg:menupopup><dlg:menuitem dlg:value="&amp;3.Dialog1.List1.a"/>'
            f'<dlg:menuitem dlg:value="&amp;9.Gone"/><dlg:menuitem dlg:value="&amp;4.Dialog1.x=y"/>'
            f'<dlg:menuitem dlg:value="&amp;"/><dlg:menuitem dlg:value="&amp;!gone"/>'
            f'<dlg:menuitem dlg:value="&amp;6.Dialog1.Lead"/></dlg:menupopup></dlg:menulist>'
            f'<dlg:text dlg:id="Label2" {POS} dlg:value="x2.Dialog1.Label1.Label"/>')
    en = ("# written by LibreOffice\n  ! a comment too\n\n1.Dialog1.Title= Hello \\u00e9t\\uu00e9\r\n"
          "!gone=shown\n2.Dialog1.Label1.Label:Name\\:\\t\\\\\\x\n3.Dialog1.List1.a=Red\\\n    Blue\r"
          "4.Dialog1.x\\=y Ends\\\\\n=no key\n#5.Dialog1.Hidden=x\\\n \t6.Dialog1.Lead=Led\n").encode("latin-1")
    de = b"1.Dialog1.Title=Hallo\n2.Dialog1.Label1.Label=Vorname\n"
    members = dialogs(Standard=[("Dialog1", window(body, title="&amp;1.Dialog1.Title"))])
    members.update({"Dialogs/Standard/DialogStrings_en_US.properties": en,
                    "Dialogs/Standard/DialogStrings_de_DE.properties": de,
                    "Dialogs/Standard/DialogStrings_en_US.default": "",
                    "Dialogs/Standard/Other_fr_FR.properties": b"1.Dialog1.Title=Salut\n",
                    "Dialogs/Standard/DialogStrings_zz/a.properties": b"1.Dialog1.Title=Zz\n"})
    shown = ('(strings in en_US; also in de_DE)\nwindow Dialog1 "Hello \u00e9t\u00e9"\n  text Label1 "Name:\\t\\\\x"\n'
             '  menulist List1, items "RedBlue", "&9.Gone", "Ends\\\\", "&", "&!gone", "Led"\n'
             '  text Label2 "x2.Dialog1.Label1.Label"')
    got, ctx = scripts_of(odt.odt_doc(odt.P("body"), extra=members))
    assert got == [("Dialog1", "Basic dialog, library Standard", shown, "txt")] and not ctx.skipped, (got, ctx)
    del members["Dialogs/Standard/DialogStrings_en_US.default"]
    got, _ = scripts_of(odt.odt_doc(odt.P("body"), extra=members))
    assert got[0][2].startswith('(strings in de_DE; also in en_US)\nwindow Dialog1 "Hallo"\n  text Label1 "Vorname"'), got
    del members["Dialogs/Standard/DialogStrings_de_DE.properties"]
    got, _ = scripts_of(odt.odt_doc(odt.P("body"), extra=members))
    assert got[0][2].startswith('(strings in en_US)\nwindow Dialog1 "Hello'), got
    members["Dialogs/Standard/DialogStrings_en_US.properties"] = b"x" * (limits.SCRIPT_BYTES + 1)
    got, ctx = scripts_of(odt.odt_doc(odt.P("body"), extra=members))
    assert got[0][2].startswith('window Dialog1 "&1.Dialog1.Title"') and dict(ctx.skipped) == {"dialog_strings": 1}, (
        got, ctx.skipped)
    win = members["Dialogs/Standard/Dialog1.xml"].encode()
    fill = limits.SCRIPT_BYTES - len(win) - len(module("big", "").encode())
    members.update(basic(Standard=[("big", os.urandom(fill).hex()[:fill])]))
    members["Dialogs/Standard/DialogStrings_en_US.properties"] = en + b"#" + os.urandom(len(win)).hex().encode()
    got, ctx = scripts_of(odt.odt_doc(odt.P("body"), extra=members))
    assert [g[0] for g in got] == ["big", "Dialog1"] and dict(ctx.skipped) == {"dialog_strings": 1}, ctx.skipped
    assert got[1][2].startswith('window Dialog1 "&1.Dialog1.Title"'), got[1][2][:99]


def test_a_dialog_that_cannot_be_read_is_counted():
    good = window(f'<dlg:button dlg:id="Go" {POS} dlg:value="Go"/>')
    deep = window(f'<dlg:titledbox dlg:id="B" {POS}>' * (limits.MAX_DEPTH + 2) + "</dlg:titledbox>" * (limits.MAX_DEPTH + 2))
    cases = (("Dialogs/Standard/A.xml", None, ["B"], {"dialog": 1}),
             ("Dialogs/Standard/A.xml", "<dlg:window", ["B"], {"dialog": 1}),
             ("Dialogs/Standard/dialog-lb.xml", None, [], {"dialog": 2}),
             ("Dialogs/Standard/dialog-lb.xml", "<library:library", [], {"dialog": 2}),
             ("Dialogs/dialog-lc.xml", None, [], {"dialog": 2}),
             ("Dialogs/dialog-lc.xml", "<library:libraries", [], {"dialog": 2}),
             ("Dialogs/dialog-lc.xml", dlc("Standard", "Gone"), ["A", "B"], {}),
             ("Dialogs/dialog-lc.xml", dlc("Standard", ("Shared", "true")), ["A", "B"], {"linked_basic": 1}),
             ("Dialogs/Standard/dialog-lb.xml", lb("Standard", "A", "A", "Gone"), ["A"], {"dialog": 2}),
             ("Dialogs/Standard/C.xml", good, ["A", "B"], {"dialog": 1}),
             ("Dialogs/Standard/B.xml", deep, ["A", "B"], {"depth": 1}))
    for member, value, kept, skipped in cases:
        members = dialogs(Standard=[("A", good), ("B", good)])
        if value is None:
            del members[member]
        else:
            members[member] = value
        got, ctx = scripts_of(odt.odt_doc(odt.P("body"), extra=members))
        assert [g[0] for g in got] == kept and dict(ctx.skipped) == skipped, (member, got, ctx.skipped)
    deep = window(f'<dlg:titledbox dlg:id="B" {POS}>' * limits.MAX_DEPTH + "</dlg:titledbox>" * limits.MAX_DEPTH)
    got, ctx = scripts_of(odt.odt_doc(odt.P("body"), extra=dialogs(Standard=[("B", deep)])))
    assert got[0][2].count("titledbox") == limits.MAX_DEPTH and not ctx.skipped, (got, ctx.skipped)


def test_dialogs_share_the_document_s_room_for_scripts():
    many = [(f"D{i}", window("", title=f"T{i}")) for i in range(limits.SCRIPT_FILES + 2)]
    got, ctx = scripts_of(odt.odt_doc(odt.P("body"), extra=dialogs(Standard=many)))
    assert len(got) == limits.SCRIPT_FILES and dict(ctx.skipped) == {"dialog": 2}, (len(got), ctx.skipped)
    win = window("", title="T")
    fill = limits.SCRIPT_BYTES - len(win) - len(module("big", "").encode())
    members = {**basic(Standard=[("big", os.urandom(fill).hex()[:fill])]), **dialogs(Standard=[("A", win), ("B", win)])}
    got, ctx = scripts_of(odt.odt_doc(odt.P("body"), extra=members))
    assert [g[0] for g in got] == ["big", "A"] and dict(ctx.skipped) == {"dialog": 1}, ([g[0] for g in got], ctx.skipped)


def test_limits_apply_to_the_document_s_scripts_together():
    big = os.urandom(limits.SCRIPT_BYTES // 4).hex()
    members = basic(Standard=[("a", big), ("b", big), ("c", "Sub C\nEnd Sub")])
    got, ctx = scripts_of(odt.odt_doc(odt.P("body"), extra=members))
    assert [g[0] for g in got] == ["a", "c"] and ctx.skipped["script"] == 1, ([g[0] for g in got], ctx.skipped)
    many = [(f"m{i}", f"Sub M{i}\nEnd Sub") for i in range(limits.SCRIPT_FILES + 2)]
    got, ctx = scripts_of(odt.odt_doc(odt.P("body"), extra=basic(Standard=many)))
    assert len(got) == limits.SCRIPT_FILES and ctx.skipped["script"] == 2, (len(got), ctx.skipped)
    files = {f"Scripts/python/m{i}.py": f"X = {i}" for i in range(limits.SCRIPT_FILES + 1)}
    got, ctx = scripts_of(odt.odt_doc(odt.P("body"), extra=files))
    assert len(got) == limits.SCRIPT_FILES and ctx.skipped["script"] == 1, (len(got), ctx.skipped)


def test_an_embedded_document_s_macros_are_the_host_s():
    inner = Path(odt.odt_doc(odt.P("INNER ODT"), extra=basic(Standard=[("test", SHELL)]))).read_bytes()
    p = emb.docx([("rO", emb.PKG_REL, "embeddings/t.odt", False)], {"word/embeddings/t.odt": inner})
    got, ctx = scripts_of(p)
    assert got == [("test", "Basic module, library Standard, in an embedded OpenDocument text", SHOWN, "bas")], got
    assert "INNER ODT" in in_docm.md(p)
    book = Path(in_ods.ods(in_ods.sheet("S", [in_ods.row(in_ods.c("cell"))]),
                           extra=basic(Standard=[("test1", SHELL)]))).read_bytes()
    got, ctx = emb.read(book)
    assert got[0] == "table", got
    assert ctx.scripts == [("test1", "Basic module, library Standard, in an embedded OpenDocument spreadsheet",
                            SHOWN, "bas")], ctx.scripts


def test_a_workbook_with_no_table_still_gives_its_lost_scripts():
    from reader import embedded
    members = basic(Standard=[("test1", SHELL)])
    del members["Basic/Standard/test1.xml"]
    got, ctx = emb.read(Path(in_ods.ods("", extra=members)).read_bytes())
    assert got == embedded.CHART and dict(ctx.skipped) == {"script": 1}, (got, ctx.skipped)


def test_embedded_documents_share_the_host_s_room_for_scripts():
    from reader import embedded
    from reader.formats import sheet_grid
    two = basic(Standard=[("a", "Sub A\nEnd Sub"), ("b", "Sub B\nEnd Sub")])
    for blob in (Path(odt.odt_doc(odt.P("INNER"), extra=two)).read_bytes(),
                 Path(in_ods.ods(in_ods.sheet("S", [in_ods.row(in_ods.c("cell"))]), extra=two)).read_bytes()):
        ctx = Context()
        ctx.script_files, ctx.script_bytes = limits.SCRIPT_FILES - 1, 7
        embedded.read(blob, ctx, sheet_grid.Budget())
        assert [s[0] for s in ctx.scripts] == ["a"] and ctx.skipped["script"] == 1, (ctx.scripts, ctx.skipped)
        assert ctx.script_files == limits.SCRIPT_FILES and ctx.script_bytes > 7, ctx.script_files


def render(doc, ctx):
    out = Path(tempfile.mkdtemp())
    return markdown.render(doc, out / "assets", False, ctx.skipped), out


def test_out_md_lists_the_scripts_and_names_what_was_not_read():
    from reader.model import Doc, Para, Text
    doc = Doc(blocks=[Para([Text("body")])])
    doc.meta["scripts"] = [("test", "Basic module, library Standard", SHOWN, "bas"),
                           ("test", "Python script", "pass", "py"), ("Test", "Basic module, library Two", "x", "bas")]
    md, out = render(doc, Context())
    assert md == ("Document scripts (source in assets/scripts/): test.bas (Basic module, library Standard, 3 lines); "
                  'test.py (Python script, 1 line); Test-2.bas ("Test", Basic module, library Two, 1 line)'
                  "\n\nbody\n"), md
    assert (out / "assets" / "scripts" / "test.bas").read_text(encoding="utf-8") == SHOWN + "\n"
    ctx = Context()
    ctx.skipped.update({"script": 1, "script_locked": 1, "linked_basic": 1, "dialog": 2, "dialog_strings": 1})
    md, _ = render(Doc(blocks=[Para([Text("body")])]), ctx)
    assert md == ("(could not read: 2 Basic dialogs, document scripts, password-protected Basic libraries, "
                  "linked Basic libraries (in other files), Basic dialog strings (their ids shown))\n\nbody\n"), md


def test_the_gate_and_meta_count_the_scripts():
    with tempfile.TemporaryDirectory() as tmp:
        md = Path(tmp) / "out.md"
        md.write_text("x\n", encoding="utf-8")
        folder = str(Path(tmp) / "assets" / "scripts") + gate.os.sep
        c = gate._context("a.odt", {"lines": 5, "scripts": 2}, md)
        assert f"2 document scripts in {folder}; Read one to see its source" in c, c
    p = odt.odt_doc(odt.P("body"), extra=basic(Standard=[("test", SHELL)]))
    with tempfile.TemporaryDirectory() as tmp:
        reader.convert(p, Path(tmp))
        assert json.loads((Path(tmp) / "meta.json").read_text(encoding="utf-8"))["scripts"] == 1
        assert (Path(tmp) / "assets" / "scripts" / "test.bas").read_text(encoding="utf-8") == SHOWN + "\n"


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("ok")


if __name__ == "__main__":
    main()

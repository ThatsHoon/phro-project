"""Visio 2003-2010 XML drawings (.vdx, .vsx stencils, .vtx templates; DatadiagramML): one XML file read the way a
vsdx is, its cells as named elements under their sections, its masters, style sheets, pictures and VBA inline.

Run: python -I -X utf8 tests/test_reader_vdx.py
"""
import base64
import os
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import reader  # noqa: E402
from reader import gate, markdown  # noqa: E402
from reader.limits import ReadError  # noqa: E402
from reader.model import Context  # noqa: E402
from diagram_fix import mermaid_ok  # noqa: E402
from reader_fix import cfb_bytes  # noqa: E402
import test_reader_odt as odt  # noqa: E402
import test_reader_vba as tv  # noqa: E402

NS = "http://schemas.microsoft.com/visio/2003/core"


def at(x, y, w=1, h=1, more=""):
    return f"<XForm><PinX>{x}</PinX><PinY>{y}</PinY><Width>{w}</Width><Height>{h}</Height>{more}</XForm>"


def line(x0, y0, x1, y1):
    return f"<XForm1D><BeginX>{x0}</BeginX><BeginY>{y0}</BeginY><EndX>{x1}</EndX><EndY>{y1}</EndY></XForm1D>"


def shape(i, inner, attrs=""):
    return f"<Shape ID='{i}' Type='Shape' {attrs}>{inner}</Shape>"


def glue(sheet, begin, end):
    return (f"<Connect FromSheet='{sheet}' FromCell='BeginX' ToSheet='{begin}' ToCell='PinX'/>"
            f"<Connect FromSheet='{sheet}' FromCell='EndX' ToSheet='{end}' ToCell='PinX'/>")


def page(i, name, shapes, connects="", attrs=""):
    return (f"<Page ID='{i}' NameU='{name}' {attrs}><PageSheet/><Shapes>{shapes}</Shapes>"
            f"<Connects>{connects}</Connects></Page>")


def vdx(pages, masters="", styles="", extra="", title="Plan", root="VisioDocument"):
    return (f"<?xml version='1.0' encoding='utf-8'?>\n<{root} xmlns='{NS}' xml:space='preserve'>"
            f"<DocumentProperties><Title>{title}</Title></DocumentProperties>"
            f"<StyleSheets>{styles}</StyleSheets><Masters>{masters}</Masters><Pages>{pages}</Pages>{extra}"
            f"</{root}>").encode("utf-8")


FLOW = page(0, "Flow", shape(1, at(1, 9) + "<Text>Start</Text>")
            + shape(2, at(1, 5), "Master='2'")
            + shape(3, at(1, 1) + "<Text>End<cp IX='0'/></Text><Prop NameU='Cost' ID='1'><Value>12</Value>"
                    "<Label>Cost</Label></Prop><Prop NameU='Gone' ID='2' Del='1'><Value>x</Value></Prop>"
                    "<Hyperlink NameU='Row_1' ID='1'><Address>https://example.com/x</Address></Hyperlink>")
            + shape(4, line(1, 8.5, 1, 5.5), "LineStyle='3'")
            + shape(6, line(1, 4.5, 1, 1.5) + "<Line><BeginArrow>0</BeginArrow><EndArrow>0</EndArrow></Line>"
                    "<Text>no</Text>"),
            glue(4, 1, 2) + glue(6, 2, 3), "BackPage='1'")
BACK = page(1, "Back", shape(1, at(1, 1) + "<Text>Footer</Text>"), attrs="Background='1'")
MASTER = ("<Master ID='2' NameU='Decision'><Shapes><Shape ID='5' Type='Shape'><Text>Ask?</Text>"
          "<Prop NameU='Owner' ID='0'><Label>Owner</Label><Value>Ops</Value></Prop></Shape></Shapes></Master>")
STYLE = "<StyleSheet ID='3' NameU='Connector'><Line><EndArrow>4</EndArrow></Line></StyleSheet>"


def tmp():
    return Path(tempfile.mkdtemp())


def put(data, name="a.vdx"):
    p = tmp() / name
    p.write_bytes(data)
    return p


def read(data, name="a.vdx"):
    p = put(data, name)
    ctx = Context()
    doc = reader.parse(p, ctx)
    return doc, markdown.render(doc, p.parent / "assets", False, ctx.skipped), ctx


def mermaid_of(out):
    assert out.count("```mermaid\n") == 1, out
    return out.split("```mermaid\n", 1)[1].split("\n```", 1)[0]


def test_registered():
    for ext in ("vdx", "vsx", "vtx"):
        assert reader.FORMATS[ext] == "vdx" and ext in reader.BUILT, ext


def test_pages_masters_connectors_and_data():
    doc, out, ctx = read(vdx(FLOW + BACK, MASTER, STYLE))
    assert doc.title == "Plan", doc.title
    t = mermaid_of(out)
    assert mermaid_ok(t), t
    for want in ('n1["Start"]', '"Ask?"', '"End"', "n1 --> n2", 'n2 ---|"no"| n3'):
        assert want in t, (want, t)
    for want in ("## Page: Flow", "## Page: Back", "Background page: Back", "Background of: Flow", "Owner: Ops",
                 "Cost: 12", "Link: https://example.com/x"):
        assert want in out, (want, out)
    assert "Gone" not in out and not ctx.skipped, (ctx.skipped, out)


def test_stencil_and_template_extensions():
    for name in ("a.vsx", "a.vtx"):
        doc, out, _ = read(vdx(FLOW, MASTER, STYLE), name)
        assert "Start" in out and "Ask?" in out, (name, out)


def test_picture_and_vba():
    png = base64.b64encode(odt.PNG).decode("ascii")
    pic = shape(7, at(3, 3) + f"<ForeignData ForeignType='Bitmap' CompressionType='PNG'>\n{png}\n</ForeignData>")
    blob, _ = cfb_bytes(tv.project({"Module1": (tv.SUB, 0x21)}))
    extra = f"<VBProjectData>{base64.b64encode(blob).decode('ascii')}</VBProjectData>"
    doc, out, ctx = read(vdx(page(0, "P", pic), extra=extra))
    assert "![](assets/" in out, out
    assert [m[0] for m in ctx.vba] == ["Module1"], ctx.vba
    bad = vdx(page(0, "P", pic.replace(png, "!!!")), extra="<VBProjectData>AAAA</VBProjectData>")
    _, _, ctx = read(bad)
    assert ctx.skipped["image"] == 1 and ctx.skipped["vba"] == 1, ctx.skipped


def test_group_offsets_like_vsdx():
    """A sub-shape's pin is on its group: In at 1.9 within a group whose origin is at -0.5 lies under Top at 1.5."""
    inner = shape(11, at(0.5, 1.9) + "<Text>In</Text>")
    group = shape(10, at(5, 0.5, 2, 2, "<LocPinX F='Width*0.5'>1</LocPinX><LocPinY>1</LocPinY>")
                  + f"<Shapes>{inner}</Shapes>")
    doc, out, _ = read(vdx(page(0, "P", group + shape(12, at(0, 1.5) + "<Text>Top</Text>"))))
    assert out.index("Top") < out.index("In"), out


def test_not_a_drawing():
    for data in (b"<x/>", b"\x00\x01", vdx(page(0, "P", ""), root="Other")):
        try:
            read(data)
        except ReadError as e:
            assert e.kind == "damaged", e
        else:
            raise AssertionError(data)


def test_gate_converts_drawing_and_passes_other_text():
    os.environ["PHRO_READER_CACHE"] = str(tmp())
    o = gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(put(vdx(FLOW, MASTER, STYLE)))}})
    assert o is not None and "Start" in Path(o["hookSpecificOutput"]["updatedInput"]["file_path"]).read_text(
        encoding="utf-8"), o
    assert gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(put(b"plain\n"))}}) is None


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

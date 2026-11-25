"""A saved web page (.mht, .mhtml; MHTML, RFC 2557): a multipart/related message read by mail.py, its parts named by
Content-Location as well as Content-ID, its linked stylesheets applied and its scripts left out.

Run: python -I -X utf8 tests/test_reader_mht.py
"""
import base64
import os
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(HERE / "scripts"))
sys.path.insert(0, str(Path(__file__).parent))

import reader  # noqa: E402
from reader import gate, markdown  # noqa: E402
from reader.model import Context  # noqa: E402
import test_reader_odt as odt  # noqa: E402

PNG = base64.b64encode(odt.PNG).decode("ascii")
BLINK = ("From: <Saved by Blink>\nSnapshot-Content-Location: https://example.com/a/\nSubject: Example Domain\n"
         "Date: Wed, 1 Jul 2026 14:03:05 +0200\n")


def tmp():
    return Path(tempfile.mkdtemp())


def page(parts, head=""):
    """A web archive: headers `head` over a multipart/related of `parts`, each (headers, body), in order."""
    out = [head + 'MIME-Version: 1.0\nContent-Type: multipart/related; type="text/html"; boundary="B"\n\n']
    for h, body in parts:
        out.append(f"--B\n{h}\n\n{body}\n")
    return ("".join(out) + "--B--\n").encode("utf-8")


def picture(location):
    return f"Content-Type: image/png\nContent-Transfer-Encoding: base64\nContent-Location: {location}", PNG


def read(data, name="a.mht"):
    p = tmp() / name
    p.write_bytes(data)
    ctx = Context()
    doc = reader.parse(p, ctx)
    return markdown.render(doc, p.parent / "assets", False, ctx.skipped), doc, ctx


def test_registered():
    for ext in ("mht", "mhtml"):
        assert reader.FORMATS[ext] == "mail" and ext in reader.BUILT, ext


def blink():
    html = ('<html><head><title>T</title><link rel="stylesheet" href=" cid:css-1@mhtml.blink "><link rel=preload '
            'href="cid:css-2@mhtml.blink"><style>.bg { background: url(bg.png) }</style></head><body>'
            '<h1>Example Domain</h1><p class="gone">숨은 글</p><p>본문</p><img src="https://example.com/a/pic.png" '
            'alt="절대"><img src=" pic2.png " alt="상대"><img src="b%20c.png" alt="띄어쓰기"><img src="rel.png" alt="상대 위치">'
            '<img src="http://[bad" alt="깨진 주소"><img src="http://[none" alt="없음">'
            '<div style="background-image: url(\'st.png\')"><p>꾸밈</p></div>'
            '<script src="s.js"></script></body></html>')
    return page([("Content-Type: text/html; charset=utf-8\nContent-ID: <frame-1@mhtml.blink>\n"
                  "Content-Location: https://example.com/a/", html),
                 ("Content-Type: text/css\nContent-Location: cid:css-1@mhtml.blink",
                  '.gone { display: none } @font-face { src: url("fonts/f.woff2") }'),
                 ("Content-Type: text/css\nContent-Location: cid:css-2@mhtml.blink", "p { display: none }"),
                 ("Content-Type: font/woff2\nContent-Transfer-Encoding: base64\n"
                  "Content-Location: https://example.com/a/fonts/f.woff2", PNG),
                 picture("https://example.com/a/bg.png"), picture("https://example.com/a/st.png"),
                 picture("https://example.com/a/pic.png"), picture("https://example.com/a/pic2.png"),
                 picture("https://example.com/a/b c.png"), picture("rel.png"), picture("http://[bad"),
                 ("Content-Type: application/javascript\nContent-Location: https://example.com/a/s.js", "alert(1)")],
                BLINK)


def test_a_saved_page_reads_its_html_with_its_pictures_and_stylesheet():
    """Pictures named by their Content-Location (absolute, relative to the page, percent-encoded, a relative location
    of their own, or one no URL parser takes, as written; spaces around a source dropped) are the page's pictures, in
    place, and a source no URL parser takes that names no part is a picture not read; the linked stylesheet
    hides what it hides and is not shown, a preloaded one is not applied; the script and what the styles name (a font,
    backgrounds) are left out; the snapshot's address is on the properties line."""
    for name in ("a.mht", "a.mhtml", "a.eml"):
        out, doc, ctx = read(blink(), name)
        assert doc.title == "Example Domain" and "page: https://example.com/a/" in out, out
        for want in ("본문", "꾸밈", "![절대](", "![상대](", "![띄어쓰기](", "![상대 위치](", "![깨진 주소]("):
            assert want in out, (want, out)
        for gone in ("숨은 글", "display", "alert", "Attached"):
            assert gone not in out, (gone, out)
        assert out.count("](") == 5 and out.index("본문") < out.index("![절대]"), out
        assert ctx.skipped == {"image": 1}, ctx.skipped


def test_a_word_page_takes_its_title_from_the_html_and_hides_its_resources():
    """Word's single-file page has no Subject: its <title> is the title. The parts its <link> elements name (the file
    list, the theme) are the page's own, not attachments."""
    html = ('<html><head><title> 보고서\n 초안 </title><link rel=File-List href="doc_files/filelist.xml">'
            '<link rel=themeData href="doc_files/themedata.thmx"></head><body><p>워드 본문</p><![if !vml]>'
            '<img src="doc_files/image001.png" alt="그림"><![endif]></body></html>')
    data = page([("Content-Location: file:///C:/D1F0/doc.htm\nContent-Type: text/html; charset=utf-8", html),
                 picture("file:///C:/D1F0/doc_files/image001.png"),
                 ("Content-Location: file:///C:/D1F0/doc_files/filelist.xml\nContent-Type: text/xml; charset=utf-8",
                  '<xml><o:MainFile HRef="../doc.htm"/></xml>'),
                 ("Content-Location: file:///C:/D1F0/doc_files/themedata.thmx\nContent-Type: "
                  "application/vnd.ms-officetheme\nContent-Transfer-Encoding: base64", PNG)])
    out, doc, ctx = read(data)
    assert doc.title == "보고서 초안" and "워드 본문" in out and "![그림](" in out, out
    assert "MainFile" not in out and "Attached" not in out and not ctx.skipped, (out, ctx.skipped)


def test_the_pages_a_frameset_names_follow_it():
    """An Excel page is a frameset: the sheets its frames name are read after it, each with the pictures and
    stylesheet it names by location, before the parts no page names, whatever their order. The title is the first
    page's; a stylesheet's url() resolves against the sheet; an empty picture source names nothing."""
    root = '<html><head><title>통합 문서</title></head><frameset><frame src="b_files/sheet001.htm"></frameset></html>'
    sheet = ('<html><head><title>시트</title><link rel=Stylesheet href=css/s.css></head><body><table><tr>'
             '<td class=x>셀</td></tr></table><img src="image001.png" alt="표 그림"><img src="" alt="빈"></body></html>')
    data = page([("Content-Location: file:///C:/X/b.htm\nContent-Type: text/html; charset=utf-8", root),
                 picture("file:///C:/X/b_files/image001.png"), picture("file:///C:/X/b_files/bg.gif"),
                 ("Content-Location: file:///C:/X/b_files/css/s.css\nContent-Type: text/css",
                  ".x { background: url(../bg.gif) }"),
                 ("Content-Location: file:///C:/X/b_files/sheet001.htm\nContent-Type: text/html; charset=utf-8",
                  sheet)])
    out, doc, ctx = read(data)
    assert doc.title == "통합 문서" and "셀" in out and "![표 그림](" in out and ".x" not in out, out
    assert out.count("](") == 1 and ctx.skipped == {"image": 1}, (out, ctx.skipped)


def test_a_message_names_its_parts_by_location_against_its_base():
    """A multipart/related's own Content-Location is the base its parts' relative locations resolve against; a
    reference matches a part's location percent-decoded, as resolved or as written; a `cid:` reference of any case
    matches a Content-ID; a reference no URL parser takes matches only a location written as it is."""
    html = ('<p>본문</p><img src="http://site/dir/a.png" alt="기준"><img src="b.png" alt="그대로">'
            '<img src="http://site/dir/d e.png" alt="인코딩"><img src="f g.png" alt="적힌 인코딩">'
            '<img src="CID:p1@x" alt="대문자"><img src="http://[q" alt="깨짐"><img src="http://[zz" alt="없음">')
    data = ('From: a@b.c\nSubject: 위치\nMIME-Version: 1.0\nContent-Type: multipart/related; boundary="B"\n'
            'Content-Location: http://site/dir/\n\n'
            f'--B\nContent-Type: text/html; charset=utf-8\nContent-Location: http://other/x.htm\n\n{html}\n'
            f'--B\n{picture("a.png")[0]}\n\n{PNG}\n--B\n{picture("b.png")[0]}\n\n{PNG}\n'
            f'--B\n{picture("d%20e.png")[0]}\n\n{PNG}\n--B\n{picture("f%20g.png")[0]}\n\n{PNG}\n'
            f'--B\nContent-Type: image/png\nContent-Transfer-Encoding: base64\nContent-ID: <p1@x>\n\n{PNG}\n'
            f'--B\n{picture("http://[q")[0]}\n\n{PNG}\n--B--\n').encode("utf-8")
    out, _, ctx = read(data, "a.eml")
    for want in ("![기준](", "![그대로](", "![인코딩](", "![적힌 인코딩](", "![대문자](", "![깨짐]("):
        assert want in out, (want, out)
    assert out.count("](") == 6 and ctx.skipped == {"image": 1}, (out, ctx.skipped)


def related(parts, location=""):
    """A multipart/related body part of `parts`, each (headers, body), its boundary unique to it."""
    b = f"R{len(parts)}{len(location)}"
    head = f'Content-Type: multipart/related; boundary="{b}"' + (f"\nContent-Location: {location}" if location else "")
    return head, "".join(f"--{b}\n{h}\n\n{body}\n" for h, body in parts) + f"--{b}--"


def test_a_multipart_names_only_its_own_parts_and_those_around_it():
    """The parts a multipart/related names by location are named in it and in what it holds, not after it: a page
    after it names none of them; a page in a multipart it holds names its parts, read before its pictures."""
    inner = related([("Content-Type: text/html; charset=utf-8", '<p>안</p><img src="http://x/out.png" alt="바깥">')])
    first = related([("Content-Type: text/html; charset=utf-8\nContent-Location: http://x/", "<p>첫 쪽</p>"),
                     picture("http://x/out.png"), inner], "http://x/")
    after = "Content-Type: text/html; charset=utf-8", '<p>뒤</p><img src="out.png" alt="밖">'
    data = ('From: a@b.c\nSubject: 범위\nMIME-Version: 1.0\nContent-Type: multipart/mixed; boundary="M"\n\n'
            f"--M\n{first[0]}\n\n{first[1]}\n--M\n{after[0]}\n\n{after[1]}\n--M--\n").encode("utf-8")
    out, _, ctx = read(data, "a.eml")
    assert "![바깥](" in out and "![밖]" not in out and out.count("](") == 1, out
    assert out.index("첫 쪽") < out.index("안") < out.index("뒤") and ctx.skipped == {"image": 1}, (out, ctx.skipped)


def test_a_later_stylesheet_overrides_an_earlier_one():
    html = ('<link rel=stylesheet href=a.css><link rel=stylesheet href=b.css><p class=y>숨음</p><p class=z>보임</p>'
            '<p>본문</p>')
    out, _, _ = read(page([("Content-Location: http://x/\nContent-Type: text/html", html),
                           ("Content-Location: http://x/a.css\nContent-Type: text/css",
                            ".a { display: block } .y { display: block } .z { display: none }"),
                           ("Content-Location: http://x/b.css\nContent-Type: text/css",
                            ".y { display: none } .k { display: none } .z { display: block }")]))
    assert "숨음" not in out and "보임" in out and "본문" in out, out


def test_stylesheet_limits_are_counted_and_bound_the_work():
    """A sheet past MAX_SHEET characters is counted under css; one rule of hundreds of thousands of selectors costs
    no more than the MAX_SELECTORS a page keeps, the selectors past them left out."""
    big = ".gone { display: none }" + " " * (2**20)
    out, _, ctx = read(page([("Content-Location: http://x/\nContent-Type: text/html",
                              '<link rel=stylesheet href=s.css><p class=gone>숨음</p><p>본문</p>'),
                             ("Content-Location: http://x/s.css\nContent-Type: text/css", big)]))
    assert "숨음" not in out and "본문" in out and ctx.skipped == {"css": 1}, (out, ctx.skipped)
    wide = ("a," * 100_000 + "b { display: none }\n") * 5
    t0 = time.perf_counter()
    out, _, ctx = read(page([("Content-Location: http://x/\nContent-Type: text/html",
                              '<link rel=stylesheet href=s.css><b>굵게</b><p>본문</p>'),
                             ("Content-Location: http://x/s.css\nContent-Type: text/css", wide[:2**20])]))
    took = time.perf_counter() - t0
    assert took < 0.25 and "굵게" in out and "본문" in out and ctx.skipped == {"css": 1}, (took, out)


def test_frames_sharing_one_large_stylesheet_read_it_once():
    """Hundreds of frames, each with a style of its own, link one large stylesheet: it is decoded and parsed once."""
    sheet = "".join(f".c{i} {{ display: none; background: url(u{i}.png) }}\n" for i in range(60000))[:2**20]
    frames = [(f"Content-Location: http://x/f{i}.htm\nContent-Type: text/html",
               f"<style>.z{i} {{}}</style><link rel=stylesheet href=s.css><p class=c1>숨음</p><p>f{i}</p>")
              for i in range(300)]
    t0 = time.perf_counter()
    out, _, _ = read(page([("Content-Location: http://x/\nContent-Type: text/html", "<p>root</p>"),
                           ("Content-Location: http://x/s.css\nContent-Type: text/css", sheet)] + frames))
    took = time.perf_counter() - t0
    assert took < 3 and "f299" in out and "숨음" not in out and "Attached" not in out, (took, out[-300:])


def test_gate_reads_a_saved_page():
    os.environ["PHRO_READER_CACHE"] = str(tmp())
    for name in ("a.mht", "a.mhtml"):
        p = tmp() / name
        p.write_bytes(blink())
        assert gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(p)}}) is not None, name
    p = tmp() / "plain.mht"
    p.write_bytes(b"<html><body>just html</body></html>")
    assert gate.decide({"tool_name": "Read", "tool_input": {"file_path": str(p)}}) is None


def main():
    for name, fn in sorted(globals().items()):
        if name.startswith("test_") and callable(fn):
            fn()
    print("pass")


if __name__ == "__main__":
    main()

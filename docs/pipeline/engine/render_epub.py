import os, re, sys, time, uuid, zipfile, mimetypes
import xml.etree.ElementTree as ET
from assemble import serialize, toc_entries, retarget, _esc, err
from render_pdf import read

XHTML = ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
         '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="en" xml:lang="en">'
         '<head><meta charset="utf-8"/><title>%s</title><link rel="stylesheet" type="text/css" href="style.css"/></head>'
         '<body>%s</body></html>')


def nested_nav(entries, href):
    """Entries -> nested <ol> (levels may skip)."""
    root = {"level": 0, "kids": []}
    stack = [root]
    for o in entries:
        node = {"level": o["level"], "o": o, "kids": []}
        while stack[-1]["level"] >= o["level"]:
            stack.pop()
        stack[-1]["kids"].append(node); stack.append(node)
    def r(n):
        if not n["kids"]:
            return ""
        li = []
        for k in n["kids"]:
            o = k["o"]; num = f'{o["num"]} ' if o["num"] else ""
            li.append(f'<li><a href="{href(o)}">{_esc(num + o["title"])}</a>{r(k)}</li>')
        return "<ol>" + "".join(li) + "</ol>"
    return r(root)


def render(book, root, build, out):
    m = book.meta
    for p in book.parts:
        retarget(p.root, book, ".xhtml", p.id)
    ch = {"title.xhtml": (m["title"], XHTML % (_esc(m["title"]),
          f"<div class='titlepage'><h1 class='title'>{_esc(m['title'])}</h1><p class='sub'>{_esc(m.get('subtitle',''))}</p>"
          f"<p class='meta'>{_esc(m.get('author',''))} &#183; v{_esc(str(m.get('version','')))}</p></div>"))}
    for p in book.parts:
        ch[p.id + ".xhtml"] = (p.title, XHTML % (_esc(p.title), serialize(p.root, xml=True)))
    entries = toc_entries(book)
    nav = XHTML % ("Contents", "<nav epub:type='toc' id='toc'><h1>Contents</h1>"
                   + nested_nav(entries, lambda o: f"{o['part']}.xhtml#{o['id']}") + "</nav>")
    allx = {"nav.xhtml": nav, **{k: v[1] for k, v in ch.items()}}
    ids = {}
    for fn, x in allx.items():
        try:
            tree = ET.fromstring(x.split("<!DOCTYPE html>\n", 1)[1])
        except ET.ParseError as e:
            err(f"epub: {fn} not well-formed: {e}"); continue
        ids[fn] = {e.get("id") for e in tree.iter() if e.get("id")}
    for fn, x in allx.items():
        for h in re.findall(r'href="([^"]*)"', x):
            if re.match(r"^[a-z]+:", h) or h == "style.css" or h.removeprefix("assets/") in book.assets:
                continue
            f, _, fr = h.partition("#"); f = f or fn
            if f not in ids or (fr and fr not in ids[f]):
                err(f"epub: dangling link {h} in {fn}")
    mf = ['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
          '<item id="css" href="style.css" media-type="text/css"/>']
    spine = []
    for i, fn in enumerate(ch):
        mf.append(f'<item id="c{i}" href="{fn}" media-type="application/xhtml+xml"/>'); spine.append(f'<itemref idref="c{i}"/>')
    for i, name in enumerate(book.assets):
        mt = mimetypes.guess_type(name)[0] or "application/octet-stream"
        mf.append(f'<item id="a{i}" href="assets/{name}" media-type="{mt}"/>')
    uid = uuid.uuid5(uuid.NAMESPACE_URL, "docpipe:" + m["title"])
    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="uid">urn:uuid:{uid}</dc:identifier>
<dc:title>{_esc(m['title'])}</dc:title><dc:creator>{_esc(m.get('author',''))}</dc:creator><dc:language>en</dc:language>
<meta property="dcterms:modified">{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}</meta></metadata>
<manifest>{''.join(mf)}</manifest><spine>{''.join(spine)}</spine></package>"""
    container = ('<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                 '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "book.epub")
    css = read(root, "themes", "common.css") + "\n" + read(root, "themes", "epub.css") + "\n" + read(root, m.get("theme", "themes/theme.css"))
    Z = zipfile.ZIP_DEFLATED
    with zipfile.ZipFile(path, "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", container, compress_type=Z)
        z.writestr("OEBPS/content.opf", opf, compress_type=Z)
        z.writestr("OEBPS/style.css", css, compress_type=Z)
        for fn, x in allx.items():
            z.writestr("OEBPS/" + fn, x, compress_type=Z)
        for name, src in book.assets.items():
            z.write(src, "OEBPS/assets/" + name, compress_type=Z)
    print("epub ->", path)

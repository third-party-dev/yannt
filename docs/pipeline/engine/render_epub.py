import itertools
import mimetypes
import os
import re
import tempfile
import time
import uuid
import zipfile
import xml.etree.ElementTree as ET
from html import escape
from assemble import serialize, toc_entries, toc_tree, nested_toc_html, retarget, _esc, err
from render_pdf import read

XHTML = ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
         '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="en" xml:lang="en">'
         '<head><meta charset="utf-8"/><title>%s</title><link rel="stylesheet" type="text/css" href="style.css"/></head>'
         '<body>%s</body></html>')


def ncx_nav(items, title, uid):
    """Provide the same navigation for readers that use the older NCX format."""
    root = ET.Element("ncx", xmlns="http://www.daisy.org/z3986/2005/ncx/", version="2005-1")
    head = ET.SubElement(root, "head")
    ET.SubElement(head, "meta", name="dtb:uid", content=f"urn:uuid:{uid}")
    ET.SubElement(ET.SubElement(root, "docTitle"), "text").text = title
    order = itertools.count(1)

    def append(parent, children):
        for item in children:
            position = next(order)
            point = ET.SubElement(parent, "navPoint", id=f"point-{position}", playOrder=str(position))
            ET.SubElement(ET.SubElement(point, "navLabel"), "text").text = item["label"]
            ET.SubElement(point, "content", src=item["href"])
            append(point, item["children"])

    append(ET.SubElement(root, "navMap"), items)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def render(book, root, build, out):
    m = book.meta
    listing_css = []
    for p in book.parts:
        for style in p.root.xpath('.//style[@data-source-style]'):
            listing_css.append(style.text or "")
            style.drop_tree()
        retarget(p.root, book, ".xhtml", p.id)
    byline = " &#183; ".join(_esc(str(value)) for value in
                            (m.get("author"), f"v{m['version']}" if m.get("version") else None) if value)
    ch = {"title.xhtml": (m["title"], XHTML % (_esc(m["title"]),
          f"<div class='titlepage'><h1 class='title'>{_esc(m['title'])}</h1><p class='sub'>{_esc(m.get('subtitle',''))}</p>"
          f"<p class='meta'>{byline}</p></div>"))}
    for p in book.parts:
        ch[p.id + ".xhtml"] = (p.title, XHTML % (_esc(p.title), serialize(p.root, xml=True)))
    navigation = toc_tree(toc_entries(book), lambda entry: f"{entry['part']}.xhtml#{entry['id']}")
    nav = XHTML % ("Contents", "<nav epub:type='toc' id='toc'><h1>Contents</h1>"
                   + nested_toc_html(navigation) + "</nav>")
    allx = {"nav.xhtml": nav, **{k: v[1] for k, v in ch.items()}}
    ids, links = {}, {}
    for fn, x in allx.items():
        try:
            tree = ET.fromstring(x.split("<!DOCTYPE html>\n", 1)[1])
        except ET.ParseError as e:
            err(f"epub: {fn} not well-formed: {e}"); continue
        ids[fn] = {e.get("id") for e in tree.iter() if e.get("id")}
        links[fn] = [el.get("href") for el in tree.iter() if el.get("href")]
    for fn, hrefs in links.items():
        for h in hrefs:
            if re.match(r"^[a-z]+:", h) or h == "style.css" or h.partition("#")[0].removeprefix("assets/") in book.assets:
                continue
            f, _, fr = h.partition("#"); f = f or fn
            if f not in ids or (fr and fr not in ids[f]):
                err(f"epub: dangling link {h} in {fn}")
    mf = ['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
          '<item id="ncx" href="toc.ncx" media-type="application/x-dtbncx+xml"/>',
          '<item id="css" href="style.css" media-type="text/css"/>']
    spine = []
    for i, fn in enumerate(ch):
        mf.append(f'<item id="c{i}" href="{fn}" media-type="application/xhtml+xml"/>'); spine.append(f'<itemref idref="c{i}"/>')
    for i, name in enumerate(book.assets):
        mt = mimetypes.guess_type(name)[0] or "application/octet-stream"
        mf.append(f'<item id="a{i}" href="assets/{escape(name, quote=True)}" media-type="{mt}"/>')
    uid = uuid.uuid5(uuid.NAMESPACE_URL, "docpipe:" + m["title"])
    creator = f"<dc:creator>{_esc(m['author'])}</dc:creator>" if m.get("author") else ""
    ncx = ncx_nav(navigation, m["title"], uid)
    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="uid">urn:uuid:{uid}</dc:identifier>
<dc:title>{_esc(m['title'])}</dc:title>{creator}<dc:language>en</dc:language>
<meta property="dcterms:modified">{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}</meta></metadata>
<manifest>{''.join(mf)}</manifest><spine toc="ncx">{''.join(spine)}</spine></package>"""
    container = ('<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                 '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
    os.makedirs(out, exist_ok=True)
    path = os.path.join(out, "book.epub")
    css = read(root, "themes", "common.css") + "\n" + read(root, "themes", "epub.css") + "\n" + read(root, m.get("theme", "themes/theme.css"))
    css += "\n" + "\n".join(listing_css)
    Z = zipfile.ZIP_DEFLATED
    with tempfile.TemporaryDirectory(dir=out) as staging:
        archive = os.path.join(staging, "book.epub")
        with zipfile.ZipFile(archive, "w") as z:
            z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
            z.writestr("META-INF/container.xml", container, compress_type=Z)
            z.writestr("OEBPS/content.opf", opf, compress_type=Z)
            z.writestr("OEBPS/style.css", css, compress_type=Z)
            z.writestr("OEBPS/toc.ncx", ncx, compress_type=Z)
            for fn, x in allx.items():
                z.writestr("OEBPS/" + fn, x, compress_type=Z)
            for name, src in book.assets.items():
                z.write(src, "OEBPS/assets/" + name, compress_type=Z)
        os.replace(archive, path)
    print("epub ->", path)

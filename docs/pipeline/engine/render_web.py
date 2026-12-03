import os, shutil
from jinja2 import Template
from assemble import serialize, toc_html, retarget
from render_pdf import read


def render(book, root, build, out):
    m = book.meta
    d = os.path.join(out, "web")
    shutil.rmtree(d, ignore_errors=True)
    os.makedirs(os.path.join(d, "assets"))
    css = "\n".join(read(root, "themes", f) for f in ("common.css", "web.css")) + "\n" + read(root, m.get("theme", "themes/theme.css"))
    open(os.path.join(d, "style.css"), "w").write(css)
    open(os.path.join(d, "site.js"), "w").write(read(root, "templates", "site.js"))
    for name, src in book.assets.items():
        shutil.copy(src, os.path.join(d, "assets", name))
    tpl = Template(read(root, "templates", "web.html.j2"))
    sidebar = toc_html(book, ext=".html")
    parts = book.parts
    for i, p in enumerate(parts):
        retarget(p.root, book, ".html", p.id)
        html = tpl.render(meta=m, title=f"{p.title} - {m['title']}", sidebar=sidebar, body=serialize(p.root),
                          prev=parts[i - 1] if i else None, next=parts[i + 1] if i + 1 < len(parts) else None, index=False)
        open(os.path.join(d, p.id + ".html"), "w", encoding="utf-8").write(html)
    home = tpl.render(meta=m, title=m["title"], sidebar=sidebar, body=f"<h1 class='h1'>{m['title']}</h1><p>{m.get('subtitle','')}</p>"
                      + toc_html(book, ext=".html"), prev=None, next=parts[0] if parts else None, index=True)
    open(os.path.join(d, "index.html"), "w", encoding="utf-8").write(home)
    print("web  ->", d + "/index.html")

import os, shutil
from html import escape
from jinja2 import Template
from assemble import serialize, toc_html, toc_entries, retarget
from render_pdf import read


def source_tree(pages, current):
    tree = {}
    for page in pages:
        node = tree
        segments = page.spec["source_path"].split("/")
        for folder in segments[:-1]:
            node = node.setdefault(folder, {})
        node[segments[-1]] = page

    def render(node):
        rows = []
        active = False
        for label, value in node.items():
            if isinstance(value, dict):
                children, contains_current = render(value)
                opened = " open" if contains_current else ""
                rows.append(f'<li><details{opened}><summary>{escape(label)}</summary>{children}</details></li>')
            else:
                contains_current = value.id == current
                selected = ' aria-current="page"' if contains_current else ""
                rows.append(f'<li><a href="{value.id}.html"{selected}>{escape(label)}</a></li>')
            active = active or contains_current
        return "<ul>" + "".join(rows) + "</ul>", active

    content, active = render(tree)
    opened = " open" if active else ""
    return f'<li><details{opened}><summary>Source files</summary>{content}</details></li>'


def sidebar_html(book, current=None):
    rows = []
    headings = toc_entries(book)
    for part in book.parts:
        if "source_path" in part.spec:
            continue
        for heading in headings:
            if heading["part"] == part.id:
                number = f'<span class="num">{escape(heading["num"])}</span> ' if heading["num"] else ""
                label = number + escape(heading["title"])
                rows.append(f'<li class="toc-l{heading["level"]}"><a href="{part.id}.html#{heading["id"]}">{label}</a></li>')
        files = [page for page in book.parts if page.spec.get("source_index") == part.id]
        if files:
            rows.append(source_tree(files, current))
    return '<ol class="toc-list">' + "".join(rows) + "</ol>"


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
    parts = book.parts
    for i, p in enumerate(parts):
        sidebar = sidebar_html(book, p.id)
        retarget(p.root, book, ".html", p.id)
        html = tpl.render(meta=m, title=f"{p.title} - {m['title']}", sidebar=sidebar, body=serialize(p.root),
                          prev=parts[i - 1] if i else None, next=parts[i + 1] if i + 1 < len(parts) else None, index=False)
        open(os.path.join(d, p.id + ".html"), "w", encoding="utf-8").write(html)
    home = tpl.render(meta=m, title=m["title"], sidebar=sidebar_html(book), body=f"<h1 class='h1'>{m['title']}</h1><p>{m.get('subtitle','')}</p>"
                      + toc_html(book, ext=".html"), prev=None, next=parts[0] if parts else None, index=True)
    open(os.path.join(d, "index.html"), "w", encoding="utf-8").write(home)
    print("web  ->", d + "/index.html")

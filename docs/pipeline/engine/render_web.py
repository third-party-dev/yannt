import os, shutil
from html import escape
from jinja2 import Template
from assemble import serialize, toc_html, toc_entries, retarget
from render_pdf import read


def source_tree(part, pages, current, headings):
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
                rows.append(f'<li><details{opened}><summary>{escape(label)}</summary><ul>{children}</ul></details></li>')
            else:
                contains_current = value.id == current
                selected = ' aria-current="page"' if contains_current else ""
                rows.append(f'<li><a href="{value.id}.html"{selected}>{escape(label)}</a></li>')
            active = active or contains_current
        return "".join(rows), active

    content, active = render(tree)
    active = active or part.id == current
    opened = " open" if active else ""
    selected = ' aria-current="page"' if part.id == current else ""
    overview = f'<li><a href="{part.id}.html"{selected}>Overview</a></li>'
    sections = "".join(f'<li><a href="{part.id}.html#{heading["id"]}">{escape(heading["title"])}</a></li>'
                       for heading in headings if heading["level"] > 1)
    return (f'<details{opened}><summary>{escape(part.title)}</summary>'
            f'<ul>{overview}{sections}{content}</ul></details>')


def sidebar_html(book, current=None):
    rows = []
    headings = toc_entries(book)
    children = {}
    for page in book.parts:
        children.setdefault(page.spec.get("api_parent"), []).append(page)

    def api_branch(page):
        active = page.id == current
        selected = ' aria-current="page"' if active else ""
        title = escape(page.title)
        nested = [api_branch(child) for child in children.get(page.id, ())]
        if nested:
            opened = " open" if active or any(contains_current for _, contains_current in nested) else ""
            branch = f'<details{opened}><summary>{title}</summary><ul>'
            branch += f'<li><a href="{page.id}.html"{selected}>Overview</a></li>'
            branch += "".join(f"<li>{markup}</li>" for markup, _ in nested) + "</ul></details>"
            return branch, bool(opened)
        return f'<a href="{page.id}.html"{selected}>{title}</a>', active

    for part in book.parts:
        if part.spec.get("api_parent") or "source_path" in part.spec:
            continue
        if part.kind == "api-page":
            rows.append(f'<li class="sidebar-part">{api_branch(part)[0]}</li>')
            continue
        part_headings = [heading for heading in headings if heading["part"] == part.id]
        files = [page for page in book.parts if page.spec.get("source_index") == part.id]
        if files:
            tree = source_tree(part, files, current, part_headings)
            rows.append(f'<li class="sidebar-part">{tree}</li>')
            continue
        for index, heading in enumerate(part_headings):
            number = f'<span class="num">{escape(heading["num"])}</span> ' if heading["num"] else ""
            label = number + escape(heading["title"])
            classes = f'toc-l{heading["level"]}'
            if index == 0 or heading["level"] == 1:
                classes += " sidebar-part"
            rows.append(f'<li class="{classes}"><a href="{part.id}.html#{heading["id"]}">{label}</a></li>')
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
        sections = [heading for heading in book.outline
                    if heading["part"] == p.id and heading["level"] == 2 and not heading["skip"]]
        page_outline = ""
        if p.kind == "api-page" and sections:
            links = "".join(f'<li><a href="#{section["id"]}">{escape(section["title"])}</a></li>'
                            for section in sections)
            page_outline = f'<nav class="page-outline" aria-label="On this page"><ul>{links}</ul></nav>'
        html = tpl.render(meta=m, title=f"{p.title} - {m['title']}", sidebar=sidebar, body=serialize(p.root), page_outline=page_outline,
                          prev=parts[i - 1] if i else None, next=parts[i + 1] if i + 1 < len(parts) else None, index=False)
        open(os.path.join(d, p.id + ".html"), "w", encoding="utf-8").write(html)
    home = tpl.render(meta=m, title=m["title"], sidebar=sidebar_html(book), body=f"<h1 class='h1'>{m['title']}</h1><p>{m.get('subtitle','')}</p>"
                      + toc_html(book, ext=".html"), prev=None, next=parts[0] if parts else None, index=True)
    open(os.path.join(d, "index.html"), "w", encoding="utf-8").write(home)
    print("web  ->", d + "/index.html")

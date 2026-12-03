import os, shutil, logging
from jinja2 import Template
from assemble import serialize, toc_html, _esc


def read(*p):
    return open(os.path.join(*p), encoding="utf-8").read()


def render(book, root, build, out):
    m = book.meta
    css = "\n".join(read(root, "themes", f) for f in ("common.css", "print.css")) + "\n" + read(root, m.get("theme", "themes/theme.css"))
    body = "\n".join(serialize(p.root) for p in book.parts)
    html = Template(read(root, "templates", "print.html.j2")).render(
        meta=m, css=css, body=body, toc=toc_html(book), date=__import__("time").strftime("%Y-%m-%d"))
    os.makedirs(os.path.join(build, "assets"), exist_ok=True)
    for name, src in book.assets.items():
        shutil.copy(src, os.path.join(build, "assets", name))
    page = os.path.join(build, "book.print.html")
    open(page, "w", encoding="utf-8").write(html)
    from weasyprint import HTML
    logging.getLogger("weasyprint").setLevel(logging.WARNING)
    os.makedirs(out, exist_ok=True)
    pdf = os.path.join(out, "book.pdf")
    HTML(filename=page, base_url=build + "/").write_pdf(pdf)
    print("pdf  ->", pdf)

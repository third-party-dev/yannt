"""Assemble manifest parts into one canonical book (per target).

Contract for every part (markdown, html or generated) is an HTML *fragment*.
The assembler namespaces ids, resolves cross references, builds the outline and
numbers headings. It never decides how anything looks: that is CSS.
"""
import json, os, re, shutil, subprocess, sys
import lxml.html as LH
import yaml
from markdown_it import MarkdownIt
from mdit_py_plugins.anchors import anchors_plugin
from mdit_py_plugins.footnote import footnote_plugin
from mdit_py_plugins.front_matter import front_matter_plugin

HEAD = ("h1", "h2", "h3", "h4", "h5", "h6")
TARGET_ONLY = {"pdf": "print-only", "web": "web-only", "epub": "epub-only"}
ALL_ONLY = set(TARGET_ONLY.values())
ERRORS = []


def err(msg):
    ERRORS.append(msg)
    print("ERROR:", msg, file=sys.stderr)


class Part:
    def __init__(self, spec):
        self.id = spec["id"]
        self.spec = spec
        self.kind = spec["type"]
        self.targets = spec.get("targets")
        self.level_offset = int(spec.get("level_offset", 0))
        self.numbered = spec.get("numbered", True)
        self.root = None            # <section class="part">
        self.symbols = []
        self.srcdir = "."
        self.title = spec.get("title")


class Book:
    def __init__(self, meta, target):
        self.meta, self.target = meta, target
        self.parts, self.outline, self.idmap, self.symbols, self.assets = [], [], {}, {}, {}
        self.byfile = {}


def load_manifest(path):
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


# Plain CommonMark + pipe tables + strikethrough; raw HTML passes through (needed for the
# few cases markdown cannot express). Heading ids come from the anchors plugin.
_MD = (MarkdownIt("commonmark", {"html": True})
       .enable(["table", "strikethrough"])
       .use(front_matter_plugin).use(footnote_plugin)
       .use(anchors_plugin, min_level=1, max_level=6))


def md_to_html(path):
    with open(path, encoding="utf-8") as f:
        return _MD.render(f.read())


def run_generator(part, root, build):
    spec = part.spec
    out = os.path.join(build, "gen", part.id + ".html")
    sym = os.path.join(build, "gen", part.id + ".symbols.json")
    os.makedirs(os.path.dirname(out), exist_ok=True)
    cmd = [sys.executable, os.path.join(root, spec["generator"]), "--out", out, "--symbols", sym, "--root", root] \
        + [str(a) for a in spec.get("args", [])]
    r = subprocess.run(cmd, capture_output=True, text=True)
    sys.stdout.write(r.stdout)
    if r.returncode:
        raise SystemExit(f"generator {spec['generator']} failed:\n{r.stderr}")
    part.symbols = json.load(open(sym, encoding="utf-8"))
    return open(out, encoding="utf-8").read()


def fragment(text):
    div = LH.fragment_fromstring(text, create_parent="div")
    return div


def load_part(part, root, build):
    spec = part.spec
    if part.kind == "md":
        path = os.path.join(root, spec["src"]); part.srcdir = os.path.dirname(path)
        text = md_to_html(path)
    elif part.kind == "html":
        path = os.path.join(root, spec["src"]); part.srcdir = os.path.dirname(path)
        text = open(path, encoding="utf-8").read()
    elif part.kind == "generated":
        part.srcdir = root
        text = run_generator(part, root, build)
    else:
        raise SystemExit(f"unknown part type {part.kind!r}")
    div = fragment(text)
    sec = LH.Element("section", {"class": "part", "id": part.id, "data-part": part.id})
    if div.text and div.text.strip():
        p = LH.Element("p"); p.text = div.text; sec.append(p)
    sec.extend(list(div))
    part.root = sec


def has_class(el, c):
    return c in (el.get("class") or "").split()


def add_class(el, c):
    el.set("class", ((el.get("class") or "") + " " + c).strip())


def shift_headings(sec, off):
    if not off:
        return
    for h in list(sec.iter(*HEAD)):
        h.tag = "h%d" % min(6, int(h.tag[1]) + off)


def filter_targets(sec, target):
    for cls in ALL_ONLY:
        if TARGET_ONLY.get(target) == cls:
            continue
        for el in list(sec.xpath(f".//*[contains(concat(' ', normalize-space(@class), ' '), ' {cls} ')]")):
            el.getparent().remove(el)


def slugify(text):
    s = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return s or "section"


def assign_heading_ids(part):
    """Give every heading without an id a stable slug of its text (unique within the part),
    so anchors do not change when headings are reordered."""
    used = {el.get("id") for el in part.root.iter() if el.get("id") and el is not part.root}
    for h in part.root.iter(*HEAD):
        if h.get("id"):
            continue
        base = slugify(h.text_content())
        cand, n = base, 1
        while cand in used:
            cand = f"{base}-{n}"; n += 1
        h.set("id", cand); used.add(cand)


def namespace_ids(part, book):
    local = {}
    for el in part.root.iter():
        i = el.get("id")
        if i and el is not part.root:
            local[i] = f"{part.id}--{i}"
    for el in part.root.iter():
        i = el.get("id")
        if i and el is not part.root:
            el.set("id", local[i])
    for a in part.root.iter("a"):
        h = a.get("href", "")
        if h.startswith("#") and h[1:] in local:
            a.set("href", "#" + local[h[1:]])
    for el in part.root.iter():
        i = el.get("id")
        if i:
            book.idmap[i] = part.id
    for s in part.symbols:
        book.symbols.setdefault(s["name"], []).append(f"{part.id}--{s['id']}")


FILELINK = re.compile(r"^([^:#?]+\.(?:md|html))(#.*)?$")


def resolve_links(book):
    for part in book.parts:
        for a in part.root.iter("a"):
            h = a.get("href", "")
            m = FILELINK.match(h)
            if m:                                   # plain relative link to another source file
                pid = book.byfile.get(os.path.basename(m.group(1)))
                if pid is None:
                    err(f"[{part.id}] link to unknown file {h}"); _unlink(a); continue
                h = "@" + pid + (m.group(2) or "")
            if h.startswith("@"):
                pid, _, frag = h[1:].partition("#")
                if pid not in {p.id for p in book.parts}:
                    # a part excluded from this target: drop the link, keep the text
                    _unlink(a); continue
                a.set("href", "#" + (f"{pid}--{frag}" if frag else pid))
            elif h.startswith("sym:"):
                tgt = book.symbols.get(h[4:])
                if not tgt:
                    err(f"[{part.id}] unresolved symbol {h[4:]!r}"); _unlink(a)
                elif len(tgt) > 1:
                    err(f"[{part.id}] ambiguous symbol {h[4:]!r} ({len(tgt)} definitions)"); _unlink(a)
                else:
                    a.set("href", "#" + tgt[0])
            if a.get("href", "").startswith("#") and len(a.get("href")) > 1 and a.get("href")[1:] not in book.idmap:
                err(f"[{part.id}] dangling link {a.get('href')}")


def _unlink(a):
    a.drop_tag()


def collect_assets(part, book, root):
    elements = [*part.root.iter("img"), *part.root.xpath('.//a[@data-source-download]')]
    for img in elements:
        attribute = "href" if img.tag == "a" else "src"
        src = img.get(attribute, "")
        if not src or re.match(r"^[a-z]+:", src) or src.startswith("data:"):
            continue
        for base in (part.srcdir, root, os.path.join(root, "assets")):
            p = os.path.normpath(os.path.join(base, src))
            if os.path.exists(p):
                name = os.path.basename(p)
                if book.assets.get(name, p) != p:
                    err(f"asset name clash: {name}")
                book.assets[name] = p
                img.set(attribute, "assets/" + name)
                break
        else:
            err(f"[{part.id}] missing asset {src}")


def build_outline(book):
    counters = [0] * 6
    for part in book.parts:
        for h in part.root.iter(*HEAD):
            lvl = int(h.tag[1])
            text = h.text_content().strip()
            if not h.get("id"):
                h.set("id", f"{part.id}--h{len(book.outline) + 1}")
                book.idmap[h.get("id")] = part.id
            h.set("data-toc", h.get("data-toc") or text)
            h.set("data-running", h.get("data-running") or h.get("data-toc"))
            num = ""
            if part.numbered and not has_class(h, "unnumbered") and lvl <= book.meta.get("number_depth", 3):
                counters[lvl - 1] += 1
                for j in range(lvl, 6):
                    counters[j] = 0
                num = ".".join(str(c) for c in counters[:lvl] if c)
                span = LH.Element("span", {"class": "secnum"}); span.text = num; span.tail = " " + (h.text or "")
                h.text = None; h.insert(0, span)
            else:
                add_class(h, "unnumbered")
            skip = has_class(h, "toc-skip")
            if skip:
                add_class(h, "no-bookmark")
            book.outline.append(dict(level=lvl, id=h.get("id"), num=num, title=h.get("data-toc"),
                                     skip=skip, part=part.id))
        if not part.title:
            first = next((o for o in book.outline if o["part"] == part.id), None)
            part.title = first["title"] if first else part.id


def assemble(manifest, target, root, build):
    book = Book(manifest, target)
    book.byfile = {os.path.basename(sp["src"]): sp["id"] for sp in manifest["parts"] if sp.get("src")}
    for spec in manifest["parts"]:
        part = Part(spec)
        if part.targets and target not in part.targets:
            continue
        load_part(part, root, build)
        shift_headings(part.root, part.level_offset)
        filter_targets(part.root, target)
        assign_heading_ids(part)
        namespace_ids(part, book)
        collect_assets(part, book, root)
        book.parts.append(part)
    resolve_links(book)
    build_outline(book)
    return book


# ---- helpers shared by renderers ----
def toc_entries(book):
    d = book.meta.get("toc_depth", 2)
    return [o for o in book.outline if not o["skip"] and o["level"] <= d]


def serialize(el, xml=False):
    from lxml import etree
    if xml:
        s = etree.tostring(el, encoding="unicode", method="xml")
    else:
        s = LH.tostring(el, encoding="unicode", method="html")
    return s


def retarget(sec, book, ext, current, prefix=""):
    """Point links to other parts at their output pages."""
    for a in sec.iter("a"):
        h = a.get("href", "")
        if h.startswith("#") and len(h) > 1:
            pid = book.idmap.get(h[1:])
            if pid and pid != current:
                page = f"{prefix}{pid}{ext}"
                a.set("href", page + h if h[1:] != pid else page)


def toc_html(book, ext=None, current=None, flat=True):
    """Nested <ol> built from the outline. ext=None -> in-page anchors."""
    items = toc_entries(book)
    def href(o):
        if ext is None:
            return "#" + o["id"]
        return f"{o['part']}{ext}#{o['id']}"
    lines = ['<ol class="toc-list">']
    for o in items:
        n = f'<span class="num">{o["num"]}</span> ' if o["num"] else ""
        lines.append(f'<li class="toc-l{o["level"]}"><a href="{href(o)}">{n}{_esc(o["title"])}</a></li>')
    lines.append("</ol>")
    return "\n".join(lines)


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

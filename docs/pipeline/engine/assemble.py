"""Assemble manifest parts into one canonical book (per target).

Contract for every part (markdown, html or generated) is an HTML *fragment*.
The assembler namespaces ids, resolves cross references, builds the outline and
numbers headings. It never decides how anything looks: that is CSS.
"""
import json, os, re, subprocess, sys
from collections import defaultdict
from html import escape
from pathlib import Path
from urllib.parse import unquote, urlsplit
import lxml.html as LH
import yaml
from markdown_it import MarkdownIt
from mdit_py_plugins.anchors import anchors_plugin
from mdit_py_plugins.footnote import footnote_plugin
from mdit_py_plugins.front_matter import front_matter_plugin

HEAD = ("h1", "h2", "h3", "h4", "h5", "h6")
TARGET_ONLY = {"pdf": "print-only", "web": "web-only", "astro": "web-only", "epub": "epub-only",
               "man": "man-only", "info": "info-only"}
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
        self.byfile, self.known, self.collections = {}, {}, {}
        self.api_symbols = defaultdict(dict)
        self.excluded_ids = set()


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
    part.symbols = json.loads(Path(sym).read_text(encoding="utf-8"))
    return Path(out).read_text(encoding="utf-8")


def fragment(text):
    return LH.fragment_fromstring(text, create_parent="div") if text.strip() else LH.Element("div")


def load_part(part, root, build):
    spec = part.spec
    if part.kind == "md":
        path = os.path.join(root, spec["src"]); part.srcdir = os.path.dirname(path)
        text = md_to_html(path)
    elif part.kind == "html":
        path = os.path.join(root, spec["src"]); part.srcdir = os.path.dirname(path)
        text = Path(path).read_text(encoding="utf-8")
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
    if part.kind == "generated":
        heading = sec.find("./h1[@data-source-listing]")
        if heading is not None and part.title:
            heading.text = part.title
        if intro := spec.get("intro"):
            default_intro = sec.find("./p[@data-source-intro]")
            if default_intro is None:
                raise ValueError(f"[{part.id}] intro is supported by the source listing generator")
            path = Path(root) / intro
            if path.suffix.lower() == ".md":
                content = md_to_html(path)
            elif path.suffix.lower() == ".html":
                content = path.read_text(encoding="utf-8")
            else:
                raise ValueError(f"[{part.id}] intro must be a Markdown or HTML file: {intro}")
            authored = fragment(content)
            authored.set("data-origin", str(path))
            sec.replace(default_intro, authored)


def has_class(el, c):
    return c in (el.get("class") or "").split()


def add_class(el, c):
    el.set("class", ((el.get("class") or "") + " " + c).strip())


def shift_headings(sec, off):
    if not off:
        return
    for h in list(sec.iter(*HEAD)):
        h.tag = f"h{max(1, min(6, int(h.tag[1]) + off))}"


def filter_targets(sec, target):
    for el in list(sec.iterdescendants()):
        only = set((el.get("class") or "").split()) & ALL_ONLY
        if only and TARGET_ONLY.get(target) not in only:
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
            if i in local:
                err(f"[{part.id}] duplicate anchor {i!r}")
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
            if i in book.idmap:
                err(f"[{part.id}] duplicate destination {i!r}")
            book.idmap[i] = part.id
    for s in part.symbols:
        book.symbols.setdefault(s["name"], []).append(f"{part.id}--{s['id']}")


def origin(element, part):
    for parent in (element, *element.iterancestors()):
        if path := parent.get("data-origin"):
            return Path(path).parent, f"{path} ({parent.get('data-attachment-owner', part.id)})"
    return Path(part.srcdir), part.id


def resolve_links(book):
    included = {part.id: part for part in book.parts}
    for part in book.parts:
        for a in list(part.root.iter("a")):
            h = a.get("href", "")
            base, location = origin(a, part)
            url = urlsplit(h)
            if (not url.scheme and not url.netloc and not h.startswith("@")
                    and not url.path.startswith("/") and Path(url.path).suffix.lower() in (".md", ".html")
                    and "data-source-download" not in a.attrib):
                file = (base / unquote(url.path)).resolve()
                pid = book.byfile.get(file)
                if pid is None:
                    err(f"[{location}] link to unknown manual file {h}")
                    continue
                h = "@" + pid + ("#" + unquote(url.fragment) if url.fragment else "")
            if h.startswith("@"):
                pid, _, anchor = h[1:].partition("#")
                if pid not in book.known:
                    err(f"[{location}] unknown manual part {pid!r}")
                    continue
                if pid not in included:
                    a.drop_tag()
                    continue
                if a.get("data-part-title"):
                    a.text = included[pid].title
                a.set("href", "#" + (f"{pid}--{anchor}" if anchor else pid))
            elif h.startswith("api:"):
                query = h[4:]
                collection, sep, identity = query.partition(":")
                options = book.api_symbols.get(identity if sep else query, {})
                if sep:
                    options = {collection: options[collection]} if collection in options else {}
                if len(options) != 1:
                    problem = "ambiguous" if options else "unknown"
                    err(f"[{location}] {problem} API identity {query!r}")
                    continue
                pid, anchor = next(iter(options.values()))
                if pid not in included:
                    a.drop_tag()
                    continue
                a.set("href", "#" + (f"{pid}--{anchor}" if anchor else pid))
            elif h.startswith("sym:"):
                destinations = book.symbols.get(h[4:], ())
                present = [destination for destination in destinations if destination in book.idmap]
                if destinations and not present:
                    a.drop_tag()
                    continue
                if len(present) != 1:
                    problem = "ambiguous" if present else "unresolved"
                    err(f"[{location}] {problem} symbol {h[4:]!r}")
                    continue
                a.set("href", "#" + present[0])
            resolved = a.get("href", "")
            if resolved.startswith("#") and len(resolved) > 1 and resolved[1:] not in book.idmap:
                if resolved[1:] in book.excluded_ids:
                    a.drop_tag()
                else:
                    err(f"[{location}] dangling link {resolved}")
            a.attrib.pop("data-part-title", None)


def resolve_api_sources(book, manifest_root):
    listings = {}
    for part in book.parts:
        if part.kind != "generated":
            continue
        for section in part.root.xpath('.//section[@data-source-root][@data-source-file]'):
            root = section.attrib.pop("data-source-root")
            path = (manifest_root / root / section.get("data-source-file")).resolve()
            listing_id = part.spec.get("source_index", part.id)
            listings[listing_id, path] = {
                int(line.text): line for line in section.xpath('.//span[@data-source-line]')
            }
            for line in listings[listing_id, path].values():
                line.attrib.pop("data-source-line")
    for part in book.parts:
        for link in list(part.root.xpath('.//a[@data-api-source]')):
            collection = book.collections[link.attrib.pop("data-api-collection")]
            identity = link.attrib.pop("data-api-source")
            source = collection.records[identity]["source"]
            path = (collection.root / source["path"]).resolve()
            line = listings.get((collection.source_part, path), {}).get(source["line"])
            if line is None:
                link.drop_tag()
                continue
            link.set("href", "#" + line.get("id"))
            link.set("data-source-jump", "")
            pid, anchor = collection.destinations[identity]
            back = LH.Element("a", {"href": "#" + (f"{pid}--{anchor}" if anchor else pid),
                                   "class": "source-api-link",
                                   "aria-label": f"API reference for {identity}"})
            back.text = "API"
            line.getparent().append(back)


def collect_assets(part, book, root):
    if book.target == "epub":
        for download in part.root.xpath('.//a[@data-source-download]'):
            download.text = download.get("download", "Source file")
            download.drop_tag()
    elements = [*part.root.iter("img"), *part.root.xpath('.//a[@data-source-download]')]
    for element in elements:
        attribute = "href" if element.tag == "a" else "src"
        src = element.get(attribute, "")
        url = urlsplit(src)
        if not src or url.scheme or url.netloc:
            continue
        base, location = origin(element, part)
        for directory in dict.fromkeys((base, Path(root), Path(root) / "assets")):
            path = (directory / unquote(url.path)).resolve()
            if path.is_file():
                name = path.name
                if book.assets.get(name, path) != path:
                    err(f"[{location}] asset name clash: {name} ({book.assets[name]} and {path})")
                    break
                book.assets[name] = path
                element.set(attribute, "assets/" + name + ("#" + url.fragment if url.fragment else ""))
                break
        else:
            err(f"[{location}] missing asset {src}")


def build_outline(book):
    counters = [0] * 6
    depths = {}
    for part in book.parts:
        depth = depths.get(part.spec.get("api_parent"), -1) + 1
        depths[part.id] = depth
        if part.kind == "api-page":
            part.root.set("data-api-depth", str(min(depth, 3)))
        first_title = None
        for h in part.root.iter(*HEAD):
            lvl = int(h.tag[1])
            text = h.text_content().strip()
            if not h.get("id"):
                h.set("id", f"{part.id}--h{len(book.outline) + 1}")
                book.idmap[h.get("id")] = part.id
            h.set("data-toc", h.get("data-toc") or text)
            h.set("data-running", h.get("data-running") or h.get("data-toc"))
            if first_title is None:
                first_title = h.get("data-toc")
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
                                     skip=skip, part=part.id,
                                     api=part.kind == "api-page", book_level=lvl + depth))
        if not part.title:
            part.title = first_title or part.id


def prepare(manifest, root):
    from api_pages import Collection

    specs = {}
    for spec in manifest["parts"]:
        pid = spec["id"]
        if (not isinstance(pid, str) or not re.fullmatch(r"[\w][\w.-]*", pid)
                or pid in {"index", "nav", "title"} or pid in specs):
            raise ValueError(f"invalid or duplicate part ID {pid!r}")
        specs[pid] = spec
    prepared = []
    for spec in specs.values():
        if spec["type"] != "api":
            prepared.append(spec)
            continue
        try:
            collection = Collection(spec, Path(root), specs)
        except (ValueError, OSError, KeyError, TypeError, ImportError) as exc:
            raise ValueError(f"[{spec['id']}] {exc}") from exc
        for message in collection.diagnostics:
            print(f"API [{collection.id}] {message}", file=sys.stderr)
        prepared.append(collection)
    return prepared


def included_for(spec, target):
    targets = spec.get("targets")
    return not targets or target in targets or (target == "astro" and "web" in targets)


def assemble(manifest, target, root, build, prepared=None, select=None, split=None):
    book = Book(manifest, target)
    entries = []
    for entry in prepared if prepared is not None else prepare(manifest, root):
        if isinstance(entry, dict):
            entries.append((entry, None))
        else:
            book.collections[entry.id] = entry
            for name, dest in entry.destinations.items():
                book.api_symbols[name][entry.id] = dest
            entries.extend(entry.pages(target))
    for spec, section in entries:
        pid = spec["id"]
        if pid in book.known:
            err(f"duplicate logical part ID {pid!r}")
            continue
        book.known[pid] = spec
        if src := spec.get("src"):
            path = (Path(root) / src).resolve()
            if path in book.byfile:
                err(f"manual file {src!r} used by both {book.byfile[path]!r} and {pid!r}")
            book.byfile[path] = pid
        if not included_for(spec, target) or (select and not select.includes(spec)):
            continue
        part = Part(spec)
        if section is None:
            load_part(part, root, build)
        else:
            part.root, part.srcdir = section, root
        shift_headings(part.root, part.level_offset)
        assign_heading_ids(part)
        namespace_ids(part, book)
        filter_targets(part.root, target)
        book.parts.append(part)
    if select:
        select.prune(book)
    if split:
        split(book)
    previous_ids = set(book.idmap)
    book.idmap = {el.get("id"): part.id for part in book.parts for el in part.root.iter() if el.get("id")}
    book.excluded_ids = previous_ids - book.idmap.keys()
    resolve_api_sources(book, Path(root))
    build_outline(book)
    resolve_links(book)
    for part in book.parts:
        collect_assets(part, book, root)
        for element in part.root.xpath('.//*[@data-origin]'):
            element.attrib.pop("data-origin")
            element.attrib.pop("data-attachment-owner", None)
    return book


# ---- helpers shared by renderers ----
def toc_entries(book):
    d = book.meta.get("toc_depth", 2)
    return [o for o in book.outline if not o["skip"] and o["level"] <= (max(2, d) if o["api"] else d)]


def toc_tree(entries, href):
    root = {"level": 0, "children": []}
    stack = [root]
    for entry in entries:
        depth = entry["book_level"]
        node = {"level": depth, "children": [], "href": href(entry),
                "label": ((entry["num"] + " ") if entry["num"] else "") + entry["title"]}
        while stack[-1]["level"] >= depth:
            stack.pop()
        stack[-1]["children"].append(node)
        stack.append(node)
    return root["children"]


def nested_toc_html(items, tag="ol"):
    if not items:
        return ""
    return f"<{tag}>" + "".join(
        f'<li><a href="{escape(item["href"], quote=True)}">{_esc(item["label"])}</a>'
        + nested_toc_html(item["children"], tag) + "</li>" for item in items
    ) + f"</{tag}>"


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
        lines.append(f'<li class="toc-l{o["book_level"]}"><a href="{href(o)}">{n}{_esc(o["title"])}</a></li>')
    lines.append("</ol>")
    return "\n".join(lines)


def _esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")

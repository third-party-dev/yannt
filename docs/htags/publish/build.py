#!/usr/bin/env python3
"""Turn htags output into a paginated PDF (WeasyPrint) and an EPUB.

Reads  /in   (htags HTML dir: FILEMAP, S/ D/ R/ Y/ pages, search-index.js)
Writes /out/<name>.pdf, /out/<name>.epub, /out/<name>.html (print-ready source)
Env: SCOPE (comma-separated path prefixes), TITLE, SUBTITLE, PAPER
"""
import builtins, html as H, json, keyword, os, re, sys, time, uuid, zipfile
import xml.etree.ElementTree as ET
from collections import OrderedDict

IN, OUT, PUB = "/in", "/out", os.path.dirname(os.path.abspath(__file__))
SCOPE = [s for s in os.environ.get("SCOPE", "src/").split(",") if s]
TITLE = os.environ.get("TITLE", "Source reference")
SUBTITLE = os.environ.get("SUBTITLE", "")
PAPER = os.environ.get("PAPER", "A4")
NAME = re.sub(r"[^A-Za-z0-9._-]+", "_", TITLE)
esc = H.escape

# page presets: css size, page height, cover top padding, cover side padding, code pt, margins
_BIG = ("22mm 17mm 22mm 20mm", "24mm", "70mm", "6.8pt")
_SMALL = ("14mm 10mm 16mm 12mm", "12mm", "40mm", "6.2pt")
PRESETS = {
    "a4": ("A4", "297mm") + _BIG, "letter": ("Letter", "11in") + _BIG,
    "a5": ("A5", "210mm") + _SMALL, "b5": ("B5", "250mm") + (_SMALL[0], "16mm", "50mm", "6.5pt"),
    "6x9in": ("6in 9in", "9in") + _SMALL,
}
P = PRESETS.get(PAPER.lower(), (PAPER, "297mm") + _BIG)

# ---------- language-sensitive exclusions ----------
EXT = {"python": "py pyi", "c": "c h cc cpp cxx hpp hh", "javascript": "js mjs cjs jsx ts tsx", "shell": "sh bash"}
LANG_OF_EXT = {e: l for l, es in EXT.items() for e in es.split()}

def _load_list(lang):
    s = set()
    p = f"{PUB}/excludes/{lang}.txt"
    if os.path.exists(p):
        for ln in open(p, encoding="utf-8"):
            if not ln.lstrip().startswith("#"):
                s.update(ln.split())
    return s

EXCL = {l: _load_list(l) for l in EXT}
EXCL["python"] |= set(keyword.kwlist) | set(keyword.softkwlist) | set(dir(builtins)) | {"self", "cls"}
DUNDER = re.compile(r"__\w+__$")

def excluded(name, lang):
    if lang is None:
        return False
    return name in EXCL[lang] or (lang == "python" and bool(DUNDER.match(name)))

# ---------- load ----------
files = []
for line in open(f"{IN}/FILEMAP", encoding="utf-8"):
    p, _, u = line.rstrip("\n").partition("\t")
    m = re.fullmatch(r"S/(\d+)\.html", u)
    if m and any(p.startswith(s) for s in SCOPE):
        files.append((p, int(m.group(1))))
files.sort()
if not files:
    sys.exit("no files match SCOPE=%r" % SCOPE)
INSCOPE = {n for _, n in files}
LANG = {n: LANG_OF_EXT.get(p.rsplit(".", 1)[-1].lower()) if "." in os.path.basename(p) else None for p, n in files}

index_raw = open(f"{IN}/search-index.js", encoding="utf-8").read()
SYMS = json.loads(index_raw[index_raw.index("=") + 1:].rstrip(";"))

# ---------- link resolution ----------
needed = set()   # (file n, line k) anchors that something links to
cand = set()     # (kind, id) D/R/Y pages that tokens link to
BLOCKS = {}      # (kind, id) -> (name, [(n, k, path, code)])
HREF = re.compile(r"<a href='([^']*)'[^>]*>(.*?)</a>", re.S)
SLINK = re.compile(r"(?:\.\./)?S/(\d+)\.html(?:#L(\d+))?$")
DREF = re.compile(r"(?:\.\./)?([DRY])/(\d+)\.html$")
TAG = re.compile(r"<[^>]*>")
CHAPTER = lambda name: (H.unescape(name)[:1].upper() if H.unescape(name)[:1].isalpha() else "other")

def resolve(href, cur):
    if href.startswith("#L") and href[2:].isdigit():
        return cur, int(href[2:])
    m = SLINK.match(href)
    if m and int(m.group(1)) in INSCOPE:
        return int(m.group(1)), (int(m.group(2)) if m.group(2) else None)
    return None

LINES = {}   # n -> set of line numbers present on the page

def target(mode, n, k):
    if k is not None and k not in LINES.get(n, ()):
        k = None                      # htags can point one past EOF; fall back to the file
    frag = f"f{n}" if k is None else f"f{n}-L{k}"
    return ("#" + frag) if mode == "pdf" else f"f{n}.xhtml#{frag}"

def block_target(mode, key):
    frag = f"b{key[0]}{key[1]}"
    return "#" + frag if mode == "pdf" else f"sym_{CHAPTER(BLOCKS[key][0])}.xhtml#{frag}"

def rewrite(text, cur, mode, collect=False):
    lang = LANG.get(cur)
    def f(m):
        href, inner = m.group(1), m.group(2)
        r = resolve(href, cur)
        if r is not None:
            if collect and r[1] is not None:
                needed.add(r)
            return "<a href='%s'>%s</a>" % (target(mode, *r), inner)
        d = DREF.match(href)
        if d and not excluded(TAG.sub("", inner), lang):
            key = (d.group(1), int(d.group(2)))
            if collect:
                cand.add(key)
            elif key in BLOCKS:
                return "<a href='%s'>%s</a>" % (block_target(mode, key), inner)
        return inner
    return HREF.sub(f, text)

# ---------- parse pages ----------
LINE = re.compile(r"<a id='L(\d+)' name='L\d+'></a> *(\d+) ?(.*)$", re.S)
ENT = re.compile(r"<span class='curline'><a href='\.\./S/(\d+)\.html#L(\d+)'>(.*?)</a>\s+\d+ (\S+) ?(.*?)</span>")
pages = {}
for p, n in files:
    s = open(f"{IN}/S/{n}.html", encoding="utf-8").read()
    pre = re.search(r"<pre>\n?(.*?)</pre>", s, re.S)
    defs = re.search(r"DEFINITIONS</h2>.*?<ol>(.*?)</ol>", s, re.S)
    pages[n] = (pre.group(1).split("\n") if pre else [],
                re.findall(r"<li>(.*?)</li>", defs.group(1), re.S) if defs else [])
    LINES[n] = {int(m.group(1)) for m in map(LINE.match, pages[n][0]) if m}
    for d in pages[n][1]:
        rewrite(d, n, "pdf", True)
    for l in pages[n][0]:
        rewrite(l, n, "pdf", True)

for key in sorted(cand):
    try:
        s = open(f"{IN}/{key[0]}/{key[1]}.html", encoding="utf-8").read()
    except OSError:
        continue
    ents, name = [], None
    for m in ENT.finditer(s):
        n, k = int(m.group(1)), int(m.group(2))
        if n in INSCOPE:
            name = name or m.group(3)
            ents.append((n, k, m.group(4), m.group(5)))
    if ents:
        BLOCKS[key] = (name, ents)
        needed.update((n, k) for n, k, _, _ in ents)

defs_idx = []
for kind, name, path, url in SYMS:
    m = re.fullmatch(r"S/(\d+)\.html#L(\d+)", url)
    if kind == "d" and m and int(m.group(1)) in INSCOPE:
        n, k = int(m.group(1)), int(m.group(2))
        needed.add((n, k))
        defs_idx.append((name, path, n, k))
defs_idx.sort(key=lambda x: (x[0].lower(), x[1], x[3]))

def code_html(n, mode):
    out, bad = [], 0
    for l in pages[n][0]:
        m = LINE.match(l)
        if not m:
            if l.strip(): bad += 1
            continue
        k, num, code = m.group(1), m.group(2), m.group(3)
        anchor = f"<a id='f{n}-L{k}'></a>" if (n, int(k)) in needed else ""
        out.append(f"<div class='l'><span class='n'>{anchor}{num}</span><span class='c'>{rewrite(code, n, mode)}&#8203;</span></div>")
    return "\n".join(out), bad

def defs_html(n, mode):
    items = [f"<li>{rewrite(d, n, mode)}</li>" for d in pages[n][1]]
    return "<ul class='defs'>" + "".join(items) + "</ul>" if items else ""

# ---------- shared structure ----------
groups = OrderedDict()
for p, n in files:
    groups.setdefault(os.path.dirname(p) or ".", []).append((p, n))
nlines = sum(len(v[0]) for v in pages.values())
nents = sum(len(b[1]) for b in BLOCKS.values())
stamp = time.strftime("%Y-%m-%d")
meta = (f"{len(files)} files &#183; {nlines:,} lines &#183; {len(defs_idx):,} definitions"
        f"<br/>generated {stamp}")
LABEL = {"D": "defined", "R": "referenced", "Y": "used"}

def index_html(mode):
    letters = OrderedDict()
    for name, path, n, k in defs_idx:
        c = name[0].upper()
        letters.setdefault(c if c.isalpha() else "#", []).append((name, path, n, k))
    out = []
    for c in sorted(letters, key=lambda x: (x == "#", x)):
        out.append(f"<h3>{esc(c)}</h3><ul>")
        for name, path, n, k in letters[c]:
            out.append(f"<li><a class='ix' href='{target(mode, n, k)}'>{esc(name)} "
                       f"<span class='w'>{esc(os.path.basename(path))}:{k}</span></a></li>")
        out.append("</ul>")
    return "".join(out)

def block_html(key, mode):
    name, ents = BLOCKS[key]
    out = [f"<div class='blk' id='b{key[0]}{key[1]}'><h4><span class='kind'>{LABEL[key[0]]}</span> "
           f"{name}<span class='cnt'>{len(ents)}</span></h4>"]
    last = None
    for n, k, path, code in sorted(ents, key=lambda e: (e[2], e[1])):
        if path != last:
            out.append(f"<div class='grp'><a href='{target(mode, n, None)}'>{esc(path)}</a></div>")
            last = path
        out.append(f"<a class='e' href='{target(mode, n, k)}'><span class='k'>{k}</span>{code}</a>")
    out.append("</div>")
    return "".join(out)

def sorted_blocks():
    return sorted(BLOCKS, key=lambda k: (H.unescape(BLOCKS[k][0]).lower(), k[0], k[1]))

def symbols_by_letter():
    by = OrderedDict()
    for key in sorted_blocks():
        by.setdefault(CHAPTER(BLOCKS[key][0]), []).append(key)
    return by

problems = 0

# ---------- PDF/HTML ----------
def build_print():
    global problems
    toc, body = [], []
    for gi, (d, fl) in enumerate(groups.items()):
        toc.append(f"<h3><a href='#d{gi}'>{esc(d)}</a></h3><ul>")
        body.append(f"<section class='part'><h1 class='part' id='d{gi}'>{esc(d)}</h1>")
        for p, n in fl:
            toc.append(f"<li><a href='#f{n}'>{esc(os.path.basename(p))}</a></li>")
            c, bad = code_html(n, "pdf"); problems += bad
            body.append(f"<section class='file' id='f{n}'><h2 class='file'>{esc(p)}</h2>"
                        f"{defs_html(n, 'pdf')}<div class='code'>{c}</div></section>")
        toc.append("</ul>"); body.append("</section>")
    toc.append("<h3><a href='#idx'>Index of definitions</a></h3>")
    toc.append("<h3><a href='#sym'>Symbol reference</a></h3>")
    sym = "".join(f"<h3>{esc(c)}</h3>" + "".join(block_html(k, "pdf") for k in ks)
                  for c, ks in symbols_by_letter().items())
    doc = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"/><title>{esc(TITLE)}</title>
<meta name="generator" content="htags + WeasyPrint"/></head><body>
<section class="cover"><h1>{esc(TITLE)}</h1><p class="sub">{esc(SUBTITLE)}</p><p class="meta">{meta}</p></section>
<section class="toc"><h1>Contents</h1>{''.join(toc)}</section>
<section class="body">{''.join(body)}</section>
<section class="index" id="idx"><h1>Index of definitions</h1><div class="cols">{index_html('pdf')}</div></section>
<section class="symbols" id="sym"><h1>Symbol reference</h1>{sym}</section>
</body></html>"""
    css = open(f"{PUB}/print.css", encoding="utf-8").read()
    for k, v in zip(["__PAPER__", "__PAGEH__", "__MARGIN__", "__COVERX__", "__COVERY__", "__CODEPT__"],
                    [P[0], P[1], P[2], P[3], P[4], P[5]]):
        css = css.replace(k, v)
    open(f"{OUT}/{NAME}.html", "w", encoding="utf-8").write(doc.replace("</head>", f"<style>{css}</style></head>"))
    return doc, css

def render_pdf(doc, css):
    from weasyprint import HTML, CSS
    HTML(string=doc, base_url=OUT).write_pdf(f"{OUT}/{NAME}.pdf", stylesheets=[CSS(string=css)])

# ---------- EPUB ----------
XHTML = ('<?xml version="1.0" encoding="utf-8"?>\n<!DOCTYPE html>\n'
         '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang="en" xml:lang="en">'
         '<head><meta charset="utf-8"/><title>%s</title><link rel="stylesheet" type="text/css" href="style.css"/></head>'
         '<body>%s</body></html>')

def build_epub():
    global problems
    chapters = OrderedDict()
    chapters["title.xhtml"] = (TITLE, XHTML % (esc(TITLE), f"<div class='cover'><h1>{esc(TITLE)}</h1>"
                                               f"<p class='sub'>{esc(SUBTITLE)}</p><p class='meta'>{meta}</p></div>"))
    for p, n in files:
        c, bad = code_html(n, "epub"); problems += bad
        chapters[f"f{n}.xhtml"] = (p, XHTML % (esc(p), f"<h2 class='file' id='f{n}'>{esc(p)}</h2>{defs_html(n, 'epub')}<div class='code'>{c}</div>"))
    chapters["index.xhtml"] = ("Index of definitions", XHTML % ("Index", f"<div class='index'><h1>Index of definitions</h1>{index_html('epub')}</div>"))
    sym_letters = symbols_by_letter()
    for c, ks in sym_letters.items():
        chapters[f"sym_{c}.xhtml"] = (f"Symbols {c}", XHTML % (f"Symbols {c}",
            f"<div class='symbols'><h1>Symbol reference: {esc(c)}</h1>" + "".join(block_html(k, "epub") for k in ks) + "</div>"))

    nav = ["<nav epub:type='toc' id='toc'><h1>Contents</h1><ol>"]
    for d, fl in groups.items():
        nav.append(f"<li><span>{esc(d)}</span><ol>")
        nav += [f"<li><a href='f{n}.xhtml'>{esc(os.path.basename(p))}</a></li>" for p, n in fl]
        nav.append("</ol></li>")
    nav.append("<li><a href='index.xhtml'>Index of definitions</a></li>")
    nav.append("<li><span>Symbol reference</span><ol>")
    nav += [f"<li><a href='sym_{c}.xhtml'>{esc(c)}</a></li>" for c in sym_letters]
    nav.append("</ol></li></ol></nav>")
    navdoc = XHTML % ("Contents", "".join(nav))

    mf = ['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
          '<item id="css" href="style.css" media-type="text/css"/>']
    spine = []
    for i, fn in enumerate(chapters):
        mf.append(f'<item id="c{i}" href="{fn}" media-type="application/xhtml+xml"/>'); spine.append(f'<itemref idref="c{i}"/>')
    uid = uuid.uuid5(uuid.NAMESPACE_URL, "htags:" + TITLE)
    opf = f"""<?xml version="1.0" encoding="utf-8"?>
<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="uid">
<metadata xmlns:dc="http://purl.org/dc/elements/1.1/"><dc:identifier id="uid">urn:uuid:{uid}</dc:identifier>
<dc:title>{esc(TITLE)}</dc:title><dc:language>en</dc:language>
<meta property="dcterms:modified">{time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())}</meta></metadata>
<manifest>{''.join(mf)}</manifest><spine>{''.join(spine)}</spine></package>"""
    container = ('<?xml version="1.0"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">'
                 '<rootfiles><rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/></rootfiles></container>')
    allx = {"nav.xhtml": navdoc, **{k: v[1] for k, v in chapters.items()}}
    ids = {}
    for fn, x in allx.items():                      # well-formedness + collect ids
        try:
            root = ET.fromstring(x.split("<!DOCTYPE html>\n", 1)[1])
        except ET.ParseError as e:
            print(f"EPUB: {fn} is not well-formed XML: {e}", file=sys.stderr); problems += 1; continue
        ids[fn] = {e.get("id") for e in root.iter() if e.get("id")}
    for fn, x in allx.items():                      # link targets exist
        for h in re.findall(r"href='([^']*)'", x):
            f, _, fr = h.partition("#"); f = f or fn
            if f not in ids or (fr and fr not in ids[f]):
                print(f"EPUB: dangling link {h} in {fn}", file=sys.stderr); problems += 1
    with zipfile.ZipFile(f"{OUT}/{NAME}.epub", "w") as z:
        z.writestr(zipfile.ZipInfo("mimetype"), "application/epub+zip", compress_type=zipfile.ZIP_STORED)
        z.writestr("META-INF/container.xml", container, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/content.opf", opf, compress_type=zipfile.ZIP_DEFLATED)
        z.writestr("OEBPS/style.css", open(f"{PUB}/epub.css", encoding="utf-8").read(), compress_type=zipfile.ZIP_DEFLATED)
        for fn, x in allx.items():
            z.writestr("OEBPS/" + fn, x, compress_type=zipfile.ZIP_DEFLATED)

if __name__ == "__main__":
    print(f"scope={SCOPE} paper={P[0]} files={len(files)} lines={nlines} anchors={len(needed)} "
          f"index={len(defs_idx)} symbol-blocks={len(BLOCKS)} entries={nents}")
    doc, css = build_print()
    build_epub()
    print("rendering PDF ...", flush=True)
    t = time.time(); render_pdf(doc, css); print(f"PDF done in {time.time()-t:.0f}s")
    if problems: print(f"WARNING: {problems} problems (see above)", file=sys.stderr)

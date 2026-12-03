#!/usr/bin/env python3
"""Cross-referenced Python source listing generator.

Emits an HTML fragment (one section per file, anchored line numbers) and a symbol table.
Unlike gtags, links respect Python scoping: a bare name that is a local variable or a
parameter of the enclosing function is NOT linked to a same-named method elsewhere.
"""
import argparse, ast, builtins, html, io, json, keyword, os, re, symtable, tokenize

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("--out", required=True); ap.add_argument("--symbols", required=True)
ap.add_argument("--root", default=".")
a = ap.parse_args()
base = os.path.join(a.root, a.src)

def slug(p): return re.sub(r"[^A-Za-z0-9]+", "-", p).strip("-")

files = sorted(os.path.join(d, f) for d, _, fs in os.walk(base) for f in fs if f.endswith(".py"))
sources = {f: open(f, encoding="utf-8").read() for f in files}
rel = lambda f: os.path.relpath(f, base)

# ---- pass 1: definitions ----
defs = {}   # name -> [(slug, line, kind)]
for f, s in sources.items():
    for n in ast.walk(ast.parse(s)):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            kind = "class" if isinstance(n, ast.ClassDef) else "function"
            defs.setdefault(n.name, []).append((slug(rel(f)), n.lineno, kind))

def local_scopes(src, fname):
    """[(start, end, names)] for each function: its local/param/free names."""
    tree = ast.parse(src)
    ranges = {(n.name, n.lineno): n.end_lineno for n in ast.walk(tree)
              if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef))}
    out = []
    def walk(t):
        for c in t.get_children():
            if c.get_type() == "function":
                end = ranges.get((c.get_name(), c.get_lineno()), c.get_lineno())
                names = {s.get_name() for s in c.get_symbols() if s.is_local() or s.is_parameter() or s.is_free()}
                out.append((c.get_lineno(), end, names))
            walk(c)
    walk(symtable.symtable(src, fname, "exec"))
    return out

ids_of = lambda s, ln: f"{s}-L{ln}"
skipped = []
body = ['<h1 class="unnumbered" data-toc="Source Listing">Source Listing</h1>',
        "<p>Generated from <code>%s</code>. Identifiers link to their definition when the name is "
        "unambiguous and not shadowed by a local variable or parameter.</p>" % html.escape(a.src)]
symbols = []
for f, src in sources.items():
    sl = slug(rel(f))
    scopes = local_scopes(src, f)
    lines = src.split("\n")
    segs = {i + 1: [] for i in range(len(lines))}      # line -> [(c0, c1, cls, href)]
    toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    prev_sig = None
    for t in toks:
        tt, ts, (l0, c0), (l1, c1) = t.type, t.string, t.start, t.end
        cls = href = None
        if tt == tokenize.NAME:
            if keyword.iskeyword(ts):
                cls = "kw"
            elif ts in defs and ts not in dir(builtins):
                is_attr = prev_sig is not None and prev_sig.string == "."
                is_def_name = prev_sig is not None and prev_sig.string in ("def", "class")
                inner = [s for s in scopes if s[0] <= l0 <= s[1]]
                shadowed = (not is_attr) and inner and ts in max(inner, key=lambda s: s[0])[2]
                if is_def_name:
                    pass
                elif shadowed:
                    skipped.append((rel(f), l0, ts))
                elif len(defs[ts]) == 1:
                    href = "sym:" + ts
        elif tt == tokenize.STRING:
            cls = "st"
        elif tt == tokenize.COMMENT:
            cls = "cm"
        elif tt == tokenize.NUMBER:
            cls = "nu"
        if cls or href:
            if l0 == l1:
                segs[l0].append((c0, c1, cls, href))
            else:
                for ln in range(l0, l1 + 1):
                    s0 = c0 if ln == l0 else 0
                    e0 = c1 if ln == l1 else len(lines[ln - 1])
                    segs[ln].append((s0, e0, cls, None))
        if tt not in (tokenize.NL, tokenize.NEWLINE, tokenize.INDENT, tokenize.DEDENT, tokenize.COMMENT):
            prev_sig = t
    rows = []
    for ln, text in enumerate(lines, 1):
        if ln == len(lines) and text == "":
            break
        out, pos = [], 0
        for c0, c1, cls, href in sorted(segs[ln]):
            if c0 < pos:
                continue
            out.append(html.escape(text[pos:c0]))
            piece = html.escape(text[c0:c1])
            if cls:
                piece = f'<span class="{cls}">{piece}</span>'
            if href:
                piece = f'<a href="{href}">{piece}</a>'
            out.append(piece); pos = c1
        out.append(html.escape(text[pos:]))
        rows.append(f'<div class="l"><span class="n" id="{ids_of(sl, ln)}">{ln}</span><span class="c">{"".join(out)}&#8203;</span></div>')
    body.append(f'<h2 class="unnumbered" id="file-{sl}" data-toc="{html.escape(rel(f))}">{html.escape(rel(f))}</h2>')
    body.append('<div class="code">' + "".join(rows) + "</div>")

for name, ds in defs.items():
    for s, ln, kind in ds:
        symbols.append({"name": name, "id": ids_of(s, ln), "kind": kind})

open(a.out, "w", encoding="utf-8").write("\n".join(body))
json.dump(symbols, open(a.symbols, "w"))
print(f"listing: {len(files)} files, {len(symbols)} definitions, {len(skipped)} shadowed names left unlinked")
for r, ln, n in skipped:
    print(f"  not linked: {n} at {r}:{ln} (local/parameter)")

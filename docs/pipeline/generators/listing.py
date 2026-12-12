#!/usr/bin/env python3
"""Cross-referenced Python source listing generator.

Emits an HTML fragment (one section per file, anchored line numbers) and a symbol table.
Local uses link to the parameter or first binding in their Python scope.
"""
import argparse, ast, builtins, html, io, json, keyword, os, re, tokenize, unicodedata
from bisect import bisect_left

ap = argparse.ArgumentParser()
ap.add_argument("src"); ap.add_argument("--out", required=True); ap.add_argument("--symbols", required=True)
ap.add_argument("--root", default=".")
ap.add_argument("--notice", help="Plain-text source attribution, relative to the source directory")
a = ap.parse_args()
base = os.path.join(a.root, a.src)

def slug(p): return re.sub(r"[^A-Za-z0-9]+", "-", p).strip("-")

files = sorted(os.path.join(d, f) for d, _, fs in os.walk(base) for f in fs if f.endswith(".py"))
sources = {f: open(f, encoding="utf-8").read() for f in files}
trees = {f: ast.parse(src, filename=f) for f, src in sources.items()}
rel = lambda f: os.path.relpath(f, base)

# ---- pass 1: definitions ----
defs = {}   # name -> [(slug, line, kind)]
for f, tree in trees.items():
    for n in ast.walk(tree):
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
            kind = "class" if isinstance(n, ast.ClassDef) else "function"
            defs.setdefault(n.name, []).append((slug(rel(f)), n.lineno, kind))

class Scope:
    def __init__(self, kind, parent=None):
        self.kind = kind
        self.parent = parent
        self.bindings = {}
        self.globals = set()
        self.nonlocals = set()

    def resolve(self, name):
        scope = self
        while scope and scope.kind != "module":
            if name in scope.globals:
                break
            if name not in scope.nonlocals and name in scope.bindings:
                return scope, scope.bindings[name]
            scope = scope.parent
            # Class namespaces are not enclosing variable scopes.
            while scope and scope.kind == "class":
                scope = scope.parent
        return None, None


class LocalReferences(ast.NodeVisitor):
    """Collect positions first so a binding anywhere in a scope shadows outer names."""

    def __init__(self, lines, tokens):
        self.scope = Scope("module")
        self.occurrences = {}
        self.lines = [line.encode("utf-8") for line in lines]
        self.tokens = tokens
        self.token_starts = [token.start for token in tokens]

    def position(self, line, byte_column):
        # AST columns are byte offsets. tokenize columns count characters.
        return line, len(self.lines[line - 1][:byte_column].decode("utf-8"))

    def named_token(self, node, name, after=None, last=False):
        """Locate bindings the AST stores as strings, such as an exception alias."""
        start = self.position(node.lineno, node.col_offset)
        if after:
            start = self.position(after.end_lineno, after.end_col_offset)
        end = self.position(node.end_lineno, node.end_col_offset)
        first = bisect_left(self.token_starts, start)
        stop = bisect_left(self.token_starts, end)
        candidates = range(stop - 1, first - 1, -1) if last else range(first, stop)
        for index in candidates:
            token = self.tokens[index]
            if token.type == tokenize.NAME and unicodedata.normalize("NFKC", token.string) == name:
                return token.start
        return start

    def bind(self, name, position, scope=None):
        scope = scope or self.scope
        binding = scope.bindings.get(name)
        if binding is None or position < binding:
            scope.bindings[name] = position
        self.occurrences[position] = (name, scope)

    def visit_Name(self, node):
        position = self.position(node.lineno, node.col_offset)
        if isinstance(node.ctx, ast.Store):
            self.bind(node.id, position)
        else:
            if isinstance(node.ctx, ast.Del):
                self.scope.bindings.setdefault(node.id, None)
            self.occurrences[position] = (node.id, self.scope)

    def visit_Global(self, node):
        self.scope.globals.update(node.names)

    def visit_Nonlocal(self, node):
        self.scope.nonlocals.update(node.names)

    def visit_function(self, node):
        args = node.args
        parameters = [*args.posonlyargs, *args.args, *args.kwonlyargs]
        parameters.extend(arg for arg in (args.vararg, args.kwarg) if arg is not None)
        for default in [*args.defaults, *args.kw_defaults]:
            if default is not None:
                self.visit(default)
        for arg in parameters:
            if arg.annotation is not None:
                self.visit(arg.annotation)

        outer = self.scope
        self.scope = Scope("function", outer)
        for arg in parameters:
            self.bind(arg.arg, self.position(arg.lineno, arg.col_offset))
        if isinstance(node, ast.Lambda):
            self.visit(node.body)
        else:
            for statement in node.body:
                self.visit(statement)
        self.scope = outer

    def visit_FunctionDef(self, node):
        self.bind(node.name, self.named_token(node, node.name))
        for decorator in node.decorator_list:
            self.visit(decorator)
        if node.returns is not None:
            self.visit(node.returns)
        self.visit_function(node)

    visit_AsyncFunctionDef = visit_FunctionDef
    visit_Lambda = visit_function

    def visit_ClassDef(self, node):
        self.bind(node.name, self.named_token(node, node.name))
        for expr in [*node.decorator_list, *node.bases, *node.keywords]:
            self.visit(expr)
        outer = self.scope
        self.scope = Scope("class", outer)
        for statement in node.body:
            self.visit(statement)
        self.scope = outer

    def visit_comprehension_scope(self, node):
        first, *remaining = node.generators
        self.visit(first.iter)
        outer = self.scope
        self.scope = Scope("comprehension", outer)
        self.visit(first.target)
        for condition in first.ifs:
            self.visit(condition)
        for generator in remaining:
            self.visit(generator)
        if isinstance(node, ast.DictComp):
            self.visit(node.key)
            self.visit(node.value)
        else:
            self.visit(node.elt)
        self.scope = outer

    visit_ListComp = visit_SetComp = visit_DictComp = visit_GeneratorExp = visit_comprehension_scope

    def visit_NamedExpr(self, node):
        scope = self.scope
        while scope.kind == "comprehension":
            scope = scope.parent
        target = node.target
        self.bind(target.id, self.position(target.lineno, target.col_offset), scope)
        self.visit(node.value)

    def visit_alias(self, node):
        name = node.asname or node.name.split(".")[0]
        if name != "*":
            self.bind(name, self.named_token(node, name, last=node.asname is not None))

    def visit_ExceptHandler(self, node):
        if node.name is not None:
            self.bind(node.name, self.named_token(node, node.name, after=node.type))
        self.generic_visit(node)

    def visit_MatchAs(self, node):
        if node.name is not None:
            self.bind(node.name, self.named_token(node, node.name, last=True))
        self.generic_visit(node)

    visit_MatchStar = visit_MatchAs

    def visit_MatchMapping(self, node):
        if node.rest is not None:
            self.bind(node.rest, self.named_token(node, node.rest, last=True))
        self.generic_visit(node)

    def destinations(self):
        """Map locally resolved token positions to a line, or None at the binding."""
        for position, (name, scope) in self.occurrences.items():
            owner, binding = scope.resolve(name)
            if owner is not None:
                line = binding[0] if binding and owner.kind != "class" and binding != position else None
                yield position, line

ids_of = lambda s, ln: f"{s}-L{ln}"
body = ['<h1 class="unnumbered" data-toc="Source Listing">Source Listing</h1>',
        "<p>Generated from <code>%s</code>. Local names link to their parameter declaration or first "
        "binding. Other symbol links point to uniquely named definitions.</p>" % html.escape(a.src)]
symbols = []
local_links = 0
for f, src in sources.items():
    sl = slug(rel(f))
    lines = src.split("\n")
    segs = {i + 1: [] for i in range(len(lines))}      # line -> [(c0, c1, cls, href)]
    toks = list(tokenize.generate_tokens(io.StringIO(src).readline))
    references = LocalReferences(lines, toks)
    references.visit(trees[f])
    destinations = dict(references.destinations())
    prev_sig = None
    for t in toks:
        tt, ts, (l0, c0), (l1, c1) = t.type, t.string, t.start, t.end
        cls = href = None
        if tt == tokenize.NAME:
            if keyword.iskeyword(ts):
                cls = "kw"
            elif t.start in destinations:
                destination = destinations[t.start]
                if destination is not None:
                    href = "#" + ids_of(sl, destination)
                    local_links += 1
            elif ts in defs and ts not in dir(builtins):
                is_def_name = prev_sig is not None and prev_sig.string in ("def", "class")
                is_attr = prev_sig is not None and prev_sig.string == "."
                if not is_def_name and len(defs[ts]) == 1 and (is_attr or t.start in references.occurrences):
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
    body.append(f'<section class="source-file" data-source-file="{html.escape(rel(f), quote=True)}">')
    body.append(f'<h2 class="unnumbered" id="file-{sl}" data-toc="{html.escape(rel(f))}">{html.escape(rel(f))}</h2>')
    body.append('<div class="code">' + "".join(rows) + "</div>")
    body.append("</section>")

for name, ds in defs.items():
    for s, ln, kind in ds:
        symbols.append({"name": name, "id": ids_of(s, ln), "kind": kind})

if a.notice:
    with open(os.path.join(base, a.notice), encoding="utf-8") as notice:
        body.append('<h2 class="unnumbered" id="source-notice">Source notice</h2>')
        body.append(f"<pre>{html.escape(notice.read())}</pre>")

open(a.out, "w", encoding="utf-8").write("\n".join(body))
json.dump(symbols, open(a.symbols, "w"))
print(f"listing: {len(files)} files, {len(symbols)} definitions, {local_links} local links")

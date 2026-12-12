"""Python lexical binding and reference analysis."""
import ast, tokenize, unicodedata
from bisect import bisect_left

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


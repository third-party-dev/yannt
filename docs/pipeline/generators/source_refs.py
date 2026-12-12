"""Resolvers emit character ranges and explicit file/line destinations."""

import ast
import builtins
import io
import json
import keyword
import os
import shutil
import subprocess
import tempfile
import tokenize
from collections import defaultdict
from pathlib import Path
from urllib.parse import unquote

from pygments.token import Name

from python_refs import LocalReferences


def python_references(sources):
    trees = {}
    definitions = []
    by_name = defaultdict(list)
    for path, source in sources.items():
        if not path.endswith(".py"):
            continue
        try:
            tree = ast.parse(source, filename=path)
        except (SyntaxError, ValueError) as exc:
            print(f"listing: Python analysis unavailable for {path}: {exc}")
            continue
        trees[path] = tree
        for node in ast.walk(tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                record = dict(name=node.name, path=path, line=node.lineno,
                              kind="class" if isinstance(node, ast.ClassDef) else "function")
                definitions.append(record)
                by_name[node.name].append(record)

    references = defaultdict(list)
    for path, tree in trees.items():
        source = sources[path]
        tokens = list(tokenize.generate_tokens(io.StringIO(source).readline))
        analysis = LocalReferences(source.split("\n"), tokens)
        analysis.visit(tree)
        local = dict(analysis.destinations())
        previous = None
        for token in tokens:
            if token.type == tokenize.NAME and not keyword.iskeyword(token.string):
                destination = None
                if token.start in local:
                    if local[token.start] is not None:
                        destination = (path, local[token.start])
                elif token.string not in dir(builtins) and len(by_name[token.string]) == 1:
                    is_definition = previous and previous.string in ("def", "class")
                    is_attribute = previous and previous.string == "."
                    if not is_definition and (is_attribute or token.start in analysis.occurrences):
                        record = by_name[token.string][0]
                        destination = (record["path"], record["line"])
                if destination:
                    references[path].append(dict(line=token.start[0], start=token.start[1],
                                                 end=token.end[1], target=destination[0],
                                                 target_line=destination[1]))
            if token.type not in (tokenize.NL, tokenize.NEWLINE, tokenize.INDENT,
                                  tokenize.DEDENT, tokenize.COMMENT):
                previous = token
    return definitions, references


def global_references(sources, lexer_for, label=None, skip_python=False):
    if not shutil.which("gtags") or not shutil.which("global"):
        raise ValueError("GNU Global resolver requires the gtags and global executables")
    with tempfile.TemporaryDirectory(prefix="listing-gtags-") as temporary:
        root = Path(temporary) / "tree"
        database = Path(temporary) / "db"
        root.mkdir()
        database.mkdir()
        for path, text in sources.items():
            dest = root / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text, encoding="utf-8")
        env = {**os.environ, "GTAGSROOT": str(root), "GTAGSDBPATH": str(database), "GTAGSLIBPATH": ""}
        options = ["--gtagslabel", label] if label else []
        command = ["gtags", "--accept-dotfiles", *options, "-f", "-", str(database)]
        # GNU Global's file lists are newline-delimited.
        paths = [path for path in sources if "\n" not in path and "\r" not in path]
        result = subprocess.run(command, cwd=root, env=env, input="".join("./" + p + "\n" for p in paths),
                                text=True, capture_output=True)
        if result.returncode:
            raise ValueError("gtags failed: " + result.stderr.strip())

        def query(flag):
            result = subprocess.run(["global", *options, "--result=ctags", "--encode-path= %\t\n",
                                     flag, "-e", "."], cwd=root, env=env, text=True, capture_output=True)
            if result.returncode and (result.returncode != 1 or result.stderr.strip()):
                raise ValueError("global query failed: " + result.stderr.strip())
            rows = []
            for line in result.stdout.splitlines():
                fields = line.split("\t")
                if len(fields) >= 3:
                    name, path, number = fields[:3]
                    path = unquote(path).removeprefix("./")
                    if path in sources:
                        rows.append((name, path, int(number)))
            return rows

        definitions = [dict(name=name, path=path, line=line, kind="symbol")
                       for name, path, line in query("-d") if not (skip_python and path.endswith(".py"))]
        by_name = defaultdict(list)
        for record in definitions:
            by_name[record["name"]].append(record)
        occurrences = set(query("-r"))
        references = defaultdict(list)
        for path, text in sources.items():
            if skip_python and path.endswith(".py"):
                continue
            line, column = 1, 0
            offset = 0
            for start, token_type, value in lexer_for(path, text).get_tokens_unprocessed(text):
                skipped = text[offset:start]
                if "\n" in skipped:
                    line += skipped.count("\n")
                    column = len(skipped.rsplit("\n", 1)[1])
                else:
                    column += len(skipped)
                if token_type in Name and (value, path, line) in occurrences and len(by_name[value]) == 1:
                    dest = by_name[value][0]
                    references[path].append(dict(line=line, start=column, end=column + len(value),
                                                 target=dest["path"], target_line=dest["line"]))
                if "\n" in value:
                    line += value.count("\n")
                    column = len(value.rsplit("\n", 1)[1])
                else:
                    column += len(value)
                offset = start + len(value)
        return definitions, references


def validate_references(sources, references):
    lines = {path: source.split("\n") for path, source in sources.items()}
    for path, spans in references.items():
        if path not in lines:
            raise ValueError(f"reference file is outside the published text files: {path}")
        previous = {}
        for span in sorted(spans, key=lambda s: (s["line"], s["start"])):
            line, start, end = span["line"], span["start"], span["end"]
            target, target_line = span["target"], span["target_line"]
            if not (1 <= line <= len(lines[path]) and 0 <= start < end <= len(lines[path][line - 1])):
                raise ValueError(f"invalid reference range in {path}: {span}")
            if target not in lines or not 1 <= target_line <= len(lines[target]):
                raise ValueError(f"invalid reference destination in {path}: {span}")
            if start < previous.get(line, 0):
                raise ValueError(f"overlapping references in {path}:{line}")
            previous[line] = end


def external_references(path):
    references = json.loads(Path(path).read_text(encoding="utf-8"))
    if not isinstance(references, dict) or any(
        not isinstance(name, str) or not isinstance(spans, list)
        for name, spans in references.items()
    ):
        raise ValueError("external references must map source paths to lists of reference records")
    return references

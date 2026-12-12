#!/usr/bin/env python3
"""Publish a filtered source tree with optional references and syntax highlighting."""

import argparse
import hashlib
import html
import json
import shutil
from collections import defaultdict
from pathlib import Path

import yaml

from source_highlight import Highlight, render_line
from source_refs import external_references, global_references, python_references, validate_references
from source_tree import discover, file_ids, read_file


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('src')
    parser.add_argument('--out', required=True)
    parser.add_argument('--symbols', required=True)
    parser.add_argument('--root', default='.')
    parser.add_argument('--notice')
    parser.add_argument('--ignore-file', action='append', default=[], help='Rules file relative to the source root')
    parser.add_argument('--ignore', action='append', default=[], help='Ordered Git ignore pattern')
    parser.add_argument('--gitignore', action='store_true', help='Read nested .gitignore files')
    parser.add_argument('--encoding', default='utf-8')
    parser.add_argument('--resolver', action='append', choices=('python', 'global', 'none'))
    parser.add_argument('--gtags-label', help='GNU Global parser configuration label')
    parser.add_argument('--references', action='append', default=[], help='External reference JSON relative to --root')
    parser.add_argument('--config', help='Highlighting YAML relative to --root')
    args = parser.parse_args()
    root = Path(args.root).resolve()
    base = (root / args.src).resolve()
    if not base.is_dir():
        parser.error(f'source directory does not exist: {base}')
    try:
        files = discover(base, [base / path for path in args.ignore_file], args.ignore, args.gitignore)
        names = [path.relative_to(base).as_posix() for path in files]
        ids = file_ids(names)
        entries = {name: read_file(path, args.encoding) for name, path in zip(names, files)}
        sources = {name: text.replace('\r\n', '\n').replace('\r', '\n')
                   for name, (kind, text) in entries.items() if kind == 'text'}
        config = yaml.safe_load((root / args.config).read_text(encoding='utf-8')) if args.config else {}
        scope = 'source-' + hashlib.sha256(str(base).encode()).hexdigest()[:12]
        highlight = Highlight(scope, config or {})
        css = highlight.css()
        definitions = []
        references = defaultdict(list)
        resolvers = args.resolver or ['python']
        if 'none' in resolvers and len(resolvers) != 1:
            parser.error('--resolver none must be used alone')
        for resolver in dict.fromkeys(resolvers):
            if resolver == 'none':
                continue
            defs, refs = (python_references(sources) if resolver == 'python' else
                          global_references(sources, highlight.lexer, args.gtags_label,
                                            skip_python="python" in resolvers))
            definitions.extend(defs)
            for path, spans in refs.items():
                references[path].extend(spans)
        for path in args.references:
            for name, spans in external_references(root / path).items():
                references[name].extend(spans)
        validate_references(sources, references)
    except (ValueError, OSError, KeyError, TypeError, LookupError) as exc:
        parser.error(str(exc))

    def anchor(path, line):
        return f'{ids[path]}-L{line}'

    def destination(ref):
        return '#' + anchor(ref['target'], ref['target_line'])

    body = ['<h1 class="unnumbered" id="source-listing" data-source-listing>Source Listing</h1>',
            '<p data-source-intro>Generated from <code>' + html.escape(args.src) + '</code>.</p>',
            '<style data-source-style="true">' + css + '</style>']
    for name, path in zip(names, files):
        slug = ids[name]
        kind, value = entries[name]
        body.append(f'<section class="source-file" data-source-file="{html.escape(name, quote=True)}" '
                    f'data-source-root="{html.escape(args.src, quote=True)}">')
        body.append(f'<h2 class="unnumbered" id="file-{slug}" data-toc="{html.escape(name, quote=True)}">{html.escape(name)}</h2>')
        if kind == 'symlink':
            body.append('<p>Symbolic link to <code>' + html.escape(value) + '</code>.</p>')
        elif kind == 'binary':
            asset = Path(args.out).resolve().parent / f'{scope}-{slug}.bin'
            shutil.copyfile(path, asset)
            body.append(f'<p>Binary file, {path.stat().st_size} bytes. '
                        f'<a data-source-download="true" download="{html.escape(path.name, quote=True)}" '
                        f'href="{html.escape(str(asset), quote=True)}">Download file</a></p>')
        else:
            source = sources[name]
            styles = highlight.lines(name, source)
            by_line = defaultdict(list)
            for ref in sorted(references.get(name, []), key=lambda span: (span['line'], span['start'])):
                by_line[ref['line']].append(ref)
            body.append(f'<div class="code {scope}">')
            lines = source.split('\n')
            for number, text in enumerate(lines, 1):
                if number == len(lines) and text == '' and number > 1:
                    break
                content = render_line(text, styles[number], by_line[number], destination)
                body.append(f'<div class="l"><span class="n" data-source-line="{number}" id="{anchor(name, number)}">{number}</span>'
                            f'<span class="c">{content}&#8203;</span></div>')
            body.append('</div>')
        body.append('</section>')
    if args.notice:
        notice = (base / args.notice).read_text(encoding='utf-8')
        body.extend(['<h2 class="unnumbered" id="source-notice">Source notice</h2>',
                     '<pre>' + html.escape(notice) + '</pre>'])
    symbols = [dict(name=record['name'], id=anchor(record['path'], record['line']), kind=record['kind'])
               for record in definitions]
    Path(args.out).write_text('\n'.join(body), encoding='utf-8')
    Path(args.symbols).write_text(json.dumps(symbols), encoding='utf-8')
    print(f'listing: {len(files)} files, {len(symbols)} definitions, '
          f'{sum(map(len, references.values()))} reference links')


if __name__ == '__main__':
    main()

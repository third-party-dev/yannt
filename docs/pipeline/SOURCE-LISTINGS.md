# Publish a source tree

The listing generator publishes every regular file and symbolic link under its
source root. Web and Astro give each file its own page and nest its directory
tree under the listing's collapsible sidebar entry. Open **Overview** in that
entry to read the listing's introduction. PDF and EPUB include the same files
in the combined listing.

Configure the generated part in the manifest. Generator paths such as `src`,
`--config` and `--references` are relative to the manifest directory. Paths in ignore
patterns and reference records are relative to the source root.

```yaml
- id: listing
  type: generated
  title: Project source
  intro: content/project-source.md
  generator: generators/listing.py
  args:
    - ../../my-project
    - --gitignore
    - --ignore-file
    - .publishignore
    - --ignore
    - .git/
    - --ignore
    - build/
    - --config
    - themes/source.yml
    - --resolver
    - python
    - --resolver
    - global
  numbered: false
```

`title` changes the listing page heading and sidebar label. Optional `intro`
points to a Markdown or HTML fragment relative to the manifest and replaces the
default “Generated from” paragraph. Links and images in the introduction resolve
relative to that file. The file index and source notice are still generated.
Set these fields separately on each listing. Omitting them uses the defaults.

The standard wrapper mounts the repository. The source directory must be
available inside that mount. For trees outside the repository, use the Python
build driver with the dependencies from `Dockerfile`.

## File selection

`--ignore-file` can be repeated. Its patterns are interpreted relative to the
source root, regardless of the rules file's location. Files are read in argument
order, followed by repeated `--ignore` patterns. The last matching rule wins.
Patterns support Git ignore syntax, including comments, `/`-anchored paths,
`**`, directory patterns and `!` negation.

`--gitignore` additionally reads `.gitignore` files as directories are visited.
Nested rules are relative to the directory containing them. Explicit ignore
files and command-line patterns override these rules. Excluded directories are
pruned, as Git does. To include a file beneath an excluded directory, first
re-include its parent directory. All files, including dotfiles and Git metadata,
are eligible unless excluded by these rules.

UTF-8 text is displayed with line anchors. Use `--encoding` for another encoding.
Line endings are normalized for display. Files that cannot be decoded with that
encoding, or contain binary control characters, get a page with their size and a
download of the original bytes. Symbolic links get a page showing their target.
The generator does not traverse symbolic links to directories. Empty text files
have one empty, anchored line.

## Cross-references

Reference resolution and highlighting run independently. Files without a resolver
still have highlighted listings. Invalid Python source is published with a
reported analysis diagnostic.

`--resolver python` uses the existing Python AST and scope analysis. Local uses
and reassignments link to a parameter declaration or first binding in their
scope. Unambiguous Python definition names provide links to functions, classes,
and methods. This is the default resolver when no `--resolver` is specified.

Add `--resolver global` to run GNU Global once over a temporary copy of the
included text files. Definitions and reference locations for other languages
are converted into the same link representation. The pipeline container includes
GNU Global's built-in parsers. Additional parser plugins can be selected using
`--gtags-label` when installed and configured in the build environment. A
reference links when its name has one indexed definition. GNU Global reference
records identify lines, and the generator uses Pygments name tokens on those
lines to locate linked text. Parser coverage and accuracy vary by language.
Python files continue to use the Python resolver when both are selected.

Explicitly requesting an unavailable or failing resolver stops the build.
`--resolver none` disables built-in resolution.

Other tools can provide JSON using repeated `--references FILE` arguments:

```json
{
  "src/main.js": [
    {
      "line": 12,
      "start": 4,
      "end": 9,
      "target": "src/helper.js",
      "target_line": 3
    }
  ]
}
```

Lines are one-based. Start/end columns are zero-based character positions, with
an exclusive end. Each span stays on one line. Both files must be published text
files. Destinations and ranges are checked, and overlapping reference ranges
fail validation. Use `--resolver none` when supplying a complete external index,
or provide additional non-overlapping references alongside native resolution.

## Highlighting and palettes

Pygments chooses a lexer from the filename and content. Extensionless files can
be recognized from their content, including shell shebangs. Unknown text falls
back to plain text. HTML characters in source are escaped before publication.

Pass `--config themes/source.yml` to configure styles, token colors, and lexer
overrides. The same configuration applies to web and the exported Astro folder.
PDF and EPUB use the light palette unless their HTML host selects dark mode.

```yaml
light:
  style: default
  colors:
    background: '#ffffff'
    foreground: '#24292f'
    Keyword: '#cf222e'
    Name.Function: '#8250df'
    Literal.String: '#0a3069'
    Comment: '#6e7781'
dark:
  style: monokai
  colors:
    background: '#0d1117'
    foreground: '#c9d1d9'
    Keyword: '#ff7b72'
    Name.Function: '#d2a8ff'
    Literal.String: '#a5d6ff'
    Comment: '#8b949e'
lexers:
  '*.custom': javascript
  'scripts/run': bash
```

Colors are hexadecimal CSS colors. Token overrides use Pygments token names,
and apply to that token and its descendants. The available token categories
include `Keyword`, `Name`, `Name.Function`, `Name.Class`, `Name.Builtin`,
`Literal.String`, `Literal.Number`, `Comment`, `Operator`, and `Punctuation`.
The generated styles respond to `html[data-theme="dark"]`, matching both the
web template and Starlight. All required styles and binary assets travel with
the self-contained Astro export.

Run the regression checks in the build environment with:

```sh
python3 -m unittest discover -s tests -v
```

# htags documentation pipeline

Two stages, both run inside Docker:

1. `run.sh` builds a browsable htags site (search box, light/dark theme, mobile friendly).
2. `publish.sh` paginates that site into a PDF and an EPUB with clickable links.

## Quick start

```sh
./build.sh      # build the htags image (once, and after Dockerfile changes)
./run.sh        # generate out/html/HTML/ (the browsable site)
./publish.sh    # generate out/pub/ (PDF, EPUB, print-ready HTML)
```

`publish.sh` needs the output of `run.sh`. It exits with a message if `out/html/HTML/FILEMAP` is missing. It builds its own image (`htags-publish`) from `Dockerfile.publish` on each run, which is fast once cached.

## Outputs

Written to `out/pub/`, named after `TITLE` (non-alphanumeric characters become `_`):

| File | Purpose |
|------|---------|
| `<title>.pdf` | Paginated book with cover, contents, running headers, bookmarks and an index |
| `<title>.epub` | One chapter per source file, nested contents, reflowable |
| `<title>.html` | The print-ready HTML that WeasyPrint rendered (useful for debugging CSS) |

## Options

Set these as environment variables:

| Variable | Default | Meaning |
|----------|---------|---------|
| `SCOPE` | `src/` | Comma-separated path prefixes (relative to the source root) to include |
| `TITLE` | `thirdparty_pparse` | Cover title, EPUB title and output file name |
| `SUBTITLE` | `Annotated source reference` | Cover subtitle |
| `PAPER` | `A4` | PDF page size preset: `A4`, `Letter`, `A5`, `B5` or `6x9in`. Smaller presets use tighter margins and a smaller code font. Other values are passed to CSS `@page size` as is |

Examples:

```sh
SCOPE=src/,tests/unit/ ./publish.sh
TITLE="pparse" SUBTITLE="Source reference v0.0.2" PAPER=Letter ./publish.sh
```

The source root and site title for the htags stage are set separately: `./run.sh [source-dir] [title]`.

## How it works

`publish/build.py` reads the htags pages (`FILEMAP`, `S/*.html`, `search-index.js`) and does the following:

1. Selects the files under `SCOPE`, sorts them by path and groups them by directory.
2. Rewrites links between pages. A link to a single definition inside the scope becomes an internal link. Everything else becomes plain text.
3. Builds the PDF with WeasyPrint, using `publish/print.css`.
4. Builds the EPUB directly as XHTML, using `publish/epub.css`. It checks that every chapter is well-formed XML and that every link target exists, and it prints a warning if not.

## Customizing the look

- PDF: edit `publish/print.css`. It uses CSS Paged Media (`@page`, margin boxes, `string-set`, `target-counter`, `leader`). Fonts available in the image are Liberation Serif/Sans and DejaVu Sans Mono. Add more in `Dockerfile.publish`.
- EPUB: edit `publish/epub.css`. It sets no background colors so reading apps can apply their own light and dark themes.
- Both stylesheets are mounted at run time, so CSS edits need no image rebuild. Just re-run `./publish.sh`.

## Symbol reference and exclusions

- Every identifier that htags links to a definitions page (`D/`), a references page (`R/`) or a uses page (`Y/`) links to a block in the **Symbol reference** appendix. Each entry shows the file, the line and the code line, and links back to the source. In the PDF each entry is prefixed with its page number (`p.12`). In the EPUB the appendix is split into one chapter per letter.
- Only entries inside `SCOPE` are listed. A symbol with no entries in scope is left as plain text.
- Names that are not worth linking are excluded per language, chosen by file extension:
  - Python: generated at build time from `keyword` and `builtins`, plus `self`, `cls` and dunder names (`__init__`, `__name__`, ...).
  - C/C++, JavaScript/TypeScript and shell: starter lists in `publish/excludes/<language>.txt` (one name per line, `#` comments). Edit them freely.
  - Add extra Python names with `publish/excludes/python.txt`.
- There is no frequency threshold yet.

## Limitations

- The full tree (about 6,400 files) is too large for a single PDF, so keep `SCOPE` to the modules you need. For the 154 files in `src/`, the PDF is about 1,400 pages and 23 MB, and takes about 4.5 minutes to render.
- Page numbers are continuous and match your PDF viewer's page index (the cover is page 1).
- Long code lines wrap in the PDF and EPUB. The line numbers stay aligned through a hanging indent.
- The EPUB has been checked for well-formedness and link targets only. It has not been validated with `epubcheck`.

## Layout

```
Dockerfile            htags image (gtags, htags, pygments)
Dockerfile.publish    WeasyPrint image
build.sh              build the htags image
run.sh                generate the browsable site into out/html/HTML
publish.sh            generate PDF + EPUB into out/pub
assets/               site theme, search, header/footer for the browsable site
publish/              build.py, print.css, epub.css for the PDF/EPUB build
```

# Plan: man pages and info pages

Status: **plan only, nothing implemented.** Assumes the base pipeline in this directory
(manifest, assembler, PDF/EPUB/web renderers) works. As of writing, the base example has
not yet been run successfully end to end, so step 0 below is a gate.

## Goal

Produce POSIX-style documentation from the same sources as the other outputs:

- **man pages** (`name.section`, roff): short, per command or per topic.
- **info manuals** (Texinfo, built with `makeinfo`): the whole manual, navigable by node.

No separate authoring format. The inputs are the existing manifest, the markdown and HTML
parts, and generated content.

## Design decisions

1. **Start from the assembled tree, not from files.** The assembler already filters
   target-specific blocks, namespaces ids, resolves cross references, shifts and numbers
   headings and builds the outline. Man and info are further lossy transforms of that tree,
   so they get their own renderers on top of it (the same position the EPUB renderer has).
2. **Two new assembler targets: `man` and `info`.** They behave like `pdf`, `epub` and `web`:
   - `.man-only` / `.info-only` classes are kept for their target and dropped elsewhere.
   - Parts can restrict themselves with `targets: [...]`.
3. **A shared "plain profile" pass** runs after assembly and before either renderer
   (see below), so both formats make the same lossy decisions.
4. **Own renderers, not pandoc.** Both are small (about 200 lines each) and class-aware.
   Pandoc is no longer needed anywhere once the markdown step moves to `markdown-it-py`
   (separate decision). If a renderer proves too costly, pandoc's `html -> man/texinfo`
   is the documented fallback, at the price of losing class-based control.
5. **Lint in the build.** Output must pass `mandoc -Tlint` and `makeinfo` with warnings
   treated as errors. Cross reference errors fail the build, as with the other targets.

## Manifest additions

```yaml
man:
  - name: samplectl            # NAME and file stem
    section: 1                 # man section
    title: "control the sample toolkit"   # one line for NAME
    date: auto                 # or a fixed string
    source: "Sample Toolkit"   # footer left
    select:                    # what goes in the page: whole parts and/or subtrees
      - part: cli              # a whole part
      - heading: guide--options   # a subtree rooted at this heading id
    see_also: ["samplectl-build(1)", "samplectl.conf(5)"]
    out: samplectl.1

info:
  - name: sample-toolkit
    title: Sample Toolkit Manual
    dir_category: "Software development"
    dir_entry: "Sample Toolkit: build the docs.   Sample manual"
    include: all               # all parts, or a list of part ids
    exclude_parts: [listing]   # e.g. leave the source listing out
    out: sample-toolkit.info
```

Selection by `part` or `heading` reuses ids the assembler already namespaces
(`<part>--<id>`), so one subtree can appear in both a man page and the book.

## Shared plain profile (`engine/plain.py`)

Operates on a copy of the selected subtrees, in place:

| Input | Rule |
|-------|------|
| cover, TOC, navigation, `nav`, `.toc-*` | removed |
| `img`, `figure`, `svg` | replaced by alt text or caption in brackets; dropped if none |
| syntax-highlight spans (`.kw`, `.st`, ...) | unwrapped, text kept |
| `.h1`..`.h6` visual headings | emphasized paragraph (not a section) |
| `.toc-skip`, `.unnumbered` | no effect on output structure (still sections) |
| external links | text followed by URL; man: `.UR`/`.UE` where supported, else `text <url>` |
| internal links | resolved to a target section title (see per-format rules) |
| inline `code`, `strong`, `em` | kept as semantic inline markers for the renderers |
| tables | normalized to header + rows with column alignment |
| source listings (`.code`) | kept as literal blocks, one line per row, line numbers removed |
| `kbd`, `samp`, `var` | kept as inline markers |
| unsupported elements | text content kept, a warning is logged (build stays green) |

The profile is also where symbol-table data can attach index entries for info.

## man renderer (`engine/render_man.py`)

Output per `man:` entry. Mapping:

- Header: `.TH NAME SECTION "date" "source" "manual"`; `NAME` section is generated from
  `name` and `title`.
- `h1` (selection root) becomes `.SH`; deeper headings become `.SS` (levels beyond that
  become bold run-in paragraphs). Headings keep their text; numbers are dropped.
- Paragraphs: `.PP`. Lists: `.IP` with bullet or number. Definition lists: `.TP`.
- Literal blocks: `.EX` / `.EE` (fall back to `.nf` / `.fi`), indented with `.RS` / `.RE`.
- Tables: `tbl(1)` (`.TS` / `.TE`) with simple column formats.
- Inline: `strong` -> `\fB...\fP`, `em` -> `\fI...\fP`, `code` -> `\fB` (or `\fR` with
  quotes, to be decided against existing pages).
- Escaping: backslashes, `-` as `\-` in option names and code, leading `.` and `'` guarded
  with `\&`, non-ASCII through `\[u....]` or UTF-8 with `.mso`; to be decided in step 2.
- Internal links: no anchors in man. The link text is kept; if the target is another man
  page in the manifest it becomes a `name(section)` reference and is added to `SEE ALSO`.
  A link to a section in the same page becomes plain text. A link to something absent from
  every man page is an error (configurable to a warning).
- `SEE ALSO` is generated from `see_also` plus resolved cross references.
- No manual line wrapping; troff wraps.

## info renderer (`engine/render_info.py`)

Output a single Texinfo file per `info:` entry, then `makeinfo` produces `.info`
(and, optionally, HTML or plain text).

- Preamble: `\input texinfo`, `@setfilename`, `@settitle`, `@dircategory`, `@direntry`,
  `@copying` if given.
- Structure from the outline:
  - `Top` node with a generated `@menu` of the first-level nodes.
  - `h1` -> `@chapter`, `h2` -> `@section`, `h3` -> `@subsection`, `h4` -> `@subsubsection`,
    deeper -> bold run-in. Unnumbered headings use `@unnumbered*` variants.
  - Each heading gets an `@node` line with `Next`, `Prev`, `Up` computed from the outline,
    and a `@menu` listing its children.
- Node names are derived from the heading titles, unique and free of `: , . ( )`. The
  renderer keeps a map `heading id -> node name`; collisions get a numeric suffix.
- Internal links -> `@ref{Node}` / `@xref{Node}` (choice by position in sentence).
  External links -> `@uref{url, text}`.
- Index: symbols from the generators' symbol table become `@findex`/`@cindex` entries at
  their definition and one generated `Index` chapter (`@printindex`).
- Inline: `code` -> `@code{}`, `strong` -> `@strong{}`, `em` -> `@emph{}`, `kbd` -> `@kbd{}`.
- Blocks: literal -> `@example`, tables -> `@multitable`, notes -> `@quotation`,
  lists -> `@itemize`/`@enumerate`, definition lists -> `@table`.
- Escaping: `@`, `{`, `}` in all text. Commas inside macro arguments are quoted with `@comma{}`.
- Source listings are excluded by default (they produce very long `@example` blocks); the
  `include` and `exclude_parts` keys control this.

## Engine changes outside the new renderers

1. `assemble.py`: accept targets `man` and `info`; add the `.man-only` / `.info-only` classes
   to the filter table; allow selecting subtrees by `part` or `heading`.
2. `build.py`: replace the current pandoc-based `man:` block with the new entries; add
   `--targets man,info`.
3. `Dockerfile`: add `mandoc`, `texinfo`, and (for previewing) `man-db` or `groff`.
   Remove `pandoc` once the markdown step is migrated.
4. `README.md`: document the manifest keys and authoring classes.
5. Content: add `.man-only` / `.info-only` examples and a `man:`/`info:` entry to the
   sample manifest.

## Steps

0. **Gate:** the base example builds all current targets (PDF, EPUB, web) and passes its
   link checks. Fix whatever the first real run turns up. Do not start below until then.
1. Add the `man` / `info` targets and selectors to the assembler, with unit tests on the
   assembled tree (target filtering, subtree selection).
2. Write `plain.py` with tests per row of the table above.
3. Implement the man renderer for headings, paragraphs, lists, literal blocks and inline
   markup. Lint with `mandoc -Tlint`; view with `mandoc -Tutf8`.
4. Extend the man renderer: tables, definition lists, `SEE ALSO` and cross reference
   handling, escaping rules. Compare against two or three existing real man pages for
   conventions.
5. Implement the info renderer: structure, nodes and menus, then inline markup, then
   blocks. Build with `makeinfo --error-limit=1 --force=no`; read in `info -f`.
6. Info: cross references, index generation from the symbol table.
7. Optional outputs from the same Texinfo: `makeinfo --html` and `--plaintext`.
8. Documentation and sample content; run all targets together as the regression check.

Each step is independently reviewable and leaves the build green.

## Verification

- `mandoc -Tlint` and `man -l` render the sample page without warnings.
- `makeinfo` completes with zero warnings and `info` can open the result and follow cross
  references from the Top menu.
- Round trip checks: every heading in a selected subtree appears as a section/node;
  every internal link either resolves or is reported.
- The existing PDF, EPUB and web outputs are unchanged by the new targets (compare the
  canonical HTML before and after).

## Risks and open questions

- **Roff and Texinfo escaping** are the usual source of subtle bugs. Mitigation: a table of
  edge-case inputs as tests (leading dots, apostrophes, backslashes, `@{}` in text, long
  words, non-ASCII).
- **Tables** that are wide or nested may not survive; the fallback is a literal block with
  a warning.
- **Man page granularity:** which sections of the manual become which pages is a content
  decision, not a tooling one. Need to decide per command before step 4.
- **Info size:** if the listing is excluded, index entries pointing into it must go too.
- **Generated Python docstrings** could become man pages directly in the future; out of scope.
- **Decide:** keep pandoc as an optional fallback, or remove it entirely.
- **Decide:** whether `man` should also be allowed to select from `epub`-only parts.

## Out of scope

Localization, groff-specific macros beyond `mdoc`/`man`, Texinfo conditionals,
generating man pages from command-line `--help` output.

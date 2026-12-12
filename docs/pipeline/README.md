# Build the manual

From this directory, run the sample or the pparse pilot. The wrappers pass
options to the same builder and mount the repository so manifests can refer to
source files and chapters outside this directory. Running `build.sh` without
arguments builds the sample web output and the `docs/name-of-manual` Astro
export.

```sh
./build-sample.sh --targets pdf,epub,web,man,info --out out/sample
./build.sh --manifest pilot/manifest.yml --targets web,astro,pdf,epub,man,info \
  --astro-prefix docs/pparse --astro-base /project --out out/pparse
```

See the [pilot report](pilot/README.md) for coverage and migration findings.
The pilot expects the existing pparse checkout at `packages/thirdparty_pparse`
in the repository. If building outside Docker, use Python with lxml, PyYAML,
Jinja2, markdown-it-py, mdit-py-plugins, Griffe 1.15, Pygments and pathspec.
PDF uses WeasyPrint. The sample's source listings also use GNU Global.
Man and Info need `mandoc` and `makeinfo`, respectively.

```sh
python3 engine/build.py --manifest pilot/manifest.yml \
  --targets web,astro,pdf,epub,man,info --out out/pparse
python3 -m unittest discover -s tests -v
python3 tests/verify_outputs.py out/sample
python3 tests/verify_outputs.py out/pparse --pilot
```

The output checks use pypdf and EPUBCheck. See [Astro export](ASTRO.md) for
the receiving site's base path, trailing-slash settings and middleware. See
[Source listings](SOURCE-LISTINGS.md) for filtering and resolver options.

## Author an API collection

An API part expands in place into a collection index, the selected modules
and one page per class. Each class page starts with its purpose, bases and
tutorial links. A grouped inventory links to declaration details. Source
jumps use the file and line from that build. The member's public fragment
depends on its declaration name and containing class.

```yaml
parts:
  - {id: guide, type: md, src: guides/reading.md}
  - id: api
    type: api
    provider: python
    root: ../src
    modules: [toolkit]
    source_part: listing
    attachments:
      - {owner: toolkit.Reader, slot: tutorial, part: guide}
      - {owner: toolkit.Reader.read, slot: brief, src: api/read-brief.md}
      - {owner: toolkit.Reader.read, slot: example, src: api/read-example.html}
  - id: listing
    type: generated
    generator: generators/listing.py
    args: [../src, --resolver, python]
    targets: [web]
```

Paths in part definitions are relative to the manifest. Surrounding layout
templates and themes come from the builder's `--root`. Python uses static
Griffe extraction, selects module exports from `__all__` when present, and
records public declarations and aliases. Declare additional modules in
`modules` to publish their classes and link to their API. Undocumented members
remain in the inventory, and the build reports missing briefs with their
source locations. Base declarations outside the collection appear by name.

Write `[read a record](api:toolkit.Reader.read)` in Markdown or use the same
URL in an HTML link. Re-exports resolve to their canonical declaration. If
multiple collections expose a name, qualify it as
`api:api:toolkit.Reader.read`, where the second `api` is the part ID. A source
listing can use a different root from the provider as long as both point to
the same file. Source pages link back to the API where a declaration is
published. When the file or listing is filtered, readers see its path and
line.

Use `brief`, `explanation`, `example` and `tutorial` slots for authored content.
One brief overrides the extracted summary while the original body remains.
Other files render in manifest order within each slot. A tutorial can link
to a manual part or embed a file. Relative Markdown and HTML links resolve
from the attachment or chapter directory. Use `@part#anchor` for an explicit
manual destination, and `sym:name` for a source symbol. Known parts omitted
from an output leave readable link text. Unknown parts and fragments,
duplicate IDs, ambiguous API identities and stale attachment owners fail
the build.

Local `img[src]` assets resolve from their authored file first, then the
manifest directory or its `assets/` subdirectory. Asset files are published
by basename, and two different files sharing that name cause a build error
with both paths. Source listing downloads also use this asset mapping. In
EPUB, binary downloads are shown by filename.

## Supply records from another provider

An external provider can generate a JSON file and use `provider: json` with
`records: generated/api.json` in its API part. The record file path is relative
to the manifest. Its optional `root` sets the location of source spans and
media, defaulting to the manifest directory. Both providers use the same
versioned record structure.

```json
{
  "version": 1,
  "records": [
    {"id": "toolkit", "name": "toolkit", "kind": "module", "docstring": "Read records."},
    {
      "id": "toolkit.Reader",
      "name": "Reader",
      "kind": "class",
      "owner": "toolkit",
      "signatures": ["class Reader"],
      "brief": "Read records from a stream.",
      "body": [{"markdown": "Reader advances when it reads a record."}],
      "source": {"path": "toolkit.py", "line": 8, "end_line": 26}
    }
  ],
  "aliases": {"toolkit.RecordReader": "toolkit.Reader"}
}
```

Supply one `id`, `name` and `kind` per declaration. Non-module records also
supply the canonical `owner`. Use `class`, `method`, `function`, `property`,
`attribute`, `constant`, `enum-value` or `type alias` to select a named group.
Additional kinds appear under Declarations. Optional fields include
`signatures`, `annotation`, `default`, `bases` (objects with `id` and `name`),
`inherited` (canonical IDs), `overrides` (member names mapped to canonical
IDs), `brief`, `docstring`, `body`, `source` and `media`. Body blocks can
contain a `title` and `markdown`, or `items` with `name`, `type`, `default`
and Markdown `description`. A media record supplies a root-relative image
`src`, `targets`, a text equivalent in `alt`, and an optional `caption`.
Portable targets use the text equivalent where the image is unavailable.
Unknown record versions and missing text equivalents fail before rendering.

## Select POSIX output

The sample and pilot both configure `man:` and `info:` entries. Man entries
select whole parts or a namespaced heading such as `guide--options`.
Selecting an API member group also includes the corresponding member details.
Use `name`, `section` and `title` for each man page, with optional `date`,
`source`, `see_also` and `out`. Links to another selected man page give its
name and section and appear in SEE ALSO.

Info uses `name`, optional `title` and `out`, and `include: all` or a list of
part IDs. Use `exclude_parts` to omit known parts. Generated parts are omitted
from `include: all` unless they explicitly target Info. Links resolve to
nodes and anchors, and API declarations appear in the function index.
Use `dir_category` and `dir_entry` to supply installation metadata.
Both renderers preserve a plain text equivalent of authored images and
check their output using the target's native tooling.

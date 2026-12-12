# Pparse Lib pilot

The [pilot manifest](manifest.yml) publishes the existing Quick Start and
Pparse Lib chapters, a [Node tutorial](node-guide.md), the public
`thirdparty.pparse.lib` reference and a filtered Python source listing.
The [HTML example](load-example.html) is attached to `Node.load`. The guide,
example and extracted docstrings each remain in their own source file.
See the [pipeline guide](../README.md) for build commands.

## Coverage

The checked-out library yielded 534 canonical declarations, 533 alias
paths and 63 class pages. All 533 summary links in the static output led
to a page or member anchor. The build reported 236 missing briefs with
file and line locations. `Node` has 17 declared members, each with a brief.
`NodeContext` has 42 declared members, including 10 missing briefs. It fits on
one web or EPUB chapter with a grouped outline. In the 217-page pilot PDF
its inventory began on page 36, followed by details on pages 39–49.

The existing Griffe JSON snapshot contained 229 distinct paths, of which
144 resolve in the pilot. The remaining paths include 57 private or
special names and 28 others, including implicit submodules, older member
names and implementation details. An attempt to regenerate that snapshot
with the existing builder stopped at a qualified base expression
(`ExprAttribute.name`). The comparison uses the available snapshot.

## Verification

- Static web and the receiving Starlight site resolved the tutorial, member,
  source line and API backlink using keyboard activation. Starlight was
  built in a disposable site copy with base `/project` and both trailing-slash
  policies. Under the prefix, the receiving site's link validator was scoped
  to the pilot because existing pages use root-relative URLs.
- The PDF includes class and section bookmarks. Okular followed the
  `Node.load` link from page 12 to page 63. EPUBCheck passed and Okular
  followed the same link to the member detail in a different chapter.
- `mandoc` rendered the `Node` class and the selected `NodeContext` methods.
  The `Node` page refers to `pparse-context(3)` in SEE ALSO. `makeinfo`
  compiled the guide, class reference and index. PDF, EPUB, man and Info
  displayed file-and-line labels for the intentionally omitted source listing.
- Tests cover ordered attachments, scoped re-exports, target filtering,
  relative assets and diagnostics. They also verify that inserting a line
  moves the source jump while preserving the member permalink.

## Packaging implications

The two legacy chapters retain their Markdown and heading text. The manifest
controls chapter order and numbering. The old `first-section-number`
frontmatter and `.pagegroup` pagination rules are specific to the legacy
builders. The pilot uses namespaced heading IDs and the sample verifies
published image paths. The legacy safetensors chapter renders its checked-in
code examples as fenced blocks, with inline-action directives retained as
HTML comments. Regenerating those examples belongs to the existing authoring
workflow.

The pipeline listing covers the pparse `lib` subtree and connects its
definition lines to API pages. The separate htags tree can continue serving
its broader source site until packaging has a URL migration policy. Before
a cutover, assess legacy anchor redirects, missing briefs, manual page-group
conventions and artifacts that still depend on the older builders.

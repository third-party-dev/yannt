<h1 data-toc="Using the Toolkit" data-running="Guide">Using the Toolkit</h1>

The long title above is what the reader sees; the short names go to the TOC (`data-toc`)
and to the page header (`data-running`).

## Headings that are *not* headings

<p class="h2">Quick reference</p>

The line above looks like a second-level heading but is a plain paragraph with a class:
it is not in the TOC, the bookmarks, or the running header.

<p class="h4">A smaller visual heading</p>

And the reverse: a real section that is displayed small.

<h3 class="as-h4">Appendix-style notes</h3>

It is still in the outline (it has a number and an anchor) but it looks like an `h4`.

## Cross references

- To another part: see [the reference chapter](20-reference.html) or [one of its sections](20-reference.html#options).
- To an API member: see [`Walker.seen`](api:walker.Walker.seen) for its signature, docstring and source link.
<!-- - To code: [`Walker.seen`](sym:seen) links to the method definition. In the
  [listing](@listing), uses of the local variable `seen` inside `count_unique` link to its
  first assignment. -->
- Class references work the same way: [`Circle`](sym:Circle).

## Target specific content

<div class="print-only">

This paragraph only appears in the **PDF**.

</div>

<div class="web-only">

This paragraph only appears on the **website**.

</div>

<div class="epub-only">

This paragraph only appears in the **EPUB**.

</div>

<div class="man-only">

This paragraph appears in the **man page**.

</div>

<div class="info-only">

This paragraph appears in **Info**.

</div>

## A table

| Target | Layout engine | Notes                  |
|--------|---------------|------------------------|
| PDF    | WeasyPrint    | paged media CSS        |
| EPUB   | e-reader      | reflowable XHTML       |
| Web    | browser       | one page per part      |

---
name: pparse-diagram
description: Design and draw concept diagrams (Inkscape-friendly SVG) that explain pparse to non-engineer technical researchers. Use when asked to create, revise or review a pparse diagram, extend the diagram set (docs/diagrams/), add to the diagram kit, or write the diagram style-kit legend. Covers audience, visual language, SVG rules, the shared Python kit, layout patterns, verification and the lessons learned from the first nine diagrams.
---

# SKILL: pparse concept diagrams

Goal: one diagram per concept, each making **one point** to a reader who has
never worked as a software engineer. Every diagram is a standalone SVG that
can be opened and restyled in Inkscape, and that reads well inside a Jupyter
notebook.

## 1. Where things live

Paths are relative to the repository root `thirdparty-ws/yannt/`.

| What | Where |
| --- | --- |
| The plan (list, order, per-diagram intent, open questions) | `docs/notes/PLAN-diagrams.md` |
| Shared kit (palette, SVG scaffolding, icons, shapes) | `packages/thirdparty_pparse/scripts/diagrams/kit.py` |
| One script per diagram | `packages/thirdparty_pparse/scripts/diagrams/dNN_<name>.py` |
| The finished SVGs | `packages/thirdparty_pparse/docs/diagrams/NN-<name>.svg` |
| Vocabulary the diagrams must agree with | `packages/thirdparty_pparse/docs/tour/tour.md` |
| Code the diagrams must be accurate against | `packages/thirdparty_pparse/src/thirdparty/pparse/` (`lib/`, `scan/`, `codecs/`) |

The SVG is the deliverable. The Python script is how a first draft is made
and how shared styling stays consistent. Re-run a script to regenerate its
SVG; if someone has hand-edited an SVG in Inkscape, do not regenerate over it
without asking.

## 2. Audience and tone

Readers are technical researchers who use pparse from notebooks. Write for an
advanced high-school student who has read about the subject and written a
little Python or Java, with no years of engineering experience.

- **Plain words first.** "bookmark", "envelope", "postmark", "placeholder",
  "layout", "on demand". Put the code name beside it only when the reader may
  meet it in the API (`Cursor`, `Range`, `Extraction`, `Node`, `AGAIN`).
- **One idea per diagram.** If the point needs two sentences, split the diagram.
- **Small concrete numbers**, never `N` or `X`: bytes 0 to 1000, a 48 MB file,
  three entries.
- **Reuse the tour's analogies**: reading room and library cards (Data,
  Cursor, Range), envelopes and postmarks (Extraction, provenance), the clerk
  (parser and state machine), the mailroom (container, codec), bookmarks
  (checkpoints), the warehouse foreman (scanner, governor).
- **Every label must make sense to the reader on its own.** Never leave a note
  that explains an authoring decision ("because pparse has no picture parser")
  or refers to another diagram the reader may not have seen.
- Each diagram has: a 24px title, a one-line subtitle in gray, and where it
  helps an italic closing sentence. Avoid more text than that unless it carries
  the point.

### Recurring examples

- Nested/truncated files and provenance: `photos.tar.gz` containing
  `photos.zip` containing `cat.jpg` and `dog.jpg`, plus `notes.txt`.
- Parser, codec, container chain: `weights.tar.gz` ending in
  `model.safetensors` (pparse has a safetensors parser; it has no JPEG parser).
- Large files: a 200 GB `model.safetensors` with `header`, `embeddings`,
  `layer 1`, `layer 2`, `output`.
- A different example is fine when the concept needs it, but keep one example
  within one diagram.

## 3. Accuracy rules

1. Before drawing, read the code or tour section the diagram depends on
   (the plan lists "check against" files for each). Do not draw from memory.
2. Numbers that are **illustrative** (byte ranges, file sizes, 40 bytes needed
   and 12 available) are fine, but say so to the user in the hand-off message.
3. Do not state guarantees the code does not clearly give. When unsure, cut
   the claim. (Example removed: "nothing before it is read twice".)
4. Show only behaviour that is real on the platform tested. The sparse-file
   Windows path is untested, so the diagram shows the Linux behaviour.
5. Use pparse's own terms consistently with `docs/tour/tour.md`.

## 4. Visual language

All colors come from `kit.py`; never hard-code a new color in a diagram script
without adding it to the kit and this skill.

| Role | Look | Meaning |
| --- | --- | --- |
| Raw bytes of the original file | light blue fill, blue stroke (`RAW_*`) | "the file as given" |
| Computed bytes (decompressed, derived) | light orange fill, orange stroke (`DERIVED_*`), gear icon | made by a codec |
| Work being done | orange hatched (`url(#hatch-derived)`) | bytes decoded to get somewhere |
| Recovered / parsed result / loaded | light green fill, green stroke (`OK_*`), check icon | finished, usable |
| Partly recovered | green hatched (`url(#hatch-part)`) with white label backing | first part only |
| Missing, not stored, not loaded, not needed | light gray fill, **dashed** gray stroke (`LOST_*`) | not there, or not in memory |
| Window / selection / fence | pale yellow fill, dark-yellow stroke (`WINDOW_*`) | the range someone asked for |
| Machine that does work (parser, codec, container, filesystem, memory) | cool gray, square or lightly rounded (`MACHINE_*`) | a thing, not data |
| Damage, cut, refusal | red (`CUT`), cross icon | the tear, a refused read |

Rules that keep the set coherent:

- **Color is never the only cue.** Pair it with a second one: hatching,
  dashes, an icon, or a text label.
- **Bytes** are horizontal strips, left to right, always the same family of
  heights (about 28 to 56 px). Offsets go on a small ruler underneath.
- **Torn edge** (jagged right side) means truncation or data that has not
  arrived. The lost part follows it, dashed.
- **Solid border** means present or loaded; **dashed** means missing or not
  loaded.
- **Thick arrow** (dark) means data or control moves. **Thin gray line** means
  "refers to" or tree structure. **Red dashed arrow** means a refused or
  failed action.
- **Envelope icon + rounded card** is an `Extraction`. A **round dashed
  postmark** with an icon says how its bytes arrived (root = page, slice =
  window bar, derived = gear, file = chain link).
- **Nodes** are rounded cards: a gray first line (`Node · bytes a to b`) and a
  bold value line (`scalar: 640`, `array: …`, `dictionary, 4 entries`,
  `another node`, `not loaded yet`).
- Light background only. For dark-mode notebooks the README should say to
  place the SVG on a white panel.

### Typography

- Font stack: `Inter, 'DejaVu Sans', Arial, sans-serif`.
- Title 24 px bold; section headings 19 to 20 px bold; labels 16 px; notes and
  small captions 14 px. **Nothing under 14 px** (a self-check script below
  enforces it). Mono text uses `mono()` and obeys the same minimum.
- Text is live `<text>`, not outlined, so it stays editable.

## 5. SVG rules (Inkscape compatibility)

- Plain SVG 1.1. No JavaScript, no `foreignObject`, no external fonts, images
  or links. No gradients or blurs.
- Inline presentation attributes on each element. No `<style>` block, no CSS
  classes (Inkscape flattens or loses them).
- Reusable pieces (patterns, arrowhead markers) live in `<defs>`; `Doc.render()`
  already provides `hatch-part`, `hatch-derived`, `arrow`, `arrow-ink`,
  `arrow-red`.
- Layers are `<g inkscape:groupmode="layer" inkscape:label="…">`, created in
  this bottom-to-top order: `background`, `bytes`, `arrows`, `labels`,
  `callouts`. (`structure` from the plan is optional and has been unused.)
- Meaningful `id`s on the important shapes; `<title>` and `<desc>` on the root
  (the `desc` should describe the diagram in a sentence or two, for screen
  readers).
- `viewBox="0 0 W H"` with no width/height attributes. Width is 960. Height is
  whatever the content needs (about 690 to 890); keep it as short as possible.
- Safe margin of about 40 px left and right (strips often run 40 to 920).

## 6. The kit (`kit.py`)

Import with `from kit import *` inside a script that lives next to it.

- `Doc(width, height, title, desc, ident)`; `doc.layer(name)` returns the
  list to append SVG fragments to; `doc.render()`; `write(doc, out)`;
  `default_out("NN-name.svg")` gives the standard output path.
- Text: `text(x, y, s, size, weight, fill, anchor, italic)`, `lines(x, y, rows,
  size, lead, **kw)` for several lines, `mono(...)`.
- Shapes: `rect`, `poly`, `line`, `path`, `card`, `arrow(x1,y1,x2,y2, stroke,
  sw, dash, head="soft"|"ink"|"red")`, `torn_edge`.
- Icons: `icon_check`, `icon_part`, `icon_cross`, `icon_gear`, `icon_slice`,
  `icon_envelope`, `icon_tree`, `icon_box`, `icon_link`, `icon_root`.
- Byte strips: `strip_row(out_bytes, out_labels, x0, x1, y, h, pieces, ident)`
  with `pieces = [(a, b, kind, [label lines]), …]`, where a and b are
  fractions of the width and `kind` is one of `raw`, `ok`, `part`, `lost`,
  `derived`, `work`, `window`. A non-lost piece followed by a lost piece gets
  a torn edge. For strips where tears are not wanted, draw rectangles from
  `STRIP_STYLE` directly (D05, D08, D09 do this).
- Palette constants: `INK`, `INK_SOFT`, `RAW_*`, `OK_*`, `LOST_*`,
  `DERIVED_*`, `WINDOW_*`, `MACHINE_*`, `CUT`, `LINK_*`.

Add anything new that two diagrams could share (an icon, a pattern, a
piece-kind) to the kit, not to a diagram script.

Running a script: from `packages/thirdparty_pparse/scripts/diagrams/`,
`python3 dNN_name.py`. **Do not use `python3 -I`**: isolated mode hides the
kit sitting next to the script.

## 7. Layout patterns that worked

- **Hierarchy as a stack of full-width strips** with a grey trapezoid between
  each pair showing "this child is a slice of that parent" (D07). A red dashed
  line follows a cut through every layer. State "not to scale" when widths are
  not proportional.
- **Indented tree with the explanation in a right-hand column** (D02): boxes
  on the left, a postmark icon and two lines of text per row on the right,
  dotted leader lines between.
- **Three equal columns with a mini in-and-out picture each**, then a worked
  example as a chain with machine boxes sitting on the arrows (D04). Put the
  machine captions above the machines and the item names below the items so
  the two never collide.
- **Before / after panels** with the same bars (D05). Separate panels with a
  light divider. Put the "work done" result line at the end of each panel with
  a check or cross icon.
- **Timeline of a failing step, then the same step succeeding** (D06), and a
  row of small answer cards at the bottom.
- **Disk on top, memory box below**, with dashed connectors from each disk
  region down to a placeholder node (D08). Arrange the thick "you asked for
  this" arrow in a gap between placeholders so it crosses no text.
- **Probe-and-compare** (D09): two arrows into two regions with identical
  results, then a machine-to-machine "ask → answer" row.

## 8. Lessons from the first nine diagrams

These came from review feedback and from rendering problems. Check each one
on every new diagram.

1. **Make the thing you are explaining visible at the drawn scale.** In D05
   the bookmark overhead was 1 MB of 100 MB, about 7 px, and could not be seen.
   Fix the example, not the labels: fewer blocks (48 MB, a bookmark every 8
   MB), so that the overhead is a clearly visible block. Pick numbers so each
   quantity the text mentions is at least about 20 px wide.
2. **Delete notes that only make sense to the author.** A parenthetical
   explaining why an example was chosen made no sense in D04 and was removed.
3. **Labels must not sit on lines.** Arrows, dashed connectors and pins pass
   through text unless the text is moved. Place labels beside an arrow, in a
   gap, or on a plain backing. Hatched fills always need a white backing rect
   behind their label.
4. **Align or separate; do not almost-align.** Connectors that run through
   nearby boxes need a gap planned for them (D08: the arrow runs in the gap
   between two placeholders).
5. **Reserve vertical space for the result lines and the next heading.**
   Overlaps between a result line, a divider and the next panel heading were
   the most common bug. Compute positions from one `y` per panel.
6. **Cards are clipped by their own text.** Leave about 14 px under the last
   text line inside a card, and keep lines under roughly 28 characters per
   150 px at 14 px.
7. **Keep changing numbers consistent.** When a number moves (D05 catch-up
   2 MB, wanted range 26 to 29 MB), update the labels, the result lines, the
   `desc` and the subtitle together, and say what else it changes (a moved
   range also changed the overhead).
8. **Do not repeat a title in a code label.** The mono code name in a column
   header that matched the title added nothing and was removed.
9. **Share the same shapes across diagrams.** A learned meaning (dashed gray =
   not there) must hold in every diagram. D05 and D07 both use hatching, with
   different meanings ("work done" and "partly recovered"); when reusing a
   pattern, say what it means in that diagram or choose another cue.

## 9. Workflow for a new or revised diagram

1. Read the plan entry in `docs/notes/PLAN-diagrams.md` and the code or tour
   section it names. Write the three-line story the picture tells (the question,
   the picture, the answer) before drawing.
2. Write or edit `dNN_<name>.py` using the kit. Start from the closest existing
   diagram (see the catalog).
3. Generate the SVG, then render it and **look at it**:
   `rsvg-convert -w 1440 docs/diagrams/NN-name.svg -o <scratchpad>/dNN.png`
   and view the PNG. Fix overlaps, clipped text and crowded rows. Expect two or
   three rounds.
4. Run the checks in section 10.
5. Hand-off message: what the diagram shows, which numbers and names are
   illustrative rather than from a fixture, which claims depend on code you did
   not run, and what you would like feedback on. Do not claim the SVG opens
   cleanly in Inkscape unless it was actually opened there (Inkscape was not
   installed when this skill was written; `rsvg-convert` was).
6. Do not commit unless the user asks.

## 10. Checks

Run from `packages/thirdparty_pparse/docs/diagrams/`:

```bash
for f in *.svg; do python3 - "$f" <<'EOF'
import sys, re, xml.dom.minidom as m
f = sys.argv[1]; s = open(f).read(); m.parseString(s)
small = [x for x in re.findall(r'font-size="([\d.]+)"', s) if float(x) < 14]
ext = re.findall(r'(?:href|url\(\s*[\'"]?http)', s)
print(f, "ok", "small-text:", len(small), "external:", len(ext))
EOF
done
```

Every file must print `small-text: 0 external: 0`. Also by eye, in the
rendered PNG: nothing overlaps, nothing is cut off at an edge, the diagram
still makes sense in grayscale, every code term has its plain-word twin, and the
subtitle states the point.

## 11. Catalog of the diagrams so far

| # | File | Point | Key content |
| --- | --- | --- | --- |
| D01 | `01-data-reader.svg` | Many readers share one Data; only Data touches the file | Data frame around a 0 to 1000 byte strip; two Cursors and a Range with fences at 300 to 499; a refused read at byte 560 |
| D02 | `02-extractions.svg` | Every piece knows how its bytes arrived | `photos.tar.gz` tree; postmarks Root, Derived, Slice, File; Group in text |
| D03 | `03-nodes.svg` | Results are a tree of nodes, loaded lazily | Dictionary, array, scalar, another node, not loaded; load and unload cycle for `pixels` |
| D04 | `04-parser-codec-container.svg` | Three different jobs | Three columns; zip wears two hats; `weights.tar.gz` chain |
| D05 | `05-checkpoints.svg` | Bookmarks avoid decoding from the start, at a small overhead | 48 MB decoded, bookmark every 8 MB, want 26 to 29 MB, overhead 2 MB; four things a bookmark stores; three sources of bookmarks |
| D06 | `06-resumable.svg` | "Not yet" is not a failure | Step needs 40 bytes, 12 available; position stays; same step succeeds later; five answers (AGAIN, NEXT, ASCEND, EndOfData, UnsupportedFormat) |
| D07 | `07-truncated-nested.svg` | A cut-off file still gives back what came before the cut | Four layers, red cut line, summary of whole, partial and lost; zip read from the front without its index |
| D08 | `08-bigger-than-memory.svg` | Keep the map in memory, leave the pages on disk | 200 GB file, layout node plus dashed placeholders, a slice read of 8 MB, memory in use a few MB |
| D09 | `09-sparse-files.svg` | Reading cannot tell a hole from stored zeros; ask the filesystem | 1000 MB file, 500 MB stored; same `00 00 00 00` read twice; ask-answer row; safe fallback |

## 12. Still to do (see the plan)

Group C: D10 XML view, D11 registry allow-list, D12 scanner, D13 adding a
format, D14 audit. Also `00-style-kit.svg` (the legend: palette, line styles,
icons) and `docs/diagrams/README.md` (reading order, one caption each, and the
notebook snippet `IPython.display.SVG("path.svg")`). Deferred by the user:
locators, save and reload fidelity, views vs. parsers, the probing funnel and
multi-file claims.

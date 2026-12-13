---
name: ai-artifact-parser
description: Investigate an AI model or AI artifact file format (checkpoint, graph, runtime/compiled model, tokenizer, dataset shard) and build a progressive pparse parser for it. Use when asked to add, extend or finish a pparse parser for a model format (e.g. om, rknn, mnn, tflite, gguf, onnx, safetensors, pytorch, tensorrt, coreml, openvino, dlc, mindir, paddle, ckpt), or to write a FORMAT-*.md or an implementation plan (in its Beads issue) for one.
---

# SKILL: Progressive parser for AI model files and artifacts

Goal: learn **where every structure and field starts and ends** in an AI
artifact, and make `pparse` parse as much of it as the evidence supports.
Partial understanding is a valid, shippable result. We are not domain
experts in what the fields *mean*; we are experts in *layout*.

Scope for this skill: the work of (1) researching a format, (2) writing
`FORMAT-<name>.md`, (3) writing the implementation plan into the format's
Beads issue, (4) implementing the parser from that plan. Each step produces a saved artifact that the next step reads;
do not skip ahead. (Commit only when the user asks.)

File locations (format and lab paths are relative to the pparse package root):

| Artifact | Location |
| --- | --- |
| This skill | `.agents/skills/ai-artifact-parser/SKILL.md` at the repository root |
| Format knowledge | `docs/formats/FORMAT-<name>.md` (long-lived reference) |
| Implementation plan | The format's Beads issue (`pparse <format>`), Design field, written with `bd update <issue-id> --design-file` |
| Oracle scripts, lab samples | `tests/labs/<name>/` |
| Issue tracker | Beads (`bd`) from the repository root or `bd -C <repo-root>` |

## 0. Before starting

- Read the repository's `AGENTS.md` and run `bd prime`. Use Beads for durable
  task tracking and use the local Dolt issue database through `bd`.
  Per-format issues use the title `pparse <format>` and label `pparse`.
  Existing umbrella issues include containers (`yannt-5bv`), Netron format
  gaps (`yannt-9mb`) and decryption (`yannt-aia`).
- Read, in this order, what exists for the format:
  1. The format's Beads issue. Search with `bd search "pparse <format>"`,
     then read `bd show <issue-id>` and `bd comments <issue-id>`. Use the
     issue named by the user if given. If no match exists, create one with
     `bd create "pparse <format>" --type task --labels pparse --description "<scope>"`.
     Review the design, acceptance criteria, dependencies and notes before
     claiming implementation with `bd update <issue-id> --claim`.
  2. `docs/formats/FORMAT-<name>.md` (if present - then web research is only
     needed to fill the gaps it lists, and work resumes from its "Open
     questions / next session" section). Older formats may still have a
     `docs/plans/PLAN-<name>.md` or one in `docs/plans/done/`; read it, but
     new plans go in the task.
  3. `src/thirdparty/pparse/lazy/<name>/` and `view/<name>.py`.
  4. `docs/notes/*` for the format (`tflite-notes.md`, `mnn-notes.md`,
     `flatbuffer-notes.md`, `model-attrs.md`, `caps.md`) and the identification
     table `src/thirdparty/pparse/ident/extensions.py` (exts, maintainers,
     links per format - a good seed for research links).
  5. Sample files under `tests/data/models` and `tests/labs`.
- Read `docs/manual/2-writing-a-parser.md` before writing code. This skill does
  not replace it; the manual is authoritative for the state contract and
  helpers.
- Check the shared design records in Beads with `bd recall pparse-regions`
  (opaque regions and coverage, §8.8), `bd recall pparse-dtypes` (dtype
  registry, §8.5), and `bd recall pparse-graph` (Graph view, §8.6).
  Follow accepted decisions. For proposals, follow the interim conventions
  in this skill and record any implementation friction on the format issue.

### Model and effort

| Work | Model | Effort | Why |
| --- | --- | --- | --- |
| Research (Phase A), byte investigation and inference (Phase B), FORMAT doc | Opus | high | Evidence weighing, unfamiliar layouts, deciding what counts as proven. |
| Implementation plan (in the Beads issue) | Opus | medium | Mostly condensing the FORMAT doc into phases. |
| Mechanical states from a settled FORMAT doc, views, CLI, tests | Sonnet | medium | Follows established parser patterns. |
| Review of each phase | Opus `/code-review` | - | Check the code against the FORMAT doc and the hostile-input rules. |

## 1. Ground rules

1. **Priority order.** Finish a level, or record why it is blocked (encrypted,
   missing companion file, missing container parser, missing toolchain),
   before investing in the next:
   1. **Identify** the format (confidence-ranked, with version when known).
   2. **Tensors**: metadata (name, dtype, shape, layout/quantization) *and* data
      (offset + length, loadable on demand).
   3. **Graph**: nodes/operators, attributes, and edges (which tensor feeds
      which op, in what order); I/O of the graph; subgraphs.
   4. **Provenance metadata**: producer tool/version, framework, source model,
      timestamps, target device, build options, licenses, author strings.
   5. **Whole file**: every byte accounted for (schema-driven or layout-driven).
2. **Partial is fine.** Anything unparsed stays an *opaque named region*
   (`offset`, `length`, best-guess name, evidence). Never drop bytes silently:
   a parse result should let a reader see what fraction of the file is
   understood.
3. **Meaning is low priority.** Name fields with the best name available
   (official name > published reverse-engineering name > descriptive name like
   `u32_at_0x14`) and move on. Exceptions where meaning matters: tensor
   dtype/shape/data, graph node op type, graph edges.
4. **Inference needs evidence.** A structure may be coded as fact only at
   evidence level **E3 or higher** (see the ladder in §3), and must be recorded
   in the FORMAT doc as *inferred* with its evidence. Lower-level guesses go in
   "Open questions", not in the parser, unless clearly marked and gated
   (e.g. `strict=False`).
5. **pparse stays dependency-light.** pparse never imports pytorch,
   tensorflow, ultralytics, onnx runtime, etc. Stdlib + what pparse already
   depends on (numpy for tensor views only). Schemas are shipped as package
   data (`src/thirdparty/pparse/data/`), not imported from frameworks.
   **Codecs are the usual exception**: decompression and decryption needed to
   reach the bytes (zlib, lzma, bz2, zstd, LZ4, AES, ...) may use a library
   when the stdlib has no engine. Keep each behind pparse's codec layer
   (`lib/codecs.py`), make it optional where practical, and report a coder as
   unsupported rather than guessing when it is absent. Decryption is limited
   to keys that are in the file or publicly documented (see §3, encrypted
   artifacts).
6. **Frameworks may be used outside pparse as oracles** (see §5). Their output
   is evidence, never a runtime dependency; commit only the *derived facts*
   (a dump, a fixture, a table), never the framework call. When installing a
   framework for oracle work, **use CPU-only builds** (e.g. PyTorch's CPU
   wheel index, `tensorflow-cpu`, `onnxruntime` not `-gpu`) and avoid the
   large NVIDIA/CUDA package distributions.
7. **Truncation is normal.** Every state must be resumable (see §8.3).
   `EndOfDataException` is not an error.
8. **Input is hostile.** pparse is a static-analysis tool; samples may be
   malformed on purpose. Every count, length and offset read from the file is
   untrusted until checked (see §8.3, hostile input). Nothing in a sample is
   ever executed.
9. **Samples stay private.** Never upload samples, or anything derived from
   them, to online services (netron.app, online hex viewers, paste sites,
   LLM upload tools). Run viewers such as Netron locally, or read their
   source.

## 2. Phase A - Research (do this before reading bytes)

Output: the "Sources", "Versions", "Identification", "File map" and
"Structures" sections of `FORMAT-<name>.md` (§6), filled with what is known
from sources (marked as unconfirmed until checked on a sample).

1. **Official**: spec, schema (`.proto`, `.fbs`, `.capnp`, `.xsd`/XML schema
   or DTD, Kaitai, JSON schema), headers in the vendor SDK/repo, docs on the
   file extension, converter/export tool docs (what tool writes it, what
   options exist), release notes that change the format (versions).
2. **Unofficial**: GitHub projects that read/write/convert it, blog posts,
   reverse-engineering write-ups, Kaitai Struct / ImHex / 010 pattern libs,
   issue threads with hexdumps, Hugging Face / vendor model zoos for samples.
   **Netron is a primary source of evidence**: its `source/<format>.js`
   readers (and bundled schemas such as `*-schema.js`) encode the layouts of
   dozens of AI formats, including proprietary ones, and are usually
   validated against real files. Check Netron first for every format, and
   record which of its field names/offsets you confirmed on a sample
   (`ident/extensions.py` already carries notes drawn from it). Use a local
   checkout of Netron, never the hosted app with a sample (§1.9).
3. For each source record: URL, date accessed, what it covers, its reliability
   (official / reverse-engineered-with-evidence / folklore), and the license
   (we may implement from facts; do not copy code or text wholesale).
4. Prefer **schemas we can ship** over hand-written layouts. A schema
   converts a format from "reverse-engineering" to "schema-driven parse" (as
   ONNX, TFLite, MNN, RKNN and OM's `ge_ir` do). Schema storage rules:
   - **Human-readable and mutable.** Schemas are incomplete or evolve, so the
     editable source (`.proto`, `.fbs`, a JSON/YAML description) is what lives
     in the package. Build the programmatic form (compiled descriptor, JSON
     rendering) at build time or at runtime from that source. Existing
     examples: `.proto` + generated `.pb` descriptors under `data/proto/`;
     `.fbs` + rendered `schema.json` under `data/fbs/`. Where a schema was
     rendered to JSON with a custom script (reading the schema with
     protobuf/flatc), keep the script so it can be re-run when the schema
     changes.
   - **Schema use must stay progressive.** `protoc`/`flatc` generated code
     parses eagerly and wants the whole buffer. pparse instead uses the
     schema as *data*: one generic "this is protobuf" (or flatbuffers) state
     machine walks the bytes and consults the schema for each field's type,
     name and nesting. So whatever form the schema is stored in must be
     loadable as plain data and queryable by field number/type name (e.g.
     `schema.by_type_name(...)`), never as generated parser classes. Do not
     add generated code to the package.
5. Keep only **deterministic** facts: magic values, field sizes, enums with
   values, offset arithmetic, checksums, alignment rules, and which version
   introduced or changed each. Drop marketing and semantics beyond what §1.3
   requires.
6. Find sample files across versions/producers/targets. Hugging Face
   repositories are a good source of real-world examples (many formats per
   model repo: `.safetensors`, `.gguf`, `.onnx`, `.pt`, `.h5`, `.msgpack`,
   `.tflite`, tokenizer/config JSON, shard index files); vendor model zoos
   cover the compiled/runtime formats. Note size, source, license and format
   version. Do not commit samples that are large or restrictively licensed
   without asking the user.

Web research rule of thumb: run the research step whenever no FORMAT doc
exists, or the FORMAT doc has open questions that a source might answer.

### Breadth pass (Phase A only, across many formats)

Phase A may be run on its own across all formats before any Phase B work, to
triage the open Beads issues and inform the shared design records. In
this mode, keep the work proportionate - sources and pointers, not detailed
structure tables that Phase B may rewrite.

Deliverable per format, in `docs/formats/FORMAT-<name>.md` with
`Status: researched` (or `identified`, see below):

- **Sources**, including whether Netron has a reader (`source/<format>.js`)
  and/or bundled schema, with access dates.
- **Schema availability**: official / unofficial / none; form (`.proto`,
  `.fbs`, `.xsd`, ...); license; whether it can be shipped (§2, item 4).
- **Family**: the closest row of the §4 catalog and the existing parser to
  copy.
- **Identification candidates**: magic/signature, extensions, the
  first/last 4 KiB checks to try, formats it could be confused with.
- **Versions** known from sources.
- **Samples**: where public samples are (URL or local path), size, license,
  and the producer tool that can generate small ones. Do not download large
  samples in this pass.
- **Blockers**: encrypted/device-locked, missing container
  (create/update the `pparse-cont:` task as in §3), needed toolchain, missing
  companion files.
- **Priority note** (below).

"File map" and "Structures" are optional in this pass: fill them only with
what a source states, marked unconfirmed.

**Optional fingerprint check.** If a sample is already local (or small and
freely downloadable), read only its first and last 4 KiB to confirm the
magic/identification candidates (no full Phase B). On success, set
`Status: identified` and record the check in "Inferences" with its evidence
level; on mismatch, record that as a negative finding and keep
`Status: researched`.

**Priority note on the task.** Append one note to the format's Beads issue
(`bd update <issue-id> --append-notes "..."`), starting with a fixed
first line so all tasks can be compared with one search:

```
Phase A: status=<researched|identified> schema=<official|unofficial|none> netron=<yes|no> samples=<local|public|none> blockers=<none|encrypted|container:<x>|toolchain:<y>|...> family=<catalog row> effort=<S|M|L>
<2-3 lines: why this priority, what Phase B should check first>
```

`effort` is a rough guess for Phases B-E: S = schema-driven or tiny layout,
M = hand-written layout with good sources, L = proprietary/undocumented or
blocked.

## 3. Phase B - Byte-level investigation

Work on real samples. Prefer tiny samples first (smallest model the producer
can emit, then diff against a slightly different one). Cover at least one
sample per known format version.

### Evidence ladder (strongest first)

| Level | Evidence | Example |
| --- | --- | --- |
| E5 | Published schema / spec parses the data with all lengths consistent | protobuf descriptor decodes ModelDef cleanly |
| E4 | Self-describing structure: size/offset/count fields whose spans tile the file or a region with no gaps/overlap | om partition table: offset+size of each partition |
| E3 | Redundancy: checksum matches, same value appears in two places, count field equals number of entries found, alignment predicts the next section start | CRC32 over header; `tensor_count == len(tensor_infos)` |
| E2 | Differential: changing one input option changes exactly one field across two builds | shape 1x3x224x224 -> 1x3x640x640 changes four u32s |
| E1 | Plausibility: value in expected range, ASCII strings, aligned offsets, monotonic tables | looks like a pointer table |
| E0 | Guess | - |

Rules: a layout claim needs E3+ to be coded as fact (§1.4), E2 for a "named
field" whose extent is otherwise proven, E1 only as a probe weak signal.
Record the level next to every claim.

### Technique checklist

- **Header first**, in two windows:
  - *Fingerprinting*: the first 4 KiB (one memory page, cheap to map) and
    last 4 KiB - footers, trailers, appended zips, central directories. This
    is the budget for identification heuristics and `probe()`.
  - *Header investigation*: widen to 64 KiB or more (`PROBE_HEAD` is 64 KiB;
    go further when headers, partition tables or KV tables are larger).

  Look for magic (at 0, at 4 for flatbuffers file identifiers, at EOF),
  version, endianness, size/count fields.
- **Versions**: find the version field early and compare samples across
  versions; note which fields appear, move or change width per version.
- **Self-description**: find u32/u64 values equal to file size, to size minus
  header, to a later offset. These are the partition/section tables.
- **Entropy map**: split the file in blocks (e.g. 4 KiB), compute entropy and
  zero-fraction. High entropy = compressed/encrypted/weights; low = tables;
  zeros = padding/alignment. Weights often show as regular float distributions
  (check byte histograms per stride 2/4). Runtime/compiled artifacts may also
  hold **CPU/GPU/NPU instructions**: each ISA has its own entropy profile
  (fixed-width encodings, opcode and register-field regularities), and when
  weights are fused into the instruction stream (immediates, constant pools)
  the regions blend. Do not read "medium entropy" as "weights"; check for
  instruction-word periodicity (stride 4/8/16) and for ISA headers or kernel
  tables before classifying a region.
- **Strings**: extract ASCII/UTF-8/UTF-16 runs with offsets; tensor/op names
  and producer strings anchor the metadata tables.
- **Known containers**: protobuf (decode wire format blindly with a generic
  decoder first, then attach a schema), flatbuffers (root offset at 0, vtable
  walk, optional 4-byte file identifier at 4), JSON headers, zip (pytorch,
  keras, `.nemo`), tar, pickle streams (pytorch legacy), msgpack, CBOR, TLV,
  chunked IFF/RIFF-like, GGUF-style KV tables.
- **Embedded known formats**: compiled artifacts often carry whole files of
  other formats inside them - ELF objects, CUBIN or PTX text (TensorRT), TBE
  kernel binaries (OM), zip, JSON, protobuf blobs. Search for their
  signatures (`\x7fELF`, `PK\x03\x04`, `.version`/`.target` PTX text, ...)
  and confirm their extent with the embedded format's own header. In the
  parser they become **child extractions** handed to the scanner (as
  archives do), not structures described inside this format's parser.
- **New container types**: some containers have no pparse parser yet (e.g.
  HDF5/H5 for Keras). For each newly identified container type, create a
  Beads task titled exactly `pparse-cont: <container-name>`. Search with
  `bd search "pparse-cont: <container-name>"` first. If it already exists,
  record the new format and reason with `bd update <container-id> --append-notes`.
  Otherwise use `bd create "pparse-cont: <container-name>" --type task --labels pparse --parent yannt-5bv --description "<format and reason>"`.
  Link a blocking dependency with `bd dep add <format-id> <container-id>`
  when the container blocks completion. Record it in the FORMAT doc and
  continue parsing as far as possible without it (identify, opaque region).
  Plan the container implementation when taking up its issue.
- **Multi-file and sharded models**: tensors or graph may live in companion
  files - ONNX `external_data` / `.onnx_data`, safetensors
  `model.safetensors.index.json` shards, gguf split files, OpenVINO
  `.xml` + `.bin`, TF SavedModel `variables/`, Paddle `.pdmodel` +
  `.pdiparams`. Record in the FORMAT doc how the reference is encoded (path,
  offset, length, checksum) and how the companion is found (relative path,
  naming pattern). See §8.5 for how tensor data refers to it.
- **Encrypted or device-locked artifacts**: some formats encrypt partitions
  or the whole payload (some RKNN and OM variants), or are bound to a device
  and runtime version (TensorRT engines). Identify the format, map the
  clear-text header and partition table, mark encrypted regions as opaque
  with the evidence (entropy, flags, key-id fields), and stop there. Never
  attempt key recovery or cracking. Decrypt only when the key is in the file
  or publicly documented, through the codec layer (§1.5); record the case on
  `yannt-aia` (`pparse decryption`).
- **Tensor data**: find the weights region, then confirm element count x dtype
  size equals a region length. Distinguish packed/quantized layouts (block
  quant, group quant, int4 packing, per-channel scales) by length arithmetic.
- **Graph**: look for repeated record shapes with name strings, op enum values
  and index lists. Edges are almost always *indices* (into a tensor table) or
  *names* (matching tensor names). Verify by checking every index is in range
  and every name resolves.
- **Alignment holes**: formats that get memory-mapped start sections and
  partitions on 0x10, 0x100 or 0x1000 boundaries and leave holes (zeros or
  `0xFF`) between the end of one section and the start of the next. When a
  gap between two known regions is all one fill byte and ends at an aligned
  offset, record it as a named `padding` region (with the alignment and
  fill value) rather than as unknown data; the alignment also predicts where
  the next section starts (E3 evidence). A gap that is *not* uniform fill is
  unparsed data - keep it opaque. Record alignment (16/32/64/...) and what it
  is relative to (file start vs. region start).
- **Offset bases**: offsets are often relative to a region, not the file;
  and the file may sit inside another extraction (tar member, zip entry,
  slice) - always compute from the extraction start (`source_window(...)`),
  as om and gguf do.
- **Differential builds**: use the producer tool to emit variants (changed
  shape, dtype, op count, output name) and diff.
- **Endianness and widths**: confirm per field; formats mix (e.g. big-endian
  headers with little-endian payloads).
- Record **negative findings** too ("bytes 0x40-0x80 are zero in all 6 samples").

Tooling (outside pparse, in the scratchpad): `xxd`, `strings -t d`,
`binwalk -E`, `python -I` throw-away scripts, `pparse ident`, `pparse scan`.
Untrusted sample files go in their own empty directory; read them with
`python -I`.

**Docker** is also available for toolchains: vendor converters and SDK images
(e.g. CANN's `atc`, MindSpore, OpenVINO, TensorRT/CUDA images) can produce
samples and provide binutils such as `objdump`/`readelf` that help analyse
runtime model files containing machine code. Pull CPU-only images where a
choice exists. When a container reads an untrusted sample, run it with no
network (`--network none`) and mount a copy of the sample read-only. If a
needed toolchain cannot be obtained automatically through docker (licensed
or login-gated SDK, hardware-specific tools), do not stall: add the request
(tool, why, which format) to the format's Beads issue with `bd update <issue-id> --append-notes` and continue with what is available.

### Ending a session

Research and investigation often span several sessions. Before stopping,
update the FORMAT doc's "Open questions / next session" section: what was
just tried, what it showed, and the next experiment to run. The next session
starts from there.

## 4. Format catalog (starting points, not facts - verify per sample)

Use as a hint for which family a new format likely belongs to; the closest
existing pparse parser is usually the best template.

| Family | Identification hint | Existing pparse parser to copy |
| --- | --- | --- |
| Length-prefixed JSON header + raw data | u64 length then `{` | `lazy/safetensors` |
| Magic + KV metadata + tensor-info table + aligned data | ASCII magic at 0 | `lazy/gguf` (see its pitfalls below) |
| Protobuf graph (+ weights inside or beside) | no magic; extension + first field tags | `lazy/protobuf` (ONNX), om's ModelDef |
| FlatBuffers | u32 root offset, file identifier at 4 (`TFL3`) | `lazy/flatbuffers` (TFLite, MNN, RKNN schemas) |
| Zip of pickles + `data/<n>` blobs | `PK`, member `data.pkl` | `lazy/pytorch`, `lazy/zip`, `lazy/pickle` |
| Partitioned proprietary container | magic + header + partition table | `lazy/om` |
| Compressed/archived wrapper | known compressor magic | `lazy/gzip`, `xz`, `bzip2`, `tar`, `sevenzip` |
| Companion-file sets (`.xml`+`.bin`, `.json`+`.safetensors`) | claim by name | scanner `Claim` (`lib/identify.py`) |

Formats listed in `docs/notes/parsers/parsers.md` as of interest: PyTorch,
TensorFlow SavedModel/Keras/H5, ONNX, MindSpore ckpt/MindIR, Paddle, TFLite,
TensorRT engine/plan, OpenVINO IR, CoreML, SNPE DLC, PaddleLite `.nb`, Huawei
OM, Cambricon, RKNN, MNN. Some capture a full model (graph + weights), others
are inference-only compiled artifacts - treat compiled artifacts as
"partitioned container + maybe-opaque kernels"; getting tensors and the
graph IR out of them is the valuable part.

**Non-model artifacts** (tokenizers, vocabularies, configs, dataset shards):
usually JSON, protobuf (sentencepiece `.model`), msgpack, or Arrow/Parquet.
The same process applies with a shorter ladder: identify, then parse the
structure and provenance metadata; there is no tensor or graph tier unless
the artifact embeds one (e.g. embedding tables). Do not try to interpret
vocabularies or records beyond naming their fields.

## 5. Using upstream frameworks as an oracle (optional, out-of-tree)

When reading bytes alone is slow, a framework can tell you the *truth* for a
sample, so that pparse's output can be checked against it.

- Keep oracle scripts **out of the pparse package**, under
  `tests/labs/<format>/` or the scratchpad. They are never imported by pparse
  or by the unit tests.
- Typical oracle outputs: tensor names/shapes/dtypes, op list, graph edges, a
  few tensor values (hash of bytes), metadata dict. Save as JSON next to the
  sample (`<sample>.oracle.json`) - this is the *expected output* for a
  pparse comparison test.
- Producing samples: use the framework/converter to create small, controlled
  samples (e.g. a 2-layer model, then add one op) so that differential
  analysis (E2) is cheap. Example flow already in the notes: `atc` converts
  ONNX to OM; `flatc --json` with a schema dumps TFLite/MNN for comparison.
- Compare oracle vs. pparse in a test that skips when the oracle JSON is
  absent; never when the framework is.
- Record in the FORMAT doc: which tool/version produced the sample and the
  command line.
- Do not add the framework to `pyproject.toml` dependencies of pparse.
  Dev/lab-only requirements go in the lab's own README.

## 6. Phase C - `FORMAT-<name>.md`

Write it in `docs/formats/` as soon as anything deterministic is known;
update as knowledge grows. This is the input to the implementation plan
(§7). Template:

```markdown
# FORMAT: <name>

Status: <researched | identified | tensors | graph | metadata | complete>   Updated: <date>
(researched = from sources only, nothing confirmed on bytes)
Blocked: <none | encrypted | missing companion | needs pparse-cont: X | needs toolchain Y>
Producer(s): <tools + versions>        Extensions: <.x>        Beads: <issue-id>

## Sources
| Source | Kind (official / RE / folklore) | Covers | Notes |

## Versions
| Format version | Producer versions | Differences from previous | Samples |

## Samples
| File | sha256 | Size | Version | Source | License | Produced by (tool + command) |

## Schema and family
- Schema: <official | unofficial | none>, form, license, shippable?
- Netron reader: <yes (file) | no>
- Family (§4 catalog) and parser to copy: <...>

## Identification
- Magic / signature: <bytes @ offset>  (E-level)
- Cheap structural checks (<=4 KiB head, optional tail): <fields and the arithmetic that must hold>
- Distinguish from: <similar formats and the discriminating byte>
- Probe design: Rank.<MAGIC|STRUCTURE|EXTENSION>, weak signals: <list>

## File map
Table of regions in file order. Every byte of the sample must appear here:
unknown regions as `opaque`, uniform fill between sections as `padding`,
embedded files as `embedded:<format>`, encrypted regions as `encrypted`.
| Offset | Length | Name | Type/Encoding | Evidence | Parsed? |

## Structures
For each structure: field table (offset-in-struct, width, endianness,
name, meaning-if-known, evidence level, versions) and how its size/extent is determined.

## Tensors
- Where metadata lives; fields: name, dtype, shape, layout, quantization params.
- Where data lives (this file or a companion); how offset+length are computed;
  alignment; base of offsets.
- dtype mapping to registry dtype names (F32, F16, BF16, I8, ... see the dtype
  registry, Beads design record `pparse-dtypes`).
- Packed/quantized layouts and how to compute byte length.

## Graph
- Node record: op type id -> op name table, attributes encoding.
- Edge encoding: indices vs. names, ordered inputs/outputs, constants/initializers.
- Graph inputs/outputs, subgraphs, control flow.

## Provenance metadata
Producer/version/build/target strings and where they live.

## Companion files and dependencies
Companion files (how referenced, how found); containers without a pparse
parser (`pparse-cont:` tasks); embedded formats.

## Schemas
Shipped schema files (path under data/), how generated, upstream version.

## Inferences
Each: claim, evidence (level E1-E5), counter-evidence checked.

## Open questions / next session
Regions or fields still opaque; what was last tried and what it showed; the
next experiment to run.

## Test vectors
Per sample: key offsets, expected tensor count, expected op count, coverage %.
```

## 7. Phase D - Implementation plan in the Beads issue

The Design field of the format's Beads issue holds the plan of record.
Run `bd` from the repository root and follow the active profile in `AGENTS.md`.

- **Write**: draft the plan in a scratch file, then save it with
  `bd update <issue-id> --design-file /path/to/plan.md`. This preserves
  newlines and replaces the Design field. When revising, start with the
  existing design from `bd show <issue-id> --json`.
- **Reference the evidence**: link to `docs/formats/FORMAT-<name>.md` and
  keep the plan focused on phase steps, exit criteria and constants the
  implementer needs.
- **Acceptance criteria**: include the phase exit criteria and applicable
  §10 items, one Markdown checklist item per line. Save the full list with
  `bd update <issue-id> --acceptance "$criteria"`, where `criteria` holds
  the multiline checklist.
- **Review**: if the plan carries an architecture or workflow decision (new
  shared library code or a deviation from a shared design record), present
  it to the user and wait for approval before implementing.
- **Split** large phases with `bd create ... --parent <issue-id>`. Give
  each subtask its own plan and link dependencies with `bd dep add`.
- **During and after**: record progress and deviations with
  `bd update <issue-id> --append-notes` and questions with
  `bd comments add <issue-id> "<question>"`. Verify each acceptance item
  against tests or other evidence before checking it. Record the validation
  and any follow-up issue IDs in the notes, then close completed work with
  `bd close <issue-id> --reason "<summary>"`.

Plan contents follow the shape of the older file plans in `docs/plans/done/`
(`PLAN-7z.md` is the fullest example): depends-on, model/effort table (§0),
purpose, constraints, a link to the FORMAT doc, phases with exit criteria,
fixtures, tests. Deviations go in the task's notes. Phases, in the same
priority order as §1.1:

1. **Identify**: `probe()` + `ParserInfo`; test against positive samples and
   against every other registered format's samples (no false positives).
2. **Skeleton + file map**: header and region table as nodes; unparsed regions
   as opaque, length-bounded, unloaded nodes; embedded formats as child
   extractions. Hostile-input and partial/truncated tests.
3. **Tensors**: metadata nodes + on-demand data nodes (including companion
   files); view `Tensor`.
4. **Graph**: ops, attributes, edges; Graph view (§8.6).
5. **Provenance metadata**.
6. **Fill remaining regions** until the coverage target in the plan is met.
7. **Views, CLI, XML round trip, audit** per the manual's checklist.

Every phase ends with a green test run, an updated FORMAT doc (the FORMAT
doc and the code must not disagree) and a progress note on the task
(`bd update <issue-id> --append-notes`).

## 8. Phase E - Implementation recipe

Follow `docs/manual/2-writing-a-parser.md`. Format-specific guidance drawn
from the existing parsers:

### 8.1 Identification (`probe`, `ParserInfo`, `Rank`)

`lib/identify.py`: `probe(ProbeInput) -> Optional[Match]` sees a bounded
sample (`head` up to 64 KiB, optional `tail`, `size`, `suffix`, optional
`read_at`).

| Rank | Use when | Existing example |
| --- | --- | --- |
| `STRUCTURE` | signature **plus** a structural check that other formats would fail | safetensors (`u64` length fits file size and is followed by `{`), TFLite (`TFL3` at 4), pytorch (zip with `data.pkl`) |
| `MAGIC` | fixed signature, or extension plus a plausibility check | om (`IMOD`), ONNX (`.onnx` + first field tag), MNN (`.mnn` + plausible root offset) |
| `EXTENSION` | name only | all fallbacks |

- Weak signals are allowed: return a lower rank rather than `None`; ties at the
  same rank produce several results, which is by design.
- Put the format version in `Match.reason` when the probe can read it
  (`"magic GGUF v3"`).
- Use `supersedes` when your format is a specialization of a generic one
  (pytorch supersedes zip).
- Use `Match.options` to select schemas/options (`ONNX_OPTIONS`,
  `TFLITE_OPTIONS`).
- `partial_ok=True` only if children can stay unloaded without breaking the
  parent (length-delimited / table-driven); sequential formats need children
  parsed to find the next one. Set `expansion` for formats that build a big
  in-memory tree, and a `LoadPolicy` sized to the format.
- Use a `claim` function for companion-file sets (§8.5).
- Keep `match_magic`/`match_extension` on the Parser consistent with `probe`
  (om's `match_magic` currently returns `False` while its probe uses `IMOD`:
  fix such mismatches when touching a parser).

### 8.2 Package layout

`lazy/<format>/{__init__,state,node,meta}.py`; `meta.py` holds magic numbers,
enums, version tables and block-size tables (gguf `GgmlType`, om
`Partition`). Register in `lib/registry.py::BUILTIN_PARSER_MODULES`; add
`view/<format>.py` and a `VIEWS` entry in `cli/formats.py`.

### 8.3 State design - one structure, one state

- A state parses **one structure**; loops over records become a state that
  creates one child node per record (`parser.new_node(..., queue=True)`) or a
  state that re-enters itself (`return pparse.AGAIN`) after consuming exactly
  one record. Never loop over thousands of records inside one `parse_data`:
  a truncated file would raise `EndOfDataException` half-way and the state
  cannot resume (the original gguf parser did this; its own dev notes flag
  it).
- Read a whole field (length + body) with one helper call before mutating
  state (`ctx.read_exact`, `ctx.unpack`, `ctx.read_u32`...).
- Table-driven formats (om, flatbuffers, safetensors): parse the table, then
  create **unloaded** nodes pointing at the (offset, length) of each region;
  they parse or read on access (`ctx.read(ctx.left())` in a tensor-data state).
- Offsets relative to a region/file: compute from the extraction start using
  `source_window(parser.source())[1]` (om, gguf), never from absolute 0.
- Nested formats of the same family: create the nested parser over a
  `pparse.Range` of the region (om: protobuf over the ModelDef partition;
  safetensors: JSON header) and append its root to `ctx._descendants`.
  Embedded *foreign* files (ELF, CUBIN, zip, ...) become child extractions
  so the scanner identifies and parses them.
- Version differences are branches inside a state or separate states chosen
  from the version field; an unknown version parses what is common and
  leaves the rest opaque rather than failing.
- Do not hard-code assumptions silently. Where a constant is inferred (om's
  `0x100` file header, `0x80` ModelDef header), name it in `meta.py` with a
  comment pointing at the FORMAT doc entry and its evidence level.
- Raise `UnsupportedFormatException` for bad magic/impossible values; keep
  the result so far (a partial tree still has value).

**Hostile input.** Before acting on a value read from the file:

- **Counts**: check `count x minimum_record_size <= bytes remaining` (in the
  extraction, when its size is known) before creating nodes or lists. A u64
  `tensor_count` of 2^40 must not create 2^40 nodes.
- **Lengths**: a length must fit in the remaining bytes of its enclosing
  region; never allocate from a length alone (read through the context
  helpers, which bound the read).
- **Offsets**: an offset must land inside the extraction (or the declared
  region) and, where the format says so, not overlap another region.
- **Cycles and depth**: offset graphs (flatbuffer tables/vtables, linked
  partitions, nested messages) can point back at themselves; track visited
  offsets or cap the depth.
- **Arithmetic**: compute products (`elements x dtype size`, block counts)
  with Python ints and compare to the region length; treat a mismatch as
  evidence, not as something to trust.

An impossible value raises `UnsupportedFormatException` (data is not this
format) or, inside an otherwise valid file, marks that structure opaque with
the reason.

### 8.4 Schema-driven parts

- The schema source (`.proto`, `.fbs`) is the editable truth and stays in
  the package; derived forms (descriptor set, JSON) are built from it (at
  build time or runtime) and are used as **data** by pparse's generic
  protobuf/flatbuffers states - never as generated parser code (see §2,
  item 4).
- **Protobuf**: keep the `.proto` in `data/proto/`; the compiled descriptor
  set (`*.pb`, from `protoc --descriptor_set_out`) is derived from it. Select
  with `configure_pparser(init_msgtype=".pkg.Msg", pkg_namespace=..., relative_path=...)`.
  Large `bytes` fields stay unloaded (`defer_bytes`).
- **FlatBuffers**: keep `schema.fbs` in `data/fbs/<name>/` with the JSON
  rendering of the compiled schema beside it; `flatc --binary --schema` /
  `--json --schema` derive it (see `docs/notes/flatbuffer-notes.md`). Compiler
  and bindings are dev-time tools only. Keep the script/command that
  regenerates the derived file next to it (`build.sh` in `data/fbs/rknn/` is
  the pattern).
- **No schema available**: write the layout by hand from the FORMAT doc, with
  named fields and opaque regions; if the payload is protobuf/flatbuffers
  without a schema, a *schemaless* generic walk (field numbers/wire types,
  vtable slots) is a valid E1-E2 starting point and gives provisional field
  names like `field_7`.

### 8.5 Tensors

- Produce one node per tensor with value keys: `name`, `type` (dtype name
  from the shared dtype registry - the Beads design record `pparse-dtypes`; add missing
  types there, not per parser), `shape`, `elem_count`, plus format-specific
  fields (strides, layout, quantization, `offset`, `nbytes`).
- `data` is an unloaded node covering exactly `[offset, offset+nbytes)`.
  Compute `nbytes` from dtype/shape (or block tables for quantized types); if
  it can't be computed, leave `nbytes=None` and do not guess (gguf pattern).
- **Data in a companion file**: record `data_file` (the reference as stored),
  `offset` and `nbytes`; the data node reads from the companion extraction
  found through the scanner's claim/group. If the companion is absent, the
  tensor metadata still parses and `data` is a `missing companion` marker
  (reference, offset, length) - never an error that loses the metadata.
- When two sources disagree (declared length vs. computed), keep both and flag.
- Conversion to numpy belongs in the `view` layer, not the parser.
- Do not deduplicate shared storage silently; record aliasing (pytorch
  storages shared by views).

### 8.6 Graph

- Op node: `index`, `name`, `op_type` (string, plus raw id when there is an
  enum), `inputs`/`outputs` as lists of tensor refs (index and name),
  `attributes` as a dict of parsed values, unknown attributes as raw bytes
  with offsets.
- Keep the graph in the parse tree as nodes; **derive** an edge list in the
  view through the shared Graph view interface (Beads design record `pparse-graph`), so
  every format produces the same nodes/edges output
  (`producer -> tensor -> consumer`). Verify with consistency checks (every
  index in range, every consumed tensor has a producer or is an
  initializer/input).
- Subgraphs/functions/control flow as nested nodes. Never flatten silently.
- If the graph is a Python object stream (pickle, `nn.Module` state), extract
  the module tree and parameter names statically (as `lazy/pytorch` does with
  `_modules` / `_parameters`); never execute pickled code.

### 8.7 Provenance metadata

Collect strings/fields about producer, framework version, converter command
line, SoC/target, opset/schema version, format version, creation time,
license, author into a `metadata` map in the root value. Keep raw and decoded
forms when decoding is a guess.

### 8.8 Opaque regions, padding and coverage

Represent unparsed, padding, encrypted and missing-companion regions with the
shared region shape and compute coverage with the shared helper (Beads design record
`pparse-regions`). Until that exists, use a
map node with `kind` (`opaque` | `padding` | `encrypted` | `missing`),
`name`, `offset`, `length`, `evidence`, and keep the bytes unloaded.

### 8.9 Testing

- Small generated sample in `tests/unit` (a fixture writer if the format is
  simple; otherwise a tiny real sample with its license noted).
- Positive probe + no-false-positive tests over all fixtures.
- Truncation tests: for several cut points, the parse yields a partial tree
  and does not raise; adding the missing bytes and resuming completes it.
- Hostile-input tests: huge counts, lengths past the end, offsets outside the
  file, self-referencing offsets. Each must finish quickly with bounded
  memory and a partial tree or `UnsupportedFormatException`.
- Companion-file tests: present, and absent (metadata still parses).
- Oracle comparison tests (optional, skip when oracle JSON absent).
- `pparse.lib.audit.audit(extraction)` clean; XML round trip
  (`tests/unit/test_xml_parsers.py`).
- Coverage report: percentage of file bytes in known (non-opaque) nodes; put
  the number in the FORMAT doc's test vectors.
- Large real models live under `tests/data/models` or the labs directory; do
  not commit new large samples without asking the user.

## 9. Known pitfalls in existing parsers (do not repeat)

- **gguf** (`lazy/gguf`, marked `UNTESTED`): tensor-info and metadata loops
  run inside one state (not resumable), typos (`Ggug.VT_STRUCT`, `n_blocks`),
  and the data region start is computed inline. Treat as a layout reference,
  not as a template for state structure.
- **om**: the file/ModelDef header sizes are assumed constants; the partition
  table creates `partition_count` nodes from an untrusted u64 count with no
  check against the bytes available; the `FLOWDEF`/`WEIGHTDEF`/`TASKDEF`
  partitions are recorded but not parsed; `match_magic` is stubbed. Good model
  of "partition table -> unloaded partitions"; the remaining partitions
  (weights, tasks, flow) are the next work items.
- **pytorch**: parameters are extracted from `_modules` by convention and the
  zip data is read via in-memory buffers; failing for some checkpoint shapes
  (dict instead of ReduceCall). Plan for multiple layouts of the same format
  family.
- **pickle-based formats** execute nothing; never `pickle.load` a sample.

## 10. Definition of done (per format)

- [ ] `docs/formats/FORMAT-<name>.md` exists, lists sources, versions,
      samples, file map, evidence levels, open questions.
- [ ] Probe has tests, correct rank, reports the version when readable, no
      false positives on other formats.
- [ ] Tensors: all tensors found with name/dtype/shape; data nodes load on
      demand (including from companion files) and match oracle hashes where
      an oracle exists.
- [ ] Graph: nodes, attributes, edges, I/O; consistency checks pass; output
      through the shared Graph view.
- [ ] Provenance metadata captured.
- [ ] Remaining regions are opaque/padding/encrypted regions with offsets and
      lengths; embedded formats are child extractions; coverage % recorded.
- [ ] Hostile-input, truncation/resume, audit and XML round-trip tests pass.
- [ ] View + CLI command; manual/notes updated.
- [ ] No new runtime dependency on frameworks; oracle scripts live outside
      the package; no sample left the machine.
- [ ] Every missing container type has a `pparse-cont: <container-name>`
      Beads issue, and any toolchain request that docker couldn't satisfy is
      recorded on the format's issue.
- [ ] The format's Beads issue holds the Design plan, progress notes,
      deviations and verification evidence. Applicable acceptance criteria
      are checked and completed work is closed through `bd`.

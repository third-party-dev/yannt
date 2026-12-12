"""Export assembled pages as inputs for a Starlight content collection."""

import re
import json
import shutil
from collections import defaultdict
from html import escape
from pathlib import Path

import yaml

from assemble import nested_toc_html, retarget, serialize, toc_entries, toc_tree


SLUG = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")


class Routes:
    def __init__(self, prefix, base, parts, trailing_slash="never"):
        self.prefix = prefix.strip("/")
        base = base.strip("/")
        if not all(SLUG.fullmatch(segment) for segment in self.prefix.split("/")):
            raise ValueError("--astro-prefix must be a path of lowercase slugs, such as docs/manual")
        if base and not all(SLUG.fullmatch(segment) for segment in base.split("/")):
            raise ValueError("--astro-base must be a path of lowercase slugs, such as /project")

        ids = [part["id"] for part in parts if not part.get("targets") or {"web", "astro"}.intersection(part["targets"])]
        if any(not isinstance(pid, str) or not SLUG.fullmatch(pid) or pid == "index" for pid in ids):
            raise ValueError("Astro part IDs must be lowercase slugs other than 'index'")
        if len(ids) != len(set(ids)):
            raise ValueError("Astro part IDs must be unique")
        self.url = "/" + "/".join(filter(None, (base, self.prefix))) + "/"
        self.suffix = "/" if trailing_slash == "always" else ""


def frontmatter(**values):
    return "---\n" + yaml.safe_dump(values, allow_unicode=True, sort_keys=False) + "---\n"


def landing_toc(book, routes):
    by_part = defaultdict(list)
    for entry in toc_entries(book):
        by_part[entry["part"]].append(entry)

    entries = []
    page_starts = set()
    for part in book.parts:
        headings = by_part[part.id] or [{"id": part.id, "part": part.id, "title": part.title,
                                         "num": "", "book_level": 1}]
        page_starts.add(headings[0]["id"])
        entries.extend(headings)

    def href(entry):
        page = f"{routes.url}{entry['part']}{routes.suffix}"
        return page if entry["id"] in page_starts else f"{page}#{entry['id']}"

    return nested_toc_html(toc_tree(entries, href), tag="ul")


def embed_fragment(name):
    return (
        "\nimport PipelineContent from './_pipeline/PipelineContent.astro';\n"
        f"import html from './_pipeline/{name}.html?raw';\n"
        "\n<PipelineContent html={html} />\n"
    )


def render(book, root, out, routes):
    export = Path(out) / "astro"
    if export.exists():
        shutil.rmtree(export)
    pages = export / "src/content/docs" / routes.prefix
    fragments = pages / "_pipeline"
    assets = fragments / "assets"
    for directory in (pages, fragments, assets):
        directory.mkdir(parents=True)
    shutil.copyfile(Path(root) / "templates/PipelineContent.astro", fragments / "PipelineContent.astro")
    shutil.copyfile(Path(root) / "templates/pipeline-toc.ts", fragments / "toc.ts")
    headings = {
        f"{routes.prefix}/{part.id}.mdx": [
            {"depth": heading["level"], "slug": heading["id"], "text": heading["title"]}
            for heading in book.outline if heading["part"] == part.id and not heading["skip"]
        ]
        for part in book.parts
    }
    (fragments / "headings.json").write_text(json.dumps(headings, ensure_ascii=False), encoding="utf-8")
    source_files = {
        routes.url + part.id: {
            "path": part.spec["source_path"],
            "index": routes.url + part.spec["source_index"],
        }
        for part in book.parts if "source_path" in part.spec
    }
    (fragments / "source-files.json").write_text(json.dumps(source_files, ensure_ascii=False), encoding="utf-8")
    api_pages = {
        routes.url + part.id: routes.url + part.spec["api_parent"]
        for part in book.parts if part.spec.get("api_parent")
    }
    (fragments / "api-pages.json").write_text(json.dumps(api_pages, ensure_ascii=False), encoding="utf-8")
    for name, source in book.assets.items():
        shutil.copyfile(source, assets / name)

    for order, part in enumerate(book.parts, 1):
        retarget(part.root, book, routes.suffix, part.id, prefix=routes.url)
        (fragments / f"{part.id}.html").write_text(serialize(part.root) + "\n", encoding="utf-8")

        page = frontmatter(title=part.title, sidebar={"order": order}, tableOfContents={
            "minHeadingLevel": 1,
            "maxHeadingLevel": max(2 if part.kind == "api-page" else 1, min(6, book.meta.get("toc_depth", 2))),
        })
        (pages / f"{part.id}.mdx").write_text(page + embed_fragment(part.id), encoding="utf-8")

    index = frontmatter(title=book.meta["title"], slug=routes.prefix, sidebar={"order": 0})
    intro = ""
    if subtitle := book.meta.get("subtitle"):
        intro = f"<p>{escape(subtitle)}</p>\n"
    (fragments / "index.html").write_text(intro + landing_toc(book, routes) + "\n", encoding="utf-8")
    (pages / "index.mdx").write_text(index + embed_fragment("index"), encoding="utf-8")
    print(f"astro -> {export} ({routes.url})")

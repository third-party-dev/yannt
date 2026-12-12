#!/usr/bin/env python3
"""Build documentation in one or more formats from an ordered manifest."""

import argparse
from pathlib import Path

import assemble
import plain
import render_astro
import render_epub
import render_info
import render_man
import render_pdf
import render_web
import split_listings


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--manifest", default="manifest.yml")
    parser.add_argument("--targets", default="pdf,epub,web")
    parser.add_argument("--root", default=".")
    parser.add_argument("--build", default="build")
    parser.add_argument("--out", default="out")
    parser.add_argument("--astro-prefix", default="manual", help="Starlight content path for the export")
    parser.add_argument("--astro-base", default="/", help="Astro site's configured base URL path")
    parser.add_argument("--astro-trailing-slash", choices=("never", "always"), default="never",
                        help="Match Astro trailingSlash (default: never)")
    args = parser.parse_args()
    root = Path(args.root).resolve()
    manifest_path = (root / args.manifest).resolve()
    build, out = root / args.build, root / args.out
    try:
        manifest = assemble.load_manifest(manifest_path)
        prepared = assemble.prepare(manifest, manifest_path.parent)
        build.mkdir(parents=True, exist_ok=True)
        for target in filter(None, args.targets.split(",")):
            renderers = {"pdf": render_pdf, "epub": render_epub, "web": render_web,
                         "astro": render_astro, "man": render_man, "info": render_info}
            if target not in renderers:
                raise ValueError(f"unknown target {target!r}")
            split = split_listings.split if target in ("web", "astro") else None
            entries = plain.output_entries(manifest, target) if target in ("man", "info") else [None]
            for entry in entries:
                select = plain.selection(manifest, target, entry) if entry is not None else None
                book = assemble.assemble(manifest, target, manifest_path.parent, build,
                                         prepared=prepared, select=select, split=split)
                if assemble.ERRORS:
                    raise ValueError(f"{len(assemble.ERRORS)} problem(s) while assembling {target!r}")
                renderer = renderers[target]
                if target == "astro":
                    routes = render_astro.Routes(args.astro_prefix, args.astro_base,
                                                 [part.spec for part in book.parts],
                                                 trailing_slash=args.astro_trailing_slash)
                    renderer.render(book, root, out, routes)
                elif target in ("man", "info"):
                    renderer.render(book, out, entry)
                else:
                    renderer.render(book, root, str(build), out)
                if assemble.ERRORS:
                    raise ValueError(f"{len(assemble.ERRORS)} problem(s) while rendering {target!r}")
    except (ValueError, OSError) as exc:
        parser.exit(1, f"ERROR: {exc}\n")


if __name__ == "__main__":
    main()

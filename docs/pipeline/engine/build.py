#!/usr/bin/env python3
"""Build outputs from one manifest. Usage: build.py [--targets pdf,epub,web,astro]"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assemble, render_pdf, render_web, render_epub, render_man, render_astro
import split_listings

ap = argparse.ArgumentParser()
ap.add_argument("--manifest", default="manifest.yml")
ap.add_argument("--targets", default="pdf,epub,web")
ap.add_argument("--root", default=os.getcwd())
ap.add_argument("--build", default="build")
ap.add_argument("--out", default="out")
ap.add_argument("--astro-prefix", default="manual", help="Starlight content path for the export")
ap.add_argument("--astro-base", default="/", help="Astro site's configured base URL path")
ap.add_argument("--astro-trailing-slash", choices=("never", "always"), default="never",
                help="Match Astro trailingSlash (default: never)")
a = ap.parse_args()
root, build, out = a.root, os.path.join(a.root, a.build), os.path.join(a.root, a.out)
manifest = assemble.load_manifest(os.path.join(root, a.manifest))
os.makedirs(build, exist_ok=True)

for target in [t for t in a.targets.split(",") if t]:
    if target == "man":
        render_man.render(manifest, root, out); continue
    if target == "astro":
        try:
            astro_routes = render_astro.Routes(a.astro_prefix, a.astro_base, manifest["parts"],
                                             trailing_slash=a.astro_trailing_slash)
        except ValueError as exc:
            ap.error(str(exc))
    book = assemble.assemble(manifest, "web" if target == "astro" else target, root, build)
    if target in ("web", "astro"):
        split_listings.split(book)
    if assemble.ERRORS:
        sys.exit(f"{len(assemble.ERRORS)} problem(s) found while assembling '{target}'; not rendering")
    if target == "astro":
        render_astro.render(book, root, out, astro_routes)
    else:
        {"pdf": render_pdf, "epub": render_epub, "web": render_web}[target].render(book, root, build, out)
    if assemble.ERRORS:
        sys.exit(f"{len(assemble.ERRORS)} problem(s) found while rendering '{target}'")

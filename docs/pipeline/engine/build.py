#!/usr/bin/env python3
"""Build every output from one manifest.  usage: build.py [--targets pdf,epub,web]"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import assemble, render_pdf, render_web, render_epub, render_man

ap = argparse.ArgumentParser()
ap.add_argument("--manifest", default="manifest.yml")
ap.add_argument("--targets", default="pdf,epub,web")
ap.add_argument("--root", default=os.getcwd())
ap.add_argument("--build", default="build")
ap.add_argument("--out", default="out")
a = ap.parse_args()
root, build, out = a.root, os.path.join(a.root, a.build), os.path.join(a.root, a.out)
manifest = assemble.load_manifest(os.path.join(root, a.manifest))
os.makedirs(build, exist_ok=True)

for target in [t for t in a.targets.split(",") if t]:
    if target == "man":
        render_man.render(manifest, root, out); continue
    book = assemble.assemble(manifest, {"pdf": "pdf", "epub": "epub", "web": "web"}[target], root, build)
    if assemble.ERRORS:
        sys.exit(f"{len(assemble.ERRORS)} problem(s) found while assembling '{target}'; not rendering")
    {"pdf": render_pdf, "epub": render_epub, "web": render_web}[target].render(book, root, build, out)
    if assemble.ERRORS:
        sys.exit(f"{len(assemble.ERRORS)} problem(s) found while rendering '{target}'")

#!/usr/bin/env python3
"""Build search-index.js (definitions + files) from a gtags DB and htags FILEMAP.
usage: mkindex.py <FILEMAP> <html-dir>   (reads `global -x .` from stdin)"""
import json, sys, re
filemap, outdir = sys.argv[1], sys.argv[2]
fm = {}
for line in open(filemap, encoding="utf-8", errors="replace"):
    p, _, u = line.rstrip("\n").partition("\t")
    if u: fm[p] = u
idx, seen = [], set()
for p, u in fm.items():
    idx.append(["f", p.rsplit("/", 1)[-1], p, u])
for line in sys.stdin:
    m = re.match(r"(\S+)\s+(\d+)\s+(\S+)\s", line)
    if not m: continue
    name, ln, path = m.groups()
    path = re.sub(r"^(\./|\.\./)+(src/)?", "", path) if path not in fm else path
    u = fm.get(path)
    if not u or (name, path, ln) in seen: continue
    seen.add((name, path, ln))
    idx.append(["d", name, path, "%s#L%s" % (u, ln)])
with open(outdir + "/search-index.js", "w", encoding="utf-8") as f:
    f.write("window.XINDEX=" + json.dumps(idx, separators=(",", ":")) + ";")
print("search index: %d entries" % len(idx))

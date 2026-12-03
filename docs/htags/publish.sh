#!/bin/sh
# Paginate the htags output into PDF + EPUB (inside docker).
# Usage: [SCOPE=src/] [TITLE=..] [SUBTITLE=..] [PAPER=A4|Letter] ./publish.sh
# Requires ./run.sh to have produced out/html/HTML first.
set -e
cd "$(dirname "$0")"
[ -f out/html/HTML/FILEMAP ] || { echo "run ./run.sh first (no out/html/HTML found)" >&2; exit 1; }
docker build -q -t htags-publish -f Dockerfile.publish . >/dev/null
mkdir -p out/pub
docker run --rm \
  --user "$(id -u):$(id -g)" \
  -e SCOPE="${SCOPE:-src/}" \
  -e TITLE="${TITLE:-thirdparty_pparse}" \
  -e SUBTITLE="${SUBTITLE:-Annotated source reference}" \
  -e PAPER="${PAPER:-A4}" \
  -e HOME=/tmp \
  -v "$PWD/out/html/HTML":/in:ro \
  -v "$PWD/publish":/publish:ro \
  -v "$PWD/out/pub":/out \
  htags-publish
ls -lh out/pub

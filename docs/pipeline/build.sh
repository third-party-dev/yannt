#!/bin/sh
# Usage: ./build.sh [--targets pdf,epub,web,astro,man,info] [--manifest manifest.yml]
set -e
cd "$(dirname "$0")"
if [ "$#" -eq 0 ]; then
  set -- --targets web,astro,pdf,epub --astro-prefix docs/name-of-manual
fi
docker build -q -t docpipe -f Dockerfile . >/dev/null
mkdir -p build out
docker run --rm \
  --user "$(id -u):$(id -g)" \
  -e HOME=/tmp \
  -v "$(realpath ../../)":/work \
  --entrypoint python3 \
  docpipe \
  "/work/docs/pipeline/engine/build.py" \
    --root /work/docs/pipeline \
    "$@"

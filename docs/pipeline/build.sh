#!/bin/sh
# Usage: ./build.sh [--targets pdf,epub,web,astro] [--manifest manifest.yml]
set -e
cd "$(dirname "$0")"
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
    --manifest manifest.yml \
    --targets web,astro \
    --astro-prefix docs/name-of-manual

#!/bin/sh

SITE=/opt/ityssd/thirdparty-ws/yannt/cache/venv/yannt-docker-py3.9/lib/python3.9/site-packages   # adjust the version
mkdir -p out
docker run --rm \
  --user "$(id -u):$(id -g)" \
  -v "$SITE":/src:ro \
  -v "$PWD/out":/out \
  -v "$PWD/Doxyfile":/work/Doxyfile:ro \
  doxy /work/Doxyfile

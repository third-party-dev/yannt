#!/bin/sh

SITE=/opt/ityssd/thirdparty-ws/yannt/packages   # adjust the version
mkdir -p pkgs
docker run --rm \
  --user "$(id -u):$(id -g)" \
  -v "$SITE":/src:ro \
  -v "$PWD/pkgs":/out \
  -v "$PWD/Doxyfile":/work/Doxyfile:ro \
  doxy /work/Doxyfile

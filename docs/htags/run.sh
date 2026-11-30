SITE=/opt/ityssd/thirdparty-ws/yannt/packages
mkdir -p out/db out/html
docker run --rm \
  --user "$(id -u):$(id -g)" \
  -v "$SITE":/src:ro \
  -v "$PWD/out":/out \
  htags sh -c '
    gtags /out/db &&
    htags -d /out/db --alphabet --line-number --symbol --title "venv" /out/html
  '
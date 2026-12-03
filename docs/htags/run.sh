#!/bin/sh
# Usage: ./run.sh [source-dir] [title]
set -e
cd "$(dirname "$0")"
SITE=${1:-/opt/ityssd/thirdparty-ws/yannt/packages/thirdparty_pparse}
TITLE=${2:-thirdparty_pparse}
rm -rf out/db out/html
mkdir -p out/db out/html
docker run --rm \
  --user "$(id -u):$(id -g)" \
  -e TITLE="$TITLE" \
  -v "$SITE":/src:ro \
  -v "$PWD/out":/out \
  -v "$PWD/assets":/assets:ro \
  htags sh -ec '
    gtags /out/db
    htags -d /out/db --alphabet --line-number --symbol --tabs 4 \
          --fixed-guide --auto-completion --table-flist \
          --html-header /assets/htmlheader.html \
          --insert-header /assets/header.html \
          --insert-footer /assets/footer.html \
          --title "$TITLE" /out/html
    H=/out/html/HTML
    cat /assets/theme.css >> $H/style.css
    cp /assets/site.js $H/site.js
    GTAGSROOT=/src GTAGSDBPATH=/out/db global -x . | python /assets/mkindex.py $H/FILEMAP $H
  '
echo "Done: open $PWD/out/html/HTML/index.html"

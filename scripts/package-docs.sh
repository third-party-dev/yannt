#!/usr/bin/env bash

TAG=$1

export PROJ_PATH=${PROJ_PATH:-$(realpath $(dirname $0)/..)}

pushd $PROJ_PATH/outputs/docs

tar -czf - api-json | base64 > api-json-$TAG.tgz.base64.txt
tar -czf - docusaurus | base64 > docusaurus-$TAG.tgz.base64.txt
tar -czf - pandoc | base64 > pandoc-$TAG.tgz.base64.txt

popd



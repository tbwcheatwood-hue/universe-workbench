#!/bin/sh
# Build a source tarball for Linux.  No compiler or wheel is needed.
set -eu
cd "$(dirname "$0")/.."
mkdir -p dist
NAME=universe-workbench-0.1.0
tar --exclude=.git --exclude=.venv --exclude=__pycache__ --exclude=dist --exclude='*.pyc' \
    -czf "dist/$NAME.tar.gz" \
    --transform "s,^\.,$NAME," .
echo "Wrote dist/$NAME.tar.gz"

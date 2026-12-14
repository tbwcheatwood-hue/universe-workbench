#!/bin/sh
# Start the workbench from the checkout.  Arguments pass through to run.py.
set -eu
cd "$(dirname "$0")"
if [ ! -x .venv/bin/python ]; then
    ./setup.sh
fi
exec ./.venv/bin/python run.py --width 1600 --height 900 "$@"

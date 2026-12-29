#!/bin/sh
# Never overwrite previous evidence. All test outputs go into a fresh directory.
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
exec python3 tools/verify.py "$@"

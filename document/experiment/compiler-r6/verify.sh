#!/bin/sh
# Fresh directory on every invocation. A failed subcommand fails the complete run.
set -eu
cd "$(dirname "$0")"
export PYTHONDONTWRITEBYTECODE=1
exec python3 tools/verify.py "$@"

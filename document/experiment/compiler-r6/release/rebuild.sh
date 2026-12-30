#!/bin/sh
# Run from a clean extraction. All generations are created in a new directory.
set -eu
cd "$(dirname "$0")/.."
case $# in
    0) mkdir -p build; out=$(mktemp -d "$PWD/build/rebuild-XXXXXXXX") ;;
    1) mkdir "$1"; out=$(cd "$1" && pwd) ;;
    *) echo "usage: sh release/rebuild.sh [new-directory]" >&2; exit 2 ;;
esac
echo "Build directory $out"
sh history/r5/release/rebuild.sh "$out/history"
sh tools/bootstrap.sh "$out/r6" "$out/history"
echo "Rebuilt $out/r6/g3.elf"

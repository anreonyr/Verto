#!/bin/sh
# Native path: no C compiler, RV64I guest, assembler or linker.
set -eu
cd "$(dirname "$0")/.."
seed=${1:-release/verto}
output=${2:-build/native}
if test "$#" -gt 3 || { test "$#" = 3 && test "$3" != --check; }; then
    echo 'usage: sh tools/rebuild.sh [seed [output [--check]]]' >&2
    exit 2
fi
mkdir -p "$output"
for name in Publish modules.bin Verto.vt G1 G2 G3; do
    if test "$seed" -ef "$output/$name" || test "$seed" -ef "$output/$name.tmp"; then
        echo 'Keep the seed separate from generated files.' >&2
        exit 2
    fi
done
compile() {
    "$1" < "$2" > "$3.tmp"
    chmod 755 "$3.tmp"
    mv "$3.tmp" "$3"
}
compile "$seed" ../compiler-r6/tools/Publish.vt "$output/Publish"
sh ../compiler-x64/tools/publish.sh src/Modules > "$output/modules.bin"
"$output/Publish" < "$output/modules.bin" > "$output/Verto.vt.tmp"
mv "$output/Verto.vt.tmp" "$output/Verto.vt"
compile "$seed" "$output/Verto.vt" "$output/G1"
compile "$output/G1" "$output/Verto.vt" "$output/G2"
compile "$output/G2" "$output/Verto.vt" "$output/G3"
cmp "$output/G2" "$output/G3"
if [ "${3:-}" = --check ]; then
    cmp "$seed" "$output/G1"
    cmp "$output/G1" "$output/G2"
fi
sha256sum "$output/G3"

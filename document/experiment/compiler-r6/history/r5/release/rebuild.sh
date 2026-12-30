#!/bin/sh
# Rebuild every executable from v15. No Verto source passes through a filter.
set -eu
cd "$(dirname "$0")/.."
if [ "$#" -eq 0 ]; then
    mkdir -p build
    d=$(mktemp -d build/rebuilt.XXXXXXXX)
elif [ "$#" -eq 1 ]; then
    d=$1
    mkdir "$d"
else
    echo "usage: sh release/rebuild.sh [new-output-directory]" >&2
    exit 2
fi
echo "rebuilding in $d"
gcc -O3 -fno-crossjumping -fno-gcse -fno-tree-tail-merge -std=gnu11 -Wall -Wextra work/Guest.c -o "$d/guest"
build_stage() {
    echo "$1 < $2 -> $3"
    "$d/guest" "$1" <"$2" >"$d/$3.elf" 2>"$d/$3.json" || {
        cat "$d/$3.json" >&2
        exit 1
    }
    cat "$d/$3.json"
    sha256sum "$d/$3.elf"
    if [ -n "${4:-}" ]; then cmp "$d/$3.elf" "$4"; fi
}
build_stage baseline/Verto.elf work/Bridge.vt bridge
build_stage "$d/bridge.elf" work/Verto.vt work work/Verto.elf
build_stage "$d/work.elf" tree/Verto.vt tree tree/Verto.elf
build_stage "$d/tree.elf" bridge/Pages.vt pages
build_stage "$d/pages.elf" tree/Verto.vt r3-again tree/Verto.elf
build_stage "$d/pages.elf" release/Verto.vt g1
build_stage "$d/g1.elf" release/Verto.vt g2
build_stage "$d/g2.elf" release/Verto.vt g3
cmp "$d/g1.elf" "$d/g2.elf"
cmp "$d/g2.elf" "$d/g3.elf"
if [ -f release/Verto.elf ]; then cmp "$d/g3.elf" release/Verto.elf; fi
for i in 1 2 3; do
    "$d/guest" "$d/g$i.elf" <targets/Maze.vt >"$d/maze$i.elf" 2>"$d/maze$i.json"
    "$d/guest" "$d/maze$i.elf" <targets/maze.txt >"$d/answer$i" 2>"$d/answer$i.json"
    printf 'RRDDRRUURRDDRRUURR' | cmp - "$d/answer$i"
done
cmp "$d/maze1.elf" "$d/maze2.elf"
cmp "$d/maze2.elf" "$d/maze3.elf"
echo "PASS v15 -> bridge -> work -> r3 -> pages -> g1 = g2 = g3 and template maze"
echo "rebuilt compiler $d/g3.elf"

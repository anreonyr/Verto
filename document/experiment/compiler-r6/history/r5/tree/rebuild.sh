#!/bin/sh
# From v15, without a host language translator.
set -eu
cd "$(dirname "$0")/.."
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
gcc -O3 -fno-crossjumping -fno-gcse -fno-tree-tail-merge -std=gnu11 work/Guest.c -o "$d/guest"
"$d/guest" baseline/Verto.elf <work/Bridge.vt > "$d/bridge.elf"
"$d/guest" "$d/bridge.elf" <work/Verto.vt > "$d/parent.elf"
cmp "$d/parent.elf" work/Verto.elf
"$d/guest" "$d/parent.elf" <tree/Verto.vt > "$d/1.elf"
"$d/guest" "$d/1.elf" <tree/Verto.vt > "$d/2.elf"
"$d/guest" "$d/2.elf" <tree/Verto.vt > "$d/3.elf"
cmp "$d/2.elf" "$d/3.elf"
cmp "$d/3.elf" tree/Verto.elf
sha256sum baseline/Verto.elf "$d/bridge.elf" "$d/parent.elf" "$d/1.elf" "$d/2.elf" "$d/3.elf" tree/Verto.elf
for i in 1 2 3; do
    "$d/guest" "$d/$i.elf" <tree/Maze.vt >"$d/maze$i.elf"
    "$d/guest" "$d/maze$i.elf" <targets/maze.txt >"$d/out"
    printf RRDDRRUURRDDRRUURR | cmp - "$d/out"
done
cmp "$d/maze2.elf" "$d/maze3.elf"
echo 'PASS seed, bridge, parent, three tree generations, fixed point and BFS sample'

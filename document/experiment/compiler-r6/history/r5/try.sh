#!/bin/sh
set -eu
cd "$(dirname "$0")"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
gcc -O3 -fno-crossjumping -fno-gcse -fno-tree-tail-merge -std=gnu11 work/Guest.c -o "$d/guest"
"$d/guest" tree/Verto.elf <tree/Maze.vt >"$d/maze.elf"
"$d/guest" "$d/maze.elf" <targets/maze.txt >"$d/result"
printf RRDDRRUURRDDRRUURR | cmp - "$d/result"
cat "$d/result"
printf '\n'

#!/bin/sh
set -eu
cd "$(dirname "$0")"
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
gcc -O3 -fno-crossjumping -fno-gcse -fno-tree-tail-merge -std=gnu11 Guest.c -o "$d/guest"
"$d/guest" ../baseline/Verto.elf < Bridge.vt > "$d/local.elf"
"$d/guest" "$d/local.elf" < Verto.vt > "$d/1.elf"
"$d/guest" "$d/1.elf" < Verto.vt > "$d/2.elf"
"$d/guest" "$d/2.elf" < Verto.vt > "$d/3.elf"
cmp "$d/2.elf" "$d/3.elf"
cmp "$d/3.elf" Verto.elf
sha256sum "$d/local.elf" "$d/1.elf" "$d/2.elf" "$d/3.elf" Verto.elf
"$d/guest" "$d/3.elf" < Hello.vt > "$d/hello.elf"
printf Verto | "$d/guest" "$d/hello.elf" > "$d/out"
printf 'OK\n' | cmp - "$d/out"
echo 'PASS compiler seed -> bridge -> generations 1/2/3, fixed point and sample'

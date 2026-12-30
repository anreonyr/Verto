#!/bin/sh
set -eu
cd "$(dirname "$0")/.."
compiler=${1:-tree/Verto.elf}
d=$(mktemp -d)
trap 'rm -rf "$d"' EXIT
gcc -O3 -fno-crossjumping -fno-gcse -fno-tree-tail-merge -std=gnu11 work/Guest.c -o "$d/guest"
python3 accept/forms.py "$d/guest" "$compiler"
python3 rules/verify.py "$d/guest" "$compiler"
python3 accept/execute_move.py "$d/guest" "$compiler"
python3 accept/positions.py "$d/guest" "$compiler" rules/Positions.vt

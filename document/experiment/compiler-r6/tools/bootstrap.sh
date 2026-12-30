#!/bin/sh
# Separate entry for the verifier, which just rebuilt the entire r5 chain.
set -eu
cd "$(dirname "$0")/.."
out=$1
chain=$2
mkdir "$out"
cmp "$chain/tree.elf" "$chain/r3-again.elf"
cmp "$chain/g1.elf" "$chain/g2.elf"
cmp "$chain/g2.elf" "$chain/g3.elf"
cmp "$chain/g3.elf" history/r5/release/Verto.elf
gcc -O3 -fno-crossjumping -fno-gcse -fno-tree-tail-merge -std=gnu11 -Wall -Wextra -Werror \
    tools/Guest.c -o "$out/guest"
sh tools/publish.sh "$out/guest" "$chain/g3.elf" "$out"
src=$out/Verto.vt
if [ -f release/Verto.vt ]; then cmp "$src" release/Verto.vt; fi
sha256sum "$src"
build_generation() {
    name=$1
    compiler=$2
    echo "$compiler < $src -> $out/$name.elf"
    start=$(date +%s%N)
    "$out/guest" "$compiler" <"$src" >"$out/$name.elf" 2>"$out/$name.json" || {
        cat "$out/$name.json" >&2
        exit 1
    }
    end=$(date +%s%N)
    printf '%s\n' "$((end-start))" > "$out/$name.ns"
    cat "$out/$name.json"
    sha256sum "$out/$name.elf"
}
build_generation g1 "$chain/g3.elf"
build_generation g2 "$out/g1.elf"
build_generation g3 "$out/g2.elf"
cmp "$out/g2.elf" "$out/g3.elf"
compiler=$out/g3.elf
if [ -f release/Verto.elf ]; then
    cmp "$out/g3.elf" release/Verto.elf
    compiler=release/Verto.elf
fi
build_generation direct "$compiler"
cmp "$out/direct.elf" "$out/g3.elf"
echo "PASS reconstructed r5 -> G1 -> G2 = G3 = direct"

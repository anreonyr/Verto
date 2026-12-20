#!/bin/sh
set -eu
export LC_ALL=C
engine=$1
prev=$2
out=${3:-build}
src=${4:-build/self.pat}
reference=${5:-}
mkdir -p "$out"
for stage in 1 2 3; do
    elf="$out/B$stage.elf"
    echo "B$stage from $prev"
    "$engine" "$prev" <"$src" >"$elf"
    chmod +x "$elf"
    # Read the size of the first load from ELF64. Skip the 4 KiB header.
    end=$(od -An -tu8 -j96 -N8 "$elf" | tr -d ' ')
    test "$end" -gt 4096 && test "$end" -lt 524288 || exit 1
    test $((end % 4)) -eq 0
    dd if="$elf" of="$out/B$stage.rv64i" bs=4 skip=1024 count=$(((end-4096)/4)) 2>/dev/null
    test "$(wc -c <"$out/B$stage.rv64i")" -eq $((end-4096))
    prev=$elf
done
for pair in '1 2' '2 3'; do
    set -- $pair
    cmp "$out/B$1.rv64i" "$out/B$2.rv64i"
    cmp "$out/B$1.elf" "$out/B$2.elf"
    echo "B$1 == B$2  code and complete ELF"
done
if [ -n "$reference" ]; then cmp "$reference" "$out/B3.elf"; fi
wc -c "$src" "$out/B3.rv64i" "$out/B3.elf"
sha256sum "$src" "$out"/B[123].rv64i "$out"/B[123].elf

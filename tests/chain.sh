#!/bin/sh
set -eu
export LC_ALL=C
engine=$1
prev=$2
for stage in 1 2 3; do
    elf=build/B$stage.elf
    echo "B$stage from $prev"
    "$engine" "$prev" <build/self.pat >"$elf"
    chmod +x "$elf"
    # Read the size of the first load from ELF64. Skip the 4 KiB header.
    end=$(od -An -tu8 -j96 -N8 "$elf" | tr -d ' ')
    test "$end" -gt 4096 && test "$end" -lt 524288 || exit 1
    test $((end % 4)) -eq 0
    dd if="$elf" of="build/B$stage.rv64i" bs=4 skip=1024 count=$(((end-4096)/4)) 2>/dev/null
    test "$(wc -c <"build/B$stage.rv64i")" -eq $((end-4096))
    prev=$elf
done
for pair in '1 2' '2 3'; do
    set -- $pair
    cmp "build/B$1.rv64i" "build/B$2.rv64i"
    cmp "build/B$1.elf" "build/B$2.elf"
    echo "B$1 == B$2  code and complete ELF"
done
cmp seed/verto.elf build/B3.elf
wc -c build/self.pat build/B3.rv64i build/B3.elf
sha256sum build/self.pat build/B?.rv64i build/B[123].elf

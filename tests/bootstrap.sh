#!/bin/sh
set -eu
engine=$1
src=$2
out=$3
mkdir -p "$out"
"$engine" seed/verto.elf <"$src" >"$out/bridge.elf"
chmod +x "$out/bridge.elf"
sh tests/chain.sh "$engine" "$out/bridge.elf" "$out" "$src"
if cmp -s "$out/bridge.elf" "$out/B1.elf"; then
    echo "expected a distinct V0 to V2 transition" >&2
    exit 1
fi

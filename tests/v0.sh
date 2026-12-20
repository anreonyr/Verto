#!/bin/sh
# Check the frozen source before running two independent three-generation chains.
set -eu
export LC_ALL=C
qemu=$1
"$qemu" --version
sha256sum -c tests/v0.sha256
sh tests/chain.sh build/run build/B0.elf build/v0/local
sh tests/chain.sh "$qemu" seed/verto.elf build/v0/qemu
for stage in 1 2 3; do
    for suffix in elf rv64i; do
        file="B$stage.$suffix"
        cmp "build/v0/local/$file" "build/v0/qemu/$file"
    done
    echo "B$stage identical across the local runner and QEMU (ELF and code)"
done
# Require the original entry and code range as well as identical code bytes.
echo '7ab0cba3f2d88985d9ee3fadbed6cf3c9ee0e8605f60f04565cdff4f275d06a5  build/v0/qemu/B3.rv64i' | sha256sum -c -

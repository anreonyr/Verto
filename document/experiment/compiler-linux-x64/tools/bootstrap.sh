#!/bin/sh
# The only emulated execution in this step builds the first Linux x64
# image. The kernel loads every following generation directly.
set -eu
cd "$(dirname "$0")/.."
build/guest build/LinuxX64.elf < build/Verto.vt > build/G1.tmp
chmod +x build/G1.tmp
mv build/G1.tmp build/G1
for pair in 'G1 G2' 'G2 G3' 'G3 direct'; do
    set -- $pair
    "build/$1" < build/Verto.vt > "build/$2.tmp"
    cmp "build/$1" "build/$2.tmp"
    chmod +x "build/$2.tmp"
    mv "build/$2.tmp" "build/$2"
done
sha256sum build/Verto.vt build/LinuxX64.elf build/G1 build/G2 build/G3 build/direct

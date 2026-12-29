#!/bin/sh
# All three compiler executables run on Linux x86-64. Each input
# compiler source selects the format of the programs it will emit.
set -eu
cd "$(dirname "$0")/.."
out=build/targets
mkdir -p "$out"
build_target() {
    source=$1/Verto.vt
    compiler=$out/verto-$2
    release/verto < "$source" > "$compiler.tmp"
    chmod 755 "$compiler.tmp"
    "$compiler.tmp" < "$source" > "$compiler.check"
    cmp "$1/$3" "$compiler.check"
    mv "$compiler.tmp" "$compiler"
    sha256sum "$compiler"
}
build_target ../compiler-r6/release linux-rv64 Verto.elf
build_target ../compiler-windows-x64/release windows-x64 Verto.exe

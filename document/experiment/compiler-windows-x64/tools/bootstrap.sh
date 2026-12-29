#!/bin/sh
# Start from r6's compiler on the build machine. Only G1 is produced by
# the cross-compiler. Run G1, G2 and G3 as ordinary Windows processes.
set -eu
cd "$(dirname "$0")/.."
run_windows() {
    if [ -n "${WINE:-}" ]; then
        "$WINE" "$1"
    elif command -v wine64 >/dev/null 2>&1; then
        wine64 "$1"
    else
        wine "$1"
    fi
}
build/guest build/Windows.elf < build/Verto.vt > build/G1.exe.tmp
mv build/G1.exe.tmp build/G1.exe
for pair in 'G1 G2' 'G2 G3' 'G3 direct'; do
    set -- $pair
    run_windows "build/$1.exe" < build/Verto.vt > "build/$2.exe.tmp"
    cmp "build/$1.exe" "build/$2.exe.tmp"
    mv "build/$2.exe.tmp" "build/$2.exe"
done
sha256sum build/Verto.vt build/Windows.elf build/G1.exe build/G2.exe build/G3.exe build/direct.exe

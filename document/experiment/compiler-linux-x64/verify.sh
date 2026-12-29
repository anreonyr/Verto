#!/bin/sh
# Standalone check from either the source directory or the binary kit.
set -eu
cd "$(dirname "$0")"
case "$(uname -s)-$(uname -m)" in
    Linux-x86_64) ;;
    *) echo 'Run this check on x86-64 Linux.' >&2; exit 2 ;;
esac
if test -f release/verto; then
    seed=release
else
    seed=.
fi
out=build/verify
mkdir -p "$out"
compile() {
    "$1" < "$2" > "$3.tmp"
    chmod 755 "$3.tmp"
    mv "$3.tmp" "$3"
}
compile "$seed/verto" "$seed/Verto.vt" "$out/G2"
cmp "$seed/verto" "$out/G2"
compile "$out/G2" "$seed/Verto.vt" "$out/G3"
cmp "$out/G2" "$out/G3"
echo 'PASS identical Linux compiler generations'

compile "$out/G3" examples/SwapBytes.vt "$out/SwapBytes"
"$out/SwapBytes" < examples/AB.bin > "$out/bytes.bin"
cmp examples/BA.bin "$out/bytes.bin"
status=0
"$out/SwapBytes" < /dev/null > "$out/rejected.bin" || status=$?
test "$status" = 1 && test ! -s "$out/rejected.bin" || exit 1
echo 'PASS byte swap and empty output on rejection'

compile "$out/G3" examples/SwapRegisters.vt "$out/SwapRegisters"
"$out/SwapRegisters" < examples/input.state > "$out/output.state"
cmp examples/expected.state "$out/output.state"
echo 'PASS all 32 register words and all 4096 bytes of RAM'

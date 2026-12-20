#!/bin/sh
set -eu
export LC_ALL=C
run=build/run
elf=build/B3.elf
src=build/self.pat
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
IO_CHUNK=97 "$run" "$elf" <"$src" >"$tmp/short"
cmp "$tmp/short" "$elf"
echo "97-byte read/write limit preserves the image"

"$run" "$elf" <build/legacy.pat >"$tmp/legacy"
head -c 18840 "$tmp/legacy" | cmp seed/core.bin -
tail -c +524289 "$tmp/legacy" | cmp seed/pool.bin -
echo "61-clause front end: all 4710 old instructions and 2290 pool bytes identical"

# Change a generator clause. Its own code changes first. The code produced
# by that new generation changes again when applying the new selection.
sed 's/intrinsic = seq() => Move(Value(),V1())/intrinsic = seq() => Block(Move(Value(),V1()),Move(Value(),Value()))/' "$src" >"$tmp/variant"
prev=$elf
for n in 1 2 3 4 5; do
    if test "$n" -le 3; then input=$tmp/variant; else input=$src; fi
    "$run" "$prev" <"$input" >"$tmp/M$n"
    prev=$tmp/M$n
    (cd "$tmp"; sha256sum "M$n")
done
if cmp -s "$tmp/M1" "$elf" || cmp -s "$tmp/M1" "$tmp/M2" || cmp -s "$tmp/M3" "$elf"; then exit 1; fi
cmp "$tmp/M2" "$tmp/M3"
cmp "$tmp/M5" "$elf"
echo "Second fixed point and exact recovery after restoring the source"

reject(){
    if "$run" "$1" <"$2" >"$tmp/output" 2>"$tmp/log"; then echo "unexpected success"; exit 1; fi
    test ! -s "$tmp/output"
    grep -q " exit=$3$" "$tmp/log" || { cat "$tmp/log"; exit 1; }
    echo "Rejected $4 with guest status $3 and no output"
}
echo 'broken = X() => .' >"$tmp/syntax"
reject "$elf" "$tmp/syntax" 1 syntax
sed 's/seq(set(Slot(n6(),rows))/unknown(set(Slot(n6(),rows))/' "$src" >"$tmp/call"
reject "$elf" "$tmp/call" 3 unknown-call
bad_rule(){
    sed "$1" "$src" >"$tmp/bad.pat"
    "$run" "$elf" <"$tmp/bad.pat" >"$tmp/bad.elf"
    reject "$tmp/bad.elf" "$src" 3 "$2"
}
bad_rule 's/Jump(Origin())/Jump(Unknown())/' unresolved-label
bad_rule 's/Label(IoError())/Label(ReadDone())/' duplicate-label
bad_rule 's/Li(Site(),N63())/Li(Site(),N2048())/' signed-12-overflow
bad_rule 's/Li(Site(),N63())/Jal(Zero(),N7())/' odd-jump
echo "All tests passed"

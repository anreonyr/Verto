set -eu
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
printf 'AAB' | build/run build/position.elf >"$tmp/out"
printf 'BA' | cmp - "$tmp/out"
if printf 'ACB' | build/run build/position.elf > "$tmp/out"; then exit 1; else test "$?" = 1; fi
mkdir -p "$tmp/example/position"
sed 's/left => y/x => y/' example/position/Main.vt >"$tmp/example/position/Main.vt"
root=$PWD
(cd "$tmp" && sh "$root/tool/pack.sh" "$root/example/position/Project.vt" example/position/Main.vt) >"$tmp/bad.src"
if build/run build/core.elf <"$tmp/bad.src" >"$tmp/out"; then exit 1; else test "$?" = 1; fi
test ! -s "$tmp/out"
printf 'PASS core: equal content, distinct positions, bad target refused\n'
printf '\223\002\203\000' > "$tmp/expected"
for name in Plus.vt Nested.vt Direct.txt; do
  build/run build/addi.elf < "addi/examples/$name" > "$tmp/result"
  cmp "$tmp/result" "$tmp/expected"
done
od -An -t x1 "$tmp/result"
cmp build/layout/Third.bin layout/reference/get.bin
cmp build/layout/Set.bin layout/reference/put.bin
cmp build/layout/Read.bin build/layout/Renamed.bin
cmp build/layout/Flat4.bin build/layout/Paired4.bin
cmp build/layout/Float.bin build/layout/FlatFloat.bin
printf 'PASS Addi, four bits, f32, field reads and writes\n'
build/run build/mixed.elf <proof/Open.vt > "$tmp/open"
test -s "$tmp/open"
if build/run build/mixed.elf <proof/Width.vt > "$tmp/bad"; then exit 1; else test "$?" = 1; fi
test ! -s "$tmp/bad"
build/run build/mixed.elf <proof/FloatConstant.vt >"$tmp/float"
cmp "$tmp/float" proof/FloatConstant.bin
sha256sum --quiet -c proof/baseline.sha256
printf 'PASS mixed sources, per-key width and 64 baseline code hashes\n'
printf 's[16] :: [a, x[9]@3, b]\n' | build/run build/map.elf >"$tmp/table"
printf 's 0 16 8\na 0 3 8\nx 3 9 1\nb 12 4 4\n' | cmp - "$tmp/table"
cmp build/layout/ReadNine.bin build/layout/GetAcross.bin
if printf 'F s[16] :: [a, x[9 8]@3, b] => x\n' | build/run build/mixed.elf >"$tmp/bad"; then exit 1; else test "$?" = 1; fi
test ! -s "$tmp/bad"
printf 'PASS recursive layout, common boundaries and hard-alignment conflict\n'
build/run build/mixed.elf <layout/examples/SameThree.vt >"$tmp/tied"
cmp "$tmp/tied" build/layout/SameThree.bin
sed 's/(\*\.\.\.) x/x (*...)/' layout/examples/SameThree.vt >"$tmp/reordered.vt"
if cmp -s "$tmp/reordered.vt" layout/examples/SameThree.vt; then exit 1; fi
build/run build/mixed.elf <"$tmp/reordered.vt" >"$tmp/reordered"
cmp "$tmp/tied" "$tmp/reordered"
printf 'PASS repeated name across two groupings and a live cell\n'
printf 'F x[8] => (*.......)\n' | build/run build/mixed.elf >"$tmp/value"
printf 'F x[8] => Form (*.......)\nForm #v => v\n' | build/run build/mixed.elf >"$tmp/form"
printf 'F x[8] => x{x => (*.......)}\n' | build/run build/mixed.elf >"$tmp/edit"
printf 'F s[8] :: [x[8]] => s{x => (*.......)}\n' | build/run build/mixed.elf >"$tmp/field"
cmp "$tmp/value" "$tmp/form"
cmp "$tmp/edit" "$tmp/field"
if cmp -s "$tmp/value" "$tmp/edit"; then exit 1; fi
printf 'PASS pure Form return and explicit write to a root or a field\n'
build/run build/mixed.elf <layout/examples/SplitCommon.vt >"$tmp/split"
cmp "$tmp/split" build/layout/SplitCommon.bin
sed 's/Use ((\*\.), *(\.\.)) x (\*\.\.\.)/Use x (*...) ((*.), (..))/' layout/examples/SplitCommon.vt >"$tmp/repartition.vt"
if cmp -s "$tmp/repartition.vt" layout/examples/SplitCommon.vt; then exit 1; fi
build/run build/mixed.elf <"$tmp/repartition.vt" >"$tmp/repartition"
cmp "$tmp/split" "$tmp/repartition"
printf 'PASS common content and explicit 2+2 partition\n'
printf '\023\005\060\000\147\200\000\000' | cmp - build/layout/ProjectOffset.bin
printf '\023\005\220\000\147\200\000\000' | cmp - build/layout/ProjectSize.bin
printf 's[16] :: [[a] [x[9]@3] [b]]\n' | build/run build/map.elf >"$tmp/new-layout"
cmp "$tmp/table" "$tmp/new-layout"
printf 'PASS projection terms, equal placements for boxed fields and concatenated fragments\n'

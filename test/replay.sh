set -eu
cmp build/names build/replay-names
cmp build/all.src build/replay-all.src
set -f
for goal in $(cat build/names); do
    cmp "build/$goal.src" "build/replay-$goal.src"
    cmp "build/$goal.elf" "build/replay-$goal.elf"
done
set +f
build/run build/replay-audit.elf </dev/null >build/replay-catalog.bin
cmp test/proof/catalog.bin build/replay-catalog.bin
for f in test/layout/examples/*.vt; do
    name=$(basename "$f" .vt)
    build/run build/replay-mixed.elf <"$f" >build/replay.bin
    cmp build/replay.bin "build/layout/$name.bin"
done
echo 'PASS generation 3 independently reproduced the inputs, tools and examples'

set -eu
mkdir -p build/layout
for f in test/layout/examples/*.vt; do
    name=$(basename "$f" .vt)
    build/run build/mixed.elf <"$f" >"build/layout/$name.bin"
done

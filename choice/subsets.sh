#!/bin/sh
# Compile each selector subset without touching the normal build.
set -eu
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
for mode in add sub; do
  if [ "$mode" = add ]; then
    rules=core/native/ISA.vt
  else
    rules=choice/Sub.vt
  fi
  (tr '\n' ' ' <addi/public; echo 'Little RegBits ImmBits'; cat "$rules") |
    ./run choice/lift.elf >"$temp/catalog"
  cat "$temp/catalog"
  cat addi/public core/00.vt core/01.vt core/02.vt core/03.vt common/Exact.vt addi/Addi.vt addi/Bits.vt core/native/Fields.vt "$rules" "$temp/catalog" choice/Algebra.vt choice/Graph.vt choice/Search.vt choice/entry/audit.vt |
    ./run core/core.elf >"$temp/audit.elf"
  ./run "$temp/audit.elf" </dev/null >"$temp/graph"
  (cd choice && python3 -u audit.py "$temp/graph" "$mode")
done

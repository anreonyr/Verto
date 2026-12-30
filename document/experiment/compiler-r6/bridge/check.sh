#!/bin/sh
# Optional replay of the r5 -> pure v2 edit. Not a bootstrap dependency.
set -eu
out=$1
compiler=${2:-history/r5/release/Verto.elf}
mkdir -p "$out"
gcc -O3 -std=gnu11 -fno-crossjumping -fno-gcse -fno-tree-tail-merge -DBUDGET=6000000000 tools/Guest.c -o "$out/guest"
"$out/guest" "$compiler" < tools/Migrate.vt > "$out/edit.elf"
"$out/guest" "$out/edit.elf" < history/r5/release/Verto.vt > "$out/migrated.vt"
cmp bridge/Syntax.vt "$out/migrated.vt"
"$out/guest" "$compiler" < bridge/Syntax.vt > "$out/a.elf"
"$out/guest" "$out/a.elf" < bridge/Syntax.vt > "$out/b.elf"
cmp "$out/a.elf" "$out/b.elf"
# This deletion is only a negative test on an isolated historical snapshot.
grep -v -F '=> SeedRows [text, path]' bridge/Syntax.vt > "$out/v2-only.vt"
"$out/guest" "$out/b.elf" < "$out/v2-only.vt" > "$out/c.elf"
"$out/guest" "$out/c.elf" < "$out/v2-only.vt" > "$out/d.elf"
cmp "$out/c.elf" "$out/d.elf"
test "$(sha256sum "$out/a.elf" | cut -d' ' -f1)" = 6d054ad0379bd33088d9cd50a1df5f3d9475f0ca37deda536951cbdb91301d9f
test "$(sha256sum "$out/d.elf" | cut -d' ' -f1)" = eda76d298ba3c88f3e88dd0fe2407bf99df57072ce66b413347f9a47e555caf6
if "$out/guest" "$out/d.elf" < history/r5/tests/legacy-parts.vt > "$out/refusal"; then exit 1; else test "$?" = 1; fi
test ! -s "$out/refusal"
"$out/guest" "$out/b.elf" < history/r5/tests/legacy-parts.vt > "$out/legacy.elf"
"$out/guest" "$out/legacy.elf" </dev/null > "$out/legacy"
printf A | cmp - "$out/legacy"
python3 tools/core_diff.py "$out/core" --compiler "$out/b.elf" --source bridge/Syntax.vt
sha256sum "$out/"*.elf

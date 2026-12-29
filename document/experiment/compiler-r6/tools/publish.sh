#!/bin/sh
# tools/publish.sh guest compiler output-directory [source-root [variant-root]]
# The shell transfers complete source files. Publish.vt owns the single-file form.
set -eu
vm=$1
compiler=$2
out=$3
src=${4:-src}
variant=${5:-}
mkdir -p "$out"
"$vm" "$compiler" < tools/Publish.vt > "$out/Publish.elf" 2> "$out/generator.json"
: > "$out/units"
while IFS= read -r file; do
    case "$file" in ''|/*|*..*) echo "invalid module path $file" >&2; exit 2 ;; esac
    path=$src/$file
    if [ -n "$variant" ] && [ -f "$variant/$file" ]; then path=$variant/$file; fi
    printf '%s\0' "$file" >> "$out/units"
    cat "$path" >> "$out/units"
    printf '\0' >> "$out/units"
done < "$src/Modules"
"$vm" "$out/Publish.elf" < "$out/units" > "$out/Verto.vt" 2> "$out/publish.json"

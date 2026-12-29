#!/bin/sh
# Verto's publisher owns the external names, module order and source boundaries.
# The shell transports only untouched files named by the selected manifest.
set -eu
manifest=$1
output=$2
while IFS= read -r key; do
    case "$key" in ''|/*|*..*|*\\*) exit 2 ;; esac
    case "$key" in
        r6/*) file="../compiler-r6/src/${key#r6/}" ;;
        *) file="src/$key" ;;
    esac
    printf '%s\0' "$key"
    cat "$file"
    printf '\0'
done < "$manifest" > "$output.units"
build/guest build/Publish.elf < "$output.units" > "$output.tmp"
mv "$output.tmp" "$output"

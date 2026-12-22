#!/bin/sh
# Give the very same audit project a smaller source set. Never replace
# the normal catalog or its rules while a replay is reading them.
set -eu
root=$PWD
temp=$(mktemp -d)
trap 'rm -rf "$temp"' EXIT
mkdir "$temp/build"
for dir in addi library choice; do ln -s "$root/$dir" "$temp/$dir"; done
cd "$temp"
for mode in add sub; do
    case "$mode" in
        add) cp library/rv64i/ISA.vt build/Selectors.vt ;;
        sub) cp choice/Sub.vt build/Selectors.vt ;;
    esac
    cat "$root/choice/symbols" build/Selectors.vt | "$root/build/run" "$root/build/lift.elf" >build/Catalog.vt
    cat build/Catalog.vt
    sh "$root/tool/pack.sh" "$root/build/audit.vt" "$@" >build/audit.src
    "$root/build/run" "$root/build/core.elf" <build/audit.src >build/audit.elf
    "$root/build/run" build/audit.elf </dev/null >build/graph
    (cd "$root/choice" && python3 -u audit.py "$temp/build/graph" "$mode")
done

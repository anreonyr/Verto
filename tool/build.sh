#!/bin/sh
# The compiler requests the dependencies. Only reuse the exact transcript
# and image produced by the current toolchain.
set -eu
compiler=$1
goal=$2
image=$3
base=${image%.elf}
tmp=$(mktemp -d build/job.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT

signature() {
    sha256sum "$compiler" build/run build/supply tool/build.sh "$base.in" "$image"
}

if [ "$4" = reuse ] && [ -f "$base.sha256" ] &&
   signature >"$tmp/digest" 2>/dev/null && cmp -s "$tmp/digest" "$base.sha256" &&
   build/supply --check . Build.vt "$goal" "$base.in" 2>/dev/null; then
    echo "Reuse $goal"
    exit 0
fi

echo "Build $goal with $compiler"
if ! build/supply "$compiler" . Build.vt "$goal" "$tmp/input" >"$tmp/image" 2>"$tmp/log"; then
    cat "$tmp/log" >&2
    exit 1
fi
test "$(od -An -t x1 -N4 "$tmp/image" | tr -d ' ')" = 7f454c46
build/supply --check . Build.vt "$goal" "$tmp/input"
mv "$tmp/input" "$base.in"
mv "$tmp/image" "$image"
mv "$tmp/log" "$base.log"
signature >"$tmp/digest"
mv "$tmp/digest" "$base.sha256"

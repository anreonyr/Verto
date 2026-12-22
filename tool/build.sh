# Publish only after a successful response. The .src is the exact dialogue
# replay input, including the results of any generators.
set -eu
compiler=$1
goal=$2
dest=$3
tmp=$(mktemp -d build/job.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT
build/supply "$compiler" source "$goal" "$tmp/input" >"$tmp/output"
test "$(od -An -t x1 -N4 "$tmp/output" | tr -d " ")" = 7f454c46
mv "$tmp/input" "$dest.src"
mv "$tmp/output" "$dest.elf"

# Keep the previous image intact on failure. No previous result is an input.
set -eu
compiler=$1
goal=$2
dest=$3
tmp=$(mktemp -d build/job.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT
echo "BUILD $goal ($compiler)"
build/supply "$compiler" source "$goal" >"$tmp/output"
test "$(od -An -t x1 -N4 "$tmp/output" | tr -d " ")" = 7f454c46
mv "$tmp/output" "$dest.elf"

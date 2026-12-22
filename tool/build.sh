# The transcript is the dependency list. Only reuse the exact compiler,
# transport, runner and output pair that produced it.
set -eu
compiler=$1
goal=$2
dest=$3
mode=${4:-reuse}
cache=build/cache/$goal
tmp=$(mktemp -d build/job.XXXXXXXX)
trap 'rm -rf "$tmp"' EXIT
signature() {
    sha256sum <"$compiler" || return 1
    sha256sum build/run build/supply tool/build.sh "$cache.src" "$cache.elf"
}

if [ "$mode" = reuse ] && [ -f "$cache.sha256" ] &&
   signature >"$tmp/signature" 2>/dev/null && cmp -s "$tmp/signature" "$cache.sha256" &&
   build/supply --check source "$goal" "$cache.src"; then
    echo "HIT $goal"
    cp "$cache.src" "$tmp/input"
    cp "$cache.elf" "$tmp/output"
else
    echo "BUILD $goal ($compiler)"
    build/supply "$compiler" source "$goal" "$tmp/input" >"$tmp/output"
    test "$(od -An -t x1 -N4 "$tmp/output" | tr -d " ")" = 7f454c46
    if [ "$mode" != fresh ]; then
        mkdir -p build/cache
        rm -f "$cache.sha256"
        cp "$tmp/input" "$cache.src"
        cp "$tmp/output" "$cache.elf"
        signature >"$tmp/signature"
        mv "$tmp/signature" "$cache.sha256"
    fi
fi
mv "$tmp/input" "$dest.src"
mv "$tmp/output" "$dest.elf"

# Enumerate with the compiler that will build the members. Supply chooses
# names, never shell syntax. Reserve the bootstrap names and reject aliases.
set -eu
compiler=$1
prefix=build/$2
mode=$3
jobs=$4
case "$jobs" in ""|0*|*[!0-9]*) echo "invalid build worker count" >&2; exit 2;; esac
build/supply "$compiler" source all "${prefix}all.src" >"${prefix}names"
awk '{
    for (i=1;i<=NF;i++)
        if ($i !~ /^[A-Za-z][A-Za-z0-9_]*$/ || $i ~ /^(core|g2|g3|all)$/ || seen[$i]++) exit 1
        else print $i
}
END {if (!length(seen)) exit 1}' "${prefix}names" >"${prefix}queue"
xargs -r -P "$jobs" -n1 sh -ec '
    sh tool/build.sh "$1" "$4" "$2$4" "$3"
' sh "$compiler" "$prefix" "$mode" <"${prefix}queue"

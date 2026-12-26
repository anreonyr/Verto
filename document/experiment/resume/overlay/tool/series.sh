# An explicit batch can run independent targets in parallel. Inside a
# target only the compiled rules determine which byte string is observed.
set -eu
compiler=$1
prefix=build/$2
jobs=$3
case "$jobs" in ""|0*|*[!0-9]*) echo "invalid build worker count" >&2; exit 2;; esac
names=$(build/supply "$compiler" source all)
members=$(printf '%s\n' "$names" | awk '{
    for (i=1;i<=NF;i++)
        if ($i !~ /^[A-Za-z][A-Za-z0-9_]*$/ || $i ~ /^(core|g2|g3|all)$/ || seen[$i]++) exit 1
        else print $i
}
END {if (!length(seen)) exit 1}')
printf '%s\n' "$members" | xargs -r -P "$jobs" -n1 sh -ec '
    sh tool/build.sh "$1" "$3" "$2$3"
' sh "$compiler" "$prefix"

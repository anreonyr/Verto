# Enumerate a batch with the same compiler that will build its members.
set -eu
compiler=$1
prefix=build/${2-}
build/supply "$compiler" source all "${prefix}all.src" >"${prefix}names"
set -f
test -s "${prefix}names"
for goal in $(cat "${prefix}names"); do
    sh tool/build.sh "$compiler" "$goal" "$prefix$goal"
done

#!/bin/sh
# Transport only. The first record holds the project, followed by pairs
# of path and unmodified bytes. The compiler never opens a requested path.
set -eu
export LC_ALL=C
file_record() {
    size=$(wc -c <"$1")
    printf '%d:' "$size"
    cat <"$1"
    printf ','
}
printf '\000'
file_record "$1"
shift
for path do
    printf '%d:%s,' "${#path}" "$path"
    file_record "$path"
done

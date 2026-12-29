#!/bin/sh
# Transport manifest keys verbatim. Shared x64 modules keep their logical
# source paths so moving a file never changes a published compiler.
set -eu
manifest=$1
while IFS= read -r key; do
    case "$key" in ''|/*|*..*|*\\*|*[!a-zA-Z0-9_./-]*) exit 2 ;; esac
    case "$key" in
        r6/*) file="../compiler-r6/src/${key#r6/}" ;;
        *) file="src/$key"
           shared="../compiler-x64/src/$key"
           if test -f "$shared"; then
               if test -f "$file"; then
                   echo "duplicate module $key" >&2
                   exit 2
               fi
               file="$shared"
           fi ;;
    esac
    printf '%s\0' "$key"
    cat "$file"
    printf '\0'
done < "$manifest"

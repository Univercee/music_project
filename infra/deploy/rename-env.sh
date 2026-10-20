#!/bin/sh
# Renames the settings of an installation from the old prefix to the new one, in place:
# FML_APP_NAME becomes APP_NAME, every other FML_X becomes APP_X. Values, comments and
# the order stay as they are; a copy of the file is kept next to it as FILE.bak.
#
#   sh infra/deploy/rename-env.sh .env
#
# Refuses when a setting would end up twice (both FML_X and APP_X are there): which
# value is right, the file does not say.
set -eu

file="${1:?name the file: sh infra/deploy/rename-env.sh .env}"
[ -f "$file" ] || { echo "rename-env: no such file: $file" >&2; exit 1; }

if ! grep -Eq '^[[:space:]]*#?[[:space:]]*FML_' "$file"; then
    echo "rename-env: $file has nothing to rename"
    exit 0
fi

renamed="$file.renamed.$$"
trap 'rm -f "$renamed" "$renamed.kept" "$renamed.new"' EXIT
sed -E \
    -e 's/^([[:space:]]*#?[[:space:]]*)FML_APP_NAME=/\1APP_NAME=/' \
    -e 's/^([[:space:]]*#?[[:space:]]*)FML_/\1APP_/' \
    "$file" > "$renamed"

# Only the settings in use: a commented-out line next to a real one is no conflict, and a
# name set twice already is Compose's (the last one wins), not the renaming's.
keys() { sed -n 's/^[[:space:]]*\([A-Za-z_][A-Za-z0-9_]*\)=.*/\1/p' "$1" | sort -u; }
keys "$file" | grep -v '^FML_' > "$renamed.kept" || true
keys "$file" | sed -n 's/^FML_APP_NAME$/APP_NAME/p; t; s/^FML_/APP_/p' > "$renamed.new"
twice="$(sort -u "$renamed.new" | comm -12 "$renamed.kept" -)"
rm -f "$renamed.kept" "$renamed.new"
if [ -n "$twice" ]; then
    echo "rename-env: these would be set twice; keep one of each in $file and run again:" >&2
    echo "$twice" | sed 's/^/  /' >&2
    exit 1
fi

cp -p "$file" "$file.bak"
# The settings keep the permissions of the file they replace.
cat "$renamed" > "$file"
echo "rename-env: renamed $(grep -Ec '^[[:space:]]*#?[[:space:]]*FML_' "$file.bak") settings in $file; the old file is $file.bak"

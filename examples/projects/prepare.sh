#!/usr/bin/env bash
# Stage trusted example packages without writing to the upstream clone.
set -euo pipefail
umask 077
if [[ $# != 2 ]]; then
  echo "Usage: bash prepare.sh OUTER_RATTLE_CLONE NEW_DIRECTORY" >&2
  exit 2
fi
rev=3237c1496bb7566637d2bacf51c67d8c984d4e56
src=$1
dest=$2
here=$(cd "$(dirname "$0")" && pwd)
if [[ ! -x "$src/rattle/build/rattle" ]] || ! git -C "$src" cat-file -e "$rev^{commit}"; then
  echo "Need the pinned source and a matching, trusted build/rattle executable." >&2
  exit 2
fi
mkdir -- "$dest"
git -C "$src" archive "$rev" | tar -x -C "$dest"
mkdir -p -- "$dest/rattle/build"
cp -p -- "$src/rattle/build/rattle" "$dest/rattle/build/rattle"
mkdir -- "$dest/rattle/projects"
for package in admission fares orders packing gatepass pages; do
  cp -R -- "$here/$package" "$dest/rattle/projects/"
done
echo "All six examples are staged in the new directory's rattle module. No builds ran."

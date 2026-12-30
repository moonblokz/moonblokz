#!/usr/bin/env bash
# The scripts beside this one were written when every crate had a repository of
# its own, and read them at the commits of that time. This makes local links to
# those checkouts; they are not committed.
#   ./link-old-checkouts.sh FOLDER     the folder that holds the old checkouts
set -euo pipefail
old=$(cd "${1:?the folder with the old checkouts}" && pwd)
cd "$(dirname "$0")"
for name in chain-types crypto-lib vm configuration vote mempool storage blockchain \
  radio-lib node-runtime node-rp2040 radio-simulator info model; do
  [ -d "$old/moonblokz-$name/.git" ] || { echo "no checkout: $old/moonblokz-$name" >&2; exit 1; }
  ln -sfn "$old/moonblokz-$name" "moonblokz-$name"
done
ln -sfn .. _bmad-output

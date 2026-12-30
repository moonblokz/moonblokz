#!/usr/bin/env bash
# Deletes the build output of every crate (`cargo clean` in each folder).
set -euo pipefail
cd "$(dirname "$0")/../.."
git ls-files '*Cargo.toml' | while read -r manifest; do
  folder=$(dirname "$manifest")
  [ -d "$folder/target" ] && (echo "==> $folder" && cd "$folder" && cargo clean)
done

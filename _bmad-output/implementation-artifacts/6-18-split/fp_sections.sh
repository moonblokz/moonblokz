#!/bin/bash
# Story 6.18 AC3: same-workspace footprint comparison. For each scheme, builds the
# footprint probe (with-chain) at a85fb12 and at the story branch head in the SAME
# workspace path, and runs footprint.py (no --base) at both; records sections,
# the blockchain source-path strings and the tool's JSON.
#   fp_sections.sh <out_dir> <branch>
set -e
OUT=$1; BR=$2
WS=/Users/slp/moonblokz
BC=$WS/moonblokz-blockchain
mkdir -p "$OUT"
PROBE="$OUT/probe"
rm -rf "$PROBE"; cp -R "$WS/tools/footprint/probe" "$PROBE"
sed "s#@WS@#$WS#g" "$PROBE/Cargo.toml.in" > "$PROBE/Cargo.toml"
for REF in a85fb12 "$BR"; do
  git -C "$BC" checkout -q "$REF"
  TAG=$([ "$REF" = a85fb12 ] && echo before || echo after)
  for S in schnorr bls-min-sig bls-min-pk; do
    ( cd "$PROBE" && FOOTPRINT_WS=$WS CARGO_TARGET_DIR="$OUT/target-$S" \
        cargo build -q --release --no-default-features --features "$S,with-chain" )
    ELF="$OUT/target-$S/thumbv6m-none-eabi/release/footprint-probe"
    arm-none-eabi-size -A "$ELF" | grep -E "^\.(text|rodata|data|bss) " > "$OUT/$TAG-$S.sections"
    strings -a "$ELF" | grep -oE "moonblokz-blockchain/src/[A-Za-z_/]+\.rs" | sort | uniq -c > "$OUT/$TAG-$S.paths" || true
    arm-none-eabi-nm -S --size-sort -C "$ELF" | grep -iE " [tT] " | awk '{print $2, $4}' | sort -k2 > "$OUT/$TAG-$S.textsyms"
    ( cd "$WS" && python3 tools/footprint/footprint.py --scheme "$S" --json > "$OUT/$TAG-$S.json" 2> "$OUT/$TAG-$S.err" ) || echo "footprint $S $TAG failed"
  done
done
git -C "$BC" checkout -q "$BR"
echo DONE

# Trial of Story 11.7 (2026-12-29). Usage: TRIAL=<empty folder outside the workspace> bash footprint-compare.sh
# Works on clones only and pushes nothing. Order: assemble.sh, rewire.sh, footprint-compare.sh.
: "${TRIAL:?set TRIAL}"
set -uo pipefail
T=$TRIAL; cd $T
head -c 32 /dev/zero > $T/k; head -c 64 /dev/zero > $T/c  # dummies
export MOONBLOKZ_NODE_ZERO_PUBLIC_KEY=$T/k MOONBLOKZ_GENESIS_CHAIN_CONFIG=$T/c
W=/Users/slp/moonblokz
mkdir -p old; for r in chain-types crypto-lib vm configuration vote mempool storage blockchain radio-lib node-runtime node-rp2040; do git clone -q $W/moonblokz-$r old/moonblokz-$r; done; git clone -q $W/rp-usb-console old/rp-usb-console
cp $W/moonblokz-node-rp2040/Cargo.lock old/moonblokz-node-rp2040/; rm -rf ./new; git clone -q mono new; cp $W/moonblokz-node-rp2040/Cargo.lock new/firmware/moonblokz-node-rp2040/
(cd old/moonblokz-node-rp2040; cargo build --release -j5 --no-default-features --features schnorr >../../old.log 2>&1; echo "old exit $?") & (cd new/firmware/moonblokz-node-rp2040; cargo build --release -j5 --no-default-features --features schnorr >../../../new.log 2>&1; echo "new exit $?") & wait
for e in old/moonblokz-node-rp2040 new/firmware/moonblokz-node-rp2040; do arm-none-eabi-size $e/target/thumbv6m-none-eabi/release/moonblokz-node-rp2040 | tail -1; arm-none-eabi-size -A $e/target/thumbv6m-none-eabi/release/moonblokz-node-rp2040 | grep -E '^\.(text|rodata|data|bss|uninit|boot2)'; arm-none-eabi-nm -S --size-sort $e/target/thumbv6m-none-eabi/release/moonblokz-node-rp2040 | awk '{print $2,$3}' | sort | md5; done
diff $W/moonblokz-node-rp2040/Cargo.lock new/firmware/moonblokz-node-rp2040/Cargo.lock

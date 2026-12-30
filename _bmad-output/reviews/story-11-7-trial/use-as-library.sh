# Outside project that uses the trial repositories as git dependencies (D2). TRIAL as in assemble.sh; run after rewire.sh.
cd $TRIAL
for v in mono ws; do mkdir -p use-$v/src; cat > use-$v/Cargo.toml <<T
[package]
name = "my-robot"
version = "0.1.0"
edition = "2024"
[dependencies]
moonblokz-node-runtime = { git = "file://$TRIAL/$v", default-features = false, features = ["schnorr", "block-size-2015"] }
moonblokz-radio-lib = { git = "file://$TRIAL/$v", default-features = false, features = ["radio-device-rp-lora-sx1262", "memory-config-medium"] }
T
printf '#![no_std]\npub use moonblokz_node_runtime as node;\npub use moonblokz_radio_lib as radio;\n' > use-$v/src/lib.rs
( cd use-$v; cargo build --release --target thumbv6m-none-eabi -j5 > out.log 2>&1; echo "$v device exit $?"; grep -E "^(warning: skipping|error|warning: .*(patch|profile))" out.log | sort | uniq -c | head -8; grep -cE '^name = "moonblokz' Cargo.lock; grep -E 'moonblokz/|trial2' Cargo.lock | sort -u | head -3 ) & done; wait

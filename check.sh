#!/usr/bin/env bash
# The checks of this repository, one group at a time. GitHub calls the same
# groups (.github/workflows/check.yml); nothing is checked there that cannot
# be started here.
#
#   ./check.sh fmt                 formatting of every crate
#   ./check.sh crates SCHEME       tests and clippy of the crates with a scheme
#   ./check.sh blockchain SCHEME   the blockchain, with and without `logging`
#   ./check.sh device SCHEME       node runtime and firmware for the RP2040
#   ./check.sh other               VM, radio library, storage features, bench tool
#   ./check.sh simulator           builds and tests the radio simulator
#   ./check.sh miri                the in-place constructors under Miri
#   ./check.sh library             an outside project that uses the crates by git
#   ./check.sh code-changed BASE   says whether anything but texts changed
#
# SCHEME is schnorr, bls-min-sig or bls-min-pk: the schemes exclude each other,
# so there is no `cargo test --workspace`. `library` sees committed files only.
set -euo pipefail
ROOT=$(cd "$(dirname "$0")" && pwd)
THUMB=thumbv6m-none-eabi
# Unoptimised tests need more than the 2 MB a test thread gets by default
# (since Rust 1.101 at the latest). Says nothing about the stack of a device.
export RUST_MIN_STACK=4194304

run() { # FOLDER COMMAND...
  echo "== $1: ${*:2}"
  (cd "$ROOT/$1" && "${@:2}")
}

test_and_clippy() { # CRATE FEATURES [ARGUMENTS OF cargo test]
  local features=(--no-default-features --features "$2")
  run "crates/$1" cargo test ${3:+"$3"} "${features[@]}"
  run "crates/$1" cargo clippy --all-targets "${features[@]}" -- -D warnings
}

scheme() {
  case ${1:-} in
    schnorr) KEY=32 ;; bls-min-sig) KEY=96 ;; bls-min-pk) KEY=48 ;;
    *) echo "a scheme is missing: schnorr, bls-min-sig or bls-min-pk" >&2; exit 2 ;;
  esac
  S=$1
}

group=${1:-}
case $group in crates | blockchain | device | code-changed) most=2 ;; *) most=1 ;; esac
[ $# -le $most ] || { echo "too many arguments: $*" >&2; exit 2; }
case $group in
  fmt)
    manifests=$(git -C "$ROOT" ls-files 'crates/*Cargo.toml' 'firmware/*Cargo.toml' 'tools/*Cargo.toml')
    for manifest in $manifests; do
      run "$(dirname "$manifest")" cargo fmt --check
    done
    ;;
  crates)
    scheme "${2:-}"
    for crate in chain-types configuration node-runtime; do
      test_and_clippy "moonblokz-$crate" "$S,block-size-2015"
    done
    for crate in vote mempool; do
      test_and_clippy "moonblokz-$crate" "$S,block-size-2015"
      test_and_clippy "moonblokz-$crate" "$S,block-size-2015,logging"
    done
    test_and_clippy moonblokz-crypto-lib "$S"
    run crates/moonblokz-configuration cargo test -p moonblokz-config-encoder --no-default-features --features "$S"
    run crates/moonblokz-configuration cargo clippy -p moonblokz-config-encoder --all-targets --no-default-features --features "$S" -- -D warnings
    for backend in backend-memory backend-rp2040; do
      test_and_clippy moonblokz-storage "$backend,$S,block-size-2015"
    done
    ;;
  blockchain)
    scheme "${2:-}"
    test_and_clippy moonblokz-blockchain "$S,block-size-2015" --lib
    test_and_clippy moonblokz-blockchain "$S,block-size-2015,logging" --lib
    ;;
  device)
    scheme "${2:-}"
    # Dummies of the right size: these builds are never flashed.
    baked=$(mktemp -d)
    trap 'rm -rf "$baked"' EXIT
    head -c "$KEY" /dev/zero > "$baked/key"
    head -c 64 /dev/zero > "$baked/config"
    export MOONBLOKZ_NODE_ZERO_PUBLIC_KEY=$baked/key MOONBLOKZ_GENESIS_CHAIN_CONFIG=$baked/config
    run crates/moonblokz-node-runtime cargo build --release --target $THUMB --no-default-features --features "$S,block-size-2015"
    for features in "$S" "$S,logging"; do
      run firmware/moonblokz-node-rp2040 cargo build --release --no-default-features --features "$features"
      run firmware/moonblokz-node-rp2040 cargo clippy --release --no-default-features --features "$features" -- -D warnings
    done
    # The build that footprint.py measures
    run firmware/moonblokz-node-rp2040 cargo clippy --release --no-default-features --features "$S,logging,radio-footprint" -- -D warnings
    ;;
  other)
    run crates/moonblokz-vm cargo test --workspace
    run crates/moonblokz-vm cargo clippy --workspace --all-targets -- -D warnings
    # The radio library in every form it is used in: each memory profile, the
    # two devices of a computer, and the device of the board.
    for features in radio-device-echo,memory-config-{small,medium,large} \
      radio-device-simulator,memory-config-large,connection-matrix-logging; do
      run crates/moonblokz-radio-lib cargo test --lib --no-default-features --features "$features"
      run crates/moonblokz-radio-lib cargo clippy --all-targets --no-default-features --features "$features" -- -D warnings
    done
    run crates/moonblokz-radio-lib cargo test --doc --no-default-features --features radio-device-echo,memory-config-large
    for profile in small medium large; do
      run crates/moonblokz-radio-lib cargo clippy --lib --target $THUMB --no-default-features \
        --features "radio-device-rp-lora-sx1262,memory-config-$profile" -- -D warnings
    done
    run crates/moonblokz-storage ./scripts/check_backend_features.sh
    run firmware/moonblokz-node-rp2040 python3 tools/bench/test_bench.py
    ;;
  simulator)
    # No clippy yet: it has about 80 findings (deferred-work.md).
    run tools/moonblokz-radio-simulator cargo build
    run tools/moonblokz-radio-simulator cargo test
    ;;
  miri)
    for crate in blockchain mempool vote; do
      log=$(mktemp)
      run "crates/moonblokz-$crate" cargo +nightly miri test init_ | tee "$log"
      # A filter that matches no test passes too.
      grep -qE '^test result: ok\. [1-9]' "$log" || { echo "no construction test ran" >&2; exit 1; }
      rm "$log"
    done
    ;;
  library)
    project=$(mktemp -d)
    trap 'rm -rf "$project"' EXIT
    for radio in radio-device-rp-lora-sx1262 radio-device-echo; do
      mkdir -p "$project/$radio/src"
      cat > "$project/$radio/Cargo.toml" <<T
[package]
name = "my-project"
version = "0.1.0"
edition = "2024"

[dependencies]
moonblokz-node-runtime = { git = "file://$ROOT", default-features = false, features = ["schnorr", "block-size-2015"] }
moonblokz-radio-lib = { git = "file://$ROOT", default-features = false, features = ["$radio", "memory-config-medium"] }
T
      printf '#![no_std]\npub use moonblokz_node_runtime as node;\npub use moonblokz_radio_lib as radio;\n' > "$project/$radio/src/lib.rs"
    done
    echo "== an outside project for the RP2040"
    (cd "$project/radio-device-rp-lora-sx1262" && cargo build --release --target $THUMB)
    echo "== an outside project for this computer"
    (cd "$project/radio-device-echo" && cargo build --release)
    ;;
  code-changed)
    # Only a list that was read and holds nothing but texts says "false". Not
    # in a pipe: `grep -q` stops early, and a long `git diff` then fails.
    # Pictures count by their folder: the simulator's icons are compiled in.
    # `--no-renames`: otherwise a file that moved shows its new place only.
    texts='\.(md|html)$|^LICENSE$|^(docs|moonblokz-info|moonblokz-model|_bmad|_bmad-output)/'
    code=true
    if files=$(git -C "$ROOT" diff --no-renames --name-only "${2:-none}" HEAD -- 2>/dev/null) &&
      [ -z "$(grep -vE "$texts" <<< "$files")" ]; then
      code=false
    fi
    echo "code=$code"
    ;;
  *)
    sed -n '2,/^set /{/^#/p;}' "$0"
    exit 2
    ;;
esac

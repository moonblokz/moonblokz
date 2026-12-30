Story 6.16 AC6: QEMU instruction counts and painted stacks of the final
moonblokz-crypto trait, one firmware per scheme.

Rebuild: put main.rs under src/, set `build` in Cargo.toml to a copy of
../bls-common/build.rs (with memory-qemu.x / memory-rp2040.x beside it), keep
the thumbv6m .cargo/config.toml (-Tlink.x, --nmagic), then
  cargo build --release --features <scheme>,qemu
  ../bls-common/runq.sh target/thumbv6m-none-eabi/release/final 3000
QEMU mps2-an385 -icount shift=0; thumbv6m code on the Cortex-M3 model.

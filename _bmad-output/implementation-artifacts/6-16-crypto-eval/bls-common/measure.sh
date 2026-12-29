#!/bin/sh
# usage: measure.sh <candidate-dir> [extra cargo args...]   (run from anywhere)
set -e
D=$1; shift
cd "$D"; N=$(basename "$D")
cargo build --release "$@" 2>&1 | grep -E "^(error|warning: unused)" -A8 | head -40 || true
ELF=target/thumbv6m-none-eabi/release/$N
echo "== sizes ($N $*)"
arm-none-eabi-size -A $ELF | awk '$1 ~ /^\.(vector_table|text|rodata|data|bss|uninit)$/ {print; if ($1!=".bss" && $1!=".uninit") f+=$2; if ($1==".data"||$1==".bss"||$1==".uninit") r+=$2} END {print "FLASH(vt+text+rodata+data)=" f "  RAM(static data+bss)=" r}'
arm-none-eabi-objdump -d --no-show-raw-insn $ELF > /tmp/bls_$N.dis
echo "== static stack (stack_depth.py)"
python3 -I /Users/slp/moonblokz/tools/footprint/stack_depth.py /tmp/bls_$N.dis op_keygen op_sign op_sig_deser op_pk_deser op_verify op_aggregate op_verify_agg | grep "^== op"
cargo build --release --features qemu --target-dir target-qemu "$@" 2>&1 | grep -E "^error" -A8 | head -20 || true
echo "== qemu (thumbv6m code on Cortex-M3 model, icount shift=0)"
/Users/slp/.claude/jobs/35354130/tmp/cryptoeval/bls/common/runq.sh target-qemu/thumbv6m-none-eabi/release/$N 1800

#!/bin/bash
# usage: run.sh <candidate-dir> <label> [extra features comma list]
# Builds RP2040 link/size build + QEMU bench build, prints sizes and QEMU results.
set -e
S=/Users/slp/.claude/jobs/35354130/tmp/cryptoeval/schnorr
D=$S/$1; L=$2; F=$3
cd $D
BIN=$(grep -m1 '^name' Cargo.toml | sed 's/.*"\(.*\)"/\1/')
FA=""; [ -n "$F" ] && FA="--features $F"
cargo build --release $FA --target-dir target-$L >/dev/null 2>$S/logs/$L.build.log || { tail -30 $S/logs/$L.build.log; exit 1; }
ELF=target-$L/thumbv6m-none-eabi/release/$BIN
cp $ELF $S/elf/$L.elf
arm-none-eabi-size -A $ELF | awk -v L=$L '/^\.(vector_table|text|rodata|data|bss|uninit)/{a[$1]=$2} END{fl=a[".vector_table"]+a[".text"]+a[".rodata"]+a[".data"]; printf "SIZE %s flash=%d text=%d rodata=%d data=%d bss=%d\n", L, fl, a[".text"], a[".rodata"], a[".data"], a[".bss"]}'
BF="bench"; [ -n "$F" ] && BF="bench,$F"
cargo build --release --features $BF --target-dir target-$L-bench >/dev/null 2>$S/logs/$L.bench.build.log || { tail -30 $S/logs/$L.bench.build.log; exit 1; }
qemu-system-arm -M mps2-an385 -cpu cortex-m3 -nographic -monitor none -serial none -icount shift=0 \
  -semihosting-config enable=on,target=native -kernel target-$L-bench/thumbv6m-none-eabi/release/$BIN | sed "s/^/$L /" | tee $S/logs/$L.qemu.log

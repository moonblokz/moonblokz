#!/bin/sh
# usage: runq.sh <elf> [seconds]
T=${2:-1500}
qemu-system-arm -M mps2-an385 -cpu cortex-m3 -nographic -monitor none -serial none \
  -semihosting-config enable=on,target=native -icount shift=0 -kernel "$1" &
P=$!
( sleep $T; kill $P 2>/dev/null ) &
W=$!
wait $P; RC=$?
kill $W 2>/dev/null
exit $RC

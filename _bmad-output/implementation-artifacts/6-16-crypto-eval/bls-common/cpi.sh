#!/bin/sh
# usage: cpi.sh <elf> <tb_lines> <skip_lines>
ELF=$(cd "$(dirname "$1")" && pwd)/$(basename "$1")
F=$(mktemp -u /tmp/blscpi.XXXXXX); mkfifo "$F"
qemu-system-arm -M mps2-an385 -cpu cortex-m3 -nographic -monitor none -serial none \
  -semihosting-config enable=on,target=native -icount shift=0 -d in_asm,exec,nochain \
  -kernel "$ELF" 2>"$F" 1>/dev/null &
P=$!
python3 -I /Users/slp/.claude/jobs/35354130/tmp/cryptoeval/bls/common/cpi.py "$2" "$3" < "$F"
kill $P 2>/dev/null; wait $P 2>/dev/null
rm -f "$F"

#!/usr/bin/env bash
# Story 11.7: has anything changed in the old folder since it was carried over?
# Run before each push and at the end of the story; every line it prints has to
# be carried into this repository or explained.
O=/Users/slp/moonblokz; N=$(cd "$(dirname "$0")/../.." && pwd); bad=0
say() { echo "$1"; bad=1; }
# The planning material, against the commit at the time of the copy.
c=$(git -C $O diff --name-only 1696920df80891060bd9b7d5e02702728a44520f; git -C $O ls-files -o --exclude-standard)
[ -z "$c" ] || say "changed in the old planning material: $c"
# The fourteen repositories, against the commits named in the merge messages.
for d in chain-types crypto-lib vm configuration vote mempool storage blockchain radio-lib node-runtime node-rp2040 radio-simulator info model; do
  r=$O/moonblokz-$d; git -C $r fetch -q origin
  was=$(git -C "$N" log --grep="^petersallai/moonblokz-$d is " --format=%B | sed -n "s|^petersallai/moonblokz-$d is \([0-9a-f]*\)\.|\1|p" | head -1)
  [ -n "$was" ] || say "$d: no import commit found"
  for b in main origin/main; do [ "$(git -C $r rev-parse $b)" = "$was" ] || say "$d: $b is no longer $was"; done
  [ -z "$(git -C $r status --porcelain)" ] || say "$d: uncommitted changes"
done
[ $bad = 0 ] && echo "nothing to carry over"
exit $bad

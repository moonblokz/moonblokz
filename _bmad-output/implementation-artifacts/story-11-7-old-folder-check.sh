#!/usr/bin/env bash
# Story 11.7: has anything changed in the old folder since it was carried over?
# Run before each push and at the end of the story; every line it prints has to
# be carried into this repository or explained.
O=/Users/slp/moonblokz; N=$(cd "$(dirname "$0")/../.." && pwd); bad=0
say() { echo "$1"; bad=1; }
# The planning material, against the commit at the time of the copy.
c=$(git -C $O diff --name-only 466f7ddca56ecda49f6ee5841a55c6f42e6b5f57 && git -C $O ls-files -o --exclude-standard) || say "the old planning material could not be read"
[ -z "$c" ] || say "changed in the old planning material: $c"
# The fourteen repositories, against the commits named in the merge messages.
for d in chain-types crypto-lib vm configuration vote mempool storage blockchain radio-lib node-runtime node-rp2040 radio-simulator info model; do
  r=$O/moonblokz-$d; git -C $r fetch -q origin || say "$d: fetch failed"
  was=$(git -C "$N" log --grep="^petersallai/moonblokz-$d is " --format=%B | sed -n "s|^petersallai/moonblokz-$d is \([0-9a-f]*\)\.|\1|p" | head -1)
  [ -n "$was" ] || say "$d: no import commit found"
  for b in main origin/main; do [ "$(git -C $r rev-parse $b)" = "$was" ] || say "$d: $b is no longer $was"; done
  # Work on another branch that was never merged into main.
  o=$(git -C $r log --oneline --branches --remotes --not main origin/main) || say "$d: branches could not be read"
  [ -z "$o" ] || say "$d: commits outside main: $o"
  [ -z "$(git -C $r status --porcelain)" ] || say "$d: uncommitted changes"
done
[ $bad = 0 ] && echo "nothing to carry over"
exit $bad

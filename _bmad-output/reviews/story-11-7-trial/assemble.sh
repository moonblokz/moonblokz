# Trial of Story 11.7 (2026-12-29). Usage: TRIAL=<empty folder outside the workspace> bash assemble.sh
# Works on clones only and pushes nothing. Order: assemble.sh, rewire.sh, footprint-compare.sh.
: "${TRIAL:?set TRIAL}"
set -euo pipefail
T=$TRIAL; mkdir -p $T/src; cd $T
python3 -m venv venv >/dev/null; ./venv/bin/pip -q install git-filter-repo 2>&1 | tail -1
W=/Users/slp/moonblokz
one(){ r=$1; d=moonblokz-$r
 case $r in node-rp2040) p=firmware;; radio-simulator) p=tools;; *) p=crates;; esac
 git clone -q --no-local --single-branch --branch main $W/$d src/$d
 (cd src/$d; git rev-parse HEAD > ../$d.oldhead; git rev-parse HEAD^{tree} > ../$d.oldtree
 R=$d ../../venv/bin/git-filter-repo --force --quiet --to-subdirectory-filter $p/$d --message-callback "
import re
return re.sub(rb'(?<![\w/])#(\d+)\b', rb'petersallai/$d#\1', message)"
 echo "$d commits $(git rev-list --count HEAD) tree-equal $([ $(git rev-parse HEAD:$p/$d) = $(cat ../$d.oldtree) ] && echo yes || echo NO)"); }
for r in chain-types crypto-lib vm configuration vote mempool storage blockchain radio-lib node-runtime node-rp2040 radio-simulator; do one $r & done; wait
git clone -q https://github.com/moonblokz/moonblokz.git mono; cd mono; git config user.name t; git config user.email t@example.invalid
for r in chain-types crypto-lib vm configuration vote mempool storage blockchain radio-lib node-runtime node-rp2040 radio-simulator; do git fetch -q ../src/moonblokz-$r main; git merge -q --allow-unrelated-histories --no-edit -m "Move moonblokz-$r into this repository" FETCH_HEAD; done
git gc -q; echo "total commits $(git rev-list --count HEAD), .git $(du -sh .git | cut -f1)"; ls . crates
echo "history of a file:"; git log --oneline -- crates/moonblokz-blockchain/src/lib.rs | wc -l; git log --format=%s | grep -E '#[0-9]+' | head -3

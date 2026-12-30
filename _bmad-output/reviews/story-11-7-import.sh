#!/bin/bash
# Story 11.7, Task 3: the import of the fourteen repositories with their history.
# Usage: OUT=<empty folder outside the workspace> bash story-11-7-import.sh
# Reads the old checkouts, works on clones only and pushes nothing.
: "${OUT:?set OUT}"
set -euo pipefail
W=/Users/slp/moonblokz
# After #157: the knowledge base and the models go into the root.
ALL="chain-types crypto-lib vm configuration vote mempool storage blockchain radio-lib node-runtime node-rp2040 radio-simulator info model"
place(){ case $1 in node-rp2040) echo firmware/;; radio-simulator) echo tools/;; info|model) echo "";; *) echo crates/;; esac; }
mkdir -p "$OUT/src"; cd "$OUT"
for r in $ALL; do d=moonblokz-$r
  git -C $W/$d fetch -q origin
  [ "$(git -C $W/$d rev-parse main)" = "$(git -C $W/$d rev-parse origin/main)" ] || { echo "$d: main differs from origin/main"; exit 1; }
done; echo "all mains equal origin/main"
python3 -m venv venv; ./venv/bin/pip -q install git-filter-repo
one(){ local r=$1 d=moonblokz-$1 p; p=$(place $1)
  git clone -q --no-local --single-branch --branch main $W/$d src/$d
  local head tree n; head=$(git -C src/$d rev-parse HEAD); tree=$(git -C src/$d rev-parse 'HEAD^{tree}'); n=$(git -C src/$d rev-list --count HEAD)
  (cd src/$d; ../../venv/bin/git-filter-repo --force --quiet --to-subdirectory-filter $p$d --message-callback "
import sys
sys.path.insert(0, '$W/story-11-7-py')
import mentions
return mentions.rewrite(message, b'$d')")
  local same=NO; [ "$(git -C src/$d rev-parse HEAD:$p$d)" = "$tree" ] && same=yes
  echo "$d $head commits $n -> $(git -C src/$d rev-list --count HEAD) tree-equal $same"; }
pids=; for r in $ALL; do one $r & pids="$pids $!"; done; for p in $pids; do wait $p; done
git clone -q https://github.com/moonblokz/moonblokz.git mono; cd mono
git switch -q -c story-11-7-one-repository
for r in $ALL; do d=moonblokz-$r; git fetch -q ../src/$d main
  git merge -q --allow-unrelated-histories --no-edit -m "Move $d into this repository

Its history is rewritten to the new folder; the last commit in
petersallai/$d is $(git -C $W/$d rev-parse main).

Co-Authored-By: Claude Opus 5.6 <noreply@anthropic.com>" FETCH_HEAD
done
echo "commits $(git rev-list --count HEAD)"
for r in $ALL; do d=moonblokz-$r
  [ "$(git rev-parse HEAD:$(place $r)$d)" = "$(git -C $W/$d rev-parse 'main^{tree}')" ] || { echo "$d DIFFERS"; exit 1; }
done; echo "all trees equal the old ones"
echo "merge lines without a repository: $(git log --format=%s | grep -c '^Merge pull request #' || true)"
echo "block or node numbers taken for a pull request: $(git log --format=%B | grep -ciE '(node|block|top|slots?|genesis|decision|blind|edge)[ -]petersallai/' || true)"

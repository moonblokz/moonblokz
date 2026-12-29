# Trial of Story 11.7 (2026-12-29). Usage: TRIAL=<empty folder outside the workspace> bash rewire.sh
# Works on clones only and pushes nothing. Order: assemble.sh, rewire.sh, footprint-compare.sh.
: "${TRIAL:?set TRIAL}"
set -euo pipefail
cd $TRIAL/mono
F=firmware/moonblokz-node-rp2040
sed -i '' 's#"\.\./moonblokz-#"../../crates/moonblokz-#; s#rp-usb-console = { path *= *"../rp-usb-console" }#rp-usb-console = { git = "https://github.com/petersallai/rp-usb-console.git" }#' $F/Cargo.toml tools/moonblokz-radio-simulator/Cargo.toml
sed -i '' 's#"\.\./\.\./\.\./moonblokz-#"../../../../crates/moonblokz-#' $F/tools/parity/Cargo.toml
sed -i '' "s#NODE, '\.\.', 'moonblokz-blockchain'#NODE, '..', '..', 'crates', 'moonblokz-blockchain'#" $F/tools/bench/bench.py
sed -i '' 's#rp-usb-console = { path *= *"../../../rp-usb-console" }#rp-usb-console = { git = "https://github.com/petersallai/rp-usb-console.git" }#' crates/moonblokz-radio-lib/examples/moonblokz-radio-embedded-test/Cargo.toml
git add -A; git commit -qm "Rewire paths"; git show --stat --format= HEAD
grep -rnE 'path *= *"\.\.' --include=Cargo.toml . | grep -v 'crates/moonblokz-[a-z-]*/Cargo.toml'
cd ..; rm -rf ./ws; git clone -q mono ws; cd ws
cat > Cargo.toml <<'T'
[workspace]
resolver = "3"
members = ["crates/*", "crates/moonblokz-vm/tools/*", "crates/moonblokz-configuration/tools/*"]
exclude = ["firmware", "tools", "crates/moonblokz-radio-lib/examples", "crates/moonblokz-storage/examples"]
T
for c in moonblokz-vm moonblokz-configuration; do python3 -I - crates/$c/Cargo.toml <<'P'
import sys,re
p=sys.argv[1]; s=open(p).read(); s=re.sub(r'(?ms)^\[workspace\]\nmembers = .*?\]\n','',s); open(p,'w').write(s)
P
done
python3 -I - <<'P'
import re,glob
s=open('crates/moonblokz-blockchain/Cargo.toml').read()
b=''.join(re.findall(r'(?ms)^\[profile\.dev\.package\.[^\]]+\]\n(?:(?!\[).*\n?)*',s))
for p in glob.glob('crates/*/Cargo.toml'):
    t=open(p).read(); t=re.sub(r'(?ms)^\[profile\.[^\]]+\]\n(?:(?!\[).*\n?)*','',t); open(p,'w').write(t)
open('Cargo.toml','a').write('\n'+b)
P
git add -A; git commit -qm ws
(cargo metadata --format-version 1 >/dev/null) 2>&1 | tail -15; cargo metadata --format-version 1 2>/dev/null | python3 -I -c "import json,sys; d=json.load(sys.stdin); print('packages', len(d['packages']))"

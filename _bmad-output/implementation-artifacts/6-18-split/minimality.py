#!/usr/bin/env python3
"""Story 6.18 AC2: every `pub(super)` token is required. Removes one token at a
time, runs `cargo check` (lib and lib-test, schnorr), expects a failure, and
restores the file byte-for-byte (backup + compare after each restore).
  minimality.py <crate>"""
import glob, os, shutil, subprocess, sys
crate = sys.argv[1]
os.chdir(crate)
feats = ["--no-default-features", "--features", "schnorr,block-size-2016"]
files = sorted(glob.glob("src/api/*.rs") + glob.glob("src/api/tests/*.rs"))
backup = "/Users/slp/.claude/jobs/08217181/tmp/minimality-backup"
os.makedirs(backup, exist_ok=True)
for f in files:
    shutil.copyfile(f, os.path.join(backup, f.replace("/", "__")))
total = needed = 0
unneeded = []
try:
    for f in files:
        orig = open(f, "rb").read()
        lines = orig.decode().split("\n")
        for i, l in enumerate(lines):
            if "pub(super) " not in l:
                continue
            total += 1
            mutated = lines[:i] + [l.replace("pub(super) ", "", 1)] + lines[i + 1:]
            open(f, "w").write("\n".join(mutated))
            ok = all(subprocess.run(["cargo", "check", "--lib", *extra, *feats], capture_output=True).returncode == 0
                     for extra in ([], ["--tests"]))
            open(f, "wb").write(orig)
            assert open(f, "rb").read() == orig, "restore failed " + f
            if ok:
                unneeded.append(f"{f}:{i + 1}: {l.strip()[:90]}")
            else:
                needed += 1
finally:
    for f in files:
        b = open(os.path.join(backup, f.replace("/", "__")), "rb").read()
        if open(f, "rb").read() != b:
            open(f, "wb").write(b)
        assert open(f, "rb").read() == b
print(f"pub(super) tokens: {total}, required: {needed}, removable: {len(unneeded)}")
for u in unneeded:
    print("  REMOVABLE", u)
print("RESTORED-OK")

#!/usr/bin/env python3
"""Self-test of the hardened movecheck.py (Story 6.18 code review): each mutation
must be reported against HEAD; the clean tree must pass. Backs up every touched
file and byte-compares it after restore.
  movecheck_selftest.py <crate>"""
import os, shutil, subprocess, sys
crate = sys.argv[1]
os.chdir(crate)
MC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "movecheck.py")
BK = "/Users/slp/.claude/jobs/08217181/tmp/selftest-backup"
os.makedirs(BK, exist_ok=True)


def check():
    r = subprocess.run([sys.executable, "-I", MC, ".", "HEAD", "WORKTREE"], capture_output=True, text=True)
    return r.stdout.strip().split("\n")[-1]


def sub(path, old, new):
    s = open(path).read()
    assert s.count(old) == 1, (path, old)
    open(path, "w").write(s.replace(old, new))


MUT = [
    ("code joined onto a comment line", "src/api/switch.rs",
     "        // Story 6.6 AC4: the accumulator is Ready-state work.\n        self.approval.clear();",
     "        // Story 6.6 AC4: the accumulator is Ready-state work. self.approval.clear();"),
    ("whitespace inside a string literal", "src/api/tests/restart.rs",
     '"and nothing entered the tree"', '"and nothing  entered the tree"'),
    ("one-element tuple comma removed", "src/api/switch.rs",
     "        self.reentry_due = false;", "        self.reentry_due = (false,);"),
    ("braces of an else block moved", "src/api/admission.rs",
     "            } else {", "            }} else {{"),
    ("#[cfg(test)] dropped above mod tests;", "src/api/mod.rs",
     "#[cfg(test)]\nmod tests;", "mod tests;"),
]
results = []
print("clean tree:", check())
for name, path, old, new in MUT:
    shutil.copyfile(path, os.path.join(BK, path.replace("/", "__")))
    orig = open(path, "rb").read()
    try:
        sub(path, old, new)
        results.append((name, check()))
    finally:
        open(path, "wb").write(orig)
        assert open(path, "rb").read() == orig, "restore failed " + path
# a unit moved from the test tree into production
src, dst = "src/api/tests/mod.rs", "src/api/mod.rs"
o1, o2 = open(src, "rb").read(), open(dst, "rb").read()
try:
    unit = "fn any_nonzero(bytes: &[u8]) -> bool {\n    bytes.iter().any(|value| *value != 0)\n}\n"
    sub(src, unit, "")
    open(dst, "a").write("\n" + unit)
    results.append(("unit moved from tests into production", check()))
finally:
    open(src, "wb").write(o1); open(dst, "wb").write(o2)
    assert open(src, "rb").read() == o1 and open(dst, "rb").read() == o2
for n, r in results:
    print(f"{'CAUGHT ' if 'DIFFERENCES' in r else 'MISSED '} {n}: {r}")
print("after restore:", check())
print("RESTORED-OK")

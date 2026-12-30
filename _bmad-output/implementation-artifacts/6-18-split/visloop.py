#!/usr/bin/env python3
"""Compiler-driven pub(super) discovery for Story 6.18.
  visloop.py <orig_api.rs> <crate> <stage> <vis.txt> [features...]
Regenerates <stage>, runs `cargo check --tests` and plain `cargo check`, maps
privacy / not-found errors to their definitions, appends to vis.txt, repeats."""
import json, os, re, subprocess, sys, collections
HERE = os.path.dirname(os.path.abspath(__file__))
orig, crate, stage, vis = sys.argv[1:5]
feats = sys.argv[5:] or ["schnorr,block-size-2016"]
gen = lambda st: subprocess.check_call([sys.executable, "-I", os.path.join(HERE, "split618.py"), orig, crate, st, vis])

def defs():
    out = subprocess.check_output([sys.executable, "-I", os.path.join(HERE, "split618.py"), orig, crate, "report-defs", vis], text=True)
    d = collections.defaultdict(set)
    for l in out.split("\n"):
        if l.strip():
            f, n = l.split(); d[n].add(f)
    return d

def diags():
    msgs = []
    for f in feats:
        for extra in (["--tests"], []):
            p = subprocess.run(["cargo", "check", "--lib", *extra, "--no-default-features", "--features", f,
                                "--message-format=json"], cwd=crate, capture_output=True, text=True)
            for l in p.stdout.split("\n"):
                if not l.startswith("{"): continue
                j = json.loads(l)
                if j.get("reason") == "compiler-message" and j["message"]["level"] == "error":
                    msgs.append(j["message"])
    return msgs

for rnd in range(12):
    gen(stage)
    subprocess.run(["cargo", "fmt"], cwd=crate)
    ms = diags()
    if not ms:
        print(f"round {rnd}: clean"); sys.exit(0)
    D = defs(); added = []; unknown = []
    for m in ms:
        t = m["message"]; code = (m.get("code") or {}).get("code")
        mm = re.search(r"(?:method|associated function|function|constant|struct|enum|type alias|static|unit struct|tuple struct|trait|value|type|struct, variant or union type|function, tuple struct or tuple variant) `([A-Za-z_0-9]+)`", t)
        fm = re.search(r"field `([A-Za-z_0-9]+)` of struct `(?:[A-Za-z_0-9]+::)*([A-Za-z_0-9]+)", t)
        um = re.search(r"(?:undeclared (?:type|type or module|crate or module)|found module) `([A-Za-z_0-9]+)`", t)
        if fm:
            n, ty = fm.group(1), fm.group(2)
            fs = D.get(ty, set())
            ent = [f"{f} {ty}.{n}" for f in fs]
        else:
            n = (mm or um).group(1) if (mm or um) else None
            fs = D.get(n, set()) if n else set()
            ent = []
            for f in fs:
                if code == "E0624" and n not in D:  # method of a type: Type.method unknown
                    pass
                if f.startswith("tests/") and f not in ("tests/fixtures", "tests/mod") and code in ("E0425", "E0412", "E0422", "E0433", "E0423", "E0531", "E0532"):
                    ent.append(f"fixture {n}")
                else:
                    ent.append(f"{f} {n}")
            if not fs and code == "E0624" and n:
                # a method of a moved impl: find its impl owner via the span's text is hard; record by name
                ent.append(f"METHOD {n}")
        if not ent:
            unknown.append((code, t))
        added += ent
    cur = set(l.strip() for l in open(vis)) if os.path.exists(vis) else set()
    new = sorted(set(added) - cur)
    print(f"round {rnd}: {len(ms)} errors, {len(new)} new entries, {len(unknown)} unmapped")
    for c, t in unknown[:15]:
        print("   UNMAPPED", c, t[:150])
    if not new:
        sys.exit(2)
    with open(vis, "a") as fh:
        fh.write("\n".join(new) + "\n")
sys.exit(3)

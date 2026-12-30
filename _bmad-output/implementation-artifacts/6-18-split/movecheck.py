#!/usr/bin/env python3
"""Story 6.18 AC5 move check (hardened after the code review).

  movecheck.py <crate_dir> <ref_before> [<ref_after>|WORKTREE] [--order]

Compares the multiset of units (items with their doc / attribute / comment
lines, and standalone comment blocks) of `src/api.rs` + `src/api/**.rs`
before and after, keyed by tree (production vs `cfg(test)` tests).

Normalization (a lexer, not a regex over the text):
- whitespace in code is dropped; `//!` lines are dropped (D6 headers);
- a `//` comment keeps its text (whitespace dropped) and ends in a sentinel, so
  code joined onto a comment line is a difference;
- string literals are kept verbatim, except a `\\`-newline continuation and the
  whitespace after it, which Rust itself strips;
- a comma is dropped only when a newline separates it from a closing
  `)` `]` `}` `>` (rustfmt's vertical trailing comma); `(x,)` stays;
- the `pub(super)` / `pub(in crate::api::tests)` tokens are dropped.

Allowed differences: `use` / `mod` statements, the `impl<…> Blockchain<…> {`
header copies (each must equal the original) and their `}`, `//!` lines, and
rustfmt removing the braces of a closure body (`|x| { e }` -> `|x| e`), which is
listed. Extra checks: every `mod tests;` has `#[cfg(test)]` directly above it,
no other inline module exists, attributes attached to `use` / `mod` statements
are compared. `--order`: each file's units keep their relative order in
<ref_before> (meaningful against the single-file `api.rs`).
"""
import collections, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from units import units, name_of, blockchain_impl

crate = "."


def files_at(ref):
    out = {}
    if ref == "WORKTREE":
        for root, _, fs in os.walk(os.path.join(crate, "src")):
            for f in fs:
                p = os.path.relpath(os.path.join(root, f), crate)
                if p == "src/api.rs" or p.startswith("src/api/"):
                    out[p] = open(os.path.join(crate, p)).read()
        return out
    names = subprocess.check_output(["git", "-C", crate, "ls-tree", "-r", "--name-only", ref, "src/"], text=True).split()
    for p in names:
        if p == "src/api.rs" or p.startswith("src/api/"):
            out[p] = subprocess.check_output(["git", "-C", crate, "show", f"{ref}:{p}"], text=True)
    return out


CLOSERS = ")]}>"
RAW = re.compile(r'b?r(#*)"')
CHAR = re.compile(r"'(\\u\{[0-9a-fA-F]+\}|\\.|[^\\'\n])'")


def norm(lines):
    t = "\n".join(l for l in lines if not l.lstrip().startswith("//!"))
    t = t.replace("pub(super) ", "").replace("pub(in crate::api::tests) ", "")
    out, i, n = [], 0, len(t)
    ident = lambda k: k > 0 and (t[k - 1].isalnum() or t[k - 1] == "_")
    while i < n:
        c = t[i]
        if t.startswith("//", i):
            j = t.find("\n", i)
            j = n if j < 0 else j
            out.append(re.sub(r"\s+", "", t[i:j]) + "¶")
            i = j
            continue
        if t.startswith("/*", i):
            j = t.find("*/", i + 2)
            j = n if j < 0 else j + 2
            out.append(re.sub(r"\s+", "", t[i:j]))
            i = j
            continue
        m = RAW.match(t, i)
        if m and not ident(i):
            close = '"' + m.group(1)
            j = t.find(close, m.end())
            j = n if j < 0 else j + len(close)
            out.append(t[i:j])
            i = j
            continue
        if (c == '"' or t.startswith('b"', i)) and not ident(i):
            j = i + (2 if c == "b" else 1)
            buf = [t[i:j]]
            while j < n and t[j] != '"':
                if t[j] == "\\" and j + 1 < n and t[j + 1] == "\n":
                    j += 2
                    while j < n and t[j] in " \t\n\r":
                        j += 1
                    continue
                if t[j] == "\\":
                    buf.append(t[j:j + 2]); j += 2
                    continue
                buf.append(t[j]); j += 1
            buf.append('"')
            out.append("".join(buf))
            i = j + 1
            continue
        if c == "'":
            m = CHAR.match(t, i)
            if m:
                out.append(m.group(0)); i = m.end()
                continue
        if c == ",":
            j = i + 1
            while j < n and t[j] in " \t\r\n":
                j += 1
            if j < n and t[j] in CLOSERS and "\n" in t[i + 1:j]:
                i += 1  # rustfmt's vertical trailing comma
                continue
        if c.isspace():
            i += 1
            continue
        out.append(c); i += 1
    return "".join(out)


def collect(files):
    units_, allowed, headers, docs = collections.Counter(), collections.Counter(), collections.Counter(), collections.Counter()
    where, seq, bad = {}, collections.defaultdict(list), []
    for p, text in sorted(files.items()):
        L = text.split("\n")
        if L and L[-1] == "":
            L = L[:-1]
        docs.update(l.strip() for l in L if l.lstrip().startswith("//!"))
        test_file = p.startswith("src/api/tests/")
        regions, cuts = [], []
        for hs, bs, cl in blockchain_impl(L):
            headers[norm(L[hs:bs])] += 1
            cuts.append((hs, cl + 1)); regions.append((bs, cl, 4, test_file))
        for i, l in enumerate(L):
            if l == "mod tests {":
                close = max(j for j in range(i, len(L)) if L[j] == "}")
                start = i - 1 if i > 0 and L[i - 1] == "#[cfg(test)]" else i
                if start == i:
                    bad.append(f"{p}:{i + 1}: inline `mod tests {{` without #[cfg(test)]")
                cuts.append((start, close + 1)); regions.append((i + 1, close, 4, True))
            elif l.strip() == "mod tests;":
                if i == 0 or L[i - 1].strip() != "#[cfg(test)]":
                    bad.append(f"{p}:{i + 1}: `mod tests;` without #[cfg(test)] directly above")
            elif re.match(r"^(pub(\([a-z:_ ]+\))? )?mod \w+\s*\{", l):
                bad.append(f"{p}:{i + 1}: unexpected inline module `{l.strip()}`")
        lo = 0
        for a, b in sorted(cuts):
            regions.append((lo, a, 0, test_file)); lo = b
        regions.append((lo, len(L), 0, test_file))
        for a, b, ind, tree in sorted(regions):
            if a >= b:
                continue
            for s, e, d in units(L, a, b, ind):
                kind = name_of(L[d]) if d is not None else None
                if kind in ("use", "mod"):
                    allowed[norm(L[s:e])] += 1
                    prefix = [x for x in L[s:d] if not (x.strip() == "#[cfg(test)]" and L[d].strip() == "mod tests;")]
                    pn = norm(prefix)
                    if pn:
                        units_[(tree, pn)] += 1
                        where.setdefault((tree, pn), f"{p}:{s + 1}")
                        seq[p].append((tree, pn))
                    continue
                n = norm(L[s:e])
                if not n:
                    continue
                units_[(tree, n)] += 1
                where.setdefault((tree, n), f"{p}:{s + 1}")
                seq[p].append((tree, n))
    return units_, allowed, headers, docs, where, seq, bad


def main():
    global crate
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    ORDER = "--order" in sys.argv
    crate, ra = args[0], args[1]
    rb = args[2] if len(args) > 2 else "WORKTREE"
    ua, aa, ha, da, wa, sa, ba = collect(files_at(ra))
    ub, ab, hb, db, wb, sb, bb = collect(files_at(rb))
    bad = 0
    for msg in bb:
        print("STRUCTURE:", msg); bad += 1
    if not ha:
        print("HEADER: no `impl<…> Blockchain<…>` header found before"); bad += 1
    for h in hb:
        if h not in ha:
            print("HEADER differs:", h[:120]); bad += 1
    lost = da - db
    if lost:
        print("//! lines lost:", list(lost)[:5]); bad += 1
    only_a, only_b = ua - ub, ub - ua
    strip = lambda x: x.replace("{", "").replace("}", "")


    def closure_brace_only(x, y):
        """y is x with the braces of k closure bodies removed (`|..|{e}` -> `|..|e`)."""
        if strip(x) != strip(y):
            return False
        k = x.count("|{") - y.count("|{")
        return k > 0 and x.count("{") - y.count("{") == k and x.count("}") - y.count("}") == k


    braces = 0
    lb = collections.defaultdict(list)
    for key in list(only_b.elements()):
        lb[(key[0], strip(key[1]))].append(key)
    for key in list(only_a.elements()):
        cands = lb.get((key[0], strip(key[1])), [])
        m = next((c for c in cands if closure_brace_only(key[1], c[1]) or closure_brace_only(c[1], key[1])), None)
        if m:
            cands.remove(m)
            only_a[key] -= 1; only_b[m] -= 1
            print(f"~ rustfmt closure-brace re-wrap: {wa[key]} -> {wb[m]}"); braces += 1
    for key, c in (+only_a).items():
        print(f"- only before x{c} [{'test' if key[0] else 'prod'}] ({wa[key]}): {key[1][:160]}"); bad += 1
    for key, c in (+only_b).items():
        print(f"+ only after  x{c} [{'test' if key[0] else 'prod'}] ({wb[key]}): {key[1][:160]}"); bad += 1

    order_bad = 0
    if ORDER:
        pos = collections.defaultdict(list)
        k = 0
        for p in sorted(sa):
            for key in sa[p]:
                pos[(key[0], strip(key[1]))].append(k); k += 1
        for p in sorted(sb):
            last = -1
            for key in sb[p]:
                nxt = next((x for x in pos.get((key[0], strip(key[1])), []) if x > last), None)
                if nxt is None:
                    print(f"ORDER: {p}: unit out of original order: {key[1][:100]}"); order_bad += 1
                else:
                    last = nxt
        bad += order_bad
    print(f"units before {sum(ua.values())}, after {sum(ub.values())}; use/mod before {sum(aa.values())}, "
          f"after {sum(ab.values())}; impl headers before {sum(ha.values())}, after {sum(hb.values())}")
    print(f"rustfmt closure-brace re-wraps: {braces}" + (f"; order violations: {order_bad}" if ORDER else ""))
    print("MOVE CHECK:", "CLEAN" if bad == 0 else f"{bad} DIFFERENCES")
    sys.exit(1 if bad else 0)


if __name__ == "__main__":
    main()

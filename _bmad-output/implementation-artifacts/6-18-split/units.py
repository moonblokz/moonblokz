"""Shared unit parser for Story 6.18 (split generator + move check).

A *unit* is an item (fn / struct / enum / const / static / type / impl / use /
trait) together with the doc, attribute and comment lines directly above it and
the blank lines after it, or a standalone comment block (a story banner).
Units partition a region losslessly: concatenating them gives the region back.
"""
import re

DECL = r"(pub(\([a-z:_ ]+\))? )?(const fn|unsafe fn|async fn|fn|struct|enum|impl|const|static|type|use|trait|mod|macro_rules!)\b"


def is_comment(line, pad):
    return re.match("^" + pad + r"//(?!!)", line) is not None


def is_attached_prefix(line, pad):
    return re.match("^" + pad + r"(//(?!!)|#\[)", line) is not None


def unit_starts(lines, lo, hi, indent):
    """0-based start indices of the units in lines[lo:hi] at `indent`."""
    pad = " " * indent
    decl = re.compile("^" + pad + DECL)
    starts = set()
    i = lo
    while i < hi:
        l = lines[i]
        if decl.match(l):
            j = i
            while j - 1 >= lo and is_attached_prefix(lines[j - 1], pad):
                j -= 1
            starts.add(j)
        i += 1
    # standalone comment blocks (banners): a comment block at this indent that
    # is followed by a blank line (it may follow an item's closing `}` directly).
    i = lo
    while i < hi:
        if is_comment(lines[i], pad) and (i == lo or not is_comment(lines[i - 1], pad)):
            j = i
            while j < hi and is_comment(lines[j], pad):
                j += 1
            if j >= hi or lines[j].strip() == "":
                starts.add(i)
            i = j
        else:
            i += 1
    return sorted(starts)


def units(lines, lo, hi, indent):
    """List of (start, end_exclusive, decl_index_or_None) covering lines[lo:hi].
    A leading run before the first unit is returned as a unit with decl None."""
    st = unit_starts(lines, lo, hi, indent)
    pad = " " * indent
    decl = re.compile("^" + pad + DECL)
    out = []
    if not st or st[0] > lo:
        out.append((lo, st[0] if st else hi, None))
    for k, s in enumerate(st):
        e = st[k + 1] if k + 1 < len(st) else hi
        d = next((i for i in range(s, e) if decl.match(lines[i])), None)
        # a decl belongs to this unit only if it sits in its attached prefix run
        if d is not None:
            j = s
            while j < d and is_attached_prefix(lines[j], pad):
                j += 1
            if j != d:
                d = None
        out.append((s, e, d))
    assert sum(e - s for s, e, _ in out) == hi - lo
    return out


def name_of(line):
    t = line.strip()
    t = re.sub(r"^pub(\([a-z:_ ]+\))? ", "", t)
    if t.startswith("impl"):
        rest = t[4:]
        if rest.startswith("<"):
            depth, k = 0, 0
            for k, ch in enumerate(rest):
                if ch == "<":
                    depth += 1
                elif ch == ">":
                    depth -= 1
                    if depth == 0:
                        break
            rest = rest[k + 1:]
        rest = rest.strip()
        m = re.search(r"\bfor\s+([A-Za-z_][A-Za-z0-9_]*)", rest)
        if m:
            return "impl:" + m.group(1)
        m = re.match(r"([A-Za-z_][A-Za-z0-9_]*)", rest)
        return "impl:" + (m.group(1) if m else "?")
    if t.startswith("use ") or t.startswith("mod "):
        return t.split()[0]
    m = re.search(r"\b(?:fn|struct|enum|type|trait|const|static)\s+([A-Za-z_][A-Za-z0-9_]*)", t)
    return m.group(1) if m else "?"


def blockchain_impl(lines):
    """(header_start, body_start, close) of the multi-line `impl<…> Blockchain<…> {`
    blocks in `lines`, 0-based; close is the index of its `}` line."""
    out = []
    i = 0
    while i < len(lines):
        if lines[i] == "impl<":
            j = i
            while lines[j] != "{":
                j += 1
            if any("Blockchain<" in lines[k] for k in range(i, j)):
                c = j + 1
                while lines[c] != "}":
                    c += 1
                out.append((i, j + 1, c))
                i = c
        i += 1
    return out

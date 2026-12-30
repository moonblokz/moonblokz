#!/usr/bin/env python3
"""Generates story-7-3-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 7.3, FR14
ready-state transaction intake and the per-block rules it completes: the fee
policy and the registration price (DEC-181, DEC-311, DEC-312, DEC-355), the
DEC-174 anchor lower bound, the DEC-190 self-vote restriction, the DEC-196
`< W` UTXO bound, the FR6 window duplicate check (DEC-349, keys DEC-354), the
intake dry-run with its reason -> outcome table (DEC-350, DEC-352, DEC-353),
the mempool link (DEC-351) and the registration's anchor (DEC-356).
State: dev-story complete on `story-7-3-intake` in six repositories; the code
review has not run yet.

Code lines come verbatim from git (`<main baseline>..story-7-3-intake` per
repository, scoped to src/, plus docs/ in chain-types and tools/footprint in
node-rp2040; whole function units, old vs new, or git -U3 hunks). The shared
helpers, the CSS / JS scaffolding and the diagram helpers are copied verbatim
from story-7-7-review.gen.py (marked below; it took them from
story-7-2-review.gen.py and reads the same story-6-17 / story-6-12 / story-7-1
constants). Footprint numbers come from story-7-3-review.footprint.json
('base' = main, 'branch' = the story branches, same checkout path). The
worked-example numbers are recomputed here with ports of the code's own
predicates (fee_violates, check_anchor, anchor_below_window,
exceeds_block_room, inclusion_floor, outcome_of) on the schnorr sizes and the
registry defaults read from the branch sources.
Run: python3 -I story-7-3-review.gen.py
"""
import ast, difflib, json, re, subprocess

WS = __file__.rsplit("/", 1)[0]
BC = WS + "/moonblokz-blockchain"
CT = WS + "/moonblokz-chain-types"
CF = WS + "/moonblokz-configuration"
MP = WS + "/moonblokz-mempool"
NR = WS + "/moonblokz-node-runtime"
ND = WS + "/moonblokz-node-rp2040"
KB = WS + "/moonblokz-info"
OUT = WS + "/story-7-3-review.html"
FPJ = WS + "/story-7-3-review.footprint.json"
STORY = WS + "/_bmad-output/implementation-artifacts/7-3-ready-state-transaction-intake-classification.md"
DEFER = WS + "/_bmad-output/implementation-artifacts/deferred-work.md"
BR = "story-7-3-intake"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo] + list(args), text=True)


def short(repo, ref):
    return git(repo, "rev-parse", "--short", ref).strip()


REPOS = (BC, CT, CF, MP, NR, ND)
# The story's baselines (story file, "Baselines"): the diff runs from them, not from a moving main.
BASE = {BC: "f8aa51c", CT: "6ca5ff6", CF: "c661386", MP: "b121a73", NR: "a37e546", ND: "17b65af"}
HEAD = {r: short(r, BR) for r in REPOS}
SCOPE = {BC: ("src",), CT: ("src", "docs"), CF: ("src",), MP: ("src",), NR: ("src",), ND: ("src", "tools/footprint")}
NAME = {BC: "moonblokz-blockchain", CT: "moonblokz-chain-types", CF: "moonblokz-configuration", MP: "moonblokz-mempool",
        NR: "moonblokz-node-runtime", ND: "moonblokz-node-rp2040"}
SHORTN = {BC: "blockchain", CT: "chain-types", CF: "configuration", MP: "mempool", NR: "node-runtime", ND: "node-rp2040"}
assert HEAD == {BC: "4d079f6", CT: "8865ce3", CF: "056be6a", MP: "1713482", NR: "cd1e70d", ND: "9348c64"}, HEAD
# The commits after dev-story: the self-review fix (SELF_REVIEW) on the pre-review head (PRE_REVIEW), then the code-review
# fix (HEAD) on the self-reviewed head. The "Self-review" section diffs PRE_REVIEW..SELF_REVIEW, "Code review" SELF_REVIEW..HEAD.
PRE_REVIEW, SELF_REVIEW = "0e563d2", "01f79ec"
assert git(BC, "rev-parse", "--short", HEAD[BC] + "^").strip() == SELF_REVIEW
assert git(BC, "rev-parse", "--short", SELF_REVIEW + "^").strip() == PRE_REVIEW
MP_PRE_CR = "c47d53a"                                   # the mempool's head before its code-review doc fix
assert git(MP, "rev-parse", "--short", HEAD[MP] + "^").strip() == MP_PRE_CR
for r in REPOS:
    assert short(r, BASE[r]) == BASE[r] and git(r, "merge-base", "--is-ancestor", BASE[r], HEAD[r]) == "", r


def show(repo, ref, path):
    try:
        return subprocess.check_output(["git", "-C", repo, "show", "%s:%s" % (ref, path)], text=True,
                                       stderr=subprocess.DEVNULL).split("\n")
    except subprocess.CalledProcessError:
        return []


def src(repo, path):
    return "\n".join(show(repo, HEAD[repo], path))



# --------------------------------------------------------------------------- shared helpers (verbatim from story-7-7-review.gen.py, which took them from story-7-2-review.gen.py, lines 84-342)
def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def attr(s):
    return esc(s).replace('"', "&quot;")


def nb(n):
    return "{:,}".format(n).replace(",", "&#xA0;")


def _consts(path, names):
    tree = ast.parse(open(path, encoding="utf-8").read())
    return {n.targets[0].id: ast.literal_eval(n.value) for n in tree.body
            if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id in names}


def cl(kind, text, tip=None):
    t = ' data-tip="%s"' % attr(tip) if tip else ""
    return '<div class="cl %s"%s>%s</div>' % (kind, t, esc(text) if text else "&#xA0;")


def numstat(repo, a, b, *paths):
    out = []
    for l in git(repo, "diff", "--numstat", "%s..%s" % (a, b), "--", *paths).strip().split("\n"):
        if not l:
            continue
        x, y, p = l.split("\t")
        out.append((int(x), int(y), p))
    return out


def body_of(lines, name):
    """The whole text of the test function `name` (to its column-0 or column-4 closing brace matching its own indent)."""
    t = "\n".join(lines)
    i = t.index("fn %s(" % name)
    ind = re.search(r"([ ]*)[^\n]*$", t[:i]).group(1)
    return t[i:t.index("\n" + ind + "}\n", i)]


class Bodies(dict):
    def __init__(self, lines):
        super().__init__()
        self.lines = lines

    def __getitem__(self, name):
        return body_of(self.lines, name)


def tests_of(lines):
    names, cur, body, pend = {}, None, [], False
    for l in lines:
        if l.strip() == "#[test]":
            pend = True
            continue
        m = re.match(r"\s*fn (\w+)\(", l)
        if pend and m:
            if cur:
                names[cur] = "\n".join(body)
            cur, body, pend = m.group(1), [l], False
            continue
        if cur is not None:
            body.append(l)
            if l.strip() == "}" and len(l) - len(l.lstrip()) <= 4:
                names[cur] = "\n".join(body)
                cur, body = None, []
    if cur:
        names[cur] = "\n".join(body)
    return names


def all_rs(repo, ref, root="src"):
    try:
        return [p for p in git(repo, "ls-tree", "-r", "--name-only", ref, root).split() if p.endswith(".rs")]
    except subprocess.CalledProcessError:
        return []


def count_tests(repo, ref, root="src"):
    return sum(len(tests_of(show(repo, ref, p))) for p in all_rs(repo, ref, root))


DECL = re.compile(r"^(\s*)(pub(\([a-z]+\))? )?(const |async )?fn (\w+)")


def fn_units(lines):
    stop = next((i for i, l in enumerate(lines) if l.startswith("mod tests")), len(lines))
    out = {}
    for i in range(stop):
        m = DECL.match(lines[i])
        if not m:
            continue
        ind, name = m.group(1), m.group(5)
        h = i
        while not lines[h].rstrip().endswith(("{", ";", "}")):
            h += 1
        if lines[h].rstrip().endswith(";"):
            continue                      # a trait method declaration: no body
        s = i
        while s > 0 and lines[s - 1].strip().startswith(("///", "#[", "//")):
            s -= 1
        e = i
        if not lines[h].rstrip().endswith("}"):
            while lines[e] != ind + "}":
                e += 1
        else:
            e = h                         # a one-line body
        key = name
        while key in out:
            key += "'"
        out[key] = (s, lines[s:e + 1])
    return out


def tip_for(text):
    for sub, tip in TIPS:
        if sub in text:
            return tip
    return None


CTX = 4


def render_seq(seq, collapse=False, keep_docs=False):
    rows = []
    changed = [i for i, (k, _) in enumerate(seq) if k != "ctx"]
    keep = set(range(len(seq)))
    if collapse and changed:
        keep = set()
        for i in changed:
            keep.update(range(max(0, i - CTX), min(len(seq), i + CTX + 1)))
        decl = next((i for i, (_, t) in enumerate(seq) if DECL.match(t) or t.startswith("def ")), 0)
        keep.update(range(decl, decl + 4))          # the signature, not the doc-comment above it
        keep.update(range(len(seq) - 1, len(seq)))
        for i in range(len(seq)):               # never elide a run shorter than 3 lines
            if i not in keep:
                j = i
                while j < len(seq) and j not in keep:
                    j += 1
                if j - i < 3:
                    keep.update(range(i, j))
    i = 0
    while i < len(seq):
        k, t = seq[i]
        if i not in keep:
            j = i
            while j < len(seq) and j not in keep:
                j += 1
            rows.append('<div class="cl el" data-tip="%s">%s</div>' % (
                attr("%d unchanged lines of this function, elided (no changed line inside)." % (j - i)),
                esc("%d unchanged lines" % (j - i))))
            i = j
            continue
        if t.strip().startswith(("///", "//!")) and not keep_docs:
            j = i
            while j < len(seq) and j in keep and seq[j][0] == k and seq[j][1].strip().startswith(("///", "//!")):
                j += 1
            if j - i > 3:
                rows.append('<div class="cl el" data-tip="%s">%s</div>' % (
                    attr("%d doc-comment lines (%s), elided. First line: %s" % (
                        j - i, {"ctx": "unchanged", "add": "added", "del": "removed"}[k], t.strip())),
                    esc(re.match(r"\s*", t).group(0) + "/// %d doc-comment lines" % (j - i))))
                i = j
                continue
        rows.append(cl(k, t, tip_for(t) if k != "ctx" or tip_for(t) else None))
        i += 1
    return "".join(rows)


def diff_seq(old, new):
    seq = []
    for op, i1, i2, j1, j2 in difflib.SequenceMatcher(a=old, b=new, autojunk=False).get_opcodes():
        if op == "equal":
            seq += [("ctx", l) for l in old[i1:i2]]
        else:
            seq += [("del", l) for l in old[i1:i2]] + [("add", l) for l in new[j1:j2]]
    return slide(seq)


def slide(seq):
    """Slide each pure add / del run down while the line after it equals its first line, as git places
    an ambiguous hunk (so a block's added closing brace is the last + line, not the first)."""
    seq = list(seq)
    i = 0
    while i < len(seq):
        k = seq[i][0]
        if k == "ctx":
            i += 1
            continue
        j = i
        while j < len(seq) and seq[j][0] == k:
            j += 1
        if (i == 0 or seq[i - 1][0] == "ctx") and j < len(seq) and seq[j][0] == "ctx" and seq[j][1] == seq[i][1]:
            seq[i], seq[j] = ("ctx", seq[i][1]), (k, seq[j][1])
            i += 1
            continue
        i = j
    return seq


def counts(seq):
    return sum(k == "add" for k, _ in seq), sum(k == "del" for k, _ in seq)


def cid(title):
    return "c-" + re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def card(kind, title, tags, what, why, notes, code, cap, scrutiny=""):
    tg = "".join('<span class="tag %s"%s>%s</span>' % (c, (' data-tip="%s"' % attr(t)) if t else "", esc(x)) for c, x, t in tags)
    nt = ("<ul class=\"notes\">%s</ul>" % "".join("<li>%s</li>" % n for n in notes)) if notes else ""
    return ('<article class="card" id="%s"><header><p class="kicker">%s</p><h4><code>%s</code></h4><div class="tags">%s</div></header>'
            '<div class="expl"><p><span class="lab">What</span>%s</p><p><span class="lab">Why / where it runs</span>%s</p>%s%s</div>'
            '<div class="codewrap"><div class="cap">%s</div><div class="code">%s</div></div></article>'
            % (cid(title), kind, esc(title), tg, what, why, nt, scrutiny, cap, code))


def scrut(level, glyph, head, body):
    return '<div class="scrutiny %s"><span class="glyph">%s</span><div><b>%s</b> %s</div></div>' % (level, glyph, head, body)


def hunk_card(repo, path, kind, title, tags, what, why, pred, notes=(), sc="", base=None, keep_docs=None, head=None):
    base = base or BASE[repo]
    head = head or HEAD[repo]
    keep_docs = base != BASE[repo] if keep_docs is None else keep_docs      # a review delta shows its doc changes whole
    d = git(repo, "diff", "-U3", "%s..%s" % (base, head), "--", path)
    hunks = re.split(r"\n(?=@@)", d)[1:]
    seq, start = [], None
    for h in hunks:
        lines = h.split("\n")
        if not pred(h):
            continue
        st = int(re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", lines[0]).group(1))
        start = start or st
        if seq:
            seq.append(("gap", ""))
        for l in lines[1:]:
            if l.startswith("\\") or l == "":
                continue
            seq.append(({"+": "add", "-": "del", " ": "ctx"}[l[0]], l[1:]))
    assert seq, title
    parts, cur = [], []
    for k, t in seq + [("gap", "")]:
        if k == "gap":
            parts.append(render_seq(cur, keep_docs=keep_docs))
            cur = []
        else:
            cur.append((k, t))
    a, dl = counts([x for x in seq if x[0] != "gap"])
    code = '<div class="cl el">&#x22EF;</div>'.join(p for p in parts if p)
    return card("%s &#xB7; +%d &#x2212;%d" % (kind, a, dl), title, tags, what, why, list(notes), code,
                "%s:%d &#xB7; git diff -U3 hunks, %s &#x2192; %s%s" % (path, start, base, head, " (review delta)" if base != BASE[repo] else ""), sc)


def fp_cell(x, y, better, unit):
    d = y - x
    cls = "flat" if d == 0 else ("better" if (d < 0) == (better == "lower") else "worse")
    ch = ("+" if d > 0 else "&#x2212;") + nb(abs(d)) + ("&#xA0;" + unit if unit else "") if d else "0"
    return '<td class="num gl">%s</td><td class="num">%s</td><td class="num %s">%s</td>' % (nb(x), nb(y), cls, ch)


# --------------------------------------------------------------------------- scaffolding: CSS / JS (verbatim from story-7-7-review.gen.py, which took them from story-7-2-review.gen.py, lines 344-382)
_C = _consts(WS + "/story-6-17-review.gen.py", ("CSS", "SCRIPTS", "EXTRA_CSS"))
_C12 = _consts(WS + "/story-6-12-review.gen.py", ("MY_CSS",))
_T71 = ast.parse(open(WS + "/story-7-1-review.gen.py", encoding="utf-8").read())
_CSS71 = next(n.value.right.value for n in _T71.body if isinstance(n, ast.Assign)
              and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "MY_CSS")
JS = "<script>" + _C["SCRIPTS"].split("</script>\n<script>", 1)[1]   # no mermaid on this page
MY_CSS = _C12["MY_CSS"] + _CSS71 + """
.sites.s4{grid-template-columns:repeat(4,minmax(150px,1fr));min-width:680px}
table.vt{min-width:900px;width:100%}
table.vt td{vertical-align:top;font-variant-numeric:tabular-nums}
table.vt td.n{font-family:var(--mono);font-weight:700;white-space:nowrap}
table.vt td.m{font-family:var(--mono)}
table.vt td.m small,table.vt td small{display:block;color:var(--muted);font-family:var(--sans,system-ui);font-size:.7rem;white-space:normal}
table.vt td.new{background:var(--accent-soft)}
table.vt td.res{font-family:var(--mono);font-weight:700}
table.vt td.old{font-family:var(--mono);color:var(--muted);text-decoration:line-through}
table.vt td.zero{color:var(--risk);font-weight:700;font-family:var(--mono)}
table.vt td.undo{background:var(--surface2);font-family:var(--mono);min-width:150px}
table.vt tr.sep td{border-top:2px solid var(--border)}
table.vt td.ok{color:var(--ok);font-weight:600}table.vt td.no{color:var(--risk);font-weight:600}table.vt td.na{color:var(--muted)}
table.chn{min-width:620px}
table.chn td,table.chn th{text-align:center;font-variant-numeric:tabular-nums}
table.chn td:first-child,table.chn th:first-child{text-align:left}
table.chn td.hit{background:var(--accent-soft);font-weight:700;color:var(--accent)}
table.chn td.skip{color:var(--muted)}
.two{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:14px}
@media (max-width:900px){.two{grid-template-columns:1fr}}
.und.st{border-left-color:var(--warn)}
.vp.st{color:var(--warn);border-color:var(--warn);background:var(--surface)}
.tag.rev{color:var(--accent);border-color:var(--accent);border-style:dashed}
table.rf td small{display:block;color:var(--muted);font-size:.7rem;margin-top:3px}
table.rf{table-layout:fixed;min-width:860px}
table.rf th:nth-child(1){width:180px}table.rf th:nth-child(2){width:48%}
table.rf td{white-space:normal;overflow-wrap:anywhere}
#undecided p.step,#review p.step{margin-top:16px}
table.crd{table-layout:fixed;min-width:900px}
table.crd th:nth-child(1){width:96px}table.crd th:nth-child(2){width:27%}table.crd th:nth-child(3){width:30%}table.crd th:nth-child(5){width:150px}
table.crd td{white-space:normal;overflow-wrap:anywhere;vertical-align:top}
.review-cards{margin-top:14px}
"""
CSS = _C["CSS"].replace("</style>", _C["EXTRA_CSS"] + MY_CSS + "</style>")

# --------------------------------------------------------------------------- diff budget (verbatim from story-7-7-review.gen.py, which took them from story-7-2-review.gen.py, lines 396-436)
def test_start(repo, path):
    """1-based line of the file's `mod tests` at HEAD (whole test files: 0)."""
    if "/tests/" in path or path.endswith("tests.rs"):
        return 0
    lines = show(repo, HEAD[repo], path)
    return next((i + 1 for i, l in enumerate(lines) if l.startswith("mod tests")), 10 ** 9)


def budget():
    """The skill's split of the added lines; a line counts as test code when its new line number lies at or
    below the file's `mod tests` (so a hunk that starts inside the test module is not counted as logic)."""
    b = dict(tot=0, code=0, doc=0, tests=0, misc=0, other=0)
    for repo in REPOS:
        for _, _, path in SRC[repo]:
            t0 = test_start(repo, path)
            n = 0
            for l in git(repo, "diff", "%s..%s" % (BASE[repo], HEAD[repo]), "--", path).split("\n"):
                if l.startswith(("diff --git", "index ", "--- ", "+++ ", "new file", "deleted file")):
                    continue
                if l.startswith("@@"):
                    n = int(re.match(r"@@ -\S+ \+(\d+)", l).group(1))
                    continue
                if l.startswith(" "):
                    n += 1
                    continue
                if not l.startswith("+"):
                    continue
                body = l[1:].strip()
                b["tot"] += 1
                if not path.endswith(".rs"):
                    b["other"] += 1
                elif n >= t0:
                    b["tests"] += 1
                elif body.startswith(("///", "//!")):
                    b["doc"] += 1
                elif body.startswith("//") or body == "" or body.startswith("#["):
                    b["misc"] += 1
                else:
                    b["code"] += 1
                n += 1
    return b



# --------------------------------------------------------------------------- diagram helpers (verbatim from story-7-7-review.gen.py, which took them from story-7-2-review.gen.py, lines 870-886)
def nd(cls, title, body, tip, st="", cond="", sub="", w=None):
    return ('<div class="nd %s"%s data-tip="%s">%s<b>%s</b>%s%s%s</div>'
            % (cls, ' style="flex-grow:%s"' % w if w else "", attr(tip), '<span class="cond">%s</span>' % cond if cond else "", title, body,
               '<span class="sub">%s</span>' % sub if sub else "", '<span class="st">%s</span>' % st if st else ""))


def stk(*nodes, w=None):
    return '<div class="stk"%s>%s</div>' % (' style="flex-grow:%s"' % w if w else "", "".join(nodes))


AR = '<span class="ar" aria-hidden="true"></span>'


def lane(title, sub, crates, *cols):
    return ('<div class="lane"><div class="lh"><b>%s</b><small>%s</small><div>%s</div></div><div class="flow">%s</div></div>'
            % (title, sub, "".join('<span class="cr">%s</span>' % c for c in crates), AR.join(cols)))


# --------------------------------------------------------------------------- procedure helpers (verbatim from story-7-7-review.gen.py, which took them from story-7-2-review.gen.py, lines 1421-1432)
MK = {"m": "matches", "d": "differs", "e": "elsewhere"}
NM = {"n": "new", "c": "changed", "u": "unchanged", "": ""}


def spec(head, items):
    return ('<div class="spec"><span class="sh">%s</span><ul>%s</ul></div>'
            % (head, "".join('<li><span class="mk %s">%s</span>%s</li>' % (k, MK[k], t) for k, t in items)))


def ol(steps):
    return "<ol>%s</ol>" % "".join("<li>%s%s</li>" % ('<span class="nm %s">%s</span>' % (m, NM[m]) if m else "", t) for m, t in steps)



# --------------------------------------------------------------------------- the diff
NS = {r: numstat(r, BASE[r], HEAD[r], *SCOPE[r]) for r in REPOS}
SRC = NS
ADD = sum(a for r in REPOS for a, _, _ in SRC[r])
DEL = sum(d for r in REPOS for _, d, _ in SRC[r])
NFILES = sum(len(SRC[r]) for r in REPOS)
assert {SHORTN[r]: len(SRC[r]) for r in REPOS} == {"blockchain": 39, "chain-types": 2, "configuration": 2, "mempool": 1,
                                                   "node-runtime": 2, "node-rp2040": 3}, {SHORTN[r]: len(SRC[r]) for r in REPOS}
# Outside the scoped paths only the blockchain's manifest moved (the mempool path dependency and its features).
for r in REPOS:
    rest = [p for _, _, p in numstat(r, BASE[r], HEAD[r]) if not p.startswith(SCOPE[r])]
    assert rest == (["Cargo.toml"] if r == BC else []), (SHORTN[r], rest)
B = budget()
assert B["tot"] == ADD, (B, ADD)

COMMITS = []
for repo in REPOS:
    COMMITS += [(SHORTN[repo], c.split(" ", 1)) for c in
                git(repo, "log", "--reverse", "--format=%h %s", "%s..%s" % (BASE[repo], HEAD[repo])).strip().split("\n")]
KB_COMMITS = [("info", c.split(" ", 1)) for c in git(KB, "log", "--reverse", "--format=%h %s", "main..%s" % BR).strip().split("\n")]
NS_KB = numstat(KB, "main", BR)

TC = {r: (count_tests(r, BASE[r]), count_tests(r, HEAD[r])) for r in REPOS}
assert TC[BC] == (616, 673) and TC[MP] == (36, 37), {SHORTN[r]: v for r, v in TC.items()}

def _prod_text(repo, ref, path):
    lines = show(repo, ref, path)
    t = next((i for i, l in enumerate(lines) if l.startswith("mod tests")), len(lines))
    return "\n".join(lines[:t])


# New `unsafe {` blocks in production code: the test oracle `new` adds one `assume_init` after
# Mempool::init; `init` writes the mempool inside its existing unsafe block.
NUNSAFE = sum(_prod_text(r, HEAD[r], p).count("unsafe {") - _prod_text(r, BASE[r], p).count("unsafe {")
              for r in REPOS for _, _, p in SRC[r] if p.endswith(".rs") and "/tests/" not in p and not p.endswith("tests.rs"))
assert NUNSAFE == 1, NUNSAFE

# --------------------------------------------------------------------------- tooltips
TIPS = [
    # intake
    ("len > (block_size_limit as usize).saturating_sub(HEADER_SIZE + 2)", "DEC-223: the transaction must fit an otherwise empty block (header + the 2-byte transaction count). 1 892 B on the 2 016 B schnorr reference chain."),
    ("| R::UtxoUnavailable => O::Deferred,", "DEC-350's Deferred row: an unknown or unseeded node, an unknown vote target, a short balance (DEC-314), a spent UTXO input (DEC-353)."),
    ("Some(reg) if reg.new_node_id() > at.max_known.saturating_add(1) => O::Deferred,", "DEC-355: a registration for a later slot waits; one for a taken slot (<= max) is Rejected."),
    ("R::UtxoUnresolvable if at.failed_utxo_ref >= at.s => O::Deferred,", "DEC-357: a UTXO reference at or above h + 1 is a genuinely missing key - Deferred (Tier 1 refuses it inside a block)."),
    ("if at.failed_utxo_ref >= at.switchable_from =>", "DEC-361: an amount or address-signature mismatch against a block a switch can still replace (>= h - H + 1) is Deferred; below it the content is final: Rejected."),
    ("struct FailureContext {", "What outcome_of reads beyond the reason: the pre-state watermark, the failing UTXO reference, s = h + 1 and the switch bound h - H + 1."),
    (".map_or(s, |horizon| h.saturating_sub(horizon).saturating_add(1)),", "FR58's switch bound: h - H + 1 (saturating); without H only a reference >= s would count, so no content mismatch is deferred."),
    (".is_some_and(|w| floor.saturating_sub(1) > h.saturating_add(w))", "DEC-357 addendum: a highest reference above h + W is Rejected before Tier 1 - FR14's second named exception; it bounds an entry's life to about 2W."),
    ("let future = floor > s;", "A reference at or above h + 1: judged in full (Tier 1, key search, scan, dry-run), then capped at Deferred (DEC-357)."),
    ("floor.max(s),", "Tier 1 at max(h + 1, inclusion floor): a future reference is judged as the block that could first carry it (DEC-357), its DEC-174 span included."),
    ("if (scan_fault || future) && outcome == O::AcceptedToMempool {", "An Accepted dry-run is capped to Deferred under a scan fault or a future reference; every other outcome stands (a forgery is Rejected)."),
    ("Err(_) => return Err(()),", "P2: a broken ancestor walk in the UTXO pre-check is a read fault, never 'unspent' - the scan-fault cap applies."),
    ("R::DuplicatePublicKey => O::AlreadyConfirmed,", "DEC-352 at the dry-run. Defensive: step 3 already answered a registered key, so this row is unreachable at intake."),
    ("_ => O::Rejected,", "Every other reason: signatures, NodeZeroSelfVote, FeeOutOfPolicy, RegistrationPriceMismatch, AnchorBelowWindow, NodeCountExceeded (an id no chain can create, DEC-359), UtxoUnresolvable below h + 1, UtxoAmountMismatch / UtxoSignatureInvalid below the switch bound, the overflows."),
    ("let fee = transaction_fee(&tx, false);", "The FR31 fee the mempool ranks by: the transfer's / registration's fee field (price excluded), Sum(in) - Sum(out) for a complex transaction."),
    ("AddResult::Rejected => O::Rejected,", "FR31 / FR33: an arrival the seeded eviction draw refuses is reported Rejected - a capacity outcome, not a validity verdict (DEC-351)."),
    ("let Some(h) = self.blocks.get(head).map(|entry| entry.sequence()) else {", "A Ready node without its head: Deferred (nothing judged). Nobody decided; unreachable."),
    ("let Some(s) = h.checked_add(1).filter(|s| *s != u32::MAX) else {", "FR53: no block at u32::MAX, so on h >= u32::MAX - 1 every transaction is Rejected. Nobody decided; unreachable."),
    ("|| tx.as_complex().is_some_and(|cx| cx.input_count() == 0)", "A zero-input (carry-forward) complex transaction is Rejected at intake: the block creator's own (FR51). Built without a decision (deferred-work)."),
    ("Ok(utxo_outputs) if utxo_outputs > u32::from(self.enforceable_max_utxo_outputs()) => {", "A transaction with more UTXO outputs than any block may carry can never be included: Rejected. The block-wide cap stays in tier1_gate."),
    ("Err(_) => return O::Rejected,", "Every Tier 1 failure is Rejected now: a future reference is judged at its own inclusion floor, where it is not 'not before the block' (DEC-357)."),
    ("return O::Rejected; // no block can carry it (RD4.2)", "DEC-360 (2): a transaction over the enforceable per-block UTXO-output cap can never be included."),
    (".entries_iter()", "Step 2 before step 3: a transaction in the mempool AND on the chain reports DuplicateInMempool until Story 7.4's FR32 removes confirmed entries."),
    ("let scan_fault = match self.already_confirmed(tx, head, s) {", "Step 3 with the next block's s: the scan stops at max(inclusion floor, s - W + 1)."),
    ("Err(()) => true,", "A read fault in the scan is remembered, not answered (self-review): the dry-run still verifies the signatures."),
    ("if scan_fault && outcome == O::AcceptedToMempool {", "Only an Accepted dry-run is capped to Deferred under a scan fault (the transaction may be on the chain); a forged one stays Rejected (DEC-350)."),
    ("chain_info_count: self.registered_count(true),", "Intake binds the head's served count: block h + 1's pre-state (DEC-312)."),
    ("let projection = Projection::COMPLETE;", "The dry-run judges as a complete projection: every state check on, served chain-info (h + 1's pre-state, R1)."),
    ("match self.apply_transaction(tx, NONE_REF, head, s, &projection, &mut derivation) {", "The shared per-block step for a block at h + 1: idx = NONE_REF (signatures_accepted is false, so every signature is verified), parent = the head."),
    ("self.invert_transaction(tx, head, false);", "The exact inverse the block undo uses (6.6 D4: in-place apply + exact inverse, no working copy)."),
    ("Err(_) => O::Deferred,", "A StorageRead / MissingBlock inside the dry-run: the node's own fault, Deferred (DEC-350)."),
    ("return Ok(self.node_info.key_is_registered(reg.new_public_key()));", "DEC-352: a registered key is Already-confirmed whatever new_node_id - RAM only."),
    ("for ui in cx.inputs().filter_map(|input| input.as_utxo()) {", "DEC-353: an equivalent on the chain spent every UTXO input; one set bit (or an input whose block is not on the ancestry) rules it out with no read."),
    # duplicate.rs / step.rs / tier 1 (the code review)
    ("return x.new_public_key() == y.new_public_key() && x.initializer() == y.initializer();", "DEC-358: the registration's mempool key is (new_public_key, initializer); a copy under another sponsor no longer shuts the genuine one out. On the chain: the key alone (DEC-352)."),
    ("tail => tail.saturating_add(1),", "P4: s - W + 1 once the window has a tail; 0 before, so the scan reaches block #0's genesis self-transfer."),
    ("let mut deferred: Option<(ValidationReason, u32)> = None;", "P1, pass 1: the first curable failure is remembered and reported only after every known-key signature and every UTXO resolution."),
    ("deferred.get_or_insert((ValidationReason::UtxoUnavailable, reference));", "DEC-353: spent (verified below) or no such output - curable, reported after pass 1."),
    ("return Err(fail(derivation, ValidationReason::UtxoSignatureInvalid));", "DEC-361: the UTXO input's address signature has its own reason; failed_utxo_ref names the block intake's zone test reads."),
    ("if let Some((reason, reference)) = deferred {", "End of pass 1: every signature has passed; now the remembered curable failure, with its reference."),
    ("if let Ok(Some(ref_idx)) = self.locate_utxo_source(parent, seq, ui.block_sequence())", "Pass 2's spend: re-finds the block by the RAM ancestor walk - no second read (pass 1 resolved it)."),
    ("} else if vote >= self.max_node_count() {", "DEC-359: a vote target at or above max_node_count can never exist - NodeCountExceeded (Rejected), on the failure path only."),
    ("} else if node_id >= self.max_node_count() {", "DEC-359: an id at or above max_node_count can never exist - NodeCountExceeded (Rejected)."),
    ("return Err(Tier1Failure::DuplicateUtxoInput);", "DEC-359: two UTXO inputs naming one output - decidable from the bytes, so Tier 1 evidence."),
    ("let floor = inclusion_floor(tx).max(self.window_floor(s));", "The window scan from the head down to one above the transaction's highest reference, never below s - W + 1 (self-review)."),
    # duplicate.rs
    ("cx.input_count() != 0 && cx.inputs().all(|input| input.as_balance().is_some())", "DEC-354's balance-only form: at least one input, every input a balance input. A zero-input complex transaction is not balance-only (keyed by bytes)."),
    ("highest.saturating_add(1)", "One above the highest anchor / UTXO reference: Tier 1 puts every reference strictly below the including block."),
    ("return a.as_bytes() == b.as_bytes();", "DEC-354: a UTXO-bearing (or zero-input) complex transaction is keyed by its exact bytes - competing variants coexist; the spent bit allows one inclusion."),
    ("floor = floor.min(inclusion_floor(&tx));", "One scan for the whole block, down to the LOWEST floor among its candidates (then clamped to s - W + 1). The step's anchor check runs later, in the transaction loop."),
    ("if txs.iter().take(i).any(|earlier| same_key(&earlier, &tx)) {", "Pairwise inside the block, no read."),
    ("let floor = floor.max(below).max(self.window_floor(view.sequence()));", "below = the segment start a of a window-anchored FR3 pass (DEC-129: trusted below it), 0 otherwise; never below s - W + 1 (self-review: at most W - 1 blocks)."),
    (".map_or(0, |w| seq.saturating_sub(w).saturating_add(1))", "max(0, s - W) + 1 without underflow, with the held W; no configuration -> 0 (no bound)."),
    ("if entry.sequence() < floor {", "The walk stops below the floor (inclusive of the floor block itself)."),
    ("if entry.payload_type() == PAYLOAD_TYPE_TRANSACTION {", "The cached payload type: a balance, approval, fact or chain-config block costs no read."),
    ("let view = self.view_retained(idx, &mut buf).ok_or(())?;", "One read per transaction block, into this #[inline(never)] frame's 2 KB buffer (DEC-136). A failure is local."),
    ("if steps > MAX_BLOCKS {", "A guard against a cyclic or corrupt parent chain: local Err."),
    # step.rs
    (".block_carries_duplicate(view, parent, below)", "DEC-349: before the transaction loop, so a replayed block is refused before its transaction signatures (the creator signature has run)."),
    ("return Err(invalid(ValidationReason::DuplicateTransaction));", "New exact-evidence reason (I-22)."),
    ("if self.fee_out_of_policy(tx, derivation.chain_info_count) {", "FR56 at the top of every non-genesis transaction - before the anchor, UnseededActor and the signature - at the block's pre-state count (self-review)."),
    ("chain_info_count: self.registered_count(projection.complete),", "Taken once, before the transaction loop: every fee and price of the block reads the block's pre-state, as mined_amount (DEC-312)."),
    ("if self.node_zero_self_votes(tx, projection) {", "DEC-190 in the step, second - also before UnseededActor and the signature."),
    ("if self.anchor_below_window(nt.anchor_sequence(), seq) {", "DEC-174 with the held W, in every phase (Tier 1 enforces it only once W is locked)."),
    ("if self.anchor_below_window(reg.anchor_sequence(), seq) {", "DEC-356 + DEC-174: the registration anchor has the transfer's window."),
    ("if self.anchor_below_window(bi.anchor_sequence(), seq) {", "DEC-174 per balance input, after the earlier inputs applied (the caller inverts the prefix)."),
    ("let seeded = self.node_info.is_seeded(init);", "DEC-350 refinement: the signature now precedes the receiver range and the vote target."),
    ("if self.registration_price_mismatch(", "DEC-312 / DEC-355: after the watermark, so a later slot fails the watermark, never its future price; priced at the block's pre-state count."),
    ("let source = ProjectionChainInfo::at(count);", "A fresh source from the count the caller bound: the block's pre-state in the step, None (declined) in Tier 2."),
    ("ProjectionChainInfo::at(self.registered_count(served))", "The same source as before, now built through the count helper."),
    ("served.then(|| u64::from(self.node_info.max_known_node_id()) + 1)", "Node ids are contiguous: the count is the watermark + 1; None where the source declines."),
    ("Err(UtxoSpendError::Spent(address)) => {", "DEC-353: the output exists but is spent on this ancestry - verify the input against its address before declaring it unavailable."),
    ("Some((address, amount)) if amount == declared_amount => {", "The spent output read once (was: no read, DEC-132)."),
    ("Some(_) => UtxoSpendError::Invalid(ValidationReason::UtxoAmountMismatch),", "A spent output with another amount is now UtxoAmountMismatch (Rejected at intake), not UtxoUnavailable (Deferred)."),
    (".is_some_and(|w| consuming_seq - block_sequence >= w)", "DEC-196 (b): distance < W (was <= W): the dropping tail block is excluded."),
    ("Some(lower) if fee >= lower => {}", "Lower bound inclusive; an overflowing min * size fails (too low)."),
    ("matches!(max.checked_mul(size), Some(upper) if fee > upper)", "Upper bound inclusive; an overflowing max * size holds. An inverted range fails by construction (DEC-311)."),
    ("!source.declined() && fee_violates(transaction_fee(tx, false), tx.len() as u64, min, max)", "A resolution that read a declined chain-info value is skipped (DEC-305 / DEC-340), as mined_amount."),
    ("!source.declined() && price != expected", "DEC-312: equality, not >=."),
    (".is_some_and(|w| anchor < seq.saturating_sub(w))", "anchor < max(0, s - W) without u32 underflow; no configuration -> no bound."),
    ("|| self.node_info.max_known_node_id() == 0", "The watermark NOW - after the block's earlier registrations (the transaction's pre-state, AC7), unlike the fee and the price (the block's)."),
    ("|| !(projection.complete || projection.saw_balance_block)", "Only where the watermark is authoritative (the RegistrationWatermark gate's condition)."),
    ("self.invert_transaction(&tx, parent, is_genesis_zero);", "The per-transaction inverse, now callable alone (intake's undo)."),
    # tier 1 / tier 2
    ("if w.is_some_and(|w| anchor < block_sequence.saturating_sub(w)) {", "DEC-174 in Tier 1, only with the durably locked W (FR9)."),
    ("utxo_outputs += tier1_transaction(&tx, block_sequence, w, node_zero_public_key, crypto)?;", "AC3: the one per-transaction Tier 1, shared with intake."),
    ("check_anchor(reg.anchor_sequence(), block_sequence, w)?;", "DEC-356: a registration's anchor gets the transfer's bounds."),
    ("reg.anchor_sequence() == 0", "Block #0's node-#0 registration carries anchor 0 (FR54 shape)."),
    ("if self.fee_out_of_policy(&tx, None) {", "Tier 2 on a side block: no count, so a chain-info-bound policy declines and is judged at the switch replay (DEC-305); a literal one is judged here."),
    ("&& self.registration_price_mismatch(reg.registration_price(), None)", "The price in Tier 2, judged like mined_amount."),
    ("(outcome, self.next_parent_recovery_call())", "AC1: every return carries the pending parent-recovery deadline (was Idle when not Ready)."),
    (".durable_content()", "Enforceable only after the durable lock (the enforceable_block_size_limit pattern)."),
    ("self.enforceable_active_chain_length(),", "Tier 1's W: Some only once the configuration is durably locked."),
    ("Prng::new(prng_seed).derive_subseed(MEMPOOL_SEED_LABEL),", "DEC-090 / DEC-201: the mempool's FR33 eviction stream, its own sub-seed."),
    # mempool / configuration
    ("if entry.is_deferred && !self.include_deferred {", "One iterator type for both: eligible_iter skips Deferred, entries_iter does not."),
    ("return reg.anchor_sequence();", "DEC-356: a registration now expires by its anchor (was NO_EXPIRY_SEQUENCE)."),
    ("spec_of(parameter::TX_FEE_PER_BYTE_MIN, 8, true, 1),", "DEC-181: default 1 (was 0) - a transaction pays at least its own size."),
]

# --------------------------------------------------------------------------- tags
ADD_T = ("add", "added", None)
MOD_T = ("mod", "modified", None)
T_INT = ("fr", "FR14 intake", "DEC-350: the shared step dry-run at h + 1, cheap-first, one reason -> outcome table.")
T_DUP = ("fr", "window duplicates", "DEC-349: an exact anchor-bounded scan of the ancestry; keys per DEC-354.")
T_KEY = ("fr", "uniqueness keys", "DEC-354: transfer (init, recv, amount, anchor, comment); registration new key; balance-only complex inputs; UTXO-bearing bytes.")
T_FEE = ("fr", "fee policy / price", "FR56, DEC-181, DEC-311 (inverted range admits no fee), DEC-312 (price equality), DEC-355 (watermark before price).")
T_ANC = ("fr", "anchor lower bound", "DEC-174 (I-45): anchor >= max(0, s - W); DEC-356: registrations too.")
T_190 = ("fr", "node-#0 self-vote", "DEC-190 (I-13): node #0 votes 0 only while alone.")
T_UTXO = ("fr", "spent UTXO input", "DEC-353: verify the input before declaring it unavailable; scan only when every UTXO bit is 0. DEC-196: distance < W.")
T_MP = ("fr", "mempool link", "DEC-351: a Blockchain field with two capacity const generics; FR31 add, FR33 refusal.")
T_SIG = ("fr", "signature first", "DEC-350 refinement: the signature before every check a later state can cure.")
T_REG = ("fr", "registration anchor", "DEC-356: anchor_sequence opens the registration body (+4 B).")
T_LOC = ("fr", "local, never evidence", "A failure of the node's own reads is not evidence against the block (FR5 / FR16, DEC-320).")
T_REV = ("rev", "self-review", "Added or changed by the self-review fix commit 01f79ec.")
T_CR = ("rev", "code review", "Added or changed by the code-review fix commit 4d079f6 (DEC-357..361, P1-P8).")
T_CRV = ("fr", "code-review fix", "DEC-357 future references, DEC-358 registration key, DEC-359 never-curable ids / one output twice, DEC-361 the switchable zone; P1-P8.")
E = ""

UNITS = [
    # (repo, path, unit, tags, what, why, notes, scrutiny, collapse, mode)
    (BC, "src/api/transaction_intake.rs", "exceeds_block_room", [ADD_T, T_INT], "DEC-223: <code>len &gt; limit &#x2212; HEADER_SIZE &#x2212; 2</code>.",
     "Step 1 of the classification, with the <b>enforceable</b> block-size limit.", [], E, False, "add"),
    (BC, "src/api/transaction_intake.rs", "outcome_of", [ADD_T, T_INT, T_CR], "The reason &#x2192; outcome table of a dry-run failure, reading a <code>FailureContext</code>: "
     "a UTXO reference &#x2265; <i>h</i> + 1 that cannot resolve is Deferred (DEC-357); an amount or address-signature mismatch at a reference &#x2265; <i>h</i> &#x2212; H + 1 is Deferred, below it Rejected (DEC-361).",
     "Step 4&#x2019;s verdict; the watermark and the switch bound are read before the dry-run.", [],
     scrut("warn", "&#x25B2;", "What a later chain can cure &#x2014; now by position.", "Two rows depend on <i>where</i> the failing UTXO reference lies, carried out of the step in "
           "<code>BlockDerivation::failed_utxo_ref</code>. Verify it is set on every UTXO failure path the rows read (amount, signature, unresolvable, the remembered curable one) and that "
           "a stale value cannot leak: intake builds a fresh derivation per call. An id &#x2265; <code>max_node_count</code> no longer reaches the Deferred rows: the step reports "
           "<code>NodeCountExceeded</code> (DEC-359)."), False, "add"),
    (BC, "src/api/transaction_intake.rs", "classify_and_admit", [ADD_T, T_INT, T_MP], "Classify, then FR31: Accepted / Deferred go to <code>try_add</code> with the fee and the Deferred marker; an FR33 refusal is Rejected.",
     "The Ready body of <code>receive_transaction</code>.", [], E, False, "add"),
    (BC, "src/api/transaction_intake.rs", "classify_transaction", [ADD_T, T_INT, T_DUP, T_SIG, T_CR], "The four steps in DEC-350&#x2019;s cheap-first order; the first that decides wins. "
     "Step 1 rejects a highest reference above <i>h</i> + W and judges Tier 1 at max(<i>h</i> + 1, inclusion floor); a future reference goes on through every step and is capped at Deferred (DEC-357).",
     "One call per received transaction.", [],
     scrut("risk", "&#x26A0;", "The order decides what an entry has proven.", "Steps 2 and 3 answer before any transaction signature (but after Tier 1&#x2019;s proof of possession for a registration); "
           "a transaction in the mempool and on the chain answers DuplicateInMempool (W1, deferred to 7.4). Two flags cap an Accepted dry-run at Deferred &#x2014; a scan fault and a future "
           "reference &#x2014; and nothing else answers before the dry-run, so a Deferred entry is unverified only where its key is missing (DEC-350). Check the horizon uses the held W "
           "(<code>active_chain_length</code>) while Tier 1 takes the enforceable one."), False, "add"),
    (BC, "src/api/transaction_intake.rs", "already_confirmed", [ADD_T, T_INT, T_DUP, T_UTXO], "Registration: the key projection. Balance-only: the window scan. UTXO-bearing: the scan only when every UTXO bit is 0. "
     "The scan stops at <code>max(inclusion_floor, s &#x2212; W + 1)</code>; <code>pub(super)</code> with <i>s</i> for the read-count test. A broken ancestor walk in the UTXO pre-check is <code>Err</code> (P2).",
     "Step 3 of the classification.", [], E, False, "add"),
    (BC, "src/api/duplicate.rs", "is_balance_only", [ADD_T, T_KEY], "A transfer, or a complex transaction with at least one input, all of them balance inputs.", "The block rule&#x2019;s candidates and the key form.", [], E, False, "add"),
    (BC, "src/api/duplicate.rs", "inclusion_floor", [ADD_T, T_DUP, T_CR], "One above the highest anchor or UTXO reference; 0 when that reference is 0 (block #0&#x2019;s self-transfer, P4).",
     "The scan&#x2019;s lower bound, at intake and per block; intake&#x2019;s Tier 1 sequence for a future reference (DEC-357).", [], E, False, "add"),
    (BC, "src/api/duplicate.rs", "same_key", [ADD_T, T_KEY, T_CR], "DEC-354&#x2019;s key equality: four forms, different kinds never match; a registration by <code>(new_public_key, initializer)</code> (DEC-358).",
     "The block rule, the intake scan and the mempool search &#x2014; only the last reaches the registration arm (on the chain a key is matched alone, DEC-352).", [], E, False, "add"),
    (BC, "src/api/duplicate.rs", "block_carries_duplicate", [ADD_T, T_DUP], "Pairwise inside the block, then one ancestry scan for every candidate down to max(the lowest floor, <i>below</i>, <i>s</i> &#x2212; W + 1).",
     "<code>derive_block</code>, before the transaction loop, every phase.", [],
     scrut("info", "i", "The window clamp is verdict-neutral, by argument.", "The scan still runs before the step&#x2019;s DEC-174 check; since the self-review it never reaches below "
           "<code>window_floor(s)</code>, so it costs &#x2264; W &#x2212; 1 blocks in every phase. Verify the argument: a transaction included below <i>s</i> &#x2212; W + 1 has its anchor or UTXO reference "
           "below <i>s</i> &#x2212; W, which the step then refuses under the <b>same held</b> W. A candidate both out of the window and repeated inside it is reported as "
           "<code>DuplicateTransaction</code>, not <code>AnchorBelowWindow</code>."), False, "add"),
    (BC, "src/api/duplicate.rs", "window_floor", [ADD_T, T_DUP, T_REV, T_CR], "<code>s &#x2212; W + 1</code> with the held W once <i>s</i> &#x2212; W &gt; 0; 0 before (block #0 itself, P4) and without a configuration.",
     "Both scans&#x2019; lower clamp: <code>block_carries_duplicate</code> and intake&#x2019;s <code>already_confirmed</code>. Added by the self-review.", [], E, False, "add"),
    (BC, "src/api/duplicate.rs", "ancestry_carries", [ADD_T, T_DUP, T_LOC], "The RAM walk up <code>parent_ref</code>; a transaction block is read once into this frame&#x2019;s buffer.",
     "Both scans.", [], E, False, "add"),
    (BC, "src/api/step.rs", "derive_block", [MOD_T, T_DUP], "The parent slot, read once; the window duplicate check before the transaction loop; the parent passed to <code>apply_transaction</code>.",
     "The fallible half of the per-block step.", [], E, True, "diff"),
    (BC, "src/api/step.rs", "fee_out_of_policy", [ADD_T, T_FEE], "FR56 under a source built from <code>count</code>; zero-input carry-forward exempt; a declined read (<code>None</code>, or a program reading another value) skips.",
     "The step (the block&#x2019;s <code>chain_info_count</code>), Tier 2 (<code>None</code>), intake (<code>registered_count(true)</code>).", [],
     scrut("info", "i", "Which state the chain-info value is.", "The count is the <b>block&#x2019;s</b> pre-state, taken once in <code>derive_block</code> (the self-review; it was the running watermark, "
           "so a registration earlier in the block moved a later fee&#x2019;s bounds). <code>node_zero_self_votes</code> still reads the running watermark &#x2014; AC7&#x2019;s transaction pre-state."), False, "add"),
    (BC, "src/api/step.rs", "registration_price_mismatch", [ADD_T, T_FEE], "DEC-312: carried price &#x2260; <code>registration_price</code> at the block&#x2019;s pre-state (<code>count</code>); skipped when declined.", "The registration arm and Tier 2.", [], E, False, "add"),
    (BC, "src/api/step.rs", "anchor_below_window", [ADD_T, T_ANC], "<code>anchor &lt; max(0, s &#x2212; W)</code> with the held W; none at block #0 or without a configuration.", "Every anchor in the step.", [], E, False, "add"),
    (BC, "src/api/step.rs", "node_zero_self_votes", [ADD_T, T_190], "Node #0 initiating with vote 0 while another node is registered, where the watermark is authoritative.", "The top of <code>apply_transaction</code>.", [], E, False, "add"),
    (BC, "src/api/step.rs", "apply_transaction", [MOD_T, T_FEE, T_ANC, T_190, T_SIG], "Fee and DEC-190 first; the anchor bound per arm; the signature moved before the receiver range, the vote target and the watermark; the price after the watermark.",
     "Per transaction of every block; intake&#x2019;s dry-run.", [],
     scrut("risk", "&#x26A0;", "Consensus-neutral reorder, outcome-relevant at intake.", "The verdict on a block is unchanged; the <i>reason</i> of a doubly invalid transaction moves, and intake maps reasons to outcomes. "
           "The code runs fee, DEC-190, then the arm&#x2019;s anchor, and the doc now says so (the story&#x2019;s Completion Notes still list the anchor first)."), True, "diff"),
    (BC, "src/api/step.rs", "apply_complex", [MOD_T, T_ANC, T_SIG, T_UTXO, T_CR], "Two passes (P1). Pass 1, no effects: per input the anchor bound, a seeded initializer&#x2019;s balance signature, "
     "each UTXO input&#x2019;s one resolution and address signature (<code>UtxoSignatureInvalid</code>); a curable failure (spent, no such output, a reference &#x2265; <i>s</i>) is remembered. "
     "Pass 2, in order: UnseededActor, range, vote target, balance and debit; a UTXO spend re-found by <code>locate_utxo_source</code>.",
     "The complex arm.", [],
     scrut("risk", "&#x26A0;", "Two passes over one input list.", "Verify pass 2 can never meet a UTXO input pass 1 did not resolve (Tier 1&#x2019;s distinct-output rule keeps a double spend out), "
           "that <code>locate_utxo_source</code> finds the same block <code>resolve_utxo</code> read (no second read, so no second amount check), and that the inverse still matches: "
           "a failure in pass 1 has applied nothing, one in pass 2 leaves <code>applied</code> at the inputs already debited."), True, "diff"),
    (BC, "src/api/step.rs", "invert_transactions", [MOD_T, T_INT], "The per-transaction body moved to <code>invert_transaction</code>.", "The block undo on a failed derive.", [], E, False, "diff"),
    (BC, "src/api/step.rs", "invert_transaction", [ADD_T, T_INT], "The exact inverse of one transaction, by its bytes and the parent slot.", "The block undo and intake&#x2019;s dry-run undo.", [], E, False, "add"),
    (BC, "src/api/step.rs", "invert_complex", [MOD_T, T_INT], "Takes the parent slot instead of the block slot (intake has none).", "Both inverses.", [], E, True, "diff"),
    (BC, "src/api/step.rs", "resolve_utxo", [MOD_T, T_UTXO, T_LOC], "A bit that is not 1 now reads the referenced block: an output with the declared amount is <code>Spent(address)</code>.",
     "Every UTXO input, every phase.", [],
     scrut("warn", "&#x25B2;", "DEC-132 reversed on the unavailable path.", "Before: refused before any read (exact evidence). After: one read; a failed read there is <code>StorageRead</code> (local, no deletion), "
           "and a spent output with another amount is <code>UtxoAmountMismatch</code> (at intake Deferred inside the switchable zone, DEC-361). The read happens even where the block&#x2019;s signatures are accepted (no verification follows)."), True, "diff"),
    (BC, "src/api/step.rs", "locate_utxo_source", [MOD_T, T_UTXO], "<code>&gt;= W</code> (was <code>&gt; W</code>).", "Resolver and Tier 2.", [], E, False, "diff"),
    (BC, "src/api/step.rs", "check_vote_target", [MOD_T, T_CR], "An id &#x2265; <code>max_node_count</code> fails with <code>NodeCountExceeded</code> (DEC-359), on the failure path only.",
     "Every vote target in the step.", [], E, False, "diff"),
    (BC, "src/api/step.rs", "check_node_id_in_range", [MOD_T, T_CR], "The same for a receiver, an initializer, a balance-input initializer.", "Every id range check in the step.", [], E, False, "diff"),
    (BC, "src/api/step.rs", "fee_violates", [ADD_T, T_FEE], "The pure FR56 predicate, exact with <code>checked_mul</code>.", "<code>fee_out_of_policy</code>.", [], E, False, "add"),
    (BC, "src/staged_validation.rs", "tier1_gate", [MOD_T, T_ANC], "Takes <code>w</code>; the per-transaction body moved out.", "Every block arrival.", [], E, True, "diff"),
    (BC, "src/staged_validation.rs", "tier1_transaction_block", [MOD_T, T_ANC], "The loop calls <code>tier1_transaction</code>.", "Transaction blocks.", [], E, True, "diff"),
    (BC, "src/staged_validation.rs", "tier1_transaction", [ADD_T, T_ANC, T_REG, T_INT], "AC3&#x2019;s one per-transaction Tier 1; <code>is_genesis_block_zero</code> from the sequence.", "The block loop and intake (s = h + 1).", [], E, False, "add"),
    (BC, "src/staged_validation.rs", "check_anchor", [ADD_T, T_ANC], "Strictly below the block; at or above <code>max(0, s &#x2212; W)</code> once W is enforceable; block #0 exempt.", "Transfers, registrations, balance inputs.", [], E, False, "add"),
    (BC, "src/staged_validation.rs", "tier1_complex_tx", [MOD_T, T_ANC, T_CR], "The balance-input anchor through <code>check_anchor</code>; two UTXO inputs naming one output are <code>DuplicateUtxoInput</code> (DEC-359).", "Complex transactions.", [], E, True, "diff"),
    (BC, "src/staged_validation.rs", "is_genesis_zero_shape", [MOD_T, T_REG], "Block #0&#x2019;s registration must carry anchor 0.", "The FR54 shape check.", [], E, True, "diff"),
    (BC, "src/api/forward.rs", "tier2_check", [MOD_T, T_FEE], "Fee and price per transaction with a declined count (<code>None</code>).", "Tier 2 of a side block in Ready.", [], E, True, "diff"),
    (BC, "src/api/calls.rs", "receive_transaction", [MOD_T, T_INT], "The <code>todo!()</code> replaced by <code>classify_and_admit</code>; every return carries the recovery deadline.", "The public FR14 entry point.", [], E, False, "diff"),
    (BC, "src/api/chain_config.rs", "projection_chain_info", [MOD_T, T_FEE, T_REV], "Builds the source through <code>ProjectionChainInfo::at(registered_count(served))</code>.",
     "<code>mined_amount_mismatch</code>, the window code and <code>chain_info_at_head</code>; the fee and the price no longer call it.", [], E, False, "diff"),
    (BC, "src/api/chain_config.rs", "registered_count", [ADD_T, T_FEE, T_REV], "The count a source serves: the watermark + 1, <code>None</code> when not served.",
     "<code>derive_block</code> once per block (<code>projection.complete</code>), intake (<code>true</code>). Added by the self-review.", [], E, False, "add"),
    (BC, "src/api/chain_config.rs", "ProjectionChainInfo::at", [ADD_T, T_FEE, T_REV], "A fresh source per check, so a decline is recorded only for the check that read it.",
     "<code>fee_out_of_policy</code>, <code>registration_price_mismatch</code>, <code>projection_chain_info</code>. Added by the self-review.", [], E, False, "add"),
    (BC, "src/api/chain_config.rs", "enforceable_active_chain_length", [ADD_T, T_ANC], "W once durably locked, else <code>None</code>.", "Tier 1 at block admission and at intake.", [], E, False, "add"),
    (BC, "src/api/admission.rs", "tier1_admit", [MOD_T, T_ANC], "Passes the enforceable W.", "Block arrival.", [], E, True, "diff"),
    (BC, "src/api/genesis.rs", "init", [MOD_T, T_MP], "<code>Mempool::init</code> on the field&#x2019;s slot inside the existing <code>unsafe</code> block.", "The in-place constructor (Miri <code>init_</code>).", [], E, True, "diff"),
    (BC, "src/api/genesis.rs", "new", [MOD_T, T_MP], "The test oracle builds the mempool through its in-place init into a local slot.", "Test-only equivalence (<code>init_is_equivalent_to_new</code>).", [], E, True, "diff"),
    (BC, "src/api/genesis.rs", "genesis_block_zero", [MOD_T, T_REG], "Block #0&#x2019;s registration carries anchor 0.", "Genesis.", [], E, True, "diff"),
    (BC, "src/prng.rs", "derive_subseed", [MOD_T, T_MP], "The <code>dead_code</code> allow dropped: the mempool consumes it.", "Construction.", [], E, False, "diff"),
    (MP, "src/lib.rs", "eligible_iter", [MOD_T, T_MP], "Returns the shared <code>EntryIter</code> with <code>include_deferred: false</code>.", "Block creation (Epic 8).", [], E, False, "diff"),
    (MP, "src/lib.rs", "entries_iter", [ADD_T, T_MP], "Every entry, Deferred included; no key logic in the crate.", "Intake&#x2019;s DuplicateInMempool search.", [], E, False, "add"),
    (MP, "src/lib.rs", "next", [MOD_T, T_MP], "Skips a Deferred entry only when not asked to include it.", "<code>EntryIter</code>.", [], E, False, "diff"),
    (MP, "src/lib.rs", "transaction_expiry_sequence", [MOD_T, T_REG], "A registration expires by its anchor.", "FR32 step (3), Story 7.4.", [], E, False, "diff"),
    (CF, "src/lib.rs", "tx_fee_per_byte_min", [MOD_T, T_FEE], "Doc: the consumer&#x2019;s resolution (DEC-311) and the default 1.", "The accessor.", [], E, False, "diff"),
]


def unit_cards(repo, path):
    old_u, new_u = fn_units(show(repo, BASE[repo], path)), fn_units(show(repo, HEAD[repo], path))
    out = []
    for r, p, unit, tags, what, why, notes, sc, collapse, mode in UNITS:
        if r != repo or p != path:
            continue
        key = unit.split("::")[-1]
        s, n = new_u[key]
        if mode == "add":
            assert key not in old_u, unit
            o, kind = [], "added"
        elif mode == "diff":
            o, kind = old_u[key][1], "modified"
        assert o != n, unit
        seq = diff_seq(o, n)
        a, d = counts(seq)
        code = render_seq(seq, collapse)
        out.append(card("%s &#xB7; +%d &#x2212;%d" % (kind, a, d), unit, tags, what, why, notes, code,
                        "%s:%d &#xB7; whole item%s, %s &#x2192; %s" % (path, s + 1, ", unchanged runs collapsed" if collapse else "",
                                                                     BASE[repo], HEAD[repo]), sc))
    return "".join(out)


def item_card(repo, path, decl, title, tags, what, why):
    """A new non-function item (a struct) shown whole as added, with its doc-comment; the file is new, so a hunk would be the whole file."""
    lines = show(repo, HEAD[repo], path)
    i = next(k for k, l in enumerate(lines) if l.startswith(decl))
    s0 = i
    while s0 > 0 and lines[s0 - 1].startswith("///"):
        s0 -= 1
    e = next(k for k in range(i, len(lines)) if lines[k] == "}")
    seq = [("add", l) for l in lines[s0:e + 1]]
    return card("added &#xB7; +%d &#x2212;0" % len(seq), title, tags, what, why, [], render_seq(seq),
                "%s:%d &#xB7; whole item, %s &#x2192; %s" % (path, s0 + 1, BASE[repo], HEAD[repo]))


def prod(repo, path, *subs, ref=None):
    lines = show(repo, ref or HEAD[repo], path)
    t = next((i + 1 for i, l in enumerate(lines) if l.startswith("mod tests")), 10 ** 9)

    def pred(h):
        st = int(re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", h).group(1))
        return st < t and any(x in h for x in subs)
    return pred


GENERIC_FILES = ["src/api/acquisition.rs", "src/api/evidence.rs", "src/api/fact.rs", "src/api/proposer.rs", "src/api/restart.rs",
                 "src/api/support.rs", "src/api/switch.rs", "src/api/window.rs", "src/intake.rs"]
for _p in GENERIC_FILES:
    _d = git(BC, "diff", "-U0", "%s..%s" % (BASE[BC], HEAD[BC]), "--", _p)
    _prod = [l for l in _d.split("\n") if l.startswith(("+", "-")) and not l.startswith(("+++", "---"))]
    _t = next((i + 1 for i, l in enumerate(show(BC, HEAD[BC], _p)) if l.startswith("mod tests")), 10 ** 9)
    # Only the two capacity generics in impl / fn headers above the test module (intake.rs's tests also
    # re-anchor one transfer, listed with the tests).
    _hunks = re.split(r"\n(?=@@)", _d)[1:]
    for _h in _hunks:
        _st = int(re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", _h).group(1))
        if _st < _t:
            assert all(re.search(r"MEMPOOL_(COMPACT_BYTES|MAX_ENTRIES)", l) for l in _h.split("\n")[1:] if l.startswith(("+", "-"))), (_p, _h)

EXTRA = {
    (BC, "src/api/mod.rs"): [
        hunk_card(BC, "src/api/mod.rs", "modified", "mod.rs: the mempool field, Spent, six reasons, the new modules, the derivation fields", [MOD_T, T_MP, T_UTXO, T_DUP, T_FEE, T_CR],
                  "<code>UtxoSpendError::Spent(address)</code>; <code>ValidationReason</code> gains <code>AnchorBelowWindow</code>, <code>FeeOutOfPolicy</code>, "
                  "<code>RegistrationPriceMismatch</code>, <code>NodeZeroSelfVote</code>, <code>DuplicateTransaction</code>, <code>UtxoSignatureInvalid</code> (all exact evidence); the "
                  "<code>mempool</code> field; <code>mod duplicate</code>, <code>mod transaction_intake</code>; <code>BlockDerivation::chain_info_count</code>, the block&#x2019;s pre-state count (self-review), and <code>failed_utxo_ref</code>, the failing UTXO reference intake reads (DEC-361).",
                  "The crate&#x2019;s state and its evidence vocabulary.",
                  prod(BC, "src/api/mod.rs", "use moonblokz_mempool", "mod duplicate;", "mod transaction_intake;", "Spent([u8; PUBLIC_KEY_SIZE]),",
                       "AnchorBelowWindow,", "mempool: Mempool<MEMPOOL_COMPACT_BYTES, MEMPOOL_MAX_ENTRIES>,", "chain_info_count: Option<u64>,",
                       "UtxoSignatureInvalid,", "failed_utxo_ref: u32,"))],
    (BC, "src/api/transaction_intake.rs"): [
        item_card(BC, "src/api/transaction_intake.rs", "struct FailureContext {", "struct FailureContext", [ADD_T, T_INT, T_CR],
                  "The watermark, the failing UTXO reference, <i>s</i> and the switch bound <i>h</i> &#x2212; H + 1, built after a failed dry-run.",
                  "<code>outcome_of</code> (DEC-357, DEC-361).")],
    (BC, "src/api/outcomes.rs"): [
        hunk_card(BC, "src/api/outcomes.rs", "modified", "enum ReceiveTransactionOutcome", [MOD_T, T_INT],
                  "Five Ready variants beside <code>NotReady</code>, plain discriminants (FR10&#x2019;s status-only response).", "The public outcome of intake.",
                  prod(BC, "src/api/outcomes.rs", "AcceptedToMempool"))],
    (BC, "src/staged_validation.rs"): [
        hunk_card(BC, "src/staged_validation.rs", "modified", "Tier1Failure::AnchorBelowWindow, DuplicateUtxoInput", [MOD_T, T_ANC, T_CR],
                  "The two new Tier 1 refusals; the upper-bound doc names the registration.", "Tier 1&#x2019;s outcomes.",
                  prod(BC, "src/staged_validation.rs", "AnchorBelowWindow,", "DuplicateUtxoInput,"))],
    (BC, "src/api/genesis.rs"): [
        hunk_card(BC, "src/api/genesis.rs", "added", "const MEMPOOL_SEED_LABEL", [ADD_T, T_MP],
                  "The <code>b\"mempool\"</code> sub-seed label.", "<code>init</code> and <code>new</code>.",
                  prod(BC, "src/api/genesis.rs", "MEMPOOL_SEED_LABEL: &[u8]"))],
    (BC, "generics"): [
        hunk_card(BC, "src/api/acquisition.rs", "modified", "impl headers: MEMPOOL_COMPACT_BYTES, MEMPOOL_MAX_ENTRIES", [MOD_T, T_MP],
                  "Every <code>impl Blockchain</code> block and every free function generic over it gains the two capacity generics. Shown once; identical "
                  "in <code>%s</code> and in the impl headers of every file above." % "</code>, <code>".join(p.replace("src/", "") for p in GENERIC_FILES[1:]),
                  "AR9 / DEC-088: capacities are build generics (DEC-351).", lambda h: True)],
    (MP, "src/lib.rs"): [
        hunk_card(MP, "src/lib.rs", "modified", "struct EntryIter", [MOD_T, T_MP], "<code>EligibleIter</code> renamed and given <code>include_deferred</code>.",
                  "Both iterators.", prod(MP, "src/lib.rs", "pub struct EntryIter"))],
    (CT, "src/transaction.rs"): [
        hunk_card(CT, "src/transaction.rs", "modified", "Registration layout: anchor_sequence first", [MOD_T, T_REG],
                  "The body opens with <code>anchor_sequence: u32</code>: every later offset +4, <code>REGISTRATION_BODY_SIZE</code> 24 &#x2192; 28 + key + 2 signatures "
                  "(193 / 225 / 273 B), the view&#x2019;s accessors, <code>Registration::new</code> / <code>new_signed</code>.",
                  "Wire format (no chain exists yet, so permitted).", prod(CT, "src/transaction.rs", ""))],
    (CT, "docs/block-data-structure.md"): [
        hunk_card(CT, "docs/block-data-structure.md", "modified", "docs: the registration table", [MOD_T, T_REG],
                  "The field row and the &#x201C;no anchor&#x201D; sentence.", "The wire-format description.", lambda h: True)],
    (CF, "src/lib.rs"): [
        hunk_card(CF, "src/lib.rs", "modified", "REGISTRY: ID 25 default 0 -> 1", [MOD_T, T_FEE], "<code>tx_fee_per_byte_min</code> defaults to 1 (DEC-181, closes OG-016).",
                  "Every chain that does not declare ID 25.", prod(CF, "src/lib.rs", "TX_FEE_PER_BYTE_MIN, 8, true, 1"))],
    (NR, "src/lib.rs"): [
        hunk_card(NR, "src/lib.rs", "modified", "run / restore / tick / found_chain: the capacities", [MOD_T, T_MP],
                  "The <code>Chain</code> alias and the four generic functions carry the two capacities.", "The node runtime (no behaviour change).",
                  prod(NR, "src/lib.rs", ""))],
    (ND, "src/main.rs"): [
        hunk_card(ND, "src/main.rs", "modified", "node: MEMPOOL_COMPACT_BYTES 20 160, MEMPOOL_MAX_ENTRIES 128", [MOD_T, T_MP],
                  "The RP2040 capacities (system constraints &#xA7;1), passed to <code>run</code>.", "The firmware build.", prod(ND, "src/main.rs", ""))],
    (ND, "tools/footprint/footprint.py"): [
        hunk_card(ND, "tools/footprint/footprint.py", "modified", "footprint.py: the reservation row goes", [MOD_T, T_MP],
                  "The 24 883 B <code>mempool (not linked yet)</code> estimate is removed: the mempool is measured inside the task pool.",
                  "The 264 KB budget (no double count).", lambda h: True)],
    (ND, "tools/footprint/probe/src/main.rs"): [
        hunk_card(ND, "tools/footprint/probe/src/main.rs", "modified", "probe: the capacities", [MOD_T, T_MP], "The probe&#x2019;s <code>Chain</code> in step with the node.",
                  "The probe build.", lambda h: True)],
    (BC, "fixtures"): [
        hunk_card(BC, "src/api/tests/mod.rs", "modified", "test constants: fees, price, mempool", [MOD_T, T_FEE],
                  "The suite runs at the registry defaults (the 7.2 review decision): transfers pay <code>TEST_TRANSFER_FEE</code> = <code>NODE_TRANSFER_SIZE</code>, "
                  "registrations price 100 and <code>TEST_REGISTRATION_FEE</code> = <code>REGISTRATION_SIZE</code>, complex transactions <code>CX_FEE</code> = 1&#xA0;000.",
                  "Every fixture transaction.", prod(BC, "src/api/tests/mod.rs", "TEST_REGISTRATION_PRICE: u64", "TEST_MEMPOOL_BYTES: usize")),
        hunk_card(BC, "src/api/tests/fixtures.rs", "modified", "fixtures: NODE_ONE_FUNDS and registration_tx", [MOD_T, T_190],
                  "Node #1 is funded (<code>NODE_ONE_FUNDS</code> = 1&#xA0;000&#xA0;000) so it can cast the votes for node #0; <code>registration_tx</code> takes an anchor "
                  "and votes 1 when node #0 registers id &#x2265; 2 (DEC-190).", "The two-creator and registration fixtures.",
                  prod(BC, "src/api/tests/fixtures.rs", "pub(super) const NODE_ONE_FUNDS: u64", "pub(super) fn registration_tx(")),
    ],
}


# The self-review fix commit, production files only (its tests are in the tests table).
_REV_FILES = [p for _, _, p in numstat(BC, PRE_REVIEW, SELF_REVIEW, "src") if "/tests/" not in p]
assert _REV_FILES == ["src/api/chain_config.rs", "src/api/duplicate.rs", "src/api/forward.rs", "src/api/mod.rs", "src/api/step.rs",
                      "src/api/transaction_intake.rs", "src/staged_validation.rs"], _REV_FILES
REV = [
    ("src/api/step.rs", [T_FEE], "The count bound once in <code>derive_block</code>; <code>fee_out_of_policy</code> / <code>registration_price_mismatch</code> take <code>count</code> and build "
     "<code>ProjectionChainInfo::at(count)</code>; the <code>apply_transaction</code> order doc follows the code.", "Every non-genesis transaction of every block."),
    ("src/api/chain_config.rs", [T_FEE], "<code>registered_count(served)</code> and <code>ProjectionChainInfo::at</code> split out of <code>projection_chain_info</code>.", "The count&#x2019;s one definition."),
    ("src/api/duplicate.rs", [T_DUP], "<code>window_floor</code>; the block scan&#x2019;s floor clamped to it.", "<code>derive_block</code>&#x2019;s duplicate check."),
    ("src/api/transaction_intake.rs", [T_INT, T_DUP], "The scan fault remembered and the Accepted outcome capped; the intake count bound; <code>already_confirmed</code> takes <i>s</i> and clamps its floor.",
     "Steps 3&#x2013;4 of the classification."),
    ("src/api/forward.rs", [T_FEE], "Tier 2 passes <code>None</code> for the count.", "Side blocks."),
    ("src/api/mod.rs", [T_FEE, T_DUP], "<code>BlockDerivation::chain_info_count</code>; the two reasons&#x2019; docs.", "The per-block derivation state."),
    ("src/staged_validation.rs", [T_190], "<code>check_no_self_vote</code>&#x2019;s doc: the structural (Tier 1) half (AC7).", "Doc only."),
]
assert sorted(p for p, *_ in REV) == sorted(_REV_FILES)


def rev_cards():
    return "".join(hunk_card(BC, p, "self-review", "self-review: " + p.replace("src/", ""), [T_REV] + tags, what, why,
                             prod(BC, p, "", ref=SELF_REVIEW), base=PRE_REVIEW, head=SELF_REVIEW)
                   for p, tags, what, why in REV)


# The code-review fix commit, production files only (its 25 tests are in the tests table).
_CR_FILES = [p for _, _, p in numstat(BC, SELF_REVIEW, HEAD[BC], "src") if "/tests/" not in p]
assert _CR_FILES == ["src/api/duplicate.rs", "src/api/forward.rs", "src/api/mod.rs", "src/api/step.rs", "src/api/transaction_intake.rs",
                     "src/staged_validation.rs"], _CR_FILES
CR = [
    (BC, "src/api/transaction_intake.rs", [T_INT, T_CRV], "Step 1: the <code>h + W</code> horizon (Rejected), Tier 1 at <code>max(h + 1, inclusion_floor)</code> instead of an early Deferred, "
     "the <code>future</code> flag capping an Accepted dry-run; <code>FailureContext</code> and <code>outcome_of</code>&#x2019;s two new Deferred rows; <code>already_confirmed</code>&#x2019;s walk error is a fault.",
     "RD1 / DEC-357, RD4.3 / DEC-361, P2."),
    (BC, "src/api/step.rs", [T_UTXO, T_SIG, T_CRV], "<code>apply_complex</code> in two passes; <code>failed_utxo_ref</code>; <code>NodeCountExceeded</code> in the two range checks; the <code>resolve_utxo</code> doc.",
     "P1, RD3 / DEC-359, RD4.3 / DEC-361, P5."),
    (BC, "src/api/duplicate.rs", [T_DUP, T_KEY, T_CRV], "The registration key with its initializer; <code>inclusion_floor</code> 0 for a reference 0 and <code>window_floor</code> 0 while <i>s</i> &#x2212; W &#x2264; 0.",
     "RD2 / DEC-358, P4."),
    (BC, "src/api/mod.rs", [T_UTXO, T_CRV], "<code>ValidationReason::UtxoSignatureInvalid</code>; <code>BlockDerivation::failed_utxo_ref</code>.", "RD4.3 / DEC-361."),
    (BC, "src/staged_validation.rs", [T_UTXO, T_CRV], "<code>Tier1Failure::DuplicateUtxoInput</code> and its check in <code>tier1_complex_tx</code>.", "RD3 / DEC-359."),
    (BC, "src/api/forward.rs", [T_CRV], "Doc: a reference within the window is <code>&#x2265; s &#x2212; W + 1</code>.", "P5."),
    (MP, "src/lib.rs", [T_MP, T_CRV], "Doc: <code>EntryIter</code> iterates every entry or the eligible ones; the registration-size comment.", "P6."),
]
assert sorted(p for r, p, *_ in CR if r == BC) == sorted(_CR_FILES)


def cr_cards():
    out = []
    for r, p, tags, what, why in CR:
        base = SELF_REVIEW if r == BC else MP_PRE_CR
        out.append(hunk_card(r, p, "code review", "code review: %s %s" % (SHORTN[r], p.replace("src/", "")), [T_CR] + tags, what, why,
                             prod(r, p, ""), base=base))
    return "".join(out)


def file_cards(repo, path):
    return unit_cards(repo, path) + "".join(EXTRA.get((repo, path), []))


# --------------------------------------------------------------------------- footprint
FP = json.load(open(FPJ, encoding="utf-8"))
SCHEMES = ("schnorr", "bls-min-sig", "bls-min-pk")
FPB = {s: FP[s]["base"] for s in SCHEMES}
FPA = {s: FP[s]["branch"] for s in SCHEMES}
for s in SCHEMES:
    assert FPB[s]["scheme"] == FPA[s]["scheme"] == s
    assert FPA[s]["budget"]["stack_ok"] and FPA[s]["budget"]["margin"] >= 0, s
MEMPOOL_RES = "mempool (not linked yet)"
assert all(FPB[s]["budget"]["estimated_rows"][MEMPOOL_RES] == 24883 and MEMPOOL_RES not in FPA[s]["budget"]["estimated_rows"] for s in SCHEMES)
MP_SIZE = FPA["schnorr"]["node"]["ram_static"] - FPB["schnorr"]["node"]["ram_static"]
assert [FPA[s]["node"]["ram_static"] - FPB[s]["node"]["ram_static"] for s in SCHEMES] == [24304] * 3
assert [FPA[s]["node"]["chain_pool"] - FPB[s]["node"]["chain_pool"] for s in SCHEMES] == [24304] * 3
assert [FPA[s]["budget"]["margin"] - FPB[s]["budget"]["margin"] for s in SCHEMES] == [529, 209, 529]
assert [FPA[s]["node"]["peak"] - FPB[s]["node"]["peak"] for s in SCHEMES] == [40, 296, 40]
assert [FPA[s]["node"]["flash"] - FPB[s]["node"]["flash"] for s in SCHEMES] == [4024, 12984, 5128]
# The re-measure after the code-review fixes (4d079f6, same checkout path), as the Completion Notes record it
# (after the self-review: +3 784 / +12 592 / +4 236; the review moved only flash).
assert [FPA[s]["node"]["flash"] for s in SCHEMES] == [137780, 212672, 206612]
assert [FPA[s]["node"]["peak"] for s in SCHEMES] == [29600, 46256, 57928]
assert [FPA[s]["budget"]["margin"] for s in SCHEMES] == [20008, 21204, 19990]
assert [FPA[s]["budget"]["max_nodes_fit"] for s in SCHEMES] == [1416, 442, 509]
assert (FPA["bls-min-sig"]["budget"]["stack_required"], FPA["bls-min-sig"]["budget"]["total"]) == (57820, 249132)
FLASH_D = [FPA[s]["node"]["flash"] - FPB[s]["node"]["flash"] for s in SCHEMES]
MARGIN_D = [FPA[s]["budget"]["margin"] - FPB[s]["budget"]["margin"] for s in SCHEMES]
_PSRC = "\n".join(show(ND, HEAD[ND], "src/main.rs"))
PROF = {s: int(re.search(r'#\[cfg\(feature = "%s"\)\]\nconst (?:PROFILE_)?MAX_NODES: usize = (\d+);' % s, _PSRC).group(1)) for s in SCHEMES}
assert PROF == {"schnorr": 1000, "bls-min-sig": 258, "bls-min-pk": 211}

FP_ROWS = [
    ("Binary size (node flash)", lambda x: x["node"]["flash"], "lower", ""),
    ("blockchain flash (probe)", lambda x: x["blockchain"]["flash"], "lower", "sub"),
    ("Static RAM (<code>.data + .bss + .uninit</code>)", lambda x: x["node"]["ram_static"], "lower", ""),
    ("blockchain task <code>POOL</code> (<code>chain_pool</code>, now with the mempool)", lambda x: x["node"]["chain_pool"], "lower", "sub"),
    ("probe <code>SLOT</code> (the blockchain alone)", lambda x: x["blockchain"]["ram"], "lower", "sub"),
    ("Estimated row <code>mempool (not linked yet)</code>", lambda x: x["budget"]["estimated_rows"].get(MEMPOOL_RES, 0), "lower", "sub"),
    ("Blockchain stack peak (node ELF, from the task poll)", lambda x: x["node"]["peak"], "lower", ""),
    ("Core 0 main stack required (1.25 &#xD7; peak)", lambda x: x["budget"]["stack_required"], "lower", "sub"),
    ("Core 0 main stack available", lambda x: x["budget"]["main_stack_available"], "higher", "sub"),
    ("264&#xA0;KB margin", lambda x: x["budget"]["margin"], "higher", ""),
    ("<code>MAX_NODES</code> profile (unchanged)", None, "higher", ""),
    ("Largest <code>MAX_NODES</code> that fits (<code>max_nodes_fit</code>)", lambda x: x["budget"]["max_nodes_fit"], "higher", ""),
    ("probe entry point: <code>receive_block</code>", lambda x: x["blockchain"]["stack"]["receive_block"], "lower", ""),
    ("probe entry point: <code>initialize_from_storage</code> (FR3 restore)", lambda x: x["blockchain"]["stack"]["initialize_from_storage"], "lower", ""),
    ("probe entry point: <code>process_genesis</code>", lambda x: x["blockchain"]["stack"]["process_genesis"], "lower", ""),
    ("probe entry point: <code>on_tick</code>", lambda x: x["blockchain"]["stack"]["on_tick"], "lower", ""),
    ("probe entry point: <code>receive_support</code>", lambda x: x["blockchain"]["stack"]["receive_support"], "lower", ""),
]


def footprint_rows():
    out = []
    for label, f, better, cls in FP_ROWS:
        cells = []
        for s in SCHEMES:
            b, a = FPB[s], FPA[s]
            x, y = (PROF[s], PROF[s]) if f is None else (f(b), f(a))
            cells.append(fp_cell(x, y, better, "B" if f is not None and "fits" not in label else ""))
        out.append('<tr%s><td>%s</td>%s</tr>' % (' class="%s"' % cls if cls else "", label, "".join(cells)))
    return "".join(out)


FPSUB = "".join('<th class="num grp">before</th><th class="num">after</th><th class="num">change</th>' for _ in SCHEMES)


# --------------------------------------------------------------------------- at a glance
_GL_SRC = {
    (BC, "src/api/transaction_intake.rs"): ["fn classify_transaction(", "if exceeds_block_room(tx.len(), self.enforceable_block_size_limit())",
                                            ".entries_iter()", "let scan_fault = match self.already_confirmed(tx, head, s) {",
                                            "match self.apply_transaction(tx, NONE_REF, head, s, &projection, &mut derivation) {",
                                            "if (scan_fault || future) && outcome == O::AcceptedToMempool {", "chain_info_count: self.registered_count(true),",
                                            ".is_some_and(|w| floor.saturating_sub(1) > h.saturating_add(w))", "let future = floor > s;", "floor.max(s),",
                                            "R::UtxoUnresolvable if at.failed_utxo_ref >= at.s => O::Deferred,", "if at.failed_utxo_ref >= at.switchable_from =>",
                                            "match self.mempool.try_add(tx, fee, is_deferred) {"],
    (BC, "src/api/duplicate.rs"): ["pub(super) fn block_carries_duplicate(", "pub(super) fn ancestry_carries(", "pub(super) fn same_key(",
                                   "pub(super) fn window_floor(", "let floor = floor.max(below).max(self.window_floor(view.sequence()));"],
    (BC, "src/api/step.rs"): [".block_carries_duplicate(view, parent, below)", "if self.fee_out_of_policy(tx, derivation.chain_info_count) {",
                              "chain_info_count: self.registered_count(projection.complete),", "if self.node_zero_self_votes(tx, projection) {", "Err(UtxoSpendError::Spent(address)) => {",
                              "let mut deferred: Option<(ValidationReason, u32)> = None;", "return Err(fail(derivation, ValidationReason::UtxoSignatureInvalid));",
                              "} else if vote >= self.max_node_count() {", "} else if node_id >= self.max_node_count() {"],
    (BC, "src/staged_validation.rs"): ["pub(crate) fn tier1_transaction<C: CryptoTrait>(", "fn check_anchor(", "return Err(Tier1Failure::DuplicateUtxoInput);"],
    (BC, "src/api/forward.rs"): ["if self.fee_out_of_policy(&tx, None) {"],
    (BC, "src/api/chain_config.rs"): ["pub(super) fn registered_count(&self, served: bool) -> Option<u64> {", "pub(super) fn at(registered_node_count: Option<u64>) -> Self {"],
    (MP, "src/lib.rs"): ["pub fn entries_iter(&self)"],
    (CT, "src/transaction.rs"): ["pub fn anchor_sequence(&self) -> u32 {"],
    (CF, "src/lib.rs"): ["spec_of(parameter::TX_FEE_PER_BYTE_MIN, 8, true, 1),"],
}
for (_r, _p), _frags in _GL_SRC.items():
    _t = src(_r, _p)
    for _f in _frags:
        assert _f in _t, (_p, _f)


def glance():
    a = lane("A &#xB7; Intake, the gates", "receive_transaction in Ready; the first that decides wins", ["blockchain", "mempool"],
             nd("old", "receive_transaction", "<code>is_ready()</code>, else <code>NotReady</code>", "Every return now carries next_parent_recovery_call() (AC1).", "Story 5.1"),
             nd("new", "1 &#xB7; The transaction alone", "DEC-223 size, zero inputs, horizon <i>h</i> + W, <code>tier1_transaction(tx, max(h + 1, floor), W)</code>",
                "exceeds_block_room(len, enforceable limit); a zero-input complex tx (DEC-360); a highest reference above h + W (DEC-357 addendum); Tier 1 at max(h + 1, inclusion floor) with the locked W - a future reference is judged in full, not Deferred here (DEC-357); UTXO outputs > the enforceable cap (DEC-360).", "Story 7.3 / review"),
             nd("new", "2 &#xB7; Mempool key", "<code>entries_iter</code> &#xD7; <code>same_key</code>", "Every entry, Deferred ones included; DEC-354 keys, a registration by (key, initializer) (DEC-358).", "Story 7.3"),
             nd("new", "3 &#xB7; On the chain?", "registered key &#xB7; window scan &#xB7; UTXO: every bit 0 &#x2192; scan",
                "already_confirmed(tx, head, s): key_is_registered (RAM); ancestry_carries(head, max(inclusion floor, s - W + 1)) reading only transaction blocks; a UTXO-bearing tx only when every UTXO input's bit is 0 (DEC-353). A read fault - a broken ancestor walk included (P2) - is remembered, not answered: the dry-run still runs.", "Story 7.3"),
             stk(nd("ev", "Rejected", "size, no inputs, beyond h + W, Tier 1, cap", "Any Tier 1 failure, judged at the transaction's own inclusion floor when that lies above h + 1."),
                 nd("loc", "Future reference", "judged in full, then capped", "A reference at or above h + 1 continues through steps 2-4; an Accepted dry-run becomes Deferred (DEC-357)."),
                 nd("ok", "Duplicate / Already-confirmed", "nothing stored", "DuplicateInMempool from step 2; AlreadyConfirmed from step 3.")))
    b = lane("B &#xB7; Intake, the dry-run", "the shared step for a block at h + 1, then undone", ["blockchain", "mempool"],
             nd("new", "4 &#xB7; Dry-run", "<code>apply_transaction(tx, NONE_REF, head, h + 1, COMPLETE)</code>",
                "On the head's post-state, served chain-info, every signature verified (idx = NONE_REF), then invert_transaction(tx, head): the block undo's exact inverse.", "Story 7.3"),
             nd("new", "Reason &#x2192; outcome", "<code>outcome_of(reason, tx, FailureContext)</code>", "Deferred: NodeIdOutOfRange / VoteTargetUnknown below the node cap, UnseededActor, InsufficientBalance, UtxoUnavailable, a later-slot watermark, UtxoUnresolvable at a reference >= h + 1, UtxoAmountMismatch / UtxoSignatureInvalid at a reference >= h - H + 1 (DEC-361), a local fault. AlreadyConfirmed: DuplicatePublicKey. Rejected: the rest, NodeCountExceeded included (DEC-359).", "Story 7.3 / review"),
             nd("new", "5 &#xB7; FR31", "<code>try_add(tx, fee, is_deferred)</code>", "Accepted and Deferred only; the FR33 seeded draw may refuse -> Rejected (DEC-351).", "Story 7.3"),
             stk(nd("ok", "AcceptedToMempool", "verified, includable at h + 1", "The step would apply it in block h + 1."),
                 nd("loc", "Deferred (admitted)", "unverified only when the key is missing", "DEC-350 refinement: the signature precedes every curable check whose key is known. A step-3 scan fault or a future reference caps an Accepted dry-run at Deferred (verified); a forged one stays Rejected."),
                 nd("ev", "Rejected", "never admitted", "Includes NodeZeroSelfVote, FeeOutOfPolicy, RegistrationPriceMismatch, AnchorBelowWindow, an FR33 loss.")))
    c = lane("C &#xB7; The per-block step", "derive_block on every driver: FR3 pass, head extension, switch replay", ["blockchain"],
             nd("old", "Block checks", "size, links, run rules, creator signature, <code>mined_amount</code>", "Stories 6.0 / 6.7 / 7.2.", "Story 6.0"),
             nd("new", "Window duplicates", "<code>block_carries_duplicate(view, parent, below)</code>",
                "Before the transaction loop (seq != 0): pairwise in the block, then one ancestry scan from the parent down to max(lowest candidate floor, pass anchor a, s - W + 1); non-transaction blocks cost no read; at most W - 1 blocks.", "Story 7.3"),
             nd("new", "Per transaction", "fee (block pre-state) &#x2192; DEC-190 &#x2192; anchor &#x2265; s &#x2212; W &#x2192; actor checks",
                "fee_out_of_policy(tx, chain_info_count) - the count taken once before the loop, the block's pre-state; node_zero_self_votes (the running watermark); anchor_below_window with the held W; UnseededActor; id ranges.", "Story 7.3"),
             nd("new", "Signature first", "then receiver, vote target, watermark, price, balance, key",
                "DEC-350: the signature before every check a later state can cure; DEC-355: the price after the watermark.", "Story 7.3"),
             nd("new", "Complex: two passes", "pass 1 every known-key signature + UTXO resolution; pass 2 curable checks + effects",
                "apply_complex (P1): pass 1 verifies each balance input of a seeded initializer and each UTXO input against its output's address (UtxoSignatureInvalid), resolving every UTXO input once (distance < W, DEC-196; spent -> verify, then UtxoUnavailable, DEC-353) and remembering the first curable failure; pass 2 runs UnseededActor, ranges, vote target, balance and the effects, re-finding each spend by the RAM ancestor walk.", "Story 7.3 / review"),
             stk(nd("ok", "Applied", "effects, then commit", "Unchanged tail."),
                 nd("ev", "Invalid (evidence)", "six new reasons", "DuplicateTransaction, FeeOutOfPolicy, RegistrationPriceMismatch, AnchorBelowWindow, NodeZeroSelfVote, UtxoSignatureInvalid; NodeCountExceeded now also for an id >= max_node_count."),
                 nd("loc", "StorageRead", "a failed scan or UTXO read", "Local, never evidence (DEC-320).")))
    d = lane("D &#xB7; Before the step", "block arrival and side blocks", ["blockchain"],
             nd("new", "Tier 1", "<code>tier1_gate</code> &#x2192; <code>tier1_transaction</code>", "The per-transaction body shared with intake; check_anchor: anchor < s, and >= s - W once W is durably locked; the registration anchor (DEC-356); a complex transaction's UTXO inputs name distinct outputs (DuplicateUtxoInput, DEC-359).", "Story 4.2 / 7.3"),
             nd("new", "Tier 2", "<code>tier2_check</code>: fee and price, count <code>None</code>",
                "A chain-info-bound policy declines and is judged at the switch replay; a literal one is judged on the side block (DEC-305).", "Story 6.1 / 7.3"),
             stk(nd("ev", "Rejected / Invalid", "AnchorBelowWindow, FeeOutOfPolicy, &#x2026;", "Exact evidence."),
                 nd("ok", "Admitted", "to the tree", "Then the step.")))
    e = lane("E &#xB7; Data and build", "the other crates", ["chain-types", "configuration", "mempool", "node"],
             nd("new", "Registration anchor", "<code>anchor_sequence</code> first; 193 / 225 / 273 B", "DEC-356: +4 B; block #0's is 0.", "Story 7.3"),
             nd("new", "ID 25 default 1", "<code>tx_fee_per_byte_min</code>", "DEC-181: a transaction pays at least its size.", "Story 7.3"),
             nd("new", "Mempool", "<code>entries_iter</code>; registrations expire by anchor", "No key logic in the crate (DEC-351).", "Story 7.3"),
             nd("new", "Blockchain.mempool", "a field, 20 160 B / 128 entries", "Built in place in Blockchain::init with the b\"mempool\" sub-seed; measured 24 304 B.", "Story 7.3"))
    return '<div class="ag">%s</div>' % (a + b + c + d + e)


# --------------------------------------------------------------------------- worked examples (ports of the code's predicates)
_CTS = src(CT, "src/transaction.rs")
SZ = dict(zip(("HDR", "NT", "REG", "UI", "BI", "UO", "NI"), ast.literal_eval(re.search(
    r'#\[cfg\(feature = "schnorr"\)\]\s*const EXPECTED: \[usize; 7\] = (\[[0-9, ]+\]);', _CTS).group(1))))
assert (SZ["HDR"], SZ["NT"], SZ["REG"]) == (122, 101, 193), SZ
_CFS = src(CF, "src/lib.rs")


def reg_default(name):
    return int(re.search(r"spec_of\(parameter::%s, \d+, (?:true|false), ([0-9_]+)\)" % name, _CFS).group(1).replace("_", ""))


LIMIT, W, FMIN, FMAX, PRICE, UCAP = (reg_default(n) for n in ("BLOCK_SIZE_LIMIT", "ACTIVE_CHAIN_LENGTH", "TX_FEE_PER_BYTE_MIN",
                                                             "TX_FEE_PER_BYTE_MAX", "REGISTRATION_PRICE", "MAX_BLOCK_UTXO_OUTPUT"))
assert (LIMIT, W, FMIN, FMAX, PRICE, UCAP) == (2016, 500, 1, 1000, 100, 32)
U64 = 2 ** 64 - 1


def fee_violates(fee, size, mn, mx):            # step.rs fee_violates
    lower = mn * size
    if lower > U64 or fee < lower:
        return True
    upper = mx * size
    return upper <= U64 and fee > upper


def check_anchor(anchor, s, w):                 # staged_validation.rs check_anchor
    if s == 0:
        return "Ok"
    if s <= anchor:
        return "AnchorSequenceNotBeforeBlock"
    if w is not None and anchor < max(0, s - w):
        return "AnchorBelowWindow"
    return "Ok"


def anchor_below_window(anchor, s, w):           # step.rs anchor_below_window
    return s != 0 and w is not None and anchor < max(0, s - w)


def window_floor(seq, w):                        # duplicate.rs window_floor (P4: block #0 itself while s - W <= 0)
    return 0 if w is None or seq - w <= 0 else seq - w + 1


def inclusion_floor_of(highest):                 # duplicate.rs inclusion_floor (P4: 0 for a highest reference 0)
    return 0 if highest == 0 else highest + 1


def exceeds_block_room(n, limit):                # transaction_intake.rs exceeds_block_room
    return n > max(0, limit - (SZ["HDR"] + 2))


def outcome_of(reason, new_node_id=None, max_known=None):   # transaction_intake.rs outcome_of
    if reason in ("NodeIdOutOfRange", "UnseededActor", "VoteTargetUnknown", "InsufficientBalance", "UtxoUnavailable"):
        return "Deferred"
    if reason == "RegistrationWatermark":
        return "Deferred" if new_node_id is not None and new_node_id > max_known + 1 else "Rejected"
    if reason == "DuplicatePublicKey":
        return "AlreadyConfirmed"
    return "Rejected"


# the fee predicate's own boundary facts, as the tests pin them
assert not fee_violates(101, 101, 1, 1000) and fee_violates(100, 101, 1, 1000) and not fee_violates(101000, 101, 1, 1000) \
    and fee_violates(101001, 101, 1, 1000) and fee_violates(10 ** 9, 101, 10, 5) and fee_violates(5, 2, U64, U64) and not fee_violates(U64, 2, 1, U64)

# Example 1: a transfer of 101 B on h = 1 000
H1 = 1000
S1 = H1 + 1
STAIL1 = H1 - W + 1
A1 = 998
AMT1 = 5000                                       # invented amount
FEE1 = SZ["NT"] * FMIN
ROOM = LIMIT - SZ["HDR"] - 2
FLOOR1 = A1 + 1
assert (STAIL1, S1 - W, FLOOR1, ROOM, FEE1) == (501, 501, 999, 1892, 101)
assert check_anchor(A1, S1, W) == "Ok" and not anchor_below_window(A1, S1, W) and not exceeds_block_room(SZ["NT"], LIMIT)
assert not fee_violates(FEE1, SZ["NT"], FMIN, FMAX)
assert window_floor(S1, W) == 502 and max(FLOOR1, window_floor(S1, W)) == FLOOR1     # the clamp does not bite
SCAN1 = list(range(H1, FLOOR1 - 1, -1))
assert SCAN1 == [1000, 999]

# Example 2: the replay after inclusion at 1 001; when it falls out of the window
H2 = 1001
FLOOR2 = FLOOR1
READS2 = 1                                        # the walk starts at the head #1001, which holds it: the first read matches
LAST_H = max(h for h in range(H2, H2 + 2 * W) if check_anchor(A1, h + 1, W) == "Ok")
assert LAST_H == 1497 and check_anchor(A1, LAST_H + 2, W) == "AnchorBelowWindow"
WORST2 = LAST_H - H2 + 1                          # head-first down to #1001
WF2 = window_floor(LAST_H + 1, W)                 # intake's scan for s = LAST_H + 1
assert WORST2 == 497 and WF2 == 999 and max(FLOOR2, WF2) <= H2    # the clamp never cuts off the inclusion

# Example 3: a block at 1 002 with a transfer anchored at the window floor
S3 = 1002
A3 = S3 - W
FLOOR3 = A3 + 1
SPAN3 = (S3 - 1) - FLOOR3 + 1
assert (A3, FLOOR3, SPAN3) == (502, 503, W - 1) and check_anchor(A3, S3, W) == "Ok" and check_anchor(A3 - 1, S3, W) == "AnchorBelowWindow"
WF3 = window_floor(S3, W)
assert WF3 == FLOOR3 == 503                       # an anchor at the window floor: the two floors meet
MIX3 = [502, 900, 1000]
assert max(min(a + 1 for a in MIX3), WF3) == 503
MIX3B = [200, 900]                                # an anchor below the window (Tier 1 without a locked W let it in)
assert max(min(a + 1 for a in MIX3B), WF3) == 503 and check_anchor(200, S3, W) == "AnchorBelowWindow"
# The rules.rs fixture (W = 16): #0 genesis (its node-#0 self-transfer at anchor 0, FR54), #1 chain config, #2 a transfer, #3 a balance
# block; a block #4 anchored at 2 / 1 / 0.
_RT = src(BC, "src/api/tests/rules.rs")
assert "for (anchor, reads) in [(2, 0), (1, 1), (0, 2)] {" in _RT
FIX3 = {0: "genesis, a transaction block", 1: "chain config", 2: "transaction", 3: "balance"}
FIX3_ROWS = []
for anchor in (2, 1, 0):
    floor = max(inclusion_floor_of(anchor), window_floor(4, 16))                  # W = 16: s - W <= 0, the clamp is 0
    walked = [s for s in (3, 2, 1, 0) if s >= floor]
    reads = sum(FIX3[s] != "chain config" and FIX3[s] != "balance" for s in walked)
    FIX3_ROWS.append((anchor, floor, walked, reads))
assert window_floor(4, 16) == 0 and [r[3] for r in FIX3_ROWS] == [0, 1, 2]
# the_duplicate_scan_stops_at_the_window (W = 6): #2..#8 on ready_genesis_w6, #6 a snapshot (balance), #7 a chain config, the rest transaction
# blocks; a transfer at #9 anchored at 0.
for _frag in ("6 => snapshot_block(&bc, seq, prev),", "7 => w6_config_anchor_block(seq, prev),", "_ => w6_clean_block(seq, prev, 0),",
              "let nt = transfer_with(0, 6, TEST_TRANSFER_FEE, 0, 9);", "Some(ValidationReason::AnchorBelowWindow)",
              'assert_eq!(counted(&DUPLICATE_SCAN_READS) - before, 3, "the step");', 'assert_eq!(counted(&DUPLICATE_SCAN_READS) - before, 3, "intake");',
              "bc.already_confirmed(&view_of(nt.as_bytes()), head, 9),"):
    assert _frag in _RT, _frag
W6, S6, A6 = 6, 9, 0
KIND6 = {1: "chain config", 6: "balance (snapshot)", 7: "chain config"}
KIND6.update({q: "transaction" for q in range(2, 9) if q not in KIND6})
WALK6 = {"unclamped (before the self-review)": [q for q in range(S6 - 1, 0, -1) if q >= A6 + 1],
         "clamped (01f79ec)": [q for q in range(S6 - 1, 0, -1) if q >= max(A6 + 1, window_floor(S6, W6))]}
READS6 = {k: [q for q in v if KIND6[q] == "transaction"] for k, v in WALK6.items()}
assert window_floor(S6, W6) == 4 and READS6["clamped (01f79ec)"] == [8, 5, 4] and len(READS6["unclamped (before the self-review)"]) == 5
assert anchor_below_window(A6, S6, W6)

# Example 4: a registration price program (invented): 25 + 20 * registered_node_count
def price_of(count):
    return 25 + 20 * count


MAXK4 = 3                                          # nodes 0..3 registered
COUNT4 = MAXK4 + 1
FEE4 = SZ["REG"] * FMIN
assert (price_of(COUNT4), price_of(COUNT4 + 1), FEE4) == (105, 125, 193)


def reg_step(slot, price, max_known):
    """The registration arm's order after the signature: watermark, then price (DEC-355); served chain-info = max_known + 1."""
    if slot != max_known + 1:
        return "RegistrationWatermark"
    if price != price_of(max_known + 1):
        return "RegistrationPriceMismatch"
    return None


EX4 = []
for slot, price in ((4, 105), (4, 125), (5, 125), (3, 105)):
    r = reg_step(slot, price, MAXK4)
    EX4.append((slot, price, r, "AcceptedToMempool" if r is None else outcome_of(r, slot, MAXK4)))
assert [x[3] for x in EX4] == ["AcceptedToMempool", "Rejected", "Deferred", "Rejected"]
# The same block carrying two registrations: the watermark runs (slot 5 follows slot 4), the price is the block's pre-state (DEC-312).
def reg_step_in_block(slot, price, running_max_known, block_count):
    if slot != running_max_known + 1:
        return "RegistrationWatermark"
    if price != price_of(block_count):
        return "RegistrationPriceMismatch"
    return None


EX4B = []
for second in (105, 125):
    first_r = reg_step_in_block(4, 105, MAXK4, COUNT4)
    now = reg_step_in_block(5, second, MAXK4 + 1, COUNT4)
    before = reg_step_in_block(5, second, MAXK4 + 1, COUNT4 + 1)          # 0e563d2: the running count
    EX4B.append((second, first_r, now, before))
assert EX4B == [(105, None, None, "RegistrationPriceMismatch"), (125, None, "RegistrationPriceMismatch", None)]
assert reg_step_in_block(5, 125, MAXK4, COUNT4) == "RegistrationWatermark"       # slot 5 without slot 4 first
# The suite's analogues (rules.rs): registration_price = 10 * count, tx_fee_per_byte_max = 10 * count, a one-node pre-state.
for _frag in ("(20, Some(ValidationReason::RegistrationPriceMismatch)),", "for (per_byte, reason) in [(10, None), (15, Some(ValidationReason::FeeOutOfPolicy))] {",
              "let nt = transfer_with(1, 5, per_byte * size, 1, 0);", "let size = NODE_TRANSFER_SIZE as u32;"):
    assert _frag in _RT, _frag
EX4F = [(pb, fee_violates(pb * SZ["NT"], SZ["NT"], FMIN, 10 * 1), fee_violates(pb * SZ["NT"], SZ["NT"], FMIN, 10 * 2)) for pb in (10, 15)]
assert EX4F == [(10, False, False), (15, True, False)]                       # 15 per byte passed at the running count 2

# Example 5: the DEC-353 cases on faulty_utxo_genesis (W = 16)
_IT = src(BC, "src/api/tests/intake.rs")
for _frag in ("let competing = utxo_tx(5, &[(3, 0, 60 + CX_FEE)], None, &[Ok(60)]);",
              "let missing = utxo_tx(5, &[(3, 5, 60 + CX_FEE)], None, &[Ok(60)]);",
              "&[(3, 0, 60 + CX_FEE), (3, 1, 40 + CX_FEE)],", "assert_eq!(counted(&DUPLICATE_SCAN_READS), before, \"a set bit: no scan\");"):
    assert _frag in _IT, _frag
CXF = int(re.search(r"const CX_FEE: u64 = ([0-9_]+);", src(BC, "src/api/tests/mod.rs")).group(1).replace("_", ""))
assert CXF == 1000
EX5_H, EX5_W = 4, 16
assert (EX5_H + 1) - 3 < EX5_W                    # distance 2 < W: locate_utxo_source passes
TEST_HZ = int(re.search(r"const TEST_H: u32 = (\d+);", src(BC, "src/api/tests/mod.rs")).group(1))
assert TEST_HZ == 8


def switchable_from(h, hz):                       # transaction_intake.rs: h - H + 1 (saturating); s without H
    return h + 1 if hz is None else max(0, h - hz) + 1


def ex5(inputs, bits, sig_ok):
    """apply_complex's pass 1 on UTXO inputs: inputs [(block_seq, index)]; bits {(seq, idx): bit}; outputs 0 and 1 exist in #3."""
    spent_all = all(bits.get(i, 0) != 1 for i in inputs)
    floor = max(max(s for s, _ in inputs) + 1, window_floor(EX5_H + 1, EX5_W))     # the clamp is 0, no effect
    scan = [s for s in range(EX5_H, floor - 1, -1)] if spent_all else []
    deferred, reads, verified = None, 0, 0
    for i in inputs:                              # pass 1: one read per UTXO input, the address signature where an output exists
        reads += 1
        exists = i[1] in (0, 1)
        if exists:
            if not sig_ok:
                zone = i[0] >= switchable_from(EX5_H, TEST_HZ)
                return spent_all, scan, reads, verified, "UtxoSignatureInvalid", "Deferred" if zone else "Rejected"
            verified += 1
        if bits.get(i, 0) != 1 and deferred is None:
            deferred = "UtxoUnavailable"
    if deferred:
        return spent_all, scan, reads, verified, deferred, "Deferred"
    return spent_all, scan, reads, verified, None, "AcceptedToMempool"


BITS5 = {(3, 0): 0, (3, 1): 1}
EX5 = [("competing variant of the spent (3, 0), validly signed", [(3, 0)], True),
       ("forged (signed by another key)", [(3, 0)], False),
       ("(3, 5): an output #3 does not hold", [(3, 5)], True),
       ("(3, 0) spent + (3, 1) unspent", [(3, 0), (3, 1)], True)]
EX5_ROWS = [(n,) + ex5(i, BITS5, ok) for n, i, ok in EX5]
assert [r[6] for r in EX5_ROWS] == ["Deferred", "Deferred", "Deferred", "Deferred"]
assert "assert_eq!(submit(&mut bc, forged.as_bytes()), O::Deferred);" in _IT                   # DEC-361: #3 lies in the zone at h = 4
assert [len(r[2]) for r in EX5_ROWS] == [1, 1, 1, 0] and [r[3] for r in EX5_ROWS] == [1, 1, 1, 2]


# Example 6: a read fault in intake's chain scan (intake.rs a_scan_read_fault_defers_only_what_the_dry_run_accepts)
for _frag in ("bc.storage.failing_read_slot = bc.active_chain_head_idx;", "let forged = transfer_by(0, 2, 0, 5, 2, TEST_TRANSFER_FEE, 1, 0);",
              "let valid = zero_transfer(2, 1, 0);", "assert_eq!(submit(&mut bc, forged.as_bytes()), O::Rejected);",
              "assert_eq!(submit(&mut bc, valid.as_bytes()), O::Deferred);", '"only the valid one held"', "O::DuplicateInMempool,"):
    assert _frag in _IT, _frag


def intake_after_fault(dry, fault, pre_review):
    """transaction_intake.rs classify_transaction, steps 3-4: before 01f79ec a fault returned Deferred; now only Accepted is capped."""
    if pre_review:
        return "Deferred" if fault else dry
    return "Deferred" if fault and dry == "AcceptedToMempool" else dry


EX6 = [("forged: <code>transfer_by(0, 2, ..)</code> &#x2014; initializer node #0, signed with key 2", "TransactionSignatureInvalid", "Rejected"),
       ("valid: <code>zero_transfer(2, 1, 0)</code> &#x2014; node #0, its own key, anchor 2", "&#x2014; (applies)", "AcceptedToMempool")]
EX6_ROWS = [(n, r, d, intake_after_fault(d, True, True), intake_after_fault(d, True, False)) for n, r, d in EX6]
assert [(x[3], x[4]) for x in EX6_ROWS] == [("Deferred", "Rejected"), ("Deferred", "Deferred")]


def tr(cells, cls=None):
    return "<tr>%s</tr>" % "".join('<td%s>%s</td>' % (' class="%s"' % c if c else "", v) for v, c in zip(cells, cls or [None] * len(cells)))


# Example 7: future references (intake.rs a_future_reference_is_judged_in_full; faulty_utxo_genesis, h = 3, W = 16)
for _frag in ("let (mut bc, _) = faulty_utxo_genesis(); // h = 3, W = 16", "let valid = zero_transfer(10, 1, 0);",
              "let forged = transfer_by(0, 2, 0, 5, 10, TEST_TRANSFER_FEE, 1, 0);", "let self_vote = transfer_by(1, NODE_ONE_KEY, 0, 5, 10, TEST_TRANSFER_FEE, 1, 0);",
              "let overspend = utxo_tx_vote(1, 11, &[], Some((0, 5)), &[Err((1, 6))]);", "let at_horizon = zero_transfer(19, 1, 1);",
              "let beyond = zero_transfer(20, 1, 1);", "assert_eq!(submit(&mut bc, at_horizon.as_bytes()), O::Deferred);",
              "assert_eq!(submit(&mut bc, beyond.as_bytes()), O::Rejected);", '"its key is searched"'):
    assert _frag in _IT, _frag
H7, W7 = 3, 16


def intake_future(highest, verdict, pre_review):
    """classify_transaction step 1 and the cap. verdict: what Tier 1 at max(s, floor) and the dry-run answer for this transaction."""
    s, floor = H7 + 1, inclusion_floor_of(highest)
    if pre_review:                                                         # 01f79ec: Tier 1 at s; anchor >= s -> Deferred at once
        return "Deferred" if highest >= s else verdict
    if floor - 1 > H7 + W7:
        return "Rejected"
    future = floor > s
    return "Deferred" if future and verdict == "AcceptedToMempool" else verdict


EX7 = [("forged: node #0&#x2019;s transfer signed with key 2", 10, "Rejected", "dry-run: <code>TransactionSignatureInvalid</code>"),
       ("a self-vote: node #1 votes 1", 10, "Rejected", "Tier 1 at 11: <code>check_no_self_vote</code>"),
       ("outputs above inputs: a balance input of 5, an output of 6", 11, "Rejected", "Tier 1 at 12: the sums"),
       ("valid: node #0&#x2019;s transfer", 10, "AcceptedToMempool", "dry-run applies; capped"),
       ("valid, at the horizon <i>h</i> + W = 19", 19, "AcceptedToMempool", "19 &#x2264; 19: judged, capped"),
       ("valid, beyond it: anchor 20", 20, "AcceptedToMempool", "20 &gt; 19: Rejected before Tier 1")]
EX7_ROWS = [(n, a, w, intake_future(a, v, True), intake_future(a, v, False)) for n, a, v, w in EX7]
assert [r[4] for r in EX7_ROWS] == ["Rejected", "Rejected", "Rejected", "Deferred", "Deferred", "Rejected"]
assert [r[3] for r in EX7_ROWS] == ["Deferred"] * 6

# Example 8: the switchable zone (intake.rs utxo_content_is_final_below_the_switch_bound; ready_genesis_w6, W = 6, H = 3)
for _frag in ("let (mut bc, _, b1) = ready_genesis_w6();", "let mint = complex_tx_block(3, b2.view().hash(), 0, 0, &[&mint_tx]);",
              "let forged = |out| utxo_tx_signed(0, 7, &[(3, 1, 40 + CX_FEE)], None, &[Ok(out)], &other_key());",
              "let mismatch = |out| utxo_tx(7, &[(3, 1, 41 + CX_FEE)], None, &[Ok(out)]);", '"forged, switchable"', '"amount, switchable"',
              "// The bound itself: `h − H + 1 = 3` is still switchable.", '"forged, final"', '"amount, final"',
              "assert_eq!(submit(&mut bc, valid.as_bytes()), O::AcceptedToMempool);"):
    assert _frag in _IT, _frag
H8 = 3
assert re.search(r"const fn test_horizon\(w: u32\) -> u32 \{\n    if w >= TEST_W \{\n        return TEST_H;\n    \}\n    let mut h = 3;\n    while h < w \{\n        if w\.is_multiple_of\(h\)", src(BC, "src/api/tests/mod.rs"))
assert next(h for h in range(3, 6) if 6 % h == 0) == H8                   # test_horizon(6)
REF8 = 3
EX8 = []
for head in (3, 4, 5, 6):
    sf = switchable_from(head, H8)
    now = "Deferred" if REF8 >= sf else "Rejected"
    EX8.append((head, sf, now, {3: "asserted", 4: "computed", 5: "asserted (the bound)", 6: "asserted"}[head]))
assert [x[2] for x in EX8] == ["Deferred", "Deferred", "Deferred", "Rejected"] and EX8[2][1] == REF8

# Example 9: a registration copy under another sponsor (intake.rs a_registration_copy_under_another_sponsor_does_not_block_it)
for _frag in ("let genuine = registration_tx(3, 0, 2, 0x32);", "let copy = Registration::new(\n        1,\n        3,\n        9,\n        2,",
              "&[0x55; SIGNATURE_SIZE],", 'assert_eq!(submit(&mut bc, copy.as_bytes()), O::Deferred, "the copy");', '"the genuine one"', '"its retry"'):
    assert _frag in _IT, _frag


def reg_key(r, pre_review):                       # duplicate.rs same_key, registration arm: the key; since DEC-358 (key, initializer)
    return r["key"] if pre_review else (r["key"], r["init"])


COPY9 = {"key": "0x32", "init": 9}
GEN9 = {"key": "0x32", "init": 0}
EX9 = []
for pre in (True, False):
    pool = [reg_key(COPY9, pre)]                                            # the copy: UnseededActor before its signature -> Deferred, admitted
    genuine = "DuplicateInMempool" if reg_key(GEN9, pre) in pool else "AcceptedToMempool"
    EX9.append(genuine)
assert EX9 == ["DuplicateInMempool", "AcceptedToMempool"]


def ex7_rows():
    return "".join(tr((n, str(a), "%d &#x2192; %s" % (inclusion_floor_of(a), "beyond" if inclusion_floor_of(a) - 1 > H7 + W7 else "future"), w, "<b>%s</b>" % b, "<b>%s</b>" % o),
                      [None, "m", "m", None, "old", "res"]) for n, a, w, b, o in EX7_ROWS)


def ex8_rows():
    return "".join(tr(("#%d" % h, "%d &#x2212; %d + 1 = %d" % (h, H8, sf) if h >= H8 else "1", "%d %s %d" % (REF8, "&#x2265;" if REF8 >= sf else "&lt;", sf),
                       "<b>Rejected</b>", "<b>%s</b>" % now, src_), ["m", "m", "m", "old", "res", None]) for h, sf, now, src_ in EX8)


def ex9_rows():
    rows = [("the copy: sponsor node #9 (unknown), the genuine key and proof, a garbage signature", "UnseededActor before its signature (key missing)", "<b>Deferred</b>", "<b>Deferred</b>"),
            ("the genuine one: sponsor node #0, same key", "same <code>new_public_key</code>; sponsor 0 &#x2260; 9", "<b>%s</b>" % EX9[0], "<b>%s</b>" % EX9[1]),
            ("the genuine one again", "its own entry: same key, same sponsor", "<b>DuplicateInMempool</b>", "<b>DuplicateInMempool</b>")]
    return "".join(tr(r, [None, None, "old", "res"]) for r in rows)


def ex1_rows():
    rows = [
        ("1", "DEC-223 size", "%d &#x2264; %s &#x2212; %d &#x2212; 2 = %s" % (SZ["NT"], nb(LIMIT), SZ["HDR"], nb(ROOM)), "pass"),
        ("1", "Tier 1 at s = %s" % nb(S1), "%d &lt; %s and %d &#x2265; %s &#x2212; %d = %d (= S_tail)" % (A1, nb(S1), A1, nb(S1), W, S1 - W), "pass"),
        ("2", "mempool key", "no entry with (initializer, receiver, %s, %d, comment)" % (nb(AMT1), A1), "no match"),
        ("3", "window scan", "floor %d + 1 = %d; walk from the head #%s down: #%s, #%s &#x2014; a read for each that is a transaction block (&#x2264; %d)"
         % (A1, FLOOR1, nb(H1), nb(SCAN1[0]), nb(SCAN1[1]), len(SCAN1)), "no key"),
        ("4", "fee (served, defaults)", "%d &#xD7; %d = %d &#x2264; %d &#x2264; %d &#xD7; %d = %s" % (FMIN, SZ["NT"], FMIN * SZ["NT"], FEE1, FMAX, SZ["NT"], nb(FMAX * SZ["NT"])), "pass"),
        ("4", "DEC-190, anchor (held W)", "vote &#x2260; 0 or initializer &#x2260; 0; %d &#x2265; %d" % (A1, S1 - W), "pass"),
        ("4", "signature, receiver, vote target", "one Schnorr verification (idx = NONE_REF: never skipped at intake)", "pass"),
        ("4", "balance, effects", "debit %s + %d = %s from the initializer, credit %s to the receiver" % (nb(AMT1), FEE1, nb(AMT1 + FEE1), nb(AMT1)), "applied"),
        ("4", "invert_transaction", "credit %s back, debit %s from the receiver" % (nb(AMT1 + FEE1), nb(AMT1)), "restored"),
        ("5", "try_add(tx, %d, false)" % FEE1, "admitted (no FR33 refusal)", "<b>AcceptedToMempool</b>"),
    ]
    return "".join(tr(r, ["n", None, "m", "res"]) for r in rows)


def ex2_rows():
    rows = [
        ("node A (admitted it in Example 1)", "Tier 1 at s = %s: %d &#x2265; %d" % (nb(H2 + 1), A1, H2 + 1 - W), "step 2: the entry still has its key (FR32&#x2019;s removal is Story 7.4)", "&#x2014;", "<b>DuplicateInMempool</b>"),
        ("node B (never saw it)", "pass", "step 3: floor %d; the walk reads the head #%s first and finds it" % (FLOOR2, nb(H2)), str(READS2), "<b>AlreadyConfirmed</b>"),
        ("node B, re-signed at fee 150", "pass", "same key (the fee is not in it): found at #%s" % nb(H2), str(READS2), "<b>AlreadyConfirmed</b>"),
        ("node B at h = %s" % nb(LAST_H), "%d &#x2265; %s &#x2212; %d = %d" % (A1, nb(LAST_H + 1), W, LAST_H + 1 - W), "the walk from #%s down to #%s, where it is" % (nb(LAST_H), nb(H2)), "&#x2264; %d" % WORST2, "<b>AlreadyConfirmed</b>"),
        ("node B at h = %s" % nb(LAST_H + 1), "%d &lt; %d: <code>AnchorBelowWindow</code>" % (A1, LAST_H + 2 - W), "&#x2014;", "0", "<b>Rejected</b>"),
    ]
    return "".join(tr(r, [None, "m", None, "m", "res"]) for r in rows)


def ex4_rows():
    out = []
    for slot, price, r, o in EX4:
        why = {None: "watermark %d = %d + 1 &#x2713;; price f(%d) = %d &#x2713;" % (slot, MAXK4, COUNT4, price_of(COUNT4)),
               "RegistrationPriceMismatch": "watermark &#x2713;; carries %d &#x2260; f(%d) = %d" % (price, COUNT4, price_of(COUNT4)),
               "RegistrationWatermark": ("%d &gt; %d + 1: a later slot, signature already verified; its price is never judged now" % (slot, MAXK4) if slot > MAXK4 + 1
                                         else "%d &#x2264; %d: the slot is taken" % (slot, MAXK4))}[r]
        out.append(tr(("slot %d" % slot, str(price), why, "<code>%s</code>" % (r or "Ok"), "<b>%s</b>" % o), ["n", "m", None, None, "res"]))
    return "".join(out)


def ex5_rows():
    out = []
    for name, spent_all, scan, res_reads, verified, reason, o in EX5_ROWS:
        out.append(tr((name, "yes" if spent_all else "no (one bit is 1)", ("#%s (%d read)" % (", #".join(map(str, scan)), len(scan))) if scan else "skipped (0 reads)",
                       "%d read of #3%s" % (res_reads, ", input verified" if verified else (", nothing to verify" if res_reads else "")),
                       "<code>%s</code>" % reason, "<b>%s</b>" % o), [None, "m", "m", "m", None, "res"]))
    return "".join(out)


def ex4b_rows():
    out = []
    for second, first_r, now, before in EX4B:
        out.append(tr(("#4 at 105, then #5 at %d" % second, "5 = 4 + 1 &#x2713; (the running watermark)",
                       "%d %s f(4) = 105" % (second, "=" if second == 105 else "&#x2260;"), "<code>%s</code>" % (now or "Ok"),
                       "<code>%s</code> (f(5) = 125)" % (before or "Ok")), [None, "m", "m", "res", "old"]))
    for pb, now, before in EX4F:
        out.append(tr(("a registration, then a transfer at %d per byte" % pb, "&#x2014;",
                       "%d &#x2264; 10 &#xB7; count = 10 (one-node pre-state)" % pb if not now else "%d &gt; 10 &#xB7; count = 10 (one-node pre-state)" % pb,
                       "<code>%s</code>" % ("FeeOutOfPolicy" if now else "Ok"), "<code>%s</code> (max 20)" % ("FeeOutOfPolicy" if before else "Ok")),
                      [None, "m", "m", "res", "old"]))
    return "".join(out)


def win6_rows():
    out = []
    for k, walk in WALK6.items():
        out.append(tr((k, ("max(%d + 1, 9 &#x2212; 6 + 1 = 4) = %d" if k.startswith("clamped") else "%d + 1 = %d") % (A6, walk[-1]),
                       ", ".join("#%d%s" % (q, "" if KIND6[q] == "transaction" else " (%s)" % KIND6[q]) for q in walk),
                       "%d (#%s)" % (len(READS6[k]), ", #".join(map(str, READS6[k])))), [None, "m", None, "m"]))
    return "".join(out)


def ex6_rows():
    return "".join(tr((n, "fails (the head&#x2019;s read)", "<code>%s</code>" % r, "<b>%s</b>" % b, "<b>%s</b>" % a), [None, "m", None, "old", "res"])
                   for n, r, _, b, a in EX6_ROWS)


def fix3_rows():
    return "".join(tr(("anchor %d" % a, str(f), ", ".join("#%d (%s)" % (s, FIX3[s]) for s in w), str(r)), ["n", "m", None, "m"]) for a, f, w, r in FIX3_ROWS)


# --------------------------------------------------------------------------- implemented algorithms (the order of the key lines is asserted)
def in_order(text, start, keys):
    body = text[text.index(start):]
    pos = [body.index(k) for k in keys]
    assert pos == sorted(pos), (start, pos)


_TI = src(BC, "src/api/transaction_intake.rs")
in_order(_TI, "    fn classify_transaction(", [
    "let Some(h) = self.blocks.get(head)", "let Some(s) = h.checked_add(1)", "if exceeds_block_room(", "|| tx.as_complex().is_some_and(|cx| cx.input_count() == 0)",
    "let floor = inclusion_floor(tx);", ".is_some_and(|w| floor.saturating_sub(1) > h.saturating_add(w))", "let future = floor > s;",
    "match tier1_transaction(", "floor.max(s),", "Err(_) => return O::Rejected,", ".entries_iter()", "let scan_fault = match self.already_confirmed(tx, head, s) {", "Ok(true) => return O::AlreadyConfirmed,",
    "Err(()) => true,", "let max_known = self.node_info.max_known_node_id();", "chain_info_count: self.registered_count(true),",
    "match self.apply_transaction(tx, NONE_REF, head, s, &projection, &mut derivation) {", "self.invert_transaction(tx, head, false);",
    "failed_utxo_ref: derivation.failed_utxo_ref,", ".map_or(s, |horizon| h.saturating_sub(horizon).saturating_add(1)),", "outcome_of(reason, tx, &at)",
    "if (scan_fault || future) && outcome == O::AcceptedToMempool {", "O::Deferred\n        } else {\n            outcome"])
# The future-reference branch no longer answers at step 1 (RD1): no Tier 1 failure maps to Deferred.
assert "Tier1Failure::AnchorSequenceNotBeforeBlock" not in _TI
in_order(_TI, "fn outcome_of(", ["Some(reg) if reg.new_node_id() > at.max_known.saturating_add(1) => O::Deferred,",
                                 "R::UtxoUnresolvable if at.failed_utxo_ref >= at.s => O::Deferred,",
                                 "R::UtxoAmountMismatch | R::UtxoSignatureInvalid\n            if at.failed_utxo_ref >= at.switchable_from =>"])
in_order(_TI, "    pub(super) fn already_confirmed(", ["if let Some(reg) = tx.as_registration() {", "if !is_balance_only(tx) {",
                                            "for ui in cx.inputs().filter_map(|input| input.as_utxo()) {", "Ok(None) => false,", "Err(_) => return Err(()),",
                                            "let floor = inclusion_floor(tx).max(self.window_floor(s));", "self.ancestry_carries(head, floor, &mut |included| same_key(included, tx))"])
_STEP = src(BC, "src/api/step.rs")
_AT = _STEP[_STEP.index("    pub(super) fn apply_transaction("):_STEP.index("    fn apply_complex(")]
_TR = _AT[_AT.index("if let Some(nt) = tx.as_node_transfer() {"):_AT.index("} else if let Some(reg) = tx.as_registration() {")]
_RG = _AT[_AT.index("} else if let Some(reg) = tx.as_registration() {"):_AT.index("} else if let Some(cx) = tx.as_complex() {")]
in_order(_AT, "        let vote = tx.vote();", ["if self.fee_out_of_policy(tx, derivation.chain_info_count) {", "if self.node_zero_self_votes(tx, projection) {",
                                                "if let Some(nt) = tx.as_node_transfer() {"])
in_order(_TR, "if let Some(nt)", ["self.anchor_below_window(nt.anchor_sequence(), seq)", "ValidationReason::UnseededActor", "self.check_node_id_in_range(init)",
                                  "self.verify_tx_signature(tx.as_bytes(), init)", "self.check_node_id_in_range(receiver)", "self.check_vote_target(vote)",
                                  "ValidationReason::InsufficientBalance"])
in_order(_RG, "} else if", ["self.anchor_below_window(reg.anchor_sequence(), seq)", "ValidationReason::UnseededActor", "self.check_node_id_in_range(init)",
                            "ValidationReason::NodeCountExceeded", "self.verify_tx_signature(tx.as_bytes(), init)", "ValidationReason::RegistrationWatermark",
                            "self.registration_price_mismatch(\n                    reg.registration_price(),\n                    derivation.chain_info_count,", "self.check_vote_target(vote)", "ValidationReason::InsufficientBalance",
                            "ValidationReason::DuplicatePublicKey"])
_AC = _STEP[_STEP.index("    fn apply_complex("):]
# Two passes (P1): pass 1 the anchor and every known-key signature, every UTXO resolution (curable failures remembered); pass 2 the
# curable checks and the effects in input order; the spend re-finds its block by the RAM walk.
in_order(_AC, "    fn apply_complex(", ["let mut deferred: Option<(ValidationReason, u32)> = None;", "self.anchor_below_window(bi.anchor_sequence(), seq)",
                                         "&& self.node_info.is_seeded(binit)", "ValidationReason::InputSignatureInvalid", "let address = match self.resolve_utxo(",
                                         "Err(UtxoSpendError::Spent(address)) => {", "deferred.get_or_insert((ValidationReason::UtxoUnavailable, reference));",
                                         "if reference >= seq =>", "return Err(fail(derivation, ValidationReason::UtxoSignatureInvalid));",
                                         "if let Some((reason, reference)) = deferred {", "ValidationReason::UnseededActor", "self.check_node_id_in_range(binit)",
                                         "self.check_vote_target(vote)", "ValidationReason::InsufficientBalance", "self.node_info.debit(binit, bi.amount());",
                                         "if let Ok(Some(ref_idx)) = self.locate_utxo_source(parent, seq, ui.block_sequence())", ".set_utxo_available(ref_idx, ui.output_index() as usize, false);"])
_AC1 = _AC[:_AC.index("if let Some((reason, reference)) = deferred {")]
assert "ValidationReason::UnseededActor" not in _AC1 and "check_vote_target" not in _AC1 and _AC1.count("self.resolve_utxo(") == 1
_AC2 = _AC[_AC.index("if let Some((reason, reference)) = deferred {"):_AC.index("    pub(super) fn invert_transactions(")]
assert "resolve_utxo" not in _AC2 and "view_retained" not in _AC2                      # no second read
in_order(_STEP, "    fn check_vote_target(", ["} else if vote >= self.max_node_count() {", "Err(ValidationReason::NodeCountExceeded)"])
in_order(_STEP, "    fn check_node_id_in_range(", ["} else if node_id >= self.max_node_count() {", "Err(ValidationReason::NodeCountExceeded)"])
in_order(_STEP, "    pub(super) fn derive_block(", ["self.mined_amount_mismatch(view, projection.complete)", "let parent = self",
                                                   "chain_info_count: self.registered_count(projection.complete),",
                                                   ".block_carries_duplicate(view, parent, below)", "for tx in txs.iter() {"])
_OLD_STEP = "\n".join(show(BC, BASE[BC], "src/api/step.rs"))
# The base order the reorder moved (DEC-350 refinement): vote target and balance before the signature.
in_order(_OLD_STEP, "    fn apply_complex(", ["self.check_vote_target(vote)", "ValidationReason::InsufficientBalance", "ValidationReason::InputSignatureInvalid"])
assert "return Err(UtxoSpendError::Invalid(ValidationReason::UtxoUnavailable));" in _OLD_STEP     # DEC-132: no read before
_DUP = src(BC, "src/api/duplicate.rs")
in_order(_DUP, "    pub(super) fn block_carries_duplicate(", ["let Some(txs) = view.transactions() else", "floor = floor.min(inclusion_floor(&tx));",
                                                              "if txs.iter().take(i).any(", "if floor == u32::MAX {",
                                                              "let floor = floor.max(below).max(self.window_floor(view.sequence()));",
                                                              "self.ancestry_carries(parent, floor, &mut |included| {"])
in_order(_DUP, "    pub(super) fn window_floor(", ["self.active_chain_length()", ".map_or(0, |w| match seq.saturating_sub(w) {", "0 => 0,",
                                                   "tail => tail.saturating_add(1),"])
in_order(_DUP, "pub(super) fn inclusion_floor(", ["if highest == 0 {\n        0\n    } else {\n        highest.saturating_add(1)"])
assert "return x.new_public_key() == y.new_public_key() && x.initializer() == y.initializer();" in _DUP
_SV = src(BC, "src/staged_validation.rs")
in_order(_SV, "fn tier1_complex_tx(", ["for (i, input) in cx.inputs().enumerate() {", ".take(i)", "return Err(Tier1Failure::DuplicateUtxoInput);"])
in_order(_DUP, "    pub(super) fn ancestry_carries(", ["let mut buf = [0u8; MAX_BLOCK_SIZE];", "if entry.sequence() < floor {", "if steps > MAX_BLOCKS {",
                                                       "if entry.payload_type() == PAYLOAD_TYPE_TRANSACTION {", "self.view_retained(idx, &mut buf)", "idx = entry.parent_ref();"])
_CC = src(BC, "src/api/chain_config.rs")
# The count is taken once per block (derive_block) and at intake; the source is built from it per check.
in_order(_CC, "    pub(super) fn registered_count(", ["served.then(|| u64::from(self.node_info.max_known_node_id()) + 1)"])
in_order(_CC, "    pub(super) fn projection_chain_info(", ["ProjectionChainInfo::at(self.registered_count(served))"])
assert _STEP.count("let source = ProjectionChainInfo::at(count);") == 2 and _STEP.count("self.projection_chain_info(served)") == 1   # mined_amount only
_FWD = src(BC, "src/api/forward.rs")
assert "self.fee_out_of_policy(&tx, None)" in _FWD and "self.registration_price_mismatch(reg.registration_price(), None)" in _FWD


def fn(x):
    return ' <span class="fn">%s</span>' % x


ALGOS = [
    ("A", "FR14 intake: classify, then admit", ["classify_and_admit", "classify_transaction", "outcome_of", "exceeds_block_room"],
     ol([("n", "<i>h</i> = the active head&#x2019;s sequence (missing &#x2192; <b>Deferred</b>); <i>s</i> = <i>h</i> + 1, <i>s</i> = u32::MAX &#x2192; <b>Rejected</b>." + fn("classify_transaction")),
         ("n", "<code>len &gt; limit &#x2212; HEADER_SIZE &#x2212; 2</code> (DEC-223, enforceable limit) or a zero-input complex transaction (DEC-360) &#x2192; <b>Rejected</b>."),
         ("n", "<i>floor</i> = <code>inclusion_floor(tx)</code>; with a configuration, a highest reference (<i>floor</i> &#x2212; 1) &gt; <i>h</i> + W &#x2192; <b>Rejected</b> (DEC-357 addendum); "
               "<i>future</i> = <i>floor</i> &gt; <i>s</i>."),
         ("c", "<code>tier1_transaction(tx, max(s, floor), enforceable W)</code>: any failure &#x2192; <b>Rejected</b> (was: an anchor or UTXO block &#x2265; <i>s</i> &#x2192; Deferred, here, before everything else); "
               "UTXO outputs &gt; the enforceable cap &#x2192; <b>Rejected</b> (DEC-360). Includes the registration&#x2019;s proof of possession and the distinct-UTXO-output rule (DEC-359)."),
         ("n", "Any mempool entry, Deferred included, with <code>same_key</code> &#x2192; <b>DuplicateInMempool</b> (&#x2264; MAX_ENTRIES compares, no read)."),
         ("n", "<code>already_confirmed(tx, head, s)</code> (procedure B): true &#x2192; <b>AlreadyConfirmed</b>; a read fault &#x2192; remember <code>scan_fault</code> and go on."),
         ("n", "<code>max_known</code> = the watermark; <code>chain_info_count = registered_count(true)</code> (<i>s</i>&#x2019;s pre-state); <code>apply_transaction(tx, NONE_REF, head, s, COMPLETE)</code> on the live projection: Ok &#x2192; "
               "<code>invert_transaction(tx, head)</code>, <b>Accepted</b>; Invalid(reason) &#x2192; <code>outcome_of</code> with a <code>FailureContext</code> (the failing UTXO reference, the switch bound <i>h</i> &#x2212; H + 1); any other error &#x2192; <b>Deferred</b>."),
         ("n", "(<code>scan_fault</code> or <i>future</i>) and Accepted &#x2192; <b>Deferred</b> (verified, but it may be on the chain or not includable yet); every other outcome stands &#x2014; a forgery is Rejected."),
         ("c", "<code>outcome_of</code>: NodeIdOutOfRange, UnseededActor, VoteTargetUnknown, InsufficientBalance, UtxoUnavailable &#x2192; Deferred; RegistrationWatermark with "
               "<code>new_node_id &gt; max_known + 1</code> &#x2192; Deferred, else Rejected; UtxoUnresolvable at a reference &#x2265; <i>s</i> &#x2192; Deferred (DEC-357); UtxoAmountMismatch / UtxoSignatureInvalid "
               "at a reference &#x2265; <i>h</i> &#x2212; H + 1 &#x2192; Deferred, below &#x2192; Rejected (DEC-361); DuplicatePublicKey &#x2192; AlreadyConfirmed; every other reason, NodeCountExceeded included (DEC-359) &#x2192; Rejected." + fn("outcome_of")),
         ("n", "Accepted / Deferred &#x2192; <code>try_add(tx, transaction_fee(tx), is_deferred)</code>; <code>AddResult::Rejected</code> (the FR33 draw) &#x2192; <b>Rejected</b>." + fn("classify_and_admit")),
         ]) + '<span class="bd">Bounds per submission: one Tier 1, &#x2264; MAX_ENTRIES key compares, one scan (&#x2264; W &#x2212; 1 reads, whatever the transaction&#x2019;s references claim: '
              'the floor is clamped to <i>s</i> &#x2212; W + 1; 0 reads for a future reference, whose floor lies above the head), the dry-run&#x2019;s signature checks and &#x2264; 1 read per UTXO input. '
              'An entry lives &#x2264; about 2W blocks (the <i>h</i> + W horizon, then expiry by its anchor). Intake reads no clock (<code>now</code> unused).</span>',
     spec("Story AC9 / DEC-350 / DEC-357..361", [
         ("d", "AC9: &#x201C;1. per-transaction Tier 1 with <code>s = h + 1</code> &#x2026; except AnchorSequenceNotBeforeBlock / UtxoInputNotBeforeBlock &#x2192; Deferred&#x201D; &#x2014; replaced by DEC-357: judged in full at max(<i>h</i> + 1, floor), capped at Deferred; above <i>h</i> + W Rejected."),
         ("m", "&#x201C;2. Mempool key search over every entry, Deferred ones included&#x201D;"),
         ("d", "&#x201C;a UTXO-bearing complex transaction is scanned (from its lowest UTXO <code>block_sequence</code> + 1)&#x201D; &#x2014; built from the <b>highest</b> reference + 1 (tighter, still complete)"),
         ("m", "&#x201C;4. Dry-run &#x2026; signatures verified (never skipped at intake), then exact undo&#x201D;"),
         ("m", "D2 / DEC-350: &#x201C;a local read fault is Deferred&#x201D;, and a Deferred entry is unverified only when its key is missing &#x2014; both hold since the self-review."),
         ("m", "DEC-360: zero-input Rejected, the UTXO-output cap Rejected (ratified by the code review); DEC-359: an id &#x2265; <code>max_node_count</code> Rejected; DEC-361: the switchable zone."),
         ("e", "Head missing / ceiling: not in the story or a decision (panel)."),
         ("d", "D2: &#x201C;Already-confirmed and Duplicate-in-mempool are answered before any signature work&#x201D; &#x2014; a registration pays its proof-of-possession check in step 1 first."),
     ])),
    ("B", "Already on the active chain?", ["already_confirmed", "ancestry_carries", "inclusion_floor", "window_floor"],
     ol([("n", "A registration &#x2192; <code>key_is_registered(new_public_key)</code> (RAM; DEC-352)."),
         ("n", "Not balance-only: a complex transaction with a UTXO input &#x2192; for every UTXO input, the slot <code>ancestor_at(head, block_sequence)</code> and its bit; "
               "if any input&#x2019;s block is not on the ancestry or its bit is 1 &#x2192; <b>false</b>, no read (DEC-353); a broken walk &#x2192; <b>Err</b> (P2: a fault, never &#x201C;unspent&#x201D;)."),
         ("n", "<code>ancestry_carries(head, max(inclusion_floor(tx), window_floor(s)), same_key)</code> (procedure C&#x2019;s walk): the head first, down to one above the highest reference, "
               "never below <i>s</i> &#x2212; W + 1." + fn("window_floor")),
         ]),
     spec("DEC-349 / DEC-352 / DEC-353", [
         ("m", "&#x201C;A registration whose <code>new_public_key</code> is registered &#x2192; AlreadyConfirmed, whatever its <code>new_node_id</code>&#x201D;"),
         ("m", "&#x201C;scanned only when every one of its UTXO inputs has available bit 0&#x201D;"),
     ])),
    ("C", "The FR6 window duplicate check of a block", ["block_carries_duplicate", "window_floor", "ancestry_carries", "derive_block"],
     ol([("n", "In <code>derive_block</code>, a transaction block with <i>s</i> &#x2260; 0, after the block-level checks and before the transaction loop; "
               "<i>below</i> = 0 in a complete projection, else the pass anchor <i>a</i>." + fn("derive_block")),
         ("n", "For each balance-only transaction (a transfer, or a complex one whose inputs are all balance inputs): floor = min(floor, inclusion floor); "
               "an earlier transaction of the block with the same key &#x2192; <b>DuplicateTransaction</b> (no read)."),
         ("n", "No candidate &#x2192; no scan."),
         ("n", "Walk from the parent along <code>parent_ref</code> while the sequence &#x2265; max(floor, below, <code>window_floor(s)</code>) &#x2014; <i>s</i> &#x2212; W + 1, or 0 while <i>s</i> &#x2264; W (block #0&#x2019;s self-transfer, P4): a block whose cached payload type is not "
               "<code>PAYLOAD_TYPE_TRANSACTION</code> costs nothing; every other one is read once into the <code>#[inline(never)]</code> frame&#x2019;s 2&#xA0;KB buffer "
               "and every candidate is compared with every transaction in it &#x2192; a match is <b>DuplicateTransaction</b>." + fn("ancestry_carries")),
         ("n", "A missing slot, a failed read or more than MAX_BLOCKS steps &#x2192; <code>StorageRead</code> (local)."),
         ]) + '<span class="bd">Bound: the blocks between the clamped floor and the parent &#x2014; &#x2264; W &#x2212; 1 reads in every phase, whatever the anchors claim '
              '(the step&#x2019;s own anchor check runs later and refuses anything below the window).</span>',
     spec("Story AC8 / DEC-349", [
         ("m", "&#x201C;once per transaction block, before the transaction loop, so a replayed block is refused before its signatures&#x201D;"),
         ("m", "&#x201C;skip a block whose cached payload type is not a transaction block (no read)&#x201D;"),
         ("m", "&#x201C;Stop at the lower bound, at the segment start <i>a</i> in a window-anchored FR3 pass, or at the retained root&#x201D;"),
         ("m", "&#x201C;At most W &#x2212; 1 reads per applied block&#x201D; &#x2014; enforced by the <code>window_floor</code> clamp (the self-review; before it, only once the anchors were bounded)."),
     ])),
    ("D", "The uniqueness keys", ["same_key", "is_balance_only", "inclusion_floor"],
     ol([("n", "Transfer &#xD7; transfer: <code>(initializer, receiver, amount, anchor_sequence, comment)</code> &#x2014; fee, vote, signature excluded."),
         ("c", "Registration &#xD7; registration: <code>(new_public_key, initializer)</code> (DEC-358; was the key alone). Only the mempool search reaches it: on the chain a registration is matched by <code>key_is_registered</code>."),
         ("n", "Complex &#xD7; complex, both balance-only: the same input count and, pairwise in order, each balance input&#x2019;s <code>(initializer, anchor_sequence, amount, comment)</code>; outputs, vote, signatures excluded."),
         ("n", "Any other complex pair (a UTXO input or zero inputs on either side): the exact bytes."),
         ("c", "Different kinds: never equal. Inclusion floor: max(every anchor, every UTXO <code>block_sequence</code>) + 1, saturating &#x2014; 0 when that maximum is 0 (P4)." + fn("inclusion_floor")),
         ]),
     spec("DEC-354 / DEC-358", [("m", "&#x201C;Balance-only: the ordered balance inputs &#x2026; outputs, <code>vote</code> and signatures excluded&#x201D;"),
                      ("m", "&#x201C;UTXO-bearing: the exact bytes&#x201D;"),
                      ("m", "DEC-358: &#x201C;a registration&#x2019;s Duplicate-in-mempool key is <code>(new_public_key, initializer)</code>; Already-confirmed stays by key alone&#x201D;"),
                      ("e", "Zero-input complex keyed by bytes: not stated (it never reaches a key at intake, and the block rule skips it).")])),
    ("E", "Fee policy and registration price", ["fee_violates", "fee_out_of_policy", "registration_price_mismatch", "registered_count", "ProjectionChainInfo::at", "tier2_check"],
     ol([("n", "<code>fee_violates(fee, size, min, max)</code>: <code>min&#xB7;size</code> overflows or fee &lt; it &#x2192; violation; else violation iff "
               "<code>max&#xB7;size</code> does not overflow and fee &gt; it. Inverted range: no fee passes." + fn("fee_violates")),
         ("n", "<code>fee_out_of_policy(tx, count)</code>: zero inputs &#x2192; exempt; no configuration &#x2192; no check; resolve min and max with "
               "<code>ProjectionChainInfo::at(count)</code>; a declined read &#x2192; skipped; else the predicate on <code>transaction_fee(tx)</code> and <code>tx.len()</code>."),
         ("n", "<code>registration_price_mismatch(price, count)</code>: the same binding, <code>price != registration_price()</code>."),
         ("n", "<b>Binding</b>: <code>derive_block</code> takes <code>chain_info_count = registered_count(projection.complete)</code> <b>once, before the transaction loop</b> "
               "(Ready, a complete pass: the watermark + 1 at the block&#x2019;s pre-state; a window-anchored pass: <code>None</code>, declined); intake takes <code>registered_count(true)</code>; "
               "Tier 2 passes <code>None</code> (literal values judged, chain-info-bound ones skipped until the replay)." + fn("registered_count")),
         ("n", "<b>Where</b>: the top of <code>apply_transaction</code> for every non-genesis transaction (fee), the registration arm after the watermark (price), "
               "and Tier 2 for each transaction of a side block."),
         ]),
     spec("FR56 / DEC-311 / DEC-312 / DEC-305", [
         ("m", "&#x201C;Exact with <code>checked_mul</code>: an overflowing lower product fails, an overflowing upper product holds&#x201D;"),
         ("m", "&#x201C;through the same pre-state source and skip as <code>mined_amount_mismatch</code>&#x201D;"),
         ("m", "&#x201C;at the block&#x2019;s pre-state&#x201D; (DEC-312, spec &#xA7;4.6 rule 4) &#x2014; since the self-review; before it the running watermark, which a registration earlier in the block moved."),
     ])),
    ("F", "The anchor lower bound", ["check_anchor", "anchor_below_window", "tier1_transaction"],
     ol([("n", "Tier 1 (<code>check_anchor</code>): block #0 exempt; <code>s &#x2264; anchor</code> &#x2192; AnchorSequenceNotBeforeBlock; with the durably locked W, "
               "<code>anchor &lt; max(0, s &#x2212; W)</code> &#x2192; AnchorBelowWindow. Transfers, registrations (DEC-356) and balance inputs."),
         ("n", "Step (<code>anchor_below_window</code>): <i>s</i> &#x2260; 0 and the held W (tentative or durable) and <code>anchor &lt; max(0, s &#x2212; W)</code> &#x2192; AnchorBelowWindow, in every phase."),
         ("c", "UTXO distance: <code>consuming_seq &#x2212; block_sequence &#x2265; W</code> &#x2192; UtxoUnresolvable (was <code>&gt; W</code>; DEC-196 (b))." + fn("locate_utxo_source")),
         ]),
     spec("DEC-174 / DEC-196 / DEC-356", [("m", "&#x201C;anchor &#x2265; max(0, s &#x2212; W), computed without u32 underflow; a violation is exact evidence&#x201D;"),
                                          ("m", "&#x201C;<code>w: Option&lt;u32&gt;</code>, <code>Some</code> only once the configuration is durably locked&#x201D;")])),
    ("G", "Node #0&#x2019;s self-vote", ["node_zero_self_votes"],
     ol([("n", "<code>vote &#x2260; 0</code> &#x2192; fine; watermark not authoritative (<code>!(complete || saw_balance_block)</code>) &#x2192; fine; live (running) watermark 0 &#x2192; fine &#x2014; the transaction&#x2019;s pre-state, not the block&#x2019;s."),
         ("n", "Else node #0 as a transfer / registration initializer, or as any balance input&#x2019;s initializer &#x2192; <b>NodeZeroSelfVote</b>. A UTXO-only spend with vote 0 is not node #0&#x2019;s initiation."),
         ]),
     spec("DEC-190 / AC7", [("m", "&#x201C;valid only if <code>max_known_node_id() == 0</code> in its pre-state&#x201D;"),
                            ("m", "&#x201C;reword <code>check_no_self_vote</code>&#x2019;s doc&#x201D; &#x2014; done in the self-review: the Tier 1 half is structural, the pre-state half is the step&#x2019;s.")])),
    ("H", "A complex transaction&#x2019;s inputs (two passes)", ["apply_complex", "resolve_utxo", "locate_utxo_source"],
     ol([("c", "<b>Pass 1</b>, no effects, per input in order. A balance input: the anchor bound; if its initializer is seeded, its signature (fail &#x2192; InputSignatureInvalid). "
               "(Was: one loop, the signature after UnseededActor and the range, before the vote target.)" + fn("apply_complex")),
         ("c", "A UTXO input: <code>resolve_utxo</code> &#x2014; causality, distance &lt; W, the RAM ancestor walk (below the anchor: trusted in a window-anchored pass), "
               "<b>one read</b> of the referenced block: the output with the declared amount &#x2192; its address (bit 1) or <code>Spent(address)</code> (bit &#x2260; 1); another amount &#x2192; UtxoAmountMismatch; "
               "no such output &#x2192; UtxoUnavailable; a failed read &#x2192; StorageRead." + fn("resolve_utxo")),
         ("n", "Unless the block&#x2019;s signatures are accepted, the input signature against the address (fail &#x2192; <b>UtxoSignatureInvalid</b>, DEC-361). Spent, no such output, or "
               "a reference &#x2265; <i>s</i> (intake only) &#x2192; remembered as the first curable failure; a hard failure returns at once, naming its reference (<code>failed_utxo_ref</code>)."),
         ("n", "After every input: a remembered curable failure &#x2192; returned now (UtxoUnavailable / UtxoUnresolvable with its reference)."),
         ("c", "<b>Pass 2</b>, per input in order: a balance input &#x2192; UnseededActor, range, vote target, balance, debit; a UTXO input &#x2192; clear its bit, the block re-found by "
               "<code>locate_utxo_source</code> (RAM, no second read). Then the outputs." + fn("locate_utxo_source")),
         ]) + '<span class="bd">Bound: one read per UTXO input (pass 1); pass 2 reads nothing. Tier 1 keeps the UTXO inputs distinct (DEC-359), so pass 2 never meets a spend pass 1 did not resolve.</span>',
     spec("DEC-350 / DEC-353 / DEC-361 / P1", [("m", "DEC-353: &#x201C;if the output exists, the input signature is verified against its address first &#x2026; and only then is the input UtxoUnavailable&#x201D;"),
                      ("m", "P1: &#x201C;verify every resolvable input signature first&#x201D; &#x2014; a forged later input is no longer hidden behind an earlier curable one."),
                      ("m", "DEC-361: a declared-amount or address-signature mismatch is Deferred at a reference &#x2265; <i>h</i> &#x2212; H + 1 at intake, Rejected below; <code>UtxoSignatureInvalid</code> separate."),
                      ("e", "A failed read on this path is local (StorageRead), and the read runs under accepted signatures: not stated (panel).")])),
]


def algos_html():
    out = []
    for k, title, cards, steps, sp in ALGOS:
        links = " &#xB7; ".join('<a href="#%s">%s</a>' % (cid(t), esc(t)) for t in cards)
        out.append('<div class="alg"><h4>%s. %s <span class="fn">&#x2192; %s</span></h4><div>%s</div>%s</div>' % (k, title, links, steps, sp))
    return "".join(out)


def order_table():
    rows = [
        ("Transfer", "UnseededActor &#x2192; initializer and receiver range &#x2192; vote target &#x2192; <b>signature</b> &#x2192; balance",
         "<b>fee &#x2192; DEC-190</b> &#x2192; <b>anchor</b> &#x2192; UnseededActor &#x2192; initializer range &#x2192; <b>signature</b> &#x2192; receiver range &#x2192; vote target &#x2192; balance"),
        ("Registration", "UnseededActor &#x2192; range &#x2192; overflow &#x2192; node cap &#x2192; watermark &#x2192; vote target &#x2192; <b>signature</b> &#x2192; balance &#x2192; key",
         "<b>fee &#x2192; DEC-190</b> &#x2192; <b>anchor</b> &#x2192; UnseededActor &#x2192; range &#x2192; overflow &#x2192; node cap &#x2192; <b>signature</b> &#x2192; watermark &#x2192; <b>price</b> &#x2192; vote target &#x2192; balance &#x2192; key"),
        ("Complex, pass 1 (every input)", "one loop; per balance input: UnseededActor &#x2192; range &#x2192; vote target &#x2192; balance &#x2192; <b>signature</b> &#x2192; debit; per UTXO input: resolve (bit 0 &#x2192; UtxoUnavailable, no read) &#x2192; signature &#x2192; clear the bit",
         "(fee, DEC-190 once per transaction) balance input: <b>anchor</b> &#x2192; <b>signature</b> if seeded; UTXO input: resolve (distance <b>&lt; W</b>, <b>one read</b>; amount; spent / missing / future &#x2192; remembered) &#x2192; <b>address signature</b> (<code>UtxoSignatureInvalid</code>); then the remembered curable failure"),
        ("Complex, pass 2 (every input)", "&#x2014;",
         "balance input: UnseededActor &#x2192; range &#x2192; vote target &#x2192; balance &#x2192; debit; UTXO input: clear the bit (RAM walk, no read)"),
    ]
    return "".join('<tr><td><b>%s</b></td><td class="old">%s</td><td>%s</td></tr>' % r for r in rows)


# --------------------------------------------------------------------------- algorithmic changes nobody decided
_STY = open(STORY, encoding="utf-8").read()
_DW = open(DEFER, encoding="utf-8").read()
assert "Built without a decision (raise at code review): a zero-input complex transaction is Rejected at intake." in _DW
assert "**Fixture convention for later stories (DEC-190):**" in _DW
assert "A local read fault maps to Deferred" in _STY
assert "from its lowest UTXO `block_sequence` + 1" in _STY
assert "reword `check_no_self_vote`'s doc" in _STY
# The Completion Notes list two choices built without a decision; deferred-work now carries both (story-text fix after 01f79ec).
assert "a transaction whose own UTXO outputs exceed the enforceable per-block cap is Rejected at intake. Listed on the review page's \"nobody decided\" panel and in deferred-work." in _STY
_DW73 = _DW[_DW.index("## Deferred / flagged from: dev-story of 7-3"):]
assert "Built without a decision (raise at code review): a transaction whose own UTXO outputs exceed the enforceable per-block cap is Rejected at intake." in _DW73
# The Completion Notes' check order now names the code's (fee first, then DEC-190, then the anchor).
assert "intrinsic rejects first (the fee at the block's pre-state, DEC-190, the anchor bound)" in _STY and "intrinsic rejects first (anchor bound, fee, DEC-190)" not in _STY
# The story's Example 2 now counts the code's one read.
assert "Already-confirmed after 1 read (the walk starts at the head #1 001, which carries it), no signature check;" in _STY and "after 2 reads" not in _STY
_SV = src(BC, "src/staged_validation.rs")
_SV0 = "\n".join(show(BC, PRE_REVIEW, "src/staged_validation.rs"))
assert "chain-wide — *not* bootstrap-only): when\n/// `initializer == 0`, `vote == 0` never violates." in _SV0 and "never violates." not in _SV   # AC7's reword, done in 01f79ec
assert "/// FR6 no-self-vote, its structural (Tier 1) half:" in _SV and "/// pre-state, so the per-block step judges it (Story 7.3)" in _SV
_MOD = src(BC, "src/api/mod.rs")
assert "/// `registration_price` at the block's pre-state (Story 7.3)." in _MOD
assert "resolved at\n    /// the block's pre-state, or any fee under an inverted range (Story 7.3)." in _MOD
assert "above its anchor (and within the window),\n    /// already carries (Story 7.3)." in _MOD
assert ("first the rules no later chain state cures — the FR56 fee\n    /// policy (the block's pre-state, DEC-312), the DEC-190 self-vote\n"
        "    /// restriction (the transaction's pre-state watermark), then the DEC-174\n    /// anchor bound;") in _STEP
_STEP0 = "\n".join(show(BC, PRE_REVIEW, "src/api/step.rs"))
_TI0 = "\n".join(show(BC, PRE_REVIEW, "src/api/transaction_intake.rs"))
_DUP0 = "\n".join(show(BC, PRE_REVIEW, "src/api/duplicate.rs"))
assert "if self.fee_out_of_policy(tx, complete) {" in _STEP0 and "let source = self.projection_chain_info(served);" in _STEP0      # the running count
assert "Err(()) => return O::Deferred, // a local read fault, never a verdict" in _TI0                                          # the old short-circuit
assert "self.ancestry_carries(parent, floor.max(below), &mut |included| {" in _DUP0 and "window_floor" not in _DUP0                # unclamped

UNDECIDED = [
    ("A transaction in the mempool and on the chain is DuplicateInMempool",
     "AC9&#x2019;s order puts the mempool search (step 2) before the chain scan (step 3). Until 7.4&#x2019;s FR32 removes confirmed entries, a confirmed transaction resubmitted to the node that admitted it answers DuplicateInMempool; another node answers AlreadyConfirmed (Example 2).",
     "The order is the story&#x2019;s; the code review deferred the consequence to 7.4 (W1: FR32 reconciliation) without deciding the order itself.", "Scan first (a read before a RAM search); answer AlreadyConfirmed when both hold.",
     "Nodes disagree on the status of the same bytes until 7.4 (FR14&#x2019;s determinism is per state, so not a violation); a wallet reads &#x201C;pending&#x201D; for a confirmed transaction.",
     "<code>a_key_already_in_the_mempool_is_a_duplicate</code> (the mempool half only)", ["classify_transaction"]),
    ("A registration replay pays its proof-of-possession check first",
     "Step 1 is the whole per-transaction Tier 1, including <code>verify_possession_bytes</code> for a registration; the registered-key answer (step 3) comes after it. DEC-357 now runs Tier 1 for a future-anchored registration too.",
     "AC3 / AC9 put the PoP in step 1; D2 argued &#x201C;answered before any signature work&#x201D;. Nobody reconciled them.",
     "Answer a registered key (RAM) before Tier 1&#x2019;s PoP; keep it.", "A mesh re-flood of a confirmed registration costs one verification per copy (209&#xA0;ms Schnorr, &#x2248;12&#xA0;s BLS) for an outcome that stores nothing.",
     "none", ["classify_transaction", "tier1_transaction"]),
    ("Head missing &#x2192; Deferred; h + 1 at the u32 ceiling &#x2192; Rejected",
     "New code: <code>blocks.get(head)</code> missing answers Deferred (and admits it); <code>h + 1 == u32::MAX</code> or overflow answers Rejected (FR53: no block there).",
     "Nobody.", "Rejected / NotReady for a missing head; Deferred at the ceiling.", "Both unreachable on a consistent Ready node; the missing-head case would admit an unjudged entry.",
     "none (unreachable)", ["classify_transaction"]),
    ("DuplicatePublicKey at the dry-run &#x2192; AlreadyConfirmed",
     "<code>outcome_of</code> maps it like DEC-352, but step 3 already answered every registered key, so the row is defensive.",
     "Nobody (consistent with DEC-352).", "Rejected; unreachable!().", "None while step 3 precedes the dry-run.", "none (unreachable)", ["outcome_of"]),
    ("DEC-353&#x2019;s read: a failed read is local, and it runs under accepted signatures",
     "Before (DEC-132): a bit that is not 1 is UtxoUnavailable before any read &#x2014; exact evidence. After: one read of the referenced block (now in <code>apply_complex</code>&#x2019;s pass 1); "
     "a failed read there is <code>StorageRead</code> (local, the block is not deleted), and the read happens even when the block&#x2019;s signatures are accepted (no verification follows). "
     "The wrong-amount outcome is now DEC-361&#x2019;s (below).",
     "DEC-353 ratified the read; DEC-361 the amount and signature outcomes; the read fault&#x2019;s class and the read under accepted signatures &#x2014; nobody.",
     "Read only when a verification follows; keep UtxoUnavailable when the read fails.",
     "A storage fault on that read keeps an invalid block instead of deleting it (re-judged later); a block whose signatures this node accepted pays a read whose content it does not use beyond the amount.",
     "<code>an_unavailable_output_is_read_once_before_it_is_refused</code>", ["resolve_utxo", "apply_complex"]),
    ("The check order inside apply_transaction",
     "Fee policy, then DEC-190, at the top of every non-genesis transaction; then, per arm, the anchor bound; only then UnseededActor, the ranges and the signature. "
     "The doc and the story&#x2019;s Completion Notes now state this order.",
     "DEC-350 fixed &#x201C;signature before the curable checks&#x201D; and DEC-355 &#x201C;watermark before price&#x201D;; the order of the intrinsic rejects among themselves and before UnseededActor &#x2014; nobody.",
     "Anchor first; UnseededActor first.",
     "Consensus-neutral (every check must pass). At intake it decides the outcome of a doubly-bad transaction: an unknown initializer paying too little is Rejected (fee first), not Deferred; DEC-190 reads the watermark, a state value, yet sits with the rules &#x201C;no later chain state cures&#x201D;.",
     "<code>what_no_later_chain_cures_is_rejected</code>", ["apply_transaction"]),
    ("One scan per block from the lowest candidate floor, before the anchor check",
     "The block rule scans once down to max(the lowest of its balance-only candidates&#x2019; floors, the pass anchor <i>a</i>, <code>window_floor(s)</code>), comparing every candidate against every included transaction, "
     "before the step&#x2019;s DEC-174 check. The window clamp came in with the self-review, block #0&#x2019;s inclusion with the code review (P4).",
     "DEC-349 fixed the scan, its anchor bound and &#x201C;&#x2264; W &#x2212; 1 reads&#x201D;; one shared walk, the min-floor and the place before the anchor check &#x2014; nobody (the review deferred its CPU cost, W2).",
     "One walk per candidate; run the block&#x2019;s anchor checks first.",
     "Correct (a key carries its anchors, so a candidate never matches below its own floor; anything below <i>s</i> &#x2212; W + 1 fails DEC-174 or DEC-196 under the same held W). What remains is the reason: a candidate both anchored below the window and repeated inside it is refused as DuplicateTransaction, not AnchorBelowWindow &#x2014; same verdict, both exact evidence.",
     "<code>the_duplicate_scan_reads_only_transaction_blocks_above_the_floor</code>, <code>the_duplicate_scan_stops_at_the_window</code>", ["block_carries_duplicate", "window_floor"]),
    ("Intake&#x2019;s UTXO scan floor is the highest reference + 1",
     "AC9 said &#x201C;from its lowest UTXO block_sequence + 1&#x201D;; the code uses <code>inclusion_floor</code>, one above the highest anchor or UTXO reference, clamped to <code>window_floor(s)</code>.",
     "Nobody for the scan; DEC-357 now names the same floor (&#x201C;its highest reference + 1&#x201D;) as the sequence a future reference&#x2019;s Tier 1 is judged at.", "The story&#x2019;s lowest-reference floor.",
     "Tighter than the story and still complete: an equivalent spends the same inputs, so it lies above every one of them. With the clamp an unsigned submission costs at most W &#x2212; 1 blocks of scan.",
     "<code>the_inclusion_floor_is_above_every_reference</code>, <code>the_duplicate_scan_stops_at_the_window</code> (intake half)", ["already_confirmed", "inclusion_floor"]),
    ("The fixture conventions",
     "Node #1 casts the votes for node #0 (<code>votes_by</code>), funded by the mint or the registering block with <code>NODE_ONE_FUNDS</code> = 1&#xA0;000&#xA0;000; <code>registration_tx</code> votes 1 when node #0 registers id &#x2265; 2; complex fixtures pay <code>CX_FEE</code> = 1&#xA0;000; "
     "transfers <code>NODE_TRANSFER_SIZE</code>; registrations price 100 and <code>REGISTRATION_SIZE</code>; no test configuration declares ID 25 = 0.",
     "AC6 asked for one fee helper and the registry defaults; the node-#1 voter, its funding and the vote-1 registration rule are the implementation&#x2019;s (recorded in deferred-work for later stories).",
     "Per-test vote targets; a test configuration with DEC-190&#x2019;s alone phase only.",
     "Every two-creator fixture&#x2019;s balances and vote values moved; a later story copying an old fixture that has node #0 vote 0 fails with NodeZeroSelfVote.",
     "the whole suite (%d tests)" % TC[BC][1], []),
]

# Undecided on this page before the code review; the review decided them (DEC-357..361).
RESOLVED_CR = [
    ("A zero-input complex transaction is Rejected at intake", "Built in 7.3 without a decision; unchanged code.",
     "DEC-360 (1): ratified &#x2014; a carry-forward is the creator&#x2019;s own; rejected: classify by the step, Deferred.", "<code>what_no_later_chain_cures_is_rejected</code>"),
    ("A transaction over the per-block UTXO-output cap is Rejected at intake", "Built in 7.3 without a decision; unchanged code.",
     "DEC-360 (2): ratified &#x2014; no block can carry it, the parameter is literal and locked; rejected: Deferred.", "<code>what_no_later_chain_cures_is_rejected</code>"),
    ("A node id that can never exist was Deferred", "<b>Before:</b> NodeIdOutOfRange / VoteTargetUnknown (Deferred) for any id. <b>After:</b> an id &#x2265; <code>max_node_count</code> is <code>NodeCountExceeded</code> (Rejected); one output named twice is Tier 1&#x2019;s <code>DuplicateUtxoInput</code>.",
     "DEC-359; rejected: an intake-only pre-filter, keep Deferred.", "<code>what_no_chain_can_create_is_rejected</code>, <code>an_id_at_the_node_cap_can_never_exist</code>"),
    ("A bit-0 output with a mismatched amount was Rejected", "<b>Before:</b> UtxoAmountMismatch &#x2192; Rejected, a forged spend of a spent output InputSignatureInvalid &#x2192; Rejected, wherever the referenced block. "
     "<b>After:</b> Deferred while the referenced block is switchable (&#x2265; <i>h</i> &#x2212; H + 1), Rejected below; <code>UtxoSignatureInvalid</code> for the UTXO input.",
     "DEC-361 (c&#x2032;); rejected: (a) every mismatch Rejected, (b) also defer registered-key signatures.", "<code>utxo_content_is_final_below_the_switch_bound</code>, <code>a_spent_utxo_input_is_deferred_after_its_signature</code>"),
]

# Undecided on the first version of this page (0e563d2); the self-review commit settled them against a decision.
RESOLVED = [
    ("Fee policy and registration price at the <b>block&#x2019;s</b> pre-state",
     "<b>Before:</b> each check built <code>projection_chain_info(served)</code> from the live watermark, so a registration earlier in the block moved a later transaction&#x2019;s fee bounds and a later registration&#x2019;s price to count + 1. "
     "<b>After:</b> <code>derive_block</code> takes <code>chain_info_count = registered_count(projection.complete)</code> once before the loop (intake: <code>registered_count(true)</code>, <i>h</i> + 1&#x2019;s pre-state); each check builds <code>ProjectionChainInfo::at(count)</code>; Tier 2 passes <code>None</code>.",
     "DEC-312 and spec &#xA7;4.6 rule 4 (&#x201C;the block&#x2019;s pre-state&#x201D;), as <code>mined_amount</code>; the reasons&#x2019; docs now say so. DEC-190 keeps the running watermark (AC7: the transaction&#x2019;s own pre-state) &#x2014; two readings in one step, each decided.",
     "<code>every_registration_of_a_block_is_priced_at_its_pre_state</code>, <code>every_fee_of_a_block_is_judged_at_its_pre_state</code>; 2 mutants (the running count, fee and price) killed. Example 4."),
    ("Both scans bounded by the window",
     "<b>Before:</b> the floor was the candidates&#x2019; own (the block) or <code>inclusion_floor</code> (intake): an old anchor, or a UTXO reference Tier 1 does not bound, walked to the retained root (&#x2264; MAX_BLOCKS = 600 reads). "
     "<b>After:</b> <code>window_floor(s) = s &#x2212; W + 1</code> with the held W clamps both; no configuration &#x2192; 0 (no bound).",
     "AC8 / DEC-349&#x2019;s &#x201C;&#x2264; W &#x2212; 1 reads per applied block&#x201D;. Verdict-neutral, by <code>window_floor</code>&#x2019;s own argument: anything included below <i>s</i> &#x2212; W + 1 belongs to a transaction DEC-174 / DEC-196 refuse under the same held W.",
     "<code>the_duplicate_scan_stops_at_the_window</code>: 3 reads, not 5, in the step and at intake; 2 mutants (each floor unclamped) killed. Example 3."),
    ("A read fault in intake&#x2019;s chain scan",
     "<b>Before:</b> step 3&#x2019;s <code>Err(()) =&gt; return O::Deferred</code> answered before any signature, and <code>try_add(.., true)</code> admitted an unverified entry whose key was known. "
     "<b>After:</b> <code>scan_fault</code> is recorded, the dry-run runs, and only an <b>Accepted</b> outcome is capped to Deferred; a dry-run Rejected (a forgery) or Deferred stands.",
     "DEC-350: &#x201C;a local read fault is Deferred&#x201D; (D2) <i>and</i> &#x201C;a Deferred entry is unverified only when its key is missing&#x201D; &#x2014; the code now meets both. That a Rejected dry-run outranks the fault is the implementation&#x2019;s reading (the forgery is evidence whatever the chain holds).",
     "<code>a_scan_read_fault_defers_only_what_the_dry_run_accepts</code>; 2 mutants (the short-circuit, the cap omitted) killed. Example 6."),
]

STORY_SET = [
    ("The window duplicate check is an exact scan bounded by the anchor", "DEC-349 (D1 (a)): no new state; filters rejected (Bloom saturates; window filter 22&#x2013;55&#xA0;KB).",
     "<code>a_key_is_included_once_within_the_window</code>, <code>the_duplicate_scan_reads_only_transaction_blocks_above_the_floor</code>, <code>the_duplicate_scan_stops_at_the_window</code>, <code>the_fr3_pass_deletes_a_repeated_transaction</code>"),
    ("Intake is the shared step dry-run, signature before curable checks", "DEC-350 (D2 (a) + refinement).",
     "<code>a_valid_transaction_is_accepted_and_the_dry_run_leaves_no_trace</code>, <code>a_partly_applied_complex_transaction_is_restored</code>, <code>a_scan_read_fault_defers_only_what_the_dry_run_accepts</code>, the forged-to-unknown-target cases"),
    ("The mempool is a Blockchain field, capacities as const generics", "DEC-351 (D3 (a)); FR33 refusal &#x2192; Rejected.", "<code>an_arrival_the_eviction_draw_picks_is_rejected</code>; Miri <code>init_</code>"),
    ("A registered key is Already-confirmed whatever its id", "DEC-352 (D4 (b)).", "<code>a_transaction_on_the_chain_is_already_confirmed</code>"),
    ("A spent UTXO input: Deferred after its signature; scan only when every bit is 0", "DEC-353 (D5 (a)).",
     "<code>a_spent_utxo_input_is_deferred_after_its_signature</code>, <code>the_utxo_equivalence_scan_runs_only_when_every_input_is_spent</code>"),
    ("Two key forms: balance-only without outputs, UTXO-bearing by bytes", "DEC-354 (D6 (c)).", "<code>the_uniqueness_keys</code>, <code>a_key_already_in_the_mempool_is_a_duplicate</code>"),
    ("Fee / price failure at intake: Rejected; watermark before price; both at the block&#x2019;s pre-state", "DEC-355 (D7 (a)); DEC-312.",
     "<code>a_registration_for_a_later_slot_fails_its_watermark_first</code>, <code>what_no_later_chain_cures_is_rejected</code>, <code>every_registration_of_a_block_is_priced_at_its_pre_state</code>"),
    ("A registration carries an anchor", "DEC-356 (D8): +4&#xA0;B, expiry by anchor.", "<code>tier1_rejects_a_registration_anchored_at_its_block</code>, the mempool expiry test"),
]
CORRECTED = [
    ("D4 &#xB7; a registered key under another id", "Create-story (a): Already-confirmed only for the same <code>new_node_id</code>, otherwise Rejected.",
     "Corrected to (b), DEC-352: the proof of possession binds only the key (DEC-248), so the id tells a retry from a copy no better."),
    ("D6 &#xB7; the complex key", "First (a): inputs without signatures for every complex transaction.",
     "Revised to (c), DEC-354: for a UTXO-bearing transaction (a) turns a safe fee bump into a duplicate; bytes there, inputs-only for balance-only."),
    ("D7 / D8 &#xB7; registrations", "D7 (a) as written; no registration anchor.", "Ratified with the watermark-before-price order; the Project Lead added D8, the anchor (DEC-356)."),
]


def nd_html():
    def und(items):
        return "".join(
            '<article class="und"><h4><span class="vp dev">nobody decided</span> %s</h4><dl>'
            '<dt>Before &#x2192; after</dt><dd>%s</dd><dt>Who decided</dt><dd>%s</dd><dt>Alternatives</dt><dd>%s</dd>'
            '<dt>If the choice is wrong</dt><dd>%s</dd><dt>Test</dt><dd>%s</dd><dt>Code</dt><dd>%s</dd></dl></article>'
            % (t, ba, who, alt, cons, test, " &#xB7; ".join('<a href="#%s">%s</a>' % (cid(c), esc(c)) for c in cards) or "test fixtures")
            for t, ba, who, alt, cons, test, cards in items)
    res = "".join('<tr><td><b>%s</b></td><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in RESOLVED)
    rcr = "".join('<tr><td><b>%s</b></td><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in RESOLVED_CR)
    st = "".join('<tr><td><b>%s</b></td><td>%s</td><td>%s</td></tr>' % r for r in STORY_SET)
    cor = "".join('<tr><td><b>%s</b></td><td>%s</td><td>%s</td></tr>' % r for r in CORRECTED)
    return ('<h3 class="ndh">Undecided &#x2014; %d choices the implementation made on its own</h3><div class="unds">%s</div>'
            '<h3 class="ndh">Decided by the code review (DEC-359..361) &#x2014; undecided on this page before it</h3>'
            '<div class="scroll"><table class="ndt"><thead><tr><th>Choice</th><th>Before &#x2192; after (%s)</th><th>Decided by, and the rejected options</th><th>Pinned by</th></tr></thead><tbody>%s</tbody></table></div>'
            '<h3 class="ndh">Settled by the self-review (%s) &#x2014; undecided on this page&#x2019;s first version, now matching a decision</h3>'
            '<div class="scroll"><table class="ndt"><thead><tr><th>Choice</th><th>Before (%s) &#x2192; after (%s)</th><th>Now decided by</th><th>Pinned by</th></tr></thead><tbody>%s</tbody></table></div>'
            '<h3 class="ndh">Decided by the story (DEC-349..356) &#x2014; and how it is pinned</h3><div class="scroll"><table class="ndt"><thead><tr><th>Choice</th><th>Decided by</th>'
            '<th>Evidence</th></tr></thead><tbody>%s</tbody></table></div>'
            '<h3 class="ndh">Proposals the Project Lead corrected (create-story)</h3><div class="scroll"><table class="ndt"><thead><tr><th>About</th><th>Proposed</th>'
            '<th>Corrected to</th></tr></thead><tbody>%s</tbody></table></div>'
            % (len(UNDECIDED), und(UNDECIDED), HEAD[BC], rcr, SELF_REVIEW, PRE_REVIEW, SELF_REVIEW, res, st, cor))


# Found while building this page's first version on the pre-review head; re-read from the branch heads.
FIXED = '<span class="vp as">fixed in %s</span>' % SELF_REVIEW
OPEN = '<span class="vp def">open</span>'
FIXED_TXT = '<span class="vp as">fixed (story text)</span>'
DEFECTS = [
    (FIXED, "A read fault before the signature admitted an unverified Deferred entry", "<code>classify_transaction</code> step 3 returned Deferred before the dry-run, contradicting DEC-350&#x2019;s &#x201C;unverified only when its key is missing&#x201D;.",
     "<code>scan_fault</code> recorded, the dry-run runs, Accepted capped to Deferred &#x2014; <code>a_scan_read_fault_defers_only_what_the_dry_run_accepts</code>."),
    (FIXED, "Fee and price read the running watermark", "A registration earlier in the block moved a later transaction&#x2019;s bounds and price to count + 1; DEC-312 and the reason&#x2019;s doc say the block&#x2019;s pre-state.",
     "<code>BlockDerivation::chain_info_count</code> taken once; <code>ProjectionChainInfo::at(count)</code> per check &#x2014; the two pre-state tests."),
    (FIXED, "The block scan&#x2019;s read bound was not enforced", "<code>block_carries_duplicate</code> ran before the anchor check without clamping its floor: a block that reached the tree without a locked-W Tier 1 could cost up to MAX_BLOCKS reads (AC8 / AC14: &#x2264; W &#x2212; 1).",
     "Clamped to <code>window_floor(s)</code> = <i>s</i> &#x2212; W + 1 &#x2014; <code>the_duplicate_scan_stops_at_the_window</code> (the step half)."),
    (FIXED, "Intake&#x2019;s UTXO scan was unbounded by the window", "<code>already_confirmed</code> scanned to <code>inclusion_floor</code> before the dry-run rejected an out-of-window reference: an unsigned submission could cost the retained depth in reads.",
     "<code>inclusion_floor(tx).max(window_floor(s))</code>; <code>already_confirmed</code> takes <i>s</i> &#x2014; the same test&#x2019;s intake half."),
    (FIXED, "AC7&#x2019;s doc reword of <code>check_no_self_vote</code> was missing", "The doc said node #0&#x2019;s <code>vote == 0</code> &#x201C;never violates&#x201D;, chain-wide, against DEC-190 in the step.",
     "Reworded: the structural (Tier 1) half; the pre-state half is the step&#x2019;s (asserted above)."),
    (FIXED, "Doc drift", "<code>apply_transaction</code>&#x2019;s doc listed the anchor before the fee; <code>FeeOutOfPolicy</code> / <code>DuplicateTransaction</code> did not name the pre-state / the window.",
     "Docs follow the code: fee &#x2192; DEC-190 &#x2192; anchor &#x2192; missing-key &#x2192; signature &#x2192; curable."),
    (FIXED_TXT, "Story text vs. code (Task 9)", "The story&#x2019;s Example 2 said &#x201C;Already-confirmed after 2 reads&#x201D;; the walk starts at the head and stops at the first match, so a transaction in the head block costs 1 read.",
     "Now &#x201C;after 1 read (the walk starts at the head #1&#xA0;001, which carries it)&#x201D;. Its Example 4 (&#x201C;price 100 against a program price 104&#x201D;) is rendered here with a stated program."),
    (FIXED_TXT, "Completion Notes vs. code: the check order", "&#x201C;intrinsic rejects first (anchor bound, fee, DEC-190)&#x201D;; the code and its doc run fee, DEC-190, then the anchor.",
     "Now &#x201C;the fee at the block&#x2019;s pre-state, DEC-190, the anchor bound&#x201D; (the order itself stays in the panel)."),
    (FIXED_TXT, "Completion Notes vs. deferred-work: the UTXO-output cap", "The notes said the intake reject of a transaction over the per-block UTXO-output cap is listed &#x201C;in deferred-work&#x201D;; only the zero-input item was there.",
     "deferred-work now carries it as built without a decision, for the code review (panel)."),
]


def defects_html():
    return "".join('<tr><td>%s</td><td><b>%s</b><br>%s</td><td>%s</td></tr>' % d for d in DEFECTS)


# --------------------------------------------------------------------------- the code review (story "Review Findings"; fix commit 4d079f6)
_RF = _STY[_STY.index("### Review Findings"):_STY.index("## Dev Notes")]
for _frag in ("4 decision-needed (all resolved → PR1–PR5), 8 patch, 3 defer, 15 dismissed.",
              "RD1 — **Resolved (a) + addendum (Project Lead, 2026-11-28):**", "RD2 — **Resolved (a):**", "RD3 — **Resolved (a):**",
              "RD4 — **Resolved:** 4.1 (a) and 4.2 (a) kept (KB rows); 4.3 (c′)",
              "P1 — A complex transaction's later input signature is not verified", "P2 — `already_confirmed` treats an `ancestor_at` read error",
              "P3 — `inclusion_floor`'s registration arm is dead", "P4 — The scan never reads block #0", "P5 — AC5's doc updates missing",
              "P6 — Mempool: `EntryIter`'s doc", "P7 — Completion Notes: AC1's", "P8 — AC12 test gaps",
              "W1 — Included transactions stay in the mempool", "W2 — The duplicate scan's CPU cost", "W3 — `init_is_equivalent_to_new` compares only"):
    assert _frag in _RF, _frag
assert len(re.findall(r"^- \[x\] \[Review\]\[Patch\] P\d", _RF, flags=re.M)) == 8 and len(re.findall(r"^- \[x\] \[Review\]\[Defer\]", _RF, flags=re.M)) == 3
_DR = "\n".join(show(KB, BR, "moonblokz-decision-register.md"))
for _d in ("DEC-357", "DEC-358", "DEC-359", "DEC-360", "DEC-361"):
    assert re.search(r"^\| %s \| 2026-11-28 \| 7\.3 code review RD" % _d, _DR, flags=re.M), _d
assert "Mutation: 14 mutants over the fixes plus the test agent's 9, all killed." in _STY

CR_DEC = [
    ("RD1", "DEC-357", "Future references", "A future anchor was Deferred at step 1, before the rest of Tier 1, the key search and any signature: forged, self-voting, garbage-PoP or overspending future-anchored transactions were admitted unverified; an anchor near u32::MAX never expired.",
     "<b>(a) + addendum</b>: the whole pipeline &#x2014; Tier 1 at the inclusion floor max(<i>h</i> + 1, highest reference + 1), the key search, the scan, the dry-run (a UTXO reference &#x2265; <i>h</i> + 1 is a missing key) &#x2014; capped at Deferred; a highest reference above <i>h</i> + W Rejected (FR14&#x2019;s second named exception).",
     "(b) keep the early Deferred, move only the key search before it; (c) no future anchors, or Rejected above <i>h</i> + 1.", "<code>a_future_reference_is_judged_in_full</code>"),
    ("RD2", "DEC-358", "The registration&#x2019;s mempool key", "A Deferred copy of an in-flight registration under an unseeded or unknown sponsor (unverifiable: the PoP binds only the key) shut the genuine registration out as DuplicateInMempool.",
     "<b>(a)</b>: the mempool key is <code>(new_public_key, initializer)</code>; Already-confirmed stays by key (DEC-352); block creation deduplicates by key (FR45, Story 8.3).",
     "(b) a Deferred key-matching entry with an unseeded sponsor does not count; (c) accept the risk.", "<code>a_registration_copy_under_another_sponsor_does_not_block_it</code>"),
    ("RD3", "DEC-359", "Never-curable inputs", "An id &#x2265; <code>max_node_count</code> as receiver, vote target or initializer was NodeIdOutOfRange / VoteTargetUnknown (Deferred); a complex transaction spending one UTXO output twice hit Spent (Deferred).",
     "<b>(a)</b>: <code>NodeCountExceeded</code> on the failure path of the two range checks (Rejected); a new Tier 1 rule, <code>DuplicateUtxoInput</code> (evidence).",
     "(b) an intake-only pre-filter (two definitions); (c) keep Deferred.", "<code>what_no_chain_can_create_is_rejected</code>, <code>an_id_at_the_node_cap_can_never_exist</code>"),
    ("RD4.1 / 4.2", "DEC-360", "Rules built without a decision", "A zero-input complex transaction Rejected; a transaction over the per-block UTXO-output cap Rejected &#x2014; both on this page&#x2019;s &#x201C;nobody decided&#x201D; panel.",
     "<b>(a)</b> both kept and ratified (no code change).", "Classify the carry-forward by the step; Deferred for either.", "<code>what_no_later_chain_cures_is_rejected</code>"),
    ("RD4.3", "DEC-361", "Content of a switchable block", "A bit-0 output with a mismatched amount (or a forged spend of it) was Rejected, against DEC-353&#x2019;s Deferred: a switch can replace the referenced block.",
     "<b>(c&#x2032;)</b>: an amount or address-signature mismatch at a reference &#x2265; <i>h</i> &#x2212; H + 1 is Deferred, below it Rejected; a new reason <code>UtxoSignatureInvalid</code>; a registered key&#x2019;s signature stays Rejected.",
     "(a) every content mismatch Rejected; (b) also defer registered-key signatures in the zone.", "<code>utxo_content_is_final_below_the_switch_bound</code>"),
]
CR_PATCH = [
    ("P1", "A later input&#x2019;s forged signature was hidden behind an earlier input&#x2019;s curable failure.", "<code>apply_complex</code> in two passes: every known-key signature and every UTXO resolution first, then the curable checks and the effects; no second read.",
     "<code>a_later_forged_input_is_not_hidden_by_an_earlier_curable_one</code>"),
    ("P2", "<code>already_confirmed</code> read an <code>ancestor_at</code> error as &#x201C;not spent&#x201D;, bypassing the scan-fault cap.", "A broken walk is <code>Err</code> (a fault).", "<code>a_broken_walk_in_the_utxo_precheck_is_a_fault</code>"),
    ("P3", "<code>inclusion_floor</code>&#x2019;s registration arm was dead.", "Live since RD1: a future-anchored registration&#x2019;s Tier 1 is judged at its floor.", "<code>a_future_reference_is_judged_in_full</code>"),
    ("P4", "The scan never read block #0, whose node-#0 self-transfer sits at anchor 0.", "<code>inclusion_floor</code> 0 for a highest reference 0; <code>window_floor</code> 0 while <i>s</i> &#x2212; W &#x2264; 0.", "<code>the_genesis_self_transfer_is_in_the_scan</code>; Example 3&#x2019;s fixture now reads 2"),
    ("P5", "AC5&#x2019;s doc updates missing.", "<code>resolve_utxo</code> item 2 and <code>forward.rs</code>&#x2019;s Tier 2 doc: <code>&#x2265; s &#x2212; W + 1</code>.", "docs"),
    ("P6", "The mempool&#x2019;s <code>EntryIter</code> doc and a test comment.", "Docs (mempool <code>1713482</code>).", "docs"),
    ("P7", "AC1&#x2019;s restart check and AC14&#x2019;s <code>IndexEntry</code> / stack-peak reasoning unrecorded.", "Completion Notes.", "story file"),
    ("P8", "AC12 test gaps.", "17 tests: Tier 2 fee / price on a real side block, the scan at a pass&#x2019;s <i>a</i>, the new rules on a switch replay and on the FR3 pass, NFR5 pass = head extension, Tier 1 lock gating, the dry-run identity after every outcome, the intake rows.",
     "the tests table"),
]
CR_DEFER = [
    ("W1", "Included transactions stay in the mempool (no FR32 reconciliation): a resubmitted confirmed transaction answers DuplicateInMempool and holds capacity.", "Story 7.4 (FR32)."),
    ("W2", "The duplicate scan&#x2019;s CPU cost: O(n&#xB7;m&#xB7;W) <code>same_key</code> compares per block; reads are bounded, compares are not timed.", "The Epic 12 radio story&#x2019;s hardware timing."),
    ("W3", "<code>init_is_equivalent_to_new</code> compares only the mempool&#x2019;s entry count and byte usage.", "None: no accessor without production cost."),
]


def cr_html():
    dec = "".join('<tr><td><b>%s</b><br><span class="vp int">%s</span></td><td><b>%s.</b> %s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in CR_DEC)
    pat = "".join('<tr><td><span class="vp as">%s</span></td><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in CR_PATCH)
    dfr = "".join('<tr><td><span class="vp def">%s</span></td><td>%s</td><td>%s</td></tr>' % r for r in CR_DEFER)
    return ('<p class="step">Decisions (RD1&#x2013;RD4, %d rows &#x2192; DEC-357..361, ratified by the Project Lead)</p>'
            '<div class="scroll"><table class="crd"><thead><tr><th>Finding</th><th>What it found</th><th>Chosen</th><th>Rejected options</th><th>Pinned by</th></tr></thead><tbody>%s</tbody></table></div>'
            '<p class="step">Patches (%d)</p><div class="scroll"><table class="rf"><thead><tr><th>Patch</th><th>Finding</th><th>Fix</th><th>Pinned by</th></tr></thead><tbody>%s</tbody></table></div>'
            '<p class="step">Deferred (%d)</p><div class="scroll"><table class="rf"><thead><tr><th>Item</th><th>Finding</th><th>Owner</th></tr></thead><tbody>%s</tbody></table></div>'
            % (len(CR_DEC), dec, len(CR_PATCH), pat, len(CR_DEFER), dfr))


# --------------------------------------------------------------------------- API, ACs, tests
API_ROWS = [
    ("<code>Blockchain::receive_transaction(&amp;mut self, tx, now) -&gt; CallResult&lt;ReceiveTransactionOutcome&gt;</code>", "changed body, public",
     "Ready: classify and admit; every return carries <code>next_parent_recovery_call()</code>; <code>now</code> unused.", "Story 7.3 (was a <code>todo!()</code>)"),
    ("<code>ReceiveTransactionOutcome::{AcceptedToMempool, AlreadyConfirmed, DuplicateInMempool, Deferred, Rejected}</code>", "new variants, public", "FR14&#x2019;s five outcomes.", "Story 7.3"),
    ("<code>Blockchain&lt;.., MEMPOOL_COMPACT_BYTES, MEMPOOL_MAX_ENTRIES&gt;</code>", "two new const generics, public type", "The mempool&#x2019;s capacities (node: 20&#xA0;160 / 128; tests: MAX_BLOCK_SIZE / 16).", "Story 7.3 (DEC-351)"),
    ("<code>ValidationReason::{AnchorBelowWindow, FeeOutOfPolicy, RegistrationPriceMismatch, NodeZeroSelfVote, DuplicateTransaction, UtxoSignatureInvalid}</code>", "new, <code>pub(crate)</code>", "Exact evidence; <code>UtxoSignatureInvalid</code> separates the UTXO input&#x2019;s address signature (DEC-361).", "Story 7.3"),
    ("<code>Tier1Failure::{AnchorBelowWindow, DuplicateUtxoInput}</code>; <code>tier1_gate(.., w: Option&lt;u32&gt;, ..)</code>; <code>tier1_transaction</code>", "new / changed, <code>pub(crate)</code>", "DEC-174 in Tier 1; the shared per-transaction Tier 1.", "Story 7.3"),
    ("<code>apply_transaction(tx, idx, parent, seq, ..)</code> <code>pub(super)</code>; <code>invert_transaction</code>", "changed / new", "The parent slot instead of a block-slot lookup; the per-transaction inverse alone.", "Story 7.3"),
    ("<code>UtxoSpendError::Spent(address)</code>", "new, <code>pub(crate)</code>", "DEC-353&#x2019;s path to the input verification.", "Story 7.3"),
    ("<code>Mempool::entries_iter</code>; <code>EligibleIter</code> &#x2192; <code>EntryIter</code>", "new / renamed, public (mempool)", "Every entry, Deferred included.", "Story 7.3"),
    ("<code>RegistrationView::anchor_sequence</code>; <code>Registration::new(vote, anchor_sequence, ..)</code>", "new / signature changed, public (chain-types)", "DEC-356; <code>REGISTRATION_SIZE</code> 193 / 225 / 273.", "Story 7.3"),
    ("<code>tx_fee_per_byte_min</code> default", "changed (configuration)", "0 &#x2192; 1 (DEC-181).", "Story 7.3"),
]

AC_ROWS = [
    ("AC1", "Gate and NextCall", "NotReady unchanged; every return carries the recovery deadline.", "<code>receive_transaction</code>",
     "<code>intake_is_ready_only_and_keeps_the_recovery_deadline</code>; <code>collecting_gates_transaction_intake</code> unchanged (Idle is the deadline there)"),
    ("AC2", "Outcomes", "Five plain variants, documented.", "<code>ReceiveTransactionOutcome</code>", "every intake test"),
    ("AC3", "One per-transaction Tier 1; DEC-223", "<code>tier1_transaction</code> shared; size bound at intake.", "<code>tier1_transaction</code>, <code>exceeds_block_room</code>",
     "<code>a_transaction_must_fit_a_block</code> (pure function only &#x2014; deferred-work: no builder makes a transaction past the room on 2&#xA0;016&#xA0;B)"),
    ("AC4", "DEC-174 anchor lower bound", "Tier 1 with the locked W; the step with the held W; block #0 exempt.", "<code>check_anchor</code>, <code>anchor_below_window</code>",
     "<code>tier1_anchor_lower_bound_is_the_parents_window_tail</code>, <code>the_step_bounds_an_anchor_by_the_parents_window_tail</code> (helper level), <code>the_acceptance_window_starts_at_the_tail</code>; "
     "end to end in the step on a W = 6 chain at #9 (anchor 0 &#x2192; <code>AnchorBelowWindow</code>) by <code>the_duplicate_scan_stops_at_the_window</code>; Tier 1&#x2019;s lock gating by <code>tier_one_bounds_an_anchor_by_the_window_only_once_locked</code>"),
    ("AC5", "DEC-196 <code>&lt; W</code>", "<code>&gt;= W</code> refused.", "<code>locate_utxo_source</code>", "<code>utxo_distance_bound_is_below_w</code>, <code>utxo_reference_below_a_window_anchor_is_trusted_below_w</code>"),
    ("AC6", "Fee policy and price", "Predicate, binding, Tier 2, ID 25 = 1, fixtures re-fee&#x2019;d.", "<code>fee_violates</code>, <code>fee_out_of_policy</code>, <code>registration_price_mismatch</code>, <code>tier2_check</code>",
     "__N_R_AC6__ rules.rs tests, two of them on the block&#x2019;s pre-state, one on a real side block in Tier 2 (a literal fee / price judged, a chain-info-bound one skipped); __N_I_AC6__ intake tests (price off by one, an inverted range)"),
    ("AC7", "DEC-190", "Node #0 vote 0 only while alone, where the watermark is authoritative; Tier 1 doc reworded.", "<code>node_zero_self_votes</code>, <code>check_no_self_vote</code>&#x2019;s doc",
     "<code>node_zero_votes_for_itself_only_while_alone</code>, <code>node_zero_voting_for_itself_is_accepted_only_while_alone</code> (intake); the doc reworded in the self-review (asserted by this page)"),
    ("AC8", "FR6 window duplicates", "Keys, in-block pairs, the anchor-bounded scan, read count, local faults.", "<code>same_key</code>, <code>block_carries_duplicate</code>, <code>ancestry_carries</code>",
     "__N_R_AC8__ rules.rs tests: the window bound&#x2019;s reads (step and intake), block #0&#x2019;s self-transfer in the scan, the stop at a window-anchored pass&#x2019;s <i>a</i> (a direct call: the FR3 pass never walks below <i>a</i>)"),
    ("AC9", "Ready classification", "The five steps, the table, D4 / D5 / D7.", "<code>classify_transaction</code>, <code>already_confirmed</code>, <code>outcome_of</code>", "__NINTAKE__ intake tests (a scan and a dry-run read fault, future references, the switchable zone, the sponsor key, ids no chain can create); <code>an_id_at_the_node_cap_can_never_exist</code> in the step"),
    ("AC10", "The mempool link", "Field, in-place init with the sub-seed, <code>entries_iter</code>, the footprint row gone.", "<code>Blockchain.mempool</code>, <code>Blockchain::init</code>, mempool, <code>footprint.py</code>",
     "<code>init_sets_expected_defaults</code>, <code>init_is_equivalent_to_new</code>, Miri <code>init_</code>, <code>entries_iter_yields_deferred_entries_too</code>"),
    ("AC11", "Determinism", "Same bytes and state &#x2192; same outcome; no clock.", "<code>receive_transaction</code>", "<code>intake_is_deterministic_and_reads_no_clock</code>, <code>an_arrival_the_eviction_draw_picks_is_rejected</code>"),
    ("AC12", "Tests", "Per outcome, per row, the dry-run, the block rules, the paths, mutation.", "&#x2014;",
     "below; the code review&#x2019;s P8 built the gaps: the new rules on a switch replay and on the FR3 pass, NFR5 pass = head extension, the dry-run identity after every outcome"),
    ("AC13", "Knowledge base", "DEC-349..356 and the built figures; DEC-357..361 from the code review.", "moonblokz-info <code>story-7-3-intake</code>", "the KB commits below"),
    ("AC14", "Measurements", "Base and branch per scheme, same path.", "<code>story-7-3-review.footprint.json</code>", "the footprint panel; intake&#x2019;s own stack is not in the node peak (not linked by the node yet)"),
    ("AC15", "Gates", "Tests, clippy, Miri, dep graph, fmt, builds, footprint.", "every touched repository", "the counts in the header"),
    ("AC16", "The registration anchor", "Layout, Tier 1 bounds, intake, mempool expiry, fixtures.", "chain-types, <code>tier1_transaction</code>, <code>transaction_expiry_sequence</code>",
     "<code>tier1_rejects_a_registration_anchored_at_its_block</code>, the chain-types layout tests, the mempool expiry test"),
]
AC_SHORT = {"AC1": "the gate", "AC3": "one Tier 1, DEC-223", "AC4": "anchor lower bound", "AC5": "UTXO distance < W", "AC6": "fee and price",
            "AC7": "node-#0 self-vote", "AC8": "window duplicates", "AC9": "the classification", "AC10": "the mempool link", "AC11": "determinism",
            "AC12": "tests: the dry-run, every driver", "AC16": "registration anchor"}

TEST_AC = {
    "intake_is_ready_only_and_keeps_the_recovery_deadline": "AC1", "a_valid_transaction_is_accepted_and_the_dry_run_leaves_no_trace": "AC12",
    "a_transaction_on_the_chain_is_already_confirmed": "AC9", "a_spent_utxo_input_is_deferred_after_its_signature": "AC9",
    "the_utxo_equivalence_scan_runs_only_when_every_input_is_spent": "AC9", "a_key_already_in_the_mempool_is_a_duplicate": "AC9",
    "what_a_later_chain_can_cure_is_deferred": "AC9", "what_no_later_chain_cures_is_rejected": "AC9", "a_partly_applied_complex_transaction_is_restored": "AC12",
    "the_acceptance_window_starts_at_the_tail": "AC4", "a_transaction_must_fit_a_block": "AC3", "an_arrival_the_eviction_draw_picks_is_rejected": "AC10",
    "intake_is_deterministic_and_reads_no_clock": "AC11", "a_scan_read_fault_defers_only_what_the_dry_run_accepts": "AC9",
    "every_registration_of_a_block_is_priced_at_its_pre_state": "AC6", "every_fee_of_a_block_is_judged_at_its_pre_state": "AC6",
    "the_duplicate_scan_stops_at_the_window": "AC8",
    # the code review (4d079f6): 9 review tests and P8's AC12 gaps
    "a_broken_walk_in_the_utxo_precheck_is_a_fault": "AC9", "a_confirmed_key_matches_its_initializers_resignings_only": "AC9",
    "a_dry_run_read_fault_defers": "AC9", "a_fee_bumped_balance_only_complex_is_a_mempool_duplicate": "AC9",
    "a_future_reference_is_judged_in_full": "AC9", "a_later_forged_input_is_not_hidden_by_an_earlier_curable_one": "AC9",
    "a_later_slot_registration_is_accepted_once_its_slot_arrives": "AC9", "a_registration_copy_under_another_sponsor_does_not_block_it": "AC9",
    "a_registration_price_off_by_one_either_way_is_rejected": "AC6", "a_registrations_acceptance_window_starts_at_the_tail": "AC16",
    "an_inverted_fee_range_rejects_every_transaction_at_intake": "AC6", "an_overflow_is_rejected": "AC9",
    "every_outcome_leaves_the_projection_as_it_was": "AC12", "node_zero_voting_for_itself_is_accepted_only_while_alone": "AC7",
    "utxo_content_is_final_below_the_switch_bound": "AC9", "what_no_chain_can_create_is_rejected": "AC9",
    "a_window_anchored_pass_scans_down_to_its_segment_start": "AC8", "an_id_at_the_node_cap_can_never_exist": "AC9",
    "the_duplicate_scan_stops_at_the_segment_start": "AC8", "the_fr3_pass_deletes_a_block_breaking_a_new_rule": "AC12",
    "the_fr3_pass_equals_the_head_extension_under_the_new_rules": "AC12", "the_genesis_self_transfer_is_in_the_scan": "AC8",
    "the_new_rules_refuse_on_a_switch_replay": "AC12", "tier_one_bounds_an_anchor_by_the_window_only_once_locked": "AC4",
    "tier_two_judges_a_literal_fee_or_price_and_skips_a_chain_info_bound_one": "AC6",
    "the_fee_predicate_is_exact_at_both_bounds": "AC6", "a_transfer_pays_between_one_and_a_thousand_per_byte": "AC6", "a_zero_input_carry_forward_is_fee_exempt": "AC6",
    "an_inverted_range_admits_no_fee_and_a_declined_read_skips_it": "AC6", "a_registration_carries_exactly_the_registration_price": "AC6",
    "a_registration_for_a_later_slot_fails_its_watermark_first": "AC6", "the_step_bounds_an_anchor_by_the_parents_window_tail": "AC4",
    "node_zero_votes_for_itself_only_while_alone": "AC7", "the_uniqueness_keys": "AC8", "the_inclusion_floor_is_above_every_reference": "AC8",
    "a_key_is_included_once_within_the_window": "AC8", "the_duplicate_scan_reads_only_transaction_blocks_above_the_floor": "AC8",
    "the_fr3_pass_deletes_a_repeated_transaction": "AC8",
    "utxo_reference_below_a_window_anchor_is_trusted_below_w": "AC5", "utxo_distance_bound_is_below_w": "AC5", "an_unavailable_output_is_read_once_before_it_is_refused": "AC9",
    "tier1_anchor_lower_bound_is_the_parents_window_tail": "AC4", "tier1_rejects_a_registration_anchored_at_its_block": "AC16",
    "entries_iter_yields_deferred_entries_too": "AC10",
}
RENAMED = {"utxo_reference_below_a_window_anchor_is_trusted_below_w": "utxo_reference_below_a_window_anchor_is_trusted_within_w",
           "utxo_distance_bound_is_below_w": "utxo_distance_bound_is_exactly_w",
           "an_unavailable_output_is_read_once_before_it_is_refused": "utxo_unavailable_output_is_rejected_without_a_read"}


def doc_of(lines, name):
    i = next(k for k, l in enumerate(lines) if re.match(r"\s*fn %s\(" % name, l))
    j = i - 1
    while lines[j].strip().startswith("#["):
        j -= 1
    out = []
    while j >= 0 and lines[j].strip().startswith("///"):
        out.insert(0, lines[j].strip()[3:].strip())
        j -= 1
    return " ".join(out)


def _md(s):
    s = esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", s)


TEST_FILES = [(BC, "src/api/tests/intake.rs"), (BC, "src/api/tests/rules.rs"), (BC, "src/api/tests/utxo.rs"), (BC, "src/staged_validation.rs"), (MP, "src/lib.rs")]


def ac_tests_in(path, ac):
    return sum(TEST_AC.get(n) == ac for n in tests_of(show(BC, HEAD[BC], path)))


AC_COUNTS = {"__N_R_AC6__": ac_tests_in("src/api/tests/rules.rs", "AC6"), "__N_I_AC6__": ac_tests_in("src/api/tests/intake.rs", "AC6"),
             "__N_R_AC8__": ac_tests_in("src/api/tests/rules.rs", "AC8"), "__NINTAKE__": ac_tests_in("src/api/tests/intake.rs", "AC9")}
assert AC_COUNTS == {"__N_R_AC6__": 9, "__N_I_AC6__": 2, "__N_R_AC8__": 9, "__NINTAKE__": 18}, AC_COUNTS


def test_rows():
    out = []
    for repo, path in TEST_FILES:
        old = tests_of(show(repo, BASE[repo], path))
        new_lines = show(repo, HEAD[repo], path)
        for name in tests_of(new_lines):
            if name in old:
                continue
            ac = TEST_AC[name]
            ren = (' <small>(was <code>%s</code>)</small>' % RENAMED[name]) if name in RENAMED else ""
            out.append('<tr><td class="mono">%s%s</td><td class="mono">%s %s</td><td>%s</td><td>%s</td></tr>'
                       % (name, ren, SHORTN[repo], path.replace("src/", ""), _md(doc_of(new_lines, name)), "%s (%s)" % (AC_SHORT[ac], ac)))
    assert len(out) == len(TEST_AC), (len(out), len(TEST_AC))
    return "".join(out)


# --------------------------------------------------------------------------- files
def ns(repo, path):
    a, d = next((x, y) for x, y, p in NS[repo] if p == path)
    return "+%d &#x2212;%d" % (a, d)


_gen_add = sum(a for a, _, p in NS[BC] if p in GENERIC_FILES)
_gen_del = sum(d for _, d, p in NS[BC] if p in GENERIC_FILES)
FILES = [
    ("f-intake", BC, "src/api/transaction_intake.rs", "blockchain src/api/transaction_intake.rs", "New: FR14 intake &#x2014; the classification, the table, the admission."),
    ("f-dup", BC, "src/api/duplicate.rs", "blockchain src/api/duplicate.rs", "New: the uniqueness keys and the window scan."),
    ("f-step", BC, "src/api/step.rs", "blockchain src/api/step.rs", "The per-block step: the new rules, the reorder, the Spent path, the per-transaction inverse."),
    ("f-tier1", BC, "src/staged_validation.rs", "blockchain src/staged_validation.rs", "Tier 1: the shared per-transaction body and the anchor bounds."),
    ("f-fwd", BC, "src/api/forward.rs", "blockchain src/api/forward.rs", "Tier 2: fee and price on side blocks."),
    ("f-calls", BC, "src/api/calls.rs", "blockchain src/api/calls.rs", "The public entry point."),
    ("f-out", BC, "src/api/outcomes.rs", "blockchain src/api/outcomes.rs", "The outcome enum."),
    ("f-mod", BC, "src/api/mod.rs", "blockchain src/api/mod.rs", "State, reasons, modules."),
    ("f-gen", BC, "src/api/genesis.rs", "blockchain src/api/genesis.rs", "The mempool built in place; block #0&#x2019;s anchor."),
    ("f-cc", BC, "src/api/chain_config.rs", "blockchain src/api/chain_config.rs", "The enforceable W; the registered-node count and a source built from it."),
    ("f-adm", BC, "src/api/admission.rs", "blockchain src/api/admission.rs", "Tier 1 gets W."),
    ("f-prng", BC, "src/prng.rs", "blockchain src/prng.rs", "The sub-seed is used."),
    ("f-generics", BC, "generics", "blockchain: nine files of generic headers", "Mechanical."),
    ("f-mp", MP, "src/lib.rs", "mempool src/lib.rs", "The all-entries iterator; registration expiry."),
    ("f-ct", CT, "src/transaction.rs", "chain-types src/transaction.rs", "The registration&#x2019;s anchor (wire change)."),
    ("f-ctdoc", CT, "docs/block-data-structure.md", "chain-types docs/block-data-structure.md", "The wire-format description."),
    ("f-cf", CF, "src/lib.rs", "configuration src/lib.rs", "ID 25&#x2019;s default."),
    ("f-nr", NR, "src/lib.rs", "node-runtime src/lib.rs", "The capacities on <code>run</code>."),
    ("f-nd", ND, "src/main.rs", "node-rp2040 src/main.rs", "The node&#x2019;s capacities."),
    ("f-fp", ND, "tools/footprint/footprint.py", "node-rp2040 tools/footprint/footprint.py", "The reservation row removed."),
    ("f-probe", ND, "tools/footprint/probe/src/main.rs", "node-rp2040 tools/footprint/probe", "The probe&#x2019;s capacities."),
    ("f-fix", BC, "fixtures", "blockchain tests: the fixture conventions", "One unit for the fixture churn (the rest is listed, not diffed)."),
]


def is_test_path(p):
    return "/tests/" in p or p.endswith("tests.rs")


_covered = {(r, p) for _, r, p, _, _ in FILES} | {(BC, p) for p in GENERIC_FILES}
for _r in REPOS:
    for _, _, _p in SRC[_r]:
        assert (_r, _p) in _covered or is_test_path(_p) or (_r, _p) == (BC, "src/approval.rs"), _p     # approval.rs: a test seam counter


def badge(repo, path):
    if path == "generics":
        return "+%d &#x2212;%d" % (_gen_add, _gen_del)
    if path == "fixtures":
        a = sum(x for x, _, p in NS[BC] if is_test_path(p))
        d = sum(y for _, y, p in NS[BC] if is_test_path(p))
        return "+%d &#x2212;%d (all test files)" % (a, d)
    return ns(repo, path)


def files_html():
    return "".join('<section class="filesec" id="%s"><div class="fh"><h3>%s</h3><span class="badge">%s</span><p>%s</p></div>%s</section>'
                   % (fid, title, badge(repo, path), role, file_cards(repo, path)) for fid, repo, path, title, role in FILES)


TESTFILE_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>'
                        % (SHORTN[r], p, a, d) for r in REPOS for a, d, p in SRC[r] if is_test_path(p) or p == "src/approval.rs")
KB_ROWS = "".join('<tr><td>info</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (p, a, d) for a, d, p in NS_KB)
COMMIT_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td>%s</td></tr>' % (r, h, esc(s)) for r, (h, s) in COMMITS + KB_COMMITS)
SIDE_FILES = "".join('<li><a href="#%s">%s</a></li>' % (fid, t) for fid, _, _, t, _ in FILES)
RANGES = " &#xB7; ".join("%s %s &#x2192; %s" % (SHORTN[r], BASE[r], HEAD[r]) for r in REPOS)
seg = lambda k: 100.0 * B[k] / B["tot"]


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 7.3 review</title>
__CSS__
</head><body>
<div id="tip"></div>
<div class="layout">
<aside>
  <div class="side-h">Story 7.3</div>
  <ul>
    <li><a href="#top">Overview</a></li>
    <li><a href="#footprint">Node footprint</a></li>
    <li><a href="#glance">At a glance</a></li>
    <li><a href="#undecided">Changes nobody decided</a></li>
    <li><a href="#review">Code review</a></li>
    <li><a href="#defects">Self-review</a></li>
    <li><a href="#algos">Implemented algorithms</a></li>
    <li><a href="#examples">Worked examples</a></li>
    <li><a href="#api">API surface</a></li>
    <li><a href="#acs">AC &#x2194; code &#x2194; test</a></li>
  </ul>
  <div class="side-h">Files</div>
  <ul>__SIDEFILES__<li><a href="#f-other">tests, knowledge base, commits</a></li></ul>
  <div class="side-h">Closing</div>
  <ul>
    <li><a href="#tests">Tests and mutants</a></li>
    <li><a href="#checklist">Checklist</a></li>
  </ul>
</aside>
<main>
  <section id="top">
    <p class="kicker">blockchain &#xB7; mempool &#xB7; chain-types &#xB7; configuration &#xB7; node &#xB7; FR6, FR9, FR14, FR31, FR56 &#xB7; DEC-174, DEC-181, DEC-190, DEC-196, DEC-223, DEC-349..361</p>
    <h1>Story 7.3 &#x2014; Ready-state transaction intake classification</h1>
    <p class="dim" style="margin-top:6px">Status: <b>code review done</b> &#x2014; its four decisions ratified as DEC-357..361 and its fixes in <code>__HEADBC__</code>, on the self-review fixes in <code>__SELFREV__</code>. Every create-story decision ratified: the window duplicate check is an exact
      anchor-bounded scan (DEC-349); intake is the shared step dry-run at <i>h</i> + 1 with the signature before every curable check (DEC-350); the mempool is a
      <code>Blockchain</code> field (DEC-351); a registered key is Already-confirmed (DEC-352); a spent UTXO input is Deferred after its signature (DEC-353); two key forms
      (DEC-354); fee / price failures are Rejected and the watermark precedes the price (DEC-355); a registration carries an anchor (DEC-356). The code review added: a
      future reference is judged in full and capped at Deferred, one beyond <i>h</i> + W Rejected (DEC-357); a registration&#x2019;s mempool key carries its sponsor (DEC-358);
      what no chain can create is Rejected (DEC-359); two intake rejects ratified (DEC-360); content of a block a switch can replace is Deferred (DEC-361).
      <code>receive_transaction</code> now gives every submitted transaction one of five outcomes, and every block now pays its fee, carries the exact price, anchors inside
      the window, keeps node #0 from voting for itself once it is not alone, and repeats no transfer or balance-only spend within the window.</p>
    <p class="dim mono" style="margin-top:4px">__RANGES__ &#xB7; KB <code>story-7-3-intake</code></p>
    <div class="stats">
      <div class="stat"><span class="k">files in scope</span><span class="v">__NFILES__</span><span class="n">6 repositories (39 + 2 + 2 + 1 + 2 + 3); plus the blockchain&#x2019;s <code>Cargo.toml</code> (the mempool dependency)</span></div>
      <div class="stat"><span class="k">lines</span><span class="v">+__ADD__ / &#x2212;__DEL__</span><span class="n">__LOGIC__ production logic</span></div>
      <div class="stat"><span class="k">tests</span><span class="v">+__NEWT__</span><span class="n">new or rewritten; static blockchain __BC0__ &#x2192; __BC1__; runs per scheme: blockchain 673, mempool 34, configuration 72 + 1 and config-encoder 32, chain-types 109 + 9, node-runtime 7</span></div>
      <div class="stat"><span class="k">clippy</span><span class="v">0</span><span class="n">new warnings, <code>-D warnings</code>, all three schemes; Miri <code>init_</code> (blockchain, mempool)</span></div>
      <div class="stat"><span class="k">new unsafe blocks</span><span class="v">__NUNSAFE__</span><span class="n">the test oracle <code>new</code>&#x2019;s <code>assume_init</code> after <code>Mempool::init</code>; <code>init</code> writes inside its existing block</span></div>
      <div class="stat"><span class="k">static RAM</span><span class="v">+__MPSIZE__</span><span class="n">B: the mempool object, replacing its 24&#xA0;883&#xA0;B reservation &#x2014; margins __MARGIND__&#xA0;B</span></div>
      <div class="stat"><span class="k">nobody decided</span><span class="v">__NUND__</span><span class="n">choices the implementation made on its own (panel)</span></div>
      <div class="stat"><span class="k">mutants</span><span class="v">53 / 55</span><span class="n">killed; the other 2 equivalent (deferred-work); 6 after the self-review, 23 after the code review</span></div>
      <div class="stat"><span class="k">code review</span><span class="v">4 / 8 / 3</span><span class="n">decisions (DEC-357..361) / patches / deferred; 15 dismissed</span></div>
      <div class="stat"><span class="k">self-review</span><span class="v">__NFIXED__ / __NDEF__</span><span class="n">findings of this page&#x2019;s first version fixed: the code in __SELFREV__, the story text after it; __NOPEN__ open</span></div>
    </div>
    <div class="budget">
      <div class="bar"><div class="seg add" style="width:__S_CODE__%"></div><div class="seg doc" style="width:__S_DOC__%"></div>
        <div class="seg" style="width:__S_TEST__%;background:var(--muted)"></div><div class="seg misc" style="width:__S_MISC__%"></div>
        <div class="seg" style="width:__S_OTHER__%;background:var(--warn)"></div></div>
      <div class="legend"><span class="lg"><i class="add"></i>production logic __B_CODE__</span>
        <span class="lg"><i class="doc"></i>doc-comments __B_DOC__</span>
        <span class="lg"><i style="background:var(--muted)"></i>test code __B_TEST__</span>
        <span class="lg"><i class="misc"></i>comments / blank / attributes __B_MISC__</span>
        <span class="lg"><i style="background:var(--warn)"></i>docs / tooling (.md, .py) __B_OTHER__</span></div>
      <p class="note">Added lines in the six repositories&#x2019; scoped paths (a line inside a file&#x2019;s <code>mod tests</code> or a test file counts as test code). Only the
        production-logic slice is rendered as diffs; long doc-comments collapse behind a marker (hover it), long functions collapse their unchanged runs, and the
        fixture churn is one unit with its conventions.</p>
    </div>
    <div class="callout"><b>Reading order that works.</b> <i>What does 7.3 do, and where?</i> Figure 1, five lanes: intake&#x2019;s gates and dry-run, the per-block step,
      Tier 1 / Tier 2, the other crates. <i>Was the task understood?</i> The __NUND__ choices nobody decided &#x2014; start with the check order inside
      <code>apply_transaction</code>, the shared block scan and DEC-353&#x2019;s read; then the four the code review decided (DEC-359..361) and the three the self-review settled.
      The code review section lists its decisions with the rejected options, its patches and deferrals, and the fix commit&#x2019;s own diff. <i>Which algorithms run now?</i>
      Procedures A&#x2013;H (A&#x2019;s step 1 and H&#x2019;s two passes are the review&#x2019;s) and the check-order table. <i>How does it work on real values?</i> Examples 1&#x2013;9
      (schnorr, W = 500; Examples 5&#x2013;9 on test fixtures; 7&#x2013;9 are the code review&#x2019;s: future references, the switchable zone, the sponsor key).
      Then the code cards, starting with <code>classify_transaction</code>, <code>block_carries_duplicate</code> and <code>apply_transaction</code>.</div>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose">The node&#x2019;s own ELF, <code>footprint.py --scheme S --json</code> in the same checkout path: <i>before</i> on <code>main</code>, <i>after</i> on the
      story branches. Bytes; from <code>story-7-3-review.footprint.json</code>. The mempool is now a field of <code>Blockchain</code>, so it is measured inside the blockchain
      task&#x2019;s <code>POOL</code> (+__MPSIZE__&#xA0;B in every scheme) and the 24&#xA0;883&#xA0;B estimated row is gone: the margin <b>grows</b> by the difference less any stack growth.
      The node does not call <code>receive_transaction</code> yet, so intake&#x2019;s frames (the dry-run&#x2019;s preimages, the 2&#xA0;KB scan buffer, a UTXO read) are not in the
      peak (deferred to the Epic 12 radio story); the block scan&#x2019;s frame is, through the step. Flash <code>bls-min-sig</code> +__FLASHD1__&#xA0;B against +__FLASHD0__ / +__FLASHD2__ is not analysed
      (deferred-work). Re-measured after the code-review commit (__HEADBC__); after the self-review it was +3&#xA0;784 / +12&#xA0;592 / +4&#xA0;236&#xA0;B, and the review fixes moved only flash. Change tinted by effect: <span style="color:var(--warn)">worse</span> / <span style="color:var(--ok)">better</span>.</p>
    <div class="scroll"><table class="fp"><thead>
      <tr><th></th><th class="num grp" colspan="3">schnorr</th><th class="num grp" colspan="3">bls-min-sig</th><th class="num grp" colspan="3">bls-min-pk</th></tr>
      <tr><th>Metric</th>__FPSUB__</tr></thead><tbody>__FOOTPRINT__</tbody></table></div>
  </section>

  <section class="b" id="glance">
    <h2>At a glance</h2>
    <div class="dia">
      <div class="dia-h">Figure 1 &#x2014; what Story 7.3 does, and where</div>
      <div class="strip-legend"><span><i class="g-new"></i>new or changed in 7.3</span><span><i class="g-old"></i>existing (the story that built it)</span>
        <span><i class="g-ok"></i>admitted / applied / settled</span><span><i class="g-ev"></i>refused</span><span><i class="g-loc"></i>waits (Deferred) or local failure</span></div>
      __GLANCE__
      <p class="dia-c"><b>A&#x2013;B.</b> Intake judges a transaction for a block at <i>h</i> + 1 in a fixed cheap-first order: the transaction alone (size, Tier 1), the
        mempool&#x2019;s keys, the chain (a registered key, the anchor-bounded window scan, the spent-bit trigger for UTXO spends), then the shared step run in place and
        undone; one table turns the step&#x2019;s reason into the outcome, and Accepted / Deferred go to the mempool. <b>C.</b> Every block runs the window duplicate check
        before its transactions, and each transaction now meets the fee policy, DEC-190, the anchor bound, the signature before the curable checks, the price after the
        watermark, and the <code>&lt; W</code> / spent-output rules on UTXO inputs. <b>D.</b> Tier 1 shares its per-transaction body with intake and bounds anchors from below
        once W is locked; Tier 2 judges literal fees and prices on side blocks. <b>E.</b> The data changes behind it. Hover any box for its function and rule.</p>
    </div>
  </section>

  <section class="b" id="undecided">
    <h2>Algorithmic changes nobody decided</h2>
    <p class="prose">Was the task understood? The choices about how the algorithms work that no decision, requirement or the story fixed &#x2014; read from the code at the branch
      heads (the generator asserts the lines it cites): before &#x2192; after, who decided, the alternatives, the consequence if wrong, the pinning test.</p>
    __UNDECIDED__
  </section>

  <section class="b" id="review">
    <h2>Code review &#x2014; decisions, patches, deferrals, and the fix commit</h2>
    <p class="prose">Code review on 2026-11-28 (Blind Hunter, Edge Case Hunter, Acceptance Auditor; full mode against the story): 4 decisions, 8 patches, 3 deferred, 15 dismissed
      (the dismissed ones are not listed in the story file). Read from the story&#x2019;s <code>Review Findings</code> and the decision register (KB <code>__KBHEAD__</code>); the generator asserts each row&#x2019;s
      source line. Fix commit <code>__SELFREV__ &#x2192; __HEADBC__</code>; mutation 14 mutants over the fixes plus 9 from the test agent, all killed.</p>
    __CODEREVIEW__
    <p class="step">The fix commit&#x2019;s production diff, <code>__SELFREV__ &#x2192; __HEADBC__</code> (blockchain) and <code>__MPPRECR__ &#x2192; __MPHEAD__</code> (mempool); its 25 tests are in the tests table</p>
    <div class="review-cards">__CRCARDS__</div>
  </section>

  <section class="b" id="defects">
    <h2>Self-review &#x2014; what this page found, and the fix commit</h2>
    <p class="prose">Found while building this page&#x2019;s first version on the pre-review head <code>__PREREVIEW__</code>; the self-review commit <code>__SELFREV__</code> fixed the code ones, and the story text and deferred-work were corrected after it &#x2014; __NFIXED__ of __NDEF__ fixed, __NOPEN__ open. Each row is
      re-read from the branch heads (the generator asserts the old and the new lines). The code review ran after it (above).</p>
    <div class="scroll"><table class="rf"><thead><tr><th>Status</th><th>Finding</th><th>Resolution</th></tr></thead><tbody>__DEFECTS__</tbody></table></div>
    <p class="step">The fix commit&#x2019;s production diff, <code>__PREREVIEW__ &#x2192; __SELFREV__</code> (the tests it added are in the tests table)</p>
    <div class="review-cards">__REVCARDS__</div>
  </section>

  <section class="b" id="algos">
    <h2>Implemented algorithms</h2>
    <p class="prose">The procedures the code now runs, in its order (the generator asserts the order of the key lines). Each step is marked
      <span class="nm n">new</span><span class="nm c">changed</span><span class="nm u">unchanged</span> against <code>main</code>; on the right, the story&#x2019;s and the decisions&#x2019; own words.</p>
    __ALGOS__
    <p class="step">The check order of <code>apply_transaction</code>, per arm (the order decides the reason, and intake maps reasons to outcomes)</p>
    <div class="scroll"><table class="vt" style="min-width:760px"><thead><tr><th>Arm</th><th>Before (main)</th><th>After (asserted from the source)</th></tr></thead><tbody>__ORDER__</tbody></table></div>
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <div class="dia">
      <div class="dia-h">Example 1 &#x2014; a transfer of 101&#xA0;B at fee 101 on <i>h</i> = 1&#xA0;000 (W = 500, S_tail = 501), anchor 998: Accepted</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Step</th><th>Check</th><th>Values</th><th>Result</th></tr></thead><tbody>__EX1__</tbody></table></div>
      <p class="dia-c">schnorr: <code>NODE_TRANSFER_SIZE</code> 101, <code>HEADER_SIZE</code> 122 (chain-types&#x2019; size test); the registry defaults read from the
        configuration source: block 2&#xA0;016&#xA0;B, W 500, fee 1&#x2013;1&#xA0;000 per byte. The amount 5&#xA0;000 is invented. The scan reads only those of #1&#xA0;000 and #999 whose cached
        payload type is a transaction block; a typical wallet anchors at its head, so a typical scan is one or two blocks.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 2 &#x2014; the same transfer resubmitted after its inclusion at #1&#xA0;001, and a fee-bumped re-signing</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Node / case</th><th>Step 1</th><th>Decided at</th><th class="num">Scan reads</th><th>Outcome</th></tr></thead><tbody>__EX2__</tbody></table></div>
      <p class="dia-c">No signature is verified on any row: steps 2 and 3 answer first. The transfer key excludes the fee and the vote, so a re-signing at fee 150 is the
        same key. The anchor bound makes the scan complete: an inclusion lies above the anchor, so it stays inside [anchor + 1, <i>h</i>] until S_tail passes the anchor
        (<i>h</i> = 1&#xA0;498), when Tier 1 rejects the replay outright. The walk starts at the head and stops at the first match: 1 read here, as the story&#x2019;s text now says.
        The window clamp never cuts it short: at <i>h</i> = 1&#xA0;497 the floor is max(999, 1&#xA0;498 &#x2212; 500 + 1 = __WF2__) = 999, below the inclusion at #1&#xA0;001.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 3 &#x2014; a block at #1&#xA0;002 carrying a transfer anchored at the window floor 502</div>
      <div class="scroll"><table class="vt" style="min-width:600px"><thead><tr><th>Quantity</th><th>Value</th><th>From</th></tr></thead><tbody>
        <tr><td>Tier 1 and the step&#x2019;s bound</td><td class="m">502 &#x2265; 1&#xA0;002 &#x2212; 500 = 502 &#x2713;; anchor 501 &#x2192; AnchorBelowWindow</td><td><code>check_anchor</code>, <code>anchor_below_window</code></td></tr>
        <tr><td>Scan floor</td><td class="m">__F3__</td><td><code>inclusion_floor</code> = anchor + 1</td></tr>
        <tr><td>Window floor</td><td class="m">1&#xA0;002 &#x2212; 500 + 1 = __WF3__: max(__FLOOR3__, __WF3__) = __FLOOR3__ &#x2014; an anchor at the window floor meets the clamp exactly</td><td><code>window_floor</code></td></tr>
        <tr><td>Blocks walked</td><td class="m">#1&#xA0;001 (the parent) down to #503: __SPAN3__ = W &#x2212; 1</td><td><code>ancestry_carries</code></td></tr>
        <tr><td>Reads</td><td class="m">one per transaction block among them; 0 for balance / approval / fact / chain-config blocks</td><td>the cached payload type</td></tr>
        <tr><td>Several candidates</td><td class="m">anchors 502, 900, 1&#xA0;000 in one block &#x2192; one scan down to max(min(503, 901, 1&#xA0;001), 503) = 503</td><td><code>block_carries_duplicate</code></td></tr>
        <tr><td>One anchored below the window</td><td class="m">anchors 200, 900 &#x2192; max(min(201, 901), 503) = 503: the walk still stops at #503 (it went to #201 before the self-review); anchor 200 then fails <code>AnchorBelowWindow</code></td><td><code>window_floor</code>, <code>anchor_below_window</code></td></tr>
      </tbody></table></div>
      <p class="step">The same walk on the test fixture (W = 16): #0 genesis, #1 chain config, #2 a transfer, #3 a balance block; a transfer at #4 anchored at 2 / 1 / 0</p>
      <div class="scroll"><table class="vt" style="min-width:560px"><thead><tr><th>Candidate</th><th>Floor</th><th>Walked (from the parent #3)</th><th class="num">Reads</th></tr></thead><tbody>__FIX3__</tbody></table></div>
      <p class="dia-c"><code>the_duplicate_scan_reads_only_transaction_blocks_above_the_floor</code> pins these counts (0 / 1 / 2) with the <code>DUPLICATE_SCAN_READS</code> seam. Anchor 0 reaches
        block #0 since the code review (P4: its genesis self-transfer sits at anchor 0, and <i>s</i> &#x2212; W &#x2264; 0 leaves no window clamp), so it costs 2 reads, not 1.</p>
      <p class="step">The window bound on the test fixture (W = 6): #2&#x2013;#8 on <code>ready_genesis_w6</code>, a transfer at #9 anchored at 0</p>
      <div class="scroll"><table class="vt" style="min-width:600px"><thead><tr><th>Scan</th><th>Floor</th><th>Walked (from the parent #8)</th><th class="num">Reads</th></tr></thead><tbody>__WIN6__</tbody></table></div>
      <p class="dia-c"><code>the_duplicate_scan_stops_at_the_window</code> counts 3 reads in the step (whose reason is then <code>AnchorBelowWindow</code>: 0 &lt; 9 &#x2212; 6) and 3 in
        intake&#x2019;s <code>already_confirmed(tx, head, 9)</code>. #6 drops #0&#x2019;s balance source and #7 the configuration&#x2019;s (the tail&#x2019;s replays), so neither is a transaction block.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 4 &#x2014; registrations on a chain whose <code>registration_price</code> is a program, f(count) = 25 + 20&#xB7;count, with nodes 0&#x2013;3 registered</div>
      <div class="scroll"><table class="vt"><thead><tr><th>New id</th><th class="num">Carried price</th><th>Why</th><th>Step reason</th><th>Outcome</th></tr></thead><tbody>__EX4__</tbody></table></div>
      <p class="dia-c">The program is invented (the suite&#x2019;s analogues are a price and a maximum fee of 10&#xB7;count); the order is the code&#x2019;s: signature &#x2192; watermark &#x2192; price
        (DEC-355). Intake binds chain-info served at the head: count = <code>max_known_node_id</code> + 1 = 4 (block <i>h</i> + 1&#x2019;s pre-state), so f(4) = 105. The fee each pays is checked too:
        193 &#x2264; fee &#x2264; 193&#xA0;000 (<code>REGISTRATION_SIZE</code> 193). In Tier 2 (a side block, count <code>None</code>) the program&#x2019;s read declines and the price is judged at the replay.</p>
      <p class="step">In one block at <i>h</i> + 1 (pre-state: nodes 0&#x2013;3, count 4): the watermark runs, the price and the fee bounds do not</p>
      <div class="scroll"><table class="vt"><thead><tr><th>The block carries</th><th>Second&#x2019;s watermark</th><th>Second&#x2019;s price / fee (block pre-state)</th><th>Step reason</th><th>Before the self-review (running count)</th></tr></thead><tbody>__EX4B__</tbody></table></div>
      <p class="dia-c">The first two rows use this example&#x2019;s program; the last two the suite&#x2019;s <code>every_fee_of_a_block_is_judged_at_its_pre_state</code> (<code>tx_fee_per_byte_max</code> =
        10&#xB7;count on a one-node pre-state, a 101&#xA0;B transfer after a registration). <code>every_registration_of_a_block_is_priced_at_its_pre_state</code> pins the price the same way
        (10 valid, 20 a mismatch). The struck-through column is what <code>__PREREVIEW__</code> answered: a registration earlier in the block raised the later one&#x2019;s price and fee ceiling.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 5 &#x2014; the DEC-353 cases on <code>faulty_utxo_genesis</code> (W = 16, head #4)</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Submission</th><th>Every UTXO bit 0?</th><th>Step-3 scan</th><th>Dry-run reads</th><th>Step reason</th><th>Outcome</th></tr></thead><tbody>__EX5__</tbody></table></div>
      <p class="dia-c">The fixture: #3 mints UTXO outputs 0 (1&#xA0;060) and 1 (1&#xA0;040) plus node #1&#x2019;s funds; #4 spends (3, 0). Each submission is a complex transaction keyed by
        its bytes, so the scan (floor 3 + 1 = 4, i.e. #4 only) finds no identical bytes. Pass 1 of <code>apply_complex</code> reads #3 once per UTXO input: output 0 exists with the declared
        1&#xA0;060, so the input is verified before <code>UtxoUnavailable</code>; output 5 does not exist, so there is nothing to verify; with two inputs both are read and verified before
        the remembered <code>UtxoUnavailable</code> (P1). The forged spend fails its address signature (<code>UtxoSignatureInvalid</code>), but #3 lies in the switchable zone
        (&#x2265; 4 &#x2212; __TESTH__ + 1, H = __TESTH__ on this fixture), so it is Deferred (DEC-361; Rejected before the code review). Outcomes from
        <code>a_spent_utxo_input_is_deferred_after_its_signature</code> and <code>the_utxo_equivalence_scan_runs_only_when_every_input_is_spent</code> (which counts the 0 scan reads);
        the read counts are the code path&#x2019;s.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 6 &#x2014; a read fault in intake&#x2019;s chain scan (<code>faulty_utxo_genesis</code>, the head&#x2019;s read fails)</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Submission</th><th>Step-3 scan</th><th>Dry-run reason</th><th>Before the self-review</th><th>Now</th></tr></thead><tbody>__EX6__</tbody></table></div>
      <p class="dia-c">From <code>a_scan_read_fault_defers_only_what_the_dry_run_accepts</code>: the forged transfer used to become a Deferred mempool entry without a signature check; now the
        dry-run runs whatever the scan came to, the forgery is Rejected and only the valid transfer is held (one entry). Once the read works again, the valid one answers
        <code>DuplicateInMempool</code> (step 2 finds its Deferred entry).</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 7 &#x2014; future references (<code>faulty_utxo_genesis</code>, <i>h</i> = 3, W = 16): judged in full, capped, or beyond the horizon</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Submission</th><th class="num">Highest ref.</th><th>Floor</th><th>Decided by</th><th>Before the code review</th><th>Now</th></tr></thead><tbody>__EX7__</tbody></table></div>
      <p class="dia-c">From <code>a_future_reference_is_judged_in_full</code>. Before the review (<code>__SELFREV__</code>) Tier 1 ran at <i>s</i> = 4 and answered every reference &#x2265; 4 with
        <code>AnchorSequenceNotBeforeBlock</code> &#x2192; Deferred at once: no signature, no self-vote rule, no sums, no key search, and anchor 20 (or u32::MAX) was held until FR33 evicted it.
        Now Tier 1 runs at the transaction&#x2019;s own floor, the key search and the dry-run follow (the valid one&#x2019;s retry answers <code>DuplicateInMempool</code>), an Accepted dry-run is
        capped at Deferred, and a highest reference above <i>h</i> + W = 19 is Rejected (DEC-357). The step-3 scan reads nothing: the floor lies above the head.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 8 &#x2014; the switchable zone: a forged or mis-declared spend of output (3, 1) as the head moves (W = 6, H = 3)</div>
      <div class="scroll"><table class="vt" style="min-width:640px"><thead><tr><th>Head <i>h</i></th><th>Switch bound <i>h</i> &#x2212; H + 1</th><th>Reference #3</th><th>Before the code review</th><th>Now</th><th>In the test</th></tr></thead><tbody>__EX8__</tbody></table></div>
      <p class="dia-c">From <code>utxo_content_is_final_below_the_switch_bound</code> on <code>ready_genesis_w6</code> (H = 3: <code>test_horizon(6)</code>): #3 mints outputs 0 and 1; the forged spend is signed by another
        key (<code>UtxoSignatureInvalid</code>), the mismatch declares 1&#xA0;041 for a 1&#xA0;040 output (<code>UtxoAmountMismatch</code>). While #3 is at or above the switch bound a switch can
        replace it, and with it the output&#x2019;s address and amount, so both are Deferred; from head #6 #3 is final and both are Rejected (DEC-361). Head #4 is computed with the code&#x2019;s
        bound; the test submits at heads #3, #5 and #6. The validly signed, correctly declared spend is Accepted throughout. Before the review both answered Rejected at every head.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 9 &#x2014; a registration copy under an unknown sponsor no longer blocks the genuine one (<code>faulty_utxo_genesis</code>)</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Submitted, in order</th><th>Why</th><th>Before the code review (key alone)</th><th>Now (key, sponsor)</th></tr></thead><tbody>__EX9__</tbody></table></div>
      <p class="dia-c">From <code>a_registration_copy_under_another_sponsor_does_not_block_it</code>: the proof of possession binds only the new key (DEC-248), so anyone can copy an in-flight
        registration under another sponsor; an unknown sponsor makes it Deferred unverified (its key is genuinely missing). Keyed by <code>new_public_key</code> alone it shut the genuine
        registration out until it expired; keyed by <code>(new_public_key, initializer)</code> the two coexist, and block creation deduplicates by key (DEC-358, FR45). Already-confirmed
        still matches the key alone (DEC-352).</p>
    </div>
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <div class="scroll"><table><thead><tr><th>Item</th><th>State</th><th>What it does</th><th>Built by</th></tr></thead><tbody>__API__</tbody></table></div>
  </section>

  <section class="b" id="acs">
    <h2>AC &#x2194; code &#x2194; test</h2>
    <div class="scroll"><table><thead><tr><th>Acceptance criterion</th><th>Requires</th><th>Where</th><th>Covered by</th></tr></thead><tbody>__ACS__</tbody></table></div>
  </section>

  <section class="b" id="files">
    <h2>Per-file changes</h2>
    __FILES__
    <section class="filesec" id="f-other"><div class="fh"><h3>Tests, knowledge base, commits</h3><p>Listed, not diffed.</p></div>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Test file</th><th class="num">Lines</th></tr></thead><tbody>__TESTFILES__</tbody></table></div>
      <p class="prose" style="margin-top:10px">Beyond the new tests: every fixture transaction is re-fee&#x2019;d and every registration anchored (the fixture unit above); node #0&#x2019;s
        votes after node #1 exists are cast by node #1 or name node #1; the switch, restart, acquisition, forward and window suites follow the new balances; the Tier 1 unit
        tests pass <code>None</code> as W; <code>approval.rs</code> gains the <code>DUPLICATE_SCAN_READS</code> test seam.</p>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>File</th><th class="num">Lines</th></tr></thead><tbody>__KBROWS__</tbody></table></div>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Commit</th><th>Subject</th></tr></thead><tbody>__COMMITS__</tbody></table></div>
    </section>
  </section>

  <section class="b" id="tests">
    <h2>Tests and mutants</h2>
    <p class="prose">Static <code>#[test]</code> counts: blockchain __BC0__ &#x2192; __BC1__, mempool __MP0__ &#x2192; __MP1__, chain-types __CT0__ &#x2192; __CT1__, configuration __CF0__ &#x2192; __CF1__.
      Runs per scheme (after the code review): blockchain 673, mempool 34, configuration 72 + 1 and config-encoder 32, chain-types 109 + 9, node-runtime 7. Every new or rewritten test:</p>
    <div class="scroll"><table><thead><tr><th>Test</th><th>File</th><th>Asserts (its doc-comment)</th><th>Covers</th></tr></thead><tbody>__TESTROWS__</tbody></table></div>
    <p class="prose" style="margin-top:12px">The mutation pass over the new rules (sources backed up, restored with a fresh mtime and byte-compared; <code>cargo test</code> parsed
      without <code>-q</code>): 26 mutants, 24 killed, 2 equivalent &#x2014; <code>fee_violates</code>&#x2019;s explicit <code>min &gt; max</code> branch (redundant; removed:
      an inverted range admits no fee by construction) and the watermark mapping&#x2019;s <code>&gt;</code> vs <code>&gt;=</code> (<code>new_node_id == max + 1</code> never fails the
      watermark). After the self-review, 6 more, all killed: the fee and the price at the running count, the scan fault&#x2019;s short-circuit and its cap omitted, each scan floor
      unclamped &#x2014; two of them only after the fee-maximum and the intake read-count tests were added. After the code review, 14 mutants over its fixes plus 9 from the test
      agent, all killed. The per-mutant list is not in the story file.</p>
  </section>

  <section class="b" id="checklist">
    <h2>Reviewer checklist</h2>
    <ol class="checklist">
      <li><label><input type="checkbox"><span>DEC-357: the <i>h</i> + W horizon reads the held W, Tier 1 the enforceable one; a future reference&#x2019;s Tier 1 runs at its own floor. Same verdict as the block that later carries it?</span></label></li>
      <li><label><input type="checkbox"><span>DEC-361: <code>failed_utxo_ref</code> is set on every UTXO failure <code>outcome_of</code> reads (amount, signature, unresolvable, the remembered curable one); without H no content mismatch is deferred.</span></label></li>
      <li><label><input type="checkbox"><span>P1: <code>apply_complex</code>&#x2019;s pass 2 never meets a UTXO input pass 1 did not resolve, re-finds the same block with no second read, and the inverse still matches a failure in either pass.</span></label></li>
      <li><label><input type="checkbox"><span>Self-review: a scan read fault caps only an Accepted dry-run to Deferred; a dry-run Rejected outranks the fault. Agree with that reading of DEC-350?</span></label></li>
      <li><label><input type="checkbox"><span>Self-review: the fee and the price bind the block&#x2019;s pre-state count once, while DEC-190 reads the running watermark (AC7). Both readings in one step as intended?</span></label></li>
      <li><label><input type="checkbox"><span>Self-review: <code>window_floor</code> clamps both scans with the <b>held</b> W (tentative before the lock). Verdict-neutral because the step&#x2019;s DEC-174 / DEC-196 use the same W &#x2014; confirm.</span></label></li>
      <li><label><input type="checkbox"><span>DEC-353&#x2019;s read: a failed read on the spent path is local (no deletion), and the read runs under accepted signatures (panel).</span></label></li>
      <li><label><input type="checkbox"><span><code>apply_transaction</code>: fee &#x2192; DEC-190 &#x2192; anchor &#x2192; UnseededActor &#x2192; signature. Every reorder consensus-neutral (each check still runs before any effect)?</span></label></li>
      <li><label><input type="checkbox"><span>Still not built end to end: DEC-223 on a chain (pure function only); the scan&#x2019;s stop at a pass&#x2019;s <i>a</i> is pinned by a direct call (the FR3 pass never walks below <i>a</i>).</span></label></li>
      <li><label><input type="checkbox"><span>Merge order: chain-types, configuration and mempool with or before blockchain (path deps); then node-runtime and node-rp2040; KB.</span></label></li>
    </ol>
  </section>

  <footer>Generated by <code>story-7-3-review.gen.py</code> from git (the story branches against the story&#x2019;s baselines), the story file, deferred-work and the footprint JSON;
    the worked-example numbers recomputed with ports of the code&#x2019;s predicates. Local working file, not published.</footer>
</main>
</div>
__JS__
</body></html>
"""

rep = {
    "__CSS__": CSS, "__JS__": JS, "__RANGES__": RANGES,
    "__NFILES__": str(NFILES), "__ADD__": nb(ADD), "__DEL__": nb(DEL), "__LOGIC__": nb(B["code"]),
    "__NEWT__": str(len(TEST_AC)), "__NUNSAFE__": str(NUNSAFE), "__MPSIZE__": nb(MP_SIZE),
    "__BC0__": str(TC[BC][0]), "__BC1__": str(TC[BC][1]), "__MP0__": str(TC[MP][0]), "__MP1__": str(TC[MP][1]),
    "__CT0__": str(TC[CT][0]), "__CT1__": str(TC[CT][1]), "__CF0__": str(TC[CF][0]), "__CF1__": str(TC[CF][1]),
    "__S_CODE__": "%.2f" % seg("code"), "__S_DOC__": "%.2f" % seg("doc"), "__S_TEST__": "%.2f" % seg("tests"),
    "__S_MISC__": "%.2f" % seg("misc"), "__S_OTHER__": "%.2f" % seg("other"), "__B_CODE__": nb(B["code"]), "__B_DOC__": nb(B["doc"]),
    "__B_TEST__": nb(B["tests"]), "__B_MISC__": nb(B["misc"]), "__B_OTHER__": nb(B["other"]), "__NUND__": str(len(UNDECIDED)),
    "__FPSUB__": FPSUB, "__FOOTPRINT__": footprint_rows(), "__GLANCE__": glance(),
    "__EX1__": ex1_rows(), "__EX2__": ex2_rows(), "__EX4__": ex4_rows(), "__EX5__": ex5_rows(), "__FIX3__": fix3_rows(),
    "__F3__": "%d + 1 = %d" % (A3, FLOOR3), "__SPAN3__": str(SPAN3),
    "__API__": "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in API_ROWS),
    "__ACS__": "".join('<tr><th scope="row">%s (%s)</th><td>%s</td><td>%s</td><td>%s</td></tr>' % (r[1], r[0], r[2], r[3], r[4]) for r in AC_ROWS).replace("__N_R_AC6__", str(AC_COUNTS["__N_R_AC6__"])).replace(
        "__N_I_AC6__", str(AC_COUNTS["__N_I_AC6__"])).replace("__N_R_AC8__", str(AC_COUNTS["__N_R_AC8__"])).replace("__NINTAKE__", str(AC_COUNTS["__NINTAKE__"])),
    "__HEADBC__": HEAD[BC], "__PREREVIEW__": PRE_REVIEW, "__MARGIND__": " / ".join("+%s" % nb(d) for d in MARGIN_D),
    "__FLASHD0__": nb(FLASH_D[0]), "__FLASHD1__": nb(FLASH_D[1]), "__FLASHD2__": nb(FLASH_D[2]),
    "__WF2__": str(WF2), "__WF3__": str(WF3), "__FLOOR3__": str(FLOOR3), "__WIN6__": win6_rows(), "__EX4B__": ex4b_rows(), "__EX6__": ex6_rows(),
    "__REVCARDS__": rev_cards(), "__EX7__": ex7_rows(), "__EX8__": ex8_rows(), "__EX9__": ex9_rows(), "__TESTH__": str(TEST_HZ), "__CRCARDS__": cr_cards(), "__CODEREVIEW__": cr_html(), "__SELFREV__": SELF_REVIEW,
    "__MPPRECR__": MP_PRE_CR, "__MPHEAD__": HEAD[MP], "__KBHEAD__": short(KB, BR), "__NFIXED__": str(sum(d[0] in (FIXED, FIXED_TXT) for d in DEFECTS)), "__NDEF__": str(len(DEFECTS)),
    "__NOPEN__": str(sum(d[0] == OPEN for d in DEFECTS)),
    "__UNDECIDED__": nd_html(), "__DEFECTS__": defects_html(), "__ALGOS__": algos_html(), "__ORDER__": order_table(),
    "__FILES__": files_html(), "__SIDEFILES__": SIDE_FILES, "__TESTFILES__": TESTFILE_ROWS,
    "__KBROWS__": KB_ROWS, "__COMMITS__": COMMIT_ROWS, "__TESTROWS__": test_rows(),
}
page = PAGE
for k in sorted(rep, key=len, reverse=True):
    page = page.replace(k, rep[k])
for blk in re.findall(r"<script>.*?</script>|<style>.*?</style>", page, flags=re.S):
    assert all(ord(c) < 128 for c in blk), "non-ASCII inside script/style"
    assert not re.search(r"&#x?[0-9A-Fa-f]+;|&[a-z]+;", blk.replace("&&", "")), "an entity inside script/style"
page = "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in page)
with open(OUT, "w", encoding="ascii") as fh:
    fh.write(page)
left = sorted(set(re.findall(r"__[A-Z0-9_]+__", re.sub(r"<script>.*?</script>", "", page, flags=re.S))))
assert not left, left
for _a in set(re.findall(r'href="#([^"]+)"', page)):
    assert ('id="%s"' % _a) in page, _a
_ids = re.findall(r'\sid="([^"]+)"', page)
assert len(_ids) == len(set(_ids)), sorted({i for i in _ids if _ids.count(i) > 1})
_unused = [s for s, _ in TIPS if attr(s) not in page and esc(s) not in page]
assert not _unused, _unused
print("wrote", OUT, len(page), "bytes; budget:", B, "tests:", {SHORTN[r]: v for r, v in TC.items()})

#!/usr/bin/env python3
"""Generates story-7-4-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 7.4, the FR32
mempool drive: step (2) at the tail of `commit_block` (confirmed removal by the
Already-confirmed relation, DEC-362, and the competing UTXO variant marked
Deferred, DEC-366), step (1) at the tail of `undo_committed_block` (every
verified bit cleared, the block's transactions re-added Deferred and
unverified, DEC-309 / DEC-364), step (3) window expiry once per completion
(DEC-363 / DEC-365), the verified-entry signature skip (DEC-364), the DEC-315
`clear()` at the Ready -> Collecting re-entry, and the mempool crate's new
surfaces with the `TopNIter` strict-successor fix (DEC-368).
State: done. Dev-story on `story-7-4-mempool-drive` in two code repositories
(mempool #7, blockchain #50) and the KB (moonblokz-info #99), then the code
review (RD1 -> DEC-370, P1-P10) in one fix commit per repository.

Code lines come verbatim from git (`<main baseline>..<dev-story head>` per
repository, scoped to src/, and `<dev-story head>..<review head>` for the
"Code review" section; whole function units, old vs new, or git -U3
hunks). The shared helpers, the CSS / JS scaffolding and the diagram /
procedure helpers are copied verbatim from story-7-3-review.gen.py (marked
below; it took them from story-7-7-review.gen.py and reads the same
story-6-17 / story-6-12 / story-7-1 constants). Footprint numbers come from
story-7-4-review.footprint.json ('base' = main, 'branch' = the story
branches, same checkout path). The worked-example values are the tests' own
literals (asserted below against the test source at the blockchain head);
the step (3) boundary table is recomputed with a port of the code's
`anchor_outside` / `utxo_outside` and checked against the test's
expectations. Two values of Example C (which FR33 draws evicted which
filler) and the pool listings of Examples B and D were observed by running
the named tests with a print added, in a scratch copy outside the
repositories; the tests themselves assert only the counts and flags.
Run: python3 -I story-7-4-review.gen.py
"""
import ast, difflib, json, re, subprocess

WS = __file__.rsplit("/", 1)[0]
BC = WS + "/moonblokz-blockchain"
MP = WS + "/moonblokz-mempool"
KB = WS + "/moonblokz-info"
OUT = WS + "/story-7-4-review.html"
FPJ = WS + "/story-7-4-review.footprint.json"
STORY = WS + "/_bmad-output/implementation-artifacts/7-4-mempool-drive-add-on-accept-chain-change-reconciliation.md"
BR = "story-7-4-mempool-drive"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo] + list(args), text=True)


def short(repo, ref):
    return git(repo, "rev-parse", "--short", ref).strip()


REPOS = (BC, MP)
# The story's baselines (story file, "Baselines"): the diff runs from them, not from a moving main.
BASE = {BC: "a353036", MP: "a49bf40"}
HEAD = {BC: "7ebe2ff", MP: "48ccb59"}
SCOPE = {BC: ("src",), MP: ("src",)}
NAME = {BC: "moonblokz-blockchain", MP: "moonblokz-mempool"}
SHORTN = {BC: "blockchain", MP: "mempool"}
PRN = {BC: "#50", MP: "#7"}
# The code-review fix commits on top of the dev-story heads: the "Code review" section diffs HEAD..CR_HEAD; every other
# diff section stays on BASE..HEAD (7.3's pattern). The algorithms, the examples and the tests are read at CR_HEAD.
CR_HEAD = {BC: "8931a65", MP: "6b35ac8"}
for r in REPOS:
    assert short(r, BASE[r]) == BASE[r] and short(r, HEAD[r]) == HEAD[r], r
    assert git(r, "merge-base", "--is-ancestor", BASE[r], HEAD[r]) == "", r
    assert short(r, CR_HEAD[r] + "^") == HEAD[r], r                 # one review commit per repository
    assert short(r, BR) == CR_HEAD[r], (r, short(r, BR))           # the branch has not moved since this page was built


def show(repo, ref, path):
    try:
        return subprocess.check_output(["git", "-C", repo, "show", "%s:%s" % (ref, path)], text=True,
                                       stderr=subprocess.DEVNULL).split("\n")
    except subprocess.CalledProcessError:
        return []


def src(repo, path):
    return "\n".join(show(repo, HEAD[repo], path))


def src_cr(repo, path):
    return "\n".join(show(repo, CR_HEAD[repo], path))


# --------------------------------------------------------------------------- shared helpers (verbatim from story-7-3-review.gen.py lines 85-469, which took them from story-7-7-review.gen.py and story-7-2-review.gen.py, lines 84-342)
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


# --------------------------------------------------------------------------- scaffolding: CSS / JS (verbatim from story-7-3-review.gen.py lines 85-469, which took them from story-7-7-review.gen.py and story-7-2-review.gen.py, lines 344-382)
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

# --------------------------------------------------------------------------- diff budget (verbatim from story-7-3-review.gen.py lines 85-469, which took them from story-7-7-review.gen.py and story-7-2-review.gen.py, lines 396-436)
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



# --------------------------------------------------------------------------- diagram helpers (verbatim from story-7-3-review.gen.py lines 85-469, which took them from story-7-7-review.gen.py and story-7-2-review.gen.py, lines 870-886)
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


# --------------------------------------------------------------------------- procedure helpers (verbatim from story-7-3-review.gen.py lines 85-469, which took them from story-7-7-review.gen.py and story-7-2-review.gen.py, lines 1421-1432)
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
assert {SHORTN[r]: len(SRC[r]) for r in REPOS} == {"blockchain": 10, "mempool": 1}, {SHORTN[r]: len(SRC[r]) for r in REPOS}
for r in REPOS:                                     # nothing outside src/ moved (no manifest change)
    rest = [p for _, _, p in numstat(r, BASE[r], HEAD[r]) if not p.startswith(SCOPE[r])]
    assert rest == [], (SHORTN[r], rest)
B = budget()
assert B["tot"] == ADD, (B, ADD)

COMMITS = []
for repo in REPOS:
    COMMITS += [(SHORTN[repo], c.split(" ", 1)) for c in
                git(repo, "log", "--reverse", "--format=%h %s", "%s..%s" % (BASE[repo], HEAD[repo])).strip().split("\n")]
KB_COMMITS = [("info", c.split(" ", 1)) for c in git(KB, "log", "--reverse", "--format=%h %s", "main..%s" % BR).strip().split("\n")]
NS_KB = numstat(KB, "main", BR)

TC = {r: (count_tests(r, BASE[r]), count_tests(r, CR_HEAD[r])) for r in REPOS}
# Static #[test] counts at main and at the review heads (every scheme's cfg arms counted once).
assert TC[BC] == (673, 689) and TC[MP] == (37, 43), {SHORTN[r]: v for r, v in TC.items()}
# Runs per scheme after the code review: blockchain 673 -> 689 (story Completion Notes, "Code review fixes");
# mempool 34 -> 40 (measured for this page's first version on archives of both heads; corrected in the story and
# PR #7 by the review's P9). The review changed no mempool test count.
RUNS = {BC: (673, 689), MP: (34, 40)}


def _prod_text(repo, ref, path):
    lines = show(repo, ref, path)
    t = next((i for i, l in enumerate(lines) if l.startswith("mod tests")), len(lines))
    return "\n".join(lines[:t])


NUNSAFE = sum(_prod_text(r, CR_HEAD[r], p).count("unsafe {") - _prod_text(r, BASE[r], p).count("unsafe {")
              for r in REPOS for _, _, p in SRC[r] if p.endswith(".rs") and "/tests/" not in p)
assert NUNSAFE == 0, NUNSAFE

# --------------------------------------------------------------------------- sources at the review heads (the code as merged)
_MD = src_cr(BC, "src/api/mempool_drive.rs")
_STEP = src_cr(BC, "src/api/step.rs")
_SW = src_cr(BC, "src/api/switch.rs")
_FWD = src_cr(BC, "src/api/forward.rs")
_TI = src_cr(BC, "src/api/transaction_intake.rs")
_DUP = src_cr(BC, "src/api/duplicate.rs")
_ADM = src_cr(BC, "src/api/admission.rs")
_ACQ = src_cr(BC, "src/api/acquisition.rs")
_MPL = src_cr(MP, "src/lib.rs")
_T = src_cr(BC, "src/api/tests/mempool_drive.rs")
# The review commit touched only these production files (and the two test files).
assert [p for _, _, p in numstat(BC, HEAD[BC], CR_HEAD[BC], "src")] == ["src/api/mempool_drive.rs", "src/api/switch.rs", "src/api/tests/mempool_drive.rs"]
assert [p for _, _, p in numstat(MP, HEAD[MP], CR_HEAD[MP], "src")] == ["src/lib.rs"]
_OLD_STEP = "\n".join(show(BC, BASE[BC], "src/api/step.rs"))
_OLD_MPL = "\n".join(show(MP, BASE[MP], "src/lib.rs"))


def in_order(text, start, keys):
    body = text[text.index(start):]
    pos = [body.index(k) for k in keys]
    assert pos == sorted(pos), (start, pos)


def fn_text(text, start):
    """The text of the method or function opening with `start` up to its closing brace at the same indent."""
    i = text.index(start)
    ind = re.search(r"([ ]*)[^\n]*$", text[:i]).group(1)
    return text[i:text.index("\n" + ind + "}\n", i)]


# Step (2): at the end of commit_block, after bit 6 and the run update.
in_order(_STEP, "    pub(super) fn commit_block(", ["VoteRun::Faulted => {", "self.blocks.mark_signatures_accepted(idx);",
                                                   "self.active_open_run = run_after(self.active_open_run, view);",
                                                   "self.confirm_in_mempool(view);", "Ok(())\n    }"])
in_order(_MD, "    pub(super) fn confirm_in_mempool(", ["let Some(txs) = view.transactions() else {",
                                                         ".remove_where(|entry| txs.iter().any(|tx| confirms(&tx, entry)));",
                                                         "if spends_utxo(&txs) {", ".defer_where(|entry| shares_utxo_input(entry, &txs));"])
in_order(_DUP, "pub(super) fn confirms(", ["(Some(x), Some(y)) => x.new_public_key() == y.new_public_key(),", "_ => same_key(included, entry),"])
in_order(_MD, "fn shares_utxo_input(", ["let Some(cx) = entry.as_complex() else {", "cx.inputs().filter_map(|input| input.as_utxo()).any(|mine| {",
                                        "theirs.block_sequence() == mine.block_sequence()", "&& theirs.output_index() == mine.output_index()"])
# Step (1): at the end of undo_committed_block, after every Err return and after invert_transactions.
_UCB = fn_text(_SW, "    fn undo_committed_block(")
in_order(_UCB, "    fn undo_committed_block(", ["return Err(());", "self.invert_transactions(&view, idx, usize::MAX);",
                                                "self.active_open_run = run_before(self.active_open_run, &view);",
                                                "self.readd_to_mempool(&view);", "Ok(view.creator())"])
assert _UCB.rindex("return Err(());") < _UCB.index("self.readd_to_mempool(&view);")
in_order(_MD, "    pub(super) fn readd_to_mempool(", ["self.mempool.clear_verified();", "let Some(txs) = view.transactions() else {",
                                                       "for tx in txs.iter() {", "if tx.as_complex().is_some_and(|cx| cx.input_count() == 0)\n                || self\n                    .mempool\n                    .entries_iter()\n                    .any(|entry| same_key(&entry, &tx))\n            {",
                                                       "let fee = transaction_fee(&tx, false);", "let _ = self.mempool.try_add(tx, fee, true, false);"])
# Step (3): the rule and its three call sites.
in_order(_MD, "    pub(super) fn expire_mempool(", ["self.active_chain_length(),", ".get(self.active_chain_head_idx)",
                                                     "let s = h.saturating_add(1);", "self.mempool.remove_where(|entry| expired(entry, s, w));"])
in_order(_MD, "pub(super) fn expired(", ["return anchor_outside(nt.anchor_sequence(), s, w);", "return anchor_outside(reg.anchor_sequence(), s, w);",
                                         ".is_some_and(|bi| anchor_outside(bi.anchor_sequence(), s, w))", ".is_some_and(|ui| utxo_outside(ui.block_sequence(), s, w))"])
assert "pub(super) fn anchor_outside(anchor: u32, seq: u32, w: u32) -> bool {\n    anchor < seq.saturating_sub(w)\n}" in _STEP
assert "pub(super) fn utxo_outside(block_sequence: u32, seq: u32, w: u32) -> bool {\n    seq.saturating_sub(block_sequence) >= w\n}" in _STEP
in_order(_FWD, "    pub(super) fn promote_head_extension(", ["self.active_chain_head_idx = idx;", "self.advance_snake_chain_tail()",
                                                             "self.reclaim_out_of_bound(", "self.expire_mempool();"])
_CS = fn_text(_SW, "    fn commit_switch(")
assert _CS.index("self.expire_mempool();") < _CS.index("self.chain_heads.recompute_all_caches(&self.blocks);") < _CS.index("return;")
_RO = fn_text(_SW, "    fn restore_original(")
in_order(_RO, "    fn restore_original(", ["return self.stop_restore(offender);", "self.promote_replayed(next, value, creator);",
                                            "self.active_branch_value = old_value;", "self.expire_mempool();", "self.delete_offender(block, Some(parent_value));",
                                            "None => SwitchOutcome::Kept,"])
assert _RO.rindex("return self.stop_restore(offender);") < _RO.index("self.expire_mempool();")
assert _MD.count("self.expire_mempool()") == 0 and (_FWD.count("self.expire_mempool();"), _SW.count("self.expire_mempool();")) == (1, 2)
assert "self.expire_mempool" not in _STEP                                        # D4 (c): not in commit_block
# The forward walk promotes with promote_replayed (no expiry); only promote_head_extension expires per block.
assert "self.expire_mempool" not in fn_text(_SW, "    pub(super) fn promote_replayed(")
# Who reaches the step pair: commit_block from admission, apply_stored_child (stored children, switch forward walk,
# restore re-apply) and the FR3 pass; undo_committed_block only through undo_active_head (switch backward, restore).
assert "match self.commit_block(block, idx, derivation) {" in _ADM and ".and_then(|derivation| self.commit_block(&view, idx, derivation));" in _ACQ
assert "} => match self.commit_block(&view, child, derivation) {" in _FWD
assert _SW.count("self.undo_active_head()") == 2 and "let creator = self.undo_committed_block(" in _SW
# DEC-315: clear() in reenter_collecting, beside the other resets.
in_order(_SW, "    pub(super) fn reenter_collecting(", ["self.approval.clear();", "self.mempool.clear();", "self.active_open_run = NO_OPEN_RUN;",
                                                         "self.active_chain_head_idx = NONE_REF;"])
# The skip: one helper, every transaction-signature site; once per complex transaction.
in_order(_STEP, "    fn signatures_known_valid(", ["self.signatures_accepted(idx)",
                                                  "|| (idx != NONE_REF && self.is_ready() && self.mempool.verified_by_hash(&tx.hash()))"])
assert _STEP.count("&& !self.signatures_known_valid(tx, idx)") == 2 and _STEP.count("&& !signatures_known\n") == 2
assert "!self.signatures_accepted(idx)" not in _STEP and "!self.signatures_accepted(idx)" in _OLD_STEP
_AC = fn_text(_STEP, "    fn apply_complex(")
in_order(_AC, "    fn apply_complex(", ["let signatures_known = cx.input_count() != 0 && self.signatures_known_valid(tx, idx);",
                                         "for input in", "&& !signatures_known", "&& !signatures_known"])
assert "match self.mempool.try_add(tx, fee, is_deferred, !is_deferred) {" in _TI
assert "match self.apply_transaction(tx, NONE_REF, head, s, &projection, &mut derivation) {" in _TI   # intake's only NONE_REF call
assert len(re.findall(r"self\.apply_transaction\(", _STEP + _TI)) == 2
# The two rules now shared with the step; the seq != 0 guard gone (M3).
in_order(_STEP, "    pub(super) fn anchor_below_window(", ["self.active_chain_length()", ".is_some_and(|w| anchor_outside(anchor, seq, w))"])
assert "seq != 0\n            && self\n                .active_chain_length()\n                .is_some_and(|w| anchor < seq.saturating_sub(w))" in _OLD_STEP
in_order(_STEP, "    pub(super) fn locate_utxo_source(", ["if block_sequence >= consuming_seq {", "return Err(unresolvable);",
                                                         ".is_some_and(|w| utxo_outside(block_sequence, consuming_seq, w))"])
assert ".is_some_and(|w| consuming_seq - block_sequence >= w)" in _OLD_STEP
# The mempool crate.
in_order(_MPL, "    pub fn remove_where<F>(", ["for slot in 0..MAX_ENTRIES {", "if TransactionView::from_bytes(entry_bytes(self, entry)).is_some_and(|tx| pred(&tx)) {",
                                               "self.index[slot] = None;", "if removed > 0 {", "self.compact_after_removal();"])
in_order(_MPL, "    pub fn defer_where<F>(", ["if entry.is_deferred {\n                continue;", "entry.is_deferred = true;", "marked += 1;"])
assert "compact_after_removal" not in fn_text(_MPL, "    pub fn defer_where<F>(") and "is_verified" not in fn_text(_MPL, "    pub fn defer_where<F>(")
in_order(_MPL, "    pub fn clear(&mut self) {", ["self.compact_buffer[..self.byte_usage as usize].fill(0);", "*entry = None;",
                                                 "self.byte_usage = 0;", "self.entry_count = 0;"])
assert "prng" not in fn_text(_MPL, "    pub fn clear(&mut self) {") and "own_node_id" not in fn_text(_MPL, "    pub fn clear(&mut self) {")
in_order(_MPL, "    fn find_entry_by_hash(", ["let hash_crc32 = crc32_ieee(hash);", ".filter(|entry| entry.hash_crc32 == hash_crc32)",
                                              ".find(|entry| {", ".is_some_and(|tx| &tx.hash() == hash)"])
assert ".is_some_and(|entry| entry.is_verified)" in fn_text(_MPL, "    pub fn verified_by_hash(")
_TOPN = fn_text(_MPL, "    fn next(&mut self) -> Option<Self::Item> {\n        if self.remaining == 0 {")
in_order(_TOPN, "    fn next(", ["if self.remaining == 0 {", "if entry.is_deferred {", "if TransactionView::from_bytes(tx_bytes).is_none() {",
                                    "if let Some(last) = self.last", "&& !ranks_before(mempool, last, slot)",
                                    "if best_slot.is_none_or(|best| ranks_before(mempool, slot, best)) {", "self.last = Some(slot);", "self.remaining -= 1;"])
in_order(_MPL, "fn priority_precedes(", ["(candidate_entry.transaction_fee as u128) * (best_entry.length as u128)",
                                         "if candidate_entry.is_own != best_entry.is_own {", "if candidate_entry.hash_crc32 != best_entry.hash_crc32 {",
                                         "match candidate_bytes.cmp(best_bytes) {", "core::cmp::Ordering::Equal => candidate_slot < best_slot,"])
assert "yielded_bits: [u64; 4]," in _OLD_MPL and "yielded_bits" not in _MPL
assert "expiry_sequence" not in _MPL and "NO_EXPIRY_SEQUENCE" not in _MPL and "confirm_by_block_acceptance" not in _MPL
assert "fn try_add" in _MPL and "if self.contains(" not in fn_text(_MPL, "    pub fn try_add(")     # the crate does not deduplicate by hash

# --------------------------------------------------------------------------- tooltips
TIPS = [
    ("self.confirm_in_mempool(view);", "FR32 step (2) (DEC-365): the last line of commit_block, after the vote apply (the last fallible operation), after bit 6 - and after derive_block's verified-entry lookups, so a block's own entries count for its own derivation."),
    ("self.readd_to_mempool(&view);", "FR32 step (1) (DEC-365): the infallible tail of undo_committed_block, with the undone block's view (and its read buffer) still in scope - no second read (DEC-136)."),
    ("self.expire_mempool();", "FR32 step (3) (DEC-363 / DEC-365): s = head + 1, remove every entry the next block could not include for its window."),
    ("self.mempool.clear();", "DEC-315: the Ready -> Collecting re-entry empties the mempool, as FR59's restart does; the PRNG continues."),
    ("|| (idx != NONE_REF && self.is_ready() && self.mempool.verified_by_hash(&tx.hash()))", "DEC-364: a verified entry with these exact bytes - only in a Ready Tier-3 derivation of a slotted block. Both guards are verdict-redundant (mutants M5 / M6 equivalent, kept): intake never has the exact bytes in the pool at its dry-run, and the pool is empty outside Ready."),
    ("let signatures_known = cx.input_count() != 0 && self.signatures_known_valid(tx, idx);", "One lookup (one SHA-256) per complex transaction, before the input loop - even when no input signature will be checked. A zero-input carry-forward never hashes."),
    ("&& !self.signatures_known_valid(tx, idx)", "Replaces the bare bit-6 guard: the transfer's / registration's signature is skipped under bit 6 or a verified entry (DEC-364)."),
    ("&& !signatures_known", "Every balance-input and UTXO-input signature reads the one per-transaction answer."),
    ("anchor < seq.saturating_sub(w)", "DEC-174: anchor < max(0, seq - W). At seq = 0 the bound is 0 and no u32 lies below it - so the old `seq != 0` guard was dead (mutant M3, removed)."),
    ("seq.saturating_sub(block_sequence) >= w", "DEC-196: distance >= W is too old. Saturating: a reference at or above seq never expires (step (3)); the step's caller has refused it already."),
    (".is_some_and(|w| anchor_outside(anchor, seq, w))", "The `seq != 0 &&` guard is gone: an exact equivalence (0.saturating_sub(w) = 0)."),
    (".is_some_and(|w| utxo_outside(block_sequence, consuming_seq, w))", "Was `consuming_seq - block_sequence >= w`; the line above returns for block_sequence >= consuming_seq, so the saturation never acts here."),
    ("(Some(x), Some(y)) => x.new_public_key() == y.new_public_key(),", "DEC-362: two registrations match by the new key alone, whichever sponsor (DEC-352's chain rule, not DEC-358's mempool key)."),
    (".remove_where(|entry| txs.iter().any(|tx| confirms(&tx, entry)));", "DEC-362: every entry - Deferred ones included - that one of the block's transactions confirms; one compaction."),
    (".defer_where(|entry| shares_utxo_input(entry, &txs));", "DEC-366: an ordinary entry spending a (block_sequence, output_index) the block spent becomes Deferred; its verified bit stays; nothing moves."),
    ("self.mempool.clear_verified();", "DEC-364: at every undo of the active head - also of a balance or other non-transaction block - before anything is re-added."),
    ("let _ = self.mempool.try_add(tx, fee, true, false);", "DEC-309: Deferred, unverified, through FR33 - an own transaction (Case 2) is always admitted and drains other nodes' entries; another node's may be refused, which is ignored (AC3)."),
    ("if tx.as_complex().is_some_and(|cx| cx.input_count() == 0) {", "A zero-input carry-forward is the block creator's own (FR51), never a submittable transaction (DEC-360): not re-added."),
    ("self.mempool.remove_where(|entry| expired(entry, s, w));", "The closure captures s and w by value, not self, so the mutable borrow of self.mempool is free (the reason anchor_outside / utxo_outside became free functions)."),
    ("theirs.block_sequence() == mine.block_sequence()", "The UTXO identity is (block_sequence, output_index), compared against every UTXO input of every transaction of the block."),
    ("match self.mempool.try_add(tx, fee, is_deferred, !is_deferred) {", "DEC-364: verified exactly when admitted Accepted - the dry-run returned Ok at NONE_REF on a complete projection; a Deferred entry, whatever the cause, is never verified."),
    ("if TransactionView::from_bytes(entry_bytes(self, entry)).is_some_and(|tx| pred(&tx)) {", "An entry whose bytes do not parse never matches: it is never removed, never marked, never expires. Unreachable - every entry entered as a parsed view."),
    ("self.compact_buffer[..self.byte_usage as usize].fill(0);", "Only the used prefix: compaction already zeroes every byte past byte_usage."),
    ("&& !ranks_before(mempool, last, slot)", "DEC-368: only the entries ranked strictly after the one yielded last remain - the order is total, so each eligible entry is yielded once."),
    ("if best_slot.is_none_or(|best| ranks_before(mempool, slot, best)) {", "The best of the remaining ones: a second priority comparison per slot (the old bitmap test was a bit read)."),
    ("self.last = Some(slot);", "One Option<usize> replaces the [u64; 4] bitmap (256 slots: index out of bounds from slot 256)."),
    (".any(|entry| same_key(&entry, &tx))", "DEC-370 (code review RD1): a transaction whose uniqueness key some entry - Deferred ones included - already holds is not re-added: 7.3's scan read fault can admit an on-chain transaction (or a same-key variant) Deferred."),
    (".is_some_and(|entry| entry.is_verified)", "The first entry whose CRC32 and full hash match; true only if its bit is set."),
]

# --------------------------------------------------------------------------- tags
ADD_T = ("add", "added", None)
MOD_T = ("mod", "modified", None)
DEL_T = ("mod", "removed", None)
T_S2 = ("fr", "FR32 step (2)", "DEC-362 (the Already-confirmed relation), DEC-366 (the competing UTXO variant Deferred), DEC-365 (the site).")
T_S1 = ("fr", "FR32 step (1)", "DEC-309 (Deferred, unverified re-add), DEC-364 (every bit clears), DEC-365 (the site).")
T_S3 = ("fr", "FR32 step (3)", "DEC-363 (the step's window rule for s = h + 1, no stored expiry), DEC-365 (once per completion).")
T_SKIP = ("fr", "verified skip", "DEC-364: set at Accepted, consulted in every Ready Tier-3 derivation of a slotted block, cleared at every undo and by clear().")
T_315 = ("fr", "DEC-315 clear", "The Ready -> Collecting re-entry empties the mempool.")
T_CRATE = ("fr", "crate surface", "FR30 / DEC-351: no key or window logic in the crate - predicates come from the blockchain.")
T_TOPN = ("fr", "TopNIter", "DEC-368: strict-successor iteration over the total priority order.")
T_D2 = ("fr", "IndexEntry 24 B", "DEC-363: expiry_sequence removed; DEC-364's bool fits the freed padding (32 -> 24 B, -1 024 B).")
E = ""

# --------------------------------------------------------------------------- per-unit cards
UNITS = [
    # (repo, path, key, title, tags, what, why, scrutiny, collapse, mode, keep_docs)
    (BC, "src/api/mempool_drive.rs", "confirm_in_mempool", "confirm_in_mempool", [ADD_T, T_S2],
     "Step (2): <code>remove_where</code> by <code>confirms</code> against every transaction of the block, then &#x2014; only for a block with a UTXO input &#x2014; <code>defer_where</code> by <code>shares_utxo_input</code>.",
     "The last line of <code>commit_block</code>: the direct extension, stored children, the switch&#x2019;s forward walk, the restore&#x2019;s re-apply, the FR3 pass (empty pool).", E, False, "add", False),
    (BC, "src/api/mempool_drive.rs", "readd_to_mempool", "readd_to_mempool", [ADD_T, T_S1, T_SKIP],
     "Step (1): <code>clear_verified</code>, then every transaction but a zero-input carry-forward through <code>try_add(tx, fee, true, false)</code>; the FR33 result is dropped.",
     "The last line before <code>Ok</code> in <code>undo_committed_block</code>: the switch&#x2019;s backward walk and the restore&#x2019;s undo.",
     scrut("warn", "&#x25B2;", "FR33 at re-add is the full policy.", "An own transaction (<code>own_node_id</code>) takes Case 2 and is always admitted, draining other nodes&#x2019; entries &#x2014; ordinary ones too; another node&#x2019;s may be refused. The block order is AC3&#x2019;s; across blocks the walk&#x2019;s top-down order decides who arrives first (panel). "
           "The code review added a held-key skip before <code>try_add</code> (DEC-370; the Code review section)."),
     False, "add", False),
    (BC, "src/api/mempool_drive.rs", "expire_mempool", "expire_mempool", [ADD_T, T_S3],
     "Step (3): <i>s</i> = head + 1 with the held W; <code>remove_where</code> by <code>expired(entry, s, w)</code>. Nothing without a configuration or a head.",
     "<code>promote_head_extension</code> (per promoted block), <code>commit_switch</code> (first), <code>restore_original</code>&#x2019;s success end.", E, False, "add", False),
    (BC, "src/api/mempool_drive.rs", "expired", "expired", [ADD_T, T_S3],
     "DEC-363: any anchor &lt; max(0, <i>s</i> &#x2212; W) &#x2014; a transfer&#x2019;s, a registration&#x2019;s, each balance input&#x2019;s &#x2014; or any UTXO input with <i>s</i> &#x2212; <i>bs</i> &#x2265; W.",
     "The step (3) predicate; a free function so the closure does not borrow <code>self</code>.", E, False, "add", True),
    (BC, "src/api/mempool_drive.rs", "shares_utxo_input", "shares_utxo_input", [ADD_T, T_S2],
     "DEC-366: the entry is complex and one of its UTXO inputs names a <code>(block_sequence, output_index)</code> one of the block&#x2019;s transactions spends.", "<code>confirm_in_mempool</code>&#x2019;s marking.", E, False, "add", False),
    (BC, "src/api/mempool_drive.rs", "spends_utxo", "spends_utxo", [ADD_T, T_S2],
     "Whether any transaction of the block has a UTXO input (the marking pass is skipped otherwise).", "<code>confirm_in_mempool</code>.", E, False, "add", False),
    (BC, "src/api/duplicate.rs", "confirms", "confirms", [ADD_T, T_S2],
     "DEC-362: <code>same_key</code>, except two registrations match by <code>new_public_key</code> alone, whichever sponsor.", "Step (2)&#x2019;s removal predicate, beside <code>same_key</code>.", E, False, "add", False),
    (BC, "src/api/step.rs", "commit_block", "commit_block", [MOD_T, T_S2], "One line at the end: <code>self.confirm_in_mempool(view)</code>.",
     "The infallible-after-vote tail of the per-block step.", E, True, "diff", False),
    (BC, "src/api/step.rs", "anchor_outside", "anchor_outside", [ADD_T, T_S3], "<code>anchor &lt; seq.saturating_sub(w)</code>: the DEC-174 bound as a free function.",
     "<code>anchor_below_window</code> and step (3).", E, False, "add", True),
    (BC, "src/api/step.rs", "utxo_outside", "utxo_outside", [ADD_T, T_S3], "<code>seq.saturating_sub(block_sequence) &gt;= w</code>: the DEC-196 distance as a free function.",
     "<code>locate_utxo_source</code> and step (3).", E, False, "add", True),
    (BC, "src/api/step.rs", "anchor_below_window", "anchor_below_window", [MOD_T, T_S3], "Calls <code>anchor_outside</code>; the <code>seq != 0</code> guard is dropped (mutant M3: equivalent).",
     "Every anchor in the step.", E, False, "diff", False),
    (BC, "src/api/step.rs", "locate_utxo_source", "locate_utxo_source", [MOD_T, T_S3], "The distance through <code>utxo_outside</code>.", "Every UTXO input in the step and Tier 2.", E, False, "diff", False),
    (BC, "src/api/step.rs", "signatures_known_valid", "signatures_known_valid", [ADD_T, T_SKIP],
     "Bit 6, or &#x2014; with a slot, in Ready &#x2014; a verified mempool entry with the transaction&#x2019;s full hash.", "Every transaction-signature site of the step.",
     scrut("risk", "&#x26A0;", "Consensus-relevant: the one place the mempool reaches a verdict.", "The skip is sound only if every set bit names a verification against keys on the ancestry of every block derived later. "
           "Check the three halves: set only at Accepted (intake&#x2019;s dry-run verified every signature at the head), cleared at <b>every</b> undo of the head (so no bit survives onto another branch), "
           "and consulted only in Tier-3 derivations that extend the head (no other <code>apply_transaction</code> caller has a slot). A forward-only walk keeps the bits, correctly."),
     False, "add", False),
    (BC, "src/api/step.rs", "apply_transaction", "apply_transaction", [MOD_T, T_SKIP], "The transfer&#x2019;s and the registration&#x2019;s <code>!signatures_accepted(idx)</code> become <code>!signatures_known_valid(tx, idx)</code>.",
     "Per transaction of every block.", E, True, "diff", False),
    (BC, "src/api/step.rs", "apply_complex", "apply_complex", [MOD_T, T_SKIP], "One <code>signatures_known</code> per transaction, read at every balance-input and UTXO-input signature.",
     "The complex arm.", E, True, "diff", False),
    (BC, "src/api/switch.rs", "undo_committed_block", "undo_committed_block", [MOD_T, T_S1], "One line before <code>Ok</code>: <code>self.readd_to_mempool(&amp;view)</code>.",
     "The exact inverse of the step, reached only through <code>undo_active_head</code>.", E, True, "diff", False),
    (BC, "src/api/switch.rs", "commit_switch", "commit_switch", [MOD_T, T_S3], "<code>self.expire_mempool()</code> first; the doc says why.", "Once per completed switch.", E, True, "diff", True),
    (BC, "src/api/switch.rs", "restore_original", "restore_original", [MOD_T, T_S3], "<code>self.expire_mempool()</code> after the value is restored, before the offender is deleted; not on <code>stop_restore</code>.",
     "A failed walk&#x2019;s restore.", E, True, "diff", False),
    (BC, "src/api/switch.rs", "reenter_collecting", "reenter_collecting", [MOD_T, T_315], "<code>self.mempool.clear()</code> beside <code>approval.clear()</code>.", "DEC-205 re-entry.", E, True, "diff", False),
    (BC, "src/api/switch.rs", "switch_toward", "switch_toward", [MOD_T, T_S1, T_S2], "Doc and comments only: the &#x201C;Story 7.4 wires &#x2026;&#x201D; notes now describe what is built.", "The walk.", E, True, "diff", True),
    (BC, "src/api/forward.rs", "promote_head_extension", "promote_head_extension", [MOD_T, T_S3], "<code>self.expire_mempool()</code> at the end, per promoted block.",
     "Trigger A: the direct extension and every stored child.", E, False, "diff", False),
    (BC, "src/api/transaction_intake.rs", "classify_and_admit", "classify_and_admit", [MOD_T, T_SKIP], "<code>try_add(tx, fee, is_deferred, !is_deferred)</code>.", "FR14 admission.", E, False, "diff", False),
    (MP, "src/lib.rs", "remove_where", "remove_where", [ADD_T, T_CRATE], "Every entry, Deferred included, whose view <code>pred</code> accepts goes; one <code>compact_after_removal</code> when anything went; the count.",
     "Steps (2) and (3).", E, False, "add", False),
    (MP, "src/lib.rs", "defer_where", "defer_where", [ADD_T, T_CRATE], "Every ordinary entry <code>pred</code> accepts becomes Deferred; no compaction; the verified bit untouched; the count.",
     "Step (2)&#x2019;s DEC-366 marking.", E, False, "add", False),
    (MP, "src/lib.rs", "clear", "clear", [ADD_T, T_315], "Used prefix zeroed, every slot <code>None</code>, the counters 0; <code>prng</code> and <code>own_node_id</code> untouched.", "<code>reenter_collecting</code>.", E, False, "add", False),
    (MP, "src/lib.rs", "verified_by_hash", "verified_by_hash", [ADD_T, T_SKIP], "<code>find_entry_by_hash(hash)</code> and its bit.", "<code>signatures_known_valid</code>.", E, False, "add", False),
    (MP, "src/lib.rs", "clear_verified", "clear_verified", [ADD_T, T_SKIP], "Every entry&#x2019;s bit false.", "Step (1).", E, False, "add", False),
    (MP, "src/lib.rs", "find_entry_by_hash", "find_entry_by_hash", [ADD_T, T_SKIP], "The one hash scan: CRC32 prefilter, full canonical hash, first match.", "<code>find_by_hash</code> (so <code>contains</code>, <code>get_by_hash</code>) and <code>verified_by_hash</code>.", E, False, "add", False),
    (MP, "src/lib.rs", "find_by_hash", "find_by_hash", [MOD_T, T_SKIP], "Now maps <code>find_entry_by_hash</code> to the entry&#x2019;s bytes.", "<code>contains</code>, <code>get_by_hash</code>.", E, False, "diff", False),
    (MP, "src/lib.rs", "try_add", "try_add", [MOD_T, T_SKIP], "A fourth parameter, <code>is_verified</code>, passed to every insert path.", "Intake and step (1).", E, True, "diff", False),
    (MP, "src/lib.rs", "insert_tx", "insert_tx", [MOD_T, T_D2, T_SKIP], "Writes <code>is_verified</code>; no <code>expiry_sequence</code>.", "Every admission.", E, True, "diff", False),
    (MP, "src/lib.rs", "evict_for_non_own_arriving", "evict_for_non_own_arriving", [MOD_T, T_SKIP], "Forwards <code>is_verified</code>.", "FR33 Case 1.", E, True, "diff", False),
    (MP, "src/lib.rs", "evict_for_own_arriving", "evict_for_own_arriving", [MOD_T, T_SKIP], "Forwards <code>is_verified</code>.", "FR33 Case 2.", E, True, "diff", False),
    (MP, "src/lib.rs", "top_n_for_exchange", "top_n_for_exchange", [MOD_T, T_TOPN], "Starts the iterator with <code>last: None</code>.", "FR43 exchange, FR45 assembly (Epic 8 / 10.4).", E, True, "diff", False),
    (MP, "src/lib.rs", "next'", "TopNIter::next", [MOD_T, T_TOPN], "Strict successor: only entries ranked after <code>last</code>, the best of them; <code>last</code> moves.", "Each <code>top_n</code> step.", E, False, "diff", False),
    (MP, "src/lib.rs", "ranks_before", "ranks_before", [ADD_T, T_TOPN], "<code>priority_precedes</code> for two occupied slots.", "<code>TopNIter::next</code>.", E, False, "add", False),
    (MP, "src/lib.rs", "confirm_by_block_acceptance", "confirm_by_block_acceptance", [DEL_T, T_CRATE], "Removed: byte-equality removal (DEC-309 rejected it); its compaction tests moved to <code>remove_where</code>.", "No caller outside the crate&#x2019;s tests.", E, False, "del", False),
    (MP, "src/lib.rs", "transaction_expiry_sequence", "transaction_expiry_sequence", [DEL_T, T_D2], "Removed with the stored field it computed (DEC-363).", "Was written by <code>insert_tx</code>, never read.", E, False, "del", False),
    (MP, "src/lib.rs", "is_yielded", "TopNIter::is_yielded / mark_yielded", [DEL_T, T_TOPN], "Removed with the bitmap.", "The old iterator.", E, False, "del", False),
]


def unit_cards(repo, path):
    old_u, new_u = fn_units(show(repo, BASE[repo], path)), fn_units(show(repo, HEAD[repo], path))
    out = []
    for r, p, key, title, tags, what, why, sc, collapse, mode, kd in UNITS:
        if r != repo or p != path:
            continue
        if mode == "add":
            assert key not in old_u, key
            (s, n), o, kind, ref = new_u[key], [], "added", HEAD[repo]
        elif mode == "diff":
            (s, n), o, kind, ref = new_u[key], old_u[key][1], "modified", HEAD[repo]
        else:
            assert key not in new_u, key
            s, o = old_u[key]
            n, kind, ref = [], "removed", BASE[repo]
            if key == "is_yielded":
                s2, o2 = old_u["mark_yielded"]
                o = o + [""] + o2
        assert o != n, key
        seq = diff_seq(o, n)
        a, d = counts(seq)
        out.append(card("%s &#xB7; +%d &#x2212;%d" % (kind, a, d), title, tags, what, why, [], render_seq(seq, collapse, keep_docs=kd),
                        "%s:%d (at %s) &#xB7; whole item%s, %s &#x2192; %s" % (path, s + 1, ref, ", unchanged runs collapsed" if collapse else "",
                                                                          BASE[repo], HEAD[repo]), sc))
    return "".join(out)


def prod(repo, path, *subs, ref=None):
    lines = show(repo, ref or HEAD[repo], path)
    t = next((i + 1 for i, l in enumerate(lines) if l.startswith("mod tests")), 10 ** 9)

    def pred(h):
        st = int(re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", h).group(1))
        return st < t and any(x in h for x in subs)
    return pred


def doc_card(repo, path, title, tags, what, why):
    """The new file's module doc and imports, whole (the file is new, so a hunk would be the whole file)."""
    lines = show(repo, HEAD[repo], path)
    e = next(i for i, l in enumerate(lines) if l.startswith("use moonblokz_chain_types"))
    seq = [("add", l) for l in lines[:e + 1]]
    return card("added &#xB7; +%d &#x2212;0" % len(seq), title, tags, what, why, [], render_seq(seq, keep_docs=True),
                "%s:1 &#xB7; module doc and imports, %s &#x2192; %s" % (path, BASE[repo], HEAD[repo]))


EXTRA = {
    (BC, "src/api/mempool_drive.rs"): [
        doc_card(BC, "src/api/mempool_drive.rs", "mempool_drive.rs: module doc", [ADD_T, T_S1, T_S2, T_S3],
                 "The three mutations, their sites and the no-journal rule, in the module that holds them.", "New module (<code>mod mempool_drive;</code> in <code>api/mod.rs</code>).")],
    (BC, "src/api/mod.rs"): [
        hunk_card(BC, "src/api/mod.rs", "modified", "mod.rs: mod mempool_drive", [MOD_T], "The new child module.", "Module list.", prod(BC, "src/api/mod.rs", "mod mempool_drive;"))],
    (MP, "src/lib.rs"): [
        hunk_card(MP, "src/lib.rs", "modified", "IndexEntry: expiry_sequence out, is_verified in", [MOD_T, T_D2, T_SKIP],
                  "26 B of fields padded to 32 &#x2192; 4 + 4 + 4 + 8 + 3 bools = 23 B in 24 (<code>index_entry_is_24_bytes</code>); the stale <code>dead_code</code> allows go.",
                  "The index&#x2019;s per-slot record: 128 &#xD7; 8 B = &#x2212;1&#xA0;024&#xA0;B static RAM.",
                  prod(MP, "src/lib.rs", "is_verified: bool,\n     is_own: bool,", "expiry_sequence: u32,\n     is_deferred: bool,", "-    expiry_sequence: u32,")),
        hunk_card(MP, "src/lib.rs", "modified", "crate header, NO_EXPIRY_SEQUENCE, the Mempool allow", [MOD_T, T_CRATE, T_D2],
                  "The storage-contract field list and the story scope; <code>NO_EXPIRY_SEQUENCE</code> (no outside user) and the <code>BlockView</code> import removed; the struct&#x2019;s stale allow dropped.",
                  "Docs and dead items.", prod(MP, "src/lib.rs", "//!   `(start, length, hash_crc32", "pub const NO_EXPIRY_SEQUENCE", "#[allow(dead_code)] // prng consumed")),
        hunk_card(MP, "src/lib.rs", "modified", "struct TopNIter and its doc", [MOD_T, T_TOPN], "<code>yielded_bits: [u64; 4]</code> &#x2192; <code>last: Option&lt;usize&gt;</code>; the doc states the strict-successor rule.",
                  "The FR45-order iterator.", prod(MP, "src/lib.rs", "pub struct TopNIter")),
    ],
}

FILES = [
    ("f-drive", BC, "src/api/mempool_drive.rs", "blockchain src/api/mempool_drive.rs", "New: the three FR32 mutations and their predicates."),
    ("f-dup", BC, "src/api/duplicate.rs", "blockchain src/api/duplicate.rs", "The Already-confirmed relation, beside <code>same_key</code>."),
    ("f-step", BC, "src/api/step.rs", "blockchain src/api/step.rs", "Step (2)&#x2019;s site, the shared window rules, the skip."),
    ("f-switch", BC, "src/api/switch.rs", "blockchain src/api/switch.rs", "Step (1)&#x2019;s site, step (3) at the commit and the restore, DEC-315."),
    ("f-fwd", BC, "src/api/forward.rs", "blockchain src/api/forward.rs", "Step (3) per promoted block."),
    ("f-intake", BC, "src/api/transaction_intake.rs", "blockchain src/api/transaction_intake.rs", "The verified bit at admission."),
    ("f-mod", BC, "src/api/mod.rs", "blockchain src/api/mod.rs", "The module."),
    ("f-mp", MP, "src/lib.rs", "mempool src/lib.rs", "The crate surfaces, the 24 B entry, <code>TopNIter</code>."),
]


def is_test_path(p):
    return "/tests/" in p


_covered = {(r, p) for _, r, p, _, _ in FILES}
for _r in REPOS:
    for _, _, _p in SRC[_r]:
        assert (_r, _p) in _covered or is_test_path(_p), _p


def ns(repo, path):
    a, d = next((x, y) for x, y, p in NS[repo] if p == path)
    return "+%d &#x2212;%d" % (a, d)


def files_html():
    return "".join('<section class="filesec" id="%s"><div class="fh"><h3>%s</h3><span class="badge">%s</span><p>%s</p></div>%s</section>'
                   % (fid, title, ns(repo, path), role, unit_cards(repo, path) + "".join(EXTRA.get((repo, path), [])))
                   for fid, repo, path, title, role in FILES)


TESTFILE_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>'
                        % (SHORTN[r], p, a, d) for r in REPOS for a, d, p in SRC[r] if is_test_path(p))
KB_ROWS = "".join('<tr><td>info</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (p, a, d) for a, d, p in NS_KB)
COMMIT_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td>%s</td></tr>' % (r, h, esc(s)) for r, (h, s) in COMMITS + KB_COMMITS)
SIDE_FILES = "".join('<li><a href="#%s">%s</a></li>' % (fid, t) for fid, _, _, t, _ in FILES)
RANGES = " &#xB7; ".join("%s %s &#x2192; %s (PR %s)" % (SHORTN[r], BASE[r], HEAD[r], PRN[r]) for r in REPOS)
seg = lambda k: 100.0 * B[k] / B["tot"]

# --------------------------------------------------------------------------- footprint
FP = json.load(open(FPJ, encoding="utf-8"))
SCHEMES = ("schnorr", "bls-min-sig", "bls-min-pk")
FPB = {s: FP[s]["base"] for s in SCHEMES}
FPA = {s: FP[s]["branch"] for s in SCHEMES}
for s in SCHEMES:
    assert FPB[s]["scheme"] == FPA[s]["scheme"] == s
    assert FPA[s]["budget"]["stack_ok"] and FPA[s]["budget"]["margin"] >= 0, s
_d = lambda f: [f(FPA[s]) - f(FPB[s]) for s in SCHEMES]
assert _d(lambda x: x["node"]["ram_static"]) == [-1024] * 3                    # AC9: the mempool 24 304 -> 23 280 B
assert _d(lambda x: x["node"]["chain_pool"]) == [-1024] * 3
# Re-measured after the code review (Completion Notes; dev-story: +2 804 / +2 744 / +2 744 B, blockchain +2 828 / +2 908 / +2 780 B).
assert _d(lambda x: x["node"]["flash"]) == [2824, 2764, 2788]
assert _d(lambda x: x["blockchain"]["flash"]) == [2860, 2948, 2832]
assert _d(lambda x: x["node"]["peak"]) == [0, 0, 0]
assert _d(lambda x: x["budget"]["margin"]) == [1024] * 3
assert [FPA[s]["budget"]["margin"] for s in SCHEMES] == [21032, 22228, 21014]
assert [FPA[s]["budget"]["max_nodes_fit"] for s in SCHEMES] == [1436, 451, 524]
FLASH_D = _d(lambda x: x["node"]["flash"])

FP_ROWS = [
    ("Binary size (node flash)", lambda x: x["node"]["flash"], "lower", ""),
    ("blockchain flash (probe)", lambda x: x["blockchain"]["flash"], "lower", "sub"),
    ("Static RAM (<code>.data + .bss + .uninit</code>)", lambda x: x["node"]["ram_static"], "lower", ""),
    ("blockchain task <code>POOL</code> (<code>chain_pool</code>, the mempool inside)", lambda x: x["node"]["chain_pool"], "lower", "sub"),
    ("probe <code>SLOT</code> (the blockchain alone)", lambda x: x["blockchain"]["ram"], "lower", "sub"),
    ("Blockchain stack peak (node ELF, from the task poll)", lambda x: x["node"]["peak"], "lower", ""),
    ("blockchain task poll frame", lambda x: x["node"]["poll_frame"], "lower", "sub"),
    ("Core 0 main stack required (1.25 &#xD7; peak)", lambda x: x["budget"]["stack_required"], "lower", "sub"),
    ("Core 0 main stack available", lambda x: x["budget"]["main_stack_available"], "higher", "sub"),
    ("264&#xA0;KB margin", lambda x: x["budget"]["margin"], "higher", ""),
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
        cells = "".join(fp_cell(f(FPB[s]), f(FPA[s]), better, "" if "fits" in label else "B") for s in SCHEMES)
        out.append('<tr%s><td>%s</td>%s</tr>' % (' class="%s"' % cls if cls else "", label, cells))
    return "".join(out)


FPSUB = "".join('<th class="num grp">before</th><th class="num">after</th><th class="num">change</th>' for _ in SCHEMES)

# --------------------------------------------------------------------------- at a glance
def glance():
    a = lane("A &#xB7; Head extension (Trigger A)", "a judged block on the head, or a stored child", ["blockchain", "mempool"],
             nd("old", "Callers", "<code>receive_block</code> &#x2192; admission; <code>drive_forward_extension</code> &#x2192; <code>apply_stored_child</code>",
                "admission.rs: commit_block(block, idx, derivation) then promote_head_extension; forward.rs: apply_stored_child -> commit_block, then promote_head_extension per stored child.", "Stories 6.0 / 9.1"),
             nd("new", "derive_block &#xB7; the skip", "<code>signatures_known_valid(tx, idx)</code> per transaction",
                "Bit 6, or (idx != NONE_REF, Ready) the mempool holds these exact bytes verified: no verify_tx_signature / verify_balance_input / verify_input_signature for it. One hash per transaction.", "DEC-364"),
             nd("new", "commit_block tail &#xB7; step (2)", "<code>confirm_in_mempool(view)</code>",
                "remove_where(confirms) - transfers and balance-only by key, UTXO-bearing by bytes, registrations by new key alone (DEC-362); then, for a block with a UTXO input, defer_where(shares_utxo_input) (DEC-366).", "DEC-365"),
             nd("new", "promote_head_extension end &#xB7; step (3)", "<code>expire_mempool()</code>, per promoted block",
                "s = new head + 1: remove every entry with an anchor < s - W or a UTXO input s - bs >= W (DEC-363). The bound only rises, so per block = once at completion.", "DEC-365"),
             stk(nd("ok", "Head h&#x2032;", "pool reconciled", "Confirmed entries gone, competing UTXO variants Deferred, expired entries gone."),
                 nd("loc", "Verified bits", "kept", "No undo happened: every bit still names a verification on this ancestry.")))
    b = lane("B &#xB7; Switch (FR22)", "switch_toward: backward walk, forward walk, commit", ["blockchain", "mempool"],
             nd("old", "Pre-pass", "<code>switch_signature_prepass</code>", "Creator signatures only; no transaction signature, no mempool effect. An invalid creator -> Deleted, nothing walked.", "Story 6.4"),
             nd("new", "Backward &#xB7; step (1)", "<code>undo_active_head</code> &#x2192; <code>undo_committed_block</code> tail: <code>readd_to_mempool</code>",
                "Per undone block (head first): clear_verified (every entry), then each transaction but a carry-forward and but one whose key the pool already holds (DEC-370, code review) as try_add(tx, fee, Deferred, unverified); an FR33 refusal is ignored.", "DEC-309 / DEC-364 / DEC-370"),
             nd("new", "Forward &#xB7; step (2)", "<code>apply_stored_child</code> &#x2192; <code>commit_block</code> tail; <code>promote_replayed</code>",
                "Per replayed block: the same confirm_in_mempool; promote_replayed runs no expiry (D4 (c): a failing walk must not lose entries valid at the old head). After an undo no bit is set, so the skip never fires here; a forward-only walk keeps the bits.", "DEC-365"),
             nd("new", "commit_switch &#xB7; step (3)", "<code>expire_mempool()</code> first", "Reads only the new head, so it runs before the cache recompute, the tail advances and their unreachable early return.", "DEC-365"),
             stk(nd("ok", "Switched", "re-added Deferred, survivors ordinary", "DEC-367: surviving ordinary entries stay ordinary, unverified."),))
    c = lane("C &#xB7; Failed switch &#x2192; restore", "abort_switch / a failed undo -> restore_original", ["blockchain", "mempool"],
             nd("new", "Undo new blocks &#xB7; step (1)", "<code>undo_active_head</code>", "Each undone new-branch block re-adds its transactions as Deferred, a held key skipped (DEC-370); FR33 may evict or refuse.", "DEC-365"),
             nd("new", "Re-apply original &#xB7; step (2)", "<code>apply_stored_child</code> &#x2192; <code>commit_block</code>", "Each re-applied original block removes its transactions again (they were re-added by the backward walk).", "DEC-365"),
             nd("new", "Success end &#xB7; step (3)", "<code>expire_mempool()</code> before <code>delete_offender</code>", "At the original head's bound: the undone new blocks may have returned entries below it.", "DEC-365"),
             stk(nd("ok", "Kept / Deleted", "no journal", "FR33 evictions and same-key swaps during the walk stand; every verified bit is clear."),
                 nd("loc", "RestoreFailed", "<code>stop_restore</code> &#x2192; <code>reenter_collecting</code>: <code>clear()</code>", "No step (3) there: DEC-205's re-entry empties the pool.")))
    d = lane("D &#xB7; Intake and the verified bit", "set once, consulted at derivation, cleared at every undo", ["blockchain", "mempool"],
             nd("old", "classify_transaction", "FR14, 7.3", "Unchanged: the dry-run at h + 1 with idx = NONE_REF verifies every signature (bit 6 never skips there).", "Story 7.3"),
             nd("new", "Set", "<code>try_add(tx, fee, is_deferred, !is_deferred)</code>", "Verified exactly when AcceptedToMempool; Deferred (any cause) and re-added entries are not.", "DEC-364"),
             nd("new", "Consulted", "<code>verified_by_hash(&amp;tx.hash())</code>", "CRC32 prefilter, then the full hash; in Ready, with a slot; never at intake (NONE_REF), Tier 1 (PoP) or Tier 2.", "DEC-364"),
             nd("new", "Cleared", "<code>clear_verified</code> at every undo; <code>clear()</code>", "Undo of any head block (also a balance block); DEC-205 re-entry. defer_where keeps the bit.", "DEC-364 / DEC-315"),
             stk(nd("ok", "Skip", "only exact verified bytes", "A same-key forgery has another hash: verified and refused."),
                 nd("ev", "Never", "a bit across an undo", "So a bit never names a key of a leaving branch.")))
    e = lane("E &#xB7; Processing and Collecting", "the FR3 pass; the DEC-205 re-entry", ["blockchain", "mempool"],
             nd("old", "FR3 pass", "<code>acquisition</code> &#x2192; <code>commit_block</code>", "The per-block step on the restored chain.", "Story 6.0"),
             nd("new", "step (2) on an empty pool", "no guard in code", "The pool is empty in every non-Ready phase (FR59 start, DEC-315 clear); a test asserts it (AC2).", "AC2"),
             nd("new", "No skip, no hash", "<code>is_ready()</code> false", "signatures_known_valid stops before hashing: restart time unchanged.", "DEC-364"),
             nd("new", "reenter_collecting", "<code>self.mempool.clear()</code>", "Before the acquisition spine; the PRNG continues.", "DEC-315"),
             stk(nd("ok", "Empty pool", "until Ready intake", "Only Ready intake and Ready switches add.")))
    f = lane("F &#xB7; The mempool crate", "surfaces only; every rule is the blockchain's", ["mempool"],
             nd("new", "remove_where / defer_where", "caller predicate over every entry", "remove: Deferred included, one compaction; defer: ordinary only, no compaction, bit kept. Counts returned.", "AC1"),
             nd("new", "clear / verified bit", "<code>clear</code>, <code>verified_by_hash</code>, <code>clear_verified</code>", "One hash scan (find_entry_by_hash) behind every lookup.", "AC1"),
             nd("new", "IndexEntry 24 B", "<code>expiry_sequence</code> out, <code>is_verified</code> in", "23 B of fields in 24; mempool 24 304 -> 23 280 B.", "DEC-363"),
             nd("new", "TopNIter", "<code>last: Option&lt;usize&gt;</code>", "Strict successor over the total priority order: any MAX_ENTRIES (was out of bounds from slot 256).", "DEC-368"),
             nd("old", "confirm_by_block_acceptance", "removed", "Byte equality (rejected by DEC-309); no outside caller.", "Story 2.1"))
    return '<div class="ag">%s</div>' % (a + b + c + d + e + f)


H, S = "hit", "skip"
MATRIX = [
    ("Direct extension", "admission &#x2192; <code>commit_block</code> &#x2192; <code>promote_head_extension</code>", (H, "derive"), (H, "tail"), (S, "&#x2014;"), (H, "per block"), (S, "&#x2014;")),
    ("Stored children (Trigger A)", "<code>drive_forward_extension</code> &#x2192; <code>apply_stored_child</code>", (H, "derive"), (H, "tail"), (S, "&#x2014;"), (H, "per child"), (S, "&#x2014;")),
    ("Switch &#xB7; backward walk", "<code>undo_active_head</code> &#x2192; <code>undo_committed_block</code>", (S, "&#x2014;"), (S, "&#x2014;"), (H, "per block, head first"), (S, "&#x2014;"), (S, "&#x2014;")),
    ("Switch &#xB7; forward walk", "<code>apply_stored_child</code> &#x2192; <code>promote_replayed</code>", (H, "no bit set after an undo"), (H, "tail"), (S, "&#x2014;"), (S, "none (D4 (c))"), (S, "&#x2014;")),
    ("Switch &#xB7; commit", "<code>commit_switch</code>", (S, "&#x2014;"), (S, "&#x2014;"), (S, "&#x2014;"), (H, "once, first"), (S, "&#x2014;")),
    ("Restore &#xB7; undo new blocks", "<code>restore_original</code> &#x2192; <code>undo_active_head</code>", (S, "&#x2014;"), (S, "&#x2014;"), (H, "per block"), (S, "&#x2014;"), (S, "&#x2014;")),
    ("Restore &#xB7; re-apply original", "<code>apply_stored_child</code> &#x2192; <code>promote_replayed</code>", (H, "bit 6 already set"), (H, "tail"), (S, "&#x2014;"), (S, "&#x2014;"), (S, "&#x2014;")),
    ("Restore &#xB7; success end", "<code>Kept</code> / <code>Deleted</code>", (S, "&#x2014;"), (S, "&#x2014;"), (S, "&#x2014;"), (H, "once"), (S, "&#x2014;")),
    ("Restore &#xB7; failure", "<code>stop_restore</code> &#x2192; DEC-205", (S, "&#x2014;"), (S, "&#x2014;"), (S, "&#x2014;"), (S, "&#x2014;"), (H, "<code>reenter_collecting</code>")),
    ("FR3 pass (Processing)", "acquisition &#x2192; <code>commit_block</code>", (S, "not Ready: no hash"), (H, "empty pool"), (S, "&#x2014;"), (S, "&#x2014;"), (S, "&#x2014;")),
    ("FR14 intake", "<code>classify_and_admit</code>", (S, "NONE_REF (M5)"), (S, "&#x2014;"), (S, "&#x2014;"), (S, "&#x2014;"), (S, "sets the bit")),
]


def matrix_rows():
    return "".join('<tr><td><b>%s</b><br><small>%s</small></td>%s</tr>' % (p, via, "".join('<td class="%s">%s</td>' % c for c in cells))
                   for p, via, *cells in MATRIX)


# --------------------------------------------------------------------------- algorithms
def fn(x):
    return ' <span class="fn">%s</span>' % x


ALGOS = [
    ("A", "FR32 step (2): confirmed removal, then the competing UTXO variant marked", ["confirm_in_mempool", "confirms", "shares_utxo_input", "spends_utxo", "commit_block", "remove_where", "defer_where"],
     ol([("c", "<code>commit_block</code>: the vote apply (the last fallible operation), the creator credit, seed sources, the block&#x2019;s UTXO bits, bit 6, the run &#x2014; then <code>confirm_in_mempool(view)</code>." + fn("commit_block")),
         ("n", "<code>view.transactions()</code> is <code>None</code> (balance, approval, fact, chain-config block) &#x2192; return." + fn("confirm_in_mempool")),
         ("n", "<code>remove_where(entry &#x21A6; &#x2203; tx &#x2208; block: confirms(tx, entry))</code>: two registrations match by <code>new_public_key</code>; every other pair by <code>same_key</code> "
               "(transfer: initializer, receiver, amount, anchor, comment; balance-only complex: its inputs; UTXO-bearing or zero-input: its exact bytes). Deferred entries are tested too; one compaction if anything left." + fn("confirms")),
         ("n", "If some transaction of the block has a UTXO input: <code>defer_where(entry &#x21A6; entry is complex and one of its UTXO inputs has the (block_sequence, output_index) of a UTXO input of a block transaction)</code>. "
               "Ordinary entries only; nothing moves; the verified bit stays." + fn("shares_utxo_input")),
         ]) + '<span class="bd">RAM only: &#x2264; MAX_ENTRIES parses per pass, at most two passes, no read (the view is the step&#x2019;s). A zero-input carry-forward matches only its own bytes, so nothing in practice.</span>',
     spec("DEC-362 / DEC-366 / AC2", [
         ("m", "&#x201C;removes what FR14 would now answer Already-confirmed for &#x2026; a registration by new_public_key alone, whichever sponsor&#x201D;"),
         ("m", "&#x201C;after bit 6 and the run update, and only for a transaction-bearing block&#x201D;"),
         ("m", "&#x201C;step (2) marks it Deferred: the entries sharing a (block_sequence, output_index) UTXO input with the block&#x2019;s transactions&#x201D;"),
         ("e", "&#x201C;In the FR3 pass the mempool is empty; that is asserted by a test, not guarded in code&#x201D; &#x2014; <code>a_reentry_clears_the_mempool</code> and the init")])),
    ("B", "FR32 step (1): the re-add on undo", ["readd_to_mempool", "undo_committed_block", "clear_verified", "try_add"],
     ol([("c", "<code>undo_committed_block</code>: read the block (its own buffer), every fallible check and the vote undo, then the infallible effects ending with <code>invert_transactions</code> and the run &#x2014; then <code>readd_to_mempool(&amp;view)</code>." + fn("undo_committed_block")),
         ("n", "<code>clear_verified()</code>: every entry&#x2019;s bit false &#x2014; at every undo, a balance block&#x2019;s included." + fn("readd_to_mempool")),
         ("n", "No transactions &#x2192; return."),
         ("n", "For each transaction in block order: a zero-input complex transaction &#x2192; skip."),
         ("n", "<b>Code review, DEC-370:</b> some entry, Deferred ones included, with <code>same_key(entry, tx)</code> &#x2192; skip (the held entry stays as it is). &#x2264; MAX_ENTRIES key compares, RAM only."),
         ("n", "Else <code>try_add(tx, transaction_fee(tx), deferred = true, verified = false)</code>, the result dropped."),
         ("u", "<code>try_add</code>: room &#x2192; insert at the first free slot. Full and own (initializer / balance input = <code>own_node_id</code>) &#x2192; drain random other-node entries, then random own ones, always admit. "
               "Full and not own &#x2192; draw <code>pick</code> in [0, n_other]; <code>pick = n_other</code> &#x2192; Rejected, else evict that other-node entry and retry; with no other-node entry the same draw over own entries." + fn("try_add")),
         ]) + '<span class="bd">Order across blocks is the walk&#x2019;s: undone head first, so the newest block&#x2019;s transactions take the free slots first. The held-key skip closes the one gap in AC3&#x2019;s '
              '&#x201C;no duplicate search&#x201D; invariant: 7.3&#x2019;s scan read fault can admit an on-chain transaction Deferred (DEC-350), so its key may already be held when its block leaves (Example F). No expiry filter (step (3) runs at the completion).</span>',
     spec("DEC-309 / DEC-364 / AC3", [
         ("m", "&#x201C;1. clear_verified() 2. for each transaction &#x2026; in block order, except zero-input complex transactions: try_add(tx, transaction_fee(&amp;tx, false), true, false)&#x201D;"),
         ("m", "&#x201C;The FR33 outcome is ignored: a refusal is a capacity outcome, not an error&#x201D;"),
         ("d", "&#x201C;No duplicate search&#x201D; &#x2014; replaced at the code review by DEC-370: &#x201C;skips a re-added transaction whose uniqueness key an entry already holds (<code>same_key</code> against every entry, Deferred ones included)&#x201D;"),
         ("e", "the order across undone blocks and the own-transaction priority of FR33 Case 2 are not stated (panel)")])),
    ("C", "FR32 step (3): window expiry once per completion", ["expire_mempool", "expired", "anchor_outside", "utxo_outside", "promote_head_extension", "commit_switch", "restore_original"],
     ol([("n", "W = <code>active_chain_length()</code> (the held W, the step&#x2019;s), <i>h</i> = the active head&#x2019;s sequence; either missing &#x2192; return." + fn("expire_mempool")),
         ("n", "<i>s</i> = <i>h</i> + 1."),
         ("n", "<code>remove_where(entry &#x21A6; expired(entry, s, W))</code>: a transfer or registration expires iff <code>anchor &lt; max(0, s &#x2212; W)</code>; a complex transaction iff some balance input&#x2019;s anchor does, "
               "or some UTXO input has <code>max(0, s &#x2212; bs) &#x2265; W</code>; any other entry never." + fn("expired")),
         ("n", "Sites: the end of <code>promote_head_extension</code> (each promoted block, direct or stored); the first line of <code>commit_switch</code>; <code>restore_original</code> after the value is restored, before the offender is deleted (Kept / Deleted)."),
         ]) + '<span class="bd">Both comparisons are the step&#x2019;s own (<code>anchor_below_window</code> and <code>locate_utxo_source</code> call the same free functions). A reference at or above <i>s</i> never expires (lower bound only). '
              'For <i>s</i> = <i>h</i> + 1 this equals the KB&#x2019;s &#x201C;anchor &lt; S_tail / bs &#x2264; S_tail&#x201D; in every reachable Ready state (DEC-209). Cost: one parse per entry per call, no read &#x2014; about 1&#xA0;&#xB5;s per call over 128 entries on the host (release build, Completion Notes); the RP2040 figure is on the Epic 12 timing list.</span>',
     spec("DEC-363 / DEC-365 / AC4", [
         ("m", "&#x201C;anchor_below_window(anchor, s), or any UTXO input with s &#x2212; block_sequence &#x2265; W (the comparison shared with locate_utxo_source: one helper, both call it)&#x201D;"),
         ("d", "&#x201C;expired_for(&amp;self, tx, s)&#x201D; beside the step&#x2019;s rules &#x2014; built as the free <code>expired(tx, s, w)</code> in <code>mempool_drive.rs</code>, calling the step&#x2019;s free <code>anchor_outside</code> / <code>utxo_outside</code> (the borrow split AC4 allowed)"),
         ("m", "&#x201C;at the end of promote_head_extension &#x2026; in commit_switch (before the tail advances) &#x2026; at the end of restore_original&#x2019;s success path. Not in commit_block&#x201D;")])),
    ("D", "The verified-bit lifecycle", ["classify_and_admit", "signatures_known_valid", "verified_by_hash", "find_entry_by_hash", "clear_verified", "clear"],
     ol([("n", "<b>Set:</b> <code>classify_and_admit</code> &#x2192; <code>try_add(tx, fee, is_deferred, !is_deferred)</code>: true only for AcceptedToMempool (the dry-run at <code>NONE_REF</code> verified every signature against the head&#x2019;s keys)." + fn("classify_and_admit")),
         ("n", "<b>Carried:</b> the bit moves with the entry through compaction; <code>defer_where</code> keeps it; an evicted or removed entry takes it along."),
         ("n", "<b>Consulted:</b> at the transfer / registration signature, and once per complex transaction with inputs before its input loop: "
               "<code>signatures_accepted(idx) || (idx &#x2260; NONE_REF &amp;&amp; is_ready() &amp;&amp; verified_by_hash(hash(tx)))</code>; true &#x2192; no verification for that transaction." + fn("signatures_known_valid")),
         ("n", "<b>Lookup:</b> CRC32 of the hash &#x2192; each entry with that CRC: parse, full hash; the first match decides; true iff its bit is set." + fn("verified_by_hash")),
         ("n", "<b>Cleared:</b> <code>clear_verified</code> at the start of every step (1); <code>clear()</code> at DEC-205. Re-added entries are never set."),
         ("n", "<b>Never consulted:</b> intake (<code>NONE_REF</code>), Tier 1 (the PoP), Tier 2, the FR3 pass (not Ready)."),
         ]) + '<span class="bd">Soundness argument (DEC-364): a set bit names a verification against keys on the active head&#x2019;s ancestry; it is cleared at the first undo, and every block derived in Ready while it is set extends that head. '
              'Same verdicts with and without the mempool: <code>a_block_of_verified_entries_is_derived_without_verifying_them</code>, <code>a_switch_re_adds_&#x2026;</code> compare against a replica.</span>',
     spec("DEC-364 / AC5", [
         ("m", "&#x201C;classify_and_admit passes is_verified = !is_deferred&#x201D;"),
         ("m", "&#x201C;signatures_known_valid(&amp;self, tx, idx) = signatures_accepted(idx) || (idx != NONE_REF &amp;&amp; is_ready() &amp;&amp; verified_by_hash(&amp;tx.hash()))&#x201D;"),
         ("m", "&#x201C;For a complex transaction it is evaluated once per transaction (one hash), not per input&#x201D;"),
         ("d", "&#x201C;The hash is computed only when bit 6 did not already skip&#x201D; &#x2014; holds; but for a complex transaction it is computed before the loop even when no input signature will be checked (panel)")])),
    ("E", "TopNIter: strict-successor iteration", ["TopNIter::next", "ranks_before", "top_n_for_exchange"],
     ol([("n", "State: <code>last = None</code>, <code>remaining = n</code>." + fn("top_n_for_exchange")),
         ("u", "<code>next()</code>: <code>remaining = 0</code> &#x2192; None."),
         ("c", "For each slot 0 &#x2026; MAX_ENTRIES &#x2212; 1: skip an empty slot, a Deferred entry, unparsable bytes; with <code>last</code> set, skip unless <code>ranks_before(last, slot)</code> (strictly after the last yield); "
               "keep the slot if no best yet or <code>ranks_before(slot, best)</code>." + fn("TopNIter::next")),
         ("c", "No best &#x2192; None; else <code>last = best</code>, <code>remaining &#x2212;= 1</code>, yield (transaction, fee)."),
         ("u", "<code>priority_precedes</code>: higher fee per byte (<code>fee_a &#xB7; len_b</code> vs <code>fee_b &#xB7; len_a</code> in u128, exact) &#x2192; own first &#x2192; lower CRC32 &#x2192; lower bytes &#x2192; lower slot." + fn("ranks_before")),
         ]) + '<span class="bd">The order is a strict total order (the cross-multiplied ratio is exact, hence transitive; slots are distinct), and the iterator borrows the pool, so each eligible entry is yielded exactly once in the old order. '
              'State: one <code>Option&lt;usize&gt;</code> instead of <code>[u64; 4]</code>; cost O(MAX_ENTRIES) per call with up to two comparisons per slot (was one plus a bit test).</span>',
     spec("DEC-368 / AC1", [
         ("m", "&#x201C;Each next() picks the best non-Deferred entry that priority_precedes ranks strictly after last&#x201D;"),
         ("m", "&#x201C;correct for any MAX_ENTRIES. Test: top_n over 300 entries yields 300 distinct entries in priority order&#x201D;")])),
]
for _k, _t, _cards, _s, _sp in ALGOS:
    for _c in _cards:
        assert any(u[3] == _c for u in UNITS), _c


def algos_html():
    return "".join('<div class="alg"><h4>%s. %s <span class="fn">&#x2192; %s</span></h4><div>%s</div>%s</div>'
                   % (k, title, " &#xB7; ".join('<a href="#%s">%s</a>' % (cid(t), esc(t)) for t in cards), steps, sp) for k, title, cards, steps, sp in ALGOS)


# --------------------------------------------------------------------------- algorithmic changes nobody decided
_STY = open(STORY, encoding="utf-8").read()
assert "The PRNG state is kept; the stream continues and stays deterministic per node." in _STY            # clear(): AC1
assert "It does not compact and leaves the verified bit alone." in _STY                                     # defer_where: AC1
assert "The FR33 outcome is ignored: a refusal is a capacity outcome, not an error." in _STY               # AC3
assert "per promoted block: the bound only rises, so per block equals \"once at completion\"" in _STY      # AC4
assert "in block order, except zero-input complex transactions" in _STY
assert "M5 (`idx != NONE_REF`: at intake exact bytes in the pool are Duplicate-in-mempool first) and M6 (`is_ready()`: outside Ready the pool is empty)" in _STY
_PR50 = "M3 removed; M5 `idx != NONE_REF` and M6 `is_ready()` kept"                                       # the PR body's wording (not fetched here)

UNDECIDED = [
    ("<code>anchor_below_window</code> lost its <code>seq != 0</code> guard", "neutral",
     "<b>Before:</b> <code>seq != 0 &amp;&amp; W.is_some_and(|w| anchor &lt; seq.saturating_sub(w))</code>. <b>After:</b> <code>W.is_some_and(|w| anchor_outside(anchor, seq, w))</code>, "
     "<code>anchor_outside = anchor &lt; seq.saturating_sub(w)</code>.",
     "Nobody: the dev removed it after mutant M3 survived (Completion Notes; PR #50).", "Keep the guard as documentation of block #0&#x2019;s exemption.",
     "<b>Exact equivalence, checked:</b> at <code>seq = 0</code>, <code>0.saturating_sub(w) = 0</code> and no <code>u32</code> anchor is &lt; 0, for every anchor and every W; for <code>seq &gt; 0</code> the guard was true. "
     "Block #0 stays exempt through the arithmetic, and step (3) now uses the same function.",
     "none can distinguish (M3 equivalent)", ["anchor_below_window", "anchor_outside"]),
    ("One saturating window comparison for the step and step (3)", "neutral",
     "<code>locate_utxo_source</code>&#x2019;s <code>consuming_seq - block_sequence &gt;= w</code> (plain subtraction) became <code>utxo_outside</code>&#x2019;s <code>seq.saturating_sub(block_sequence) &gt;= w</code>.",
     "AC4 asked for one helper both call; the saturation is the dev&#x2019;s.", "A plain subtraction with a separate &#x201C;reference &#x2265; s never expires&#x201D; test in <code>expired</code>.",
     "In the step the line above returns for <code>block_sequence &#x2265; consuming_seq</code>, so the saturation never acts there. In step (3) it is what keeps a future UTXO reference from expiring (AC4: a lower bound only). "
     "A zero W would expire everything, but W &#x2265; 4 by configuration (H &#x2265; 3, H &lt; W).",
     "<code>the_expiry_rule_is_the_steps_window_rule</code> (the future-reference rows)", ["utxo_outside", "locate_utxo_source", "expired"]),
    ("Who wins the free slots when a switch re-adds under a full pool", "pool contents only",
     "Within a block: block order (AC3). Across blocks: the backward walk&#x2019;s order, head first, so the newest undone block&#x2019;s transactions arrive first. Each goes through the <b>full</b> FR33 policy: "
     "an own transaction (initializer or a balance input = <code>own_node_id</code>) takes Case 2 and is always admitted, draining random other-node entries &#x2014; ordinary ones included; another node&#x2019;s draws "
     "and may be refused (dropped, AC3).",
     "AC3 decided the per-block order and dropping a refusal; the cross-block order (forced by the walk) and the own-transaction priority at re-add were not discussed.",
     "Re-add oldest block first (needs the walk buffered &#x2014; a journal, which D4 rejected); re-add as never-own (a re-added transaction never displaces an admitted one).",
     "Consensus- and derivation-neutral (FR63: <code>a_switch_re_adds_&#x2026;</code> compares the derived state with a replica). Deterministic (the seeded draw). After a deep switch under pressure the node&#x2019;s own "
     "Deferred re-adds displace other nodes&#x2019; ordinary entries; Example C shows one own re-add evicting a filler and one other-node re-add winning its draw.",
     "<code>a_restore_runs_through_the_step_pair_without_a_journal</code>", ["readd_to_mempool", "try_add", "evict_for_own_arriving"]),
    ("A complex transaction hashes before its inputs are judged", "neutral (cost)",
     "<code>let signatures_known = cx.input_count() != 0 &amp;&amp; self.signatures_known_valid(tx, idx);</code> before the input loop. The hash is computed whenever bit 6 is clear, in Ready, with a slot &#x2014; "
     "also when no input signature will be checked: every balance input&#x2019;s initializer unseeded (pass 2 then fails UnseededActor), the first input&#x2019;s anchor below the window, an unresolvable UTXO input first. "
     "The <code>input_count() != 0</code> guard (no hash for a carry-forward) is not in AC5.",
     "AC5 decided &#x201C;once per transaction&#x201D; and &#x201C;only when bit 6 did not skip&#x201D;; eager evaluation and the zero-input guard are the dev&#x2019;s.",
     "Evaluate lazily at the first signature site and cache it (<code>Option&lt;bool&gt;</code>).",
     "Behaviour-neutral (a pure predicate of the transaction and the pool). Cost only: one SHA-256 over the transaction&#x2019;s bytes, in Ready, for a transaction that verifies nothing &#x2014; negligible beside one 209&#xA0;ms verification.",
     "<code>a_block_of_verified_entries_is_derived_without_verifying_them</code> (the counted case)", ["apply_complex", "signatures_known_valid"]),
    ("<code>remove_where</code> / <code>defer_where</code> skip an entry whose bytes do not parse", "neutral (unreachable)",
     "<code>TransactionView::from_bytes(..).is_some_and(|tx| pred(&amp;tx))</code>: an unparsable entry is never removed, never marked &#x2014; so it never expires. <code>confirm_by_block_acceptance</code> compared raw bytes and needed no parse.",
     "Nobody.", "Remove an unparsable entry (self-healing).",
     "Unreachable: every entry is inserted from a parsed <code>TransactionView</code>, and compaction moves bytes intact. On memory corruption the slot would stay until <code>clear()</code>.",
     "none", ["remove_where", "defer_where"]),
    ("<code>verified_by_hash</code> answers from the first full-hash match", "neutral",
     "<code>find_entry_by_hash</code>: the CRC32 filter, the full hash, <code>find</code> = the first match in slot order. The crate&#x2019;s <code>try_add</code> does not deduplicate by hash; uniqueness is the blockchain&#x2019;s "
     "(intake&#x2019;s DuplicateInMempool; step (1)&#x2019;s held-key skip, added by the code review as DEC-370 after RD1 showed the dev-story invariant could break). <code>contains</code> / <code>get_by_hash</code> now go through the same scan.",
     "AC1 asked for the shared scan; first-match semantics are the dev&#x2019;s (and the old loop&#x2019;s).", "Return true if any matching entry is verified.",
     "Two identical entries cannot arise (since DEC-370); if they did, either answer is safe &#x2014; a set bit certifies those exact bytes on this ancestry. <code>contains</code> / <code>get_by_hash</code> keep their semantics.",
     "<code>verified_by_hash_confirms_a_crc_hit_with_the_full_hash</code>", ["verified_by_hash", "find_entry_by_hash"]),
    ("The <code>idx != NONE_REF</code> and <code>is_ready()</code> guards decide nothing today (M5, M6)", "neutral; keep",
     "AC5 wrote both into the formula; the mutation pass found both equivalent and kept them.",
     "AC5 (the guards); their redundancy is the mutation pass&#x2019;s finding.", "Drop them (one fewer branch).",
     "<b>M5:</b> the only <code>NONE_REF</code> caller is intake&#x2019;s dry-run, and intake&#x2019;s step 2 answers DuplicateInMempool for any same-key entry first, so the exact bytes are never in the pool there "
     "(and <code>signatures_accepted(NONE_REF)</code> is false). <b>M6:</b> outside Ready the pool is empty (the FR59 start, only Ready intake and Ready switches add, DEC-315&#x2019;s clear). "
     "Not equal in cost: without M6 the FR3 pass would hash every transaction for an empty lookup. Keeping both is right; no test would notice if a later <code>NONE_REF</code> caller with pool bytes "
     "(e.g. an 8.3 assembly dry-run) made M5 load-bearing.",
     "none (equivalent)", ["signatures_known_valid"]),
    ("Step (3) at the restore runs before the offender is deleted", "neutral",
     "<code>restore_original</code>: <code>active_branch_value = old_value</code>, the cache recompute, <code>expire_mempool()</code>, then <code>delete_offender</code> (Deleted) or Kept.",
     "D4 placed it at &#x201C;the end of a restore that kept or deleted&#x201D;; the place relative to the deletion is the dev&#x2019;s.", "After <code>delete_offender</code>.",
     "The offender and its descendants are off the active chain: the head and W the rule reads are the same either way.",
     "<code>a_restore_expires_at_the_original_heads_bound</code>", ["restore_original"]),
    ("A failed switch leaves every entry unverified, though the chain is back", "cost only",
     "The restore undoes the new blocks; each undo clears every bit (D3). The original head returns, but no surviving entry is verified any more, so the next block re-verifies all of them.",
     "Follows from D3 (&#x201C;cleared at each undo of the active head&#x201D;) and D4 (no journal); the consequence for the restore is not named in either.",
     "Snapshot the bits before the walk and put them back after a restore (a journal of 128 bits; D4 rejected journals).",
     "Safe (a cleared bit only costs a verification). After a failed switch with W-deep pools, up to 128 transactions are verified again on their inclusion &#x2014; 209&#xA0;ms each with Schnorr.",
     "<code>a_restore_runs_through_the_step_pair_without_a_journal</code> (no bit asserted)", ["readd_to_mempool", "restore_original"]),
]

DECIDED_CHECKED = [
    ("<code>clear()</code> keeps the PRNG", "AC1 / DEC-315: &#x201C;The PRNG state is kept; the stream continues&#x201D;.",
     "Checked: <code>clear</code> writes the used buffer prefix, every slot, <code>byte_usage</code>, <code>entry_count</code>; <code>prng</code> and <code>own_node_id</code> are untouched (asserted from the source).",
     "<code>clear_empties_and_keeps_the_eviction_stream</code>"),
    ("<code>defer_where</code> keeps the verified bit", "AC1: &#x201C;leaves the verified bit alone&#x201D;; AC8.",
     "Checked and safe: the variant cannot be included on this chain (its input is spent: UtxoUnavailable), and any undo that revives it clears the bit first.",
     "<code>defer_where_marks_matching_ordinary_entries_in_place</code>, <code>step_two_marks_a_competing_utxo_variant_deferred</code>"),
    ("An FR33 refusal at re-add is dropped", "AC3.", "Checked: <code>let _ = self.mempool.try_add(tx, fee, true, false);</code>.", "<code>a_restore_runs_through_the_step_pair_without_a_journal</code>"),
    ("Step (3) per promoted block in Trigger A", "D4 (the site is <code>promote_head_extension</code>, which runs per block) and AC4&#x2019;s equivalence claim.",
     "<b>Equivalent, checked:</b> removals by two predicates commute and compaction keeps the survivors&#x2019; order, and <code>expired</code> is monotone in <i>s</i> (both comparisons only grow true as <i>s</i> rises), so the "
     "final pool is the same set in the same slot order. In between, an entry already expired for a stored child&#x2019;s <i>s</i> fails that child&#x2019;s own anchor / distance rule (same functions, same W) whatever its bit, "
     "so no verdict moves &#x2014; at most a verification count. Cost: one &#x2264; 128-entry parse per promoted block instead of one per completion.",
     "<code>a_head_extension_expires_what_the_next_block_cannot_include</code>"),
    ("Expiry with the held W", "D2 / DEC-363: &#x201C;the same rule as the step&#x201D;.",
     "Checked: <code>expire_mempool</code> reads <code>active_chain_length()</code>, as <code>anchor_below_window</code> and <code>locate_utxo_source</code> do (Tier 1 takes the enforceable W).", "&#x2014;"),
    ("<code>commit_switch</code> expires first", "AC4: &#x201C;before the tail advances; the unreachable early return then cannot skip it&#x201D;.", "Checked: the first line, before the cache recompute and the <code>return</code>.",
     "<code>a_committed_switch_expires_at_the_new_heads_bound</code>"),
    ("<code>TopNIter</code> keeps the old order", "D7 / DEC-368.", "Checked: <code>priority_precedes</code> is a strict total order (exact u128 cross-multiplication, slot last), so strict-successor yields each entry once, in order.",
     "<code>top_n_covers_more_than_256_entries_in_priority_order</code>"),
    ("Step (1)&#x2019;s held-key skip keeps the held entry", "DEC-370 (code review RD1): &#x201C;skips a re-added transaction whose uniqueness key an entry already holds&#x201D;.",
     "Checked: the block&#x2019;s bytes are dropped and the held entry (perhaps a fee variant, Deferred) stays with its fee and flags; for a registration <code>same_key</code> is DEC-358&#x2019;s (key, sponsor), which suffices because a registered key never reaches the pool (intake&#x2019;s RAM check has no read to fail).",
     "<code>a_re_add_skips_a_key_the_pool_already_holds</code>"),
    ("Step (2) runs in the FR3 pass", "AC2: &#x201C;asserted by a test, not guarded in code&#x201D;.", "Checked: <code>commit_block</code> is also the acquisition step&#x2019;s; the pool is empty there.", "<code>a_reentry_clears_the_mempool</code>"),
]

STORY_SET = [
    ("D1 &#xB7; DEC-362", "Step (2) removes by the Already-confirmed relation; a registration by its key alone.", "<code>step_two_removes_what_the_block_confirms</code> (fee variant, balance-only variant, sponsor copy, Deferred same-key; W1&#x2019;s resubmission AlreadyConfirmed)"),
    ("D2 &#xB7; DEC-363", "Step (3) is the step&#x2019;s window rule at <i>s</i> = <i>h</i> + 1; no stored expiry; <code>IndexEntry</code> 24&#xA0;B.", "<code>the_expiry_rule_is_the_steps_window_rule</code>, <code>a_head_extension_expires_&#x2026;</code>, <code>index_entry_is_24_bytes</code>; static RAM &#x2212;1&#xA0;024&#xA0;B"),
    ("D3 &#xB7; DEC-364", "The verified bit: set at Accepted, consulted in Ready Tier-3 with a slot, cleared at every undo and by <code>clear()</code>.", "<code>a_block_of_verified_entries_&#x2026;</code> (0 vs 4), <code>only_verified_exact_bytes_skip_verification</code>, <code>surviving_and_re_added_entries_are_verified_again_after_a_switch</code>"),
    ("D4 &#xB7; DEC-365", "Hooks at the step pair; step (3) once per completion; no journal.", "<code>a_restore_runs_&#x2026;</code>, <code>a_committed_switch_&#x2026;</code>, <code>a_restore_expires_&#x2026;</code>"),
    ("D5 &#xB7; DEC-366", "A competing UTXO variant stays, marked Deferred.", "<code>step_two_marks_a_competing_utxo_variant_deferred</code>"),
    ("D6 &#xB7; DEC-367", "Ordinary entries stay ordinary across a switch.", "<code>a_switch_re_adds_&#x2026;</code> (the survivors)"),
    ("D7 &#xB7; DEC-368", "<code>TopNIter</code> strict successor.", "<code>top_n_covers_more_than_256_entries_in_priority_order</code>"),
    ("DEC-369", "FR14&#x2019;s third named exception (wording, KB #99).", "&#x2014; (no code)"),
    ("DEC-370 (code review)", "Step (1) skips a transaction whose key the pool already holds.", "<code>a_re_add_skips_a_key_the_pool_already_holds</code>; mutant M25 killed"),
]


def nd_html():
    vcls = {"neutral": "as", "neutral; keep": "as", "neutral (cost)": "as", "neutral (unreachable)": "as", "pool contents only": "st", "cost only": "st"}

    def und(items):
        return "".join(
            '<article class="und%s"><h4><span class="vp dev">nobody decided</span> %s <span class="vp %s">verdict: %s</span></h4><dl>'
            '<dt>What was chosen</dt><dd>%s</dd><dt>Who decided</dt><dd>%s</dd><dt>Alternatives</dt><dd>%s</dd>'
            '<dt>Behaviour-neutral?</dt><dd>%s</dd><dt>Test</dt><dd>%s</dd><dt>Code</dt><dd>%s</dd></dl></article>'
            % (" st" if vcls[v] == "st" else "", t, vcls[v], v, ch, who, alt, cons, test, " &#xB7; ".join('<a href="#%s">%s</a>' % (cid(c), esc(c)) for c in cards))
            for t, v, ch, who, alt, cons, test, cards in items)
    dc = "".join('<tr><td><b>%s</b></td><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in DECIDED_CHECKED)
    st = "".join('<tr><td><b>%s</b></td><td>%s</td><td>%s</td></tr>' % r for r in STORY_SET)
    return ('<h3 class="ndh">Undecided &#x2014; %d choices the implementation made on its own</h3><div class="unds">%s</div>'
            '<h3 class="ndh">Checked and found decided &#x2014; candidates that a decision or an AC does cover</h3>'
            '<div class="scroll"><table class="ndt"><thead><tr><th>Choice</th><th>Decided by</th><th>What the code does</th><th>Pinned by</th></tr></thead><tbody>%s</tbody></table></div>'
            '<h3 class="ndh">Decided by the story and its code review (DEC-362..370) &#x2014; and how it is pinned</h3><div class="scroll"><table class="ndt"><thead><tr><th>Decision</th><th>Rule</th>'
            '<th>Evidence</th></tr></thead><tbody>%s</tbody></table></div>' % (len(UNDECIDED), und(UNDECIDED), dc, st))


# --------------------------------------------------------------------------- worked examples (the tests' literals)
def tbody(rows):
    return "".join("<tr>%s</tr>" % "".join(c if c.startswith("<td") else "<td>%s</td>" % c for c in r) for r in rows)


def need(*frags):
    for f in frags:
        assert f in _T, f


_MOD_T = src(BC, "src/api/tests/mod.rs")
assert "const TEST_MEMPOOL_ENTRIES: usize = 16;" in _MOD_T and "const CX_FEE: u64 = 1_000;" in _MOD_T and "const TEST_TRANSFER_FEE: u32 = NODE_TRANSFER_SIZE as u32;" in _MOD_T
_FX = src(BC, "src/api/tests/fixtures.rs")
assert "&[Ok(60 + CX_FEE), Ok(40 + CX_FEE), Err((1, NODE_ONE_FUNDS))]," in _FX          # the mint #3: outputs 0 (1 060) and 1 (1 040)
assert "/// `(initializer, amount)` anchored just below `seq`, then the outputs, each" in _FX
NT_SIZE = 101                                                                            # schnorr NODE_TRANSFER_SIZE (chain-types size test)

# (a)
need("fn a_block_of_verified_entries_is_derived_without_verifying_them()", "let t = zero_transfer(3, TEST_TRANSFER_FEE);",
     "let reg = registration_tx(3, 0, 2, 0x32);", "let cx = utxo_tx_vote(1, 4, &[], Some((0, 5 + CX_FEE)), &[Err((1, 5))]);",
     "let spend = utxo_tx(4, &[(3, 0, 60 + CX_FEE)], None, &[Err((1, 60))]);", "\"all skipped\"", "4, \"one each\"",
     "b.add_complex_transaction(&cx).ok().expect(\"balance spend\");", "b.add_complex_transaction(&spend).ok().expect(\"utxo spend\");")
EXA = [
    ("t", "transfer: node #0 &#x2192; node #0, 5, anchor 3, fee 101, vote 1", "#4", "the transfer signature (<code>verify_tx_signature</code>)", "1 hash, verified entry &#x2192; skip", "1"),
    ("reg", "registration: sponsor node #0, new id 2, key 0x32, anchor 3, price 100, vote 1", "#4", "the registration signature", "1 hash &#x2192; skip", "1"),
    ("cx", "complex: balance input node #0, 1&#xA0;005, anchor 3 &#x2192; node #1 5; fee 1&#xA0;000; vote 1", "#5", "the balance-input signature (<code>verify_balance_input</code>)", "1 hash (once per transaction) &#x2192; skip", "1"),
    ("spend", "complex: UTXO input (3, 0) declared 1&#xA0;060 &#x2192; node #1 60; fee 1&#xA0;000; vote 0", "#5", "the UTXO-input signature against output (3, 0)&#x2019;s address", "1 hash &#x2192; skip", "1"),
]

# (b)
need("fn a_switch_re_adds_the_undone_block_and_clears_every_verified_bit()", "let c = utxo_tx(4, &[(3, 1, 40 + CX_FEE)], None, &[Ok(40)]);",
     "let tx = spend_of_mint(&[Ok(60)]);", "let tx = spend_of_mint(&[Ok(30), Ok(30)]);", "/// Node #1's `n4`, spending `(3, 0)` into two outputs: worth 1100, it",
     "assert_eq!(bc.mempool.entry_count(), 3);")
EXB = [
    ("t &#x2014; transfer node #0, anchor 3", "ordinary, <b>verified</b>", "bit cleared", "&#x2014;", "&#x2014; (not complex)", "ordinary, unverified"),
    ("c &#x2014; spend (3, 1) 1&#xA0;040 &#x2192; 40", "ordinary, <b>verified</b>", "bit cleared", "&#x2014;", "no: (3, 1) &#x2260; (3, 0)", "ordinary, unverified"),
    ("o4&#x2019;s tx &#x2014; spend (3, 0) 1&#xA0;060 &#x2192; 60", "not in the pool (arrived in o4)", "<b>re-added</b> Deferred, unverified", "stays: bytes differ from n4&#x2019;s", "already Deferred: not counted", "Deferred, unverified"),
    ("n4&#x2019;s tx &#x2014; spend (3, 0) 1&#xA0;060 &#x2192; 30 + 30", "not in the pool", "&#x2014;", "&#x2014;", "&#x2014;", "not in the pool"),
]

# (c)
need("fn a_restore_runs_through_the_step_pair_without_a_journal()", "let x3 = alt(3, a2.view().hash(), 1, 1, 1, 50, false);",
     "let x4 = resign(&x4_honest, 0, x4_honest.view().consumed_votes() + 7, 1);", "let x5 = alt(5, x4.view().hash(), 1, 1, 0, 52, false);",
     ".map(|i| transfer_by(1, NODE_ONE_KEY, 2, 100 + i, 1, TEST_TRANSFER_FEE, 0, 0))", "for blk in [&x5, &x4, &x3] {",
     "\"z3's own re-add evicted a filler, and the restore does not bring it back\"", "assert!(!readded.is_empty(), \"x3's transfer won its draw\");")
_SWT = src(BC, "src/api/tests/switch.rs")
assert "alt(3, a2.view().hash(), 0, 0, 1, 8, false)" in _SWT                                # z3: node #0, worth 0, votes for node #1
OBS_C = {"z3_evicts": 112, "x3_evicts": 110, "final_entries": 15, "final_bytes": 1515}       # observed (module docstring)
assert OBS_C["final_bytes"] == OBS_C["final_entries"] * NT_SIZE
EXC = [
    ("start", "head z3 (#3, node #0, worth 0); pool: 16 fillers &#x2014; node #1 &#x2192; node #2, amounts 100&#x2013;115, anchor 1, fee 101, ordinary, unverified; 16 / 16 slots, 1&#xA0;616&#xA0;B", "16", "&#x2014;"),
    ("receive x5, x4", "orphans (no parent yet); no step runs", "16", "&#x2014;"),
    ("receive x3 &#x2192; switch toward x5", "x3 is node #1&#x2019;s, worth 1&#xA0;100 &gt; 0: the branch outranks z3", "16", "&#x2014;"),
    ("backward: undo z3 &#xB7; step (1)", "<code>clear_verified</code>; re-add z3&#x2019;s transfer (node #0 &#x2192; node #0, 8, anchor 2): own &#x2192; FR33 Case 2 drains one random filler: <b>amount 112</b> evicted; the transfer is Deferred, unverified", "16", "filler 112 out"),
    ("forward: apply x3 &#xB7; step (2)", "x3&#x2019;s transfer (node #1, 50, anchor 2) is not in the pool: nothing removed; no UTXO input: no marking", "16", "&#x2014;"),
    ("forward: x4 fails", "header <code>consumed_votes</code> 1&#xA0;107 (honest 1&#xA0;100): Invalid &#x2192; <code>abort_switch</code> &#x2192; <code>restore_original</code>", "16", "&#x2014;"),
    ("restore: undo x3 &#xB7; step (1)", "<code>clear_verified</code>; re-add x3&#x2019;s transfer: not own &#x2192; Case 1 draw over 15 other-node entries + 1 &#x2192; admitted (asserted since the review&#x2019;s P2), <b>amount 110</b> evicted", "16", "filler 110 out"),
    ("restore: re-apply z3 &#xB7; step (2)", "<code>confirms</code> removes z3&#x2019;s transfer again (same bytes)", "15", "z3&#x2019;s tx out"),
    ("restore end &#xB7; step (3)", "head #3, W = 16: max(0, 4 &#x2212; 16) = 0, nothing expires; then <code>delete_offender(x4)</code> (with x5) &#x2192; Deleted", "15", "&#x2014;"),
    ("final", "14 fillers (110 and 112 gone, not restored) + x3&#x2019;s transfer (Deferred, unverified); 1&#xA0;515&#xA0;B; head z3; x3 stays a Connected side block", "15", ""),
]

# (d)
need("fn a_committed_switch_expires_at_the_new_heads_bound()", "let stale = transfer_by(0, 1, 1, 5, 3, TEST_TRANSFER_FEE, 1, 0);",
     "let kept = transfer_by(0, 1, 1, 5, 4, TEST_TRANSFER_FEE, 1, 0);", "for blk in [&n9, &n8, &n7, &n6, &n5, &n4] {",
     "assert_eq!(head_of(&bc), (9, n9.view().hash()), \"committed\");")
assert "let b4 = transfer_vote(4, b3.view().hash(), 0, 9, 1);" in _SWT and "let b5 = transfer_vote(5, b4.view().hash(), 0, 10, 1);" in _SWT
EXD = [
    ("stale &#x2014; node #0 &#x2192; node #1, 5, anchor 3", "put: ordinary", "stays (bound at #5: 0)", "3 &lt; 4: <b>expires</b>", "gone"),
    ("kept &#x2014; node #0 &#x2192; node #1, 5, anchor 4", "put: ordinary", "stays", "4 &#x2265; 4: stays", "ordinary"),
    ("b5&#x2019;s transfer &#x2014; node #0 &#x2192; node #0, 10, anchor 4", "in block #5", "re-added Deferred (first undo)", "4 &#x2265; 4: stays", "Deferred"),
    ("b4&#x2019;s transfer &#x2014; node #0 &#x2192; node #0, 9, anchor 3", "in block #4", "re-added Deferred (second undo)", "3 &lt; 4: <b>expires</b>", "gone"),
]


def anchor_outside(anchor, seq, w):                    # step.rs anchor_outside
    return anchor < max(0, seq - w)


def utxo_outside(bs, seq, w):                          # step.rs utxo_outside
    return max(0, seq - bs) >= w


_ER = body_of(_T.split("\n"), "the_expiry_rule_is_the_steps_window_rule")
assert "let w = 6;" in _ER and "let utxo_at = |bs| utxo_tx(bs + 1, &[(bs, 0, 10)], None, &[Ok(10)]);" in _ER
BOUND = []
for neg, kind, arg, s, label in re.findall(r'assert!\(\s*(!?)exp\((transfer_at|utxo_at)\((\d+)\)\.as_bytes\(\), (\d+)\)(?:,\s*"([^"]*)")?\s*\)', _ER):
    arg, s = int(arg), int(s)
    got = anchor_outside(arg, s, 6) if kind == "transfer_at" else utxo_outside(arg, s, 6)
    assert got == (neg != "!"), (kind, arg, s)                         # the port agrees with the test's expectation
    BOUND.append(("transfer anchor" if kind == "transfer_at" else "UTXO reference bs", arg, s, got, label))
assert len(BOUND) == 10, BOUND
assert 'let reg = registration_tx(3, 0, 1, 0x40);' in _ER and 'let balance = utxo_tx(4, &[], Some((0, 10)), &[Err((0, 9))]); // anchored 3' in _ER
BOUND += [("registration anchor", 3, 10, anchor_outside(3, 10, 6), "a registration by its anchor (DEC-356)"),
          ("balance-input anchor", 3, 10, anchor_outside(3, 10, 6), "a balance input by its anchor")]


def bound_rows():
    out = []
    for kind, arg, s, got, label in BOUND:
        if kind.startswith("UTXO"):
            calc = "max(0, %d &#x2212; %d) = %d %s 6" % (s, arg, max(0, s - arg), "&#x2265;" if got else "&lt;")
        else:
            calc = "%d %s max(0, %d &#x2212; 6) = %d" % (arg, "&lt;" if got else "&#x2265;", s, max(0, s - 6))
        out.append(('<td>%s</td>' % kind, '<td class="n">%d</td>' % arg, '<td class="n">%d</td>' % s, '<td class="m">%s</td>' % calc,
                    '<td class="%s">%s</td>' % ("no" if got else "ok", "expires" if got else "stays"), esc(label) if label else ""))
    return tbody(out)


# (e)
need("fn step_two_marks_a_competing_utxo_variant_deferred()", "let a = spend_of_mint(&[Ok(60)]);", "let b = spend_of_mint(&[Ok(30), Ok(30)]);",
     "let c = utxo_tx(4, &[(3, 1, 40 + CX_FEE)], None, &[Ok(40)]);", "\"its signature still holds here\"",
     "let d = utxo_tx(4, &[(2, 0, 40 + CX_FEE)], None, &[Ok(40)]);", "put(&mut bc, d.as_bytes(), false, true);")
EXE = [
    ("a &#x2014; (3, 0) 1&#xA0;060 &#x2192; 60 (o4&#x2019;s exact bytes)", "Accepted, verified", "<code>confirms</code>: same bytes &#x2192; <b>removed</b>", "&#x2014;", "gone"),
    ("b &#x2014; (3, 0) 1&#xA0;060 &#x2192; 30 + 30", "Accepted, verified", "bytes differ &#x2192; stays", "(3, 0) = o4&#x2019;s input &#x2192; <b>Deferred</b>", "Deferred, still verified"),
    ("c &#x2014; (3, 1) 1&#xA0;040 &#x2192; 40", "Accepted, verified", "stays", "(3, 1) &#x2260; (3, 0) &#x2192; stays", "ordinary, verified"),
    ("d &#x2014; (2, 0) declared 1&#xA0;040 &#x2192; 40 (put, review P1)", "ordinary, verified", "stays", "index 0 matches, block 2 &#x2260; 3 &#x2192; stays", "ordinary, verified"),
]

# --------------------------------------------------------------------------- tests, mutants, gates
def doc_of(lines, name):
    i = next(k for k, l in enumerate(lines) if re.match(r"\s*fn %s\(" % name, l))
    j = i - 1
    while j >= 0 and lines[j].strip().startswith(("#[", "///")):
        j -= 1
    return " ".join(l.strip()[3:].strip() for l in lines[j + 1:i] if l.strip().startswith("///"))


def _md(s):
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", esc(s))


NEW_TESTS = []
for _r, _p in ((BC, "src/api/tests/mempool_drive.rs"), (MP, "src/lib.rs")):
    _old = set(tests_of(show(_r, BASE[_r], _p)))
    _lines = show(_r, CR_HEAD[_r], _p)
    for _n in tests_of(_lines):
        if _n not in _old:
            _doc = _md(doc_of(_lines, _n)) or ("<i>no doc-comment; renamed from <code>%s</code></i>" % esc(_n.replace("remove_where", "confirm_by_block_acceptance")))
            NEW_TESTS.append((_n, SHORTN[_r] + " " + _p.replace("src/", ""), _doc))
assert len(NEW_TESTS) == 16 + 11, len(NEW_TESTS)          # 16 blockchain; mempool 8 new + 3 renamed from confirm_by_block_acceptance_*
GONE_MP = sorted(set(tests_of(show(MP, BASE[MP], "src/lib.rs"))) - set(tests_of(show(MP, CR_HEAD[MP], "src/lib.rs"))))
assert GONE_MP == ["confirm_by_block_acceptance_all_removed_clears_index_and_buffer", "confirm_by_block_acceptance_compacts",
                   "confirm_by_block_acceptance_compacts_multiple_gaps_and_clears_tail", "expiry_sequence_follows_anchor_dependencies",
                   "try_add_records_expiry_sequence"], GONE_MP


def test_rows():
    return "".join('<tr><td class="mono">%s</td><td class="mono">%s</td><td>%s</td></tr>' % t for t in NEW_TESTS)


MUTANT_ROWS = [
    ("M3", "<code>anchor_below_window</code>: the <code>seq != 0</code> guard removed", "equivalent &#x2192; the guard deleted from the code", "as"),
    ("M5", "<code>signatures_known_valid</code>: <code>idx != NONE_REF</code> dropped", "equivalent, kept (DEC-364&#x2019;s &#x201C;never at intake&#x201D;)", "st"),
    ("M6", "<code>signatures_known_valid</code>: <code>is_ready()</code> dropped", "equivalent, kept (saves a hash per FR3-pass transaction)", "st"),
    ("M25", "<code>readd_to_mempool</code>: the held-key skip (<code>same_key</code>) removed &#x2014; code review", "killed (<code>a_re_add_skips_a_key_the_pool_already_holds</code>)", "as"),
    ("M26", "<code>shares_utxo_input</code>: the <code>block_sequence</code> half of the comparison dropped &#x2014; code review", "killed (P1&#x2019;s other-block entry in <code>step_two_marks_&#x2026;</code>)", "as"),
    ("21 others", "AC8 names the targets: <code>confirms</code>&#x2019; registration arm, <code>expired</code>&#x2019;s two comparisons, the <code>idx != NONE_REF</code> and <code>is_ready</code> guards, the <code>clear_verified</code> call, "
     "the restore&#x2019;s expiry call, the carry-forward skip, <code>shares_utxo_input</code>&#x2019;s (block_sequence, output_index) comparison. Which of the 21 covered which target is not recorded",
     "killed (count from PR #50 and the Completion Notes; no per-mutant list exists in the story or the PR)", "as"),
    ("mempool 4", "crate mutants (PR #7)", "4 / 4 killed", "as"),
]

GATES = [
    ("moonblokz-mempool", "<code>cargo test</code> and <code>cargo clippy --all-targets -D warnings</code> per scheme; <code>cargo +nightly miri test init_</code>; <code>cargo fmt --check</code>"),
    ("moonblokz-blockchain", "<code>cargo test --lib --no-default-features --features S,block-size-2016</code> per scheme (689); clippy <code>--all-targets -D warnings</code> per scheme; "
     "<code>cargo +nightly miri test init_</code> (6); <code>cargo tree -e normal | grep -iE 'embassy|alloc'</code> empty; <code>cargo fmt --check</code>"),
    ("moonblokz-node-runtime", "tests (7), clippy, thumbv6m release builds per scheme (unchanged repository; build gate only)"),
    ("moonblokz-node-rp2040", "release build + clippy per scheme; <code>footprint.py --scheme S --json</code> exit 0 (the JSON above)"),
]
GATE_ROWS = "".join('<tr><td>%s</td><td>%s</td><td class="ok">reported green</td></tr>' % g for g in GATES)

AC_GAPS = [
    ("AC7 determinism", "a fixed call sequence with intake, extensions, switches, <b>a failed switch and its restore, a DEC-205 re-entry</b>, compared across two instances",
     "dev-story: intake + one switch, 3 entries, no FR33 draw", "<span class=\"vp as\">fixed &#x2014; P5</span> a second run over a full pool, the failed switch, its restore and a re-entry; fees compared"),
    ("AC8 skip", "&#x201C;after a switch, re-added and surviving entries are verified again (counted)&#x201D;", "dev-story: only the survivor counted (1)",
     "<span class=\"vp as\">fixed &#x2014; P4</span> <code>surviving_and_re_added_entries_are_verified_again_after_a_switch</code>: 2"),
    ("AC8 skip", "&#x201C;a capped-Deferred entry &#x2026; is verified when its block arrives&#x201D;", "dev-story: only &#x201C;not verified&#x201D; asserted",
     "<span class=\"vp as\">fixed &#x2014; P4</span> <code>only_verified_exact_bytes_skip_verification</code> counts 1 at #6"),
    ("AC8 step (1)", "&#x201C;FR33 under a full mempool during the walk is deterministic&#x201D;", "dev-story: the restore test ran once",
     "<span class=\"vp as\">fixed &#x2014; P5</span> the determinism test&#x2019;s restore run"),
    ("AC8 skip", "&#x201C;intake never consults the bit (counted)&#x201D;, &#x201C;the FR3 pass counts as before&#x201D;", "no counting test",
     "<span class=\"vp st\">dismissed</span> both guards are equivalent mutants (M5 / M6), so no test could fail; the existing <code>evidence.rs</code> counts stay green"),
]
AC_GAP_ROWS = "".join('<tr><td><b>%s</b></td><td>%s</td><td>%s</td><td>%s</td></tr>' % g for g in AC_GAPS)

DEFECTS = [
    ("fixed", "Mempool test count", "PR #7 and the Completion Notes said <b>32 + 8 = 40</b>; measured for this page&#x2019;s first version: <b>34 &#x2192; 40</b> (8 added, 3 renamed, 2 removed). Corrected in the story and PR #7 (review P9)."),
    ("fixed", "AC7 / AC8 test items thinner than the AC text", "Four of the five are now tests (P4, P5; table below); the fifth was dismissed as untestable (equivalent mutants)."),
]
DEFECT_ROWS = "".join('<tr><td><span class="vp as">%s</span></td><td><b>%s</b><br>%s</td></tr>' % d for d in DEFECTS)


# --------------------------------------------------------------------------- the code review (story "Review Findings"; fix commits 8931a65 / 6b35ac8)
_STY74 = open(STORY, encoding="utf-8").read()
assert re.search(r"^Status: done$", _STY74, re.M)
_RF = _STY74[_STY74.index("### Review Findings"):_STY74.index("## Dev Notes")]
assert "1 decision, 10 patches, 2 deferred, 21 dismissed." in _RF
assert "the two new guards' mutants (M25 the `same_key` skip, M26 `shares_utxo_input`'s `block_sequence` half) killed." in _RF
assert "- [ ]" not in _RF                                                      # every finding checked
T_CR = ("rev", "code review", "Added or changed by the code-review fix commits 8931a65 / 6b35ac8 (RD1 -> DEC-370, P1-P10).")

CR_ROWS = [
    ("RD1", "decision", "A re-add can duplicate a held entry: 7.3&#x2019;s scan read fault caps a dry-run <code>Ok</code> at Deferred (DEC-350), and the dry-run detects no duplicate, so an on-chain transaction "
     "(or a same-key variant) can sit in the pool; a switch undoing its block added its bytes a second time.",
     "<b>DEC-370 (a):</b> skip a transaction whose key some entry holds (<code>same_key</code>, Deferred included). Rejected: (b) an exact-hash guard only (variants still coexist), (c) accept it, (d) change 7.3&#x2019;s read-fault admission (reopens DEC-350). Example F."),
    ("P1", "patch", "<code>shares_utxo_input</code>&#x2019;s <code>block_sequence</code> half untested (every D5 entry referenced block 3).", "An entry spending output 0 of block 2 stays ordinary (Example E, row d); M26."),
    ("P2", "patch", "The restore test could pass vacuously.", "Asserts the x3 re-add is present and no two entries share a key."),
    ("P3", "patch", "No test that undoing a balance block re-adds nothing but clears the bits.", "<code>an_undone_balance_block_re_adds_nothing_and_clears_the_bits</code>."),
    ("P4", "patch", "AC8&#x2019;s two counted skip bullets.", "Re-added and surviving entries verified again (2); the capped-Deferred entry verified when its block arrives (1)."),
    ("P5", "patch", "AC7 determinism covered one switch.", "A second two-instance run: a full pool, the failed switch, its restore and a DEC-205 re-entry; fees compared."),
    ("P6", "patch", "The carry-forward test passed for a re-add that adds nothing.", "A block of a carry-forward and an ordinary transaction: only the ordinary one returns, Deferred."),
    ("P7", "patch", "The &gt;256 <code>top_n</code> test checked only non-rising fees.", "Every consecutive pair by the full order (<code>ranks_before</code>), Deferred entries skipped, a 10-entry prefix."),
    ("P8", "patch", "Doc drift (crate header DEC numbers; <code>commit_switch</code> also reads W; <code>switch_toward</code> &#x201C;after the commit&#x201D;; <code>clear</code>; Trigger A&#x2019;s per-block call).", "Docs follow the code (cards below)."),
    ("P9", "patch", "Bookkeeping: deferred-work triage 449, the epics 7.5 note, probe stack deltas and the step (3) host timing, the mempool test count.", "<code>_bmad-output</code>, PR #7 body."),
    ("P10", "patch", "KB wording: &#x201C;compacts once per call&#x201D;, the op-model&#x2019;s expiry order in the commit.", "KB #99 (<code>9e3b3dc</code>)."),
    ("W1", "deferred", "D5&#x2019;s Deferred marks and the re-added confirming spend stay Deferred after a switch undoes the spending block.", "7.5: FR15 re-classifies every Deferred entry at completion and must promote them."),
    ("W2", "deferred", "An on-chain transaction admitted Deferred through the read fault is never removed by step (2) (its block committed before the admission); it waits for expiry (&#x2264; about 2W).", "Pre-existing (7.3); 7.5 to note it when it re-classifies."),
]
for _id in ["RD1"] + ["P%d" % i for i in range(1, 11)]:
    assert re.search(r"\[Review\]\[(Decision|Patch)\] %s " % _id, _RF), _id
assert _RF.count("[Review][Defer]") == 2
CR_ROW_HTML = "".join('<tr><td><b>%s</b></td><td><span class="vp %s">%s</span></td><td>%s</td><td>%s</td></tr>'
                      % (i, {"decision": "dev", "patch": "as", "deferred": "def"}[k], k, w, r) for i, k, w, r in CR_ROWS)


def _split_top(s):
    out, depth, cur, tick = [], 0, "", False
    i = 0
    while i < len(s):
        c = s[i]
        if c == "`":
            tick = not tick
        elif not tick and c == "(":
            depth += 1
        elif not tick and c == ")":
            depth -= 1
        if not tick and depth == 0 and s.startswith("; ", i):
            out.append(cur)
            cur, i = "", i + 2
            continue
        cur += c
        i += 1
    return out + [cur]


_DIS = re.search(r"^Dismissed \(21\): (.*)$", _RF, re.M).group(1).rstrip(".")
DISMISSED = _split_top(_DIS)
assert len(DISMISSED) == 20, len(DISMISSED)            # 20 list entries; the story counts 21 (an entry joins two with "and")
# The three the coordinator named as the main reasons, by their own wording.
for _f in ("`hash()` covers every byte, the signature included", "a complete projection refuses every unseeded signer",
           "every Tier-3 call site — direct extension, stored child, switch walk, restore — derives a child of the current head"):
    assert _f in _DIS, _f
MAIN_DISMISSED = [
    ("The skip trusts a hash, not the bytes", "<code>hash()</code> covers every byte, the signature included: a same-key forgery has another hash (Example A&#x2019;s sibling test verifies and refuses it)."),
    ("Accepted without every signature verified", "Intake dry-runs on a complete projection: an unseeded signer is <code>UnseededActor</code> (transfer / registration arm, <code>apply_complex</code>&#x2019;s pass 2) and an unresolved UTXO address fails &#x2014; so Accepted means every signature was verified."),
    ("A Ready Tier-3 derivation of a block not extending the head", "Every Tier-3 call site &#x2014; direct extension, stored child, switch walk, restore &#x2014; derives a child of the current head; Tier 2 derives nothing. So a set bit is always read on its own ancestry."),
]
DISMISSED_HTML = "<ol>%s</ol>" % "".join("<li>%s</li>" % _md(d) for d in DISMISSED)

# Example F: the held-key skip (DEC-370)
need("fn a_re_add_skips_a_key_the_pool_already_holds()", "let t2 = transfer_by(0, 1, 1, 7, 3, TEST_TRANSFER_FEE, 1, 0);",
     "let t2_variant = transfer_by(0, 1, 1, 7, 3, TEST_TRANSFER_FEE + 1, 1, 0);", "put(&mut bc, t.as_bytes(), true, false);",
     "put(&mut bc, t2_variant.as_bytes(), true, false);", "assert_eq!(copies, 1, \"not twice\");",
     "assert!(!in_pool(&bc, t2.as_bytes()), \"the variant holds its key\");", "assert_eq!(bc.mempool.entry_count(), 2);")
EXF = [
    ("t &#x2014; node #0 &#x2192; node #0, 5, anchor 3, fee 101", "in b4; <b>and</b> in the pool, Deferred, unverified", "<code>same_key</code> with the held t (the same bytes) &#x2192; <b>skip</b>", "once, Deferred", "twice: two slots, the same bytes"),
    ("t2 &#x2014; node #0 &#x2192; node #1, 7, anchor 3, fee 101", "in b4", "<code>same_key</code> with the held t2&#x2032; (the fee is not in the key) &#x2192; <b>skip</b>", "not in the pool", "added beside t2&#x2032;: two slots, one key"),
    ("t2&#x2032; &#x2014; the same transfer at fee 102", "in the pool, Deferred, unverified", "&#x2014;", "Deferred", "Deferred"),
    ("<b>pool</b>", "2 entries", "", "<b>2 entries</b>", "4 entries"),
]

# The tests the review commit added, changed or renamed.
CR_TESTS = []
for _r, _p in ((BC, "src/api/tests/mempool_drive.rs"), (MP, "src/lib.rs")):
    _a, _b = tests_of(show(_r, HEAD[_r], _p)), tests_of(show(_r, CR_HEAD[_r], _p))
    CR_TESTS += [(n, SHORTN[_r], ("new" if n != "surviving_and_re_added_entries_are_verified_again_after_a_switch" else "new (renamed from the next row)") if n not in _a else "changed")
                 for n in _b if n not in _a or _a[n] != _b[n]]
    CR_TESTS += [(n, SHORTN[_r], "renamed (to <code>surviving_and_re_added_entries_are_verified_again_after_a_switch</code>, which also counts a re-added entry)") for n in _a if n not in _b]
assert [n for n, _, k in CR_TESTS if k.startswith("renamed")] == ["a_surviving_entry_is_verified_again_after_a_switch"]
assert sorted(n for n, _, k in CR_TESTS if k.startswith("new")) == ["a_re_add_skips_a_key_the_pool_already_holds", "an_undone_balance_block_re_adds_nothing_and_clears_the_bits",
                                                         "surviving_and_re_added_entries_are_verified_again_after_a_switch"], CR_TESTS
CR_TEST_ROWS = "".join('<tr><td class="mono">%s</td><td>%s</td><td>%s</td></tr>' % t for t in CR_TESTS)


def cr_cards():
    return "".join([
        hunk_card(BC, "src/api/mempool_drive.rs", "code review", "code review: readd_to_mempool skips a held key (DEC-370)", [T_CR, T_S1],
                  "Before <code>try_add</code>: any entry with <code>same_key(entry, tx)</code> &#x2192; the transaction is skipped; the doc gives the read-fault reason.",
                  "Step (1), every undo (switch backward walk, restore).", prod(BC, "src/api/mempool_drive.rs", "|| self", ref=CR_HEAD[BC]),
                  base=HEAD[BC], head=CR_HEAD[BC],
                  sc=scrut("info", "i", "One key scan per re-added transaction.", "&#x2264; MAX_ENTRIES <code>same_key</code> compares, RAM only, on switches only; a switch re-adds at most about 1&#xA0;000 transactions (H = 50 blocks of about 20). Mutant M25 (the skip removed) is killed.")),
        hunk_card(BC, "src/api/mempool_drive.rs", "code review", "code review: mempool_drive.rs module doc and import (P8)", [T_CR, T_S3],
                  "The Trigger A sentence: per promoted head extension, which equals once at its end; <code>same_key</code> imported.", "Docs.",
                  prod(BC, "src/api/mempool_drive.rs", "use super::duplicate::{confirms, same_key};", ref=CR_HEAD[BC]), base=HEAD[BC], head=CR_HEAD[BC]),
        hunk_card(BC, "src/api/switch.rs", "code review", "code review: switch.rs docs (P8)", [T_CR, T_S3],
                  "<code>switch_toward</code>: the expiry runs first in the commit; <code>commit_switch</code>: it reads the new head and the literal W, neither changed by the commit.", "Docs.",
                  prod(BC, "src/api/switch.rs", "", ref=CR_HEAD[BC]), base=HEAD[BC], head=CR_HEAD[BC]),
        hunk_card(MP, "src/lib.rs", "code review", "code review: mempool docs (P8)", [T_CR, T_CRATE],
                  "The crate header names each surface&#x2019;s decision (DEC-362 / 363 / 366 / 315 / 364); <code>clear</code>&#x2019;s doc: the prefix zeroed, the stream not reseeded (FR63).", "Docs; the <code>top_n</code> test (P7) is listed with the tests.",
                  prod(MP, "src/lib.rs", "", ref=CR_HEAD[MP]), base=HEAD[MP], head=CR_HEAD[MP]),
    ])


CR_NS = {r: numstat(r, HEAD[r], CR_HEAD[r], "src") for r in REPOS}
CR_ADD = sum(a for r in REPOS for a, _, _ in CR_NS[r])
CR_DEL = sum(d for r in REPOS for _, d, _ in CR_NS[r])

# --------------------------------------------------------------------------- the page
PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 7.4 review</title>
__CSS__
</head><body>
<div id="tip"></div>
<div class="layout">
<aside>
  <div class="side-h">Story 7.4</div>
  <ul>
    <li><a href="#top">Overview</a></li>
    <li><a href="#glance">At a glance</a></li>
    <li><a href="#undecided">Changes nobody decided</a></li>
    <li><a href="#algos">Implemented algorithms</a></li>
    <li><a href="#examples">Worked examples</a></li>
    <li><a href="#review">Code review</a></li>
  </ul>
  <div class="side-h">Files</div>
  <ul>__SIDEFILES__<li><a href="#f-other">tests, knowledge base, commits</a></li></ul>
  <div class="side-h">Closing</div>
  <ul>
    <li><a href="#footprint">Node footprint</a></li>
    <li><a href="#tests">Tests, mutants, gates</a></li>
    <li><a href="#findings">Findings</a></li>
    <li><a href="#checklist">Checklist</a></li>
  </ul>
</aside>
<main>
  <section id="top">
    <p class="kicker">blockchain &#xB7; mempool &#xB7; FR32, FR31, FR30, FR33, FR9 &#xB7; DEC-309, DEC-315, DEC-362..370</p>
    <h1>Story 7.4 &#x2014; Mempool drive: chain-change reconciliation and the verified-entry signature skip</h1>
    <p class="dim" style="margin-top:6px">Status: <b>done</b> &#x2014; dev-story (<code>__HEADMP__</code> / <code>__HEADBC__</code>), then the code review: 1 decision (RD1 &#x2192; DEC-370), 10 patches, 2 deferrals, 21 dismissed,
      fixed in <code>__CRMP__</code> / <code>__CRBC__</code> &#x2014; mempool PR #7, blockchain PR #50, KB PR #99.
      The mempool now follows the active chain without a timer. When a block joins the active chain (its <code>commit_block</code>), every entry FR14 would now answer
      Already-confirmed for leaves, and a competing spend of the same UTXO output becomes Deferred (step (2), DEC-362 / DEC-366). When a block leaves it (its
      <code>undo_committed_block</code>), its transactions come back as Deferred, unverified entries &#x2014; unless the pool already holds their key (DEC-370, the code review) &#x2014; and every verified bit clears (step (1), DEC-309 / DEC-364). After each
      head extension, switch or restore, every entry the next block could not include for its window leaves (step (3), DEC-363 / DEC-365). An Accepted entry is marked
      verified, and a block carrying its exact bytes on the active head skips its signature checks (DEC-364). A DEC-205 re-entry empties the pool (DEC-315). In the
      crate the stored expiry goes (<code>IndexEntry</code> 32 &#x2192; 24&#xA0;B), and <code>TopNIter</code> no longer overruns above 256 entries (DEC-368).</p>
    <p class="dim mono" style="margin-top:4px">dev-story: __RANGES__ &#xB7; code review: mempool __HEADMP__ &#x2192; __CRMP__, blockchain __HEADBC__ &#x2192; __CRBC__ &#xB7; KB <code>__BR__</code> (#99)</p>
    <div class="stats">
      <div class="stat"><span class="k">files in scope</span><span class="v">__NFILES__</span><span class="n">2 repositories (10 + 1), <code>src/</code> only; no manifest change</span></div>
      <div class="stat"><span class="k">lines (dev-story)</span><span class="v">+__ADD__ / &#x2212;__DEL__</span><span class="n">__LOGIC__ production logic; the code review +__CRADD__ / &#x2212;__CRDEL__ (mostly tests)</span></div>
      <div class="stat"><span class="k">tests</span><span class="v">+__NEWT__</span><span class="n">new or renamed; runs per scheme: blockchain __BCR0__ &#x2192; __BCR1__, mempool __MPR0__ &#x2192; __MPR1__</span></div>
      <div class="stat"><span class="k">static RAM</span><span class="v">&#x2212;1&#xA0;024</span><span class="n">B per scheme: the mempool 24&#xA0;304 &#x2192; 23&#xA0;280&#xA0;B; margins +1&#xA0;024&#xA0;B</span></div>
      <div class="stat"><span class="k">flash</span><span class="v">+__FLASHD0__</span><span class="n">B schnorr (+__FLASHD1__ / +__FLASHD2__ BLS), after the code review; node stack peak unchanged</span></div>
      <div class="stat"><span class="k">new unsafe blocks</span><span class="v">__NUNSAFE__</span><span class="n">in production code</span></div>
      <div class="stat"><span class="k">nobody decided</span><span class="v">__NUND__</span><span class="n">choices the implementation made on its own (panel), none changes a verdict</span></div>
      <div class="stat"><span class="k">mutants</span><span class="v">23 / 26</span><span class="n">killed (M25 / M26 the review&#x2019;s); M3 equivalent (guard removed), M5 / M6 equivalent (kept); mempool 4 / 4</span></div>
      <div class="stat"><span class="k">code review</span><span class="v">1 / 10 / 2</span><span class="n">decision (DEC-370) / patches / deferred to 7.5; 21 dismissed</span></div>
    </div>
    <div class="budget">
      <div class="bar"><div class="seg add" style="width:__S_CODE__%"></div><div class="seg doc" style="width:__S_DOC__%"></div>
        <div class="seg" style="width:__S_TEST__%;background:var(--muted)"></div><div class="seg misc" style="width:__S_MISC__%"></div>
        <div class="seg" style="width:__S_OTHER__%;background:var(--warn)"></div></div>
      <div class="legend"><span class="lg"><i class="add"></i>production logic __B_CODE__</span>
        <span class="lg"><i class="doc"></i>doc-comments __B_DOC__</span>
        <span class="lg"><i style="background:var(--muted)"></i>test code __B_TEST__</span>
        <span class="lg"><i class="misc"></i>comments / blank / attributes __B_MISC__</span>
        <span class="lg"><i style="background:var(--warn)"></i>other __B_OTHER__</span></div>
      <p class="note">Added lines in the two repositories&#x2019; <code>src/</code> (a line inside a file&#x2019;s <code>mod tests</code> or a test file counts as test code). Only the
        production slice is rendered as diffs; long doc-comments collapse behind a marker (hover it), long functions collapse their unchanged runs.</p>
    </div>
    <div class="callout"><b>Reading order that works.</b> <i>What does 7.4 do, and where?</i> Figure 1: six lanes &#x2014; the head extension, the switch, the restore, the verified
      bit, the non-Ready phases, the crate &#x2014; and the caller &#xD7; site table under it. <i>Was the task understood?</i> The __NUND__ choices nobody decided, each with a
      verdict; then the candidates that turned out to be decided, checked against the code. <i>Which algorithms run now?</i> Procedures A&#x2013;E. <i>How does it work on real
      values?</i> Examples A&#x2013;E on the tests&#x2019; fixtures, and the step (3) boundary table recomputed from the code&#x2019;s two comparisons. <i>What did the review change?</i> The Code review
      section: its findings, the main dismissal reasons, DEC-370&#x2019;s held-key skip with Example F, and the fix commits&#x2019; diff. Then the dev-story code cards,
      starting with <code>confirm_in_mempool</code>, <code>readd_to_mempool</code> and <code>signatures_known_valid</code>; the footprint, tests, mutants and gates close.</div>
  </section>

  <section class="b" id="glance">
    <h2>At a glance</h2>
    <div class="dia">
      <div class="dia-h">Figure 1 &#x2014; the per-block step pair (<code>derive_block</code> &#x2192; <code>commit_block</code> / <code>undo_committed_block</code>) and the three FR32 hooks</div>
      <div class="strip-legend"><span><i class="g-new"></i>new or changed in 7.4</span><span><i class="g-old"></i>existing (the story that built it)</span>
        <span><i class="g-ok"></i>result</span><span><i class="g-ev"></i>never</span><span><i class="g-loc"></i>kept / waits / local</span></div>
      __GLANCE__
      <p class="dia-c"><b>The step pair carries steps (1) and (2).</b> <code>commit_block</code> ends every applied block on every path &#x2014; the direct extension, a
        stored child, the switch&#x2019;s forward walk, the restore&#x2019;s re-apply, the FR3 pass &#x2014; so step (2) has one site. <code>undo_committed_block</code> is the
        only way a block leaves the active chain (the switch&#x2019;s backward walk and the restore&#x2019;s undo), so step (1) has one site. Both run after the last fallible
        operation, with the block&#x2019;s view still in scope: nothing is read twice, and a mempool call never fails the step. <b>Step (3) runs at completions</b>, never per
        replayed block, so a walk that fails cannot lose entries valid at the old head. <b>The verified bit</b> is set once at intake, read in <code>derive_block</code>
        before step (2) removes the entry, and cleared at every undo. Hover any box for its function and rule.</p>
    </div>
    <p class="step">Which caller reaches which site (asserted from the source)</p>
    <div class="scroll"><table class="chn" style="min-width:900px"><thead><tr><th>Path</th><th>skip lookup<br><small>derive_block</small></th><th>step (2)<br><small>commit_block tail</small></th>
      <th>step (1)<br><small>undo_committed_block tail</small></th><th>step (3)<br><small>expire_mempool</small></th><th>clear()<br><small>DEC-315</small></th></tr></thead><tbody>__MATRIX__</tbody></table></div>
  </section>

  <section class="b" id="undecided">
    <h2>Algorithmic changes nobody decided</h2>
    <p class="prose">Was the task understood? The choices about how the algorithms work that no decision (D1&#x2013;D7 = DEC-362..368), AC or requirement fixed &#x2014; read from the
      code at the branch heads (the generator asserts the lines it cites): what was chosen, who decided, the alternatives, whether it is behaviour-neutral and why, and the test.
      The verdict is this page&#x2019;s. Candidates that an AC or a decision does cover are listed after them with what the code does.</p>
    __UNDECIDED__
  </section>

  <section class="b" id="algos">
    <h2>Implemented algorithms</h2>
    <p class="prose">The procedures the code now runs, in its order (the generator asserts the order of the key lines). Each step is marked
      <span class="nm n">new</span><span class="nm c">changed</span><span class="nm u">unchanged</span> against <code>main</code>; on the right, the decisions&#x2019; and the ACs&#x2019; own words.</p>
    __ALGOS__
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <div class="dia">
      <div class="dia-h">Example A &#x2014; a block of four verified entries derived with 0 signature verifications (<code>faulty_utxo_genesis</code>: W = 16, head #3, the mint #3 holds outputs 0 = 1&#xA0;060 and 1 = 1&#xA0;040)</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Entry</th><th>Content</th><th>Block</th><th>The signature it carries</th><th>This node (pool)</th><th class="num">Replica (no pool)</th></tr></thead><tbody>__EXA__</tbody></table></div>
      <p class="dia-c">From <code>a_block_of_verified_entries_is_derived_without_verifying_them</code>. All four are submitted first: each is AcceptedToMempool, so <code>try_add(.., false, true)</code> sets its bit.
        #4 carries <code>t</code> and <code>reg</code>, #5 carries <code>cx</code> and <code>spend</code> (Tier 1 forbids a registration and a complex transaction in one block).
        In each derivation <code>signatures_known_valid</code> finds bit 6 clear, a slot, Ready, and the exact bytes verified: <b>0</b> <code>TX_SIGNATURE_VERIFICATIONS</code> on this node,
        <b>4</b> (one each) on a replica that receives the same two blocks with an empty pool, and the same <code>node_info</code>, <code>vote_engine</code> and <code>blocks</code> on both.
        Each lookup runs before its block&#x2019;s <code>commit_block</code> removes the entry; after #5 the pool is empty. Fee 101 = <code>NODE_TRANSFER_SIZE</code> (schnorr).</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example B &#x2014; a switch o4 &#x2192; n4 with a transfer and a UTXO spend in the pool (<code>faulty_utxo_genesis</code>, head o4 at #4)</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Entry</th><th>Before (head o4)</th><th>Step (1): undo o4</th><th>Step (2): commit n4 &#xB7; remove</th><th>Step (2) &#xB7; mark (3, 0)</th><th>After (head n4)</th></tr></thead><tbody>__EXB__</tbody></table></div>
      <p class="dia-c">From <code>a_switch_re_adds_the_undone_block_and_clears_every_verified_bit</code>. o4 (node #0, worth 0) spends (3, 0) into one output of 60; n4 (node #1, worth 1&#xA0;100) spends
        the same output into 30 + 30 and outranks it. The walk undoes o4 (<code>clear_verified</code>; o4&#x2019;s transaction re-added Deferred &#x2014; the pool has room), applies n4 (its transaction is not
        in the pool; a UTXO-bearing key is the exact bytes, so o4&#x2019;s variant stays; the marking finds it already Deferred), and commits at #4: step (3) with <i>s</i> = 5, W = 16 removes nothing.
        Pool: 2 entries, 228&#xA0;B &#x2192; 3 entries, 355&#xA0;B (observed); the test asserts 3 entries, the flags shown, no two entries with one key, and the same derived state as a replica without a pool.
        t and c stay ordinary (DEC-367), but must be verified again when a block includes them (<code>surviving_and_re_added_entries_are_verified_again_after_a_switch</code>: a survivor and a re-added entry, 2 verifications).</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example C &#x2014; a failed switch and its restore with a full pool (<code>zero_tip_chain</code>: W = 16, pool 16 entries / 2&#xA0;016&#xA0;B, own node #0)</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Step</th><th>What happens</th><th class="num">Entries</th><th>Evicted / removed</th></tr></thead><tbody>__EXC__</tbody></table></div>
      <p class="dia-c">From <code>a_restore_runs_through_the_step_pair_without_a_journal</code>. The test asserts: head back on z3, x4 deleted, z3&#x2019;s transaction not in the pool, every re-added x3 transaction Deferred,
        entries = surviving fillers + re-added, and fewer than 16 fillers left. Since the review&#x2019;s P2 it also asserts that x3&#x2019;s transfer won its draw and that no two entries share a key. Which fillers the seeded draws picked (112, then 110) was observed by running the test
        with a print (schnorr). No journal: the two evicted fillers do not come back. The same scenario now runs twice in <code>the_drive_is_deterministic</code> (P5), with a DEC-205 re-entry after it.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example D &#x2014; step (3) on a committed switch: W = 6, the new head #9, so the next block&#x2019;s bound is 10 &#x2212; 6 = 4</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Entry</th><th>Before (head b5, #5)</th><th>Backward walk (b5, b4 undone)</th><th>commit_switch at #9: anchor vs 4</th><th>After</th></tr></thead><tbody>__EXD__</tbody></table></div>
      <p class="dia-c">From <code>a_committed_switch_expires_at_the_new_heads_bound</code>: <code>full_w6_genesis_with_node_one</code> (#0&#x2013;#5, head b5, window 0&#x2013;5, H = 3) receives node #1&#x2019;s branch n9 &#x2026; n4 top-down;
        n4 completes it and the switch walks b5, b4 back to b3 and n4 &#x2026; n9 forward (<code>promote_replayed</code>: no expiry on the way), then commits: window 4&#x2013;9. At the old head both anchors 3 and 4
        were includable (bound 6 &#x2212; 6 = 0). The test asserts the first two rows; the re-added b4 / b5 rows were observed.</p>
      <p class="step">The rule at its boundaries &#x2014; <code>the_expiry_rule_is_the_steps_window_rule</code>, W = 6, recomputed with ports of <code>anchor_outside</code> / <code>utxo_outside</code> and checked against the test&#x2019;s expectation</p>
      <div class="scroll"><table class="vt" style="min-width:760px"><thead><tr><th>Reference</th><th class="num">Value</th><th class="num"><i>s</i></th><th>Computation</th><th>Result</th><th>The test&#x2019;s label</th></tr></thead><tbody>__BOUND__</tbody></table></div>
      <p class="dia-c">An anchor at exactly <i>s</i> &#x2212; W stays; a UTXO reference at exactly <i>s</i> &#x2212; W leaves (distance W). While <i>s</i> &lt; W nothing leaves; at <i>s</i> = W a reference to block #0 leaves
        but an anchor 0 stays. Anything at or above <i>s</i> never expires: the rule is a lower bound only (DEC-357&#x2019;s future references keep their Deferred entry). The same comparisons drive
        <code>a_head_extension_expires_what_the_next_block_cannot_include</code> (W = 6, head #6: anchors 0 and the UTXO reference 1 leave; anchors 1 and the reference 2 stay).</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example E &#x2014; D5: the competing UTXO variant marked Deferred (<code>faulty_utxo_genesis</code>, o4 arrives)</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Entry</th><th>Before (head #3)</th><th>Step (2) &#xB7; remove by <code>confirms</code></th><th>Step (2) &#xB7; <code>defer_where</code></th><th>After (head o4)</th></tr></thead><tbody>__EXE__</tbody></table></div>
      <p class="dia-c">From <code>step_two_marks_a_competing_utxo_variant_deferred</code>. All three are AcceptedToMempool at head #3 (a and b compete for (3, 0); DEC-354 lets both in). o4 includes a&#x2019;s exact bytes:
        <code>confirms</code> removes a; b spends the output o4 just spent, so FR14 would now answer Deferred for it (DEC-353): it is marked, hidden from <code>eligible_iter</code> and <code>top_n</code>,
        and keeps its verified bit &#x2014; harmless, since it cannot be included while (3, 0) is spent and any undo clears the bit. A switch that undoes o4 would revive it for FR15 (7.5).
        Row d (the review&#x2019;s P1) spends output index 0 of block 2: the same index, another block, so it stays ordinary &#x2014; the <code>block_sequence</code> half of the comparison (mutant M26).</p>
    </div>
  </section>

  <section class="b" id="review">
    <h2>Code review &#x2014; findings, DEC-370, and the fix commits</h2>
    <p class="prose">Code review 2026-11-28 (Blind Hunter, Edge Case Hunter, Acceptance Auditor; every finding checked in the code before triage): 1 decision, 10 patches, 2 deferred, 21 dismissed;
      all applied 2026-11-29. Read from the story&#x2019;s <code>Review Findings</code> (every item checked; the generator asserts each id). Fix commits: blockchain <code>__HEADBC__ &#x2192; __CRBC__</code>,
      mempool <code>__HEADMP__ &#x2192; __CRMP__</code>; KB <code>9e3b3dc</code> (DEC-370, wording) and <code>26a195f</code> (re-measured flash). Mutants M25 (the held-key skip) and M26
      (<code>shares_utxo_input</code>&#x2019;s <code>block_sequence</code> half) killed.</p>
    <div class="scroll"><table class="crd"><thead><tr><th>Id</th><th>Kind</th><th>Finding</th><th>Resolution</th></tr></thead><tbody>__CRROWS__</tbody></table></div>
    <p class="step">The main dismissal reasons &#x2014; the three that carry the skip&#x2019;s soundness</p>
    <div class="scroll"><table class="rf"><thead><tr><th>Claim</th><th>Why it does not hold</th></tr></thead><tbody>__MAINDIS__</tbody></table></div>
    <details style="margin-top:10px"><summary>All dismissals, as the story lists them (20 entries; the story counts 21, joining two in one entry)</summary>__DISMISSED__</details>
    <div class="dia" style="margin-top:16px">
      <div class="dia-h">Example F &#x2014; DEC-370: a re-add skips a key the pool already holds (<code>faulty_utxo_genesis</code>, b4 on the mint #3, then b4 undone)</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Transaction</th><th>Before the undo</th><th>Step (1) at the undo of b4</th><th>After (DEC-370)</th><th>Before DEC-370</th></tr></thead><tbody>__EXF__</tbody></table></div>
      <p class="dia-c">From <code>a_re_add_skips_a_key_the_pool_already_holds</code>. How the pool can hold t while b4 carries it: 7.3&#x2019;s intake searches the pool (no key there), then the window scan &#x2014; and
        when that read fails, <code>scan_fault</code> is remembered; the dry-run applies t at <i>h</i> + 1 (it has no duplicate check: that is the block&#x2019;s DEC-349 rule) and returns Ok, which is capped at
        Deferred and admitted (DEC-350). The same path admits t2&#x2032;, a fee variant of b4&#x2019;s t2. The test puts both entries directly (the drive reads only their bytes). When a switch undoes b4,
        step (1) clears every bit and, since DEC-370, skips t and t2: the pool keeps 2 entries. Before the fix it held t twice and t2 beside t2&#x2032; &#x2014; 4 slots, and a block assembled from both copies
        would fail I-22. The held entry stays as it is (for t2 that is the variant at fee 102). Deferred to 7.5 (W2): such an entry is never removed by step (2) and waits for expiry.</p>
    </div>
    <p class="step">Tests the review commit added, changed or renamed</p>
    <div class="scroll"><table><thead><tr><th>Test</th><th>Repo</th><th>Change</th></tr></thead><tbody>__CRTESTS__</tbody></table></div>
    <p class="step">The fix commits&#x2019; production diff (their test changes are in the table above)</p>
    <div class="review-cards">__CRCARDS__</div>
  </section>

  <section class="b" id="files">
    <h2>Per-file changes (dev-story, __BASEMP__ / __BASEBC__ &#x2192; __HEADMP__ / __HEADBC__)</h2>
    __FILES__
    <section class="filesec" id="f-other"><div class="fh"><h3>Tests, knowledge base, commits</h3><p>Listed, not diffed.</p></div>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Test file</th><th class="num">Lines</th></tr></thead><tbody>__TESTFILES__</tbody></table></div>
      <p class="prose" style="margin-top:10px">Beyond the new tests: four fixture builders in <code>api/tests/switch.rs</code> became <code>pub(super)</code> (<code>zero_tip_chain</code>,
        <code>full_w6_genesis_with_node_one</code>, <code>w6_node_one_prefix</code>, <code>seeding_balance_block</code>); the mempool&#x2019;s <code>try_add</code> calls in its tests gained the fourth argument,
        the block-view test helper went with <code>confirm_by_block_acceptance</code>, and the determinism test&#x2019;s entry tuple reads the two flags instead of <code>expiry_sequence</code>.</p>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>File</th><th class="num">Lines</th></tr></thead><tbody>__KBROWS__</tbody></table></div>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Commit</th><th>Subject</th></tr></thead><tbody>__COMMITS__</tbody></table></div>
    </section>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose">The node&#x2019;s own ELF, <code>footprint.py --scheme S --json</code> in the same checkout path: <i>before</i> on <code>main</code>, <i>after</i> on the story branches. Bytes; from
      <code>story-7-4-review.footprint.json</code>. The mempool lives in the blockchain task&#x2019;s <code>POOL</code>, so the 1&#xA0;024&#xA0;B the 24&#xA0;B <code>IndexEntry</code> saves
      (128 &#xD7; 8) show in static RAM, <code>chain_pool</code> and the margin in every scheme. The node stack peak does not move: the node does not drive a switch on its deepest measured
      path; the probe&#x2019;s <code>receive_block</code> / <code>initialize_from_storage</code> frames grow by 16 / 8 / 0&#xA0;B and <code>process_genesis</code> by 8 / 8 / 0&#xA0;B. <i>After</i> is the
      re-measure after the code review (flash +2&#xA0;824 / +2&#xA0;764 / +2&#xA0;788&#xA0;B; it was +2&#xA0;804 / +2&#xA0;744 / +2&#xA0;744&#xA0;B at dev-story). Step (3) costs about 1&#xA0;&#xB5;s per call over 128 entries on the host. Change tinted by effect: <span style="color:var(--warn)">worse</span> / <span style="color:var(--ok)">better</span>.</p>
    <div class="scroll"><table class="fp"><thead>
      <tr><th></th><th class="num grp" colspan="3">schnorr</th><th class="num grp" colspan="3">bls-min-sig</th><th class="num grp" colspan="3">bls-min-pk</th></tr>
      <tr><th>Metric</th>__FPSUB__</tr></thead><tbody>__FOOTPRINT__</tbody></table></div>
  </section>

  <section class="b" id="tests">
    <h2>Tests, mutants, gates</h2>
    <p class="prose">Runs per scheme, after the code review: blockchain __BCR0__ &#x2192; __BCR1__ (16 new, all in <code>api/tests/mempool_drive.rs</code>: 14 at dev-story, 2 from the review), mempool __MPR0__ &#x2192; __MPR1__ (8 new, 3 renamed, 2 removed:
      <code>expiry_sequence_follows_anchor_dependencies</code>, <code>try_add_records_expiry_sequence</code>). Static <code>#[test]</code> counts: blockchain __BC0__ &#x2192; __BC1__, mempool __MP0__ &#x2192; __MP1__.
      Every new or renamed test:</p>
    <div class="scroll"><table><thead><tr><th>Test</th><th>File</th><th>Asserts (its doc-comment)</th></tr></thead><tbody>__TESTROWS__</tbody></table></div>
    <p class="step">The mutation pass (sources backed up, byte-compared, restored with a fresh mtime): 26 blockchain mutants (24 at dev-story, 2 at the review), 23 killed, 3 equivalent</p>
    <div class="scroll"><table><thead><tr><th>Mutant</th><th>Change</th><th>Result</th></tr></thead><tbody>__MUTANTS__</tbody></table></div>
    <p class="step">Gates (AC10, per scheme S &#x2208; {schnorr, bls-min-sig, bls-min-pk}, under <code>bash -c</code>), as the Completion Notes and PR bodies report them</p>
    <div class="scroll"><table><thead><tr><th>Repository</th><th>Gate</th><th>Result</th></tr></thead><tbody>__GATES__</tbody></table></div>
  </section>

  <section class="b" id="findings">
    <h2>Findings &#x2014; what this page found, and what became of it</h2>
    <p class="prose">This page&#x2019;s first version (on the dev-story heads) found no defect in the code: every hook sits where D4 puts it, after the last fallible operation; the skip is consulted only
      on paths that extend the head; the three rule changes are exact equivalences. It found two problems in the records and the test coverage; the code review fixed both. The code defect the review
      found (RD1, a duplicate re-add through 7.3&#x2019;s read fault) this page had missed: its card 6 relied on the blockchain keeping keys unique, which DEC-370 now makes true on the re-add path.</p>
    <div class="scroll"><table class="rf"><thead><tr><th>Kind</th><th>Finding</th></tr></thead><tbody>__DEFECTS__</tbody></table></div>
    <p class="step">AC test items thinner than the AC text</p>
    <div class="scroll"><table class="rf"><thead><tr><th>AC</th><th>Asks for</th><th>Dev-story</th><th>After the review</th></tr></thead><tbody>__ACGAPS__</tbody></table></div>
  </section>

  <section class="b" id="checklist">
    <h2>Reviewer checklist</h2>
    <ol class="checklist">
      <li><label><input type="checkbox"><span>DEC-364 soundness: a bit is set only at Accepted, cleared at <b>every</b> undo, and read only in derivations that extend the head (no other <code>apply_transaction</code> caller has a slot). Agree?</span></label></li>
      <li><label><input type="checkbox"><span>Step (2) and step (1) sit after every fallible operation of their half (<code>commit_block</code> after the vote apply; <code>undo_committed_block</code> after its last <code>Err</code>).</span></label></li>
      <li><label><input type="checkbox"><span>Step (3) is not reached from <code>promote_replayed</code>: a forward walk that fails leaves every entry valid at the old head (D4 (c)).</span></label></li>
      <li><label><input type="checkbox"><span>FR33 at re-add: own transactions always win (Case 2), the walk order decides the rest (panel). Acceptable as non-consensus pool policy?</span></label></li>
      <li><label><input type="checkbox"><span>A failed switch leaves every entry unverified (D3 + D4). Accept the re-verification cost, or record it?</span></label></li>
      <li><label><input type="checkbox"><span>DEC-370: the held-key skip uses <code>same_key</code> (for a registration, DEC-358&#x2019;s key with its sponsor) and keeps the held entry. Enough, given a registered key never reaches the pool?</span></label></li>
      <li><label><input type="checkbox"><span>7.5 carries the two deferrals: promote D5 marks and re-added spends after a switch (FR15); note the read-fault Deferred entry that only expiry removes.</span></label></li>
      <li><label><input type="checkbox"><span>Merge order: mempool #7 with or before blockchain #50 (path dependency, <code>try_add</code>&#x2019;s arity); KB #99.</span></label></li>
    </ol>
  </section>

  <footer>Generated by <code>story-7-4-review.gen.py</code> from git (the story branches against the story&#x2019;s baselines), the story file and the footprint JSON; the step (3) boundary
    table recomputed with ports of the code&#x2019;s comparisons. Local working file, not published.</footer>
</main>
</div>
__JS__
</body></html>
"""

rep = {
    "__CSS__": CSS, "__JS__": JS, "__RANGES__": RANGES, "__BR__": BR,
    "__NFILES__": str(NFILES), "__ADD__": nb(ADD), "__DEL__": nb(DEL), "__LOGIC__": nb(B["code"]),
    "__NEWT__": str(len(NEW_TESTS)), "__NUNSAFE__": str(NUNSAFE), "__HEADBC__": HEAD[BC], "__HEADMP__": HEAD[MP], "__CRBC__": CR_HEAD[BC], "__CRMP__": CR_HEAD[MP],
    "__BASEBC__": BASE[BC], "__BASEMP__": BASE[MP], "__CRADD__": nb(CR_ADD), "__CRDEL__": nb(CR_DEL), "__CRROWS__": CR_ROW_HTML,
    "__MAINDIS__": "".join("<tr><td><b>%s</b></td><td>%s</td></tr>" % m for m in MAIN_DISMISSED), "__DISMISSED__": DISMISSED_HTML,
    "__EXF__": tbody(EXF), "__CRTESTS__": CR_TEST_ROWS, "__CRCARDS__": cr_cards(),
    "__BC0__": str(TC[BC][0]), "__BC1__": str(TC[BC][1]), "__MP0__": str(TC[MP][0]), "__MP1__": str(TC[MP][1]),
    "__BCR0__": str(RUNS[BC][0]), "__BCR1__": str(RUNS[BC][1]), "__MPR0__": str(RUNS[MP][0]), "__MPR1__": str(RUNS[MP][1]),
    "__S_CODE__": "%.2f" % seg("code"), "__S_DOC__": "%.2f" % seg("doc"), "__S_TEST__": "%.2f" % seg("tests"),
    "__S_MISC__": "%.2f" % seg("misc"), "__S_OTHER__": "%.2f" % seg("other"), "__B_CODE__": nb(B["code"]), "__B_DOC__": nb(B["doc"]),
    "__B_TEST__": nb(B["tests"]), "__B_MISC__": nb(B["misc"]), "__B_OTHER__": nb(B["other"]), "__NUND__": str(len(UNDECIDED)),
    "__FLASHD0__": nb(FLASH_D[0]), "__FLASHD1__": nb(FLASH_D[1]), "__FLASHD2__": nb(FLASH_D[2]),
    "__FPSUB__": FPSUB, "__FOOTPRINT__": footprint_rows(), "__GLANCE__": glance(), "__MATRIX__": matrix_rows(),
    "__UNDECIDED__": nd_html(), "__ALGOS__": algos_html(),
    "__EXA__": tbody(EXA), "__EXB__": tbody(EXB), "__EXC__": tbody(EXC), "__EXD__": tbody(EXD), "__BOUND__": bound_rows(), "__EXE__": tbody(EXE),
    "__FILES__": files_html(), "__SIDEFILES__": SIDE_FILES, "__TESTFILES__": TESTFILE_ROWS,
    "__KBROWS__": KB_ROWS, "__COMMITS__": COMMIT_ROWS, "__TESTROWS__": test_rows(),
    "__MUTANTS__": "".join('<tr><td><b>%s</b></td><td>%s</td><td><span class="vp %s">%s</span></td></tr>' % (m, c, k, r) for m, c, r, k in MUTANT_ROWS),
    "__GATES__": GATE_ROWS, "__DEFECTS__": DEFECT_ROWS, "__ACGAPS__": AC_GAP_ROWS,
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
print("wrote", OUT, len(page), "bytes; budget:", B, "tests:", {SHORTN[r]: v for r, v in TC.items()}, "undecided:", len(UNDECIDED))

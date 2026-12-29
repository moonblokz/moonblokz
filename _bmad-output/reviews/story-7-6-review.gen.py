#!/usr/bin/env python3
"""Generates story-7-6-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 7.6: the
circulating currency as one exact running total (DEC-384..387), served as
chain-info identifier 2, read below the head by a per-evaluation walk at every
subgroup seed site, and DEC-388's FR50 clause in `vote_seeded_below`.
State: done. Dev-story on `story-7-6-circulating-currency` in two code
repositories (configuration #16, blockchain #52) and the KB (moonblokz-info
#101), then the code review (RD1 -> DEC-390, RD2 -> DEC-391, superseded by
DEC-393, RD3 -> DEC-392, P1-P17) in blockchain b9ee38e and cca69c2.

Code lines come verbatim from git (`<main baseline>..<dev-story head>` per
repository, scoped to src/; git -U3 hunks of production code only) and, for
the "Code review" section, `<dev-story head>..<review head>` (08ac29e ->
cca69c2). The at-a-glance figure, the procedures, the panel and the worked
examples describe the final code: their cited lines are asserted at the review
head. The shared
helpers, the CSS / JS scaffolding and the diagram / procedure helpers are
copied verbatim from story-7-5-review.gen.py lines 97-500 (which took them from
story-7-3 / 7-7 / 7-2 and read the same story-6-17 / story-6-12 / story-7-1
constants). Footprint numbers come from story-7-6-review.footprint.json
('main' = main, 'branch' = the dev-story heads, 'review' = the final heads,
same checkout path). The worked-example totals are the test's own literals and assertions
(`api/tests/currency.rs` `currency_chain` and its tests, asserted below
against the source at the blockchain head) and are recomputed here from the
block contents. The dev-story mutation table is that run (25 mutants,
transcribed); the final table is parsed from story-7-6-review.mutation.log and
the gates from story-7-6-review.gates.log (both at cca69c2).
Run: python3 -I story-7-6-review.gen.py
"""
import ast, difflib, json, re, subprocess

WS = __file__.rsplit("/", 1)[0]
BC = WS + "/moonblokz-blockchain"
CF = WS + "/moonblokz-configuration"
KB = WS + "/moonblokz-info"
OUT = WS + "/story-7-6-review.html"
FPJ = WS + "/story-7-6-review.footprint.json"
STORY = WS + "/_bmad-output/implementation-artifacts/7-6-circulating-currency-chain-info.md"
BR = "story-7-6-circulating-currency"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo] + list(args), text=True)


def short(repo, ref):
    return git(repo, "rev-parse", "--short", ref).strip()


REPOS = (BC, CF)
# The story's baselines (story file, "Baselines"): the diff runs from them, not from a moving main.
BASE = {BC: "2c44778", CF: "529ca62"}
HEAD = {BC: "08ac29e", CF: "405bf3d"}
CR_HEAD = {BC: "cca69c2", CF: "405bf3d"}     # the review head (b9ee38e, then cca69c2: DEC-393); configuration unchanged
READ = CR_HEAD
SCOPE = {BC: ("src",), CF: ("src", "tools/config-encoder/src")}
NAME = {BC: "moonblokz-blockchain", CF: "moonblokz-configuration"}
SHORTN = {BC: "blockchain", CF: "configuration"}
PRN = {BC: "#52", CF: "#16"}

for r in REPOS:
    assert short(r, BASE[r]) == BASE[r] and short(r, HEAD[r]) == HEAD[r], r
    assert git(r, "merge-base", "--is-ancestor", BASE[r], HEAD[r]) == "", r
    assert git(r, "merge-base", "--is-ancestor", HEAD[r], CR_HEAD[r]) == "", r
    assert short(r, BR) == CR_HEAD[r], (r, short(r, BR))                # the branch has not moved since this page was built

# =========================================================================== verbatim from story-7-5-review.gen.py lines 97-500 (show / src / src_cr, the shared helpers, the CSS / JS scaffolding, the diff budget, the diagram and procedure helpers)
def show(repo, ref, path):
    try:
        return subprocess.check_output(["git", "-C", repo, "show", "%s:%s" % (ref, path)], text=True,
                                       stderr=subprocess.DEVNULL).split("\n")
    except subprocess.CalledProcessError:
        return []


def src(repo, path):
    return "\n".join(show(repo, HEAD[repo], path))


def src_cr(repo, path):
    return "\n".join(show(repo, READ[repo], path))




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
SRC = {r: numstat(r, BASE[r], HEAD[r], *SCOPE[r]) for r in REPOS}
ADD = sum(a for r in REPOS for a, _, _ in SRC[r])
DEL = sum(d for r in REPOS for _, d, _ in SRC[r])
NFILES = sum(len(SRC[r]) for r in REPOS)
B = budget()
COMMITS = [(SHORTN[r], c.split(" ", 1)) for r in REPOS
           for c in git(r, "log", "--reverse", "--format=%h %s", "%s..%s" % (BASE[r], HEAD[r])).strip().split("\n")]
KB_COMMITS = [("info", c.split(" ", 1)) for c in git(KB, "log", "--reverse", "--format=%h %s", "main..%s" % BR).strip().split("\n")]
NS_KB = numstat(KB, "main", BR)
TC = {r: (count_tests(r, BASE[r]), count_tests(r, HEAD[r])) for r in REPOS}
RUNS = {BC: (713, 728), CF: (72, 73)}      # cargo test, per scheme (configuration lib; its encoder 32 -> 33)
TC_CR = count_tests(BC, CR_HEAD[BC])
assert TC[BC][1] - TC[BC][0] == 11 and TC_CR - TC[BC][0] == RUNS[BC][1] - RUNS[BC][0] == 15, (TC, TC_CR)


def _prod_text(repo, ref, path):
    t = "\n".join(show(repo, ref, path))
    return t.split("\nmod tests")[0]


NUNSAFE = sum(_prod_text(r, HEAD[r], p).count("unsafe {") - _prod_text(r, BASE[r], p).count("unsafe {")
              for r in REPOS for _, _, p in SRC[r] if p.endswith(".rs"))

# --------------------------------------------------------------------------- sources at the head (asserted lines)
_STEP = src_cr(BC, "src/api/step.rs")
_SW = src_cr(BC, "src/api/switch.rs")
_WIN = src_cr(BC, "src/api/window.rs")
_PROP = src_cr(BC, "src/api/proposer.rs")
_CC = src_cr(BC, "src/api/chain_config.rs")
_ACQ = src_cr(BC, "src/api/acquisition.rs")
_FWD = src_cr(BC, "src/api/forward.rs")
_SUP = src_cr(BC, "src/api/support.rs")
_FACT = src_cr(BC, "src/api/fact.rs")
_EVI = src_cr(BC, "src/api/evidence.rs")
_AU = src_cr(BC, "src/available_utxo.rs")
_T = src_cr(BC, "src/api/tests/currency.rs")
_TE = src_cr(BC, "src/api/tests/evidence.rs")
_TF = src_cr(BC, "src/api/tests/fact.rs")
_TW = src_cr(BC, "src/api/tests/window.rs")
_CFL = src_cr(CF, "src/lib.rs")
_RST = src_cr(BC, "src/api/restart.rs")
_TC = src_cr(BC, "src/api/tests/crediting.rs")
_STY = open(STORY, encoding="utf-8").read()


def in_order(text, start, keys):
    i = text.index(start)
    for k in keys:
        j = text.index(k, i)
        i = j


def has(text, *frags):
    for f in frags:
        assert f in text, f


# The final code (review head cca69c2) the figure, the procedures and the panel describe.
# currency_delta: the creator term for every non-exempt block (DEC-393), None on unparsable transactions (P7)
in_order(_STEP, "pub(super) fn currency_delta(", ["dropped_unspent: u128,\n) -> Option<(u128, u128)> {", "let mut removed = dropped_unspent;",
                                                 "if !is_fr36_exempt(view) {", "if view.payload_type() != PAYLOAD_TYPE_TRANSACTION {",
                                                 "let is_genesis_zero = view.sequence() == 0;", "for tx in view.transactions()?.iter() {",
                                                 "added += u128::from(nt.amount());", "removed += u128::from(reg.registration_price());",
                                                 "&& cx.input_count() == 0", "Some((added, removed))"])
assert "credited" not in _STEP[_STEP.index("pub(super) fn currency_delta("):_STEP.index("Some((added, removed))")]
# commit: the delta before the vote step, the assignment in the tail
in_order(_STEP, "pub(super) fn commit_block(", ["let currency = match derivation.currency_drop {",
                                               "match currency_delta(view, derivation.replay_reward, dropped).and_then(",
                                               "return Err(ProcessingError::StorageRead);", "match self.run_vote_step(view, idx, false",
                                               "self.circulating_currency = total;"])
has(_STEP, "currency_drop: projection.complete.then_some(0),", "chain_info: self.chain_info_snapshot(projection.complete),")
# undo: the pre-read in undo_active_head; the same delta; the debit at its 7.2 place (DEC-393)
in_order(_SW, "pub(super) fn undo_active_head(", ["let hold_exit = self.hold_exit_slot(", "let dropped_unspent = self.dropped_unspent_of(idx, entry.sequence())?;",
                                                 "let creator = self.undo_committed_block("])
in_order(_SW, "fn undo_committed_block(", ["dropped_unspent: u128,", "let (added, removed) = currency_delta(&view, reward, dropped_unspent).ok_or(())?;",
                                          ".ok_or(())?;", "self.node_info.move_seed_source(*owner, *source);",
                                          "if !is_fr36_exempt(&view) && self.node_info.is_seeded(view.creator()) {",
                                          "self.circulating_currency = remaining_currency;"])
# tail_judgement: one rule with unspent_of (want_sum, served, a set bit; P4 / P5)
in_order(_WIN, "pub(super) fn tail_judgement(", ["want_sum: bool,", "let class = classify_tail_drop(", "if class == TailObligation::Utxo {",
                                                "let sums = want_sum", ".has_available_utxo(dropped)", "self.scan_dropping_block(dropped, fee)?",
                                                "Ok((obligation, if sums { unspent } else { 0 }))"])
has(_WIN, "self.tail_judgement(dropped, served, false)")
in_order(_WIN, "fn build_active_set(&mut self)", ["match self.build_active_set_over(self.active_chain_head_idx, bottom, true) {",
                                                 "self.circulating_currency = self.node_info.balance_total() + unspent", "None => self.reentry_due = true,"])
in_order(_WIN, "pub(super) fn build_active_set_over(", ["sum: bool,", "if sum && self.blocks.has_available_utxo(cur) == Some(true) {", "unspent_sum(&view,",
                                                       "return Some(unspent);", "None\n    }"])
in_order(_WIN, "pub(super) fn recount_currency(", ["let mut total = self.node_info.balance_total();", "for _ in 0..w {", "total += self.unspent_of(cur).ok()?;"])
in_order(_WIN, "pub(super) fn dropped_unspent_of(", ["let Some(target) = seq.checked_sub(w) else {", "return Ok(0);", "self.ancestor_at(idx, target)"])
in_order(_AU, "pub(crate) fn unspent_sum(", ["if view.payload_type() != PAYLOAD_TYPE_TRANSACTION {", "return Some(0);", ".filter(|(i, _)| available(*i))"])
# the walk: the drop first, then the block (P3, DEC-136)
in_order(_PROP, "pub(super) fn circulating_currency_at(", ["let mut total = if maintained {", "self.recount_currency(top)?",
                                                          "if cur == idx {", "return Some(exposed_currency(total));", "if entry.sequence() <= floor {",
                                                          "return None;", "let dropped_unspent = self.dropped_unspent_of(cur, entry.sequence()).ok()?;",
                                                          "self.block_currency_delta(cur, dropped_unspent)?",
                                                          "total = total.checked_sub(added)?.checked_add(removed)?;"])
in_order(_PROP, "fn block_currency_delta(", ["dropped_unspent: u128", "self.view_retained(idx, &mut buf)?", "currency_delta(&view, reward, dropped_unspent)"])
in_order(_PROP, "pub(super) fn rank_subgroup(", ["live: (u32, bool),", ") -> Result<Option<usize>, ()> {", ".circulating_currency_at(live.0, parent, live.1)", ".ok_or(())?;"])
has(_SUP, "let currency = self.circulating_currency_at(self.active_chain_head_idx, parent, true)?;")
has(_FACT, ".circulating_currency_at(tip, p_idx, projection.complete)", "self.build_active_set_over(p_idx, s.saturating_sub(w), false);")
has(_EVI, "(tip, projection.complete),", "self.vote_seeded_below(n, p, w, projection)", "self.build_active_set_over(parent, p.saturating_sub(w), false);")
# chain-info ID 2: served like ID 1 (DEC-390)
has(_CC, "circulating_currency: exposed_currency(self.circulating_currency),", "u64::try_from(total).unwrap_or(u64::MAX)",
    "(chain_info::CIRCULATING_CURRENCY, []) => {")
assert "active_set.is_valid()" not in _CC
in_order(_ACQ, "pub(super) fn vote_seeded_below(", ["projection.complete", ".checked_sub(w)", ".is_some_and(|bottom| bottom >= projection.vote_seed_from)",
                                                   "&& self.node_info.is_seeded(node))", "|| node >= projection.first_segment_registration"])
in_order(_ACQ, "pub(crate) fn run_processing_pass(", ["self.circulating_currency = 0;", "let mut dropped_unspent = 0u128;",
                                                     "self.tail_judgement(*dropped, projection.complete, true)", "if derivation.currency_drop.is_some() {",
                                                     "derivation.currency_drop = Some(dropped_unspent);"])
in_order(_FWD, "pub(super) fn judge_head_extension(", ["let mut dropped_unspent = 0u128;", "self.tail_judgement(dropped, true, true)",
                                                      "if derivation.currency_drop.is_some() {", "derivation.currency_drop = Some(dropped_unspent);"])
in_order(_RST, "pub fn initialize_from_storage(", ["if self.reentry_due {", "self.reentry_due = false;", "self.reenter_after_failed_restore(now);",
                                                  "let driver_best = self.connect_side_branches();"])
has(_CFL, "pub const CIRCULATING_CURRENCY: u8 = 2;", "const CHAIN_INFO_ARITY: [u8; 2] = [0, 0];")

# --------------------------------------------------------------------------- tooltips
TIPS = [
    ("pub(super) fn currency_delta(", "DEC-384: the one definition of a block's change to the circulating currency; the commit adds it, the undo and the below-head walk subtract it."),
    ("let mut removed = dropped_unspent;", "DEC-384: the unspent outputs of block s - W, which leave the logical window with this block."),
    ("if credited {", "Dev-story only: the creator term followed the credit's seeded condition (DEC-391), withdrawn by DEC-393 at cca69c2 - FR50 covers node #0 too."),
    ("added += u128::from(nt.amount());", "FR54 (d): block #0's self-transfer is the mint (credited without a debit)."),
    ("removed += u128::from(reg.registration_price());", "The registration price is debited and credited to nobody: a burn."),
    ("&& cx.input_count() == 0", "An FR51 carry-forward: its outputs are new money in the window (unbound until 9.5)."),
    ("let currency = match derivation.currency_drop {", "DEC-385: None inside a window-anchored pass (not maintained); Some(drop) in a complete projection."),
    ("let credited = !is_fr36_exempt(view) && self.node_info.is_seeded(view.creator());", "Dev-story only (DEC-391); removed by DEC-393 - every creator is seeded on an FR50-valid segment."),
    ("return Err(ProcessingError::StorageRead);", "DEC-387: a failed checked u128 operation is an impossible state on an FR50-complete chain; mapped to the local error, never evidence."),
    ("self.circulating_currency = total;", "The infallible commit tail: the new total lands with the credit and the bits."),
    ("let dropped_unspent = self.dropped_unspent_of(idx, entry.sequence())?;", "The undo's read of block s - W, before the undo's own read buffer exists (the liveness / hold-exit precedent)."),
    ("let credited = !is_fr36_exempt(&view) && self.node_info.is_seeded(view.creator());", "Dev-story / review only (DEC-391); DEC-393 restored the 7.2 debit after the seed-source moves."),
    ("self.circulating_currency = remaining_currency;", "The undo's infallible tail."),
    ("let sums = served && class == TailObligation::Utxo;", "Only a Utxo-class block holds outputs; a chain-config, balance or registration block carries none."),
    ("Ok((obligation, if served { unspent } else { 0 }))", "The sum is returned only where the total is maintained (a complete projection)."),
    ("self.circulating_currency = self.node_info.balance_total() + unspent;", "DEC-385: every Ready entry recounts inside the active set's existing window walk; a failed walk leaves both stale and the set invalid."),
    ("pub(super) fn build_active_set_over(&mut self, top: u32, bottom: u32) -> Option<u128> {", "Now also returns the walked blocks' unspent amounts; the in-pass evidence and fact callers ignore it."),
    ("if self.blocks.has_available_utxo(cur) == Some(true) {", "The UTXO half reads nothing extra: the view is the walk's own read; only blocks with a set bit are summed."),
    ("if view.payload_type() != PAYLOAD_TYPE_TRANSACTION {", "A non-transaction block holds no output: 0, even with a stray set bit."),
    ("pub(super) fn recount_currency(&self, top: u32) -> Option<u128> {", "DEC-385: the stateless recount for an exact seed check in a window-anchored pass (and Story 7.9's pre-Ready re-check)."),
    ("let mut total = if maintained {", "DEC-386: the maintained total where the projection is complete, else a recount at the top."),
    ("if entry.sequence() <= floor {", "idx is not on top's ancestry: None (local), never a value."),
    ("total = total.checked_sub(added)?.checked_add(removed)?;", "DEC-386: each block above idx is undone arithmetically, nothing is carried."),
    ("let dropped_unspent = self.dropped_unspent_of(idx, seq).ok()?;", "The drop's read first, then the block's own: two sequential frames, never nested (DEC-136)."),
    (") -> Result<Option<usize>, ()> {", "Ok(None) = empty A' (evidence: EvidenceSubgroup); Err = the currency is unreadable (local)."),
    ("let currency = self.circulating_currency_at(self.active_chain_head_idx, parent, true)?;", "In Ready the walk starts at the active head; None = not evaluable."),
    ("circulating_currency: (!self.is_ready() || self.active_set.is_valid())", "Dev-story only: ID 2 declined in Ready while the active set was invalid; replaced by DEC-390 (a failed Ready-entry walk re-enters)."),
    ("circulating_currency: exposed_currency(self.circulating_currency),", "DEC-390: ID 2 is served by the same rule as ID 1 - no active-set gate."),
    ("None => self.reentry_due = true,", "DEC-390: a failed Ready-entry walk (shared by the active set and the recount) asks for the DEC-205 re-entry."),
    ("self.reenter_after_failed_restore(now);", "DEC-390: a restart consumes a pending re-entry at its root, as receive_block and compare_and_switch do."),
    ("let sums = want_sum", "Code review P4 / P5: the drop is summed by the same rule as unspent_of (a set bit), only for a caller that wants it and where served."),
    ("Ok((obligation, if sums { unspent } else { 0 }))", "The sum is returned only when it was taken."),
    ("if sum && self.blocks.has_available_utxo(cur) == Some(true) {", "Code review P10: only the Ready entry sums; the in-pass evidence and fact callers pass false."),
    ("&& self.node_info.is_seeded(node))", "Code review P12: DEC-388's bound needs a seeded node; a node the segment never seeded stays not-known (trusted)."),
    ("for tx in view.transactions()?.iter() {", "Code review P7: a transaction block whose transactions do not parse is a local failure (None), never a partial delta."),
    ("total += self.unspent_of(cur).ok()?;", "Code review P11: sums cannot overflow a u128 (<= 2^102); only the subtractions are checked."),
    ("u64::try_from(total).unwrap_or(u64::MAX)", "DEC-387: the exposed value is clamped, never wrapped."),
    (".is_some_and(|bottom| bottom >= projection.vote_seed_from)", "DEC-388: p - W >= a + H, so FR50 gave every node a seed event in [p - W, p - 1] above a + H."),
    ("self.circulating_currency = 0;", "DEC-385: a genesis-anchored pass maintains the total from block #0."),
    ("derivation.currency_drop = Some(dropped_unspent);", "The caller that judged the drop fills in its unspent sum."),
    ("pub const CIRCULATING_CURRENCY: u8 = 2;", "Chain-info identifier 2, arity 0: permanent once a chain's bytecode names it."),
]

# --------------------------------------------------------------------------- tags
ADD_T = ("add", "added", None)
MOD_T = ("mod", "modified", None)
DEL_T = ("del", "removed", None)
TD = ("fr", "per-block delta", "DEC-384: one byte-level delta, the logical window.")
TM = ("fr", "maintenance", "DEC-385: complete projections only; Ready-entry recount.")
TW = ("fr", "below-head walk", "DEC-386: walked per evaluation, nothing carried.")
TX = ("fr", "u128, clamped", "DEC-387: exact total, min(total, u64::MAX) exposed.")
T5 = ("fr", "FR50 vote clause", "DEC-388: every vote seeded at p - W >= a + H.")
TI = ("fr", "chain-info ID 2", "FR56: the circulating currency served to chain programs.")


def prod(repo, path, ref=None):
    lines = show(repo, ref or HEAD[repo], path)
    t = next((i + 1 for i, l in enumerate(lines) if l.startswith("mod tests")), 10 ** 9)

    def pred(h):
        st = int(re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", h).group(1))
        return st < t
    return pred


FILES = [
    ("f-step", BC, "src/api/step.rs", "step.rs &#x2014; the delta and the commit", [MOD_T, TD, TM, TX],
     "<code>currency_delta</code> (new); <code>commit_block</code> applies it before the vote step and assigns in the tail; the derivation snapshots ID 2 and says whether the total is maintained.",
     "Every per-block step: head extension, switch replay, FR3 pass, genesis."),
    ("f-sw", BC, "src/api/switch.rs", "switch.rs &#x2014; the undo", [MOD_T, TD],
     "<code>undo_active_head</code> pre-reads block <i>s</i> &#x2212; <i>W</i>&#x2019;s sum; <code>undo_committed_block</code> subtracts the same delta and decides the creator debit once, up front.", "The switch walk and the restore."),
    ("f-win", BC, "src/api/window.rs", "window.rs &#x2014; the drop&#x2019;s read and the recounts", [MOD_T, TD, TM],
     "<code>tail_judgement</code> (the FR51 obligation and the drop&#x2019;s sum from one read), <code>unspent_of</code>, <code>dropped_unspent_of</code>, <code>scan_dropping_block</code>, <code>recount_currency</code>; <code>build_active_set_over</code> returns the window&#x2019;s unspent sum.",
     "The head extension, the FR3 pass, the undo, the walk, every Ready entry."),
    ("f-prop", BC, "src/api/proposer.rs", "proposer.rs &#x2014; the walk and the ranking", [MOD_T, TW, TX],
     "<code>circulating_currency_at(top, idx, maintained)</code> replaces the stub; <code>block_currency_delta</code>; <code>rank_subgroup</code> takes the live position and returns <code>Result&lt;Option&lt;usize&gt;, ()&gt;</code>.", "Every subgroup seed."),
    ("f-cc", BC, "src/api/chain_config.rs", "chain_config.rs &#x2014; chain-info ID 2", [MOD_T, TI, TX],
     "<code>ChainInfoSnapshot</code> (node count + currency), <code>chain_info_snapshot</code>, <code>exposed_currency</code>; <code>ProjectionChainInfo</code> serves ID 2.", "Every configuration read under a bound source."),
    ("f-acq", BC, "src/api/acquisition.rs", "acquisition.rs &#x2014; the pass and DEC-388", [MOD_T, TM, T5],
     "The pass starts the total at 0 and passes the drop&#x2019;s sum; <code>vote_seeded_below</code> gains the FR50 clause.", "<code>run_processing_pass</code>; the in-pass evidence and fact checks."),
    ("f-fwd", BC, "src/api/forward.rs", "forward.rs &#x2014; the extension&#x2019;s drop", [MOD_T, TD], "<code>judge_head_extension</code> passes the drop&#x2019;s sum to the derivation.", "Ready extension, stored child, switch replay."),
    ("f-sup", BC, "src/api/support.rs", "support.rs &#x2014; emission and intake", [MOD_T, TW], "<code>in_subgroup_at</code> walks from the head; a failed walk is <code>None</code>.", "FR12 emission, FR26 support intake."),
    ("f-evi", BC, "src/api/evidence.rs", "evidence.rs &#x2014; the evidence check", [MOD_T, TW, T5], "<code>evidence_members</code> passes <code>(tip, projection.complete)</code>; the trusted-zone test passes <code>w</code>.", "The four Tier-3 sites."),
    ("f-fact", BC, "src/api/fact.rs", "fact.rs &#x2014; the twin round seed", [MOD_T, TW, T5], "The currency after <code>P</code> walked from the tip, before the pass&#x2019;s set is built.", "Twin fact rule 6."),
    ("f-mod", BC, "src/api/mod.rs", "api/mod.rs &#x2014; fields", [MOD_T, TM, TX], "<code>circulating_currency: u128</code>; <code>BlockDerivation.chain_info</code> / <code>currency_drop</code>.", "&#x2014;"),
    ("f-gen", BC, "src/api/genesis.rs", "genesis.rs &#x2014; constructor and genesis", [MOD_T, TM], "<code>init</code> / <code>new</code> write the field; genesis starts it at 0.", "&#x2014;"),
    ("f-ti", BC, "src/api/transaction_intake.rs", "transaction_intake.rs &#x2014; intake&#x2019;s snapshot", [MOD_T, TI], "The intake dry-run takes the head&#x2019;s snapshot; <code>currency_drop: None</code>.", "FR14 intake."),
    ("f-au", BC, "src/available_utxo.rs", "available_utxo.rs &#x2014; the per-block sum", [MOD_T, TD], "<code>unspent_sum</code> (new); stale module docs fixed.", "Every recount and drop."),
    ("f-ni", BC, "src/node_info.rs", "node_info.rs &#x2014; the balance half", [MOD_T, TM], "<code>balance_total</code> (new, <code>u128</code>).", "Every recount."),
    ("f-appr", BC, "src/approval.rs", "approval.rs &#x2014; the stub removed", [DEL_T, TW], "<code>CIRCULATING_CURRENCY_STUB</code> and its doc.", "&#x2014;"),
    ("f-cfg", CF, "src/lib.rs", "configuration lib.rs &#x2014; identifier 2", [MOD_T, TI], "<code>chain_info::CIRCULATING_CURRENCY = 2</code>, <code>CHAIN_INFO_ARITY = [0, 0]</code>.", "The VM host&#x2019;s arity check; the encoder."),
]


def files_html():
    out = []
    for fid, repo, path, title, tags, what, why in FILES:
        c = hunk_card(repo, path, "dev-story", (path.split("/")[-1] if repo == BC else "%s/%s" % (SHORTN[repo], path)), tags, what, why, prod(repo, path))
        out.append('<section class="filesec" id="%s"><div class="fh"><h3>%s</h3><span class="badge">%s</span></div>%s</section>' % (fid, title, SHORTN[repo], c))
    return "".join(out)


_listed = {(r, p) for _, r, p, *_ in FILES}
TEST_PATHS = [(r, p, a, d) for r in REPOS for a, d, p in SRC[r] if (r, p) not in _listed]
assert all("/tests/" in p or p.endswith("tests.rs") or p.startswith("tools/") for _, p, _, _ in TEST_PATHS), TEST_PATHS
TESTFILE_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (SHORTN[r], p, a, d) for r, p, a, d in TEST_PATHS)
KB_ROWS = "".join('<tr><td>info</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (p, a, d) for a, d, p in NS_KB)
COMMIT_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td>%s</td></tr>' % (r, h, esc(s)) for r, (h, s) in COMMITS + KB_COMMITS)
SIDE_FILES = "".join('<li><a href="#%s">%s</a></li>' % (fid, path.split("/")[-1] + ("" if repo == BC else " (%s)" % SHORTN[repo])) for fid, repo, path, *_ in FILES)
RANGES = " &#xB7; ".join("%s %s &#x2192; %s (PR %s)" % (SHORTN[r], BASE[r], HEAD[r], PRN[r]) for r in REPOS)

# --------------------------------------------------------------------------- footprint
FP = json.load(open(FPJ, encoding="utf-8"))
SCHEMES = ("schnorr", "bls-min-sig", "bls-min-pk")
FPB = {s: FP[s]["main"] for s in SCHEMES}
FPDEV = {s: FP[s]["branch"] for s in SCHEMES}     # the dev-story heads
FPA = {s: FP[s]["review"] for s in SCHEMES}       # the final heads (cca69c2)
for s in SCHEMES:
    assert FPB[s]["scheme"] == FPA[s]["scheme"] == FPDEV[s]["scheme"] == s
    assert FPA[s]["budget"]["stack_ok"] and FPA[s]["budget"]["margin"] >= 0, s
_d = lambda f, a=FPA: [f(a[s]) - f(FPB[s]) for s in SCHEMES]
assert _d(lambda x: x["blockchain"]["ram"]) == [16, 16, 16]
assert _d(lambda x: x["node"]["peak"]) == [0, 408, 8]
assert [FPA[s]["budget"]["margin"] for s in SCHEMES] == [20922, 21556, 20872]
assert _d(lambda x: x["node"]["flash"]) == [3876, 3452, 3876]
assert _d(lambda x: x["node"]["flash"], FPDEV) == [3640, 3528, 3604]
assert _d(lambda x: x["node"]["peak"], FPDEV) == [0, 208, 8]
assert [FPDEV[s]["budget"]["margin"] for s in SCHEMES] == [20922, 21806, 20872]
assert FPA["bls-min-sig"]["blockchain"]["stack"]["initialize_from_storage"] - FPDEV["bls-min-sig"]["blockchain"]["stack"]["initialize_from_storage"] == 40
FLASH_D = _d(lambda x: x["node"]["flash"])
MARGIN_D = _d(lambda x: x["budget"]["margin"])

FP_ROWS = [
    ("Binary size (node flash)", lambda x: x["node"]["flash"], "lower", ""),
    ("blockchain flash (probe)", lambda x: x["blockchain"]["flash"], "lower", "sub"),
    ("Static RAM (<code>.data + .bss + .uninit</code>)", lambda x: x["node"]["ram_static"], "lower", ""),
    ("blockchain task <code>POOL</code> (<code>chain_pool</code>)", lambda x: x["node"]["chain_pool"], "lower", "sub"),
    ("probe <code>SLOT</code> (the <code>Blockchain</code> alone)", lambda x: x["blockchain"]["ram"], "lower", "sub"),
    ("Blockchain stack peak (node ELF, from the task poll)", lambda x: x["node"]["peak"], "lower", ""),
    ("blockchain task poll frame", lambda x: x["node"]["poll_frame"], "lower", "sub"),
    ("Core 0 main stack required (1.25 &#xD7; peak)", lambda x: x["budget"]["stack_required"], "lower", "sub"),
    ("264&#xA0;KB margin", lambda x: x["budget"]["margin"], "higher", ""),
    ("Largest <code>MAX_NODES</code> that fits (<code>max_nodes_fit</code>)", lambda x: x["budget"]["max_nodes_fit"], "higher", ""),
    ("probe entry point: <code>receive_block</code>", lambda x: x["blockchain"]["stack"]["receive_block"], "lower", ""),
    ("probe entry point: <code>initialize_from_storage</code> (the restart pass)", lambda x: x["blockchain"]["stack"]["initialize_from_storage"], "lower", ""),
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
    a = lane("A &#xB7; Every Ready entry", "genesis, every FR3 pass, the DEC-205 re-entry", ["blockchain"],
             nd("old", "Ready entry", "<code>establish_snake_chain_window</code>", "Root walk, reclamation, trim, raise_floor, then the active set (Story 6.4).", "Stories 9.1 / 6.4"),
             nd("new", "One window walk", "<code>build_active_set_over(head, tail, true)</code>", "The walk reads every window block anyway (active set); with sum = true (the Ready entry only, P10) it also sums the available UTXO amounts of each block with a set bit (unspent_sum on the same view). No extra read.", "DEC-385"),
             nd("new", "Recount", "total = <code>balance_total()</code> + window unspent", "Sigma of every balance (u128) plus the walk's unspent sum; the maintained value is overwritten, equal after a genesis-anchored pass. Relies on FR50 coverage (9.3 binds its content).", "DEC-385"),
             stk(nd("ok", "Walk ok", "total exact at the head", "Every Ready node holds an exact total."),
                 nd("loc", "A read fails", "<code>reentry_due</code> &#x2192; DEC-205 re-entry", "Consumed at receive_block, compare_and_switch and initialize_from_storage: the node re-enters collecting instead of keeping a stale total.", "DEC-390")))
    b = lane("B &#xB7; Each block", "commit adds, undo subtracts the same delta", ["blockchain"],
             nd("new", "The drop", "<code>tail_judgement(s &#x2212; W, served, want_sum)</code>", "One read of the dropping block serves the FR51 obligation and the sum of its unspent outputs: read when the fee is compared or (want_sum and served) a bit is set - the same rule as unspent_of (P4).", "DEC-384"),
             nd("old", "derive_block", "checks + transaction effects", "Snapshots chain-info (ID 1 and now ID 2) at the pre-state; currency_drop = Some(0) when complete, None in a window-anchored pass.", "Stories 6.0 / 7.2"),
             nd("new", "currency_delta", "+ mined + replay (non-exempt) + #0 mint + carry-forward outputs &#x2212; prices &#x2212; drop",
                "One byte-level function, no seeded condition (DEC-393: FR50 covers node #0 too); None on unparsable transactions (P7).", "DEC-384"),
             stk(nd("new", "commit_block", "total += added &#x2212; removed (checked u128)", "Computed before the vote step; a failure is local (StorageRead); assigned in the infallible tail.", "DEC-387"),
                 nd("new", "undo_committed_block", "total &#x2212;= added &#x2212; removed", "The drop pre-read in undo_active_head; the creator debit at its Story 7.2 place.", "DEC-384")))
    c = lane("C &#xB7; Below the head (the seeds)", "open_approval &#xB7; evaluate_support &#xB7; on_chain_support_holds &#xB7; evidence &#xB7; twin fact", ["blockchain"],
             nd("old", "Seed site", "currency after <code>p &#x2212; 1</code> (twin: after <code>P</code>)", "At most H below the live position in every caller (FR58).", "DEC-192"),
             nd("new", "Start", "maintained total, or a recount at the top", "Ready / complete projection: self.circulating_currency at the active head or the step's tip. A window-anchored pass's exact check: recount_currency(tip) (at most W reads).", "DEC-385 / DEC-386"),
             nd("new", "Walk", "<code>circulating_currency_at(top, idx, maintained)</code>", "Per block above idx: its drop's read first, then its own read (block_currency_delta), one buffer at a time (P3); total -= delta. Nothing carried.", "DEC-386"),
             stk(nd("ok", "Value", "<code>min(total, u64::MAX)</code> &#x2192; subgroup_seed / twin_seed", "Clamped, never wrapped.", "DEC-387"),
                 nd("loc", "Unreadable", "local", "rank_subgroup Err, in_subgroup_at None, the fact rule's Err: never EvidenceSubgroup.")))
    d = lane("D &#xB7; Chain-info and the pass", "ProjectionChainInfo, vote_seeded_below", ["blockchain", "configuration"],
             nd("new", "Identifier 2", "<code>chain_info::CIRCULATING_CURRENCY</code>", "Arity 0; allocated and served in the same change.", "FR56"),
             stk(nd("ok", "Served", "Ready, the step's pre-state, a genesis-anchored pass", "The same rule as ID 1 (DEC-390): exact wherever served, served = maintained."),
                 nd("loc", "Declined", "window-anchored pass, side-block Tier 2, Collecting", "A check reading it is skipped (DEC-340).")),
             nd("new", "DEC-388", "<code>vote_seeded_below</code>: p &#x2212; W &#x2265; a + H and the node seeded &#x2192; vote seeded", "FR50 gave every node a seed event in [p - W, p - 1] above a + H; a node the segment never seeded stays not-known (P12).", "DEC-388"))
    return '<div class="ag">%s</div>' % (a + b + c + d)


# --------------------------------------------------------------------------- algorithms
def fn(x):
    return ' <span class="fn">%s</span>' % x


ALGOS = [
    ("A", "The per-block delta", ["step.rs"],
     ol([("n", "<i>added</i> = 0, <i>removed</i> = the unspent sum of block <i>s</i> &#x2212; <i>W</i> (the caller&#x2019;s)." + fn("currency_delta")),
         ("n", "A block that is not FR36-exempt: <i>added</i> += <code>mined_amount</code> + the replay reward (no seeded condition: on an FR50-valid segment every creator is seeded, DEC-393)."),
         ("n", "Not a transaction block: done. A transaction block whose transactions do not parse: None, a local failure (P7)."),
         ("n", "Block #0: every node transfer&#x2019;s amount is added (the FR54 (d) mint)."),
         ("n", "Every registration outside block #0: its <code>registration_price</code> is removed (burned)."),
         ("n", "Every zero-input complex transaction: the amounts of all its outputs, UTXO and balance, are added."),
         ("n", "Transfers, complex transactions with inputs and fees contribute nothing (they move value between balances, outputs and the creator)."),
         ]) + '<span class="bd">Pure, RAM only, over the caller&#x2019;s view; u128 sums (&#x2264; 2&#xB9;&#x2070;&#xB2;, no overflow).</span>',
     spec("DEC-384 / AC1", [("m", "&#x201C;+ mined_amount + replay reward (non-exempt) + FR54 (d) + outputs of zero-input complex &#x2212; &#x3A3; registration_price &#x2212; set-bit amounts of block s &#x2212; W&#x201D;"),
                            ("m", "DEC-393: no seeded condition (the dev-story&#x2019;s DEC-391 refinement withdrawn)"),
                            ("m", "&#x201C;the logical window, never the physical tail&#x201D;")])),
    ("B", "The drop&#x2019;s read", ["window.rs"],
     ol([("u", "Classify block <i>s</i> &#x2212; <i>W</i> in RAM: chain-config / seed source / Utxo / none." + fn("tail_judgement")),
         ("c", "Utxo class: resolve the custodian fee under the pre-state source; declined &#x2192; no fee (not judged)."),
         ("n", "<code>sums</code> = <code>want_sum</code> and served and a bit is set &#x2014; the same rule as <code>unspent_of</code> (P4); <code>tail_obligation</code>&#x2019;s callers pass <code>want_sum = false</code> (P5)."),
         ("n", "Read the block once (its own frame) if a fee is to be compared or a sum is taken." + fn("scan_dropping_block")),
         ("u", "Obligation: Utxo if an available output exceeds the fee, else none; other classes unchanged."),
         ("n", "Return the sum when taken, else 0."),
         ]) + '<span class="bd">At most one read per step, shared with DEC-330&#x2019;s obligation; a failed read is local.</span>',
     spec("AC1", [("m", "&#x201C;share the read tail_obligation already makes&#x201D;"), ("m", "&#x201C;when tail_obligation does not read &#x2026; the helper still reads for the sum if a bit is set&#x201D; (since P4)")])),
    ("C", "Commit and undo", ["step.rs", "switch.rs"],
     ol([("n", "Commit: if <code>currency_drop</code> is Some(<i>drop</i>): new total = total + added &#x2212; removed (checked); a failure (or None from the delta) inverts the transactions and returns StorageRead." + fn("commit_block")),
         ("u", "The vote step, the creator credit, the seed-source moves, the bits."),
         ("n", "Assign the new total in the infallible tail."),
         ("n", "Undo: <code>undo_active_head</code> reads <i>drop</i> = unspent of block <i>s</i> &#x2212; <i>W</i> on the block&#x2019;s own ancestry (0 while <i>s</i> &lt; <i>W</i>)." + fn("dropped_unspent_of")),
         ("n", "remaining = total &#x2212; added + removed (checked, before any effect); the creator debit stays at its Story 7.2 place, after the seed-source moves (DEC-393)." + fn("undo_committed_block")),
         ("n", "Assign the remaining total in the undo&#x2019;s tail."),
         ]),
     spec("DEC-384 / DEC-387", [("m", "&#x201C;the commit adds it, the undo subtracts it&#x201D;"), ("m", "&#x201C;u128 with checked arithmetic; a failed operation is an impossible state, a local error&#x201D;")])),
    ("D", "The Ready-entry recount", ["window.rs", "node_info.rs"],
     ol([("u", "<code>establish_snake_chain_window</code>: root walk, reclamation, trim, raise_floor."),
         ("c", "<code>build_active_set_over(head, tail, true)</code>: per block, add its creator; with <code>sum</code>, if a bit is set, add <code>unspent_sum</code> of the same view (the in-pass callers pass false, P10)." + fn("build_active_set_over")),
         ("n", "On success: total = <code>balance_total()</code> + the walk&#x2019;s unspent sum. On a failed walk: <code>reentry_due = true</code> &#x2014; the DEC-205 re-entry (DEC-390)." + fn("build_active_set")),
         ("n", "The roots consume it: <code>receive_block</code>, <code>compare_and_switch</code>, and now <code>initialize_from_storage</code>." + fn("initialize_from_storage")),
         ]),
     spec("DEC-385 / DEC-390", [("m", "&#x201C;every Ready entry recounts inside build_active_set&#x2019;s existing window walk (no extra read)&#x201D;"), ("m", "&#x201C;a failed Ready-entry walk escalates to the DEC-205 re-entry&#x201D;")])),
    ("E", "The value below the live position", ["proposer.rs", "window.rs"],
     ol([("n", "Start: the maintained total if <code>maintained</code>, else <code>recount_currency(top)</code>: balances + unspent of the <i>W</i> blocks ending at top, reading only blocks with a set bit." + fn("circulating_currency_at")),
         ("n", "From top down: at idx &#x2192; return min(total, u64::MAX); a block at or below idx&#x2019;s sequence without meeting idx &#x2192; None."),
         ("n", "Each block above idx: its drop&#x2019;s read (<code>dropped_unspent_of</code>), then its own read in a separate frame (<code>block_currency_delta</code>, P3); total &#x2212;= added &#x2212; removed (checked)." + fn("block_currency_delta")),
         ("c", "<code>rank_subgroup</code>: Err when the walk fails (local), Ok(None) for an empty A&#x2019;; <code>in_subgroup_at</code>: None; the fact rule: Err (local)." + fn("rank_subgroup")),
         ]) + '<span class="bd">At most H blocks (2H for Story 7.9), up to two reads per block, one block buffer at a time. Host: 429&#xA0;ns at depth 3 (release, memory backend, dev-story head).</span>',
     spec("DEC-386", [("m", "&#x201C;walked per evaluation, nothing carried&#x201D;"), ("m", "&#x201C;A failed read is local at every site, never evidence&#x201D;")])),
    ("F", "Chain-info identifier 2", ["chain_config.rs", "configuration lib.rs"],
     ol([("n", "<code>chain_info_snapshot(served)</code>: None where not served; else the node count and min(total, u64::MAX) &#x2014; the same rule for both identifiers (DEC-390)." + fn("chain_info_snapshot")),
         ("c", "<code>ProjectionChainInfo</code> answers ID 1 and ID 2 from the snapshot; any None records a decline."),
         ("u", "The step snapshots at its pre-state (served = projection.complete); intake at the head&#x2019;s post-state; side-block Tier 2 passes None."),
         ]),
     spec("AC4 / DEC-390", [("m", "&#x201C;served in Ready &#x2026; in the per-block step at the pre-state; declined in a window-anchored pass, at side-block Tier 2, in Collecting&#x201D;"), ("m", "&#x201C;no active-set gate&#x201D;")])),
    ("G", "DEC-388&#x2019;s clause", ["acquisition.rs"],
     ol([("u", "A complete projection &#x2192; seeded."),
         ("n", "<i>p</i> &#x2212; <i>W</i> &#x2265; <code>vote_seed_from</code> (= <i>a</i> + <i>H</i>) and the node seeded &#x2192; seeded: FR50 gave every node a seed event in [<i>p</i> &#x2212; <i>W</i>, <i>p</i> &#x2212; 1]; a never-seeded node shows the premise failed (P12)." + fn("vote_seeded_below")),
         ("u", "Registered in the segment, or a current seed source in [<i>a</i> + <i>H</i>, <i>p</i>) &#x2192; seeded."),
         ]),
     spec("DEC-388", [("m", "&#x201C;every node&#x2019;s vote counts as seeded at p &#x2212; 1 when p &#x2212; W &#x2265; a + H&#x201D;"), ("e", "The seeded-node condition: code review P12 (panel)")])),
]


def algos_html():
    return "".join('<div class="alg"><h4>%s. %s <span class="fn">&#x2192; %s</span></h4><div>%s</div>%s</div>'
                   % (k, title, " &#xB7; ".join(esc(t) for t in cards), steps, sp) for k, title, cards, steps, sp in ALGOS)


# --------------------------------------------------------------------------- algorithmic changes nobody decided
has(_TW, "assert_same_nodes(&j, &direct);", "(0, CURRENCY, 0, 1),")
has(_TE, "node 2's pointer at `p`, `p − W ≥ vote_seed_from` (the fixture's `a + H`): exact")
has(_TF, ".find(|&(_, j)| j >= 1 && order(j) != order(0))")
has(_T, "fn a_restart_consumes_a_pending_re_entry()", "fn the_window_bound_needs_a_seeded_node()", "fn a_failed_ready_entry_walk_asks_for_the_re_entry()")
UNDECIDED_NOTE = ("<p class=\"note\"><b>Withdrawn after the review.</b> The dev-story made the creator term follow the credit&#x2019;s seeded condition (DEC-391) for two Story 6.14 fixtures "
                  "whose balance replays omitted node #0 &#x2014; an FR50-invalid segment. The Project Lead withdrew it (DEC-393, cca69c2): FR50 covers node #0 too, so the fixtures now replay it "
                  "and the delta has no seeded condition. The dev-story&#x2019;s &#x201C;ID 2 declines while the active set is invalid&#x201D; is now a decided rule the other way (DEC-390).</p>")
UNDECIDED = [
    ("The Ready-entry recount sums only blocks with a set bit; a non-transaction block sums to 0", "neutral",
     "<code>build_active_set_over</code> (with <code>sum</code>) calls <code>unspent_sum</code> only when <code>has_available_utxo</code>; <code>unspent_sum</code> returns 0 for any payload type but a transaction block, even with a stray bit.",
     "Nobody.", "Parse every block; treat a stray bit on a non-transaction block as a local failure.", "Equal on every honest chain (only transaction blocks carry outputs); the stray-bit case only arises in a test that sets a bit on a chain-config block by hand.",
     "<code>a_window_anchored_joiner_reads_the_founders_total</code> (#10&#x2019;s outputs in the recounted window), <code>a_horizon_block_keeps_its_available_utxo_bits</code>; M9, M15, M31", ["window.rs", "available_utxo.rs"]),
    ("<code>tail_judgement</code> sums the drop by the same rule as <code>unspent_of</code>, only for a caller that wants it", "neutral",
     "<code>let sums = want_sum &amp;&amp; served &amp;&amp; has_available_utxo(dropped)</code>: any block with a set bit is read for the sum (the dev-story read only a Utxo-class block); <code>tail_obligation</code>&#x2019;s callers (FR12&#x2019;s <code>extension_preserves</code>, the approval step) pass <code>want_sum = false</code>, so they pay no read for a sum they discard.",
     "Code review P4 / P5 (one definition; the review&#x2019;s call, not a Project Lead decision).", "The dev-story&#x2019;s Utxo-class-only read (two definitions of one quantity); always summing (a new read and error path for FR12 callers).",
     "One rule for the drop on every path (apply, undo, walk); the sum is 0 for a block without outputs either way.",
     "<code>an_undo_restores_the_total_exactly</code>, <code>the_walk_reproduces_the_total_at_each_position</code>; M8, M19, M24", ["window.rs"]),
    ("A failed checked <code>u128</code> operation, or an unparsable transaction block, in the commit is <code>ProcessingError::StorageRead</code>", "neutral",
     "Before the vote step, <code>commit_block</code> inverts the transactions and returns <code>StorageRead</code> when <code>currency_delta</code> returns None (P7) or total + added &#x2212; removed fails; the undo and the walk map the same cases to their own local failure.",
     "DEC-387 fixed &#x201C;a local error&#x201D;; the variant and the None case (P7) are the implementation&#x2019;s.", "A new <code>ProcessingError</code> variant (more code); a panic; a partial delta (the dev-story&#x2019;s silent skip of an unparsable block).",
     "A local error never deletes a block (FR16); unreachable on an FR50-valid chain.", "none (unreachable)", ["step.rs"]),
    ("DEC-388&#x2019;s window bound also needs the node seeded", "safer; nobody",
     "<code>vote_seeded_below</code> answers true under the bound only if <code>is_seeded(node)</code>: a node the segment never seeded shows that FR50&#x2019;s premise failed, so it stays not-known and the check is trusted rather than judged on an unknown vote.",
     "Code review P12 (a patch, not a Project Lead decision).", "DEC-388 as written (a false <code>Invalid</code> could delete a block on an FR50-invalid segment).",
     "No change on an FR50-valid segment (every node is seeded); on an invalid one the old trusted fallback stays.", "<code>the_window_bound_needs_a_seeded_node</code>; M29", ["acquisition.rs"]),
    ("Only the Ready entry sums in <code>build_active_set_over</code>", "neutral",
     "A <code>sum</code> flag: the Ready entry passes true; the FR3 pass&#x2019;s evidence and fact checks, which rebuild the set at <code>p &#x2212; 1</code>, pass false and parse no outputs.",
     "Code review P10.", "Sum on every call and discard it (wasted parsing, and a parse failure newly invalidating the membership set).", "The in-pass membership build is exactly as before 7.6.", "M9 (the Ready-entry sum)", ["window.rs", "evidence.rs", "fact.rs"]),
    ("A restart consumes a pending re-entry at its root", "neutral",
     "DEC-390 fixed &#x201C;consumed at the roots that can enter Ready&#x201D;; built: <code>initialize_from_storage</code> checks <code>reentry_due</code> after the drive, re-enters (<code>reenter_after_failed_restore</code>) and only then connects side branches; <code>receive_block</code> and <code>compare_and_switch</code> already consumed it; <code>process_genesis</code> does not (its total is maintained from block #0 anyway, and a set flag is consumed at the next call).",
     "DEC-390 (the root list is the implementation&#x2019;s).", "Leave it for the next <code>receive_block</code> (a Ready node with a stale total in between).", "A failed recount at a restart&#x2019;s Ready entry re-enters at once; the bls-min-sig node peak +200&#xA0;B (the restart root now links the re-entry path).",
     "<code>a_restart_consumes_a_pending_re_entry</code>, <code>a_failed_ready_entry_walk_asks_for_the_re_entry</code>; M27, M30", ["restart.rs", "window.rs"]),
    ("The evidence exact-zone test&#x2019;s node-2 variant now pins DEC-388", "neutral",
     "<code>a_window_anchored_pass_checks_its_exact_zone</code> uses a synthetic projection with <code>vote_seed_from: 0</code> and <code>p &#x2212; W = a = 0</code>; under DEC-388 its node-2 case (pointer at <code>p</code>) is exact, so the variant moved out of the trusted list into an explicit exact assertion (its message names <code>vote_seed_from</code>, P13).",
     "Follows from DEC-388.", "Rebuild the fixture with a realistic <code>vote_seed_from = a + H</code>.", "The pointer rule below the bound is still pinned by the &#x201C;node #0 not vote-seeded&#x201D; variant; an isolated test of it is Story 7.9&#x2019;s (deferred).", "the test itself; M13", ["acquisition.rs"]),
    ("The twin-round test searches an opener whose round order differs", "neutral (test)",
     "<code>the_round_seed_is_bound_to_the_openers_rank</code> required <code>order(0) != order(j)</code> as a precondition; with the real currency the first lower-ranked opener collided (three members: one seed order in six). The test now picks the first opener whose round differs.",
     "Nobody.", "Change the fixture&#x2019;s values.", "The test still pins that the carried rank selects the round&#x2019;s order.", "the test itself", ["fact.rs"]),
    ("An FR50-invalid segment&#x2019;s unseeded actors are not mirrored", "deferred (9.3)",
     "On a segment whose balance replays omit a node, its effects (a creator credit, a transfer, a balance output, the registration debit) move &#x3A3; balances without moving the delta, and the Ready-entry recount omits its true balance.",
     "DEC-393 (FR50 covers every node; such a segment is invalid) and DEC-392 (9.3 closes it); recorded in deferred-work.", "Mirror every gate in the delta (code for an invalid chain only, DEC-393&#x2019;s rejected option).", "Such a chain&#x2019;s balances already differ from a genesis-anchored node&#x2019;s; 9.3 makes it refused.", "none", ["step.rs"]),
    ("The walk refuses a position it cannot reach", "neutral",
     "<code>circulating_currency_at</code> returns None when it passes idx&#x2019;s sequence without meeting idx (not on top&#x2019;s ancestry), or when an entry or read is missing.",
     "Nobody (D3 fixed &#x201C;a failed read is local&#x201D;).", "Return the value at the nearest ancestor.", "Every caller maps None to its local failure.", "<code>an_unreadable_currency_is_local_at_the_ranking</code>, the subgroup-helper test; M14, M21 (M26, the bound <code>&lt;=</code> &#x2192; <code>&lt;</code>, is equivalent)", ["proposer.rs"]),
]


def nd_html():
    vcls = {"safer; nobody": "as", "neutral": "as", "neutral (test)": "as", "deferred (9.3)": "st"}
    items = "".join(
        '<article class="und%s"><h4><span class="vp dev">nobody decided</span> %s <span class="vp %s">verdict: %s</span></h4><dl>'
        '<dt>What was chosen</dt><dd>%s</dd><dt>Who decided</dt><dd>%s</dd><dt>Alternatives</dt><dd>%s</dd>'
        '<dt>Consequence</dt><dd>%s</dd><dt>Test</dt><dd>%s</dd><dt>Code</dt><dd>%s</dd></dl></article>'
        % (" st" if vcls[v] == "st" else "", t, vcls[v], v, ch, who, alt, cons, test, " &#xB7; ".join(cards) or "&#x2014;")
        for t, v, ch, who, alt, cons, test, cards in UNDECIDED)
    return UNDECIDED_NOTE + '<h3 class="ndh">Undecided &#x2014; %d choices the implementation made on its own</h3><div class="unds">%s</div>' % (len(UNDECIDED), items)


# --------------------------------------------------------------------------- worked examples
def tbody(rows):
    return "".join("<tr>%s</tr>" % "".join(c if c.startswith("<td") else "<td>%s</td>" % c for c in r) for r in rows)


def need(text, *frags):
    for f in frags:
        assert f in text, f


# The fixture's literals (asserted against the test source) and the derived totals.
need(_T, "let mut totals = std::vec![CURRENCY as u128, founder.circulating_currency];",
     "Some((0, 1 + (1 + CX_FEE) + CX_FEE)),", "&[Ok(1), Ok(1 + CX_FEE)],",
     "let tx = utxo_tx(4, &[(3, 1, 1 + CX_FEE)], None, &[Err((0, 1))]);",
     "6 => w6_balance_block(Some(&founder), seq, prev),", "7 => w6_config_anchor_block(seq, prev),",
     "9 => register(seq, prev, 1, 0x31),", "let tx = utxo_tx_vote(1, 10, &[], Some((0, 1 + 5 + CX_FEE)), &[Ok(1), Ok(5)]);",
     "assert_eq!(totals[6], base + reward, \"#6: a balance replay\");",
     "base + 2 * reward - u128::from(TEST_REGISTRATION_PRICE) - 1,",
     "for seq in (8..=10usize).rev() {", "for (seq, block) in chain.iter().enumerate().skip(7) {",
     "for block in &chain[2..] {", "pass.circulating_currency = 777;")
CURRENCY, CX, REWARD, PRICE, W, H = 1_000_000_000, 1_000, 100, 100, 6, 3
# Per block: (seq, content, added, removed-without-drop, outputs (amount, spent-by), drop's unspent)
BLK = {2: ("clean: a node #0 transfer to itself of 0, its fee to the creator (node #0)", 0, 0),
       3: ("mint: node #0 pays 1 + 1&#xA0;001 + fee 1&#xA0;000 into outputs 1 and 1&#xA0;001", 0, 0),
       4: ("spend output 1 of #3 (1&#xA0;001) into node #0&#x2019;s balance (1), fee 1&#xA0;000", 0, 0),
       5: ("clean", 0, 0), 6: ("balance replay of node #0 (FR50)", REWARD, 0), 7: ("chain-config replay (FR49)", REWARD, 0),
       8: ("clean", 0, 0), 9: ("registration of node 1, price 100", 0, PRICE),
       10: ("mint: node #0 pays 1 + 5 + fee 1&#xA0;000 into outputs 1 and 5", 0, 0)}
UNSPENT = {3: 1, 10: 6}            # after #4 spends #3's output 1, its output 0 (1) stays unspent; #10's two outputs stay
DROP = {s: UNSPENT.get(s - W, 0) if s >= W else 0 for s in BLK}
TOT = {1: CURRENCY}
for s in range(2, 11):
    TOT[s] = TOT[s - 1] + BLK[s][1] - BLK[s][2] - DROP[s]
assert TOT[6] == CURRENCY + 100 and TOT[7] == CURRENCY + 200 and TOT[9] == CURRENCY + 200 - 100 - 1 and TOT[10] == TOT[9]


def _z(s):
    return "dropped" if s <= 10 - W else "window"


EXA = []
for s in range(2, 11):
    content, add, rem = BLK[s]
    drop = ("block #%d (%s)" % (s - W, "unspent %d" % DROP[s] if DROP[s] else "no unspent output")) if s >= W else "&#x2014; (s &lt; W)"
    d = add - rem - DROP[s]
    EXA.append(("<td class=\"n\">#%d</td>" % s, content, drop, '<td class="m">%s</td>' % ("+%d" % d if d > 0 else ("&#x2212;%d" % -d if d < 0 else "0")),
                '<td class="res">%s</td>' % nb(TOT[s])))

EXB = [
    ("<td class=\"n\">#10</td>", "head", '<td class="res">%s</td>' % nb(TOT[10]), "window [5, 10]; #10&#x2019;s outputs 1 and 5 unspent"),
    ("undo #10", "&#x2212; (0 &#x2212; 0 &#x2212; drop of #4: 0)", '<td class="res">%s</td>' % nb(TOT[9]), "#10&#x2019;s bits cleared: its outputs were never counted below #10"),
    ("undo #9", "&#x2212; (0 &#x2212; price 100 &#x2212; drop of #3: 1) = +101", '<td class="res">%s</td>' % nb(TOT[8]), "#3&#x2019;s output 0 (1) is back in the window [3, 8]; node #0 gets the price back (the fee nets out: it was also its credit)"),
    ("undo #8", "&#x2212; 0", '<td class="res">%s</td>' % nb(TOT[7]), "as deep as a switch may go with the root at #2 (switch_admitted)"),
]
EXC = [
    ("start at #10", "maintained total", "&#x2014;", '<td class="res">%s</td>' % nb(TOT[10])),
    ("block #10", "own read; its drop #4 has no bit (RAM, no read)", "added 0, removed 0", '<td class="res">%s</td>' % nb(TOT[10])),
    ("block #9", "own read; its drop #3 has a bit set &#x2192; one read: unspent 1", "added 0, removed 100 + 1", '<td class="res">%s</td>' % nb(TOT[8])),
    ("block #8", "own read; its drop #2 has no bit", "added 0, removed 0", '<td class="res">%s</td>' % nb(TOT[7])),
    ("at #7", "return min(total, u64::MAX)", "4 block reads", '<td class="res">%s</td>' % nb(TOT[7])),
]
SUM_BAL = TOT[10] - UNSPENT[10]
EXD = [
    ("Founder (genesis-anchored, maintained)", "&#x3A3; balances %s + window [5, 10] unspent 6" % nb(SUM_BAL), '<td class="res">%s</td>' % nb(TOT[10])),
    ("FR3 pass over #0..=#10 on a fresh node whose stale total was 777", "reset to 0 at the pass start, then every block&#x2019;s delta (#0: + the mint)", '<td class="res">%s</td>' % nb(TOT[10])),
    ("Joiner on #2..=#10 (a = 2, W + H = 9 blocks)", "not maintained in the pass; Ready entry: &#x3A3; balances %s (node #0 seeded at #6) + #10&#x2019;s unspent 1 + 5" % nb(SUM_BAL), '<td class="res">%s</td>' % nb(TOT[10])),
    ("Chain-info ID 2 on both", "min(total, u64::MAX)", '<td class="res">%s</td>' % nb(TOT[10])),
]

# Example E: the clamp past 2^64 (the_total_is_exact_and_the_exposed_value_clamped, at the review head)
need(_T, "let past = u128::from(u64::MAX) + 5;", "let b11 = w6_clean_block(11, chain[10].view().hash(), 1);",
     "assert_eq!(founder.circulating_currency, past, \"#11 nets zero\");", "founder.circulating_currency_at(head, ten, true),",
     "for _ in 0..3 {", "past + u128::from(TEST_REGISTRATION_PRICE) + 1,")
PAST = 2 ** 64 - 1 + 5
EXE = [
    ("set by hand", "total = u64::MAX + 5 (exact u128)", '<td class="res">%s</td>' % nb(PAST), "ID 2 and every seed read min(total, u64::MAX) = %s" % nb(2 ** 64 - 1)),
    ("extend #11", "a clean block; drops #5 (no bit): delta 0", '<td class="res">%s</td>' % nb(PAST), "&#x2014;"),
    ("walk #11 &#x2192; #10", "&#x2212; #11&#x2019;s delta (0)", '<td class="res">%s</td>' % nb(PAST), "returned clamped: %s" % nb(2 ** 64 - 1)),
    ("undo #11, #10", "&#x2212; 0, &#x2212; 0", '<td class="res">%s</td>' % nb(PAST), "&#x2014;"),
    ("undo #9", "&#x2212; (0 &#x2212; price 100 &#x2212; drop of #3: 1) = +101", '<td class="res">%s</td>' % nb(PAST + 101), "exact past 2&#x2076;&#x2074;: never wrapped, never refused"),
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
for _r, _p in ((BC, "src/api/tests/currency.rs"), (CF, "src/tests.rs"), (CF, "tools/config-encoder/src/lib.rs")):
    _old = set(tests_of(show(_r, BASE[_r], _p)))
    _lines = show(_r, HEAD[_r], _p)
    for _n in tests_of(_lines):
        if _n not in _old:
            NEW_TESTS.append((_n, SHORTN[_r] + " " + _p.replace("src/", ""), _md(doc_of(_lines, _n)) or "&#x2014;"))
assert len(NEW_TESTS) == 11 + 1 + 1, [t[0] for t in NEW_TESTS]


def test_rows():
    return "".join('<tr><td class="mono">%s</td><td class="mono">%s</td><td>%s</td></tr>' % t for t in NEW_TESTS)


MUTS = [
    ("M1", "the mined term", "step.rs", True, "the_delta_of_each_block_kind"),
    ("M2", "the genesis mint", "step.rs", True, "the_delta_of_each_block_kind, a_window_anchored_joiner_&#x2026; (+22)"),
    ("M3", "the registration burn", "step.rs", True, "the_delta_of_each_block_kind, an_undo_&#x2026;, a_window_anchored_joiner_&#x2026;"),
    ("M4", "the carry-forward outputs", "step.rs", True, "the_delta_of_each_block_kind"),
    ("M5", "the drop term", "step.rs", True, "the_delta_of_each_block_kind, a_window_anchored_joiner_&#x2026;"),
    ("M6", "the commit&#x2019;s assignment", "step.rs", True, "33 tests (currency, crediting)"),
    ("M7", "the undo&#x2019;s assignment", "switch.rs", True, "an_undo_restores_the_total_exactly"),
    ("M8", "the judged drop&#x2019;s sum", "window.rs", True, "the_total_follows_&#x2026;, intake_never_&#x2026;"),
    ("M9", "the Ready-entry recount&#x2019;s UTXO half", "window.rs", True, "a_window_anchored_joiner_reads_the_founders_total (after #10 got outputs; it survived the first run)"),
    ("M10", "the walk&#x2019;s signs", "proposer.rs", True, "the_walk_reproduces_the_total_at_each_position"),
    ("M11", "the walk&#x2019;s start", "proposer.rs", True, "a_failed_read_in_the_walk_is_local"),
    ("M12", "ID 2&#x2019;s active-set gate", "chain_config.rs", True, "chain_info_id_2_is_served_only_where_maintained"),
    ("M13", "DEC-388&#x2019;s clause", "acquisition.rs", True, "a_window_anchored_pass_checks_its_exact_zone"),
    ("M14", "the ranking&#x2019;s local mapping", "proposer.rs", True, "an_unreadable_currency_is_local_at_the_ranking (added; it survived the first run)"),
    ("M15", "the bit filter in unspent_sum", "available_utxo.rs", True, "a_registration_burn_&#x2026;, a_window_anchored_joiner_&#x2026;"),
    ("M16", "the pass&#x2019;s drop", "acquisition.rs", True, "a_window_anchored_joiner_reads_the_founders_total"),
    ("M17", "the pass&#x2019;s reset to 0", "acquisition.rs", True, "a_window_anchored_joiner_reads_the_founders_total (the stale 777; it survived the first run)"),
    ("M18", "the clamp", "chain_config.rs", True, "the_total_is_exact_and_the_exposed_value_clamped"),
    ("M19", "the extension&#x2019;s drop", "forward.rs", True, "a_window_anchored_joiner_&#x2026;, an_undo_&#x2026;"),
    ("M20", "the commit&#x2019;s credited gate", "step.rs", True, "a_switch_undoes_seed_points_as_identity"),
    ("M21", "the subgroup helper&#x2019;s local mapping", "support.rs", True, "the_subgroup_helper_refuses_an_out_of_range_id_itself (extended; it survived the first run)"),
    ("M22", "the fact rule&#x2019;s local mapping (<code>ok_or(())?</code> &#x2192; <code>unwrap_or(0)</code>)", "fact.rs", False,
     "survived: <code>fact_subgroup_holds</code> is private to <code>api::fact</code>, so no test reaches it directly, and no fixture fails only the walk&#x2019;s read there; the same mapping is pinned at the ranking (M14) and the subgroup helper (M21)"),
    ("M23", "the undo&#x2019;s pre-read", "switch.rs", True, "an_undo_restores_the_total_exactly"),
    ("M24", "the drop&#x2019;s index (s &#x2212; W &#x2212; 1)", "window.rs", True, "an_undo_&#x2026;, the_walk_&#x2026;, fr22_admissibility_follows_the_w6_window"),
    ("M25", "the walk&#x2019;s drop", "proposer.rs", True, "the_walk_reproduces_the_total_at_each_position"),
]
MUTANT_ROWS = "".join('<tr><td><b>%s</b></td><td>%s</td><td class="mono">%s</td><td class="%s">%s</td><td>%s</td></tr>'
                      % (k, t, f, "ok" if ok else "no", "killed" if ok else "survived", w) for k, t, f, ok, w in MUTS)
assert sum(1 for m in MUTS if m[3]) == 24

GATES = [
    ("moonblokz-configuration", "<code>cargo test</code> (72 &#x2192; 73) and the encoder (32 &#x2192; 33) per scheme; clippy <code>--all-targets -D warnings</code>; <code>cargo fmt --check</code> (405bf3d, unchanged by the review)", "green (dev-story run)"),
    ("moonblokz-blockchain", "<code>cargo test --lib --no-default-features --features S,block-size-2016</code> per scheme (713 &#x2192; 728); clippy <code>--all-targets -D warnings</code>; <code>cargo +nightly miri test init_</code> (6); <code>cargo tree -e normal | grep -iE 'embassy|alloc'</code> empty; <code>cargo fmt --check</code>", "green at cca69c2 (logged)"),
    ("moonblokz-node-runtime", "tests (8) and thumbv6m release builds per scheme (no source change)", "green at cca69c2 (logged)"),
    ("moonblokz-node-rp2040", "clippy per scheme; <code>footprint.py --scheme S --json</code> exit 0 (the JSON above; no source change)", "green at cca69c2 (logged)"),
]
GATE_ROWS = "".join('<tr><td>%s</td><td>%s</td><td class="ok">%s</td></tr>' % g for g in GATES)

OPEN = [
    ("FR50-invalid segments", "A segment whose replays omit a node leaves it unseeded; its effects are not mirrored in the delta and the recount omits its balance (panel, item 9; DEC-393 / DEC-392). Balances already diverge on such a chain.", "9.3"),
    ("Seed grinding through carry-forwards", "Until FR51 (iii) binds carry-forward amounts, a creator can steer the total after its block; no 8.5 precondition (DEC-392).", "9.5"),
    ("Isolated pointer-fallback test", "The pointer-based trusted fallback in [a + W, a + W + H) lost its isolated test (panel, item 7).", "7.9"),
    ("Hardware timing", "The below-head walk at depth H (support intake walks per message) and the Ready-entry recount on the RP2040.", "Epic 12 radio story"),
    ("Pre-Ready exact re-check", "Evidence the window-anchored pass trusted while p &#x2212; W &#x2265; a, re-checked before the Ready entry (DEC-389).", "7.9"),
    ("Carry-forward amounts", "Unbound until FR51 (iii): the total counts whatever a carry-forward carries; re-run the joiner equivalence then.", "9.5"),
]
OPEN_ROWS = "".join('<tr><td><b>%s</b></td><td>%s</td><td>%s</td></tr>' % o for o in OPEN)


# --------------------------------------------------------------------------- the code review (story "Review Findings"; blockchain b9ee38e, then cca69c2)
_RF = _STY[_STY.index("### Review Findings"):_STY.index("## Dev Notes")]
has(_RF, "three layers (Blind Hunter, diff only; Edge Case Hunter, diff + read access; Acceptance Auditor, diff + story + KB)",
    "3 decision-needed, 17 patch, 6 defer, 9 dismissed", "RD1 — RESOLVED (a) → DEC-390", "RD2 — RESOLVED (a) → DEC-391, then SUPERSEDED by DEC-393",
    "RD3 — RESOLVED → DEC-392")
T_CR = ("rev", "code review", "Added or changed by the code-review commits b9ee38e (DEC-390, DEC-391, P1-P15) and cca69c2 (DEC-393 supersedes DEC-391).")
CR_ROWS = [
    ("RD1", "decision", "dec", "Chain-info ID 2 declined in Ready while the active set was invalid, and a failed Ready-entry walk left the total stale: a node-local read fault skipped every check reading ID 2 on that node only (a local fault turned into trust), and commits on a stale base could underflow and stall the head.",
     "(a) &#x2192; DEC-390: ID 2 served like ID 1, no active-set gate; a failed Ready-entry walk sets <code>reentry_due</code> (the DEC-205 re-entry), consumed at <code>receive_block</code>, <code>compare_and_switch</code> and now <code>initialize_from_storage</code>. Tests <code>a_failed_ready_entry_walk_asks_for_the_re_entry</code>, <code>a_restart_consumes_a_pending_re_entry</code>."),
    ("RD2", "decision", "dec", "The dev-story&#x2019;s refinement of DEC-384 &#x2014; the creator term only when the creator is seeded &#x2014; was unratified and incomplete (an uncredited creator also drops the block&#x2019;s fees).",
     "(a) &#x2192; DEC-391 (the whole FR36 credit, by the credit&#x2019;s condition), then <b>superseded by DEC-393</b>: FR50 covers node #0 too, so the condition served only an FR50-invalid fixture. Reverted in cca69c2 (the delta has no seeded condition, the undo&#x2019;s debit back at its 7.2 place); the two Story 6.14 fixtures replay node #0."),
    ("RD3", "decision", "dec", "Until 9.5 a creator can set the total through an unbound carry-forward (the next seed grindable); until 9.3 an FR50-invalid segment makes window-anchored nodes diverge. 8.5&#x2019;s only precondition was 7.6.",
     "&#x2192; DEC-392: no new 8.5 precondition &#x2014; no working chain exists before Epic 9; 9.5 and 9.3 close the residuals and carry the note."),
]
_FIXED = {
    "P1": "<code>balance_total</code> moved above <code>balance_of</code>&#x2019;s doc and attribute.",
    "P2": "The module doc names the walk below the live position.",
    "P3": "<code>circulating_currency_at</code> reads the drop (<code>dropped_unspent_of</code>) before <code>block_currency_delta</code>&#x2019;s buffer.",
    "P4": "<code>tail_judgement</code> sums by <code>unspent_of</code>&#x2019;s rule (a set bit).",
    "P5": "<code>want_sum</code>: <code>tail_obligation</code> passes false.",
    "P6": "<code>judge_head_extension</code> fills <code>currency_drop</code> only when it is Some, as the pass does.",
    "P7": "<code>currency_delta</code> returns <code>Option</code>; None on unparsable transactions, local at every caller.",
    "P8": "The field doc: the two reset sites, the FR50 reliance, the re-entry.",
    "P9": "The comment was corrected at b9ee38e; DEC-393 then restored the 7.2 debit placement it described.",
    "P10": "<code>build_active_set_over</code> takes <code>sum</code>; only the Ready entry passes true.",
    "P11": "Sums plain (&#x2264; 2&#xB9;&#x2070;&#xB2;), subtractions checked; stated once.",
    "P12": "<code>vote_seeded_below</code>&#x2019;s bound needs <code>is_seeded(node)</code>; test <code>the_window_bound_needs_a_seeded_node</code>.",
    "P13": "Intake asserts AcceptedToMempool; the clamp undoes #11..#9 past 2&#x2076;&#x2074;; the dead helper gone; the restore compares the total; the message names <code>vote_seed_from</code>.",
    "P14": "<code>a_currency_dependent_reward_is_judged_at_the_pre_state</code> (crediting.rs); deferred-work corrected.",
    "P15": "M26&#x2013;M31 added and the whole list re-run and logged; 27 / 29 after DEC-393 (M20, M28 left with the code).",
    "P16": "Completion Notes corrected (11 dev-story tests in currency.rs; logs at the final head).",
    "P17": "KB: ADR-015&#x2019;s built note, the operating model &#xA7;6, the specification &#xA7;4.6 (DEC-390..393).",
}
for _m in re.finditer(r"^- \[x\] \[Review\]\[Patch\] (P\d+) — (.*?) \[[^\]]*\]\s*$", _RF, re.M):
    CR_ROWS.append((_m.group(1), "patch", "as", _md(_m.group(2)), "fixed: " + _FIXED[_m.group(1)]))
assert [r[0] for r in CR_ROWS] == ["RD1", "RD2", "RD3"] + ["P%d" % i for i in range(1, 18)], [r[0] for r in CR_ROWS]
CR_ROW_HTML = "".join('<tr><td><b>%s</b></td><td><span class="vp %s">%s</span></td><td>%s</td><td>%s</td></tr>' % (i, c, k, f, r) for i, k, c, f, r in CR_ROWS)
DEFERRED = [m.group(1) for m in re.finditer(r"^- \[x\] \[Review\]\[Defer\] (.*)$", _RF, re.M)]
assert len(DEFERRED) == 6, len(DEFERRED)
DEFERRED_HTML = "<ol>%s</ol>" % "".join("<li>%s</li>" % _md(d) for d in DEFERRED)


def _split_top(t):
    out, depth, cur = [], 0, ""
    for ch in t:
        if ch == "(":
            depth += 1
        elif ch == ")":
            depth -= 1
        if ch == ";" and depth == 0:
            out.append(cur.strip())
            cur = ""
        else:
            cur += ch
    if cur.strip():
        out.append(cur.strip())
    return out


DISMISSED = _split_top(re.search(r"^Dismissed \(9\): (.*)$", _RF, re.M).group(1).rstrip("."))
assert len(DISMISSED) == 9, len(DISMISSED)
DISMISSED_HTML = "<ol>%s</ol>" % "".join("<li>%s</li>" % _md(d) for d in DISMISSED)

CR_TESTS = []
for _p in sorted({p for _, _, p in numstat(BC, HEAD[BC], CR_HEAD[BC], "src")}):
    _old = set(tests_of(show(BC, HEAD[BC], _p)))
    _lines = show(BC, CR_HEAD[BC], _p)
    for _n in tests_of(_lines):
        if _n not in _old:
            CR_TESTS.append((_n, _p.replace("src/", ""), _md(doc_of(_lines, _n)) or "&#x2014;"))
assert sorted(t[0] for t in CR_TESTS) == sorted(["a_currency_dependent_reward_is_judged_at_the_pre_state", "a_failed_ready_entry_walk_asks_for_the_re_entry",
                                                 "a_restart_consumes_a_pending_re_entry", "the_window_bound_needs_a_seeded_node"]), [t[0] for t in CR_TESTS]
assert count_tests(BC, CR_HEAD[BC]) - count_tests(BC, HEAD[BC]) == 4
CR_TEST_ROWS = "".join('<tr><td class="mono">%s</td><td class="mono">%s</td><td>%s</td></tr>' % t for t in CR_TESTS)

CR_NS = {r: numstat(r, HEAD[r], CR_HEAD[r], *SCOPE[r]) for r in REPOS}
CR_ADD = sum(a for r in REPOS for a, _, _ in CR_NS[r])
CR_DEL = sum(d for r in REPOS for _, d, _ in CR_NS[r])
CR_FILES = [
    (BC, "src/api/step.rs", "DEC-393, P7, P11", "<code>currency_delta</code>: no seeded condition (DEC-393 reverted DEC-391), <code>Option</code> (P7); <code>commit_block</code> maps None to the local failure."),
    (BC, "src/api/switch.rs", "DEC-393, P9", "The undo subtracts the same delta; the creator debit back at its Story 7.2 place."),
    (BC, "src/api/window.rs", "DEC-390, P4, P5, P10, P11", "<code>build_active_set</code> sets <code>reentry_due</code> on a failed walk; <code>tail_judgement</code>&#x2019;s <code>want_sum</code> and one sum rule; <code>build_active_set_over</code>&#x2019;s <code>sum</code>; plain sums."),
    (BC, "src/api/restart.rs", "DEC-390", "<code>initialize_from_storage</code> consumes <code>reentry_due</code>."),
    (BC, "src/api/chain_config.rs", "DEC-390", "ID 2 served like ID 1: the active-set gate and the <code>Option</code> field gone."),
    (BC, "src/api/proposer.rs", "P2, P3, DEC-393", "The walk reads the drop first; <code>block_currency_delta</code> takes it; no seeded condition."),
    (BC, "src/api/acquisition.rs", "P12, P5", "<code>vote_seeded_below</code>&#x2019;s seeded condition; the pass asks for the sum."),
    (BC, "src/api/forward.rs", "P5, P6", "The extension asks for the sum; fills <code>currency_drop</code> only when Some."),
    (BC, "src/api/evidence.rs", "P10", "The in-pass set build passes <code>sum = false</code>."),
    (BC, "src/api/fact.rs", "P10", "The in-pass set build passes <code>sum = false</code>."),
    (BC, "src/api/mod.rs", "P8", "The field doc."),
    (BC, "src/node_info.rs", "P1", "<code>balance_total</code> moved above <code>balance_of</code>&#x2019;s doc."),
]
_prodp = {p for _, _, p in CR_NS[BC] if "/tests/" not in p}
assert _prodp == {p for rr, p, *_ in CR_FILES if rr == BC}, _prodp
assert not CR_NS[CF], CR_NS[CF]


def cr_cards():
    return "".join(hunk_card(r, p, "code review", p.split("/")[-1] + " (review)", [("mod", "modified", None), T_CR],
                             what, "Findings " + fs + ".", prod(r, p, ref=CR_HEAD[r]), base=HEAD[r], head=CR_HEAD[r]) for r, p, fs, what in CR_FILES)


# The final mutation run and gates (logs at the review head)
_ML = open(WS + "/story-7-6-review.mutation.log", encoding="utf-8").read().strip().split("\n")
FMUTS = []
for _l in _ML:
    _m = re.match(r"(M\d+) (.*?) \('(KILLED|SURVIVED)', '(\d+)', \[(.*)\]\)$", _l)
    assert _m, _l
    _first = re.findall(r"test api::tests::(\S+) \.\.\. FAILED", _m.group(5))
    FMUTS.append((_m.group(1), _m.group(2), _m.group(3) == "KILLED", int(_m.group(4)), _first[0] if _first else ""))
assert len(FMUTS) == 29 and sum(1 for m in FMUTS if m[2]) == 27, (len(FMUTS), sum(1 for m in FMUTS if m[2]))
assert sorted(m[0] for m in FMUTS if not m[2]) == ["M22", "M26"]
_SURV = {"M22": "survived: <code>fact_subgroup_holds</code> is private to <code>api::fact</code>; the same mapping is pinned at the ranking (M14) and the subgroup helper (M21)",
         "M26": "survived, equivalent: an <code>idx</code> off the top&#x2019;s ancestry gives None either way (the mutant walks on until the ancestry ends)"}
FMUTANT_ROWS = "".join('<tr><td><b>%s</b></td><td>%s</td><td class="%s">%s</td><td>%s</td></tr>'
                       % (k, esc(t), "ok" if ok else "no", ("killed (%d)" % n) if ok else "survived", ("<code>%s</code>" % esc(first)) if ok else _SURV[k])
                       for k, t, ok, n, first in FMUTS)
_GL = open(WS + "/story-7-6-review.gates.log", encoding="utf-8").read()
assert _GL.startswith(CR_HEAD[BC] + " "), _GL[:20]
assert _GL.count("test result: ok. 728 passed; 0 failed") == 3, "blockchain per scheme"
assert "test result: ok. 6 passed; 0 failed" in _GL and _GL.count("footprint exit 0") == 3 and _GL.count("fmt ok") == 4
assert "error" not in _GL.lower() and "warning" not in _GL.lower() and "FAILED" not in _GL


# --------------------------------------------------------------------------- the page
LOGIC = B["code"]
PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 7.6 review</title>
__CSS__
</head><body>
<div id="tip"></div>
<div class="layout">
<aside>
  <div class="side-h">Story 7.6</div>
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
    <li><a href="#open">Open items</a></li>
  </ul>
</aside>
<main>
  <section id="top">
    <p class="kicker">blockchain &#xB7; configuration &#xB7; FR34, FR56, FR12, FR36, FR51, FR54, FR58, FR71 &#xB7; DEC-384..393</p>
    <h1>Story 7.6 &#x2014; The circulating currency as a chain-info value</h1>
    <p class="dim" style="margin-top:6px">Status: <b>done</b> &#x2014; dev-story on <code>__BR__</code> (configuration PR #16, blockchain PR #52, KB PR #101), then the code review: RD1 &#x2192; DEC-390, RD2 &#x2192; DEC-391 (superseded by DEC-393), RD3 &#x2192; DEC-392, P1&#x2013;P17.
      Every balance plus every available UTXO amount inside the active-chain window is one exact <code>u128</code> running total (DEC-387). Each block changes it by one byte-level delta &#x2014; the mint,
      registration burns, carry-forward outputs, and the unspent outputs of the block it pushes out of the window &#x2014; which the commit adds and the undo subtracts (DEC-384). It is maintained only in complete
      projections and recounted at every Ready entry inside the active set&#x2019;s window walk (DEC-385). Every subgroup seed reads it below the head by walking at most <i>H</i> deltas down, at each evaluation (DEC-386),
      exposed as <code>min(total, u64::MAX)</code>; chain programs read the same value as chain-info identifier 2, served like identifier 1 (a failed Ready-entry recount re-enters collecting, DEC-390). <code>vote_seeded_below</code> gains DEC-388&#x2019;s FR50 clause. The stub (DEC-212) is gone, ahead of Story 8.5.</p>
    <p class="dim mono" style="margin-top:4px">dev-story: __RANGES__ &#xB7; code review: blockchain __HEADBC__ &#x2192; b9ee38e &#x2192; __CRBC__ (+__CRADD__ / &#x2212;__CRDEL__) &#xB7; KB __KBC__</p>
    <div class="stats">
      <div class="stat"><span class="k">files in scope</span><span class="v">__NFILES__</span><span class="n">2 repositories; no manifest change</span></div>
      <div class="stat"><span class="k">lines</span><span class="v">+__ADD__ / &#x2212;__DEL__</span><span class="n">__LOGIC__ production logic</span></div>
      <div class="stat"><span class="k">tests</span><span class="v">+__NEWT__ +__NCRT__</span><span class="n">dev-story + review; per scheme: blockchain 713 &#x2192; 728, configuration 72 &#x2192; 73 (+ encoder 32 &#x2192; 33)</span></div>
      <div class="stat"><span class="k">static RAM</span><span class="v">+16 / +16 / +16</span><span class="n">B <code>Blockchain</code> (<code>u128</code>)</span></div>
      <div class="stat"><span class="k">margin</span><span class="v">__MD0__</span><span class="n">B schnorr (__MD1__ / __MD2__ BLS); node peak 0 / +408 / +8&#xA0;B</span></div>
      <div class="stat"><span class="k">node flash</span><span class="v">+__FL0__</span><span class="n">B schnorr (+__FL1__ / +__FL2__ BLS)</span></div>
      <div class="stat"><span class="k">new unsafe blocks</span><span class="v">__NUNSAFE__</span><span class="n">in production code</span></div>
      <div class="stat"><span class="k">nobody decided</span><span class="v">__NUND__</span><span class="n">choices the implementation made on its own (panel)</span></div>
      <div class="stat"><span class="k">mutants</span><span class="v">27 / 29</span><span class="n">killed at the final head; M22 (a private function) and M26 (equivalent) survived</span></div>
      <div class="stat"><span class="k">code review</span><span class="v">3 / 17 / 6 / 9</span><span class="n">decisions (DEC-390..393) / patches / deferred / dismissed</span></div>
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
      <p class="note">Added lines in the two repositories&#x2019; scope (a line inside a file&#x2019;s <code>mod tests</code> or a test file counts as test code). Only production hunks are rendered.</p>
    </div>
    <div class="callout"><b>Reading order that works.</b> <i>What does 7.6 do, and where?</i> Figure 1: the total&#x2019;s life &#x2014; the Ready-entry recount, the per-block delta, the walk below the head, chain-info ID 2.
      <i>Was the task understood?</i> The __NUND__ choices nobody decided, and the one the Project Lead withdrew (DEC-393). <i>Which algorithms run now?</i> Procedures A&#x2013;G, the final code.
      <i>How does it work on real values?</i> Examples A&#x2013;E on the <code>currency_chain</code> fixture. <i>What did the review change?</i> The Code review section. Then the dev-story&#x2019;s production hunks, the footprint, tests, mutants, gates and open items.</div>
  </section>

  <section class="b" id="glance">
    <h2>At a glance</h2>
    <div class="dia">
      <div class="dia-h">Figure 1 &#x2014; the circulating currency&#x2019;s life: recounted at the Ready entry, moved by each block, walked down for the seeds, served as chain-info ID 2</div>
      <div class="strip-legend"><span><i class="g-new"></i>new or changed in 7.6</span><span><i class="g-old"></i>existing</span>
        <span><i class="g-ok"></i>result</span><span><i class="g-loc"></i>declined / local</span></div>
      __GLANCE__
      <p class="dia-c"><b>One total, one delta.</b> A Ready node holds the total at its live position; every block applied or undone moves it by the same byte-level delta (DEC-384), and every Ready entry recounts it
        from the window in the walk the active set already makes (DEC-385). <b>Below the head, walked.</b> A seed at <code>p &#x2212; 1</code> subtracts the deltas of the blocks above it, at most <i>H</i>, each time
        (DEC-386). <b>Served where exact.</b> Chain-info ID 2 answers exactly where the total is maintained. Hover any box for its function and rule.</p>
    </div>
  </section>

  <section class="b" id="undecided">
    <h2>Algorithmic changes nobody decided</h2>
    <p class="prose">Was the task understood? The choices about how the code works that no decision (D1&#x2013;D5 = DEC-384..388, the review&#x2019;s DEC-390 / DEC-393), AC or requirement fixed, read from the final code at cca69c2
      (the generator asserts the lines it cites): what was chosen, who decided, the alternatives, the consequence, and the test. The verdict is this page&#x2019;s.</p>
    __UNDECIDED__
  </section>

  <section class="b" id="algos">
    <h2>Implemented algorithms</h2>
    <p class="prose">The procedures the code now runs, in its order (the generator asserts the order of the key lines). Each step is marked
      <span class="nm n">new</span><span class="nm c">changed</span><span class="nm u">unchanged</span> against <code>main</code>, as the code stands at the review head; on the right, the decisions&#x2019; and the ACs&#x2019; own words.</p>
    __ALGOS__
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <div class="dia">
      <div class="dia-h">Example A &#x2014; the total at each head of a W6 founder (<code>currency_chain</code>: W = 6, H = 3, genesis 1&#xA0;000&#xA0;000&#xA0;000, replay reward 100, price 100, mining reward 0)</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Head</th><th>Block</th><th>Drops (block s &#x2212; W)</th><th>Delta</th><th>Total</th></tr></thead><tbody>__EXA__</tbody></table></div>
      <p class="dia-c">From <code>the_total_follows_each_block_and_its_drop</code>, which also checks an independent oracle (balances plus the window&#x2019;s set bits, read from the block bytes) at every head. The mints and the spend move value
        between balances, outputs and the creator: net zero. #9 drops #3, whose output 0 (1, at most the custodian fee 1, so no carry-forward is owed) leaves the window for good. Totals recomputed here from the block contents
        and asserted equal to the test&#x2019;s literals.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example B &#x2014; the undo subtracts the same delta (<code>an_undo_restores_the_total_exactly</code>)</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Step</th><th>Delta subtracted</th><th>Total</th><th>Note</th></tr></thead><tbody>__EXB__</tbody></table></div>
      <p class="dia-c">Each undo reads block <i>s</i> &#x2212; <i>W</i>&#x2019;s unspent sum first (<code>undo_active_head</code>): its bits are frozen from step <i>s</i> until <i>s</i> is undone, so the undo re-adds exactly what the commit removed.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example C &#x2014; the walk from #10 down to #7 (<code>the_walk_reproduces_the_total_at_each_position</code>)</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Step</th><th>Reads</th><th>Delta</th><th>Total</th></tr></thead><tbody>__EXC__</tbody></table></div>
      <p class="dia-c">Depth 3 = <i>H</i>. Each block&#x2019;s drop is read before the block itself, one buffer at a time (P3). Host time 429&#xA0;ns (release, memory backend, dev-story head). The walk refuses an <code>idx</code> off the top&#x2019;s ancestry (<code>an_unreadable_currency_is_local_at_the_ranking</code>).</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example D &#x2014; three nodes, one total (<code>a_window_anchored_joiner_reads_the_founders_total</code>)</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Node</th><th>How it gets the total</th><th>Total at #10</th></tr></thead><tbody>__EXD__</tbody></table></div>
      <p class="dia-c">The joiner&#x2019;s pass trusts #3&#x2019;s unseeded balance input and does not maintain the total; its Ready entry recounts &#x2014; including #10&#x2019;s outputs (the test&#x2019;s precondition: the recounted window holds unspent outputs; the case that killed M9) &#x2014; and lands on the founder&#x2019;s value.
        Under FR50 coverage the joiner&#x2019;s balances at the head equal the founder&#x2019;s.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example E &#x2014; past 2&#x2076;&#x2074; (<code>the_total_is_exact_and_the_exposed_value_clamped</code>, DEC-387)</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Step</th><th>Delta</th><th>Total (u128)</th><th>Exposed</th></tr></thead><tbody>__EXE__</tbody></table></div>
      <p class="dia-c">The founder at #10 with its total set past <code>u64::MAX</code> by hand: a commit, a walk and three undos stay exact in <code>u128</code>; every exposed value is clamped. A checked <code>u64</code> that refused the block would halt the chain here (DEC-387&#x2019;s rejected option).</p>
    </div>
  </section>

  <section class="b" id="review">
    <h2>Code review</h2>
    <p class="prose">Three layers &#x2014; Blind Hunter (the diff only), Edge Case Hunter (the diff with read access), Acceptance Auditor (the diff, the story and the KB) &#x2014; on the dev-story heads. Findings, then the review&#x2019;s diff
      (blockchain <code>__HEADBC__</code> &#x2192; <code>b9ee38e</code> &#x2192; <code>__CRBC__</code>; +__CRADD__ / &#x2212;__CRDEL__; configuration unchanged). KB: <code>2dd8485</code> (DEC-390..392) and <code>0f2e0f9</code> (DEC-393 supersedes DEC-391).</p>
    <div class="scroll"><table class="crd"><thead><tr><th>Finding</th><th>Kind</th><th>What it found</th><th>Resolution</th></tr></thead><tbody>__CRROWS__</tbody></table></div>
    <p class="step">Deferred (6, in the story&#x2019;s words; owners in deferred-work)</p>
    __DEFERRED__
    <p class="step">Dismissed (9, in the story&#x2019;s words)</p>
    __DISMISSED__
    <p class="step">The review&#x2019;s tests (__NCRT__; blockchain 724 &#x2192; 728 per scheme)</p>
    <div class="scroll"><table class="ft"><thead><tr><th>Test</th><th>Where</th><th>What it pins</th></tr></thead><tbody>__CRTESTS__</tbody></table></div>
    <p class="step">Footprint against the dev-story heads: node flash +236 / &#x2212;76 / +272&#xA0;B; the bls-min-sig node peak +200&#xA0;B (46&#xA0;568 &#x2192; 46&#xA0;768: <code>initialize_from_storage</code> now links the DEC-205 re-entry path, its probe frame +40&#xA0;B on every scheme); margins 20&#xA0;922 / 21&#xA0;556 / 20&#xA0;872&#xA0;B.</p>
    <div class="review-cards">__CRCARDS__</div>
  </section>

  <section class="b" id="files">
    <h2>Production code, file by file (dev-story)</h2>
    __FILES__
    <section class="filesec" id="f-other"><div class="fh"><h3>Tests, knowledge base, commits</h3><p>Listed, not diffed.</p></div>
      <div class="scroll"><table class="ft"><thead><tr><th>Repo</th><th>Test file</th><th class="num">Lines</th></tr></thead><tbody>__TESTFILES__</tbody></table></div>
      <div class="scroll"><table class="ft"><thead><tr><th>Repo</th><th>KB file (PR #101)</th><th class="num">Lines</th></tr></thead><tbody>__KBROWS__</tbody></table></div>
      <div class="scroll"><table class="ft"><thead><tr><th>Repo</th><th>Commit</th><th>Subject</th></tr></thead><tbody>__COMMITS__</tbody></table></div>
    </section>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose"><code>footprint.py --scheme S --json</code>, <code>main</code> vs the final heads (cca69c2), same checkout path. The node does not call <code>receive_block</code> yet; the bls-min-sig peak (+408&#xA0;B) is the restart pass
      (<code>initialize_from_storage</code>: the drop&#x2019;s sum, the u128 arithmetic and the recount in the FR3 pass, +208&#xA0;B at the dev-story; the review&#x2019;s re-entry path, +200&#xA0;B). Flash +3.5&#x2013;3.9&#xA0;KB per scheme: the delta, the walk, the recounts, the snapshot and software u128 on thumbv6m
      (dev-story: +3&#xA0;640 / +3&#xA0;528 / +3&#xA0;604&#xA0;B, margins 20&#xA0;922 / 21&#xA0;806 / 20&#xA0;872&#xA0;B).
      Host timings (release, one temporary test): the walk at depth 3, 429&#xA0;ns; the recount at W = 6, 98&#xA0;ns; the Ready-entry walk at W = 6, 257&#xA0;ns. The RP2040 figures are the Epic 12 radio story&#x2019;s.</p>
    <div class="scroll"><table class="fp"><thead><tr><th rowspan="2">Measure</th><th colspan="3" class="grp">schnorr</th><th colspan="3" class="grp">bls-min-sig</th><th colspan="3" class="grp">bls-min-pk</th></tr>
      <tr>__FPSUB__</tr></thead><tbody>__FPROWS__</tbody></table></div>
  </section>

  <section class="b" id="tests">
    <h2>Tests, mutants, gates</h2>
    <p class="step">New tests at the dev-story (__NEWT__; the review&#x2019;s four are in the Code review section)</p>
    <div class="scroll"><table class="ft"><thead><tr><th>Test</th><th>Where</th><th>What it pins</th></tr></thead><tbody>__TESTROWS__</tbody></table></div>
    <p class="step">Changed expectations: the stub tests read the real value (<code>expected_members*</code>, the two support tests, three <code>twin_seed</code> literals); <code>assert_same_state</code> and <code>assert_same_nodes</code> compare the currency;
      the exact-zone test pins DEC-388; the twin-round test searches a differing opener (panel, items 7&#x2013;8); the two Story 6.14 fixtures replay node #0 (DEC-393).</p>
    <p class="step">Final mutation pass at cca69c2 &#x2014; 29 mutants, 27 killed (<code>story-7-6-review.mutation.log</code>: back up, apply, <code>cargo test</code> without <code>-q</code>, restore with a fresh mtime and a byte compare; the number in brackets is the failing tests)</p>
    <div class="scroll"><table class="ft"><thead><tr><th>Mutant</th><th>Target</th><th>Result</th><th>First killing test</th></tr></thead><tbody>__FMUTANTS__</tbody></table></div>
    <p class="step">Dev-story mutation pass &#x2014; 25 mutants, 24 killed; M9, M14, M17 and M21 survived the first run and were killed by tests added for them; M12 and M20 targeted code the review removed (DEC-390, DEC-393)</p>
    <div class="scroll"><table class="ft"><thead><tr><th>Mutant</th><th>Target</th><th>File</th><th>Result</th><th>Killed by</th></tr></thead><tbody>__MUTANTS__</tbody></table></div>
    <p class="step">Gates (<code>story-7-6-review.gates.log</code>, head cca69c2)</p>
    <div class="scroll"><table class="ft"><thead><tr><th>Repository</th><th>Gate</th><th>Result</th></tr></thead><tbody>__GATES__</tbody></table></div>
  </section>

  <section class="b" id="open">
    <h2>Open items (deferred-work)</h2>
    <div class="scroll"><table class="ft"><thead><tr><th>Item</th><th>What</th><th>Owner</th></tr></thead><tbody>__OPEN__</tbody></table></div>
  </section>
</main>
</div>
__JS__
</body></html>
"""

_tot = max(B["tot"], 1)
REPL = {
    "__CSS__": CSS, "__JS__": JS, "__BR__": BR, "__RANGES__": RANGES, "__NFILES__": str(NFILES), "__ADD__": nb(ADD), "__DEL__": nb(DEL),
    "__LOGIC__": nb(LOGIC), "__NEWT__": str(len(NEW_TESTS)), "__NUNSAFE__": str(NUNSAFE), "__NUND__": str(len(UNDECIDED)),
    "__KBC__": ", ".join(h for _, (h, _) in KB_COMMITS),
    "__MD0__": "&#x2212;%s" % nb(-MARGIN_D[0]), "__MD1__": "&#x2212;%s" % nb(-MARGIN_D[1]), "__MD2__": "&#x2212;%s" % nb(-MARGIN_D[2]),
    "__FL0__": nb(FLASH_D[0]), "__FL1__": nb(FLASH_D[1]), "__FL2__": nb(FLASH_D[2]),
    "__S_CODE__": "%.1f" % (100 * B["code"] / _tot), "__S_DOC__": "%.1f" % (100 * B["doc"] / _tot), "__S_TEST__": "%.1f" % (100 * B["tests"] / _tot),
    "__S_MISC__": "%.1f" % (100 * B["misc"] / _tot), "__S_OTHER__": "%.1f" % (100 * B["other"] / _tot),
    "__B_CODE__": nb(B["code"]), "__B_DOC__": nb(B["doc"]), "__B_TEST__": nb(B["tests"]), "__B_MISC__": nb(B["misc"]), "__B_OTHER__": nb(B["other"]),
    "__GLANCE__": glance(), "__UNDECIDED__": nd_html(), "__ALGOS__": algos_html(),
    "__EXA__": tbody(EXA), "__EXB__": tbody(EXB), "__EXC__": tbody(EXC), "__EXD__": tbody(EXD), "__EXE__": tbody(EXE),
    "__FILES__": files_html(), "__SIDEFILES__": SIDE_FILES, "__TESTFILES__": TESTFILE_ROWS, "__KBROWS__": KB_ROWS, "__COMMITS__": COMMIT_ROWS,
    "__FPSUB__": FPSUB, "__FPROWS__": footprint_rows(), "__TESTROWS__": test_rows(),
    "__MUTANTS__": MUTANT_ROWS, "__GATES__": GATE_ROWS, "__OPEN__": OPEN_ROWS,
    "__FMUTANTS__": FMUTANT_ROWS, "__CRROWS__": CR_ROW_HTML, "__DEFERRED__": DEFERRED_HTML, "__DISMISSED__": DISMISSED_HTML,
    "__CRTESTS__": CR_TEST_ROWS, "__NCRT__": str(len(CR_TESTS)), "__CRCARDS__": cr_cards(), "__HEADBC__": HEAD[BC], "__CRBC__": CR_HEAD[BC],
    "__CRADD__": nb(CR_ADD), "__CRDEL__": nb(CR_DEL),
}
page = PAGE
for k, v in REPL.items():
    page = page.replace(k, v)
assert "__" not in re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.S).replace("__init__", ""), re.findall(r"__[A-Z0-9_]+__", page)
for _a in re.findall(r'href="#([^"]+)"', page):
    assert ('id="%s"' % _a) in page, _a
_ids = re.findall(r'\sid="([^"]+)"', page)
assert len(_ids) == len(set(_ids)), [i for i in _ids if _ids.count(i) > 1]
# Pure ASCII (skill, Step 6): every non-ASCII glyph outside <script> / <style> as a numeric entity.
_parts = re.split(r"(<script.*?</script>|<style.*?</style>)", page, flags=re.S)
for _i, _p in enumerate(_parts):
    if _p.startswith(("<script", "<style")):
        assert all(ord(c) < 128 for c in _p), "non-ASCII inside script/style"
    else:
        _parts[_i] = "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in _p)
page = "".join(_parts)
assert all(ord(c) < 128 for c in page)
open(OUT, "w", encoding="utf-8").write(page)
print("wrote", OUT, len(page), "bytes;", len(UNDECIDED), "undecided;", len(NEW_TESTS), "new tests; budget", B)

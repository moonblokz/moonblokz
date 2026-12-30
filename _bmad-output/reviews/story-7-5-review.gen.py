#!/usr/bin/env python3
"""Generates story-7-5-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 7.5: FR15's
re-evaluation of every Deferred mempool entry once per `receive_block` call
(DEC-371..375), the FR13 re-dissemination addendum (DEC-376, DEC-378) and one
32-byte node seed from which every sub-seed derives (DEC-377).
State: review. Dev-story on `story-7-5-fr15-fr13` in four code repositories
(mempool #8, blockchain #51, node-runtime #4, node-rp2040 #5) and the KB
(moonblokz-info #100), then the code review (RD1 -> DEC-379, RD2 -> DEC-380,
P1-P13) in one fix commit per repository (node-rp2040 unchanged), then two
post-review commits in the blockchain at the Project Lead's request: e8fa444
(DEC-381: FR37's vote target for a complex transaction without a balance
input) and e0107de (DEC-382, amends DEC-379: a refused FR13 candidate gives way
in the same call), shown in their own section (25dbf5c..e0107de, per commit),
a tooling commit 44d31d2 (`.cargo/config.toml`: sha2's portable backend
under cfg(miri) only; no Rust source), and the node-seed ownership move at
the Project Lead's request: node-runtime 110abcb defines `node_seed`,
blockchain 2c85967 drops it (DEC-377's status); then FR13 keeps its dry-run's
signature report (DEC-374's setter extended): mempool 0449e73
(`mark_verified_where`), blockchain 9409359.

Code lines come verbatim from git (`<story baseline>..<dev-story head>` per
repository; production hunks only, a hunk at or below a file's `mod tests`
counts as test code), and `<dev-story head>..<review head>` for the "Code
review" section (7.4's pattern), and each post-review commit against its
parent for the "Post-review changes" section. The algorithms, the examples
and the tests are read at the newest heads (blockchain e0107de). The shared helpers, the CSS / JS scaffolding, the diff
budget and the diagram / procedure helpers are copied verbatim from
story-7-4-review.gen.py lines 86-472 (marked below; it took them from
story-7-3-review.gen.py, which took them from story-7-7 / story-7-2 and reads
the same story-6-17 / story-6-12 / story-7-1 constants). Footprint numbers come
from story-7-5-review.footprint.json ('base' = main, 'branch' = the reviewed
story branches, same checkout path). The worked-example values are the tests' own
literals (asserted below against the test sources at the blockchain head);
the FR13 size table is recomputed with a Python port of `Bound::qualifies`
and checked against `the_size_test_is_the_greedy_turn`'s boundary. The
mutation list is read from the mutation script of the dev-story run; the host
timings were measured once with a temporary release-mode test (not
committed). Run: python3 -I story-7-5-review.gen.py
"""
import ast, difflib, json, re, subprocess

WS = __file__.rsplit("/", 1)[0]
BC = WS + "/moonblokz-blockchain"
MP = WS + "/moonblokz-mempool"
RT = WS + "/moonblokz-node-runtime"
ND = WS + "/moonblokz-node-rp2040"
KB = WS + "/moonblokz-info"
OUT = WS + "/story-7-5-review.html"
FPJ = WS + "/story-7-5-review.footprint.json"
STORY = WS + "/_bmad-output/implementation-artifacts/7-5-deferred-transaction-re-evaluation-re-dissemination-addendum.md"
MUT = "/Users/slp/.claude/jobs/15cb33de/tmp/mut/run.py"
BR = "story-7-5-fr15-fr13"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo] + list(args), text=True)


def short(repo, ref):
    return git(repo, "rev-parse", "--short", ref).strip()


REPOS = (BC, MP, RT, ND)
# The story's baselines (story file, "Baselines"): the diff runs from them, not from a moving main.
BASE = {BC: "fd59398", MP: "99ef88d", RT: "41863ac", ND: "0164110"}
HEAD = {BC: "7a00af3", MP: "fdd1dda", RT: "9e8a48b", ND: "d707f4b"}
# The code-review fix commits on top of the dev-story heads: the "Code review" section diffs HEAD..CR_HEAD; every other
# diff section stays on BASE..HEAD (7.4's pattern). The algorithms, the examples and the tests are read at CR_HEAD.
CR_HEAD = {BC: "25dbf5c", MP: "723bf98", RT: "112b88d", ND: "d707f4b"}
# The Project Lead's post-review commits on top of the blockchain's review head (DEC-381, then DEC-382): their own section.
POST = ["e8fa444", "e0107de"]
FIX_HEAD = {BC: POST[-1]}
# A tooling commit on top (no Rust source), accepted when it touches only these files.
TOOL = {BC: ("44d31d2", [".cargo/config.toml"])}
# The node-seed ownership move (post-review, the Project Lead): the runtime defines node_seed, the blockchain drops it.
OWN = {BC: "2c85967", RT: "110abcb"}
# FR13 keeps its dry-run's signature report (post-review, the Project Lead): mempool mark_verified_where, blockchain the call.
KEEP = {BC: "9409359", MP: "0449e73"}
_CHAIN = {BC: POST + ["44d31d2", "2c85967", "9409359"], RT: ["110abcb"], MP: ["0449e73"]}
READ = {r: KEEP.get(r, OWN.get(r, CR_HEAD[r])) for r in REPOS}
SCOPE = {BC: ("src",), MP: ("src",), RT: ("src",), ND: ("src", "tools/footprint/probe/src")}
NAME = {BC: "moonblokz-blockchain", MP: "moonblokz-mempool", RT: "moonblokz-node-runtime", ND: "moonblokz-node-rp2040"}
SHORTN = {BC: "blockchain", MP: "mempool", RT: "node-runtime", ND: "node-rp2040"}
PRN = {BC: "#51", MP: "#8", RT: "#4", ND: "#5"}
for r in REPOS:
    assert short(r, BASE[r]) == BASE[r] and short(r, HEAD[r]) == HEAD[r], r
    assert git(r, "merge-base", "--is-ancestor", BASE[r], HEAD[r]) == "", r
    assert short(r, CR_HEAD[r]) == CR_HEAD[r], r
    if CR_HEAD[r] != HEAD[r]:
        assert short(r, CR_HEAD[r] + "^") == HEAD[r], r              # one review commit per repository
    if r in _CHAIN:
        assert [short(r, c) for c in git(r, "rev-list", "--reverse", "%s..%s" % (CR_HEAD[r], READ[r])).split()] == _CHAIN[r], r
    assert short(r, BR) == READ[r], (r, short(r, BR))                  # the branch has not moved since this page was built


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
NS = {r: numstat(r, BASE[r], HEAD[r], *SCOPE[r]) for r in REPOS}
SRC = NS
ADD = sum(a for r in REPOS for a, _, _ in SRC[r])
DEL = sum(d for r in REPOS for _, d, _ in SRC[r])
NFILES = sum(len(SRC[r]) for r in REPOS)
assert {SHORTN[r]: len(SRC[r]) for r in REPOS} == {"blockchain": 25, "mempool": 1, "node-runtime": 2, "node-rp2040": 2}, {SHORTN[r]: len(SRC[r]) for r in REPOS}
for r in REPOS:                                     # nothing outside the scope moved (no manifest change)
    rest = [p for _, _, p in numstat(r, BASE[r], HEAD[r]) if not p.startswith(SCOPE[r])]
    assert rest == [], (SHORTN[r], rest)
B = budget()
assert B["tot"] == ADD, (B, ADD)

COMMITS = []
for repo in REPOS:
    COMMITS += [(SHORTN[repo], c.split(" ", 1)) for c in
                git(repo, "log", "--reverse", "--format=%h %s", "%s..%s" % (BASE[repo], HEAD[repo])).strip().split("\n")]
KB_COMMITS = [("info", c.split(" ", 1)) for c in git(KB, "log", "--reverse", "--format=%h %s", "main..%s" % BR).strip().split("\n")]
assert [h for _, (h, _) in KB_COMMITS] == ["9ab8f6f", "b792f93", "aa068df", "a0b78ce", "86b492b", "2375d2a", "b41f955", "192003e", "827f39e", "34bd5ed", "cc2ac61"], KB_COMMITS
NS_KB = numstat(KB, "main", BR)

TC = {r: (count_tests(r, BASE[r]), count_tests(r, HEAD[r])) for r in (BC, MP)}
# Runs per scheme (story Completion Notes; every scheme): blockchain 689 -> 703 at the dev-story, 711 after the review; mempool 40 -> 42.
RUNS = {BC: (689, 703), MP: (40, 42)}
RUNS_CR = {BC: 711, MP: 42}
RUNS_FIX = {BC: 714}           # 713 after DEC-381, 714 after DEC-382
assert TC == {BC: (689, 703), MP: (43, 45)}, TC     # static #[test] counts (every cfg arm once)
TC_CR = {r: count_tests(r, CR_HEAD[r]) for r in (BC, MP)}
assert TC_CR == {BC: 711, MP: 45}, TC_CR
assert [count_tests(BC, c) for c in POST] == [713, 714] and count_tests(BC, OWN[BC]) == 712 and count_tests(BC, KEEP[BC]) == 713
assert count_tests(MP, KEEP[MP]) == 46


def _prod_text(repo, ref, path):
    lines = show(repo, ref, path)
    t = next((i for i, l in enumerate(lines) if l.startswith("mod tests")), len(lines))
    return "\n".join(lines[:t])


NUNSAFE = sum(_prod_text(r, HEAD[r], p).count("unsafe {") - _prod_text(r, BASE[r], p).count("unsafe {")
              for r in REPOS for _, _, p in SRC[r] if p.endswith(".rs") and "/tests/" not in p)
assert NUNSAFE == 0, NUNSAFE

# --------------------------------------------------------------------------- sources at the review heads (asserted lines)
_MD = src_cr(BC, "src/api/mempool_drive.rs")
_TI = src_cr(BC, "src/api/transaction_intake.rs")
_RD = src_cr(BC, "src/api/redissemination.rs")
_STEP = src_cr(BC, "src/api/step.rs")
_ADM = src_cr(BC, "src/api/admission.rs")
_SW = src_cr(BC, "src/api/switch.rs")
_GEN = src_cr(BC, "src/api/genesis.rs")
_PRNG = src_cr(BC, "src/prng.rs")
_CALLS = src_cr(BC, "src/api/calls.rs")
_OUT = src_cr(BC, "src/api/outcomes.rs")
_MPL = src_cr(MP, "src/lib.rs")
_RTL = src_cr(RT, "src/lib.rs")
_NDM = src_cr(ND, "src/main.rs")
_T = src_cr(BC, "src/api/tests/mempool_drive.rs")
_TR = src_cr(BC, "src/api/tests/redissemination.rs")
_TE = src_cr(BC, "src/api/tests/evidence.rs")
_AGENTS = open(WS + "/AGENTS.md", encoding="utf-8").read()
_STY = open(STORY, encoding="utf-8").read()


def in_order(text, start, keys):
    body = text[text.index(start):]
    pos = [body.index(k) for k in keys]
    assert pos == sorted(pos), (start, pos)


def has(text, *frags):
    for f in frags:
        assert f in text, f


# receive_block's tail: the re-entry, then FR15, then support, then FR13.
in_order(_ADM, "pub fn receive_block(", ["self.reenter_after_failed_restore(now);", "self.reevaluate_if_due();",
                                         "self.evaluate_support(x_idx", "self.choose_redissemination(&block)"])
has(_ADM, "if outcome == ReceiveBlockOutcome::AcceptedSilently\n            && self.is_ready()\n            && let Some(hash) = self.choose_redissemination(&block)")
# FR15
has(src_cr(BC, "src/api/restart.rs"), "        self.reevaluate_if_due();\n")
has(src_cr(BC, "src/api/step.rs"), "&& cx.inputs().all(|input| input.as_balance().is_none())", "&& (projection.complete || projection.saw_balance_block)")
in_order(src_cr(BC, "src/api/step.rs"), "fn apply_complex(", ["let mut every_key_known = true;", "if let Some((reason, reference)) = deferred {",
                                                       "&& cx.inputs().all(|input| input.as_balance().is_none())", "self.check_vote_target(vote).map_err(&invalid)?;", "// Pass 2, in order"])
has(_MD, "self.reevaluation_due = true;", "if core::mem::take(&mut self.reevaluation_due) && self.is_ready() {",
    "let mut copy = [0u8; MAX_TRANSACTION_SIZE];", "let judgment = self.judge_on_chain(&tx, next, scan_pending);",
    "if judgment.outcome == O::AlreadyConfirmed {", "self.mempool.remove_where(|entry| entry.as_bytes() == bytes);",
    "if judgment.scan_fault {\n                    continue;", "judgment.outcome == O::AcceptedToMempool,", "#[inline(never)]\n    fn reevaluate_deferred(")
in_order(_MD, "fn reevaluate_deferred(", ["self.next_block()", "deferred_from(slot)", "copy_from_slice(bytes)", "TransactionView::from_bytes(&copy[..len])",
                                          "self.judge_on_chain(", "remove_where", "scan_fault", "settle_deferred("])
has(_SW, "        self.reevaluation_due = false;")
# the shared judgment
has(_TI, "pub(super) fn judge_on_chain(", "self.judge_on_chain(tx, (head, h, s), true)", "match scan.then(|| self.already_confirmed(tx, head, s))",
    "signatures_verified: derivation.signatures_verified,", "judgment.signatures_verified,\n            judgment.scan_fault,")
in_order(_TI, "pub(super) fn judge_on_chain(", ["inclusion_floor(tx) > s", "already_confirmed", "apply_transaction(tx, NONE_REF", "outcome_of(reason", "(scan_fault || future)"])
# DEC-374 in the step
has(_STEP, "derivation.signatures_verified = seeded;", "derivation.signatures_verified = debits || is_genesis_zero;",
    "every_key_known &= key_known;", "every_key_known &= address.is_some();", "derivation.signatures_verified = every_key_known;",
    "derivation.signatures_verified = false;\n        let vote = tx.vote();",
    "|| (self.is_ready() && self.mempool.verified_by_hash(&tx.hash()))")
assert "idx != NONE_REF && self.is_ready()" not in _STEP
# FR13
has(_RD, "pub(super) fn of(block: &BlockView<'a>) -> Option<Self> {", "if ratio_at_least(self.fee, self.len, fee, len) {",
    "if inclusion_floor(candidate) > self.sequence {", "candidate.as_registration().is_some() && self.has_complex",
    "candidate.as_complex().is_some() && self.has_registration", ".filter(|tx| ratio_at_least(transaction_fee(tx, false), tx.len(), fee, len))",
    "self.fixed + ahead + len <= limit", "fixed: block.serialized_bytes().len().saturating_sub(payload) + carry_forwards,",
    "let idx = self.blocks.find(block.sequence(), &block.hash())?;", "if !self.blocks.get(idx)?.is_on_active_chain() {",
    "let limit = self.enforceable_block_size_limit() as usize;", "|| stream.next_u64(),",
    "#[inline(never)]\n    pub(super) fn choose_redissemination(", "let judgment = self.judge_on_chain(&chosen, next, false);",
    "if judgment.signatures_verified {\n                self.mempool\n                    .mark_verified_where(|entry| entry.as_bytes() == bytes);", "if judgment.outcome == O::AcceptedToMempool {",
    "if self.mempool.defer_where(|entry| entry.as_bytes() == bytes) == 0 {", "&& self.fixed_outputs + ahead_outputs + utxo_outputs(candidate) <= max_outputs",
    "fixed_outputs += utxo_outputs(&tx);", "let max_outputs = usize::from(self.enforceable_max_utxo_outputs());")
in_order(_RD, "pub(super) fn choose_redissemination(", ["Bound::of(block)?", "is_on_active_chain()", "self.next_block().ok()?", "loop {", "choose_eligible(",
                                                       "copy_from_slice(bytes)", "self.judge_on_chain(&chosen, next, false)", "mark_verified_where(", "Some(chosen.hash())", "defer_where("])
has(_MPL, "let own_only = own > 0;", "let pick = (draw() % count as u64) as usize;", "if all == 0 {\n            return None;",
    "entry.is_verified |= verified;", "entry.is_scan_pending = false;", "struct Flags {", "pub fn mark_verified_where<F>(&mut self, mut pred: F) -> u16", "pub fn deferred_from(&self, slot: usize)",
    "(&raw mut (*p).prng).write(Xoshiro256PlusPlus::from_seed(sub_seed));")
assert "pub fn recheck_eligibility" not in _MPL
# DEC-377
has(_PRNG, 'const SUBSEED_DOMAIN: &[u8] = b"MoonBlokz/subseed/v1";', '"a sub-seed label is at most 32 bytes"')
assert "fn node_seed" not in _PRNG and "node_seed" not in src_cr(BC, "src/lib.rs").split("pub use", 1)[-1].split("\n")[0]
has(_GEN, "u64::from_le_bytes(core::array::from_fn(|i| sub[i]))", 'const REDISSEMINATION_SEED_LABEL: &[u8] = b"redissemination";')
has(_RTL, "pub fn node_seed(private_key: &[u8; PRIVATE_KEY_SIZE], entropy: &[u8; 32]) -> [u8; 32] {", 'const NODE_SEED_DOMAIN: &[u8] = b"MoonBlokz/node-seed/v1";',
    "moonblokz_chain_types::calculate_hash(&preimage)", "    seed: [u8; 32],")
assert "pub use moonblokz_blockchain::node_seed" not in _RTL
has(_NDM, "RoscRng.fill_bytes(&mut entropy);", "let node_seed = moonblokz_node_runtime::node_seed(&key, &entropy);")
in_order(_NDM, "fn load_identity(", ["load_private_key()", "RoscRng.fill_bytes", "node_seed(&key", "Crypto::new(key)"])
has(_CALLS, "pub fn mempool_transaction(&self, hash: &[u8; 32]) -> Option<TransactionView<'_>> {")
has(_OUT, "AcceptedAndSendReDisseminatedTx([u8; 32]),")
has(_AGENTS, "- `cd moonblokz-blockchain && cargo +nightly miri test init_`, same command in `moonblokz-mempool` and `moonblokz-vote`")
assert "sha2_backend" not in _AGENTS
for _r, (_t, _files) in TOOL.items():
    assert short(_r, _t + "^") == FIX_HEAD[_r] and [p for _, _, p in numstat(_r, FIX_HEAD[_r], _t)] == _files, (_r, numstat(_r, FIX_HEAD[_r], _t))
_CARGO_CFG = "\n".join(show(BC, TOOL[BC][0], ".cargo/config.toml"))
has(_CARGO_CFG, "[target.'cfg(miri)']", """rustflags = ["--cfg", 'sha2_backend="soft"']""")
has(_TE, "assert_eq!(counted(&TX_SIGNATURE_VERIFICATIONS) - signatures, 2 * d_txs);")
has(_STY, "**AC4 — FR13 qualification and choice", "only when the outcome is still `AcceptedSilently`, the node is Ready and no re-entry ran",
    "DEC-377 names `moonblokz_node_runtime::node_seed`" if False else "moonblokz_node_runtime::node_seed")


# --------------------------------------------------------------------------- tooltips
TIPS = [
    ("self.reevaluation_due = true;", "DEC-371: every FR32 step (3) - a promoted head extension, a committed switch, a restore's success end - flags one FR15 pass for the root of this call."),
    ("self.reevaluate_if_due();", "DEC-371: once per receive_block, after any switch and re-entry, before support and FR13; Ready only; the flag is taken (cleared)."),
    ("let mut copy = [0u8; MAX_TRANSACTION_SIZE];", "The pass frame's copy buffer: the dry-run takes &mut self, which the pool's own bytes would keep borrowed. MAX_TRANSACTION_SIZE = the block room bound (payload - 2)."),
    ("self.judge_on_chain(", "DEC-372: FR14's chain half, shared with intake - the window scan only when `scan` (intake, or a scan-pending entry, DEC-373)."),
    ("self.mempool.remove_where(|entry| entry.as_bytes() == bytes);", "DEC-373: a scan-pending entry the rescan finds on the chain leaves - FR32 step (2)'s removal, late. Slots are stable across the compaction."),
    ("self.mempool.settle_deferred(", "DEC-371 / DEC-374: Promoted iff AcceptedToMempool; the verified bit is OR-ed; the scan mark cleared."),
    ("derivation.signatures_verified", "DEC-374: a per-dry-run report - every signer key was known and every signature verified (or already known valid). Block derivation ignores it."),
    ("|| (self.is_ready() && self.mempool.verified_by_hash(&tx.hash()))", "DEC-374: the `idx != NONE_REF` guard is gone; intake never finds its own bytes (Duplicate-in-mempool answers first), FR15 finds its own entry's bit."),
    ("self.choose_redissemination(&block)", "DEC-376 / DEC-378: only when the outcome is still AcceptedSilently (support takes the call's one component) and the node is Ready."),
    ("let own_only = own > 0;", "DEC-376: own-first - the own qualifying entries when there are any, else all of them."),
    ("let pick = (draw() % count as u64) as usize;", "DEC-376: the stream is drawn only once a candidate qualifies; the pick runs in slot order."),
    ("pub fn node_seed(", "DEC-377: SHA-256(\"MoonBlokz/node-seed/v1\" || private_key || 32 bytes of entropy). The key gives secrecy, the entropy per-boot freshness."),
    ("pub(crate) fn derive_subseed(", "DEC-377: SHA-256(\"MoonBlokz/subseed/v1\" || node_seed || label): one-way, so a broken stream reveals neither the root nor a sibling."),
    ("RoscRng.fill_bytes(&mut entropy);", "DEC-377 (DEC-296 amended): 32 ring-oscillator bytes, hashed with the key - never the seed alone."),
    ("struct Flags {", "Implementation choice: the three admission flags travel as one Copy struct through FR33's eviction paths (keeps insert_tx at clippy's argument limit)."),
]

# --------------------------------------------------------------------------- tags
ADD_T = ("add", "added", None)
MOD_T = ("mod", "modified", None)
T15 = ("fr", "FR15", "DEC-371..375: the Deferred entries judged once per call at the root.")
T13 = ("fr", "FR13", "DEC-376 / DEC-378: the re-dissemination addendum.")
T74 = ("fr", "verified bit", "DEC-374: set whenever the dry-run verified every signature.")
T77 = ("fr", "node seed", "DEC-377: one 32-byte seed, SHA-256 sub-seeds.")
T73 = ("fr", "scan-pending", "DEC-373: 7.3's scan-fault admissions rescanned.")


def prod(repo, path, ref=None):
    lines = show(repo, ref or HEAD[repo], path)
    t = next((i + 1 for i, l in enumerate(lines) if l.startswith(("mod tests", "#[cfg(test)]\nmod tests"))), 10 ** 9)
    for i, l in enumerate(lines):
        if l.startswith("mod tests"):
            t = i + 1
            break

    def pred(h):
        st = int(re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", h).group(1))
        return st < t
    return pred


FILES = [
    ("f-md", BC, "src/api/mempool_drive.rs", "mempool_drive.rs &#x2014; the FR15 pass", [MOD_T, T15, T73],
     "The flag set by step (3), the root's consumer, and the pass: copy, judge, rescan-and-remove or settle.", "Called from <code>receive_block</code>&#x2019;s root (DEC-371)."),
    ("f-ti", BC, "src/api/transaction_intake.rs", "transaction_intake.rs &#x2014; one FR14 judgment", [MOD_T, T15, T74],
     "<code>classify_transaction</code> split: steps 1&#x2013;2 stay, steps 3&#x2013;4 and the future cap become <code>judge_on_chain(tx, next, scan)</code>, returning the outcome, the signature report and the scan fault.",
     "Intake (scan on) and FR15 (scan only for a scan-pending entry) call it (DEC-372)."),
    ("f-step", BC, "src/api/step.rs", "step.rs &#x2014; the signature report and the guard", [MOD_T, T74],
     "<code>signatures_verified</code> set per arm after the signature phase; <code>every_key_known</code> over pass 1; the <code>idx != NONE_REF</code> guard dropped.", "Every dry-run and derivation (DEC-374)."),
    ("f-rd", BC, "src/api/redissemination.rs", "redissemination.rs &#x2014; FR13", [ADD_T, T13],
     "<code>Bound::of</code> reads the delivered block; <code>Bound::qualifies</code> the four conditions; <code>choose_redissemination</code> the trigger and the seeded choice.", "New module (<code>mod redissemination;</code>)."),
    ("f-adm", BC, "src/api/admission.rs", "admission.rs &#x2014; receive_block&#x2019;s tail", [MOD_T, T15, T13],
     "FR15 after the re-entry, FR13 after support.", "The one external block entry point."),
    ("f-out", BC, "src/api/outcomes.rs", "outcomes.rs &#x2014; the new outcome", [MOD_T, T13], "<code>AcceptedAndSendReDisseminatedTx([u8; 32])</code>.", "DEC-316 / DEC-378."),
    ("f-calls", BC, "src/api/calls.rs", "calls.rs &#x2014; the bridge&#x2019;s read", [MOD_T, T13], "<code>mempool_transaction(&amp;hash)</code>.", "No Ready gate (DEC-378)."),
    ("f-prng", BC, "src/prng.rs", "prng.rs &#x2014; the seed derivation", [MOD_T, T77], "The root <code>Prng</code> goes; <code>derive_subseed</code> and <code>node_seed</code> by SHA-256.", "DEC-377."),
    ("f-gen", BC, "src/api/genesis.rs", "genesis.rs &#x2014; the constructor", [MOD_T, T77], "<code>node_seed: [u8; 32]</code>; the salt, the mempool and the FR13 stream from sub-seeds; the flag.", "<code>init</code> / <code>new</code>."),
    ("f-mod", BC, "src/api/mod.rs", "api/mod.rs &#x2014; fields", [MOD_T, T15, T77], "<code>reevaluation_due</code>, <code>redissemination</code>; <code>signatures_verified</code> in <code>BlockDerivation</code>; <code>prng</code> gone.", "&#x2014;"),
    ("f-sw", BC, "src/api/switch.rs", "switch.rs &#x2014; the re-entry clears the flag", [MOD_T, T15], "<code>reenter_collecting</code>.", "DEC-371."),
    ("f-lib", BC, "src/lib.rs", "lib.rs &#x2014; export", [MOD_T, T77], "<code>pub use prng::node_seed;</code> and the docs.", "&#x2014;"),
    ("f-appr", BC, "src/approval.rs", "approval.rs &#x2014; a test seam", [MOD_T, T15], "<code>FR15_PASSES</code> (test-only counter).", "<code>one_pass_per_call</code>."),
    ("f-mp", MP, "src/lib.rs", "mempool lib.rs &#x2014; the crate surfaces", [MOD_T, T15, T13, T73, T77],
     "<code>is_scan_pending</code>, <code>Flags</code>, <code>deferred_from</code>, <code>settle_deferred</code>, <code>choose_eligible</code>, the 32-byte sub-seed; <code>recheck_eligibility</code> gone.", "Leaf crate: no key, window or qualification rule."),
    ("f-rt", RT, "src/lib.rs", "node-runtime lib.rs", [MOD_T, T77], "<code>node_seed</code> re-exported; <code>run</code> takes 32 bytes.", "The bridge."),
    ("f-nd", ND, "src/main.rs", "node-rp2040 main.rs", [MOD_T, T77], "<code>load_identity</code> derives the seed from the key and 32 <code>RoscRng</code> bytes.", "Boot, Core 0."),
    ("f-probe", ND, "tools/footprint/probe/src/main.rs", "footprint probe", [MOD_T, T77], "The probe passes a 32-byte seed.", "Measurement only."),
]


def files_html():
    out = []
    for fid, repo, path, title, tags, what, why in FILES:
        c = hunk_card(repo, path, "dev-story", (path.split("/")[-1] if repo == BC else "%s/%s" % (SHORTN[repo], path)), tags, what, why, prod(repo, path))
        out.append('<section class="filesec" id="%s"><div class="fh"><h3>%s</h3><span class="badge">%s</span></div>%s</section>' % (fid, title, SHORTN[repo], c))
    return "".join(out)


TEST_PATHS = [(r, p, a, d) for r in REPOS for a, d, p in SRC[r] if "/tests/" in p or p.endswith("tests.rs")]
TESTFILE_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (SHORTN[r], p, a, d) for r, p, a, d in TEST_PATHS)
KB_ROWS = "".join('<tr><td>info</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (p, a, d) for a, d, p in NS_KB)
COMMIT_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td>%s</td></tr>' % (r, h, esc(s)) for r, (h, s) in COMMITS + KB_COMMITS)
SIDE_FILES = "".join('<li><a href="#%s">%s</a></li>' % (fid, ("probe " if "/probe/" in path else "") + path.split("/")[-1] + ("" if repo == BC else " (%s)" % SHORTN[repo])) for fid, repo, path, *_ in FILES)
RANGES = " &#xB7; ".join("%s %s &#x2192; %s (PR %s)" % (SHORTN[r], BASE[r], HEAD[r], PRN[r]) for r in REPOS)

# --------------------------------------------------------------------------- footprint
FP = json.load(open(FPJ, encoding="utf-8"))
SCHEMES = ("schnorr", "bls-min-sig", "bls-min-pk")
FPB = {s: FP[s]["base"] for s in SCHEMES}
FPA = {s: FP[s]["branch"] for s in SCHEMES}
for s in SCHEMES:
    assert FPB[s]["scheme"] == FPA[s]["scheme"] == s
    assert FPA[s]["budget"]["stack_ok"] and FPA[s]["budget"]["margin"] >= 0, s
_d = lambda f: [f(FPA[s]) - f(FPB[s]) for s in SCHEMES]
assert _d(lambda x: x["blockchain"]["ram"]) == [-8, 0, 0]
assert _d(lambda x: x["node"]["chain_pool"]) == [24, 16, 16]
assert _d(lambda x: x["node"]["peak"]) == [56, 104, 80]
assert _d(lambda x: x["blockchain"]["stack"]["receive_block"]) == [104, 0, -8]      # dev-story +160 / +48 / +40; the review -48 each; DEC-381 -8 / 0 / 0
assert [FPA[s]["budget"]["margin"] for s in SCHEMES] == [20938, 22082, 20898]
assert [FPA[s]["budget"]["max_nodes_fit"] for s in SCHEMES] == [1410, 452, 527]
FLASH_D = _d(lambda x: x["node"]["flash"])
BCFLASH_D = _d(lambda x: x["blockchain"]["flash"])
MARGIN_D = _d(lambda x: x["budget"]["margin"])

FP_ROWS = [
    ("Binary size (node flash)", lambda x: x["node"]["flash"], "lower", ""),
    ("blockchain flash (probe)", lambda x: x["blockchain"]["flash"], "lower", "sub"),
    ("Static RAM (<code>.data + .bss + .uninit</code>)", lambda x: x["node"]["ram_static"], "lower", ""),
    ("blockchain task <code>POOL</code> (<code>chain_pool</code>: the <code>Blockchain</code> + by-value arguments)", lambda x: x["node"]["chain_pool"], "lower", "sub"),
    ("probe <code>SLOT</code> (the <code>Blockchain</code> alone)", lambda x: x["blockchain"]["ram"], "lower", "sub"),
    ("Blockchain stack peak (node ELF, from the task poll)", lambda x: x["node"]["peak"], "lower", ""),
    ("blockchain task poll frame", lambda x: x["node"]["poll_frame"], "lower", "sub"),
    ("Core 0 main stack required (1.25 &#xD7; peak)", lambda x: x["budget"]["stack_required"], "lower", "sub"),
    ("264&#xA0;KB margin", lambda x: x["budget"]["margin"], "higher", ""),
    ("Largest <code>MAX_NODES</code> that fits (<code>max_nodes_fit</code>)", lambda x: x["budget"]["max_nodes_fit"], "higher", ""),
    ("probe entry point: <code>receive_block</code> (FR15 under it; FR13 its own frame since the review)", lambda x: x["blockchain"]["stack"]["receive_block"], "lower", ""),
    ("probe entry point: <code>initialize_from_storage</code>", lambda x: x["blockchain"]["stack"]["initialize_from_storage"], "lower", ""),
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
    a = lane("A &#xB7; One receive_block call", "the chain may change several times; FR15 and FR13 run once, at the root", ["blockchain"],
             nd("old", "Chain changes", "direct extension &#xB7; stored children &#xB7; switch &#xB7; restore", "admit / drive_forward_extension / compare_and_switch: the per-block step pair with FR32 steps (1) and (2).", "Stories 6.x, 7.4"),
             nd("new", "FR32 step (3) &#xB7; flag", "<code>expire_mempool()</code> sets <code>reevaluation_due</code>",
                "At each completion: promote_head_extension (per promoted block), commit_switch, restore_original's success end. Several completions, one flag.", "DEC-371"),
             nd("old", "DEC-205 re-entry", "<code>reenter_collecting</code> clears the pool <i>and the flag</i>", "If a failed restore asked for it: the pool is emptied (DEC-315), nothing is left to judge.", "DEC-315 / DEC-371"),
             nd("new", "FR15 pass &#xB7; root", "<code>reevaluate_if_due()</code>", "Once, if the flag was set and the node is Ready: every Deferred entry, slot by slot (Lane B).", "DEC-371"),
             nd("old", "FR12 support", "<code>evaluate_support</code>", "Unchanged; on a support message the outcome is AcceptedAndSendSupport.", "Story 6.4"),
             nd("new", "FR13 &#xB7; root", "<code>choose_redissemination(&amp;block)</code>", "Only if the outcome is still AcceptedSilently and the node is Ready (Lane C).", "DEC-376 / DEC-378"),
             stk(nd("ok", "One outcome", "<code>AcceptedAndSendReDisseminatedTx(hash)</code>", "Or AcceptedSilently / AcceptedAndSendSupport; NextCall unchanged."),
                 nd("ev", "Never", "support + FR13 together", "Support wins; FR13 is dropped, not deferred, and its stream is not drawn.")))
    b = lane("B &#xB7; The FR15 pass", "reevaluate_deferred, #[inline(never)], its own frame", ["blockchain", "mempool"],
             nd("new", "Cursor", "<code>deferred_from(slot)</code>", "The next Deferred entry at or after slot, with its scan-pending flag. Slots never move during the pass.", "mempool"),
             nd("new", "Copy", "<code>[u8; MAX_TRANSACTION_SIZE]</code>", "The entry's bytes into the pass frame: the dry-run takes &mut self.", "DEC-371"),
             nd("new", "Judge", "<code>judge_on_chain(tx, next, scan_pending)</code>", "FR14's chain half: the window scan only for a scan-pending entry (DEC-372 / DEC-373), then the step's dry-run for h + 1 at NONE_REF and the future cap. Signatures skip via the entry's own verified bit (DEC-374).", "DEC-372"),
             stk(nd("new", "Scan-pending &#xB7; on the chain", "<code>remove_where(bytes)</code>", "FR32 step (2)'s removal, late (DEC-373)."),
                 nd("loc", "Scan-pending &#xB7; read fails", "untouched", "Deferred, still pending, no bit set."),
                 nd("new", "Otherwise &#xB7; settle", "<code>settle_deferred(at, Accepted, signatures_verified)</code>", "Promoted iff AcceptedToMempool; verified |= report; scan mark cleared.")),
             stk(nd("ok", "Promoted", "ordinary, verified", "Visible to FR45 / FR43 / FR13."), nd("ok", "Remains-Deferred", "kept, maybe verified", "Never Rejected, never removed by FR15.")))
    c = lane("C &#xB7; FR13", "Bound::of (the delivered block's view) &#x2192; choose_eligible", ["blockchain", "mempool"],
             nd("new", "Trigger", "a transaction block, an ordinary transaction, on the active chain at the end", "Bound::of: None for a non-transaction block or carry-forwards only; then blocks.find(sequence, hash) and is_on_active_chain.", "DEC-376"),
             nd("new", "Bound", "cheapest ordinary fee-per-byte; fixed space = header + count + carry-forwards", "Carry-forwards (mandatory replay) never set the bound; they occupy space ahead of every mempool transaction.", "DEC-376"),
             nd("new", "qualifies (1)&#x2013;(5)", "strictly higher &#xB7; greedy turn (bytes) &#xB7; refs below the block &#xB7; content class &#xB7; greedy turn (UTXO outputs)",
                "fixed + &#x3A3; block transactions with fee-per-byte &#x2265; the candidate's + its length &#x2264; block_size_limit; the same for UTXO outputs against max_utxo_outputs (DEC-380, code review).", "DEC-376 / DEC-380"),
             nd("new", "choose_eligible", "own-first, uniform, slot order", "Counts the qualifying ordinary entries (and the own ones); draws only if one qualifies; pick = draw % count.", "mempool"),
             nd("new", "Dry-run the chosen", "<code>judge_on_chain(chosen, next, false)</code>", "Code review, DEC-379: an ordinary entry was admissible, not necessarily valid after this block. Not Accepted &#x2192; the entry marked Deferred by its bytes and, since DEC-382, the choice drawn again among the rest. Post-review: a dry-run that verified every signature sets the entry's verified bit either way (mark_verified_where, DEC-374).", "DEC-379 / DEC-382 / DEC-374"),
             stk(nd("ok", "Hash", "the bridge reads it with <code>mempool_transaction</code>", "None if it left before the read: the bridge drops it."),
                 nd("loc", "Refused", "Deferred, then drawn again among the rest", "DEC-382 (post-review, amends DEC-379): the loop ends at a valid candidate or none; each refused entry leaves the candidates.")))
    d = lane("D &#xB7; The node seed", "one 32-byte seed per construction, never stored", ["node-rp2040", "node-runtime", "blockchain", "mempool"],
             nd("new", "Boot (production)", "<code>load_identity</code>: key + the board&#x2019;s entropy (RP2040: 32 <code>RoscRng</code> bytes) &#x2192; the runtime&#x2019;s <code>node_seed</code>",
                "moonblokz_node_runtime::node_seed = SHA-256(\"MoonBlokz/node-seed/v1\" || key || entropy), before Crypto::new takes the key. The seed is the runtime's to give (post-review, 110abcb / 2c85967); which entropy is good is the board's question (a TRNG may pass through or directly). Tests / simulator: any known seed.", "DEC-377"),
             nd("new", "Blockchain::init", "<code>node_seed: [u8; 32]</code>", "Every sub-seed = SHA-256(\"MoonBlokz/subseed/v1\" || node_seed || label); the root is not kept.", "DEC-377"),
             stk(nd("new", "mempool", "FR33 eviction stream", "Xoshiro256PlusPlus::from_seed(sub)."),
                 nd("new", "support-dedupe", "FR26 salt", "The sub-seed's first 8 bytes (DEC-230)."),
                 nd("new", "redissemination", "FR13 stream (the dead root Prng's place, &#x2212;8&#xA0;B)", "Not reseeded at a re-entry."),
                 nd("loc", "exchange", "FR43 (10.4)", "Label reserved; no code yet.")),
             nd("ev", "Never seeded", "ADR-015 subgroup &#xB7; FR38 &#xB7; FR50 &#xB7; FR45 order &#xB7; signing", "Consensus or reproducibility depends on them."))
    return '<div class="ag">%s</div>' % (a + b + c + d)


# --------------------------------------------------------------------------- algorithms
def fn(x):
    return ' <span class="fn">%s</span>' % x


ALGOS = [
    ("A", "FR15: the pass over the Deferred entries", ["mempool_drive.rs", "lib.rs (mempool)"],
     ol([("n", "Each FR32 step (3) in the call sets <code>reevaluation_due</code>; a re-entry to collecting clears it." + fn("expire_mempool")),
         ("n", "At the root, after the switch and a possible re-entry: take the flag; if it was set and the node is Ready, run the pass." + fn("reevaluate_if_due")),
         ("n", "<code>next_block()</code> &#x2192; (head, h, s = h + 1); none &#x2192; return." + fn("reevaluate_deferred")),
         ("n", "From slot 0: the next Deferred entry and its scan flag (<code>deferred_from</code>); copy its bytes into the frame buffer; frame a view over the copy (unparseable &#x2192; skip)."),
         ("n", "<code>judge_on_chain(tx, next, scan = scan_pending)</code> (Procedure B)."),
         ("n", "Scan-pending and Already-confirmed &#x2192; remove the entry by its exact bytes; scan-pending and the scan faulted again &#x2192; leave it untouched."),
         ("n", "Otherwise <code>settle_deferred(slot, outcome == AcceptedToMempool, signatures_verified)</code>: Promoted or Remains-Deferred, verified OR-ed, scan mark cleared. Continue at slot + 1."),
         ]) + '<span class="bd">RAM checks per entry, one read per UTXO input (the resolve), a signature verification only where the entry&#x2019;s bit is not set and its keys are known; the window scan only for a scan-pending entry. Host: 13.7&#xA0;&#xB5;s for 16 verified Deferred entries.</span>',
     spec("DEC-371..375 / AC3", [("m", "&#x201C;once per call at the root, when step (3) ran in it&#x201D;"), ("m", "&#x201C;never Rejected, never removed (D3&#x2019;s scan-confirmed removal is FR32 step (2)&#x2019;s, applied late)&#x201D;"),
                                 ("m", "&#x201C;Ordinary entries are not touched (DEC-367)&#x201D;"), ("m", "&#x201C;No time budget (D5)&#x201D;")])),
    ("B", "FR14&#x2019;s chain half, shared by intake and FR15", ["transaction_intake.rs", "step.rs"],
     ol([("c", "Intake: steps 1&#x2013;2 (the transaction alone, the key search) unchanged, then <code>judge_on_chain(tx, next, scan = true)</code>." + fn("classify_transaction")),
         ("n", "<code>future</code> = the inclusion floor above <i>s</i>." + fn("judge_on_chain")),
         ("c", "If <code>scan</code>: Already-confirmed &#x2192; return it; a read fault &#x2192; <code>scan_fault</code>."),
         ("c", "The step&#x2019;s dry-run for <i>s</i> at <code>NONE_REF</code>, undone by its inverse; a failure maps through <code>outcome_of</code>."),
         ("n", "The step reports <code>signatures_verified</code>: transfer &#x2014; the initializer seeded; registration &#x2014; it debits (or block #0); complex &#x2014; every balance initializer seeded and every UTXO address resolved in pass 1." + fn("apply_transaction")),
         ("c", "An Accepted outcome with <code>scan_fault || future</code> is capped at Deferred."),
         ("n", "Intake stores <code>is_verified = signatures_verified</code>, <code>is_scan_pending = scan_fault</code>." + fn("classify_and_admit")),
         ("n", "<i>Post-review fix, DEC-381:</i> in <code>apply_complex</code>, a transaction without a balance input has its vote target checked (<code>check_vote_target</code>) once, after pass 1 and the deferred UTXO report, before any effect, when the watermark is authoritative (<code>complete || saw_balance_block</code>); Deferred at intake (VoteTargetUnknown)." + fn("apply_complex")),
         ]),
     spec("DEC-372 / DEC-374 / AC2", [("m", "&#x201C;No rule is written twice.&#x201D;"), ("m", "&#x201C;true exactly when its signature phase completed with every signer key known&#x201D;"),
                                      ("m", "&#x201C;signatures_known_valid drops idx != NONE_REF&#x201D;")])),
    ("C", "FR13: qualification", ["redissemination.rs"],
     ol([("n", "<code>Bound::of(block)</code>: no transaction payload &#x2192; None. Over its transactions: sum the payload; carry-forwards &#x2192; fixed space, skipped; others &#x2192; the cheapest fee-per-byte; mark registration / complex present. No ordinary transaction &#x2192; None." + fn("Bound::of")),
         ("n", "fixed = block length &#x2212; payload + carry-forwards."),
         ("n", "<code>qualifies(candidate, fee, limit)</code>: (1) not strictly above the cheapest &#x2192; no; (3) inclusion floor above the block&#x2019;s sequence &#x2192; no; (4) a registration beside a complex transaction, or the reverse &#x2192; no." + fn("Bound::qualifies")),
         ("n", "(2) ahead = &#x3A3; lengths of the block&#x2019;s ordinary transactions with fee-per-byte &#x2265; the candidate&#x2019;s; yes iff fixed + ahead + length &#x2264; limit."),
         ("n", "(5) <i>Code review, DEC-380:</i> the same turn for UTXO outputs &#x2014; the carry-forwards&#x2019; outputs (<code>fixed_outputs</code>, counted in <code>Bound::of</code>) + those of the transactions ahead + the candidate&#x2019;s &#x2264; <code>max_utxo_outputs</code>."),
         ]),
     spec("DEC-376 / DEC-380 / AC4", [("m", "&#x201C;would have fitted at its turn in the creator&#x2019;s FR45 greedy fill&#x201D;"), ("m", "&#x201C;mandatory replay content is never a comparison basis&#x201D;"),
                                      ("m", "DEC-380: &#x201C;a fifth condition on the greedy turn &#x2014; the carry-forwards&#x2019; UTXO outputs (fixed) + &#x2026; &#x2264; max_utxo_outputs&#x201D;"),
                            ("d", "AC4&#x2019;s &#x201C;no re-entry ran&#x201D; is built as &#x201C;Ready at the end of the call&#x201D; (panel)")])),
    ("D", "FR13: trigger and choice", ["redissemination.rs", "admission.rs", "lib.rs (mempool)"],
     ol([("n", "After support, only if the outcome is still AcceptedSilently and Ready." + fn("receive_block")),
         ("n", "<code>Bound::of</code>; the block&#x2019;s slot by <code>blocks.find(sequence, hash)</code>; not on the active chain &#x2192; None." + fn("choose_redissemination")),
         ("n", "<code>next_block()</code> (none &#x2192; None, before any draw); the limit and <code>max_utxo_outputs</code>."),
         ("n", "<code>choose_eligible(qualifies, || stream.next_u64())</code>: count qualifying ordinary entries and own ones; none &#x2192; None (no draw); own_only = own &gt; 0; pick = draw % count among them in slot order." + fn("choose_eligible")),
         ("n", "<i>Code review, DEC-379:</i> copy the pick into the frame (the function is <code>#[inline(never)]</code>) and dry-run it: <code>judge_on_chain(chosen, next, scan = false)</code>."),
         ("n", "<i>Post-review, DEC-374&#x2019;s setter:</i> if the dry-run verified every signature, <code>mark_verified_where(exact bytes)</code> sets the entry&#x2019;s bit &#x2014; accepted or refused &#x2014; before deciding." + fn("mark_verified_where")),
         ("n", "AcceptedToMempool &#x2192; return its SHA-256 hash as <code>AcceptedAndSendReDisseminatedTx</code>."),
         ("n", "<i>Post-review, DEC-382:</i> otherwise <code>defer_where(exact bytes)</code> and loop back to <code>choose_eligible</code> among the rest (a new draw); a mark count of 0 &#x2192; None (an unmarked refusal would loop forever). Ends at a valid candidate or when none qualifies, within the pool&#x2019;s size."),
         ]),
     spec("DEC-376 / DEC-378 / DEC-379", [("m", "&#x201C;the own candidates when any qualifies, else all&#x201D;"), ("m", "&#x201C;support wins, FR13 is skipped in that call&#x201D;"),
                                          ("d", "DEC-379: &#x201C;when it is not Accepted-to-mempool, no addendum in this call and the entry is marked Deferred&#x201D; &#x2014; amended by DEC-382"),
                                          ("m", "DEC-382: &#x201C;a refused candidate is marked Deferred and the choice is drawn again among the rest, until a valid one or none&#x201D;")])),
    ("E", "The node seed", ["lib.rs (node-runtime)", "prng.rs", "genesis.rs", "main.rs (node-rp2040)"],
     ol([("n", "Board: load the key; the board&#x2019;s entropy (the RP2040: 32 <code>RoscRng</code> bytes); the runtime&#x2019;s <code>node_seed = SHA-256(&quot;MoonBlokz/node-seed/v1&quot; &#x2016; key &#x2016; entropy)</code>; then <code>Crypto::new(key)</code>. "
               "<i>Post-review:</i> <code>node_seed</code> lives in <code>moonblokz-node-runtime</code> (110abcb); the blockchain only takes the 32 bytes (2c85967)." + fn("load_identity / node_seed")),
         ("n", "<code>Blockchain::init(.., node_seed)</code>: for each label, <code>SHA-256(&quot;MoonBlokz/subseed/v1&quot; &#x2016; node_seed &#x2016; label)</code>." + fn("derive_subseed")),
         ("n", "mempool &#x2192; <code>Mempool::init(.., sub)</code> (<code>from_seed</code>); support-dedupe &#x2192; the first 8 bytes as the salt; redissemination &#x2192; the FR13 stream field."),
         ]),
     spec("DEC-377 S1&#x2013;S7", [("m", "&#x201C;one construction seed, never stored&#x201D;"), ("m", "&#x201C;one-way and domain-separated&#x201D;"), ("m", "&#x201C;moonblokz_node_runtime::node_seed&#x201D; &#x2014; since 110abcb defined there (at the dev-story the blockchain&#x2019;s, re-exported; panel item 3)")])),
]


def algos_html():
    return "".join('<div class="alg"><h4>%s. %s <span class="fn">&#x2192; %s</span></h4><div>%s</div>%s</div>'
                   % (k, title, " &#xB7; ".join(esc(t) for t in cards), steps, sp) for k, title, cards, steps, sp in ALGOS)


# --------------------------------------------------------------------------- algorithmic changes nobody decided
UNDECIDED = [
    ("The blockchain Miri gate needs <code>sha2</code>&#x2019;s portable backend", "decided (PL, B)",
     "<code>Blockchain::init</code> now hashes (DEC-377&#x2019;s sub-seeds), and Miri cannot run <code>sha2</code> 0.11&#x2019;s hardware SHA intrinsics, so <code>cargo +nightly miri test init_</code> stopped with &#x201C;unsupported&#x201D;. "
     "The dev-story changed the gate command (<code>RUSTFLAGS='--cfg sha2_backend=&quot;soft&quot;' &#x2026;</code>); since <code>44d31d2</code> the blockchain&#x2019;s <code>.cargo/config.toml</code> selects the portable backend under <code>[target.'cfg(miri)']</code> only, and the plain gate runs again (6 tests, 7.8&#xA0;s); the workspace AGENTS.md line is restored.",
     "Decided by the Project Lead after the review: option B (<code>44d31d2</code>).", "(A) move the SHA-256 derivation out of <code>init</code> (a <code>NodeSeeds</code> type) &#x2014; rejected: an API change, and <code>init</code> would no longer take one seed; "
     "(C) a <code>cfg(miri)</code> code path &#x2014; rejected: Miri would test another path.",
     "Code-neutral: no Rust source changes; normal builds and the firmware (its own repository) are unaffected. Miri checks the constructor on <code>sha2</code>&#x2019;s portable backend; the <code>unsafe</code> writes it checks do not depend on the hash.",
     "6 <code>init_</code> tests under Miri, green (plain command)", ["genesis.rs &#x2014; the constructor"]),
    ("FR13 is gated on &#x201C;Ready at the end of the call&#x201D;, not &#x201C;no re-entry ran&#x201D;", "neutral (rare)",
     "<code>if outcome == AcceptedSilently &amp;&amp; self.is_ready() &amp;&amp; let Some(hash) = &#x2026;</code>. AC4 said &#x201C;the node is Ready and no re-entry ran&#x201D;. A re-entry empties the pool (DEC-315); only a second switch in the same call, after the spine reached Ready again, could re-add candidates.",
     "Nobody (deferred-work note).", "A bool set by the re-entry branch in <code>receive_block</code>.", "Best effort either way; FR13 carries no consensus weight.", "&#x2014;", ["admission.rs &#x2014; receive_block&#x2019;s tail"]),
    ("Where <code>node_seed</code> lives", "decided (PL)",
     "At the dev-story <code>node_seed</code> lived in <code>moonblokz-blockchain/src/prng.rs</code>, re-exported by the runtime, although DEC-377 names <code>moonblokz_node_runtime::node_seed</code>. Since <code>110abcb</code> / <code>2c85967</code> the runtime defines it (SHA-256 over the domain, the key and the entropy) and the blockchain drops it; <code>moonblokz-chain-types</code> becomes a normal dependency of the runtime (already in the build).",
     "Decided by the Project Lead after the review: the seed must be the runtime&#x2019;s to give, and which randomness is good differs per hardware.", "Keep it in the blockchain, re-exported (the dev-story&#x2019;s choice).",
     "Code-neutral (the same preimage, the same hash; the firmware already called the runtime&#x2019;s path); node flash &#x2212;28 / &#x2212;32 / &#x2212;28&#xA0;B.", "<code>the_node_seed_is_pinned_and_takes_both_inputs</code> (runtime; its entropy mutant killed)", ["node-runtime lib.rs", "prng.rs &#x2014; the seed derivation"]),
    ("FR13&#x2019;s &#x201C;on the active chain&#x201D; is the block&#x2019;s slot flag at the end", "neutral",
     "<code>blocks.find(block.sequence(), &amp;block.hash())</code>, then <code>is_on_active_chain()</code>. A delivered block that joined and was left behind by a switch in the same call fails; an orphan does not trigger; the parent that promotes it is judged itself.",
     "DEC-376 says &#x201C;judged at the end of the call&#x201D;; the mechanism is the implementation&#x2019;s.", "An ancestor walk from the head; comparing the head before and after.", "Same result: the flag is exact for the active chain.", "<code>only_a_delivered_block_on_the_active_chain_triggers</code>", ["redissemination.rs &#x2014; FR13"]),
    ("A scan-pending entry is removed on <i>any</i> Already-confirmed", "neutral",
     "FR15 removes a scan-pending entry when <code>judge_on_chain</code> returns AlreadyConfirmed. For a scan-pending entry the scan runs first, so that verdict is the scan&#x2019;s &#x2014; except a registration, whose scan is the RAM key check, the same fact the dry-run&#x2019;s DuplicatePublicKey would report; and a registration&#x2019;s scan cannot fault, so it is never scan-pending.",
     "Nobody (the code comment states the argument).", "A separate field in <code>Judgment</code> for the scan&#x2019;s verdict.", "Equivalent as argued; mutant M21 pins the removal.", "<code>a_scan_fault_admission_is_rescanned</code>", ["mempool_drive.rs &#x2014; the FR15 pass"]),
    ("Entries that do not fit the copy buffer or do not parse are skipped", "neutral (unreachable)",
     "At the dev-story an oversized entry ended the pass (<code>copy.get_mut(..bytes.len())?</code>); since the code review (P1) it is skipped (<code>map_or(0, ..)</code>, then the empty view fails to parse and <code>continue</code>s). Both unreachable: every admitted transaction is &#x2264; the block room and parsed at admission.",
     "Nobody.", "Panic, or keep going after an oversized entry.", "Unreachable.", "&#x2014;", ["mempool_drive.rs &#x2014; the FR15 pass"]),
    ("<code>settle_deferred</code> ORs the bit and always clears the scan mark", "neutral",
     "The verified bit is only ever joined (a Remains-Deferred verdict cannot unset a bit an earlier pass set); the scan mark clears on every settle, so FR15 never settles an entry whose scan faulted again (it <code>continue</code>s before).", "Nobody; AC1 asked for exactly this, the caller&#x2019;s ordering is the implementation&#x2019;s.",
     "Overwrite the bit with the latest report.", "A bit names a verification on the current ancestry; any undo clears it first (DEC-364), so OR is sound.", "<code>deferred_cursor_and_settlement</code>", ["mempool lib.rs &#x2014; the crate surfaces"]),
    ("A repeated scan fault leaves the verified bit unset", "cost only",
     "The pass <code>continue</code>s before <code>settle_deferred</code>, so a dry-run that did verify every signature is not recorded; the next pass verifies again.", "Nobody.", "Settle the bit but keep the scan mark (a second setter).", "Only after a persistent node-local read fault; at most one verification per entry per pass.", "<code>a_scan_fault_admission_is_rescanned</code>", ["mempool_drive.rs &#x2014; the FR15 pass"]),
    ("The admission flags travel as a private <code>Flags</code> struct", "neutral",
     "<code>try_add(tx, fee, is_deferred, is_verified, is_scan_pending)</code> bundles them for <code>insert_tx</code> and the two FR33 eviction paths.", "Nobody.", "Pass three bools everywhere (clippy&#x2019;s argument limit).", "Neutral.", "<code>the_scan_flag_survives_eviction</code>", ["mempool lib.rs &#x2014; the crate surfaces"]),
    ("The node-seed preimage is not zeroised", "neutral; keep",
     "The runtime&#x2019;s <code>node_seed</code> (the blockchain&#x2019;s at the dev-story) builds domain &#x2016; key &#x2016; entropy in a stack buffer and leaves it; the firmware&#x2019;s <code>load_identity</code> frame already holds the key.", "Nobody (deferred-work: a future key-hygiene item).", "Volatile zeroing of both frames.", "FR68&#x2019;s &#x201C;not kept&#x201D; holds at the field level, as before 7.5.", "&#x2014;", ["prng.rs &#x2014; the seed derivation"]),
    ("A restore runs FR15, so re-added transactions are verified once more", "cost only",
     "D1 ratified that the restore triggers FR15 (step (3) runs there). The consequence: the failed branch&#x2019;s re-added transactions are judged on the kept chain, each verified once; <code>a_restore_verifies_no_registration_again</code> now expects <code>2 * d_txs</code> verifications.", "Decided (DEC-371); the count change is the implementation&#x2019;s consequence.",
     "Skip FR15 after a restore (rejected at D1 (c)).", "Verdicts unchanged; one verification per re-added transaction.", "<code>a_restore_verifies_no_registration_again</code>", ["mempool_drive.rs &#x2014; the FR15 pass"]),
    ("Seven 7.4-era test expectations changed", "neutral",
     "The ratified behaviour moved them: FR13 addenda where a switching block now leaves a better transaction (<code>a_switch_re_adds_&#x2026;</code>, <code>surviving_and_re_added_&#x2026;</code>, <code>the_drive_is_deterministic</code>); FR15 at the restore (<code>a_restore_runs_&#x2026;</code>, <code>a_restore_verifies_no_registration_again</code>); DEC-374&#x2019;s verified Deferred entries (<code>only_verified_exact_bytes_skip_verification</code>); the new seed derivation&#x2019;s eviction draws (<code>an_arrival_the_eviction_draw_picks_is_rejected</code>: 40 &#x2192; 120 submissions).",
     "The ACs that each test pinned were amended by DEC-371 / DEC-374 / DEC-377.", "&#x2014;", "Each change follows a ratified rule; the eviction test only widened its search.", "the seven tests", []),
    ("A switch re-verifies a spent variant that stays Deferred", "cost only",
     "After a switch, FR15 judges a re-added transaction whose input the new branch spent: DEC-353&#x2019;s signature-first order verifies it before <code>UtxoUnavailable</code>, and DEC-374 records the bit, so it Remains-Deferred <i>verified</i> (three verifications in <code>surviving_and_re_added_&#x2026;</code> at the switch).", "Follows from DEC-353 + DEC-374.",
     "&#x2014;", "One verification per such entry per switch.", "<code>a_switch_re_adds_the_undone_block_and_clears_every_verified_bit</code>", ["step.rs &#x2014; the signature report and the guard"]),
]

# The code review's touch on each item above, in order ("" = untouched).
REVIEW = [
    "Not a review finding; <b>settled after the review</b> by the Project Lead (option B, the tooling commit <code>44d31d2</code>).",
    "Kept. Dismissed twice in the review: FR15 after a same-call re-entry that reached Ready again (step (3) ran again, AC3) and a later switch leaving the block behind (the end-of-call flag; M9).",
    "P13 renamed the runtime&#x2019;s <code>run</code> parameter to <code>seed</code>; the runtime-side test was dismissed at the review. <b>Settled after the review</b> by the Project Lead: the function moved to the runtime (110abcb, 2c85967).",
    "Kept. Dismissed: a later switch in the same call leaving the block behind (M9 killed by the side-block case).",
    "",
    "Changed by P1: the oversized entry is skipped, not the pass.",
    "Unchanged; P3 added <code>choose_eligible</code>&#x2019;s purity contract beside it.",
    "Unchanged; P8 now asserts the persistent-fault pass&#x2019;s read depth (exactly 4 reads, none below the faulty slot).",
    "",
    "Dismissed (already deferred at the dev-story).",
    "P6: the test&#x2019;s doc now says that <code>d</code> holds transfers only, so the registration is still not verified again.",
    "P6: the docs of <code>only_verified_exact_bytes_skip_verification</code> and <code>a_switch_re_adds_&#x2026;</code> now say what the tests assert.",
    "P6: <code>a_switch_re_adds_&#x2026;</code>&#x2019;s doc names the verified, still Deferred spend.",
]
assert len(REVIEW) == len(UNDECIDED)
UNDECIDED = [u + (n,) for u, n in zip(UNDECIDED, REVIEW)] + [
    ("The chosen FR13 candidate&#x2019;s dry-run dropped its signature report", "decided (PL), fixed",
     "From the review head to <code>2c85967</code> only the dry-run&#x2019;s outcome was read and <code>signatures_verified</code> was dropped. Since <code>9409359</code> a dry-run that verified every signature sets the entry&#x2019;s verified bit, accepted or refused, through the crate&#x2019;s new <code>mark_verified_where</code> (<code>0449e73</code>).",
     "The Project Lead after a cost analysis: an ordinary entry whose bit a switch cleared (DEC-367) was verified again at every later FR13 choice and once more in the block that includes it, against DEC-374&#x2019;s &#x201C;once per ancestry&#x201D;. Extends DEC-374&#x2019;s setter (KB <code>cc2ac61</code>).",
     "Leave it (one extra verification per choice after a switch).", "Verdicts unchanged; the chosen entry is verified once by the dry-run and 0 times in its including block.",
     "<code>the_chosen_candidates_verification_is_kept</code>, <code>a_switch_re_adds_the_undone_block_and_clears_every_verified_bit</code>; M36", ["redissemination.rs &#x2014; FR13"],
     "Introduced by RD1&#x2019;s fix (DEC-379); <b>fixed after the review</b> (9409359, 0449e73)."),
    ("A refused candidate&#x2019;s draw stays spent; a refusal once silenced the call", "decided (DEC-382)",
     "At the review head a refused pick ended FR13 for the call (no second <code>choose_eligible</code>), and the stream value drawn for it stayed consumed. Since <code>e0107de</code> the refused entry is marked Deferred and the choice is drawn again among the rest, until a valid one or none; the spent draws remain.",
     "Decided after the review: DEC-382 (amends DEC-379, whose (c) had been rejected). The Project Lead&#x2019;s analysis: the lost draw harms nothing (replay unchanged; no bias &#x2014; drawing again without replacement until valid is uniform over the valid candidates), but the single draw let invalidated entries silence FR13 for as many blocks as there were of them (a funded node can send many high-fee registrations for one slot, never paying their fees), and own-first let the node&#x2019;s own invalid entries shadow valid others.",
     "Peek without consuming; one retry only.", "Retries amortised: each refused entry is dry-run once and leaves the candidates.", "<code>refused_candidates_give_way_in_the_same_call</code>; M35", ["redissemination.rs &#x2014; FR13"],
     "Introduced by RD1&#x2019;s fix (DEC-379); <b>settled by DEC-382</b> (e0107de)."),
    ("A refused candidate becomes Deferred after this call&#x2019;s FR15 pass", "neutral",
     "FR13 runs after FR15 at the root, so the <code>defer_where</code> mark lands after the pass; nothing sets <code>reevaluation_due</code>, so the entry is judged again only at the next chain change&#x2019;s pass.",
     "Nobody (follows from DEC-371&#x2019;s order FR15 &#x2192; support &#x2192; FR13).", "Set the flag, or settle it at once.", "The next pass is the first state in which it can be valid again (its context changes only with the chain).", "<code>a_candidate_the_block_invalidated_is_not_sent</code>",
     ["redissemination.rs &#x2014; FR13"], "Introduced by RD1&#x2019;s fix (DEC-379)."),
    ("Only <code>receive_block</code> and <code>initialize_from_storage</code> consume the FR15 flag", "neutral (no caller)",
     "P2 wired <code>reevaluate_if_due()</code> at the end of <code>initialize_from_storage</code>. The finding also named the evidence builder&#x2019;s re-entry path (<code>build_evidence_block</code> &#x2192; <code>reenter_after_failed_restore</code> &#x2192; <code>compare_and_switch</code>), which no root calls yet; the doc assigns it, with local creation and the grace path, to Epic 8.",
     "Nobody (the fix&#x2019;s scope).", "Consume the flag inside <code>reenter_after_failed_restore</code> as well.", "Unreachable today; Epic 8 wires the roots (deferred-work, 8.3 / 8.5).", "<code>the_restart_root_consumes_a_due_pass</code>",
     ["mempool_drive.rs &#x2014; the FR15 pass"], "Introduced by P2&#x2019;s fix."),
    ("DEC-381&#x2019;s check: its place, its guard, no carry-forward exception", "neutral",
     "<code>check_vote_target</code> runs after pass 1 <i>and</i> after the deferred UTXO report, so a transaction with an unavailable UTXO and an unknown target reports the UTXO reason; it is guarded like the registration watermark (<code>complete || saw_balance_block</code>), and a zero-input carry-forward (no balance input either) is checked too. A first carry-forward exemption&#x2019;s mutant (M34) survived, and the exemption was removed: node ids are never retired, so a carry-forward&#x2019;s target always exists.",
     "DEC-381 fixes &#x201C;after every signature and before any effect&#x201D;; the order against the UTXO report and the carry-forward case were the implementation&#x2019;s.", "Check before the UTXO report; exempt carry-forwards (the removed variant).",
     "Both reasons are Deferred at intake and invalid in a block; the carry-forward case cannot fail.", "<code>a_utxo_only_transaction_needs_an_existing_vote_target</code>, <code>the_utxo_only_vote_check_waits_for_an_authoritative_watermark</code>",
     ["step.rs &#x2014; DEC-381 (post-review)"], "Introduced by the post-review fix (e8fa444)."),
]


def nd_html():
    vcls = {"decided (PL), fixed": "as", "decided (DEC-382)": "as", "decided (PL, B)": "as", "decided (PL)": "as", "neutral": "as", "neutral; keep": "as", "neutral (rare)": "as", "neutral (unreachable)": "as", "neutral (no caller)": "as", "cost only": "st", "gate change": "st"}
    items = "".join(
        '<article class="und%s"><h4><span class="vp dev">nobody decided</span> %s <span class="vp %s">verdict: %s</span></h4><dl>'
        '<dt>What was chosen</dt><dd>%s</dd><dt>Who decided</dt><dd>%s</dd><dt>Alternatives</dt><dd>%s</dd>'
        '<dt>Behaviour-neutral?</dt><dd>%s</dd><dt>Test</dt><dd>%s</dd><dt>Code</dt><dd>%s</dd><dt>Code review</dt><dd>%s</dd></dl></article>'
        % (" st" if vcls[v] == "st" else "", t + (' <span class="tag rev">review</span>' if rv else ""), vcls[v], v, ch, who, alt, cons, test,
           " &#xB7; ".join(cards) or "&#x2014;", rv or "untouched")
        for t, v, ch, who, alt, cons, test, cards, rv in UNDECIDED)
    return '<h3 class="ndh">Undecided &#x2014; %d choices the implementation made on its own</h3><div class="unds">%s</div>' % (len(UNDECIDED), items)


# --------------------------------------------------------------------------- worked examples
def tbody(rows):
    return "".join("<tr>%s</tr>" % "".join(c if c.startswith("<td") else "<td>%s</td>" % c for c in r) for r in rows)


def need(text, *frags):
    for f in frags:
        assert f in text, f


F = 101             # TEST_TRANSFER_FEE = NODE_TRANSFER_SIZE (schnorr)
HDR = 122           # HEADER_SIZE (schnorr: 58 + 64)
need(_T, "let short = one_transfer(NODE_ONE_FUNDS, 3, TEST_TRANSFER_FEE, 0, 1);", "let credit = transfer_by(0, 1, 1, 1_000, 4, TEST_TRANSFER_FEE, 1, 0);",
     "assert!(is_deferred(&bc, short.as_bytes()), \"Remains-Deferred, kept\");")
EXA = [
    ("submit <code>short</code>", "node #1 &#x2192; #0, 1&#xA0;000&#xA0;000 + fee 101, anchor 3", "head #3 (the mint funded node #1 with 1&#xA0;000&#xA0;000)", "dry-run: signature verified, then InsufficientBalance &#x2192; <b>Deferred</b>; <code>is_verified</code> set (DEC-374)"),
    ("#4 (an unrelated transfer)", "step (3) flags; FR15 at the root", "balance unchanged", "dry-run again (signature skipped by its own bit) &#x2192; still short &#x2192; <b>Remains-Deferred</b>, kept"),
    ("#5 (node #0 credits node #1 with 1&#xA0;000)", "step (3) flags; FR15 at the root", "balance + 1&#xA0;000", "dry-run passes &#x2192; <b>Promoted</b>: ordinary, visible to FR45 / FR43 / FR13"),
]
need(_T, "let variant = spend_of_mint(&[Ok(59)]);", "assert!(is_deferred(&bc, variant.as_bytes()), \"its input is spent\");", "vote_snapshot(1000),")
need(_T, "assert_eq!(at_switch, 3);", "assert!(is_deferred(&bc, spend.as_bytes()) && is_verified(&bc, spend.as_bytes()));")
EXB = [
    ("<code>variant</code> (spends (3, 0) &#x2192; 59)", "AcceptedToMempool, ordinary", "o4 commits (spends (3, 0) &#x2192; 60): step (2) marks it <b>Deferred</b> (DEC-366)", "n4 (node #1, a transfer only) wins: o4 undone, (3, 0) available again", "FR15: <b>Promoted</b>"),
    ("o4&#x2019;s spend", "&#x2014; (in o4)", "&#x2014;", "re-added Deferred, unverified (step (1))", "FR15: verified, <b>Promoted</b>"),
    ("<i>other switch:</i> o4&#x2019;s spend, n4 spends (3, 0) too", "&#x2014;", "&#x2014;", "re-added Deferred", "FR15: signature verified first (DEC-353), then UtxoUnavailable &#x2192; <b>Remains-Deferred, verified</b>"),
]


def qualifies(block, cand_fee, cand_len, limit, fixed):
    """Port of Bound::qualifies for transfers only (no class / reference conditions): block = [(fee, len)]."""
    lo_f, lo_l = min(block, key=lambda t: t[0] / t[1])
    if lo_f * cand_len >= cand_fee * lo_l:
        return False
    ahead = sum(l for f, l in block if f * cand_len >= cand_fee * l)
    return fixed + ahead + cand_len <= limit


# The test's boundary, recomputed: hi = 3F, lo = F; mid = 2F qualifies at fixed + 2L, not one byte less.
_fx = HDR + 2
assert qualifies([(3 * F, F), (F, F)], 2 * F, F, _fx + 2 * F, _fx) and not qualifies([(3 * F, F), (F, F)], 2 * F, F, _fx + 2 * F - 1, _fx)
need(_TR, "let at = fixed + len + len;", "assert_eq!(fixed, HEADER_SIZE + 2);")
# A full reference block: 18 transfers (6 at 3 / byte, 6 at 2, 6 at 1), limit 2 016.
FULL = [(3 * F, F)] * 6 + [(2 * F, F)] * 6 + [(F, F)] * 6
FULL_LEN = _fx + 18 * F
assert FULL_LEN == 1942
EXC = []
for name, fee, ln in [("transfer at 1 / byte (fee 101)", F, F), ("transfer at 1.5 / byte (fee 152)", 152, F), ("transfer at 2 / byte (fee 202, equal ratio)", 2 * F, F),
                      ("complex 600&#xA0;B at 2.5 / byte (fee 1&#xA0;500)", 1500, 600), ("complex 800&#xA0;B at 1.5 / byte (fee 1&#xA0;200)", 1200, 800)]:
    ahead = sum(l for f, l in FULL if f * ln >= fee * l)
    g = qualifies(FULL, fee, ln, 2016, _fx)
    add = FULL_LEN + ln <= 2016 and fee * F > F * ln
    swap = FULL_LEN - F + ln <= 2016 and fee * F > F * ln
    EXC.append((name, nb(ahead), "%s + %s + %s = %s" % (nb(_fx), nb(ahead), nb(ln), nb(_fx + ahead + ln)),
                '<td class="%s">%s</td>' % ("ok" if g else "no", "yes" if g else "no"), '<td class="%s">%s</td>' % ("ok" if add else "no", "yes" if add else "no"),
                '<td class="%s">%s</td>' % ("ok" if swap else "no", "yes" if swap else "no")))
# DEC-380 (code review): the output cap's turn, the test's own literals.
need(_TR, "fn the_output_cap_is_the_greedy_turn()", 'assert!(bound.qualifies(&cv, fee, usize::MAX, 3), "1 + 2 == cap");', 'assert!(!bound.qualifies(&cv, fee, usize::MAX, 2), "one over");',
     "assert!(bound.qualifies(&cv, top, usize::MAX, 2));", "let carry = utxo_tx(4, &[], None, &[Ok(10), Ok(10)]);", 'bound.qualifies(&cv, top, usize::MAX, 4),', "assert!(!bound.qualifies(&cv, top, usize::MAX, 3));")
_ok = lambda b: '<td class="%s">%s</td>' % ("ok" if b else "no", "yes" if b else "no")
EXC2 = [
    ("a transfer (ratio 1) + <code>spend</code> (1 UTXO output, ratio &#x2248; 6)", "2 outputs at ratio 2", "0", "1 (<code>spend</code>)", "0 + 1 + 2 = 3", "3", _ok(True)),
    ("the same", "2 outputs at ratio 2", "0", "1", "0 + 1 + 2 = 3", "2", _ok(False)),
    ("the same", "2 outputs at ratio 100 (above <code>spend</code>)", "0", "0", "0 + 0 + 2 = 2", "2", _ok(True)),
    ("a carry-forward (2 UTXO outputs) + a transfer", "2 outputs at ratio 100", "2", "0", "2 + 0 + 2 = 4", "4", _ok(True)),
    ("the same", "2 outputs at ratio 100", "2", "0", "2 + 0 + 2 = 4", "3", _ok(False)),
]
need(_TR, "let mine = own(F + 1, 3, 1);", "let theirs = one(F + 50, 3, 2);", "Some(hash_of(mine.as_bytes()))")
need(_T, "bc.storage.failing_read_slot = b4_slot;", "assert!(!in_pool(&bc, included.as_bytes()), \"on the chain: removed\");")
EXD = [
    ("#4 includes <code>included</code>; the read of #4 is made to fail", "&#x2014;", "&#x2014;"),
    ("submit <code>included</code> again, and a <code>fresh</code> transfer", "scan reads #4 &#x2192; fault; dry-run OK &#x2192; capped", "both <b>Deferred</b>, scan-pending (DEC-373)"),
    ("#5 arrives (its references lie above #4: its own duplicate check reads nothing below)", "FR15 rescans both &#x2192; fault again", "untouched: Deferred, pending"),
    ("the fault is cleared; #6 arrives", "FR15 rescans: <code>included</code> found on the chain; <code>fresh</code> not", "<code>included</code> <b>removed</b> (step (2), late); <code>fresh</code> <b>Promoted</b>, mark cleared"),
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
for _r, _p in ((BC, "src/api/tests/mempool_drive.rs"), (BC, "src/api/tests/redissemination.rs"), (BC, "src/prng.rs"), (MP, "src/lib.rs")):
    _old = set(tests_of(show(_r, BASE[_r], _p)))
    _lines = show(_r, HEAD[_r], _p)
    for _n in tests_of(_lines):
        if _n not in _old:
            NEW_TESTS.append((_n, SHORTN[_r] + " " + _p.replace("src/", ""), _md(doc_of(_lines, _n)) or "&#x2014;"))
assert len(NEW_TESTS) == 7 + 8 + 4 + 4, [t[0] for t in NEW_TESTS]
GONE = sorted(set(tests_of(show(MP, BASE[MP], "src/lib.rs"))) - set(tests_of(show(MP, HEAD[MP], "src/lib.rs"))))
assert GONE == ["recheck_eligibility_flips_deferred_flag", "registration_eligibility_check"], GONE
GONE_P = sorted(set(tests_of(show(BC, BASE[BC], "src/prng.rs"))) - set(tests_of(show(BC, HEAD[BC], "src/prng.rs"))))


def test_rows():
    return "".join('<tr><td class="mono">%s</td><td class="mono">%s</td><td>%s</td></tr>' % t for t in NEW_TESTS)


_MUT = ast.parse(open(MUT, encoding="utf-8").read())
MUTS = next(eval(compile(ast.Expression(n.value), MUT, "eval"), {"__builtins__": {}, "BC": "moonblokz-blockchain", "MP": "moonblokz-mempool"})
            for n in _MUT.body if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name) and n.targets[0].id == "M")
assert len(MUTS) == 36, len(MUTS)
MUT_KILLERS = {
    "M1": "evidence / intake tests (an equal ratio would qualify)", "M2": "the_size_test_is_the_greedy_turn, content_class_and_replay", "M3": "the_size_test_is_the_greedy_turn",
    "M4": "content_class_and_replay", "M5": "content_class_and_replay", "M6": "the_fee_and_reference_tests", "M7": "content_class_and_replay",
    "M8": "content_class_and_replay (+2 mempool_drive tests)", "M9": "only_a_delivered_block_on_the_active_chain_triggers", "M10": "choose_eligible_is_own_first_and_draws_only_with_a_candidate (crate)",
    "M11": "a_credit_promotes_a_balance_short_transfer, a_future_anchor_&#x2026;, a_restore_verifies_&#x2026;", "M12": "one_pass_per_call", "M13": "one_pass_per_call",
    "M14": "deferred_cursor_and_settlement (crate)", "M15": "a_vote_target_registration_&#x2026;, a_future_anchor_&#x2026;", "M16": "a_vote_target_registration_&#x2026;",
    "M17": "a_switch_re_adds_&#x2026;, step_two_marks_&#x2026;", "M18": "an_unseeded_initializer_&#x2026;, a_vote_target_registration_&#x2026;", "M19": "support_wins_and_the_stream_is_not_drawn",
    "M20": "a_vote_target_registration_&#x2026; (no window scan)", "M21": "a_scan_fault_admission_is_rescanned", "M22": "a_scan_fault_admission_is_rescanned",
    "M23": "a_credit_promotes_&#x2026;, a_future_anchor_&#x2026;", "M24": "the_node_seed_is_pinned, the_key_and_the_entropy_both_count (blockchain, dev-story); since 110abcb the function and this mutant live in the runtime: the_node_seed_is_pinned_and_takes_both_inputs",
    # The review's mutants: the run records the result; the column names the review test written for the target.
    "M25": "a_candidate_the_block_invalidated_is_not_sent (target test)", "M26": "a_candidate_the_block_invalidated_is_not_sent (target test)",
    "M27": "the_output_cap_is_the_greedy_turn (target test)", "M28": "the_output_cap_is_the_greedy_turn (target test)", "M29": "the_output_cap_is_the_greedy_turn (target test)",
    "M30": "the_restart_root_consumes_a_due_pass (target test)", "M31": "the_restart_root_consumes_a_due_pass (target test)",
    "M32": "a_utxo_only_transaction_needs_an_existing_vote_target (target test)", "M33": "the_utxo_only_vote_check_waits_for_an_authoritative_watermark (target test)",
    "M34": "survived: the carry-forward exemption it removed was needless (node ids are never retired), so the exemption was deleted from the code",
    "M35": "refused_candidates_give_way_in_the_same_call (target test)",
    "M36": "the_chosen_candidates_verification_is_kept, a_switch_re_adds_the_undone_block_and_clears_every_verified_bit"}
def _mrow(m):
    return ('<tr><td><b>%s</b></td><td>%s</td><td class="mono">%s</td><td class="ok">killed</td><td>%s</td></tr>'
            % (m[0].split(" ", 1)[0], esc(m[0].split(" ", 1)[1]), esc(m[1].replace(WS + "/", "")), MUT_KILLERS[m[0].split(" ", 1)[0]]))


CR_MUTANT_ROWS = "".join(_mrow(m) for m in MUTS[24:31])
FIX_MUTANT_ROWS = "".join(_mrow(m) for m in MUTS[31:33]) + "".join(
    '<tr><td><b>%s</b></td><td>%s</td><td class="mono">%s</td><td class="no">survived</td><td>%s</td></tr>'
    % (m[0].split(" ", 1)[0], esc(m[0].split(" ", 1)[1]), esc(m[1].replace(WS + "/", "")), MUT_KILLERS[m[0].split(" ", 1)[0]]) for m in MUTS[33:34])
FIX2_MUTANT_ROWS = "".join(_mrow(m) for m in [MUTS[24], MUTS[25], MUTS[34]])
KEEP_MUTANT_ROWS = _mrow(MUTS[35])
MUTANT_ROWS = "".join(_mrow(m) for m in MUTS[:24])
_UNUSED = "".join('<tr><td><b>%s</b></td><td>%s</td><td class="mono">%s</td><td class="ok">killed</td><td>%s</td></tr>'
                      % (m[0].split(" ", 1)[0], esc(m[0].split(" ", 1)[1]), esc(m[1].replace(WS + "/", "")), MUT_KILLERS[m[0].split(" ", 1)[0]]) for m in MUTS)

GATES = [
    ("moonblokz-mempool", "<code>cargo test</code> (42; 43 since <code>0449e73</code>) and <code>cargo clippy --all-targets -D warnings</code> per scheme; <code>cargo +nightly miri test init_</code> (2); <code>cargo fmt --check</code>"),
    ("moonblokz-blockchain", "<code>cargo test --lib --no-default-features --features S,block-size-2016</code> per scheme (703 at the dev-story, 711 after the review, 713 with DEC-381, 714 with DEC-382, 712 once <code>node_seed</code>&#x2019;s tests left with it, 713 with FR13&#x2019;s kept report); clippy <code>--all-targets -D warnings</code> per scheme; "
     "<code>cargo +nightly miri test init_</code> (6, 7.8&#xA0;s; <code>.cargo/config.toml</code> selects <code>sha2</code>&#x2019;s portable backend under Miri only, <code>44d31d2</code>); <code>cargo tree -e normal | grep -iE 'embassy|alloc'</code> empty; <code>cargo fmt --check</code>"),
    ("moonblokz-node-runtime", "tests (7; 8 since <code>110abcb</code>), clippy, thumbv6m release builds per scheme"),
    ("moonblokz-node-rp2040", "release build + clippy per scheme; <code>footprint.py --scheme S --json</code> exit 0 (the JSON above)"),
]
GATE_ROWS = "".join('<tr><td>%s</td><td>%s</td><td class="ok">reported green</td></tr>' % g for g in GATES)

OPEN = [
    ("FR43 responder signature", "PRD FR43 annotates the query <code>&amp;self</code>; a seeded <code>exchange</code> stream advances state.", "10.4"),
    ("Radio seed", "The radio-lib&#x2019;s three WyRand streams from one <code>u64</code>; recommended: the <code>radio</code> label of the node seed.", "Epic 12 radio story"),
    ("Hardware timing", "FR15 pass, FR13 selection, the boot-time seed derivation on the RP2040.", "Epic 12 radio story"),
    ("FR15 at Epic 8&#x2019;s roots", "8.3 / 8.5 must call <code>reevaluate_if_due()</code>.", "8.3 / 8.5"),
    ("Concept doc&#x2019;s subgroup seed", "&#x201C;private PRNG state (initialized from the node&#x2019;s private key)&#x201D; matches neither ADR-015 nor DEC-377.", "Project Lead"),
]
RESOLVED = [("UTXO-only complex vote target (code review, pre-existing)", "Resolved by the post-review fix e8fa444 (DEC-381, KB b41f955): see Post-review changes."),
            ("Where <code>node_seed</code> lives (DEC-377 named the runtime)", "Resolved by the move to the runtime (110abcb) and its removal from the blockchain (2c85967), KB 34bd5ed: see Post-review changes.")]
RESOLVED_ROWS = "".join('<tr><td><b>%s</b></td><td>%s</td><td class="ok">resolved</td></tr>' % r for r in RESOLVED)
OPEN_ROWS = "".join('<tr><td><b>%s</b></td><td>%s</td><td>%s</td></tr>' % o for o in OPEN)


# --------------------------------------------------------------------------- the code review (story "Review Findings"; fix commits 25dbf5c / 723bf98 / 112b88d)
_RF = _STY[_STY.index("### Review Findings"):_STY.index("## Dev Notes")]
has(_RF, "three layers (Blind Hunter, diff only; Edge Case Hunter, diff + read access; Acceptance Auditor, diff + story + KB)",
    "2 decision-needed, 13 patch, 0 new defer, 21 dismissed", "RD1 — RESOLVED (a′) → DEC-379", "RD2 — RESOLVED (a) → DEC-380")
T_CR = ("rev", "code review", "Added or changed by the code-review fix commits 25dbf5c / 723bf98 / 112b88d (RD1 -> DEC-379, RD2 -> DEC-380, P1-P13).")
CR_ROWS = [
    ("RD1", "decision", "dec", "An FR13 candidate may be invalid on the post-state (another registration took its slot, the block drained its balance, a vote target the block did not register): FR13 would send what every receiver refuses.",
     "(a&#x2032;) &#x2192; DEC-379: dry-run only the chosen candidate (<code>judge_on_chain</code>, no scan); not Accepted &#x2192; no addendum, the entry marked Deferred by its exact bytes; <code>#[inline(never)]</code>. Test <code>a_candidate_the_block_invalidated_is_not_sent</code>."),
    ("RD2", "decision", "dec", "The FR45 per-block UTXO-output cap was not part of the qualification: a complex candidate over the cap qualified.",
     "(a) &#x2192; DEC-380: a fifth condition on the greedy turn &#x2014; carry-forward outputs (fixed) + outputs ahead + the candidate&#x2019;s &#x2264; <code>max_utxo_outputs</code>. Test <code>the_output_cap_is_the_greedy_turn</code>."),
]
_FIXL = next(l for l in _STY.split("\n") if l.strip().startswith("- P1 the FR15 pass"))
_FIX = {m.group(1): m.group(2).rstrip(";. ") for m in re.finditer(r"(P\d+) (.*?)(?=; P\d+ |$)", _FIXL.strip()[2:].rstrip("."))}
assert sorted(_FIX, key=lambda k: int(k[1:])) == ["P%d" % i for i in range(1, 14)], sorted(_FIX)
for _m in re.finditer(r"^- \[x\] \[Review\]\[Patch\] (P\d+) — (.*?) \[[^\]]*\]\s*$", _RF, re.M):
    CR_ROWS.append((_m.group(1), "patch", "as", _md(_m.group(2)), "fixed: " + _md(_FIX[_m.group(1)])))
assert [r[0] for r in CR_ROWS] == ["RD1", "RD2"] + ["P%d" % i for i in range(1, 14)], [r[0] for r in CR_ROWS]
CR_ROW_HTML = "".join('<tr><td><b>%s</b></td><td><span class="vp %s">%s</span></td><td>%s</td><td>%s</td></tr>' % (i, c, k, f, r) for i, k, c, f, r in CR_ROWS)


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


DISMISSED = _split_top(re.search(r"^Dismissed \(21\): (.*)$", _RF, re.M).group(1).rstrip("."))
assert len(DISMISSED) == 19, len(DISMISSED)          # 21 findings, in 19 semicolon-separated groups
DISMISSED_HTML = "<ol>%s</ol>" % "".join("<li>%s</li>" % _md(d) for d in DISMISSED)

CR_TESTS = []
for _p in sorted({p for _, _, p in numstat(BC, HEAD[BC], CR_HEAD[BC], "src")}):
    _old = set(tests_of(show(BC, HEAD[BC], _p)))
    _lines = show(BC, CR_HEAD[BC], _p)
    for _n in tests_of(_lines):
        if _n not in _old:
            CR_TESTS.append((_n, _p.replace("src/", ""), _md(doc_of(_lines, _n)) or "&#x2014;"))
assert sorted(t[0] for t in CR_TESTS) == sorted(["a_candidate_the_block_invalidated_is_not_sent", "the_output_cap_is_the_greedy_turn", "the_restart_root_consumes_a_due_pass",
    "the_seed_labels_are_pinned", "complex_deferred_entries_are_rejudged_without_verifying", "an_unresolved_utxo_is_verified_once_its_output_exists",
    "the_blocks_own_and_replay_blocks", "a_deferred_pool_changes_no_derivation"]), [t[0] for t in CR_TESTS]
CR_TEST_ROWS = "".join('<tr><td class="mono">%s</td><td class="mono">%s</td><td>%s</td></tr>' % t for t in CR_TESTS)

CR_NS = {r: numstat(r, HEAD[r], CR_HEAD[r], *SCOPE[r]) for r in REPOS}
CR_ADD = sum(a for r in REPOS for a, _, _ in CR_NS[r])
CR_DEL = sum(d for r in REPOS for _, d, _ in CR_NS[r])
CR_FILES = [
    (BC, "src/api/redissemination.rs", "RD1, RD2 &#xB7; FR13", "The chosen candidate dry-run (DEC-379); the UTXO-output turn (<code>utxo_outputs</code>, <code>fixed_outputs</code>, <code>max_outputs</code>, DEC-380); doc wording (P6)."),
    (BC, "src/api/mempool_drive.rs", "P1, P2 &#xB7; FR15", "An oversized entry skipped, not the pass; the roots that consume the flag."),
    (BC, "src/api/restart.rs", "P2", "<code>initialize_from_storage</code> consumes a due pass at its end."),
    (BC, "src/prng.rs", "P4, P6", "<code>MAX_LABEL</code> crate-visible for the compile-time label asserts; the FR63 fingerprint is &#x201C;must carry&#x201D;."),
    (BC, "src/api/genesis.rs", "P4, P5", "The label constants crate-visible (the golden-vector test) and checked at compile time."),
    (BC, "src/approval.rs", "P4, P6", "The dedupe label checked at compile time; the salt&#x2019;s doc now states the DEC-377 derivation."),
    (BC, "src/api/outcomes.rs", "P6", "The outcome&#x2019;s doc: &#x201C;could have selected over its cheapest one &#x2026; and still valid now&#x201D;."),
    (MP, "src/lib.rs", "P3", "<code>choose_eligible</code> requires a pure predicate."),
    (RT, "src/lib.rs", "P13", "<code>run</code>&#x2019;s parameter is <code>seed</code>."),
]
for r in (BC, MP, RT):
    _prodp = {p for _, _, p in CR_NS[r] if "/tests/" not in p}
    assert _prodp == {p for rr, p, *_ in CR_FILES if rr == r}, (SHORTN[r], _prodp)


def cr_cards():
    return "".join(hunk_card(r, p, "code review", (p.split("/")[-1] if r == BC else "%s/%s" % (SHORTN[r], p)) + " (review)", [("mod", "modified", None), T_CR],
                             what, "Findings " + fs + ".", prod(r, p, ref=CR_HEAD[r]), base=HEAD[r], head=CR_HEAD[r]) for r, p, fs, what in CR_FILES)


# --------------------------------------------------------------------------- the post-review changes (DEC-381 e8fa444, DEC-382 e0107de)
has(_STY, "**Post-review fix (2026-11-29, Project Lead: implement the deferred UTXO-only vote check) → DEC-381:**",
    "**Post-review change (2026-11-29, Project Lead, after an analysis of the refused FR13 draw) → DEC-382, amends DEC-379:**")
T_FIX = ("rev", "post-review", "A post-review commit at the Project Lead's request (e8fa444 DEC-381, e0107de DEC-382).")
_PARENT = {POST[0]: CR_HEAD[BC], POST[1]: POST[0]}
POST_FILES = {POST[0]: (["src/api/step.rs", "src/api/tests/mempool_drive.rs"], "src/api/step.rs", "step.rs \u2014 DEC-381 (post-review)",
                        "In <code>apply_complex</code>, after pass 1 and the deferred UTXO report: a transaction without a balance input has its vote target checked once, when the watermark is authoritative.",
                        "Every dry-run and derivation of a complex transaction (FR37, DEC-381).",
                        ["a_utxo_only_transaction_needs_an_existing_vote_target", "the_utxo_only_vote_check_waits_for_an_authoritative_watermark"]),
              POST[1]: (["src/api/redissemination.rs", "src/api/tests/redissemination.rs"], "src/api/redissemination.rs", "redissemination.rs \u2014 DEC-382 (post-review)",
                        "<code>choose_redissemination</code> loops: a refused candidate is marked Deferred and the choice is drawn again among the rest; a mark count of 0 returns.",
                        "FR13 at <code>receive_block</code>&#x2019;s root (DEC-382, amends DEC-379).", ["refused_candidates_give_way_in_the_same_call"])}
POST_TESTS = {}
for c in POST:
    paths, prodp, title, what, why, names = POST_FILES[c]
    assert [p for _, _, p in numstat(BC, _PARENT[c], c, "src")] == paths, (c, numstat(BC, _PARENT[c], c, "src"))
    tp = [p for p in paths if "/tests/" in p][0]
    _old = set(tests_of(show(BC, _PARENT[c], tp)))
    _lines = show(BC, c, tp)
    POST_TESTS[c] = [(n, tp.replace("src/", ""), _md(doc_of(_lines, n)) or "&#x2014;") for n in tests_of(_lines) if n not in _old]
    assert [t[0] for t in POST_TESTS[c]] == names, (c, POST_TESTS[c])
FIX_TESTS = POST_TESTS[POST[0]] + POST_TESTS[POST[1]]


def post_tests(c):
    return "".join('<tr><td class="mono">%s</td><td class="mono">%s</td><td>%s</td></tr>' % t for t in POST_TESTS[c])


def post_card(c):
    paths, prodp, title, what, why, _ = POST_FILES[c]
    return hunk_card(BC, prodp, "post-review", title, [("mod", "modified", None), T_FIX], what, why, prod(BC, prodp, ref=c), base=_PARENT[c], head=c)


# --------------------------------------------------------------------------- the node-seed ownership move (post-review: runtime 110abcb, blockchain 2c85967)
assert [p for _, _, p in numstat(RT, CR_HEAD[RT], OWN[RT])] == ["Cargo.toml", "src/lib.rs", "src/tests.rs"]
assert [p for _, _, p in numstat(BC, "44d31d2", OWN[BC])] == ["src/lib.rs", "src/prng.rs"]
_RTT = show(RT, OWN[RT], "src/tests.rs")
OWN_TESTS = [(n, "node-runtime tests.rs", _md(doc_of(_RTT, n)) or "&#x2014;") for n in tests_of(_RTT) if n not in set(tests_of(show(RT, CR_HEAD[RT], "src/tests.rs")))]
assert [t[0] for t in OWN_TESTS] == ["the_node_seed_is_pinned_and_takes_both_inputs"], OWN_TESTS
OWN_TEST_ROWS = "".join('<tr><td class="mono">%s</td><td class="mono">%s</td><td>%s</td></tr>' % t for t in OWN_TESTS)
has(_STY, "node_seed") 
T_OWN = ("rev", "post-review", "The node-seed ownership move at the Project Lead's request (110abcb, 2c85967).")


def own_cards():
    return (hunk_card(RT, "src/lib.rs", "post-review", "node-runtime/src/lib.rs \u2014 node_seed defined (post-review)", [("mod", "modified", None), T_OWN],
                      "<code>pub fn node_seed(private_key, entropy)</code>: SHA-256 over the domain, the key and the board&#x2019;s entropy; the doc makes the entropy the board&#x2019;s decision.", "The board&#x2019;s boot path (DEC-377).",
                      prod(RT, "src/lib.rs", ref=OWN[RT]), base=CR_HEAD[RT], head=OWN[RT])
            + hunk_card(RT, "Cargo.toml", "post-review", "node-runtime/Cargo.toml \u2014 chain-types a normal dependency", [("mod", "modified", None), T_OWN],
                        "<code>moonblokz-chain-types</code> moves from the dev-dependencies to the dependencies (<code>calculate_hash</code>); already in the build through the blockchain.", "&#x2014;",
                        lambda h: True, base=CR_HEAD[RT], head=OWN[RT])
            + hunk_card(BC, "src/prng.rs", "post-review", "prng.rs \u2014 node_seed removed (post-review)", [("mod", "modified", None), T_OWN],
                        "<code>node_seed</code> and its domain leave; <code>derive_subseed</code> and <code>sub_seeds_are_pinned</code> stay.", "The blockchain only takes the 32 bytes.",
                        prod(BC, "src/prng.rs", ref=OWN[BC]), base="44d31d2", head=OWN[BC])
            + hunk_card(BC, "src/lib.rs", "post-review", "lib.rs \u2014 the re-export removed (post-review)", [("mod", "modified", None), T_OWN],
                        "<code>pub use prng::node_seed;</code> goes; the docs point at the runtime.", "&#x2014;", prod(BC, "src/lib.rs", ref=OWN[BC]), base="44d31d2", head=OWN[BC]))


# --------------------------------------------------------------------------- FR13 keeps its dry-run's signature report (post-review: mempool 0449e73, blockchain 9409359)
assert [p for _, _, p in numstat(MP, CR_HEAD[MP], KEEP[MP])] == ["src/lib.rs"]
assert [p for _, _, p in numstat(BC, OWN[BC], KEEP[BC])] == ["src/api/redissemination.rs", "src/api/tests/mempool_drive.rs", "src/api/tests/redissemination.rs"]
KEEP_TESTS = []
for _r, _base, _p in ((MP, CR_HEAD[MP], "src/lib.rs"), (BC, OWN[BC], "src/api/tests/redissemination.rs")):
    _l = show(_r, KEEP[_r], _p)
    KEEP_TESTS += [(n, SHORTN[_r] + " " + _p.replace("src/", ""), _md(doc_of(_l, n)) or "&#x2014;") for n in tests_of(_l) if n not in set(tests_of(show(_r, _base, _p)))]
assert [t[0] for t in KEEP_TESTS] == ["mark_verified_where_sets_only_the_matching_bits", "the_chosen_candidates_verification_is_kept"], KEEP_TESTS
KEEP_TEST_ROWS = "".join('<tr><td class="mono">%s</td><td class="mono">%s</td><td>%s</td></tr>' % t for t in KEEP_TESTS)
T_KEEP = ("rev", "post-review", "FR13 keeps its dry-run's signature report (0449e73, 9409359; DEC-374's setter extended).")


def keep_cards():
    return (hunk_card(BC, "src/api/redissemination.rs", "post-review", "redissemination.rs \u2014 the report kept (post-review)", [("mod", "modified", None), T_KEEP],
                      "<code>choose_redissemination</code> keeps the dry-run&#x2019;s <code>Judgment</code> and, when every signature was verified, sets the entry&#x2019;s bit before deciding.",
                      "FR13 at <code>receive_block</code>&#x2019;s root (DEC-374).", prod(BC, "src/api/redissemination.rs", ref=KEEP[BC]), base=OWN[BC], head=KEEP[BC])
            + hunk_card(MP, "src/lib.rs", "post-review", "mempool lib.rs \u2014 mark_verified_where (post-review)", [("mod", "modified", None), T_KEEP],
                        "<code>mark_verified_where(pred) -&gt; u16</code>: sets the verified bit of the matching entries, Deferred or not; counts new bits; moves nothing.", "Called by FR13 (DEC-374).",
                        prod(MP, "src/lib.rs", ref=KEEP[MP]), base=CR_HEAD[MP], head=KEEP[MP]))

# --------------------------------------------------------------------------- the page
LOGIC = B["code"]
PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 7.5 review</title>
__CSS__
</head><body>
<div id="tip"></div>
<div class="layout">
<aside>
  <div class="side-h">Story 7.5</div>
  <ul>
    <li><a href="#top">Overview</a></li>
    <li><a href="#glance">At a glance</a></li>
    <li><a href="#undecided">Changes nobody decided</a></li>
    <li><a href="#algos">Implemented algorithms</a></li>
    <li><a href="#examples">Worked examples</a></li>
    <li><a href="#review">Code review</a></li>
    <li><a href="#postfix">Post-review changes</a></li>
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
    <p class="kicker">blockchain &#xB7; mempool &#xB7; node-runtime &#xB7; node-rp2040 &#xB7; FR15, FR13, FR10, FR14, FR32, FR37, FR63 &#xB7; DEC-371..382</p>
    <h1>Story 7.5 &#x2014; Deferred-transaction re-evaluation, the re-dissemination addendum and one node seed</h1>
    <p class="dim" style="margin-top:6px">Status: <b>review</b> &#x2014; dev-story on <code>__BR__</code> (mempool PR #8, blockchain PR #51, node-runtime PR #4, node-rp2040 PR #5, KB PR #100), then the code review:
      2 decisions (RD1 &#x2192; DEC-379, RD2 &#x2192; DEC-380), 13 patches, 21 dismissed, fixed in <code>__CRBC__</code> / <code>__CRMP__</code> / <code>__CRRT__</code> (node-rp2040 unchanged); then two post-review commits at the Project Lead&#x2019;s request: <code>e8fa444</code>
      (DEC-381: a complex transaction without a balance input needs an existing vote target) and <code>e0107de</code> (DEC-382, amends DEC-379: a refused FR13 candidate gives way in the same call); a Miri config commit (<code>44d31d2</code>);
      the node seed&#x2019;s move to the runtime (node-runtime <code>110abcb</code>, blockchain <code>2c85967</code>); and FR13 keeping its dry-run&#x2019;s signature report (mempool <code>0449e73</code>, blockchain <code>9409359</code>).
      After every chain change in a <code>receive_block</code> call, every Deferred mempool entry is judged once more, at the call&#x2019;s root, by intake&#x2019;s own chain half: Promoted when FR14 would now accept it,
      otherwise kept (FR15, DEC-371..375). An entry admitted through a scan read fault is rescanned and removed if it is already on the chain (DEC-373); a Deferred entry whose signatures all verified keeps the verified bit (DEC-374).
      An externally delivered block that joins the active chain returns one mempool transaction its creator could have selected at its turn in the FR45 fill &#x2014; by bytes and, since the review, by UTXO outputs (DEC-380) &#x2014; own transactions first, by a seeded draw,
      and only one a dry-run finds still valid, a refused one giving way to another draw (DEC-379 / DEC-382); support takes precedence (FR13, DEC-376 / DEC-378).
      The blockchain takes one 32-byte seed and derives every sub-seed by SHA-256; the runtime&#x2019;s <code>node_seed</code> hashes the private key with the board&#x2019;s entropy (the RP2040: 32 ring-oscillator bytes) (DEC-377).</p>
    <p class="dim mono" style="margin-top:4px">dev-story: __RANGES__ &#xB7; code review: blockchain __HEADBC__ &#x2192; __CRBC__, mempool __HEADMP__ &#x2192; __CRMP__, node-runtime __HEADRT__ &#x2192; __CRRT__ &#xB7; post-review: blockchain __CRBC__ &#x2192; e8fa444 &#x2192; __FIXBC__ &#x2192; 44d31d2 (tooling: Miri config) &#x2192; 2c85967 &#x2192; 9409359, node-runtime __CRRT__ &#x2192; 110abcb, mempool __CRMP__ &#x2192; 0449e73 &#xB7; KB <code>__BR__</code> (#100: __KBC__)</p>
    <div class="stats">
      <div class="stat"><span class="k">files in scope</span><span class="v">__NFILES__</span><span class="n">4 repositories (25 + 1 + 2 + 2); no manifest change</span></div>
      <div class="stat"><span class="k">lines (dev-story)</span><span class="v">+__ADD__ / &#x2212;__DEL__</span><span class="n">__LOGIC__ production logic; the code review +__CRADD__ / &#x2212;__CRDEL__ (mostly tests)</span></div>
      <div class="stat"><span class="k">tests</span><span class="v">+__NEWT__ +__NCRT__ +__NFIXT__</span><span class="n">new (dev-story + review + post-review; +1 runtime); runs per scheme: blockchain __BCR0__ &#x2192; __BCR1__ &#x2192; __BCR2__ &#x2192; __BCR3__ &#x2192; 712 &#x2192; 713, mempool __MPR0__ &#x2192; __MPR1__ &#x2192; 43, runtime 7 &#x2192; 8</span></div>
      <div class="stat"><span class="k">static RAM</span><span class="v">&#x2212;8 / 0 / 0</span><span class="n">B <code>Blockchain</code>; task pool +24 / +16 / +16&#xA0;B (the seed argument)</span></div>
      <div class="stat"><span class="k">margin</span><span class="v">__MD0__</span><span class="n">B schnorr (__MD1__ / __MD2__ BLS); node peak +56 / +104 / +80&#xA0;B</span></div>
      <div class="stat"><span class="k">new unsafe blocks</span><span class="v">__NUNSAFE__</span><span class="n">in production code</span></div>
      <div class="stat"><span class="k">nobody decided</span><span class="v">__NUND__</span><span class="n">choices the implementation made on its own (panel)</span></div>
      <div class="stat"><span class="k">mutants</span><span class="v">35 / 36</span><span class="n">killed (M1&#x2013;M24 dev-story, M25&#x2013;M31 review, M32&#x2013;M33 DEC-381, M35 DEC-382, M36 the kept report); M34 survived &#x2192; its code removed</span></div>
      <div class="stat"><span class="k">code review</span><span class="v">2 / 13 / 21</span><span class="n">decisions (DEC-379, DEC-380) / patches / dismissed; its pre-existing finding fixed after the review (DEC-381)</span></div>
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
      <p class="note">Added lines in the four repositories&#x2019; scope (a line inside a file&#x2019;s <code>mod tests</code> or a test file counts as test code). Only production hunks are rendered.</p>
    </div>
    <div class="callout"><b>Reading order that works.</b> <i>What does 7.5 do, and where?</i> Figure 1: one <code>receive_block</code> call, the FR15 pass, FR13, the node seed.
      <i>Was the task understood?</i> The __NUND__ choices nobody decided, each with a verdict. <i>Which algorithms run now?</i> Procedures A&#x2013;E. <i>How does it work on real values?</i>
      Examples A&#x2013;D on the tests&#x2019; fixtures, the FR13 size table recomputed with a port of <code>Bound::qualifies</code> and the review&#x2019;s output-cap turn. <i>What did the review change?</i> The Code review section.
      Then the dev-story&#x2019;s production hunks, the footprint, tests, mutants, gates and open items.</div>
  </section>

  <section class="b" id="glance">
    <h2>At a glance</h2>
    <div class="dia">
      <div class="dia-h">Figure 1 &#x2014; <code>receive_block</code>&#x2019;s tail (FR32 step (3) &#x2192; FR15 &#x2192; FR12 &#x2192; FR13) and the node seed</div>
      <div class="strip-legend"><span><i class="g-new"></i>new or changed in 7.5</span><span><i class="g-old"></i>existing</span>
        <span><i class="g-ok"></i>result</span><span><i class="g-ev"></i>never</span><span><i class="g-loc"></i>kept / waits / local</span></div>
      __GLANCE__
      <p class="dia-c"><b>One pass, at the root.</b> A call can promote a burst of stored children, switch, or restore; each completion only sets a flag, and the pass runs once on the state the call ends in
        (DEC-371). <b>One judgment.</b> The pass calls intake&#x2019;s own chain half, without the window scan &#x2014; FR32 step (2) keeps the pool free of confirmed transactions &#x2014; except for an entry whose
        admission scan faulted (DEC-372 / DEC-373). <b>One outcome.</b> Support first; FR13 only when the outcome is still silent (DEC-378). <b>One seed.</b> Every random stream is a SHA-256 sub-seed of
        one 32-byte construction seed (DEC-377). Hover any box for its function and rule.</p>
    </div>
  </section>

  <section class="b" id="undecided">
    <h2>Algorithmic changes nobody decided</h2>
    <p class="prose">Was the task understood? The choices about how the code works that no decision (D1&#x2013;D8 = DEC-371..378), AC or requirement fixed, read from the code at the branch heads
      (the generator asserts the lines it cites): what was chosen, who decided, the alternatives, whether it is behaviour-neutral, and the test. The verdict is this page&#x2019;s.</p>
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
      <div class="dia-h">Example A &#x2014; a balance-short transfer promoted after a credit (<code>faulty_utxo_genesis</code>: W = 16, head #3)</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Event</th><th>Effect</th><th>Node #1&#x2019;s balance</th><th>The entry</th></tr></thead><tbody>__EXA__</tbody></table></div>
      <p class="dia-c">From <code>a_credit_promotes_a_balance_short_transfer</code>. The debit is 1&#xA0;000&#xA0;000 + 101; the test asserts Deferred after #4 and ordinary after #5. On each pass the entry&#x2019;s
        signature is skipped by its own verified bit, set at intake because DEC-350 verifies the signature before the balance check (DEC-374); the pass reads no window (DEC-372).</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example B &#x2014; a switch revives a spent input: D5&#x2019;s Deferred variant and the re-added spend are promoted; a spent one stays Deferred but verified</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Entry</th><th>Before</th><th>o4 commits</th><th>Switch to n4</th><th>FR15 at the switch&#x2019;s root</th></tr></thead><tbody>__EXB__</tbody></table></div>
      <p class="dia-c">Rows 1&#x2013;2 from <code>a_switch_promotes_the_variants_its_undo_revives</code> (n4: node #1&#x2019;s heavier block at #4 holding one transfer, <code>vote_snapshot(1000)</code>); row 3 from
        <code>surviving_and_re_added_entries_are_verified_again_after_a_switch</code>, where n4 spends (3, 0) too: three verifications at the switch (n4&#x2019;s own, the promoted <code>cx</code>, the spent re-add).
        Both competing spends of (3, 0) can be ordinary at once: each is valid alone; FR45&#x2019;s dry-run picks one.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example C &#x2014; FR13 on a full block: the greedy turn vs the additive and swap readings (limit 2&#xA0;016, schnorr: header 122 + count 2, transfers 101&#xA0;B)</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Candidate (non-own)</th><th class="num">ahead (B)</th><th>fixed + ahead + length</th><th>greedy turn (built)</th><th>additive</th><th>swap</th></tr></thead><tbody>__EXC__</tbody></table></div>
      <p class="dia-c">The block: 18 transfers &#x2014; six at 3&#xA0;/&#xA0;byte, six at 2, six at 1 &#x2014; 1&#xA0;942&#xA0;B, so no transaction fits <i>additively</i> and FR13 would be silent under congestion.
        &#x201C;ahead&#x201D; counts the block&#x2019;s transfers whose fee-per-byte is at least the candidate&#x2019;s (an equal ratio counts ahead). Recomputed with a Python port of <code>Bound::qualifies</code>,
        checked against <code>the_size_test_is_the_greedy_turn</code>&#x2019;s boundary (a 2-transfer block: qualifies at 124 + 101 + 101, not one byte less). Own-first: in <code>an_own_candidate_comes_first</code>
        node #0&#x2019;s own transfer at fee 102 is chosen over node #1&#x2019;s at 151, both qualifying.</p>
      <p class="step">The fifth condition (code review, DEC-380) &#x2014; the UTXO-output turn, <code>the_output_cap_is_the_greedy_turn</code>&#x2019;s literals (candidate: a complex transaction with 2 UTXO outputs; the limit set to <code>usize::MAX</code>)</p>
      <div class="scroll"><table class="vt"><thead><tr><th>Block</th><th>Candidate</th><th class="num">fixed outputs</th><th>outputs ahead</th><th>fixed + ahead + own</th><th class="num">cap</th><th>qualifies</th></tr></thead><tbody>__EXC2__</tbody></table></div>
      <p class="dia-c">The same turn as for bytes: only the transactions at or above the candidate&#x2019;s fee-per-byte are ahead; a carry-forward&#x2019;s outputs are fixed, like its bytes.
        Example A&#x2019;s test of the dry-run gate (DEC-379): in <code>a_candidate_the_block_invalidated_is_not_sent</code> the pool&#x2019;s registration of node 2 (fee 2&#xD7;) qualifies against a block that registers node 2 under
        another key; the chosen candidate&#x2019;s dry-run refuses it, it stays in the pool marked Deferred, and &#x2014; no other candidate qualifying &#x2014; the call returns <code>AcceptedSilently</code>.
        Since DEC-382 a refusal gives way: in <code>refused_candidates_give_way_in_the_same_call</code> three own registrations of the slot the block filled (fees 3&#xD7;, 4&#xD7;, 5&#xD7;, chosen first by own-first)
        are refused and marked Deferred in turn, and the valid non-own transfer is returned in the same call.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example D &#x2014; the D3 lifecycle of a scan-fault admission (<code>a_scan_fault_admission_is_rescanned</code>)</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Event</th><th>What runs</th><th>Pool</th></tr></thead><tbody>__EXD__</tbody></table></div>
      <p class="dia-c"><code>FaultyStorage.failing_read_slot</code> drives the fault, as DEC-370&#x2019;s test does. A persistent fault rescans each pass and reads no deeper than the failing slot.</p>
    </div>
  </section>

  <section class="b" id="review">
    <h2>Code review</h2>
    <p class="prose">Three layers &#x2014; Blind Hunter (the diff only), Edge Case Hunter (the diff with read access), Acceptance Auditor (the diff, the story and the KB) &#x2014; on the dev-story heads. Findings, then the fix commits&#x2019; diff
      (<code>__HEADBC__</code> &#x2192; <code>__CRBC__</code>, <code>__HEADMP__</code> &#x2192; <code>__CRMP__</code>, <code>__HEADRT__</code> &#x2192; <code>__CRRT__</code>; +__CRADD__ / &#x2212;__CRDEL__). KB: <code>86b492b</code> (DEC-379, DEC-380, PRD FR13, digest, op-model) and <code>a0b78ce</code>.</p>
    <div class="scroll"><table class="crd"><thead><tr><th>Finding</th><th>Kind</th><th>What it found</th><th>Resolution</th></tr></thead><tbody>__CRROWS__</tbody></table></div>
    <p class="step">New pre-existing finding: a UTXO-only complex transaction&#x2019;s vote target was never checked &#x2014; deferred by the review to the Project Lead, then fixed after it (<a href="#postfix">Post-review changes</a>, DEC-381).</p>
    <p class="step">Dismissed (21 findings, in the story&#x2019;s 19 groups and words)</p>
    __DISMISSED__
    <p class="step">The review&#x2019;s tests (__NCRT__; blockchain 703 &#x2192; 711 per scheme)</p>
    <div class="scroll"><table class="ft"><thead><tr><th>Test</th><th>Where</th><th>What it pins</th></tr></thead><tbody>__CRTESTS__</tbody></table></div>
    <p class="step">The review&#x2019;s mutants M25&#x2013;M31 &#x2014; all killed (31 / 31 overall)</p>
    <div class="scroll"><table class="ft"><thead><tr><th>Mutant</th><th>Target</th><th>File</th><th>Result</th><th>Killed by</th></tr></thead><tbody>__CRMUTANTS__</tbody></table></div>
    <p class="step">Footprint after the review (main vs the reviewed heads; the table below adds the post-review fix): node peaks and margins unchanged; probe <code>receive_block</code> &#x2212;48&#xA0;B on every scheme against the dev-story &#x2014; the FR13 choice, with its copy buffer, is now its own <code>#[inline(never)]</code> frame, off the deepest path; probe blockchain flash +584 / +584 / +564&#xA0;B.</p>
    <div class="review-cards">__CRCARDS__</div>
  </section>

  <section class="b" id="postfix">
    <h2>Post-review changes (DEC-381, DEC-382)</h2>
    <p class="prose">Changes after the code review, each at the Project Lead&#x2019;s request, diffed against their parents: DEC-381 and DEC-382 in the blockchain, a Miri config commit (<code>44d31d2</code>, panel item 1), and the node seed&#x2019;s move
      to the runtime, and FR13 keeping its dry-run&#x2019;s signature report. The footprint table below compares <code>main</code> with the newest heads (blockchain <code>9409359</code>, mempool <code>0449e73</code>, node-runtime <code>110abcb</code>): against the reviewed heads node flash +44 / +44 / +56&#xA0;B
      (DEC-381 / DEC-382 +72 / +76 / +84, the seed move &#x2212;28 / &#x2212;32 / &#x2212;28, the kept report 0), probe blockchain flash +144 / +188 / +212&#xA0;B, probe <code>receive_block</code> &#x2212;8 / 0 / 0&#xA0;B; node peaks, margins and the task pool unchanged.</p>
    <h3 class="ndh"><code>e8fa444</code> &#x2014; DEC-381: a complex transaction without a balance input needs an existing vote target</h3>
    <p class="prose">The review&#x2019;s pre-existing finding, implemented. <code>apply_complex</code> calls <code>check_vote_target</code> once for such a transaction, after pass 1 (every signature, DEC-350) and the deferred UTXO report, before any effect, under
      <code>projection.complete || projection.saw_balance_block</code> (the registration watermark&#x2019;s guard: a window-anchored pass checks only once its watermark is authoritative). No carry-forward exception:
      a first exemption&#x2019;s mutant (M34) survived, and the exemption was removed as needless &#x2014; node ids are never retired. KB <code>b41f955</code> (DEC-381), <code>192003e</code> (operating-model statuses). Blockchain __BCR2__ &#x2192; 713 tests per scheme.</p>
    <div class="scroll"><table class="ft"><thead><tr><th>Test</th><th>Where</th><th>What it pins</th></tr></thead><tbody>__POST1TESTS__</tbody></table></div>
    <div class="scroll"><table class="ft"><thead><tr><th>Mutant</th><th>Target</th><th>File</th><th>Result</th><th>Killed by</th></tr></thead><tbody>__FIXMUTANTS__</tbody></table></div>
    <div class="review-cards">__POST1CARD__</div>
    <h3 class="ndh"><code>e0107de</code> &#x2014; DEC-382 (amends DEC-379): a refused FR13 candidate gives way in the same call</h3>
    <p class="prose"><code>choose_redissemination</code> now loops: a candidate the dry-run refuses is marked Deferred and the choice is drawn again among the rest, until a valid one or none; a mark count of 0 returns (an unmarked
      refusal would loop forever). The analysis behind it: the lost draw harms nothing &#x2014; replay is unchanged, and drawing again without replacement until valid is uniform over the valid candidates &#x2014; but the single draw let
      invalidated entries silence FR13 for as many blocks as there were of them (a funded node can send many high-fee registrations for one slot, never paying their fees), and own-first let the node&#x2019;s own invalid
      entries shadow valid others. The retries are amortised: each refused entry is dry-run once, then leaves the candidates. KB <code>827f39e</code> (DEC-382). Blockchain 713 &#x2192; __BCR3__ tests per scheme.
      Mutants M25 and M26 re-run on the loop (M26 re-defined as <code>defer_where(|_| false)</code>: the original form hung the loop) and M35 &#x2014; all killed.</p>
    <div class="scroll"><table class="ft"><thead><tr><th>Test</th><th>Where</th><th>What it pins</th></tr></thead><tbody>__POST2TESTS__</tbody></table></div>
    <div class="scroll"><table class="ft"><thead><tr><th>Mutant</th><th>Target</th><th>File</th><th>Result</th><th>Killed by</th></tr></thead><tbody>__FIX2MUTANTS__</tbody></table></div>
    <div class="review-cards">__POST2CARD__</div>
    <h3 class="ndh">Post-review: node seed ownership &#x2014; node-runtime <code>110abcb</code>, blockchain <code>2c85967</code> (DEC-377&#x2019;s status, KB <code>34bd5ed</code>)</h3>
    <p class="prose">The Project Lead: the seed must be the runtime&#x2019;s to give, and which randomness is good differs per hardware. The runtime now defines <code>node_seed(private_key, entropy)</code>
      (SHA-256 over &#x201C;MoonBlokz/node-seed/v1&#x201D; &#x2016; key &#x2016; entropy); its doc makes the entropy the board&#x2019;s decision &#x2014; the RP2040 mixes its ring-oscillator bits with the key, a board with a cryptographic TRNG may pass its output
      through it or directly. <code>moonblokz-chain-types</code> becomes a normal dependency of the runtime (already in the build). The blockchain drops <code>node_seed</code> and its re-export and keeps
      <code>derive_subseed</code> and <code>sub_seeds_are_pinned</code>. Tests per scheme: blockchain 712 (the two node-seed tests left with the function), runtime 8; M24 (the entropy mutant) now runs in the runtime and is killed.
      Node flash &#x2212;28 / &#x2212;32 / &#x2212;28&#xA0;B; peaks, margins and the pool unchanged.</p>
    <div class="scroll"><table class="ft"><thead><tr><th>Test</th><th>Where</th><th>What it pins</th></tr></thead><tbody>__OWNTESTS__</tbody></table></div>
    <div class="review-cards">__OWNCARDS__</div>
    <h3 class="ndh">Post-review: FR13 keeps its dry-run&#x2019;s signature report &#x2014; mempool <code>0449e73</code>, blockchain <code>9409359</code> (DEC-374&#x2019;s setter, KB <code>cc2ac61</code>)</h3>
    <p class="prose">The Project Lead, after a cost analysis: an ordinary entry whose bit a switch cleared (DEC-367) was verified again at every later FR13 choice and once more in the block that includes it &#x2014; against DEC-374&#x2019;s
      &#x201C;once per ancestry&#x201D;. <code>choose_redissemination</code> now sets the bit from the dry-run&#x2019;s <code>signatures_verified</code>, accepted or refused, before deciding, through the crate&#x2019;s new
      <code>mark_verified_where(pred) -&gt; u16</code> (sets the bit on matching entries, Deferred or not, counts new bits, moves nothing). <code>a_switch_re_adds_the_undone_block_and_clears_every_verified_bit</code> now expects the
      FR13-chosen survivor verified and the other cleared. Tests per scheme: blockchain 712 &#x2192; 713, mempool 42 &#x2192; 43; M36 (the kept report removed) killed by both tests. Node flash 0; probe flash +68 / +72 / +68&#xA0;B.</p>
    <div class="scroll"><table class="ft"><thead><tr><th>Test</th><th>Where</th><th>What it pins</th></tr></thead><tbody>__KEEPTESTS__</tbody></table></div>
    <div class="scroll"><table class="ft"><thead><tr><th>Mutant</th><th>Target</th><th>File</th><th>Result</th><th>Killed by</th></tr></thead><tbody>__KEEPMUTANTS__</tbody></table></div>
    <div class="review-cards">__KEEPCARDS__</div>
  </section>

  <section class="b" id="files">
    <h2>Production code, file by file</h2>
    __FILES__
    <section class="filesec" id="f-other"><div class="fh"><h3>Tests, knowledge base, commits</h3><p>Listed, not diffed.</p></div>
      <div class="scroll"><table class="ft"><thead><tr><th>Repo</th><th>Test file</th><th class="num">Lines</th></tr></thead><tbody>__TESTFILES__</tbody></table></div>
      <div class="scroll"><table class="ft"><thead><tr><th>Repo</th><th>KB file (PR #100)</th><th class="num">Lines</th></tr></thead><tbody>__KBROWS__</tbody></table></div>
      <div class="scroll"><table class="ft"><thead><tr><th>Repo</th><th>Commit</th><th>Subject</th></tr></thead><tbody>__COMMITS__</tbody></table></div>
    </section>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose"><code>footprint.py --scheme S --json</code>, <code>main</code> vs the reviewed story branches with the post-review fix (blockchain <code>e8fa444</code>), same checkout path. The node does not call <code>receive_block</code> yet, so the FR15 pass and FR13 show only on
      the probe; the node peak moved with the boot path (the 32-byte seed in the task&#x2019;s future). Host timings (release, one temporary test): one FR15 pass over 16 verified Deferred entries 13.7&#xA0;&#xB5;s
      (&#x2248; 110&#xA0;&#xB5;s for 128); one FR13 choice over 16 entries &#xD7; 10 block transactions 3.1&#xA0;&#xB5;s. The RP2040 figures are the Epic 12 radio story&#x2019;s.</p>
    <div class="scroll"><table class="fp"><thead><tr><th rowspan="2">Measure</th><th colspan="3" class="grp">schnorr</th><th colspan="3" class="grp">bls-min-sig</th><th colspan="3" class="grp">bls-min-pk</th></tr>
      <tr>__FPSUB__</tr></thead><tbody>__FPROWS__</tbody></table></div>
  </section>

  <section class="b" id="tests">
    <h2>Tests, mutants, gates</h2>
    <p class="step">New tests (__NEWT__); removed: __GONE__</p>
    <div class="scroll"><table class="ft"><thead><tr><th>Test</th><th>Where</th><th>What it pins</th></tr></thead><tbody>__TESTROWS__</tbody></table></div>
    <p class="step">Changed 7.4-era expectations (the panel&#x2019;s last-but-one item): <code>a_switch_re_adds_&#x2026;</code>, <code>surviving_and_re_added_&#x2026;</code>, <code>a_restore_runs_&#x2026;</code>,
      <code>the_drive_is_deterministic</code>, <code>only_verified_exact_bytes_skip_verification</code>, <code>an_arrival_the_eviction_draw_picks_is_rejected</code>, <code>a_restore_verifies_no_registration_again</code>.</p>
    <p class="step">Mutation pass at the dev-story &#x2014; M1&#x2013;M24, all killed (back up, apply, <code>cargo test</code> without <code>-q</code>, restore with a fresh mtime and a byte compare); M25&#x2013;M31 are in the Code review section</p>
    <div class="scroll"><table class="ft"><thead><tr><th>Mutant</th><th>Target</th><th>File</th><th>Result</th><th>Killed by</th></tr></thead><tbody>__MUTANTS__</tbody></table></div>
    <p class="step">Gates</p>
    <div class="scroll"><table class="ft"><thead><tr><th>Repository</th><th>Gate</th><th>Result</th></tr></thead><tbody>__GATES__</tbody></table></div>
  </section>

  <section class="b" id="open">
    <h2>Open items (deferred-work)</h2>
    <div class="scroll"><table class="ft"><thead><tr><th>Item</th><th>What</th><th>Owner</th></tr></thead><tbody>__OPEN__</tbody></table></div>
    <p class="step">Resolved since the review</p>
    <div class="scroll"><table class="ft"><thead><tr><th>Item</th><th>How</th><th>State</th></tr></thead><tbody>__RESOLVED__</tbody></table></div>
  </section>
</main>
</div>
__JS__
</body></html>
"""

_tot = max(B["tot"], 1)
REPL = {
    "__CSS__": CSS, "__JS__": JS, "__BR__": BR, "__RANGES__": RANGES, "__NFILES__": str(NFILES), "__ADD__": nb(ADD), "__DEL__": nb(DEL),
    "__LOGIC__": nb(LOGIC), "__NEWT__": str(len(NEW_TESTS)), "__BCR0__": str(RUNS[BC][0]), "__BCR1__": str(RUNS[BC][1]),
    "__MPR0__": str(RUNS[MP][0]), "__MPR1__": str(RUNS[MP][1]), "__BCR2__": str(RUNS_CR[BC]), "__NCRT__": str(len(CR_TESTS)), "__BCR3__": str(RUNS_FIX[BC]), "__NFIXT__": str(len(FIX_TESTS)),
    "__FIXBC__": FIX_HEAD[BC], "__FIXMUTANTS__": FIX_MUTANT_ROWS, "__FIX2MUTANTS__": FIX2_MUTANT_ROWS, "__RESOLVED__": RESOLVED_ROWS,
    "__KEEPTESTS__": KEEP_TEST_ROWS, "__KEEPMUTANTS__": KEEP_MUTANT_ROWS, "__KEEPCARDS__": keep_cards(), "__OWNTESTS__": OWN_TEST_ROWS, "__OWNCARDS__": own_cards(), "__POST1TESTS__": post_tests(POST[0]), "__POST2TESTS__": post_tests(POST[1]), "__POST1CARD__": post_card(POST[0]), "__POST2CARD__": post_card(POST[1]),
    "__CRBC__": CR_HEAD[BC], "__CRMP__": CR_HEAD[MP], "__CRRT__": CR_HEAD[RT], "__HEADBC__": HEAD[BC], "__HEADMP__": HEAD[MP], "__HEADRT__": HEAD[RT],
    "__KBC__": ", ".join(h for _, (h, _) in KB_COMMITS), "__CRADD__": nb(CR_ADD), "__CRDEL__": nb(CR_DEL), "__EXC2__": tbody(EXC2),
    "__CRROWS__": CR_ROW_HTML, "__DISMISSED__": DISMISSED_HTML, "__CRTESTS__": CR_TEST_ROWS, "__CRMUTANTS__": CR_MUTANT_ROWS, "__CRCARDS__": cr_cards(), "__NUNSAFE__": str(NUNSAFE), "__NUND__": str(len(UNDECIDED)),
    "__MD0__": "&#x2212;%s" % nb(-MARGIN_D[0]), "__MD1__": "&#x2212;%s" % nb(-MARGIN_D[1]), "__MD2__": "&#x2212;%s" % nb(-MARGIN_D[2]),
    "__S_CODE__": "%.1f" % (100 * B["code"] / _tot), "__S_DOC__": "%.1f" % (100 * B["doc"] / _tot), "__S_TEST__": "%.1f" % (100 * B["tests"] / _tot),
    "__S_MISC__": "%.1f" % (100 * B["misc"] / _tot), "__S_OTHER__": "%.1f" % (100 * B["other"] / _tot),
    "__B_CODE__": nb(B["code"]), "__B_DOC__": nb(B["doc"]), "__B_TEST__": nb(B["tests"]), "__B_MISC__": nb(B["misc"]), "__B_OTHER__": nb(B["other"]),
    "__GLANCE__": glance(), "__UNDECIDED__": nd_html(), "__ALGOS__": algos_html(),
    "__EXA__": tbody(EXA), "__EXB__": tbody(EXB), "__EXC__": tbody(EXC), "__EXD__": tbody(EXD),
    "__FILES__": files_html(), "__SIDEFILES__": SIDE_FILES, "__TESTFILES__": TESTFILE_ROWS, "__KBROWS__": KB_ROWS, "__COMMITS__": COMMIT_ROWS,
    "__FPSUB__": FPSUB, "__FPROWS__": footprint_rows(), "__TESTROWS__": test_rows(),
    "__GONE__": ", ".join("<code>%s</code>" % g for g in GONE + GONE_P), "__MUTANTS__": MUTANT_ROWS, "__GATES__": GATE_ROWS, "__OPEN__": OPEN_ROWS,
}
page = PAGE
for k, v in REPL.items():
    page = page.replace(k, v)
assert "__" not in re.sub(r"<script.*?</script>|<style.*?</style>", "", page, flags=re.S).replace("__init__", ""), re.findall(r"__[A-Z0-9_]+__", page)
for _a in re.findall(r'href="#([^"]+)"', page):
    assert ('id="%s"' % _a) in page, _a
_ids = re.findall(r'\sid="([^"]+)"', page)
assert len(_ids) == len(set(_ids)), [i for i in _ids if _ids.count(i) > 1]
open(OUT, "w", encoding="utf-8").write(page)
print("wrote", OUT, len(page), "bytes;", len(UNDECIDED), "undecided;", len(NEW_TESTS), "new tests; budget", B)

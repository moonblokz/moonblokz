#!/usr/bin/env python3
"""Generates story-7-7-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 7.7, the
late-node penalty -- reset and hold at zero: the late list with the
originally-top node u first (DEC-344), configuration check 20 reserving u's
entry (DEC-345), exactly r_eff evidence signers (DEC-347), the vote engine's
listed-node reset and the per-node u8 hold count (DEC-337, DEC-338), and the
hold's exit block read in one frame around the engine on every driver
(DEC-346). State: done (code review 2026-11-27: decision 1 -> DEC-348, 10 patches
applied, 2 deferred, 15 dismissed).

Code lines come verbatim from git (`main..story-7-7-late-node-hold` in
configuration, vote and blockchain; whole function units, old vs new, or git
-U3 hunks). The shared helpers, the CSS / JS scaffolding and the diagram
helpers are copied verbatim from story-7-2-review.gen.py (marked below), which
reads the same story-6-17 / story-6-12 / story-7-1 constants. Footprint numbers
come from story-7-7-review.base.footprint.json ('before', main) and
story-7-7-review.footprint.json ('after'). The worked-example numbers are
recomputed here with the vote engine's own rules at the rates the tests run
(the blockchain suite at the registry default vote_interest 100: interest
min(floor(av*100/1000), 1000), F = ceil(1000/100) = 10) and asserted against
the tests' literals where the tests state them.
Run: python3 -I story-7-7-review.gen.py
"""
import ast, difflib, json, re, subprocess

WS = __file__.rsplit("/", 1)[0]
CF = WS + "/moonblokz-configuration"
VT = WS + "/moonblokz-vote"
BC = WS + "/moonblokz-blockchain"
ND = WS + "/moonblokz-node-rp2040"
KB = WS + "/moonblokz-info"
OUT = WS + "/story-7-7-review.html"
FPJ_B = WS + "/story-7-7-review.base.footprint.json"
FPJ_A = WS + "/story-7-7-review.footprint.json"
STORY = WS + "/_bmad-output/implementation-artifacts/7-7-late-node-penalty-reset-hold-at-zero.md"
DEFER = WS + "/_bmad-output/implementation-artifacts/deferred-work.md"
BR = "story-7-7-late-node-hold"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo] + list(args), text=True)


def short(repo, ref):
    return git(repo, "rev-parse", "--short", ref).strip()


REPOS = (CF, VT, BC)
BASE = {r: short(r, "main") for r in REPOS}
HEAD = {r: short(r, BR) for r in REPOS}
NAME = {CF: "moonblokz-configuration", VT: "moonblokz-vote", BC: "moonblokz-blockchain"}
SHORTN = {CF: "configuration", VT: "vote", BC: "blockchain"}
PR = {CF: "#14", VT: "#13", BC: "#48"}
# The story's baselines (story file, "Baselines"); main has not moved since.
assert BASE == {CF: "d67df6d", VT: "f54d839", BC: "8c3c00b"}, BASE
for r in REPOS:
    assert git(r, "merge-base", "--is-ancestor", BASE[r], HEAD[r]) == "", r


def show(repo, ref, path):
    try:
        return subprocess.check_output(["git", "-C", repo, "show", "%s:%s" % (ref, path)], text=True,
                                       stderr=subprocess.DEVNULL).split("\n")
    except subprocess.CalledProcessError:
        return []


def src(repo, path):
    return "\n".join(show(repo, HEAD[repo], path))



# --------------------------------------------------------------------------- shared helpers (verbatim from story-7-2-review.gen.py, lines 84-342)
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


def numstat(repo, a, b):
    out = []
    for l in git(repo, "diff", "--numstat", "%s..%s" % (a, b)).strip().split("\n"):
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


def hunk_card(repo, path, kind, title, tags, what, why, pred, notes=(), sc="", base=None, keep_docs=None):
    base = base or BASE[repo]
    keep_docs = base != BASE[repo] if keep_docs is None else keep_docs      # a review delta shows its doc changes whole
    d = git(repo, "diff", "-U3", "%s..%s" % (base, HEAD[repo]), "--", path)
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
                "%s:%d &#xB7; git diff -U3 hunks, %s &#x2192; %s%s" % (path, start, base, HEAD[repo], " (review delta: pre-review head &#x2192; final)" if base != BASE[repo] else ""), sc)


def fp_cell(x, y, better, unit):
    d = y - x
    cls = "flat" if d == 0 else ("better" if (d < 0) == (better == "lower") else "worse")
    ch = ("+" if d > 0 else "&#x2212;") + nb(abs(d)) + ("&#xA0;" + unit if unit else "") if d else "0"
    return '<td class="num gl">%s</td><td class="num">%s</td><td class="num %s">%s</td>' % (nb(x), nb(y), cls, ch)


# --------------------------------------------------------------------------- scaffolding: CSS / JS (verbatim from story-7-2-review.gen.py, lines 344-382)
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
.review-cards{margin-top:14px}
"""
CSS = _C["CSS"].replace("</style>", _C["EXTRA_CSS"] + MY_CSS + "</style>")

# --------------------------------------------------------------------------- diff budget (verbatim from story-7-2-review.gen.py, lines 396-436)
def test_start(repo, path):
    """1-based line of the file's `mod tests` at HEAD (whole test files: 0)."""
    if "/tests/" in path or path.endswith("tests.rs"):
        return 0
    lines = show(repo, HEAD[repo], path)
    return next((i + 1 for i, l in enumerate(lines) if l.startswith("mod tests")), 10 ** 9)


def budget():
    """The skill's split of the added lines; a line counts as test code when its new line number lies at or
    below the file's `mod tests` (so a hunk that starts inside the test module is not counted as logic)."""
    b = dict(tot=0, code=0, doc=0, tests=0, misc=0)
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
                if n >= t0:
                    b["tests"] += 1
                elif body.startswith(("///", "//!")):
                    b["doc"] += 1
                elif body.startswith("//") or body == "" or body.startswith("#["):
                    b["misc"] += 1
                else:
                    b["code"] += 1
                n += 1
    return b



# --------------------------------------------------------------------------- diagram helpers (verbatim from story-7-2-review.gen.py, lines 870-886)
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


# --------------------------------------------------------------------------- procedure helpers (verbatim from story-7-2-review.gen.py, lines 1421-1432)
MK = {"m": "matches", "d": "differs", "e": "elsewhere"}
NM = {"n": "new", "c": "changed", "u": "unchanged", "": ""}


def spec(head, items):
    return ('<div class="spec"><span class="sh">%s</span><ul>%s</ul></div>'
            % (head, "".join('<li><span class="mk %s">%s</span>%s</li>' % (k, MK[k], t) for k, t in items)))


def ol(steps):
    return "<ol>%s</ol>" % "".join("<li>%s%s</li>" % ('<span class="nm %s">%s</span>' % (m, NM[m]) if m else "", t) for m, t in steps)


# --------------------------------------------------------------------------- the diff
NS = {r: numstat(r, BASE[r], HEAD[r]) for r in REPOS}
is_src = lambda p: p.endswith(".rs")
SRC = {r: [(a, d, p) for a, d, p in NS[r] if is_src(p)] for r in REPOS}
assert not any((a, d, p) for r in REPOS for a, d, p in NS[r] if not is_src(p))     # no manifest touched
assert len(SRC[BC]) == 13 and len(SRC[VT]) == 1 and len(SRC[CF]) == 2, {SHORTN[r]: len(SRC[r]) for r in REPOS}
ADD = sum(a for r in REPOS for a, _, _ in SRC[r])
DEL = sum(d for r in REPOS for _, d, _ in SRC[r])
NFILES = sum(len(SRC[r]) for r in REPOS)
B = budget()
assert B["tot"] == ADD, (B, ADD)

COMMITS = []
for repo in REPOS:
    COMMITS += [(SHORTN[repo], c.split(" ", 1)) for c in
                git(repo, "log", "--reverse", "--format=%h %s", "%s..%s" % (BASE[repo], HEAD[repo])).strip().split("\n")]
KB_COMMITS = [("info #97", c.split(" ", 1)) for c in
              git(KB, "log", "--reverse", "--format=%h %s", "main..%s" % BR).strip().split("\n")]
NS_KB = numstat(KB, "main", BR)

TC = {r: (count_tests(r, BASE[r]), count_tests(r, HEAD[r])) for r in REPOS}
assert TC[BC] == (607, 616) and TC[VT] == (71, 78) and TC[CF][0] == TC[CF][1], TC

UNSAFE = [(repo, p, l) for repo in REPOS for _, _, p in SRC[repo]
          for l in git(repo, "diff", "%s..%s" % (BASE[repo], HEAD[repo]), "--", p).split("\n")
          if l.startswith("+") and not l.startswith("+++") and re.search(r"\bunsafe\b", l)]
# The only `+` lines naming `unsafe`: the vote engine's `init` writes the new array through the raw pointer
# inside the existing `unsafe` block (no new block), and comments.
assert all("unsafe {" not in l for _, _, l in UNSAFE), UNSAFE

# --------------------------------------------------------------------------- tooltips
TIPS = [
    # vote
    ("fn listed(block: &BlockView<'_>, node_id: usize) -> Option<u32> {", "The ONE definition of a held node (DEC-344): the vote an approval evidence block lists for the node, its post-interest snapshot. Used by the reset, the undo's snapshot and both hold moves, so the exit is the exact inverse of the entry by construction."),
    ("if block.payload_type() != PAYLOAD_TYPE_APPROVAL {", "Only an approval evidence block lists anyone: a deviation or fact block opens no hold (DEC-344)."),
    ("(0..usize::from(list.late_count())).find_map(|i| {", "The FIRST entry naming the node wins: a duplicate entry (possible only in trusted, unjudged content) opens one hold and restores from the first value. Nobody decided this."),
    ("late_held: [u8; MAX_NODES],", "DEC-338: per node, the approval evidence blocks among the last L that list it; > 0 means held. +MAX_NODES bytes of static RAM."),
    ("late_held_ptr.write_bytes(0u8, MAX_NODES);", "In-place zeroing inside the existing unsafe block of init (Miri init_ gate)."),
    ("self.late_held.fill(0);", "clear (and so reset, the FR3 re-entry and the DEC-205 re-entry) empties the holds with the votes."),
    ("HoldCountOutOfRange,", "New error: an exit releasing a hold never opened, or a count beyond 255. Local state, never evidence (is_evidence, blockchain)."),
    ("exit: Option<BlockView<'_>>,", "New LAST parameter (DEC-346): block s - L when it is an evidence block whose hold ends with this block. The story's D2 wrote it second; the order is the implementation's."),
    ("let candidate = Self::liveness_candidate(params, liveness);", "The liveness candidate without exclusions; the per-node step skips it when held or credit-excluded."),
    ("self.late_held[node_id] = held;", "Commit of the new count beside the new vote: the same per-node computation as the preflight, so a failing step writes nothing."),
    ("let held = self.late_held[node_id] > 0;", "The block's own credits read the count BEFORE this block (the hold covers e + 1 .. e + L; the exit releases after e + L's credits)."),
    ("let count = Self::held_after(self.late_held[node_id], block, exit, node_id)?;", "The count after this block: + listed by this block, - listed by the exit block."),
    ("if Self::credited(block, node_id) && !held && !credit_excluded(node_id as u32) {", "Step 2: no credit to a held node. `!held` is tested first, so a held node's FR72 predicate (possibly a confirm read) is not asked."),
    ("return Ok((0, count));", "A reset node (creator, deviation victim, twin equivocator, now a listed node) ends at 0 before the liveness credit; its count still moves."),
    ("if candidate == Some(node_id) && !held && !credit_excluded(node_id as u32) {", "Step 4: no liveness credit to a held node (DEC-337). In the undo: subtracted under the same condition with the pre-apply count."),
    ("(u16::from(count) + entering)", "held_after in u16: +1 if this block lists the node, then -1 if the exit block does; out of 0..=255 -> HoldCountOutOfRange."),
    ("(u16::from(count) + leaving)", "held_before, the exact inverse: +1 for the exit, -1 for this block."),
    ("let entering = u16::from(listed(block, node_id).is_some());", "Entry and exit by the same `listed` definition."),
    ("|| listed(block, node_id).is_some()", "The evidence block resets every listed node, u first (DEC-184, DEC-344)."),
    ("let count = Self::held_before(self.late_held[node_id], block, exit, node_id)?;", "The undo first restores the count before the block, then undoes the credits against it."),
    (".or_else(|| listed(block, node_id))", "A listed node restores from its listed value: precedence creator -> deviation victim / twin -> listed (nobody decided the order; they coincide only in unjudged content)."),
    ("fn liveness_candidate(params: VoteParams, liveness: Option<u32>) -> Option<usize> {", "Replaces liveness_target: the candidate no longer folds in credit_excluded; the per-node step tests held and credit_excluded."),
    # blockchain
    ("pub(super) fn hold_exit_slot(", "DEC-346: block s - L in RAM, an exit only when its cached payload type is 4 (no read otherwise)."),
    (".and_then(|l| seq.checked_sub(l))", "No exit below s = L."),
    (".filter(|&exit_seq| exit_seq >= seed_from)", "A window-anchored pass passes its earliest block a: an exit below a was never applied, so it releases nothing."),
    ("Ok((entry.payload_type() == PAYLOAD_TYPE_APPROVAL).then_some(slot))", "The cached payload type decides: only an evidence block holds anyone, so only it needs a read (pinned by the_exit_is_the_evidence_block_l_blocks_back, mutant B1)."),
    ("pub(super) fn run_vote_step(", "The ONE engine driver of the commit, the switch undo and the rewind step: exit read, FR72 confirm reads, the engine. Its own frame with a second block buffer (D2, DEC-346)."),
    ("let exit = match hold_exit.map(|slot| self.read_retained(slot, &mut buf)) {", "The exit block read into this frame's buffer BEFORE the engine runs (DEC-280)."),
    ("Some(Err(StorageError::IntegrityFailure)) => return VoteRun::Unread,", "DEC-320: IntegrityFailure matched apart, a local fault like the rest."),
    ("Some(Ok(None) | Err(_)) => return VoteRun::Unread,", "A failed read or unparseable bytes: local, nothing mutated."),
    ("let Ok(block) = BlockView::from_bytes(view.serialized_bytes()) else {", "The engine takes the view by value. A re-parse failure is now Unread (local); the old commit and undo skipped the engine silently. Unreachable either way."),
    ("return VoteRun::Faulted;", "An FR72 confirm read failed inside the engine: its result is not trusted; the caller escalates (DEC-205)."),
    (".hold_exit_slot(idx, seq, projection.anchor)", "The derive finds the exit slot (RAM) and carries it; the commit reads it."),
    ("match self.run_vote_step(view, idx, false, derivation.liveness, derivation.hold_exit) {", "The commit's engine step through the shared driver."),
    ("hold_exit: Option<u32>,", "The exit slot carried from the derive to the commit (or passed to the undo / rewind)."),
    ("let hold_exit = self.hold_exit_slot(idx, entry.sequence(), 0)?;", "The undo's exit slot, the one the apply used (seed_from 0: the switch never reaches below a + H, DEC-211)."),
    ("let Ok(hold_exit) = self.hold_exit_slot(idx, seq, 0) else {", "The rewind's exit slot, the one the live step used (seed_from 0: p - W >= a in the pass, DEC-262)."),
    ("match self.run_vote_step(&view, idx, true, liveness, hold_exit) {", "The switch undo through the shared driver."),
    ("match self.run_vote_step(&view, idx, undo, liveness, hold_exit) {", "The rewind step through the shared driver: the rewind reproduces the live engine (DEC-238 / DEC-258)."),
    ("engine.ranks_above(n, proposer)", "DEC-344: every rank above the proposer is late, u included (the n != u exclusion dropped)."),
    ("if usize::from(evidence.m()) != m || n != r_eff {", "DEC-347: exactly r_eff signers (was n < r_eff). Extra Schnorr signers shrank the late room the list is judged against."),
    ("let expected = (k as usize).min(late_room);", "All k ranks above the proposer, u first, as many as fit (was k - 1)."),
    ("is_late(engine, id, creator_d)", "The same predicate as the builder, without u."),
    ("VoteEngineError::NotParameterized | VoteEngineError::HoldCountOutOfRange", "A hold count out of range is the node's own state: never evidence, so no deletion. Found in dev-story; not in the story text."),
    ("self.verification_horizon().map(late_hold_length_of)", "L from the locked, literal-only H: it never changes on a chain."),
    ("if h > u8::MAX as u32 {", "L = min(H, 255) (DEC-337): the u8 count holds every build's count."),
    ("if !is_late(engine, n, local) {", "The builder lists every rank above it, u first (it already required u on top)."),
    # configuration
    (">= (HEADER_SIZE + approval_fixed_size(2 * r - 1, r) + APPROVAL_LATE_ENTRY_SIZE) as u64", "DEC-345: check 20 reserves one 8 B late entry, so an honest evidence (r_eff <= r signers, m <= 2r - 1) always has room for u."),
]

# --------------------------------------------------------------------------- tags
ADD_T = ("add", "added", None)
MOD_T = ("mod", "modified", None)
T_LIST = ("fr", "u heads the late list", "DEC-344: the evidence block's late list is every rank above the proposer at p - 1, the originally-top node u first.")
T_HOLD = ("fr", "late-node hold", "DEC-337 / DEC-338: listed nodes get no step-2 and no liveness credit for L = min(H, 255) blocks after the evidence block; a per-node u8 count.")
T_EXIT = ("fr", "the hold's exit", "DEC-346: block s - L, found in RAM, read in one frame around the engine on every driver.")
T_SIG = ("fr", "exactly r_eff signers", "DEC-347: Tier 3 refuses any other signer count; closes the padding gap O-049.")
T_ROOM = ("fr", "room for u", "DEC-345: configuration check 20 reserves one late-node entry.")
T_LOC = ("fr", "local, never evidence", "A failure of the node's own state or reads is not evidence against the block (FR5 / FR16).")
E = ""

UNITS = [
    # (repo, path, unit, tags, what, why, notes, scrutiny, collapse, mode)
    (VT, "src/lib.rs", "listed", [ADD_T, T_LIST, T_HOLD], "The vote an approval evidence block lists for a node, or <code>None</code> (every other block, an unframed type 4, an id the list does not name).",
     "The one definition of a held node: the reset (<code>reset_by</code>), the undo&#x2019;s snapshot, and both hold moves (<code>hold_moves</code>).", [], E, False, "add"),
    (VT, "src/lib.rs", "init", [MOD_T, T_HOLD], "Zeroes <code>late_held</code> in place inside the existing <code>unsafe</code> block.", "The engine&#x2019;s only constructor (Miri <code>init_</code>).", [], E, False, "diff"),
    (VT, "src/lib.rs", "clear", [MOD_T, T_HOLD], "Empties the holds with the votes.", "<code>reset</code>, the FR3 re-entry, the DEC-205 re-entry.", [], E, False, "diff"),
    (VT, "src/lib.rs", "apply_block", [MOD_T, T_HOLD, T_EXIT], "Takes the exit block; the per-node commit writes the vote and the new count.",
     "The forward step, called only by the blockchain&#x2019;s <code>run_vote_step</code>.", [], E, False, "diff"),
    (VT, "src/lib.rs", "apply_value_for", [MOD_T, T_HOLD], "Reads the pre-apply count for the credits; returns the vote and the count after the block.",
     "<code>apply_block</code>&#x2019;s preflight and commit.", [],
     scrut("risk", "&#x26A0;", "Which count the credits read.", "<code>held</code> is the count <b>before</b> this block; the new count is computed separately. "
           "Credits reading the post count would release one block early (mutant V7, killed by the exit and overlap tests)."), False, "diff"),
    (VT, "src/lib.rs", "held_after", [ADD_T, T_HOLD, T_EXIT], "count + listed(block) &#x2212; listed(exit), in <code>u16</code>; out of 0..=255 is <code>HoldCountOutOfRange</code>.",
     "The apply.", [], E, False, "add"),
    (VT, "src/lib.rs", "held_before", [ADD_T, T_HOLD, T_EXIT], "The exact inverse: count + listed(exit) &#x2212; listed(block).", "The undo.", [], E, False, "add"),
    (VT, "src/lib.rs", "hold_moves", [ADD_T, T_HOLD], "Whether the block opens and the exit ends a hold on the node, both by <code>listed</code>.", "Both count functions.", [], E, False, "add"),
    (VT, "src/lib.rs", "reset_by", [MOD_T, T_LIST], "Adds the evidence block&#x2019;s listed nodes to the resets.", "<code>apply_value_for</code>.", [], E, False, "diff"),
    (VT, "src/lib.rs", "liveness_candidate", [MOD_T, T_HOLD], "Replaces <code>liveness_target</code>: the candidate without the <code>credit_excluded</code> test, which moved into the per-node step with the hold.",
     "Computed once per apply / undo.", [], E, False, "split:liveness_target"),
    (VT, "src/lib.rs", "undo_block", [MOD_T, T_HOLD, T_EXIT], "Takes the exit block; the commit writes the vote and the restored count.", "The switch undo and the rewind.", [], E, True, "diff"),
    (VT, "src/lib.rs", "undo_value_for", [MOD_T, T_HOLD, T_LIST], "Restores the count first; a listed node restores from its listed value; credits undone against the pre-apply count.",
     "The exact inverse of <code>apply_value_for</code>.", [], E, True, "diff"),
    (BC, "src/api/step.rs", "hold_exit_slot", [ADD_T, T_EXIT], "Block <i>s</i> &#x2212; L on the block&#x2019;s own ancestry when its cached payload type is 4; none below <i>s</i> = L, below <code>seed_from</code>, for any other block.",
     "<code>derive_block</code> (seed_from = the pass anchor), <code>undo_active_head</code> and <code>vote_step</code> (0).", [], E, False, "add"),
    (BC, "src/api/step.rs", "run_vote_step", [ADD_T, T_EXIT, T_LOC], "Reads the exit block into its own buffer, runs the FR72 confirm reads, runs the engine (apply or undo).",
     "The single engine driver of the commit, the switch undo and the rewind step; it replaced three copies of the FR72 / engine sequence.", [],
     scrut("warn", "&#x25B2;", "A second block buffer during the engine call.", "By design (D2, DEC-346): the applied block&#x2019;s buffer is live in the caller. "
           "Bounded at +<code>MAX_BLOCK_SIZE</code>; measured: node peaks &#x2212;8 / +32 / 0&#xA0;B, so not on the deepest path."), False, "add"),
    (BC, "src/api/step.rs", "derive_block", [MOD_T, T_EXIT], "(f) resolves the exit slot (RAM) and carries it in <code>BlockDerivation</code>.", "The fallible half of the step.", [], E, True, "diff"),
    (BC, "src/api/step.rs", "commit_block", [MOD_T, T_EXIT, T_LOC], "The FR72 / engine sequence replaced by <code>run_vote_step</code> and a match on its outcome.", "The step&#x2019;s commit.", [], E, True, "diff"),
    (BC, "src/api/switch.rs", "undo_active_head", [MOD_T, T_EXIT], "Resolves the exit slot the apply used and passes it on.", "The switch walk.", [], E, False, "diff"),
    (BC, "src/api/switch.rs", "undo_committed_block", [MOD_T, T_EXIT, T_LOC], "Takes the exit slot; the engine step through <code>run_vote_step</code>.", "The exact inverse of the step.", [], E, True, "diff"),
    (BC, "src/api/proposer.rs", "vote_step", [MOD_T, T_EXIT], "Resolves the exit slot (seed_from 0) beside the liveness candidate.", "The DEC-238 / DEC-258 rewind.", [], E, False, "diff"),
    (BC, "src/api/proposer.rs", "vote_step_with", [MOD_T, T_EXIT, T_LOC], "The engine step through <code>run_vote_step</code>, so the rewind runs exactly the live step.", "The rewind&#x2019;s undo and re-apply.", [], E, True, "diff"),
    (BC, "src/api/proposer.rs", "build_evidence_block", [MOD_T, T_LIST], "The late nodes are every rank above the proposer (the comment and the <code>is_late</code> call).", "The proposer&#x2019;s evidence builder.", [], E, True, "diff"),
    (BC, "src/api/evidence.rs", "is_late", [MOD_T, T_LIST], "Drops the <code>u</code> parameter and the <code>n != u</code> exclusion.", "The builder and Tier 3 alike.", [], E, False, "diff"),
    (BC, "src/api/evidence.rs", "judge_evidence", [MOD_T, T_LIST, T_SIG], "Exactly <code>r_eff</code> signers; the expected list <code>min(k, late_room)</code>.", "The Tier-3 evidence check at every site and in the FR3 pass.", [],
     scrut("risk", "&#x26A0;", "Consensus-relevant tightening.", "A padded evidence (more than <code>r_eff</code> signers) was valid before 7.7 and is refused now (DEC-347); the "
           "builder writes exactly <code>r_eff</code> (DEC-236), so no honest evidence changes."), True, "diff"),
    (BC, "src/api/chain_config.rs", "late_hold_length", [ADD_T, T_HOLD], "<code>L = min(H, 255)</code> from the locked configuration.", "<code>hold_exit_slot</code>.", [], E, False, "add"),
    (BC, "src/api/chain_config.rs", "late_hold_length_of", [ADD_T, T_HOLD], "The pure <code>min(H, 255)</code>.", "<code>late_hold_length</code>; unit-tested for 3 / 50 / 255 / 256 / <code>u32::MAX</code>.", [], E, False, "add"),
    (BC, "src/api/mod.rs", "is_evidence", [MOD_T, T_LOC], "<code>HoldCountOutOfRange</code> joins <code>NotParameterized</code> as a local fault.", "Every per-block step error&#x2019;s classification (deletion or not).", [],
     scrut("warn", "&#x25B2;", "Found in dev-story, not in the story.", "Without it an out-of-range count (an exit for a hold the node never opened) would have deleted a valid block "
           "as evidence. Pinned by <code>a_hold_count_fault_is_not_evidence</code>."), False, "diff"),
    (CF, "src/lib.rs", "check_evidence_room", [MOD_T, T_ROOM], "The floor gains <code>APPROVAL_LATE_ENTRY_SIZE</code> (8 B).", "Chain acceptance (and so <code>config-encoder</code>).", [], E, False, "diff"),
]


def unit_cards(repo, path):
    old_u, new_u = fn_units(show(repo, BASE[repo], path)), fn_units(show(repo, HEAD[repo], path))
    out = []
    for r, p, unit, tags, what, why, notes, sc, collapse, mode in UNITS:
        if r != repo or p != path:
            continue
        s, n = new_u[unit]
        if mode == "add":
            assert unit not in old_u, unit
            o, kind = [], "added"
        elif mode == "diff":
            o, kind = old_u[unit][1], "modified"
        elif mode.startswith("split:"):
            srcu = mode.split(":")[1]
            assert unit not in old_u and srcu not in new_u, unit
            o, kind = old_u[srcu][1], "replaces %s (diff vs. the old one)" % srcu
        assert o != n, unit
        seq = diff_seq(o, n)
        a, d = counts(seq)
        code = render_seq(seq, collapse)
        out.append(card("%s &#xB7; +%d &#x2212;%d" % (kind, a, d), unit, tags, what, why, notes, code,
                        "%s:%d &#xB7; whole item%s, %s &#x2192; %s" % (path, s + 1, ", unchanged runs collapsed" if collapse else "",
                                                                     BASE[repo], HEAD[repo]), sc))
    return "".join(out)


def prod(repo, path, *subs):
    lines = show(repo, HEAD[repo], path)
    t = next((i + 1 for i, l in enumerate(lines) if l.startswith("mod tests")), 10 ** 9)

    def pred(h):
        st = int(re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", h).group(1))
        return st < t and any(x in h for x in subs)
    return pred


EXTRA = {
    (VT, "src/lib.rs"): [
        hunk_card(VT, "src/lib.rs", "modified", "VoteEngine: late_held, HoldCountOutOfRange, imports", [MOD_T, T_HOLD],
                  "The new per-node count, the new error variant and the chain-types imports it needs.", "The engine&#x2019;s state and error surface.",
                  prod(VT, "src/lib.rs", "late_held: [u8; MAX_NODES],", "HoldCountOutOfRange,", "ApprovalView, BlockView"))],
    (BC, "src/api/step.rs"): [
        hunk_card(BC, "src/api/step.rs", "added", "enum VoteRun", [ADD_T, T_EXIT, T_LOC],
                  "What one engine step came to: ran (its result), a read failed before it (<code>Unread</code>), or an FR72 confirm read failed inside it (<code>Faulted</code>).",
                  "Matched by the commit, the undo and the rewind step.", prod(BC, "src/api/step.rs", "pub(super) enum VoteRun"))],
    (BC, "src/api/mod.rs"): [
        hunk_card(BC, "src/api/mod.rs", "modified", "BlockDerivation.hold_exit / use VoteRun", [MOD_T, T_EXIT],
                  "The derivation carries the exit slot; the module imports the outcome type.", "From <code>derive_block</code> to <code>commit_block</code>.",
                  prod(BC, "src/api/mod.rs", "hold_exit: Option<u32>", "VoteRun"))],
}


def file_cards(repo, path):
    return unit_cards(repo, path) + "".join(EXTRA.get((repo, path), []))


# --------------------------------------------------------------------------- footprint
FPB = json.load(open(FPJ_B, encoding="utf-8"))
FPA = json.load(open(FPJ_A, encoding="utf-8"))
SCHEMES = ("schnorr", "bls-min-sig", "bls-min-pk")
for s in SCHEMES:
    b, a = FPB[s], FPA[s]
    assert b["scheme"] == a["scheme"] == s
    assert a["budget"]["stack_ok"] and a["budget"]["margin"] >= 0, s
assert [FPA[s]["node"]["ram_static"] - FPB[s]["node"]["ram_static"] for s in SCHEMES] == [1000, 264, 216]
assert [FPA[s]["node"]["peak"] - FPB[s]["node"]["peak"] for s in SCHEMES] == [-8, 32, 0]
assert [FPB[s]["budget"]["margin"] for s in SCHEMES] == [20469, 21299, 19677]
assert [FPA[s]["budget"]["margin"] for s in SCHEMES] == [19479, 20995, 19461]
assert [FPA[s]["node"]["flash"] - FPB[s]["node"]["flash"] for s in SCHEMES] == [224, 304, 296]
_PSRC = "\n".join(show(ND, "main", "src/main.rs"))
PROF = {s: int(re.search(r'#\[cfg\(feature = "%s"\)\]\nconst (?:PROFILE_)?MAX_NODES: usize = (\d+);' % s, _PSRC).group(1)) for s in SCHEMES}
assert PROF == {"schnorr": 1000, "bls-min-sig": 258, "bls-min-pk": 211}

FP_ROWS = [
    ("Binary size (node flash)", lambda x: x["node"]["flash"], "lower", ""),
    ("blockchain flash (probe)", lambda x: x["blockchain"]["flash"], "lower", "sub"),
    ("Static RAM (<code>.data + .bss + .uninit</code>)", lambda x: x["node"]["ram_static"], "lower", ""),
    ("blockchain task <code>POOL</code> (<code>chain_pool</code>)", lambda x: x["node"]["chain_pool"], "lower", "sub"),
    ("probe <code>SLOT</code> (the blockchain alone)", lambda x: x["blockchain"]["ram"], "lower", "sub"),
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
    (BC, "src/api/step.rs"): ["pub(super) fn hold_exit_slot(", "pub(super) fn run_vote_step(", "pub(super) enum VoteRun",
                              ".hold_exit_slot(idx, seq, projection.anchor)", "match self.run_vote_step(view, idx, false, derivation.liveness, derivation.hold_exit) {"],
    (BC, "src/api/switch.rs"): ["let hold_exit = self.hold_exit_slot(idx, entry.sequence(), 0)?;", "match self.run_vote_step(&view, idx, true, liveness, hold_exit) {"],
    (BC, "src/api/proposer.rs"): ["let Ok(hold_exit) = self.hold_exit_slot(idx, seq, 0) else {", "match self.run_vote_step(&view, idx, undo, liveness, hold_exit) {",
                                  "if !is_late(engine, n, local) {"],
    (BC, "src/api/evidence.rs"): ["if usize::from(evidence.m()) != m || n != r_eff {", "let expected = (k as usize).min(late_room);"],
    (BC, "src/api/mod.rs"): ["VoteEngineError::NotParameterized | VoteEngineError::HoldCountOutOfRange"],
    (BC, "src/api/chain_config.rs"): ["pub(crate) fn late_hold_length(&self) -> Option<u32> {", "pub(crate) const fn late_hold_length_of(h: u32) -> u32 {"],
    (VT, "src/lib.rs"): ["fn listed(block: &BlockView<'_>, node_id: usize) -> Option<u32> {", "fn held_after(", "fn held_before(", "late_held: [u8; MAX_NODES],"],
    (CF, "src/lib.rs"): [">= (HEADER_SIZE + approval_fixed_size(2 * r - 1, r) + APPROVAL_LATE_ENTRY_SIZE) as u64"],
}
for (_r, _p), _frags in _GL_SRC.items():
    _t = src(_r, _p)
    for _f in _frags:
        assert _f in _t, (_p, _f)


def glance():
    a = lane("A &#xB7; Acceptance", "configuration, once per chain", ["configuration"],
             nd("new", "Check 20 + one entry", "<code>check_evidence_room</code>",
                "block_size_limit >= HEADER_SIZE + approval_fixed_size(2r - 1, r) + 8: room for u's late entry (DEC-345).", "Story 7.7"),
             stk(nd("ok", "Accepted", "an honest evidence always fits <i>u</i>", "r_eff <= r signers over m <= 2r - 1 members: the fixed part is monotone in both."),
                 nd("ev", "Refused", "<code>BoundViolation(BLOCK_SIZE_LIMIT)</code>", "A chain within 8 B of the old floor.")))
    b = lane("B &#xB7; Evidence block", "the builder and the Tier-3 check, one predicate", ["blockchain"],
             nd("new", "Late nodes", "<code>is_late</code> = every rank above the proposer", "DEC-344: u (the top) is entry 0; the n != u exclusion dropped.", "Story 7.7"),
             nd("new", "Builder", "<code>build_evidence_block</code>: <code>min(k, late_room)</code>", "Writes the prefix that fits, u first, values grown at the tip.", "Story 6.6 / 7.7"),
             nd("new", "Tier 3", "<code>judge_evidence</code>: <code>n = r_eff</code>, <code>min(k, late_room)</code>",
                "DEC-347: exactly r_eff signers, refused before the projection and the aggregate; the expected list is all k ranks.", "Story 6.7 / 7.7"),
             stk(nd("ok", "Valid", "the list resets and holds", "Applied by the shared step."),
                 nd("ev", "Invalid", "<code>EvidenceSubgroup</code> / <code>EvidenceLateList</code>", "A padded evidence, or a list without u.")))
    c = lane("C &#xB7; The per-block step", "every driver: FR3 pass, head extension, switch replay", ["blockchain"],
             nd("old", "derive_block", "checks, effects, the s &#x2212; H read", "Story 6.0 / 7.2.", "Story 6.0"),
             nd("new", "Exit slot", "<code>hold_exit_slot(idx, s, anchor)</code>",
                "RAM only: ancestor_at(parent, s - L); an exit only when the cached payload type is 4; none below s = L or below the pass anchor a.", "Story 7.7"),
             nd("new", "commit_block", "<code>run_vote_step(view, idx, false, liveness, exit)</code>",
                "One frame: read the exit block into its own buffer, FR72 reads_hold, then the engine. Replaced three copies.", "Story 7.7"),
             stk(nd("ok", "Ran(Ok)", "credit, seeds, UTXO bits", "The infallible tail."),
                 nd("ev", "Ran(Err)", "evidence &#x2014; except a hold-count or parameter fault", "is_evidence: HoldCountOutOfRange and NotParameterized are local."),
                 nd("loc", "Unread / Faulted", "local; Faulted escalates (DEC-205)", "A failed exit read, a confirm read, or a re-parse failure.")))
    d = lane("D &#xB7; Vote engine, per node", "preflight, then the same computation writing", ["vote"],
             nd("new", "held = count &gt; 0", "the count <b>before</b> this block", "late_held[n]: the evidence blocks among the last L that list n.", "Story 7.7"),
             nd("old", "(1) interest", "av + min(&#x230A;av&#xB7;vi/vs&#x230B;, vs)", "Unchanged.", "Story 3.1"),
             nd("new", "(2) credit", "once if named and not held / FR72-dropped", "!held is tested first: a held node's FR72 predicate is not asked.", "Story 7.2 / 7.7"),
             nd("new", "(3) resets", "creator, victim, equivocator, <b>listed</b>", "reset_by: an evidence block's listed nodes, u first (DEC-344).", "Story 7.7"),
             nd("new", "(4) liveness", "+F unless held / dropped / reset", "DEC-337: no liveness credit while held.", "Story 7.2 / 7.7"),
             nd("new", "count'", "count + listed(s) &#x2212; listed(<i>s</i> &#x2212; L)", "held_after in u16; out of 0..=255 -> HoldCountOutOfRange, nothing written.", "Story 7.7"))
    e = lane("E &#xB7; Inverse and rewind", "the same exit, the exact inverse", ["blockchain", "vote"],
             stk(nd("old", "Switch undo", "<code>undo_active_head</code>", "switch.rs.", "Story 6.3"),
                 nd("old", "Evidence rewind", "<code>vote_projection</code> &#x2192; <code>vote_step</code>", "proposer.rs, DEC-238 / DEC-258.", "Story 6.6 / 6.7")),
             nd("new", "Exit slot", "<code>hold_exit_slot(idx, s, 0)</code>", "The slot the apply used; seed_from 0 (DEC-211, DEC-262).", "Story 7.7"),
             nd("new", "run_vote_step(undo)", "count first, then the credits", "held_before = count + listed(exit) - listed(block); a listed node restores from its listed value.", "Story 7.7"),
             nd("loc", "Any failure", "local, nothing changed", "A failed read: Unread; an engine refusal: Err(()) / false."))
    return '<div class="ag">%s</div>' % (a + b + c + d + e)


# --------------------------------------------------------------------------- worked examples (recomputed with the engine's rules)
VS, VI = 1000, 100
F = -(-VS // VI)
assert F == 10


def grow(av):
    return av + min(av * VI // VS, VS)


class Chain:
    """The vote engine's per-block rules (FR37 steps 1-4, DEC-176 cap, DEC-178 liveness, the late-node reset and hold)."""

    def __init__(self, h, l):
        self.h, self.l = h, l
        self.av, self.held, self.creators, self.blocks = {}, {}, {}, {}

    def apply(self, s, creator, votes=(), victim=None, listed=(), exit_listed=()):
        av, held = self.av, self.held
        cand = self.creators.get(s - self.h) if s >= self.h else None
        new = {}
        nodes = set(av) | set(votes) | {creator} | set(listed) | ({cand} if cand is not None else set()) | ({victim} if victim is not None else set())
        for n in nodes:
            v = grow(av.get(n, 0))
            h = held.get(n, 0) > 0
            if n in votes and not h:
                v += VS
            if n == creator or n == victim or n in listed:
                v = 0
            elif n == cand and not h:
                v += F
            new[n] = v
        for n in set(listed) | set(exit_listed):
            held[n] = held.get(n, 0) + (n in listed) - (n in exit_listed)
            assert 0 <= held[n] <= 255
        self.av = new
        self.creators[s] = creator
        self.blocks[s] = (creator, tuple(votes), victim, tuple(listed))


def ex_hold():
    """late_hold.rs on Story 6.4's chain with W = 16, H = 4 (proposer_chain_h4, run_with_replay, the held test)."""
    c = Chain(4, 4)
    c.apply(0, 0)
    c.apply(1, 0)
    c.apply(2, 0, votes=(0,))               # registrations of nodes 1..5 (vote 0), by node 0
    c.apply(3, 1, votes=(4,))               # a3: node 1 votes 4
    c.apply(4, 4, votes=(1,))               # a4: node 4, three votes for 1 (one credit)
    c.apply(5, 3, votes=(5,))               # a5: node 3 votes 5
    top = max(sorted(c.av), key=lambda n: (c.av[n], -n))
    assert top == 1 and c.av[5] > 0 and c.av.get(2, 0) == 0          # support_chain_on's preconditions
    at_p1 = dict(c.av)
    c.apply(6, 2, votes=(0,), victim=1)     # d@6: proposer 2's deviation, u = 1
    c.apply(7, 2, votes=(1,))               # r@7: the replay votes for u
    assert c.av[1] >= 1000                  # the test: "u credited inside its run"
    assert (at_p1[1], at_p1[5], at_p1[0], c.av[1]) == (1100, 1000, 21, 1010)   # the narrative's figures
    above = sorted((n for n in at_p1 if (at_p1[n], -n) > (at_p1.get(2, 0), -2)), key=lambda n: (-at_p1[n], n))
    assert above == [1, 5, 0], above        # the test: ids [1, 5, 0]
    late = [(n, grow(c.av[n])) for n in above]
    rows = [("d@6", "deviation by 2 (u = 1)", dict(c.av))]
    snap = {"r": dict(c.av)}
    c.apply(8, 2, listed=above)             # e@8
    trace = [(6, "d", "deviation by node 2; <i>u</i> = 1 reset (FR47)"), (7, "r", "replay by node 2, votes for <i>u</i>; liveness F to the creator of #3 (node 1)"),
             (8, "e", "evidence: lists 1, 5, 0 with their values at #7, resets them; holds open")]
    vals = {7: snap["r"], 8: dict(c.av)}
    held8 = dict(c.held)
    for s in range(9, 14):
        exit_listed = above if s == 8 + c.l else ()
        c.apply(s, 3, votes=(1, 5, 4), exit_listed=exit_listed)
        vals[s] = dict(c.av)
        vals[(s, "held")] = dict(c.held)
    for s in range(9, 13):
        assert vals[s][1] == 0 and vals[s][5] == 0
    assert vals[13][1] == 1000 and vals[13][5] == 1000                 # the test's literals
    return late, vals, held8


LATE, HVALS, HELD8 = ex_hold()


def hold_rows():
    out = []
    for s in range(9, 14):
        v, h = HVALS[s], HVALS[(s, "held")]
        held_in = "held" if s <= 12 else "free"
        note = {9: "first held block", 12: "<b>e + L</b>: still held for its credits; after them the exit (block #8, read by its cached type 4) releases",
                13: "credited again"}.get(s, "")
        out.append('<tr><td class="n">#%d</td><td class="m">node 3, votes 1, 5, 4</td><td class="m%s">%s</td><td class="m%s">%s</td><td class="m">%s</td>'
                   '<td class="m">%d / %d / %d</td><td>%s</td></tr>'
                   % (s, " zero" if v[1] == 0 else " new", nb(v[1]), " zero" if v[5] == 0 else " new", nb(v[5]), nb(v[4]), h[1], h[5], h[0], note))
    return "".join(out)


def late_rows():
    return "".join('<tr><td class="n">%d</td><td class="m">%s</td><td class="m">%s</td><td>%s</td></tr>'
                   % (i, n, nb(v), "the originally-top node <i>u</i> (credited inside its run)" if i == 0 else "a late node above the proposer")
                   for i, (n, v) in enumerate(LATE))


# The W6 joiner (window.rs a_window_anchored_pass_holds_a_listed_node_past_a_plus_h): node 3 seeded at #102 with 0.
def joiner(hold):
    v, out = 0, []
    for s in (103, 104, 105):
        held = hold and s <= 101 + 3
        v = grow(v) + (0 if held else VS)
        out.append(v)
    return out


J_HOLD, J_FREE = joiner(True), joiner(False)
assert J_HOLD[-1] == 1000 and J_FREE[-1] == 3310, (J_HOLD, J_FREE)
_W = src(BC, "src/api/tests/window.rs")
assert "assert_eq!(bc.vote_engine.accumulated_vote_of(3), 1000);" in _W and "deviation_sequence: 97," in _W


def joiner_rows():
    names = {103: "votes for 3, held (e + 2)", 104: "votes for 3, held (e + L = 104; the exit releases after it)", 105: "votes for 3, free"}
    return "".join('<tr><td class="n">#%d</td><td>%s</td><td class="m new">%s</td><td class="m old">%s</td></tr>' % (s, names[s], nb(a), nb(b))
                   for s, a, b in zip((103, 104, 105), J_HOLD, J_FREE))


# Check 20 at the floor (DEC-345). Aggregate sizes: Schnorr 34 + 32 n, BLS 50 / 98 constant (PRD FR27); HEADER_SIZE 122 / 106 / 154 (spec check 10).
AGG = {"schnorr": (34, 32), "bls-min-sig": (50, 0), "bls-min-pk": (98, 0)}
HDR = {"schnorr": 122, "bls-min-sig": 106, "bls-min-pk": 154}


def fixed(scheme, m, n):
    c, v = AGG[scheme]
    return 13 + -(-m // 8) + c + v * n + 2


assert [fixed(s, 79, 40) for s in AGG] == [1339, 75, 123]       # PRD FR27 / DEC-251 at required_support 40


def room_rows():
    out = []
    for s in AGG:
        f = fixed(s, 3, 2)
        floor_ = HDR[s] + f + 8
        out.append('<tr><td>%s</td><td class="m">%s</td><td class="m">%s</td><td class="m new">%s</td><td class="m">%d</td><td class="m">%d</td></tr>'
                   % (s, nb(HDR[s]), nb(f), nb(floor_), (floor_ - HDR[s] - f) // 8, (2016 - HDR[s] - f) // 8))
    return "".join(out)


# --------------------------------------------------------------------------- implemented algorithms
_VTS = src(VT, "src/lib.rs")
_av = _VTS[_VTS.index("    fn apply_value_for("):]
_order = ["let held = self.late_held[node_id] > 0;", "let count = Self::held_after(", "Self::apply_growth_to_value(params, self.accumulated_vote[node_id])?;",
          "if Self::credited(block, node_id) && !held && !credit_excluded(node_id as u32) {", "if Self::reset_by(block, node_id) {",
          "if candidate == Some(node_id) && !held && !credit_excluded(node_id as u32) {"]
_pos = [_av.index(k) for k in _order]
assert _pos == sorted(_pos), _pos
_uv = _VTS[_VTS.index("    fn undo_value_for("):]
_order = ["let count = Self::held_before(", "let held = count > 0;", ".or_else(|| listed(block, node_id))", "return Ok((Self::undo_growth_value(params, pre_credit)?, count));",
          "if candidate == Some(node_id) && !held", "if Self::credited(block, node_id) && !held"]
_pos = [_uv.index(k) for k in _order]
assert _pos == sorted(_pos), _pos
_STEP = src(BC, "src/api/step.rs")
_rv = _STEP[_STEP.index("    pub(super) fn run_vote_step("):]
_order = ["let mut buf = [0u8; MAX_BLOCK_SIZE];", "self.read_retained(slot, &mut buf)", "let drop = fact::credit_drop", "if !drop.reads_hold(view, liveness) {",
          "let Ok(block) = BlockView::from_bytes(view.serialized_bytes()) else {", "self.vote_engine.undo_block(block, excluded, liveness, exit)", "if drop.faulted() {"]
_pos = [_rv.index(k) for k in _order]
assert _pos == sorted(_pos), _pos
_EV = src(BC, "src/api/evidence.rs")
_je = _EV[_EV.index("    pub(super) fn judge_evidence("):]
_order = ["if usize::from(evidence.m()) != m || n != r_eff {", "let late_room = late_room(room, m, n).unwrap_or(0);", "let expected = (k as usize).min(late_room);",
          "self.verify_evidence_aggregate("]
_pos = [_je.index(k) for k in _order]
assert _pos == sorted(_pos), _pos


def fn(x):
    return ' <span class="fn">%s</span>' % x




ALGOS = [
    ("A", "Vote engine: apply and undo per node, with the hold count", ["apply_block", "apply_value_for", "held_after", "undo_value_for", "held_before", "listed"],
     ol([("c", "<i>candidate</i> = the liveness candidate if <code>vote_interest &gt; 0</code> and its id &lt; <code>MAX_NODES</code> (no exclusion here)." + fn("liveness_candidate")),
         ("c", "Per node, first as a preflight (compute only), then as the commit writing the vote and the count:<ol>"
               "<li><b>new</b>: <i>held</i> = <code>late_held[n] &gt; 0</code> &#x2014; the count <b>before</b> this block;</li>"
               "<li><b>new</b>: <i>count&#x2032;</i> = count + [block lists n] &#x2212; [exit lists n], in <code>u16</code>; outside 0..=255 &#x2192; <code>HoldCountOutOfRange</code>;</li>"
               "<li>v = av + min(&#x230A;av&#xB7;vi/vs&#x230B;, vs);</li>"
               "<li><b>changed</b>: named by a counted transaction, <b>not held</b> and not FR72-dropped &#x2192; v += vs once;</li>"
               "<li><b>changed</b>: creator, deviation victim, fact equivocator <b>or listed by this evidence block</b> &#x2192; v = 0, return (with <i>count&#x2032;</i>);</li>"
               "<li><b>changed</b>: the candidate, <b>not held</b> and not dropped &#x2192; v += F.</li></ol>" + fn("apply_value_for")),
         ("c", "Undo, per node, preflight then commit:<ol>"
               "<li><b>new</b>: <i>count</i> = count&#x2032; + [exit lists n] &#x2212; [block lists n]; <i>held</i> = count &gt; 0;</li>"
               "<li><b>changed</b>: a snapshot node &#x2014; creator, victim, equivocator, <b>then a listed node</b> &#x2014; is restored from its snapshot&#x2019;s interest pre-image;</li>"
               "<li><b>changed</b>: else &#x2212;F if the candidate (not held, not dropped), &#x2212;vs if credited (not held, not dropped), then the pre-image.</li></ol>" + fn("undo_value_for")),
         ]) + '<span class="bd">Bounds: <code>listed</code> scans the late list per node (MAX_NODES &#xD7; late_count) only for an evidence block or an exit; '
              'every other block costs one payload-type compare per node. +MAX_NODES bytes of state.</span>',
     spec("Story AC4 / AC5", [
         ("m", "&#x201C;after block <i>s</i> is applied, <code>late_held[n]</code> = the evidence blocks <i>o</i> &#x2208; [<i>s</i> &#x2212; L + 1, <i>s</i>] listing <i>n</i>&#x201D;"),
         ("m", "&#x201C;The apply of <i>s</i> reads the pre-apply count for its credits&#x201D;"),
         ("m", "&#x201C;the undo restores each listed node from its listed value &#x2026; through <code>undo_growth_value</code>&#x201D;"),
         ("e", "The precedence of snapshots when one node is several (creator / victim / twin / listed): not specified."),
         ("e", "A duplicate listing: &#x201C;a duplicate counts once&#x201D; (AC4) &#x2014; built as &#x201C;the first entry&#x2019;s value&#x201D;."),
     ])),
    ("B", "The exit slot", ["hold_exit_slot", "late_hold_length", "late_hold_length_of"],
     ol([("n", "L = min(H, 255) from the locked configuration; none &#x2192; no exit."),
         ("n", "<i>s</i> &lt; L, or <i>s</i> &#x2212; L &lt; <code>seed_from</code> &#x2192; no exit."),
         ("n", "slot = <code>ancestor_at(parent, s &#x2212; L)</code> along the block&#x2019;s own ancestry (RAM); not held &#x2192; <code>Err</code> (local)."),
         ("n", "The slot&#x2019;s cached payload type is 4 &#x2192; the exit; otherwise none (no read)."),
         ]) + '<span class="bd">seed_from: the derive passes <code>projection.anchor</code> (<i>a</i> in a window-anchored pass, 0 otherwise); the undo and the rewind 0.</span>',
     spec("Story AC6, DEC-346", [
         ("m", "&#x201C;block <i>s</i> &#x2212; L on the applied block&#x2019;s own ancestry when its cached payload type is 4, else <code>None</code> with no read&#x201D;"),
         ("m", "&#x201C;in a window-anchored FR3 pass when <i>s</i> &#x2212; L &lt; <i>a</i>&#x201D;"),
     ])),
    ("C", "One engine step on every driver", ["run_vote_step", "commit_block", "undo_committed_block", "vote_step_with"],
     ol([("n", "A <code>MAX_BLOCK_SIZE</code> buffer in this frame; the exit slot, if any, read into it (<code>read_retained</code>); a failed read or bad bytes &#x2192; <code>Unread</code>."),
         ("u", "The FR72 credit drop of the block; <code>reads_hold</code> (confirm reads) fails &#x2192; <code>Unread</code>."),
         ("c", "Re-parse the block&#x2019;s bytes (the engine takes it by value); failure &#x2192; <code>Unread</code> (<b>was</b>: the engine silently skipped)."),
         ("c", "apply or undo with (credit drop, liveness, <b>exit</b>)."),
         ("u", "A confirm read failed inside the engine &#x2192; <code>Faulted</code>; else <code>Ran(result)</code>."),
         ("n", "Callers: commit &#x2014; Unread / Ran(Err) invert the derive, Faulted escalates in Ready; undo &#x2014; Err(()), Faulted escalates; rewind &#x2014; false, Faulted escalates."),
         ]),
     spec("Story AC6, D2", [
         ("m", "&#x201C;the commit, the switch undo and the rewind step read it in one <code>#[inline(never)]</code> frame that wraps the engine call, before the engine runs&#x201D;"),
         ("e", "Merging the three FR72 / engine copies into one driver: not asked (panel)."),
     ])),
    ("D", "The evidence block&#x2019;s late list and signer count", ["judge_evidence", "is_late", "build_evidence_block", "check_evidence_room"],
     ol([("c", "Tier 3: <code>m</code> equals the subgroup size and <b>n = r_eff</b> (was n &#x2265; r_eff), else <code>EvidenceSubgroup</code> &#x2014; before the projection and the aggregate."),
         ("u", "late_room = (room &#x2212; fixed(m, n)) / 8."),
         ("c", "At <i>p</i> &#x2212; 1: <i>u</i> heads the order; late = every rank above the proposer (<i>u</i> included); expected = <b>min(k, late_room)</b> (was k &#x2212; 1)."),
         ("u", "Every entry late, strictly descending, exactly L &#x2212; 1 late nodes above the last; values = grown(av) at the tip."),
         ("c", "Builder: the same predicate, bounded insertion in creator order, the prefix that fits."),
         ("c", "Acceptance: <code>block_size_limit &#x2265; HEADER_SIZE + fixed(2r &#x2212; 1, r) + 8</code>."),
         ]),
     spec("Story AC1 / AC2 / AC3", [
         ("m", "&#x201C;The builder writes and Tier 3 expects <code>min(k, late_room)</code> entries&#x201D;"),
         ("m", "&#x201C;Tier 3 refuses an approval evidence whose bitmap population <i>n</i> differs from <code>r_eff</code> &#x2026; with <code>EvidenceSubgroup</code>&#x201D;"),
     ])),
]


def algos_html():
    out = []
    for k, title, cards, steps, sp in ALGOS:
        links = " &#xB7; ".join('<a href="#%s">%s</a>' % (cid(t), esc(t.split(" ")[0].split(":")[0])) for t in cards)
        out.append('<div class="alg"><h4>%s. %s <span class="fn">&#x2192; %s</span></h4><div>%s</div>%s</div>' % (k, title, links, steps, sp))
    return "".join(out)


# --------------------------------------------------------------------------- algorithmic changes nobody decided
_STY = open(STORY, encoding="utf-8").read()
_DW = open(DEFER, encoding="utf-8").read()
assert "`is_evidence` now classes `VoteEngineError::HoldCountOutOfRange` as local" in _STY
assert "**Project Lead, 2026-11-27: (a) — keep it local, registered as DEC-348.**" in _STY
assert "| DEC-348 |" in git(KB, "show", "%s:moonblokz-decision-register.md" % BR)
assert "`exit` is the **last** parameter" in _STY
assert "`a_second_evidence_of_one_deviation_is_a_held_twin` changed fixture" in _DW
_old_commit = "\n".join(show(BC, BASE[BC], "src/api/step.rs"))
assert "if let Ok(Err(e)) = applied {" in _old_commit                   # the old commit skipped the engine on a parse failure
assert "if let Ok(v) = BlockView::from_bytes(view.serialized_bytes()) {" in "\n".join(show(BC, BASE[BC], "src/api/switch.rs"))
_FX = src(BC, "src/api/tests/fixtures.rs")
assert "pub(super) fn support_chain_with<S: StorageTrait>(" in _FX

UNDECIDED = [
    ("A re-parse failure is now <code>Unread</code>",
     "Before: <code>commit_block</code> and <code>undo_committed_block</code> skipped the engine if the block&#x2019;s bytes failed to re-parse and carried on (credit, debit). After: a local failure, nothing changed.",
     "Nobody (a side effect of merging the drivers).", "Keep the silent skip; panic.",
     "Unreachable (the bytes parsed already); the old skip would have committed a block without its vote effects.", "none (unreachable)", ["run_vote_step"]),
    ("Three engine drivers merged into one",
     "Before: the commit, the switch undo and the rewind step each built the credit drop, ran <code>reads_hold</code>, called the engine and checked <code>faulted</code>. After: one <code>run_vote_step</code>; each caller only maps <code>VoteRun</code>.",
     "Nobody &#x2014; AC6 asked for one frame around the engine at all three, not for one function.", "Three copies, each with its own exit read.",
     "None in behaviour; the shared frame is where the second buffer lives (the stack cost is there once).", "the whole suite; B3, B4, B5", ["run_vote_step"]),
    ("<code>exit</code> is the last engine parameter", "The story&#x2019;s D2 wrote <code>apply_block(block, exit, credit_excluded, liveness)</code>; built as <code>(block, credit_excluded, liveness, exit)</code>.",
     "Nobody (recorded in the Completion Notes).", "The story&#x2019;s order.", "None: one caller (<code>run_vote_step</code>).", "compile", ["apply_block"]),
    ("A held node&#x2019;s FR72 predicate is not asked",
     "Before: the credit asked <code>credit_excluded(n)</code> for every credited node. After: <code>!held</code> is tested first, so a held node&#x2019;s confirm read (wide-id builds) is skipped.",
     "Nobody.", "Ask anyway.", "None: a held node gets no credit either way; on wide-id builds one fewer read.", "<code>a_held_node_gets_no_credit_and_no_liveness_credit</code>", ["apply_value_for"]),
    ("Snapshot precedence in the undo",
     "A node that is several snapshot kinds at once restores from the first: creator, then deviation victim / twin equivocator, then a listed value.",
     "Nobody.", "Any other order; refusing the block.",
     "They coincide only in unjudged (trusted) content: Tier 3 keeps the proposer and the listed nodes apart, and an evidence block is normal form.", "none", ["undo_value_for"]),
    ("A duplicate late entry opens one hold",
     "<code>listed</code> returns the first entry naming the node: one reset, one +1, the first value as the snapshot.",
     "AC4 said &#x201C;a duplicate counts once&#x201D;; the first-value choice is the implementation&#x2019;s.", "Count each entry; the last value.",
     "Only trusted content can carry a duplicate (Tier 3 requires a strictly descending list).", "<code>an_evidence_block_resets_its_listed_nodes_and_the_undo_restores_them</code>", ["listed"]),
    ("<code>liveness_target</code> became <code>liveness_candidate</code>",
     "Before: the candidate already excluded a credit-dropped node. After: the candidate is unfiltered; the per-node step tests held and dropped.",
     "Nobody (needed so the hold, a per-node count, joins the exclusion).", "Fold the hold into the closure the caller passes.",
     "None (V2 kills a missing hold test).", "V2", ["liveness_candidate"]),
    ("The held-twin test fixture", "<code>a_second_evidence_of_one_deviation_is_a_held_twin</code> failed under <code>bls-min-sig</code>: its <code>x8</code> creator (node 5) is now reset by the evidence, so <code>x8</code> was worth 0. "
     "The twin branch now gets <code>x8</code> (node 3 voting node 4) and <code>x9</code> (node 4, worth I(1000)).",
     "Nobody &#x2014; a consequence of the reset, recorded in deferred-work.", "Delete the test; accept a scheme-dependent pass.", "The test still pins the hold of a twin evidence; check it keeps its intent.",
     "the test itself", []),
    ("A horizon-4 support chain for the hold tests", "<code>support_chain_with(local, storage, config)</code> lets the tests run Story 6.4&#x2019;s chain at H = 4, so a whole hold fits the 16-slot test storage.",
     "Nobody.", "Grow the test storage (more stack per chain); test at H = 8 past the genesis drops.", "None in production; the liveness half of the hold is then not reachable at blockchain level (deferred-work).",
     "<code>late_hold.rs</code>", []),
]
STORY_SET = [
    ("A hold-count fault is local, not evidence",
     "Project Lead at the code review, decision 1 (a) &#x2192; DEC-348. Found during the dev-story (the engine&#x2019;s doc said &#x201C;never evidence&#x201D;, <code>is_evidence</code> disagreed); "
     "no block&#x2019;s bytes can cause it, only an exit for a hold the node never opened. Before: every <code>ProcessingError::Vote</code> but <code>NotParameterized</code> was evidence (deletion).",
     "<code>a_hold_count_fault_is_not_evidence</code>; KB DEC-348 and PRD Provenance."),
    ("The exit found by the cached payload type", "DEC-346 (D2): no read unless block <i>s</i> &#x2212; L is an evidence block.",
     "B1 survived the first mutation run (a cost-only change); pinned since by <code>the_exit_is_the_evidence_block_l_blocks_back</code>."),
    ("The pass passes <code>projection.anchor</code>", "AC6: no exit below <i>a</i>; the undo and the rewind pass 0 (DEC-211, DEC-262).",
     "B2 (filter off) kills 80 tests: the pass would look for a block below its segment."),
]
CORRECTED = [
    ("D1 &#xB7; how <i>u</i> is held", "Create-story (a): hold <i>u</i> for <i>d</i> + 1 &#x2026; <i>d</i> + L, keyed on its deviation; (d), <i>u</i> in the late list, rejected for &#x201C;needing an open-run exclusion&#x201D;.",
     "Ratified (d), DEC-344: <i>u</i> is the list&#x2019;s first entry; no open-run exclusion is needed (its snapshot makes the reset exact), and only evidence blocks open holds, so no per-block read."),
    ("D4 &#xB7; signer padding", "First write-up: padding empties the list at <code>required_support</code> 40; recommended (a), refuse an empty list.",
     "Corrected: Tier 1 caps n at 50, so padding shrinks 69 &#x2192; 29 entries at the defaults and empties the list only on small-block Schnorr chains. Ratified (c), DEC-347: exactly <code>r_eff</code> signers."),
    ("D3 &#xB7; room for <i>u</i>", "Not in the first story; added when D1 (d) was ratified.", "Ratified, DEC-345: check 20 reserves one late entry."),
]


def nd_html():
    def und(items):
        return "".join(
            '<article class="und"><h4><span class="vp dev">nobody decided</span> %s</h4><dl>'
            '<dt>Before &#x2192; after</dt><dd>%s</dd><dt>Who decided</dt><dd>%s</dd><dt>Alternatives</dt><dd>%s</dd>'
            '<dt>If the choice is wrong</dt><dd>%s</dd><dt>Test</dt><dd>%s</dd><dt>Code</dt><dd>%s</dd></dl></article>'
            % (t, ba, who, alt, cons, test, " &#xB7; ".join('<a href="#%s">%s</a>' % (cid(c), esc(c)) for c in cards) or "test fixtures")
            for t, ba, who, alt, cons, test, cards in items)
    st = "".join('<tr><td><b>%s</b></td><td>%s</td><td>%s</td></tr>' % r for r in STORY_SET)
    cor = "".join('<tr><td><b>%s</b></td><td>%s</td><td>%s</td></tr>' % r for r in CORRECTED)
    return ('<h3 class="ndh">Undecided &#x2014; %d choices the implementation made on its own</h3><div class="unds">%s</div>'
            '<h3 class="ndh">Decided &#x2014; by the story, or by the Project Lead at the code review &#x2014; and how it is pinned</h3><div class="scroll"><table class="ndt"><thead><tr><th>Choice</th><th>Decided by</th>'
            '<th>Evidence</th></tr></thead><tbody>%s</tbody></table></div>'
            '<h3 class="ndh">Proposals the Project Lead corrected (create-story)</h3><div class="scroll"><table class="ndt"><thead><tr><th>About</th><th>Proposed</th>'
            '<th>Corrected to</th></tr></thead><tbody>%s</tbody></table></div>' % (len(UNDECIDED), und(UNDECIDED), st, cor))


# --------------------------------------------------------------------------- API, ACs, tests, mutants
API_ROWS = [
    ("<code>VoteEngine::apply_block(&amp;mut self, block, credit_excluded, liveness, exit: Option&lt;BlockView&gt;)</code>", "changed, public (vote)",
     "New last argument: block <i>s</i> &#x2212; L when it is an evidence block whose hold ends here.", "Story 7.7 (DEC-346)"),
    ("<code>VoteEngine::undo_block(.., exit)</code>", "changed, public (vote)", "The exact inverse with the same exit.", "Story 7.7"),
    ("<code>VoteEngineError::HoldCountOutOfRange</code>", "new variant, public (vote)", "A hold count leaving 0..=255; local in the blockchain.", "Story 7.7"),
    ("<code>VoteEngine.late_held: [u8; MAX_NODES]</code>", "new private state (vote)", "The hold count (DEC-338).", "Story 7.7"),
    ("<code>hold_exit_slot</code>, <code>run_vote_step</code>, <code>VoteRun</code>", "new, <code>pub(super)</code> (blockchain)", "The exit slot; the one engine driver and its outcome.", "Story 7.7"),
    ("<code>late_hold_length</code>, <code>late_hold_length_of</code>", "new, <code>pub(crate)</code> (blockchain)", "L = min(H, 255).", "Story 7.7"),
    ("<code>is_late(engine, n, proposer)</code>", "signature changed, <code>pub(super)</code>", "The <code>u</code> parameter dropped (DEC-344).", "Story 7.7"),
    ("<code>support_chain_with</code>", "new test fixture", "Story 6.4&#x2019;s chain on a given configuration.", "Story 7.7 tests"),
]

AC_ROWS = [
    ("AC1", "<i>u</i> heads the late list", "<code>is_late</code> without <code>n != u</code>; builder and Tier 3 <code>min(k, late_room)</code>; twin cases; fixtures.",
     "<code>is_late</code>, <code>build_evidence_block</code>, <code>judge_evidence</code>",
     "<code>a_wrong_late_list_is_refused</code> (the list without <i>u</i> refused), <code>the_evidence_block_carries_the_approval</code>, <code>the_late_list_is_truncated_to_the_room</code>; B8, B9"),
    ("AC2", "Check 20 reserves <i>u</i>&#x2019;s entry", "+8 B; boundaries at r = 1 / 40 / 50; builder at the floor lists exactly <i>u</i>.", "<code>check_evidence_room</code>",
     "<code>the_block_size_limit_holds_an_evidence_fixed_part_and_one_late_entry</code>; C1. Builder side <b>substituted</b>: <code>the_late_list_is_truncated_to_the_room</code> sets the test seam <code>PAYLOAD_ROOM</code> to check 20&#x2019;s floor formula at r = 2 on a chain whose <code>r_eff</code> = 2 (not a chain configured at the boundary)"),
    ("AC3", "Exactly <code>r_eff</code> signers", "<code>n &#x2260; r_eff</code> &#x2192; <code>EvidenceSubgroup</code> before the aggregate.", "<code>judge_evidence</code>",
     "<code>a_wrong_subgroup_is_refused</code> (padded: all three of m = 3; the aggregate count shows only the control verifies); B7"),
    ("AC4", "The listed reset", "Reset with the step-3 resets; undo from the listed values; ids &#x2265; MAX_NODES ignored; duplicates once.", "<code>listed</code>, <code>reset_by</code>, <code>undo_value_for</code>",
     "vote: <code>an_evidence_block_resets_&#x2026;</code>; blockchain: <code>the_evidence_resets_u_with_its_run_credit_&#x2026;</code>; V5, V6"),
    ("AC5", "The hold", "Openers = evidence blocks; no credit and no liveness credit while held; count invariant; bound; checked.", "<code>apply_value_for</code>, <code>held_after</code>, <code>held_before</code>",
     "vote: five hold tests and the AR-021 pin; blockchain: <code>the_listed_nodes_are_held_for_l_blocks_after_the_evidence</code>; V1&#x2013;V4, V7"),
    ("AC6", "The exit", "Block <i>s</i> &#x2212; L, RAM, read in one frame on every driver; local failures; the pass anchor.", "<code>hold_exit_slot</code>, <code>run_vote_step</code>",
     "<code>undoing_the_exit_block_restores_the_hold</code>, <code>a_rewind_across_the_exit_block_&#x2026;</code>, <code>an_unreadable_exit_block_is_local</code>, <code>the_exit_is_the_evidence_block_&#x2026;</code>; B1&#x2013;B5"),
    ("AC7", "Reset with the projection", "<code>init</code>, <code>new</code>, <code>clear</code>; Miri.", "vote <code>init</code>, <code>clear</code>", "the init / reset / clear tests; Miri <code>init_</code> 2/2 and 6/6"),
    ("AC8", "Joiner exactness, NFR5", "(i) evidence in [a, a + H) holding past a + H; (ii) d &lt; a &#x2264; e; <code>assert_same_state</code>.", "the pass via <code>hold_exit_slot</code>",
     "<b>Partly built</b> (recorded at the code review): <code>a_window_anchored_pass_holds_a_listed_node_past_a_plus_h</code> (both cases at once) asserts the held value 1&#xA0;000 against a hand-computed no-hold 3&#xA0;310 &#x2014; no genesis-anchored node holds the synthetic W6 segment; engine equality and a same-node projection replica in <code>late_hold.rs</code>, not <code>assert_same_state</code>. <b>Not built:</b> a real chain switch across a hold (deferred-work)."),
    ("AC9", "Tests", "The vote, configuration and blockchain lists; <code>H = 256</code>; AR-021 pinned.", "&#x2014;",
     "all but (deferred-work): <code>H = 256</code> end to end (unit <code>late_hold_length_of</code> only); <code>H = 50</code> substituted by the H = 4 chain (the same L = H &lt; 255 branch); the exit read failure per driver (pinned on <code>run_vote_step</code> only &#x2014; with L = H the s &#x2212; H liveness read of the same slot fails first); the blockchain-level liveness skip; the 7.2 D7 rewind case. The fact-block case added at the code review."),
    ("AC10", "Verification", "DEC-342 skip holds; untouched checks; I-46 complete.", "Completion Notes", "the existing suite; KB I-46 built"),
    ("AC11", "Knowledge base", "DEC-344..347, O-049; built statuses and figures; DEC-348 at the code review.", "moonblokz-info #97",
     "listed below; <code>operating-model-built-check.py</code> 0 findings after the story was set done"),
    ("AC12", "Measurements", "Before / after per scheme, same path.", "the two footprint JSONs", "the footprint panel"),
    ("AC13", "Gates", "Tests, clippy, Miri, dep graph, fmt, builds, footprint.", "every touched repository",
     "blockchain 616, vote 78, configuration 72 + 1 + encoder 32 per scheme; clippy 0; Miri; fmt; node builds; footprint exit 0"),
]
AC_SHORT = {"AC1": "u heads the late list", "AC2": "room for u", "AC3": "exactly r_eff signers", "AC4": "the listed reset", "AC5": "the hold",
            "AC6": "the exit", "AC8": "joiner exactness", "AC9": "AR-021 residual pinned"}

TEST_DESC = {
    (VT, "an_evidence_block_resets_its_listed_nodes_and_the_undo_restores_them"):
        ("u at 1000, node 7 at 4000 listed (twice), id 99 ignored: both reset to 0, one hold each; node 9 unlisted grows 300 -> 315; the undo restores every vote and count.", "AC4"),
    (VT, "only_an_evidence_block_opens_a_hold"): ("A deviation block (resets its victim), a normal block and a twin fact block (resets its equivocator, code review) leave every count at 0.", "AC5"),
    (VT, "a_held_node_gets_no_credit_and_no_liveness_credit"):
        ("Node 7 held: a vote and the liveness candidate give 0, and its FR72 predicate is not asked; unheld node 8 gets 1000 + 20.", "AC5"),
    (VT, "the_exit_releases_the_hold_after_its_blocks_credits"):
        ("At e + L the vote for 7 still credits nothing and the count drops to 0; the next block credits 1000; both undos restore exactly.", "AC5"),
    (VT, "overlapping_holds_are_released_one_at_a_time"): ("Two evidence blocks list 7: count 2, then 1, then 0, held throughout; credited after.", "AC5"),
    (VT, "an_unopened_hold_refuses_atomically"): ("An exit for an unopened hold, and an undo of an evidence whose hold is not open: HoldCountOutOfRange, nothing changed.", "AC5"),
    (VT, "a_held_node_still_heads_an_all_zero_order"): ("All votes 0, node 0 held: it still heads the creator order (AR-021's accepted residual).", "AC9"),
    (BC, "the_evidence_resets_u_with_its_run_credit_and_the_undo_restores_it"):
        ("H = 4: u credited inside its run (r@7) is listed first with its grown value, reset by e@8; the undo of e equals the proposer's engine and a replica's projection.", "AC4"),
    (BC, "the_listed_nodes_are_held_for_l_blocks_after_the_evidence"):
        ("Votes for 1, 5 (listed) and 4 at 9..13: 1 and 5 stay 0 through 12 and gain 1000 at 13; 4 grows; two nodes agree.", "AC5"),
    (BC, "undoing_the_exit_block_restores_the_hold"): ("Undo of 12 (the exit) equals a replica at 11 (held again); undo of 11 equals the votes at 10.", "AC6"),
    (BC, "a_rewind_across_the_exit_block_reproduces_the_live_engine"):
        ("A second run d2@11 / r2@12 inside e@8's hold: the evidence rewind undoes 12 and 11; the late values equal the live ones; node #0 accepts it.", "AC6"),
    (BC, "an_unreadable_exit_block_is_local"): ("An exit slot whose read fails: run_vote_step answers Unread and the votes are unchanged.", "AC6"),
    (BC, "the_exit_is_the_evidence_block_l_blocks_back"): ("hold_exit_slot: e at s = 12; none for the replay at 11, below the anchor, and below s = L.", "AC6"),
    (BC, "the_hold_length_is_capped_at_255"): ("late_hold_length_of: 3, 50, 255 unchanged; 256 and u32::MAX -> 255.", "AC9"),
    (BC, "a_hold_count_fault_is_not_evidence"): ("is_evidence: HoldCountOutOfRange false, AccumulatedVoteOverflow true.", "AC5"),
    (BC, "a_window_anchored_pass_holds_a_listed_node_past_a_plus_h"):
        ("W6, a = 99, e@101 (deviation 97 below a) lists node 3; seeded at 102; held through 104; 1000 at 105 (3310 without the hold).", "AC8"),
}

MUTANTS = [
    ("V1", "Credit to a held node", "no step-2 credit while held (AC5)"), ("V2", "Liveness credit to a held node", "no liveness credit while held"),
    ("V3", "The exit ignored on apply", "the release (DEC-346)"), ("V4", "The undo count not inverted", "the exact inverse"),
    ("V5", "The evidence does not reset", "the listed reset (AC4)"), ("V6", "The undo ignores the listed snapshot", "the exact inverse (AC4)"),
    ("V7", "Credits read the post-apply count", "the count invariant"), ("B1", "An exit for any block type", "the cached-type read saving (killed after a new test)"),
    ("B2", "No seed_from filter", "the pass anchor (80 tests failed)"), ("B3", "The commit passes no exit", "the release on the head path"),
    ("B4", "The rewind passes no exit", "the rewind reproduces the engine"), ("B5", "The switch undo passes no exit", "the undo of the exit"),
    ("B6", "L uncapped", "L = min(H, 255) (killed after the pattern fix)"), ("B7", "A padded evidence accepted", "exactly r_eff (DEC-347)"),
    ("B8", "Tier 3 expects k &#x2212; 1", "u in the list (DEC-344)"), ("B9", "<i>u</i> excluded again", "u in the list"),
    ("C1", "Check 20 without the entry", "room for u (DEC-345)"),
]
MUT_ROWS = "".join('<tr><td class="mono">%s</td><td>%s</td><td>%s</td><td class="ok">killed</td></tr>' % m for m in MUTANTS)


# --------------------------------------------------------------------------- code-review findings
_RF = _STY[_STY.index("### Review Findings"):_STY.index("## Dev Notes")]
_ITEMS = re.findall(r"^- \[x\] \[Review\]\[(Decision|Patch|Defer)\] (.+)$", _RF, flags=re.M)
assert [k for k, _ in _ITEMS].count("Decision") == 1 and [k for k, _ in _ITEMS].count("Patch") == 10 \
    and [k for k, _ in _ITEMS].count("Defer") == 2, _ITEMS
REV_C = {r: git(r, "log", "--format=%h", "-1", "--grep=Story 7.7 review", BR).strip() for r in (VT, BC)}
REV_KB = git(KB, "log", "--format=%h", "-1", "--grep=code review", BR).strip()
assert REV_C[VT] and REV_C[BC] and REV_KB, (REV_C, REV_KB)


def _md(s):
    s = esc(s)
    s = re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", s)
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", s)


def _patch_where(text):
    if "moonblokz-vote" in text:
        return "applied &#x2014; vote <code>%s</code>" % REV_C[VT]
    if "moonblokz-blockchain" in text:
        return "applied &#x2014; blockchain <code>%s</code>" % REV_C[BC]
    if "moonblokz-info" in text:
        return "applied &#x2014; KB <code>%s</code>" % REV_KB
    return "applied &#x2014; the story&#x2019;s Completion Notes and deferred-work"


def review_rows():
    out = []
    for kind, text in _ITEMS:
        if kind == "Decision":
            res = "<b>(a)</b> &#x2014; kept local and registered as DEC-348 (Project Lead); pinned by <code>a_hold_count_fault_is_not_evidence</code>"
            pill = '<span class="vp int">decision</span>'
        elif kind == "Patch":
            res = _patch_where(text)
            pill = '<span class="vp as">patch</span>'
        else:
            body, _, why = text.partition(" — deferred:")
            text, res = body, "deferred &#x2014;" + _md(why)
            pill = '<span class="vp def">defer</span>'
        out.append('<tr><td>%s</td><td>%s</td><td>%s</td></tr>' % (pill, _md(text), res))
    return "".join(out)


DISMISSED = [
    ("blind + edge", "Holds opened before a window-anchored pass&#x2019;s anchor <i>a</i> are lost, so a joiner credits nodes a full node holds.",
     "Such a hold ends by <i>a</i> + H &#x2212; 1 at the latest, and a node&#x2019;s vote is authoritative only from its seed at or after <i>a</i> + H (DEC-177), which overwrites it; a node registered inside the segment cannot have been listed below <i>a</i>."),
    ("blind + edge", "The apply passes the pass anchor, the undo and the rewind pass 0: they could disagree on the exit.",
     "The undo and the rewind never reach an exit below <i>a</i>: Ready runs at s &#x2265; <i>a</i> + W + H &#x2212; 1, the switch bound keeps A &#x2265; <i>a</i> + H (DEC-211), and the rewind runs only where p &#x2212; W &#x2265; <i>a</i>, checked in code (DEC-262)."),
    ("blind", "L = 0 when H = 0 makes the exit the block itself.", "Impossible: configuration check 21 requires H &#x2265; 3."),
    ("blind", "The <code>IntegrityFailure</code> match arm is dead (same result as the next).", "Kept on purpose: DEC-320 keeps that error distinct at every read site until O-026&#x2019;s ruling (7.1 / 7.2 precedent)."),
    ("blind + edge", "A re-parse failure is reported as <code>StorageRead</code> / merged into <code>Unread</code>.", "Unreachable (the bytes parsed already); local either way, recorded in the Completion Notes."),
    ("edge", "An exit evidence block whose payload does not frame never releases its hold.", "Symmetric: the same block, applied as the evidence, opened no hold either; Tier 1 refuses an unframed type-4 payload."),
    ("blind", "<code>listed()</code> tolerates malformed lists and duplicates.", "Tier 1 frames the list and Tier 3 requires the exact, strictly descending prefix; only trusted content reaches the engine unjudged."),
    ("blind", "The listed snapshot values are trusted by the undo.", "Tier 3 checks each listed value where exact; trusted content is never undone (the pass does not undo)."),
    ("blind + edge", "Snapshot precedence: a creator also listed restores from its creator snapshot.", "Tier 3: the proposer is never late (it does not rank above itself) and the evidence block&#x2019;s creator is the run&#x2019;s (RunCreator)."),
    ("blind", "The engine trusts the caller&#x2019;s <code>exit</code>.", "By design, as it trusts <code>liveness</code> (DEC-346); a wrong exit surfaces as <code>HoldCountOutOfRange</code> or in the tests."),
    ("blind", "<code>n &#x2260; r_eff</code> tightens consensus under the <code>EvidenceSubgroup</code> reason.", "Ratified (DEC-347, AC3); no chain exists yet."),
    ("blind", "A second <code>MAX_BLOCK_SIZE</code> buffer in the proposer path.", "Ratified (DEC-346) and measured: the node peak moves &#x2212;8 / +32 / 0&#xA0;B."),
    ("blind", "<code>credit_excluded</code> is now asked later / for fewer nodes.", "<code>reads_hold</code> pre-reads a superset (every vote target and the candidate); the doc&#x2019;s &#x201C;asked only about&#x201D; still holds."),
    ("blind", "<code>#[allow(clippy::too_many_arguments)]</code> on <code>undo_value_for</code>.", "Precedent in the blockchain crate (three sites); the arguments are one call&#x2019;s constant inputs."),
    ("auditor", "<code>operating-model-built-check.py</code> ran before the story was set done.", "Procedural: re-run after done &#x2014; it then found one stale row (&#xA7;7.2 step 3), fixed in KB <code>2acb54d</code>; 0 findings since."),
]
assert len(DISMISSED) == 15
assert "2acb54d" == git(KB, "log", "--format=%h", "-1", BR).strip()

# --------------------------------------------------------------------------- files, tests
def ns(repo, path):
    a, d = next((x, y) for x, y, p in NS[repo] if p == path)
    return "+%d &#x2212;%d" % (a, d)


FILES = [
    ("f-vote", VT, "src/lib.rs", "vote src/lib.rs", "The engine: the listed reset, the hold count, the exit parameter."),
    ("f-step", BC, "src/api/step.rs", "blockchain src/api/step.rs", "The exit slot, the one engine driver and its outcome."),
    ("f-sw", BC, "src/api/switch.rs", "blockchain src/api/switch.rs", "The inverse: the exit slot, the driver."),
    ("f-prop", BC, "src/api/proposer.rs", "blockchain src/api/proposer.rs", "The rewind step and the builder&#x2019;s late list."),
    ("f-ev", BC, "src/api/evidence.rs", "blockchain src/api/evidence.rs", "The late predicate and the Tier-3 list and signer count."),
    ("f-cc", BC, "src/api/chain_config.rs", "blockchain src/api/chain_config.rs", "L = min(H, 255)."),
    ("f-mod", BC, "src/api/mod.rs", "blockchain src/api/mod.rs", "The derivation&#x2019;s exit slot and the local hold-count fault."),
    ("f-cfg", CF, "src/lib.rs", "configuration src/lib.rs", "Check 20 with one late entry."),
]
_prodfiles = {(r, p) for _, r, p, _, _ in FILES}
for _r in REPOS:
    for _, _, _p in SRC[_r]:
        assert (_r, _p) in _prodfiles or "/tests/" in _p or _p.endswith("tests.rs"), _p


def files_html():
    return "".join('<section class="filesec" id="%s"><div class="fh"><h3>%s</h3><span class="badge">%s</span><p>%s</p></div>%s</section>'
                   % (fid, title, ns(repo, path), role, file_cards(repo, path)) for fid, repo, path, title, role in FILES)


def test_rows():
    out = []
    files = [(VT, "src/lib.rs"), (BC, "src/api/tests/late_hold.rs"), (BC, "src/api/tests/window.rs")]
    for repo, path in files:
        old = tests_of(show(repo, BASE[repo], path))
        for name in tests_of(show(repo, HEAD[repo], path)):
            if name in old:
                continue
            d, ac = TEST_DESC[(repo, name)]
            out.append('<tr><td class="mono">%s</td><td class="mono">%s %s</td><td>%s</td><td>%s</td></tr>'
                       % (name, SHORTN[repo], path.replace("src/", ""), esc(d), "%s (%s)" % (AC_SHORT[ac], ac)))
    assert len(out) == len(TEST_DESC), (len(out), len(TEST_DESC))
    return "".join(out)


TESTFILE_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>'
                        % (SHORTN[r], p, a, d) for r in REPOS for a, d, p in SRC[r] if "/tests/" in p or p.endswith("tests.rs"))
KB_ROWS = "".join('<tr><td>#97</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (p, a, d) for a, d, p in NS_KB)
COMMIT_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td>%s</td></tr>' % (r, h, esc(s)) for r, (h, s) in COMMITS + KB_COMMITS)
SIDE_FILES = "".join('<li><a href="#%s">%s</a></li>' % (fid, t) for fid, _, _, t, _ in FILES)
RANGES = " &#xB7; ".join("%s %s &#x2192; %s (PR %s)" % (SHORTN[r], BASE[r], HEAD[r], PR[r]) for r in REPOS)
seg = lambda k: 100.0 * B[k] / B["tot"]


PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 7.7 review</title>
__CSS__
</head><body>
<div id="tip"></div>
<div class="layout">
<aside>
  <div class="side-h">Story 7.7</div>
  <ul>
    <li><a href="#top">Overview</a></li>
    <li><a href="#footprint">Node footprint</a></li>
    <li><a href="#glance">At a glance</a></li>
    <li><a href="#undecided">Changes nobody decided</a></li>
    <li><a href="#algos">Implemented algorithms</a></li>
    <li><a href="#api">API surface</a></li>
    <li><a href="#acs">AC &#x2194; code &#x2194; test</a></li>
    <li><a href="#review">Code-review findings</a></li>
    <li><a href="#examples">Worked examples</a></li>
  </ul>
  <div class="side-h">Files</div>
  <ul>__SIDEFILES__<li><a href="#f-other">tests, knowledge base</a></li></ul>
  <div class="side-h">Closing</div>
  <ul>
    <li><a href="#tests">Tests and mutants</a></li>
    <li><a href="#checklist">Checklist</a></li>
  </ul>
</aside>
<main>
  <section id="top">
    <p class="kicker">configuration &#xB7; vote &#xB7; blockchain &#xB7; FR27, FR37 &#xB7; DEC-184, DEC-337, DEC-338, DEC-344..347</p>
    <h1>Story 7.7 &#x2014; Late-node penalty: reset and hold at zero</h1>
    <p class="dim" style="margin-top:6px">Status: <b>done</b> &#x2014; code review 2026-11-27: 1 decision (DEC-348), 10 patches applied, 2 deferred, 15 dismissed (<a href="#review">findings</a>). Every create-story decision ratified: D1 (d) <i>u</i> heads the late list
      (DEC-344), D2 (a) the exit block as a second <code>BlockView</code> (DEC-346), D3 check 20 reserves <i>u</i>&#x2019;s entry (DEC-345), D4 (c) exactly <code>r_eff</code>
      signers (DEC-347). Draft PRs: configuration #14, vote #13, blockchain #48, KB #97. An approval evidence block now resets every node it lists &#x2014; the
      originally-top node first &#x2014; and holds them at 0 (no vote credit, no liveness credit) for L = min(H, 255) blocks, on the FR3 pass, the head extension, the
      switch walk and the evidence rewind alike.</p>
    <p class="dim mono" style="margin-top:4px">__RANGES__ &#xB7; KB PR #97</p>
    <div class="stats">
      <div class="stat"><span class="k">source files</span><span class="v">__NFILES__</span><span class="n">3 code repositories (13 + 1 + 2); no manifest touched</span></div>
      <div class="stat"><span class="k">lines (source)</span><span class="v">+__ADD__ / &#x2212;__DEL__</span><span class="n">__LOGIC__ production logic</span></div>
      <div class="stat"><span class="k">tests</span><span class="v">+__NEWT__</span><span class="n">blockchain __BC0__ &#x2192; __BC1__, vote __VT0__ &#x2192; __VT1__, configuration __CF0__ &#x2192; __CF1__ (one test renamed); runs 616 / 78 / 72 + 1 + encoder 32 per scheme</span></div>
      <div class="stat"><span class="k">clippy</span><span class="v">0</span><span class="n">new warnings, <code>-D warnings</code>, all three schemes; Miri <code>init_</code> 6/6 and 2/2</span></div>
      <div class="stat"><span class="k">new unsafe blocks</span><span class="v">0</span><span class="n">the engine&#x2019;s <code>init</code> zeroes the new array inside its existing block</span></div>
      <div class="stat"><span class="k">static RAM</span><span class="v">+1&#xA0;000</span><span class="n">B (schnorr; +264 / +216 BLS): the <code>u8</code> hold count; margins 19&#xA0;479 / 20&#xA0;995 / 19&#xA0;461&#xA0;B</span></div>
      <div class="stat"><span class="k">code review</span><span class="v">__NREV__</span><span class="n">findings kept: 1 decision (DEC-348), 10 patches applied, 2 deferred; 15 dismissed</span></div>
      <div class="stat"><span class="k">mutants</span><span class="v">17 / 17</span><span class="n">killed (B1 after a new test; B6 after a pattern fix)</span></div>
    </div>
    <div class="budget">
      <div class="bar"><div class="seg add" style="width:__S_CODE__%"></div><div class="seg doc" style="width:__S_DOC__%"></div>
        <div class="seg" style="width:__S_TEST__%;background:var(--muted)"></div><div class="seg misc" style="width:__S_MISC__%"></div></div>
      <div class="legend"><span class="lg"><i class="add"></i>production logic __B_CODE__</span>
        <span class="lg"><i class="doc"></i>doc-comments __B_DOC__</span>
        <span class="lg"><i style="background:var(--muted)"></i>test code __B_TEST__</span>
        <span class="lg"><i class="misc"></i>comments / blank / attributes __B_MISC__</span></div>
      <p class="note">Added Rust lines over the three repositories (a line inside a file&#x2019;s <code>mod tests</code> or a test file counts as test code). Only the
        production-logic slice is rendered as diffs below; long doc-comments collapse behind a marker (hover it), long functions collapse their unchanged runs.</p>
    </div>
    <div class="callout"><b>Reading order that works.</b> <i>What does 7.7 do, and where?</i> Figure 1 (at a glance), five lanes. <i>Was the task understood?</i> The
      __NUND__ choices nobody decided &#x2014; start with the first two: the re-parse failure now local, and the three engine drivers merged into one (the hold-count
      fault classified local, found during the dev-story, is decided since the code review: DEC-348). <i>What did the review find?</i> The code-review panel. <i>Which algorithms run now?</i> Procedures A&#x2013;D. <i>How does it work on real
      values?</i> Example 1 (the H = 4 chain: <i>u</i> credited in its run, listed first, held 9&#x2013;12, released after 12), Example 2 (a window-anchored joiner past
      <i>a</i> + H), Example 3 (check 20 at the floor). Then the code cards, starting with <code>listed</code>, <code>apply_value_for</code>, <code>run_vote_step</code>
      and <code>judge_evidence</code>.</div>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose">The node&#x2019;s own ELF, <code>footprint.py --scheme S --json</code> in the same checkout path: <i>before</i> on <code>main</code>, <i>after</i> on the
      final branches (re-measured after the <code>is_evidence</code> fix: only flash moved, &#x2212;4&#xA0;B; the code-review patches touched tests and one comment only,
      so the figures stand). Bytes; from <code>story-7-7-review.base.footprint.json</code>
      and <code>story-7-7-review.footprint.json</code>. Static RAM grows by the hold count, <code>MAX_NODES</code> bytes (aligned: +1&#xA0;000 / +264 / +216). The
      second block buffer around the engine (D2&#x2019;s bounded worst case, +2&#xA0;016&#xA0;B) is not on the deepest path: the node peak moves &#x2212;8 / +32 / 0&#xA0;B.
      Change tinted by effect: <span style="color:var(--warn)">worse</span> / <span style="color:var(--ok)">better</span>.</p>
    <div class="scroll"><table class="fp"><thead>
      <tr><th></th><th class="num grp" colspan="3">schnorr</th><th class="num grp" colspan="3">bls-min-sig</th><th class="num grp" colspan="3">bls-min-pk</th></tr>
      <tr><th>Metric</th>__FPSUB__</tr></thead><tbody>__FOOTPRINT__</tbody></table></div>
  </section>

  <section class="b" id="glance">
    <h2>At a glance</h2>
    <div class="dia">
      <div class="dia-h">Figure 1 &#x2014; what Story 7.7 does, and where</div>
      <div class="strip-legend"><span><i class="g-new"></i>new or changed in 7.7</span><span><i class="g-old"></i>existing (the story that built it)</span>
        <span><i class="g-ok"></i>accepted / applied</span><span><i class="g-ev"></i>refused as evidence</span><span><i class="g-loc"></i>local failure</span></div>
      __GLANCE__
      <p class="dia-c"><b>A.</b> Chain acceptance guarantees an honest evidence room for <i>u</i>. <b>B.</b> The builder and Tier 3 list every rank above the proposer,
        <i>u</i> first, and Tier 3 accepts exactly <code>r_eff</code> signers. <b>C.</b> The per-block step finds the hold&#x2019;s exit (block <i>s</i> &#x2212; L) in RAM and
        runs the engine through one driver that reads it first. <b>D.</b> The engine computes each node on its own: the credits read the count before the block, an
        evidence block resets its listed nodes, the count moves by the block and the exit. <b>E.</b> The switch undo and the evidence rewind pass the same exit and run
        the exact inverse. Hover any box for its function and rule.</p>
    </div>
  </section>

  <section class="b" id="undecided">
    <h2>Algorithmic changes nobody decided</h2>
    <p class="prose">Was the task understood? The choices about how the algorithms work that no decision, requirement or the story fixed &#x2014; read from the code at the branch
      heads (the generator asserts the lines it cites): before &#x2192; after, who decided, the alternatives, the consequence if wrong, the pinning test.</p>
    __UNDECIDED__
  </section>

  <section class="b" id="algos">
    <h2>Implemented algorithms</h2>
    <p class="prose">The procedures the code now runs, in its order (the generator asserts the order of the key lines). Each step is marked
      <span class="nm n">new</span><span class="nm c">changed</span><span class="nm u">unchanged</span> against <code>main</code>; on the right, the story&#x2019;s own sentences.</p>
    __ALGOS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <div class="scroll"><table><thead><tr><th>Item</th><th>State</th><th>What it does</th><th>Built by</th></tr></thead><tbody>__API__</tbody></table></div>
  </section>

  <section class="b" id="acs">
    <h2>AC &#x2194; code &#x2194; test</h2>
    <div class="scroll"><table><thead><tr><th>Acceptance criterion</th><th>Requires</th><th>Where</th><th>Covered by</th></tr></thead><tbody>__ACS__</tbody></table></div>
  </section>

  <section class="b" id="review">
    <h2>Code-review findings</h2>
    <p class="prose">Code review on 2026-11-27, three layers without the conversation&#x2019;s context: the Blind Hunter (diff only) and the Edge Case Hunter (diff plus
      read access) on Sonnet over the production diff, the Acceptance Auditor on Opus over the whole diff with the story and the KB diff (full mode). After merging
      duplicates: 1 decision, 10 patches, 2 deferred, 15 dismissed. The findings that stay are read from the story&#x2019;s <code>Review Findings</code>; the dismissed
      ones are the triage&#x2019;s. The reviewers found no consensus bug in the mechanism; most patches record test coverage the Completion Notes had overstated.</p>
    <div class="scroll"><table><thead><tr><th>Kind</th><th>Finding</th><th>Resolution</th></tr></thead><tbody>__REVIEW__</tbody></table></div>
    <p class="step">Dismissed (__NDISM__)</p>
    <div class="scroll"><table><thead><tr><th>Raised by</th><th>Finding</th><th>Why dismissed</th></tr></thead><tbody>__DISMISSED__</tbody></table></div>
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <div class="dia">
      <div class="dia-h">Example 1 &#x2014; the H = 4 chain: <i>u</i> credited in its run, listed first, held 9&#x2013;12, released after 12</div>
      <p class="step" style="margin-top:4px">The evidence <code>e@8</code>&#x2019;s late list (values at its parent <code>r@7</code>, after the interest step)</p>
      <div class="scroll"><table class="vt" style="min-width:560px"><thead><tr><th>Entry</th><th>Node</th><th class="num">Listed value</th><th></th></tr></thead><tbody>__LATE__</tbody></table></div>
      <p class="dia-c"><code>late_hold.rs</code>, <code>run_with_replay</code> on Story 6.4&#x2019;s chain at W = 16, H = 4 (<code>proposer_chain_h4</code>; the blockchain suite&#x2019;s
        <code>vote_interest</code> 100, so the interest is 10&#xA0;% and F = 10). At <i>p</i> &#x2212; 1 = #5 the votes are node 1: 1&#xA0;100, node 5: 1&#xA0;000, node 0: 21; the
        proposer (node 2) is at 0, so the ranks above it are 1, 5, 0. <i>u</i> = 1 is reset by <code>d@6</code> and credited 1&#xA0;000 by the replay <code>r@7</code> plus
        F = 10 (it created #3 = 7 &#x2212; H): 1&#xA0;010, listed as I(1&#xA0;010) = 1&#xA0;111 &#x2014; the value the undo of <code>e</code> restores. The other values are computed here
        with the same rules (the tests pin the list&#x2019;s order and <i>u</i>&#x2019;s value).</p>
      <p class="step">The hold: blocks 9&#x2013;13, each by node 3 voting for 1, 5 and 4 (<code>the_listed_nodes_are_held_for_l_blocks_after_the_evidence</code>)</p>
      <div class="scroll"><table class="vt"><thead><tr><th>Block</th><th>Content</th><th class="num">node 1 (<i>u</i>)</th><th class="num">node 5</th><th class="num">node 4 (control)</th>
        <th>count 1 / 5 / 0 after</th><th></th></tr></thead><tbody>__HOLD__</tbody></table></div>
      <p class="dia-c">The hold covers <code>e</code> + 1 &#x2026; <code>e</code> + L = 9&#x2026;12. Each block&#x2019;s credits read the count before it; block 12&#x2019;s exit is block
        12 &#x2212; L = 8, an evidence block by its cached payload type, read in <code>run_vote_step</code>&#x2019;s frame; after 12&#x2019;s credits the counts drop to 0, and 13
        credits 1&#xA0;000 (the test&#x2019;s literal). Undoing 12 first restores the counts (+1 for the exit, 0 for the block), then undoes its credits against &#x201C;held&#x201D;
        &#x2014; equal to a replica stopped at 11 (<code>undoing_the_exit_block_restores_the_hold</code>).</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 2 &#x2014; a window-anchored joiner holds past <i>a</i> + H (W6: W = 6, H = L = 3)</div>
      <div class="scroll"><table class="vt" style="min-width:600px"><thead><tr><th>Block</th><th>Content</th><th class="num">node 3, with the hold</th><th class="num">without it</th></tr></thead>
        <tbody>__JOINER__</tbody></table></div>
      <p class="dia-c"><code>a_window_anchored_pass_holds_a_listed_node_past_a_plus_h</code>: the segment starts at <i>a</i> = 99; <code>e@101</code> lists node 3 and names a
        deviation at 97, below the segment (<i>d</i> &lt; <i>a</i> &#x2264; <i>e</i>) &#x2014; the joiner learns the held node from the list alone (DEC-344). Node 3 is seeded at
        #102 = <i>a</i> + H with 0; #103 and #104 are inside the hold, #104 is <i>e</i> + L and its exit releases the hold. With the hold: 0, 0, 1&#xA0;000 (the test&#x2019;s literal); a pass
        without it would end at 3&#xA0;310 (1&#xA0;000 &#x2192; I(1&#xA0;000) + 1&#xA0;000 = 2&#xA0;100 &#x2192; I(2&#xA0;100) + 1&#xA0;000 = 3&#xA0;310).</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 3 &#x2014; configuration check 20 at its floor for <code>required_support</code> = 2 (m = 3, r_eff = 2)</div>
      <div class="scroll"><table class="vt" style="min-width:640px"><thead><tr><th>Scheme</th><th class="num">HEADER_SIZE</th><th class="num">fixed(3, 2)</th><th class="num">floor (B)</th>
        <th class="num">late entries at the floor</th><th class="num">at 2&#xA0;016&#xA0;B</th></tr></thead><tbody>__ROOM__</tbody></table></div>
      <p class="dia-c">fixed(m, n) = 13 + &#x2308;m/8&#x2309; + the aggregate (Schnorr 34 + 32&#xB7;n; BLS 50 / 98 constant) + 2; asserted here against the PRD&#x2019;s 1&#xA0;339 / 75 / 123&#xA0;B at
        <code>required_support</code> 40. At the floor an honest evidence (exactly <code>r_eff</code> &#x2264; r signers, m &#x2264; 2r &#x2212; 1) fits exactly one late entry &#x2014;
        <i>u</i>&#x2019;s. The fixture&#x2019;s m = 3, r_eff = 2 subgroup is that case: <code>the_late_list_is_truncated_to_the_room</code> builds it with a one-entry room and the
        list is <i>u</i> alone. Header and aggregate sizes are the PRD&#x2019;s and the specification&#x2019;s, not read from the crypto crate.</p>
    </div>
  </section>

  <section class="b" id="files">
    <h2>Per-file changes</h2>
    __FILES__
    <section class="filesec" id="f-other"><div class="fh"><h3>Tests and knowledge base</h3><p>Listed, not diffed.</p></div>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Test file</th><th class="num">Lines</th></tr></thead><tbody>__TESTFILES__</tbody></table></div>
      <p class="prose" style="margin-top:10px">Beyond the new tests: the vote crate&#x2019;s init / reset / clear tests destructure <code>late_held</code>; every engine call in the
        tests passes <code>None</code> as the exit; <code>a_wrong_subgroup_is_refused</code> adds the padded case; <code>a_wrong_late_list_is_refused</code> expects three
        entries and refuses the list without <i>u</i>; <code>the_late_list_is_truncated_to_the_room</code> pins the floor case; <code>the_evidence_block_carries_the_approval</code>
        expects <i>u</i> first; <code>a_second_evidence_of_one_deviation_is_a_held_twin</code> gets <code>x8</code> / <code>x9</code> (panel); <code>evidence_block</code> is
        <code>pub(super)</code>; <code>support_chain_with</code> splits <code>support_chain_on</code>.</p>
      <div class="scroll"><table><thead><tr><th>PR</th><th>File</th><th class="num">Lines</th></tr></thead><tbody>__KBROWS__</tbody></table></div>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Commit</th><th>Subject</th></tr></thead><tbody>__COMMITS__</tbody></table></div>
    </section>
  </section>

  <section class="b" id="tests">
    <h2>Tests and mutants</h2>
    <p class="prose">Static <code>#[test]</code> counts: blockchain __BC0__ &#x2192; __BC1__, vote __VT0__ &#x2192; __VT1__, configuration __CF0__ &#x2192; __CF1__. Every added test:</p>
    <div class="scroll"><table><thead><tr><th>Test</th><th>File</th><th>Asserts</th><th>Covers</th></tr></thead><tbody>__TESTROWS__</tbody></table></div>
    <p class="prose" style="margin-top:12px">The mutation pass (sources backed up, restored with a fresh mtime and byte-compared; <code>cargo test</code> parsed without
      <code>-q</code>, schnorr): 17 mutants, all killed. B1 survived the first run as a cost-only mutant (an exit for any block type lists nobody) and is killed by
      <code>the_exit_is_the_evidence_block_l_blocks_back</code>; B6&#x2019;s first pattern did not match after <code>cargo fmt</code> and was re-run.</p>
    <div class="scroll"><table><thead><tr><th>Mutant</th><th>Change</th><th>What it guards</th><th>Result</th></tr></thead><tbody>__MUTROWS__</tbody></table></div>
  </section>

  <section class="b" id="checklist">
    <h2>Reviewer checklist</h2>
    <ol class="checklist">
      <li><label><input type="checkbox"><span><code>apply_value_for</code>: the credits read the count <b>before</b> the block (<code>held</code>), the new count is separate; the undo restores the
        count first. The off-by-one would show at <i>e</i> + L / <i>e</i> + L + 1.</span></label></li>
      <li><label><input type="checkbox"><span><code>is_evidence</code>: <code>HoldCountOutOfRange</code> local &#x2014; ratified at the code review (DEC-348); check no other engine error needs the same.</span></label></li>
      <li><label><input type="checkbox"><span><code>run_vote_step</code>: one driver for the commit, the undo and the rewind; each caller&#x2019;s mapping of <code>Unread</code> /
        <code>Faulted</code> / <code>Ran(Err)</code> matches what it did before.</span></label></li>
      <li><label><input type="checkbox"><span>DEC-347 is a consensus tightening: a padded evidence (n &gt; r_eff) is refused. Confirm no other producer than <code>build_evidence_block</code>.</span></label></li>
      <li><label><input type="checkbox"><span><i>u</i> is not held between <i>d</i> and <i>e</i>; a credit it gains there is wiped at <i>e</i> and restored by <i>e</i>&#x2019;s undo (Example 1).</span></label></li>
      <li><label><input type="checkbox"><span>The held-twin test&#x2019;s new <code>x8</code> / <code>x9</code> still pin what it was for (the twin is held wherever compared).</span></label></li>
      <li><label><input type="checkbox"><span>Not built (deferred-work): <code>H = 256</code> end to end; <code>H = 50</code> (H = 4 instead); AC8&#x2019;s genesis-anchored comparison; the exit fault per driver; a real chain switch across a hold; the blockchain-level liveness skip; 7.2&#x2019;s D7 rewind case. Accept or ask for more.</span></label></li>
      <li><label><input type="checkbox"><span>The two deferred review items have owners: <code>listed()</code>&#x2019;s framing cost (Epic 12 timing) and a corrupt exit slot (O-026).</span></label></li>
      <li><label><input type="checkbox"><span>Merge order: configuration #14 and vote #13 with or before blockchain #48 (path deps); KB #97.</span></label></li>
    </ol>
  </section>

  <footer>Generated by <code>story-7-7-review.gen.py</code> from git (the story branches against <code>main</code>), the story file, deferred-work, and the two footprint JSONs;
    the worked-example numbers recomputed with the engine&#x2019;s rules. Local working file, not published.</footer>
</main>
</div>
__JS__
</body></html>
"""

rep = {
    "__CSS__": CSS, "__JS__": JS, "__RANGES__": RANGES,
    "__NFILES__": str(NFILES), "__ADD__": nb(ADD), "__DEL__": nb(DEL), "__LOGIC__": nb(B["code"]),
    "__NEWT__": str(len(TEST_DESC)),
    "__BC0__": str(TC[BC][0]), "__BC1__": str(TC[BC][1]), "__VT0__": str(TC[VT][0]), "__VT1__": str(TC[VT][1]),
    "__CF0__": str(TC[CF][0]), "__CF1__": str(TC[CF][1]),
    "__S_CODE__": "%.2f" % seg("code"), "__S_DOC__": "%.2f" % seg("doc"), "__S_TEST__": "%.2f" % seg("tests"),
    "__S_MISC__": "%.2f" % seg("misc"), "__B_CODE__": nb(B["code"]), "__B_DOC__": nb(B["doc"]), "__B_TEST__": nb(B["tests"]),
    "__B_MISC__": nb(B["misc"]), "__NUND__": str(len(UNDECIDED)),
    "__FPSUB__": FPSUB, "__FOOTPRINT__": footprint_rows(), "__GLANCE__": glance(),
    "__LATE__": late_rows(), "__HOLD__": hold_rows(), "__JOINER__": joiner_rows(), "__ROOM__": room_rows(),
    "__API__": "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in API_ROWS),
    "__ACS__": "".join('<tr><th scope="row">%s (%s)</th><td>%s</td><td>%s</td><td>%s</td></tr>' % (r[1], r[0], r[2], r[3], r[4]) for r in AC_ROWS),
    "__UNDECIDED__": nd_html(), "__ALGOS__": algos_html(),
    "__REVIEW__": review_rows(), "__DISMISSED__": "".join('<tr><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in DISMISSED),
    "__NDISM__": str(len(DISMISSED)), "__NREV__": str(len(_ITEMS)),
    "__FILES__": files_html(), "__SIDEFILES__": SIDE_FILES, "__TESTFILES__": TESTFILE_ROWS,
    "__KBROWS__": KB_ROWS, "__COMMITS__": COMMIT_ROWS, "__TESTROWS__": test_rows(), "__MUTROWS__": MUT_ROWS,
}
page = PAGE
for k in sorted(rep, key=len, reverse=True):
    page = page.replace(k, rep[k])
for blk in re.findall(r"<script>.*?</script>|<style>.*?</style>", page, flags=re.S):
    assert all(ord(c) < 128 for c in blk), "non-ASCII inside script/style"
page = "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in page)
with open(OUT, "w", encoding="ascii") as fh:
    fh.write(page)
left = sorted(set(re.findall(r"__[A-Z0-9_]+__", re.sub(r"<script>.*?</script>", "", page, flags=re.S))))
assert not left, left
for _a in set(re.findall(r'href="#([^"]+)"', page)):
    assert ('id="%s"' % _a) in page, _a
_ids = re.findall(r'\sid="([^"]+)"', page)
assert len(_ids) == len(set(_ids)), sorted({i for i in _ids if _ids.count(i) > 1})
print("wrote", OUT, len(page), "bytes; budget:", B, "tests:", {SHORTN[r]: v for r, v in TC.items()})

#!/usr/bin/env python3
"""Generates story-7-2-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 7.2, incremental
projection maintenance and creator crediting: the per-target vote-credit cap
(DEC-176) and the liveness credit (DEC-178, DEC-339, DEC-342) in the vote engine
and every engine driver, the FR6 `mined_amount = mining_reward` check under a
pre-state chain-info source with the rule-5 skip (DEC-217, DEC-305, DEC-340),
the FR36(c) replay reward with ID 28 literal-only (DEC-306, DEC-341), one fee
definition (D30), the custodian-fee binding of the FR51 tail (DEC-330), the
head-post-state bindings of the proposer, ID 7 default 100 (DEC-343, amending
DEC-176 b), and config-encoder founder warnings (DEC-179). State: done -- after the
code review (2 decisions, 10 patches, 2 deferred, 27 dismissed) and DEC-343; the
code-review findings panel and the review-patch cards diff the pre-review heads
(PRE) against the final heads.

Code lines come verbatim from git (`main..story-7-2-crediting` in blockchain,
vote and configuration; whole function units, old vs new, or git -U3 hunks; the
shared helpers are copied from story-7-1-review.gen.py, whose CSS / JS scaffolding
is reused through the same story-6-17 / story-6-12 constants plus 7.1's own
additions read from its source). Footprint numbers come from
story-7-2-review.base.footprint.json ('before', main) and
story-7-2-review.footprint.json ('after'). The worked-example numbers are
recomputed here with the vote engine's own rules (interest min(floor(av*vi/vs), vs),
F = ceil(vs/vi), the exact pre-image) at the rates the tests run (vote crate 50,
blockchain suite the registry default 100) and asserted against the literals in
the tests they come from.
Run: python3 -I story-7-2-review.gen.py
"""
import ast, difflib, json, re, subprocess

WS = __file__.rsplit("/", 1)[0]
CF = WS + "/moonblokz-configuration"
VT = WS + "/moonblokz-vote"
BC = WS + "/moonblokz-blockchain"
ND = WS + "/moonblokz-node-rp2040"
KB = WS + "/moonblokz-info"
OUT = WS + "/story-7-2-review.html"
FPJ_B = WS + "/story-7-2-review.base.footprint.json"
FPJ_A = WS + "/story-7-2-review.footprint.json"
STORY = WS + "/_bmad-output/implementation-artifacts/7-2-incremental-projection-maintenance-creator-crediting.md"
DEFER = WS + "/_bmad-output/implementation-artifacts/deferred-work.md"
MUTRES = "/Users/slp/.claude/jobs/6b938497/tmp/mut/result.txt"
BR = "story-7-2-crediting"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo] + list(args), text=True)


def short(repo, ref):
    return git(repo, "rev-parse", "--short", ref).strip()


REPOS = (CF, VT, BC)
BASE = {r: short(r, "main") for r in REPOS}
HEAD = {r: short(r, BR) for r in REPOS}
NAME = {CF: "moonblokz-configuration", VT: "moonblokz-vote", BC: "moonblokz-blockchain"}
SHORTN = {CF: "configuration", VT: "vote", BC: "blockchain"}
PR = {CF: "#13", VT: "#12", BC: "#47"}
# The story's baselines (story file, "Baselines"): main has not moved since.
assert BASE == {CF: "b80012f", VT: "d578a21", BC: "781cf8c"}, BASE
assert HEAD == {CF: "a54cb20", VT: "7e7c413", BC: "1705191"}, HEAD
# The heads the first page described (dev-story complete, before the code review).
PRE = {CF: "d474c18", VT: "cec93cc", BC: "a4ee3a1"}
for r in REPOS:
    assert git(r, "merge-base", "--is-ancestor", PRE[r], HEAD[r]) == "", r
for r in REPOS:
    assert short(r, "origin/main") == BASE[r], r


def show(repo, ref, path):
    try:
        return subprocess.check_output(["git", "-C", repo, "show", "%s:%s" % (ref, path)], text=True,
                                       stderr=subprocess.DEVNULL).split("\n")
    except subprocess.CalledProcessError:
        return []


def src(repo, path):
    return "\n".join(show(repo, HEAD[repo], path))


# --------------------------------------------------------------------------- shared helpers (verbatim from story-7-1-review.gen.py)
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


# --------------------------------------------------------------------------- scaffolding: 7.1's CSS / JS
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


# --------------------------------------------------------------------------- the diff
NS = {r: numstat(r, BASE[r], HEAD[r]) for r in REPOS}
is_src = lambda p: p.endswith(".rs")
SRC = {r: [(a, d, p) for a, d, p in NS[r] if is_src(p)] for r in REPOS}
assert not any((a, d, p) for r in REPOS for a, d, p in NS[r] if not is_src(p))     # no manifest touched
assert len(SRC[BC]) == 23 and len(SRC[VT]) == 1 and len(SRC[CF]) == 4, {SHORTN[r]: len(SRC[r]) for r in REPOS}
ADD = sum(a for r in REPOS for a, _, _ in SRC[r])
DEL = sum(d for r in REPOS for _, d, _ in SRC[r])
NFILES = sum(len(SRC[r]) for r in REPOS)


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


B = budget()
assert B["tot"] == ADD, (B, ADD)

COMMITS = []
for repo in REPOS:
    COMMITS += [(SHORTN[repo], c.split(" ", 1)) for c in
                git(repo, "log", "--reverse", "--format=%h %s", "%s..%s" % (BASE[repo], HEAD[repo])).strip().split("\n")]
KB_COMMITS = [("info #96", c.split(" ", 1)) for c in
              git(KB, "log", "--reverse", "--format=%h %s", "main..%s" % BR).strip().split("\n")]
assert [h for _, (h, _) in KB_COMMITS] == ["7c9e66c", "ec626e6", "4974383", "523a20c", "1016b7e", "12fc426"], KB_COMMITS
NS_KB = numstat(KB, "main", BR)

TC = {r: (count_tests(r, BASE[r]), count_tests(r, HEAD[r])) for r in REPOS}
ENC = "tools/config-encoder/src"
TC_ENC = (count_tests(CF, BASE[CF], ENC), count_tests(CF, HEAD[CF], ENC))
assert TC[BC] == (596, 607) and TC[VT] == (65, 71) and TC[CF] == (70, 72) and TC_ENC == (25, 32), (TC, TC_ENC)

UNSAFE = [(repo, p, l) for repo in REPOS for _, _, p in SRC[repo] + ([(0, 0, q) for q in ()])
          for l in git(repo, "diff", "%s..%s" % (BASE[repo], HEAD[repo]), "--", p).split("\n")
          if l.startswith("+") and not l.startswith("+++") and re.search(r"\bunsafe\b", l)]
UNSAFE_ENC = [l for p in ("tools/config-encoder/src/lib.rs", "tools/config-encoder/src/main.rs")
              for l in git(CF, "diff", "%s..%s" % (BASE[CF], HEAD[CF]), "--", p).split("\n")
              if l.startswith("+") and re.search(r"\bunsafe\b", l)]
# One `+` line names `unsafe`: the new test constructor `rewarded_test_chain`'s `assume_init` after `init`, the tests' usual pattern.
assert UNSAFE == [(BC, "src/api/tests/fixtures.rs", "+    unsafe { bc_slot.assume_init() }")] and not UNSAFE_ENC, UNSAFE

# --------------------------------------------------------------------------- tooltips
TIPS = [
    # vote
    ("liveness: Option<u32>,", "New argument (DEC-178, DEC-339): the creator of block s - H when the step-4 liveness credit is due, else None. The caller reads it before the engine runs; the engine applies its own exclusions."),
    ("let target = Self::liveness_target(params, liveness, &credit_excluded);", "The candidate after the engine's exclusions: vote_interest = 0, an id at or beyond MAX_NODES, or credit-excluded (FR72 now; the late-node hold, Story 7.7). Computed once, identically in apply and undo."),
    ("self.apply_value_for(params, node_id, &block, target, &credit_excluded)?;", "Preflight then commit: the same per-node computation twice, first without writing (any overflow returns Err with nothing changed), then writing. Each node depends only on its own pre-block value and the block."),
    ("let mut value = Self::apply_growth_to_value(params, self.accumulated_vote[node_id])?;", "Step 1, unchanged rule: av + min(floor(av * vi / vs), vs), checked."),
    ("if Self::credited(block, node_id) && !credit_excluded(node_id as u32) {", "Step 2 under the per-target cap (DEC-176): one vote_scale credit if at least one counted transaction names the node, however many do. The predicate is asked only about a credited node, so the caller's confirm reads cover exactly the vote targets."),
    ("if Self::reset_by(block, node_id) {", "Step 3 plus the deviation penalty and the twin reset: a node the block resets ends at 0 and returns BEFORE the liveness credit. This ordering is the only thing that keeps the creator, the deviation's top node (DEC-342) and the fact equivocator from the liveness credit."),
    ("if target == Some(node_id) {", "Step 4 (DEC-178): the liveness credit F to the target, after every reset. In the undo: subtracted first, mirroring the apply."),
    (".checked_add(Self::liveness_credit(params))", "+F, checked: an overflow is caught by the preflight, so the apply stays atomic."),
    (".checked_sub(Self::liveness_credit(params))", "-F, checked; an underflow is a local refusal (AccumulatedVoteUnderflow)."),
    (".is_none_or(|complex| complex.input_count() != 0)", "FR51 replay-safety, unchanged rule: a zero-input carry-forward votes for nobody."),
    ("|| (first_voted != creator && node_id == first_voted)", "The deviation penalty (FR47): a first-voted node other than the creator is reset."),
    ("|| twin_reset(block).is_some_and(|(equivocator, _)| equivocator as usize == node_id)", "The twin reset (FR72): a fact block's equivocator is reset."),
    ("(params.vote_scale.get() as u32).div_ceil(params.vote_interest as u32)", "F = ceil(vs / vi): 10 at the defaults (1000 / 100, DEC-343), 20 at the vote tests' vote_interest 50, 34 at 30. Only called with vi > 0."),
    ("(params.vote_interest > 0 && idx < MAX_NODES && !credit_excluded(node)).then_some(idx)", "The engine's own exclusions. A reset node is NOT excluded here: the explicit check was removed after mutant V2 showed it unreachable (the reset returns first)."),
    ("target,", "The liveness target, handed to the per-node undo."),
    (".checked_sub(params.vote_scale.get() as u32)", "Undo of step 2: one vote_scale per credited node (was count * vote_scale)."),
    # blockchain step
    ("pub(super) fn transaction_fee(tx: &TransactionView<'_>, is_genesis_zero: bool) -> u64 {", "D30: the one definition of a transaction's FR36(b) fee, read by the step's credit and the undo's debit."),
    ("in_sum.saturating_sub(out_sum)", "The complex surplus. Saturating like the old undo helper; exact because Tier 1 bounds both sums to u64 (AmountOverflow) and the step checks inputs >= outputs."),
    ("total = total.wrapping_add(transaction_fee(&tx, is_genesis_zero));", "The undo's fee total now sums the shared definition."),
    ("if is_fr36_exempt(view) || !is_replay_bearing(view) {", "FR36(c): no reward for the genesis blocks or a block that carries no replay obligation."),
    (".map_or(0, |configuration| configuration.replay_block_reward())", "The literal-only ID 28 (DEC-341), no chain-info source bound; 0 without a configuration."),
    ("if !is_genesis && self.mined_amount_mismatch(view, projection.complete) {", "FR6 / FR9 (DEC-217): placed after the creator signature and before the liveness read and every payload effect, so a mismatch inverts nothing. served = Projection::complete."),
    ("return Err(invalid(ValidationReason::MinedAmountMismatch));", "Exact evidence: FR5 in the FR3 pass, deletion with descendants in Ready, refusal at Tier 2."),
    (".liveness_candidate(idx, seq, projection.vote_seed_from)", "D4 (DEC-339): the one header read of block s - H, here so the commit needs no read. seed_from is a + H in a window-anchored pass, 0 otherwise."),
    (".map_err(|()| ProcessingError::StorageRead)?;", "A failed read is the node's own fault (FR5 / FR16), never evidence."),
    ("replay_reward: replay_reward(&self.chain_config, view),", "Resolved in the derive and carried, so the commit tail cannot fail."),
    (".and_then(|credit| credit.checked_add(derivation.replay_reward))", "The overflow check now includes FR36(c): BalanceOverflow before anything is credited."),
    ("if !drop.reads_hold(view, derivation.liveness) {", "The FR72 confirm reads now also cover the liveness candidate (DEC-280: reads before the engine runs)."),
    (".apply_block(v, |node| drop.excluded(node), derivation.liveness)", "The engine receives the candidate the derive read."),
    ("view.mined_amount() as u64 + derivation.total_fees + derivation.replay_reward,", "The FR36 credit (a) + (b) + (c), once per block."),
    ("let source = self.projection_chain_info(served);", "The per-block chain-info source, built from the current (pre-state) watermark: served answers count = watermark + 1; declined answers None and records it. (Code review: replaced the passthrough chain_info_pre_state -> chain_info_served.)"),
    ("let Some(configuration) = self.chain_config.active_configuration() else {", "No configuration: no check (returns false). Nobody decided this fallback."),
    ("let reward = configuration.with_chain_info(&source).mining_reward();", "The reward resolved under the source; a nested GETCONFIG evaluates under the same source."),
    ("!source.declined() && view.mined_amount() != reward", "Rule 5 (DEC-340): a resolution that read a declined value is skipped, never compared with the fall-through value."),
    ("if seq < h || seq < seed_from {", "No candidate below s = H, and below a + H in a window-anchored pass (DEC-210: s - H lies below the segment)."),
    ("let target = self.ancestor_at(parent, seq - h).ok().flatten().ok_or(())?;", "Along the block's own ancestry in RAM (a switch replay's active chain is mid-walk); not held is a local Err."),
    ("self.creator_of_retained(target).map(Some)", "One header read in its own frame."),
    ("Err(StorageError::IntegrityFailure) => Err(()),", "DEC-320: matched apart, same result as BackendIo until the O-026 release path exists."),
    ("let fee = transaction_fee(tx, false);", "The node-transfer fee from the shared definition."),
    (".checked_add(transaction_fee(tx, is_genesis_zero))", "The fee summed checked into the derivation (ValueOverflow): the step keeps its validation sums, the fee value comes from the one definition."),
    # mod / chain_config / switch / proposer / window / forward / fact / snake
    ("MinedAmountMismatch,", "New evidence reason (Story 7.2)."),
    ("replay_reward: u64,", "FR36(c) amount carried from the derive to the commit."),
    ("liveness: Option<u32>,", "The s - H creator carried from the derive to the commit (DEC-339)."),
    ("self.projection_chain_info(self.is_ready())", "The head binding keeps its rule: served in Ready."),
    ("pub(super) fn projection_chain_info(&self, served: bool) -> ProjectionChainInfo {", "The one constructor of the source for both bindings (code review: it replaced chain_info_pre_state, a passthrough, and chain_info_served)."),
    ("registered_node_count: served", "Served: the pre-state watermark + 1 (node ids are contiguous)."),
    ("declined: core::cell::Cell::new(false),", "The decline record, reset on every build."),
    ("if value.is_none() {", "EVERY None the source returns records a decline: an id it does not serve as well as an unserved count. (An unallocated id or a wrong arity is refused by the configuration host before the source is asked, so it is not recorded and falls through.)"),
    ("let liveness = self.liveness_candidate(idx, entry.sequence(), 0)?;", "The undo's candidate, read in undo_active_head before undo_committed_block's own read buffer exists; seed_from 0 (the switch never reaches below a + H, DEC-211)."),
    ("let reward = replay_reward(&self.chain_config, &view);", "The inverse re-resolves the same literal (AC5): the configuration does not change under a committed block."),
    (".debit(view.creator(), view.mined_amount() as u64 + fees + reward);", "The exact inverse of the credit (a) + (b) + (c)."),
    ("let chain_info = self.chain_info_at_head();", "DEC-197: bound at the active head's post-state, which is the built / paced block's pre-state."),
    ("configuration.with_chain_info(&chain_info).mining_reward()", "The builder writes the value the validator resolves at its pre-state (Story 7.2; the DEC-200 sibling case is deferred to 8.5)."),
    ("mined_amount,", "Was the literal 0."),
    ("let Ok(liveness) = self.liveness_candidate(idx, seq, 0) else {", "The rewind reads the same candidate the live step used, before vote_step_with's buffer (DEC-136: sibling frames). seed_from 0, argued unreachable below a + H."),
    ("self.vote_step_with(idx, undo, creator, check, liveness)", "The old body, now with the candidate."),
    (".undo_block(view, excluded, liveness)", "The rewind undoes exactly what the live engine applied."),
    (".apply_block(view, excluded, liveness)", "The rewind re-applies exactly what the live engine applied."),
    (".deviation_replay_insertion_delay_ms(),", "FR29 delay (ID 27), now resolved under the head binding (DEC-197)."),
    ("served: bool,", "Whether the pre-state chain-info source answers: Projection::complete in the FR3 pass, true on the Ready and FR12 paths."),
    ("if source.declined() {", "A declined custodian-fee read: the binding is not judged; encoded as TailObligation::None."),
    ("return Ok(TailObligation::None);", "No obligation = the tail drops as the chain carries it (trusted, like the pre-seed zone)."),
    (".with_chain_info(&source)", "The fee resolved under the pre-state source (was unbound, deferred from Story 7.1)."),
    ("if !is_fr36_exempt(view) && self.mined_amount_mismatch(view, false) {", "Side-block Tier 2: the source always declines (the head is not the side block's pre-state), so only a literal or chain-info-free reward is judged here; the switch replay judges the rest."),
    ("self.tail_obligation(dropped, true)", "Ready path: served."),
    ("self.tail_obligation(*dropped, projection.complete)", "FR3 pass: served iff the projection is complete."),
    ("pub(super) fn reads_hold(&self, view: &BlockView<'_>, liveness: Option<u32>) -> bool {", "The pre-engine confirm reads now include the liveness candidate."),
    ("self.excluded(node);", "Asked once so its confirm read happens now, outside the engine."),
    ("TailObligation::Utxo => carries_carry_forward(extension),", "The FR48 binding now calls the shared carry-forward predicate."),
    ("PAYLOAD_TYPE_BALANCE | PAYLOAD_TYPE_CHAIN_CONFIG => true,", "A balance block (FR50) and a chain-config block (FR49) are replay-bearing by type."),
    ("PAYLOAD_TYPE_TRANSACTION => carries_carry_forward(block),", "A transaction block only with at least one zero-input complex transaction (FR51)."),
    # configuration
    ("spec_of(parameter::VOTE_INTEREST, 1, true, 100),", "The registry default 5 -> 100: 50 by DEC-176 (b) in the dev-story (AC1), then 100 by DEC-343 after the vote_interest sweep (protection threshold N*vi/vs >= 5 at about 50 nodes instead of 100)."),
    ("spec_of(parameter::REPLAY_BLOCK_REWARD, 8, false, 100),", "DEC-341 (D6): bytecode_allowed false; default 100 unchanged. Acceptance and the encoder already refuse a program under a literal-only parameter."),
    ("const APPLIED_AMOUNT_IDS: [u8; 1] = [parameter::REPLAY_BLOCK_REWARD];", "D6: the parameters the step applies as an amount; a future one joins the list."),
    ("assert!(!REGISTRY[APPLIED_AMOUNT_IDS[index] as usize - 1].bytecode_allowed);", "Compile-time: every listed parameter is literal-only (the checks-only rule, DEC-340)."),
    ("pub fn mining_reward(&self) -> u32 {", "New accessor (AC6)."),
    ("narrow_u32(self.resolve(parameter::MINING_REWARD))", "Resolved like every u32 parameter; a program may be computed (it feeds a check)."),
    # encoder
    ("if vi * 20 < vs {", "Strictly below 5 %: exactly 5 % (e.g. 50 / 1000) does not warn."),
    ("let n_star = (5 * vs).div_ceil(vi);", "N* = ceil(5 * vs / vi): 50 at the defaults (1000 / 100)."),
    ("&& vs > 5100", "Even vi = 255 then leaves N* > 100. Judged on its own literal (code review: it used to be skipped when vote_interest was a program)."),
    ("if interest == Some(0) {", "A literal 0 warns even when vote_scale is a program (code review patch; before, the early return hid it)."),
    ("// Each literal is judged on its own; only the ratio and `N*` need both.", "Code review patch: the two single-literal warnings moved above the both-known early return."),
    ("Value::Program(_) => None,", "A program-valued ID 6 or 7 is not evaluated."),
    ("None => parameter_spec(id).map(|spec| spec.fallback),", "An absent parameter takes the code-baked default (1000 / 100)."),
    ("if let Ok(report) = founder_report(&source, network_size) {", "After a successful encode only; a report error is silently ignored (it cannot occur after encode parsed the same source)."),
    ("\"--network-size\" => {", "New optional argument (AC8)."),
]

# --------------------------------------------------------------------------- tags
ADD_T = ("add", "added", None)
MOD_T = ("mod", "modified", None)
MOV_T = ("mod", "split", None)
T_CAP = ("fr", "one credit per named node", "DEC-176 (a): every node named by at least one counted transaction gains exactly one vote_scale credit.")
T_LIV = ("fr", "liveness credit", "DEC-178, DEC-339, DEC-342: the creator of block s - H gains ceil(vs / vi), read once per step, skipped for nodes the block resets.")
T_MIN = ("fr", "mined_amount = mining_reward", "FR6 / FR9 Tier 2, DEC-217: a non-genesis block's mined_amount equals the reward at its pre-state.")
T_SRC = ("fr", "pre-state chain-info source", "DEC-305, DEC-340 (D5): served when the projection is complete, declined at every position of a window-anchored pass and at Tier 2; a declined check is skipped.")
T_REP = ("fr", "replay reward", "FR36(c), DEC-306, DEC-341 (D6): a replay-bearing block's creator earns the literal-only replay_block_reward once.")
T_FEE = ("fr", "one fee definition", "D30 (deferred-work 373 / 785): the credit and its inverse read the same per-transaction fee.")
T_TAIL = ("fr", "custodian-fee binding", "DEC-330 (deferred from 7.1): the FR51 tail obligation's fee resolved at the pre-state; declined = not judged.")
T_HEAD = ("fr", "head post-state binding", "DEC-197: the FR29 delay and the post-deviation header's mined_amount read at the active head's post-state.")
T_DEF = ("fr", "vote_interest 100", "DEC-176 (b), AC1: the registry default raised to 50; then DEC-343 (after the code review): 100.")
T_REV = ("rev", "code-review patch", "Applied by the Story 7.2 code review (2026-11-27).")
T_LIT = ("fr", "ID 28 literal-only", "DEC-341 (D6): the replay reward is applied as an amount, so it may not be a program.")
T_FND = ("fr", "founder warnings", "DEC-179: N* and advisory warnings from config-encoder; neither verdict nor bytes change.")
E = ""

UNITS = [
    # (repo, path, unit, tags, what, why, notes, scrutiny, collapse, mode)
    # vote
    (VT, "src/lib.rs", "apply_block", [MOD_T, T_CAP, T_LIV],
     "The four step loops (interest for all, a credit per transaction, the creator reset, the deviation penalty, the twin reset) become one per-node "
     "computation run twice: a preflight that only computes, then the commit. Takes the liveness candidate.",
     "The FR37 forward step, called by <code>commit_block</code> (every head extension, the FR3 pass, the switch replay) and by the rewind&#x2019;s "
     "<code>vote_step_with</code>.",
     ["The per-node form was asked for step 2 only (AC2); folding the resets into it is the implementation&#x2019;s (panel below)."], E, False, "diff"),
    (VT, "src/lib.rs", "apply_value_for", [ADD_T, T_CAP, T_LIV],
     "One node&#x2019;s post-apply value: interest, at most one credit, the resets (returning 0), then the liveness credit.",
     "<code>apply_block</code>&#x2019;s preflight and commit; the undo mirrors it in <code>undo_value_for</code>.", [],
     scrut("risk", "&#x26A0;", "The liveness skip lives in the order of these lines.",
           "Verify that <code>reset_by</code> returns 0 <b>before</b> <code>target == Some(node_id)</code>: that return is the only thing that keeps the "
           "creator of <i>s</i>, the deviation&#x2019;s originally-top node (DEC-342) and the fact equivocator from the liveness credit. "
           "<code>the_liveness_credit_skips_every_excluded_candidate</code> pins all three."), False, "add"),
    (VT, "src/lib.rs", "credited", [ADD_T, T_CAP], "Whether at least one counted transaction votes for the node (a zero-input carry-forward never counts).",
     "Step 2 of the apply and of the undo; called for every node in both passes.", [], E, False, "add"),
    (VT, "src/lib.rs", "reset_by", [ADD_T, T_LIV], "Creator, a deviation&#x2019;s first-voted node, or a fact block&#x2019;s equivocator.",
     "<code>apply_value_for</code>; the undo keys the same three on its snapshots.", [], E, False, "add"),
    (VT, "src/lib.rs", "liveness_credit", [ADD_T, T_LIV], "F = &#x2308;vs / vi&#x2309;.", "Apply and undo of step 4.", [], E, False, "add"),
    (VT, "src/lib.rs", "liveness_target", [ADD_T, T_LIV], "The candidate unless <code>vote_interest = 0</code>, beyond <code>MAX_NODES</code>, or credit-excluded.",
     "Computed once at the start of apply and undo.", ["Story 7.7 adds the late-node hold to <code>credit_excluded</code>, which this already reads."], E, False, "add"),
    (VT, "src/lib.rs", "undo_block", [MOD_T, T_LIV], "Takes the liveness candidate and hands the target to the per-node undo.",
     "The switch undo and the rewind.", [], E, True, "diff"),
    (VT, "src/lib.rs", "undo_value_for", [MOD_T, T_CAP, T_LIV],
     "A non-snapshot node: minus F if it is the target, minus one <code>vote_scale</code> if credited, then the interest pre-image. Snapshot nodes "
     "(creator, deviation victim, twin) return earlier, unchanged.", "The exact inverse of <code>apply_value_for</code>.", [], E, True, "diff"),
    # blockchain step.rs
    (BC, "src/api/step.rs", "transaction_fee", [ADD_T, T_FEE], "The FR36(b) fee of one transaction: node transfer and registration their explicit fee (block #0&#x2019;s registration none), complex the surplus, carry-forward none.",
     "The three fee sites of the step and the undo&#x2019;s total.", [], E, False, "add"),
    (BC, "src/api/step.rs", "fees_and_utxo_outputs", [MOD_T, T_FEE], "The undo&#x2019;s fee total sums <code>transaction_fee</code>; the UTXO-output count is unchanged.",
     "<code>undo_committed_block</code>.", [], E, False, "diff"),
    (BC, "src/api/step.rs", "replay_reward", [ADD_T, T_REP], "0 for an FR36-exempt or non-replay-bearing block, else the literal <code>replay_block_reward</code> (0 without a configuration).",
     "<code>derive_block</code> (carried in <code>BlockDerivation</code>) and <code>undo_committed_block</code> (re-resolved).", [], E, False, "add"),
    (BC, "src/api/step.rs", "derive_block", [MOD_T, T_MIN, T_SRC, T_LIV, T_REP],
     "Two new block-level steps after the creator signature: (d) the <code>mined_amount</code> check, (e) the <code>s &#x2212; H</code> read; the derivation carries the "
     "replay reward and the candidate; the overflow check adds the reward.", "The fallible half of the shared per-block step on every path.",
     ["Unchanged runs collapsed (hover the markers)."],
     scrut("warn", "&#x25B2;", "The credit is the header&#x2019;s value.",
           "Where the check is skipped (a declined read, no configuration) the creator is credited whatever <code>mined_amount</code> says, up to the overflow "
           "check. Confirm every skip is one a Ready node does not share (panel: the decline record)."), True, "diff"),
    (BC, "src/api/step.rs", "commit_block", [MOD_T, T_LIV, T_REP], "The confirm reads and the engine get the candidate; the credit adds the replay reward.",
     "The infallible tail after the derive.", [], E, True, "diff"),
    (BC, "src/api/step.rs", "mined_amount_mismatch", [ADD_T, T_MIN, T_SRC], "Builds the pre-state source, resolves <code>mining_reward</code> under it; a declined read or no configuration is no mismatch.",
     "<code>derive_block</code> (served = complete) and <code>tier2_check</code> (served = false). Figure 3 works it.", [], E, False, "add"),
    (BC, "src/api/step.rs", "liveness_candidate", [ADD_T, T_LIV], "None below <code>H</code> or <code>seed_from</code>; else the ancestor at <code>s &#x2212; H</code> along the block&#x2019;s own parents and its creator.",
     "<code>derive_block</code>, <code>undo_active_head</code>, <code>vote_step</code>. Figure 2&#x2019;s chain strip shows it.", [], E, False, "add"),
    (BC, "src/api/step.rs", "creator_of_retained", [ADD_T, T_LIV], "One read into a <code>MAX_BLOCK_SIZE</code> buffer in its own frame; the header&#x2019;s creator.",
     "<code>liveness_candidate</code>.", [], E, False, "add"),
    # switch.rs
    (BC, "src/api/switch.rs", "undo_active_head", [MOD_T, T_LIV], "Reads the candidate (seed_from 0) before calling <code>undo_committed_block</code>.",
     "The switch walk&#x2019;s undo of the active head.", ["AC3 placed the read in <code>undo_committed_block</code>&#x2019;s preparation; it sits in its only caller instead (panel)."], E, False, "diff"),
    (BC, "src/api/switch.rs", "undo_committed_block", [MOD_T, T_LIV, T_REP], "Takes the candidate for the confirm reads and the engine; the debit adds the re-resolved replay reward.",
     "The exact inverse of the step.", [], E, True, "diff"),
    # proposer.rs
    (BC, "src/api/proposer.rs", "post_deviation_header", [MOD_T, T_HEAD, T_MIN], "<code>mined_amount</code> = <code>mining_reward</code> under <code>chain_info_at_head</code> (was 0); now <code>pub(super)</code> for the test.",
     "The proposer&#x2019;s header after a deviation (FR27 overrides).", ["DEC-200 sibling case: the tip is not the active head there (deferred to 8.5)."], E, False, "diff"),
    (BC, "src/api/proposer.rs", "vote_step", [MOD_T, T_LIV], "Rewritten as a wrapper: the block&#x2019;s sequence, the candidate read, then <code>vote_step_with</code>. Loses <code>#[inline(never)]</code>.",
     "The DEC-238/258 rewind (<code>vote_projection</code>) for the evidence builder and judge.", [], E, False, "rewrap"),
    (BC, "src/api/proposer.rs", "vote_step_with", [MOV_T, T_LIV], "The old <code>vote_step</code> body, with its read buffer and <code>#[inline(never)]</code>, passing the candidate.",
     "Called only by <code>vote_step</code>, so the two buffers are siblings (DEC-136).", [], E, True, "split:vote_step"),
    # fact.rs, window.rs, chain_config.rs, snake_chain.rs
    (BC, "src/api/fact.rs", "reads_hold", [MOD_T, T_LIV], "Also asks the predicate about the candidate, so its confirm read happens before the engine.", "Commit, undo, rewind.", [], E, False, "diff"),
    (BC, "src/api/window.rs", "tail_obligation", [MOD_T, T_TAIL, T_SRC], "The fee resolved under the pre-state source; a declined read returns <code>TailObligation::None</code>.",
     "Every tail drop: Ready extension, FR3 pass, FR12 eligibility. Worked example B.", [],
     scrut("warn", "&#x25B2;", "&#x201C;Not judged&#x201D; is encoded as &#x201C;nothing owed&#x201D;.",
           "Fine for the binding (the only consumer today); a creator-side reuse (8.3 / 9.5) must not read <code>None</code> as &#x201C;build no carry-forward&#x201D;."), False, "diff"),
    (BC, "src/api/chain_config.rs", "chain_info_at_head", [MOD_T, T_SRC], "Returns the shared source type, served in Ready; its doc no longer says Story 7.2 is to complete the per-block set.", "Parent recovery, the FR29 delay, the post-deviation header.", [], E, False, "diff"),
    (BC, "src/api/chain_config.rs", "projection_chain_info", [ADD_T, T_SRC, T_REV], "The one constructor of the source: count = watermark + 1 when served, else <code>None</code>; "
     "a fresh decline cell. Inside a per-block step it is the block&#x2019;s pre-state; <code>served</code> = <code>Projection::complete</code> there.",
     "The step (<code>mined_amount_mismatch</code>), Tier 2, the tail obligation, and <code>chain_info_at_head</code>.",
     ["The dev-story had a passthrough pair, <code>chain_info_pre_state(served)</code> &#x2192; <code>chain_info_served(served)</code>; the code review merged them into "
      "this one function (review-patch card below)."], E, False, "add"),
    (BC, "src/snake_chain.rs", "tail_drop_binding", [MOD_T, T_REP], "The inline carry-forward test becomes <code>carries_carry_forward</code>.", "The FR48 binding of every tail drop.", [], E, False, "diff"),
    (BC, "src/snake_chain.rs", "carries_carry_forward", [ADD_T, T_REP], "A zero-input complex transaction anywhere in the block.", "The binding and the replay predicate: one rule.", [], E, False, "add"),
    (BC, "src/snake_chain.rs", "is_replay_bearing", [ADD_T, T_REP], "Balance or chain-config block, or a transaction block with a carry-forward.", "<code>replay_reward</code>.", [], E, False, "add"),
    # configuration
    (CF, "src/lib.rs", "mining_reward", [ADD_T, T_MIN], "<code>narrow_u32(resolve(MINING_REWARD))</code>.", "The blockchain&#x2019;s check, Tier 2 and the proposer.", [], E, False, "add"),
    (CF, "tools/config-encoder/src/lib.rs", "founder_report", [ADD_T, T_FND], "N* and the warnings from the declared literals and the code-baked defaults; each literal&#x2019;s own "
     "warnings (scale above 5100, interest 0) are judged even when the other parameter is a program (code-review patch).",
     "<code>main.rs</code> after a successful encode; worked example A.", [], E, False, "add"),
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
        elif mode == "rewrap":
            assert unit in old_u, unit
            o, kind = [], "rewritten (new body shown whole; the old body moved to vote_step_with)"
        elif mode.startswith("split:"):
            srcu = mode.split(":")[1]
            assert unit not in old_u, unit
            o, kind = old_u[srcu][1], "split out (diff vs. the old %s)" % srcu
        assert o != n, unit
        seq = diff_seq(o, n)
        a, d = counts(seq)
        code = render_seq(seq, collapse)
        out.append(card("%s &#xB7; +%d &#x2212;%d" % (kind, a, d), unit, tags, what, why, notes, code,
                        "%s:%d &#xB7; whole item%s, %s &#x2192; %s" % (path, s + 1, ", unchanged runs collapsed" if collapse else "",
                                                                     BASE[repo], HEAD[repo]), sc))
    return "".join(out)


def range_card(repo, path, title, start_pat, end_pat, tags, what, why, notes=()):
    """A purely added item range (a type, its impls): every line asserted absent from the base file."""
    new = show(repo, HEAD[repo], path)
    i = next(k for k, l in enumerate(new) if start_pat in l)
    e = next(k for k in range(i, len(new)) if end_pat in new[k])
    body = new[i:e]
    while body and body[-1] == "":
        body.pop()
    old = "\n".join(show(repo, BASE[repo], path))
    assert all(l.strip() == "" or l.strip() in ("}", "},", "{", ")", ");") or l not in old or l.strip().startswith(("#[", "///", "Self::", "f,", "write!(f, \"{name}"))
               for l in body if "FounderWarning" in l or "FounderReport" in l), title
    seq = [("add", l) for l in body]
    return card("added &#xB7; +%d &#x2212;0" % len(body), title, tags, what, why, list(notes), render_seq(seq),
                "%s:%d &#xB7; added items, %s &#x2192; %s" % (path, i + 1, BASE[repo], HEAD[repo]))


def prod(repo, path, *subs):
    lines = show(repo, HEAD[repo], path)
    t = next((i + 1 for i, l in enumerate(lines) if l.startswith("mod tests")), 10 ** 9)

    def pred(h):
        st = int(re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", h).group(1))
        return st < t and any(x in h for x in subs)
    return pred


EXTRA = {
    (BC, "src/api/step.rs"): [hunk_card(BC, "src/api/step.rs", "modified", "apply_transaction / apply_complex: the fee sites", [MOD_T, T_FEE],
                                        "The node-transfer fee, the registration fee and the complex surplus are taken from <code>transaction_fee</code>; the complex "
                                        "<code>input_count() &gt; 0</code> guard moves into the helper.",
                                        "Per transaction in the step; the sums stay checked (<code>ValueOverflow</code>).",
                                        prod(BC, "src/api/step.rs", "transaction_fee(tx"))],
    (BC, "src/api/mod.rs"): [hunk_card(BC, "src/api/mod.rs", "modified", "ValidationReason::MinedAmountMismatch / BlockDerivation", [ADD_T, T_MIN, T_REP, T_LIV],
                                       "A new evidence reason; the derivation gains <code>replay_reward</code> and <code>liveness</code>; two imports.",
                                       "Carried from <code>derive_block</code> to <code>commit_block</code>.",
                                       prod(BC, "src/api/mod.rs", "MinedAmountMismatch", "replay_reward: u64", "is_replay_bearing", "replay_reward};"))],
    (BC, "src/api/chain_config.rs"): [hunk_card(BC, "src/api/chain_config.rs", "modified", "ProjectionChainInfo (was ChainInfoAtHead)", [MOD_T, T_SRC],
                                                "One source type for both bindings, with a <code>declined</code> cell set on every <code>None</code> it returns.",
                                                "Read by the configuration VM&#x2019;s <code>GETCHAININFO</code> host call, nested <code>GETCONFIG</code> included.",
                                                prod(BC, "src/api/chain_config.rs", "pub(super) struct ProjectionChainInfo"), (),
                                                scrut("risk", "&#x26A0;", "Any <code>None</code> is a decline &#x2014; in Ready too.",
                                                      "The <code>_ =&gt; None</code> arm records a decline for every id the blockchain does not serve. Today only ID 1 is "
                                                      "allocated (and served). If the configuration crate allocates a new chain-info id (7.6&#x2019;s currency) before "
                                                      "this source serves it, every node &#x2014; Ready included &#x2014; skips the check of a reward that reads it, and the "
                                                      "creator is credited the header&#x2019;s <code>mined_amount</code> unchecked. No test covers the arm."))],
    (BC, "src/api/forward.rs"): [
        hunk_card(BC, "src/api/forward.rs", "modified", "tier2_check: the mined_amount check", [MOD_T, T_MIN, T_SRC],
                  "The check with the declined source, first, before the run rules and the UTXO checks; the doc names it.",
                  "A side block off the active head (FR9 Tier 2): a literal reward is judged before the block is written.",
                  prod(BC, "src/api/forward.rs", "mined_amount")),
        hunk_card(BC, "src/api/forward.rs", "modified", "judge_head_extension: served tail binding", [MOD_T, T_TAIL],
                  "<code>tail_obligation(dropped, true)</code>.", "The Ready extension (complete context).", prod(BC, "src/api/forward.rs", "tail_obligation(dropped, true)")),
    ],
    (BC, "src/api/acquisition.rs"): [hunk_card(BC, "src/api/acquisition.rs", "modified", "run_processing_pass: the tail binding", [MOD_T, T_TAIL],
                                               "<code>served = projection.complete</code>.", "The FR3 pass, before each block&#x2019;s step.",
                                               prod(BC, "src/api/acquisition.rs", "tail_obligation"))],
    (BC, "src/api/support.rs"): [hunk_card(BC, "src/api/support.rs", "modified", "extension_preserves", [MOD_T, T_TAIL],
                                           "<code>served = true</code>.", "FR12 eligibility, Ready-gated earlier in <code>receive_support</code>.",
                                           prod(BC, "src/api/support.rs", "tail_obligation"))],
    (BC, "src/api/proposer.rs"): [hunk_card(BC, "src/api/proposer.rs", "modified", "approval_step: the FR29 delay", [MOD_T, T_HEAD],
                                            "ID 27 resolved under <code>chain_info_at_head</code>.", "The proposer&#x2019;s replay pacing during an open run (local, not consensus).",
                                            prod(BC, "src/api/proposer.rs", "deviation_replay_insertion_delay_ms"))],
    (CF, "src/lib.rs"): [
        hunk_card(CF, "src/lib.rs", "modified", "REGISTRY: ID 7 default 100, ID 28 literal-only", [MOD_T, T_DEF, T_LIT],
                  "<code>vote_interest</code> 5 &#x2192; 100 (50 in the dev-story, DEC-176 b; 100 after the review, DEC-343); <code>replay_block_reward</code> "
                  "<code>bytecode_allowed</code> true &#x2192; false.",
                  "Every chain that omits ID 7 now runs at 100 (10&#xA0;% per block, F = 10, N* = 50); a chain declaring a program for ID 28 is refused at acceptance "
                  "(<code>BytecodeNotPermitted</code>).",
                  prod(CF, "src/lib.rs", "spec_of(parameter::VOTE_INTEREST", "spec_of(parameter::REPLAY_BLOCK_REWARD")),
        hunk_card(CF, "src/lib.rs", "added", "APPLIED_AMOUNT_IDS", [ADD_T, T_LIT],
                  "The list of amount-applied parameters and a compile-time assert that each is literal-only.",
                  "Build time only: the checks-only rule (DEC-340) enforced structurally.", prod(CF, "src/lib.rs", "APPLIED_AMOUNT_IDS: [u8; 1]")),
        hunk_card(CF, "src/lib.rs", "modified", "parameter docs: MINING_REWARD, REPLAY_BLOCK_REWARD", [MOD_T, T_MIN, T_LIT],
                  "Doc lines only.", "Documentation of IDs 5 and 28 and the ID 28 accessor.",
                  prod(CF, "src/lib.rs", "pub const MINING_REWARD", "pub const REPLAY_BLOCK_REWARD", "literal-only (DEC-341).\n")),
    ],
    (CF, "tools/config-encoder/src/lib.rs"): [range_card(CF, "tools/config-encoder/src/lib.rs", "FounderWarning / FounderReport", "/// A warning from [`founder_report`]",
                                                         "/// DEC-179: the founder diagnostics", [ADD_T, T_FND],
                                                         "The five warnings, their stderr text, and the report (N* and warnings in a fixed order).",
                                                         "Returned by <code>founder_report</code>; printed by <code>main.rs</code>.")],
    (CF, "tools/config-encoder/src/main.rs"): [hunk_card(CF, "tools/config-encoder/src/main.rs", "modified", "run: --network-size and the diagnostics", [MOD_T, T_FND],
                                                         "Parses <code>--network-size N</code>; after the byte count prints <code>N* = &#x2026;</code> and each warning to stderr; usage and docs.",
                                                         "The founder&#x2019;s command line.", lambda h: True)],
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
    for k in ("ram_static", "chain_pool"):
        assert b["node"][k] == a["node"][k], (s, k)
    assert b["blockchain"]["ram"] == a["blockchain"]["ram"], s
    assert a["budget"]["stack_ok"] and a["budget"]["margin"] >= 0, s
    assert a["budget"]["stack_required"] == -(-a["node"]["peak"] * 5 // 4), s
assert [FPA[s]["node"]["peak"] - FPB[s]["node"]["peak"] for s in SCHEMES] == [0, 8, 0]
assert [FPB[s]["budget"]["margin"] for s in SCHEMES] == [20469, 21309, 19677]
assert [FPA[s]["budget"]["margin"] for s in SCHEMES] == [20469, 21299, 19677]
assert [FPA[s]["node"]["flash"] - FPB[s]["node"]["flash"] for s in SCHEMES] == [732, 720, 692]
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


# --------------------------------------------------------------------------- at a glance
_GL_SRC = {
    (BC, "src/api/step.rs"): ["pub(super) fn derive_block(", "pub(super) fn commit_block(", "pub(super) fn mined_amount_mismatch(",
                              "pub(super) fn liveness_candidate(", "fn creator_of_retained(", "pub(super) fn replay_reward<",
                              "pub(super) fn transaction_fee(", ".liveness_candidate(idx, seq, projection.vote_seed_from)"],
    (BC, "src/api/switch.rs"): ["pub(super) fn undo_active_head(", "fn undo_committed_block(", "let liveness = self.liveness_candidate(idx, entry.sequence(), 0)?;"],
    (BC, "src/api/proposer.rs"): ["fn vote_step(", "fn vote_step_with(", "fn vote_projection(", "pub(super) fn post_deviation_header(", "fn approval_step("],
    (BC, "src/api/forward.rs"): ["pub(super) fn tier2_check(", "fn judge_head_extension(", "self.mined_amount_mismatch(view, false)"],
    (BC, "src/api/acquisition.rs"): ["fn run_processing_pass(", "self.tail_obligation(*dropped, projection.complete)"],
    (BC, "src/api/window.rs"): ["pub(super) fn tail_obligation("],
    (BC, "src/api/chain_config.rs"): ["pub(super) fn projection_chain_info(", "pub(super) struct ProjectionChainInfo"],
    (BC, "src/snake_chain.rs"): ["pub(crate) fn is_replay_bearing(", "pub(crate) fn carries_carry_forward("],
    (VT, "src/lib.rs"): ["fn apply_value_for(", "fn liveness_target(", "fn undo_value_for(", "pub fn apply_block("],
    (CF, "src/lib.rs"): ["pub fn mining_reward(&self) -> u32 {", "spec_of(parameter::VOTE_INTEREST, 1, true, 100),", "const APPLIED_AMOUNT_IDS"],
    (CF, "tools/config-encoder/src/lib.rs"): ["pub fn founder_report("],
}
for (_r, _p), _frags in _GL_SRC.items():
    _t = src(_r, _p)
    for _f in _frags:
        assert _f in _t, (_p, _f)


def origin(repo, needle):
    """The story that introduced `needle` on main (first commit whose diff adds it)."""
    first = git(repo, "log", "--reverse", "--format=%h %s", "-S" + needle, BASE[repo], "--", "src").split("\n")[0]
    m = re.search(r"Story (\d+\.\d+)", first)
    return "Story " + m.group(1) if m else "existing (%s)" % first.split(" ")[0]


ORIG = {k: origin(r, n) for k, (r, n) in {
    "derive": (BC, "fn derive_block"), "commit": (BC, "fn commit_block"), "undo": (BC, "fn undo_committed_block"),
    "jhe": (BC, "fn judge_head_extension"), "fr3": (BC, "fn run_processing_pass"), "tier2": (BC, "fn tier2_check"),
    "rewind": (BC, "fn vote_projection"), "approval": (BC, "fn approval_step"), "pdh": (BC, "fn post_deviation_header"),
    "drop": (BC, "fn credit_drop"), "tail": (BC, "fn tail_obligation"), "apply": (VT, "pub fn apply_block"),
    "stored": (BC, "fn apply_stored_child"), "uah": (BC, "fn undo_active_head"),
}.items()}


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


def glance():
    O = ORIG
    a = lane("A &#xB7; Drivers", "who runs the shared step, and what the source serves", ["blockchain"],
             stk(nd("old", "FR3 pass", "<code>run_processing_pass</code>", "acquisition.rs: genesis-anchored = complete (served); window-anchored = not complete "
                    "(declined at every position, DEC-340), vote_seed_from = a + H.", O["fr3"], cond="restart / join"),
                 nd("old", "Ready head extension / stored child", "<code>judge_head_extension</code>", "forward.rs: Projection::COMPLETE; served. "
                    "Also the stored child (apply_stored_child).", O["jhe"], cond="Ready"),
                 nd("old", "Switch replay", "<code>apply_stored_child</code> after the undo walk", "switch.rs: the forward replay of the new branch, complete; served.",
                    O["stored"], cond="chain switch")),
             nd("new", "Pre-state chain-info source", "<code>projection_chain_info(served)</code>",
                "chain_config.rs ProjectionChainInfo: count = watermark + 1 when served, built from the pre-state (before the block's registrations); a declined "
                "cell set on every None it returns, nested GETCONFIG included (DEC-305, DEC-340).", "Story 7.2"),
             stk(nd("ok", "Served", "count = watermark + 1 &#x2192; checks judged", "Projection::complete: Ready, genesis-anchored pass, switch replay, genesis.",
                    cond="complete"),
                 nd("loc", "Declined", "a check that read it is skipped, never judged against the fall-through",
                    "Window-anchored pass (every position) and side-block Tier 2. Literal or chain-info-free programs never decline, so they are always checked.",
                    cond="window-anchored / Tier 2")))
    b = lane("B &#xB7; derive_block", "the fallible half: every new read and check sits here", ["blockchain", "configuration"],
             nd("old", "Block checks", "size, previous hash, run rules, creator signature", "derive_block (a)..(c), unchanged.", O["derive"], w=0.8),
             nd("new", "mined_amount = mining_reward", "<code>mined_amount_mismatch</code>",
                "(d) non-genesis only, before any effect; resolved under the pre-state source; skipped when the read declined or there is no configuration. "
                "configuration ActiveConfig::mining_reward (new accessor).", "Story 7.2"),
             nd("new", "Creator of s &#x2212; H", "<code>liveness_candidate</code>: one header read",
                "(e) None below H and below seed_from; else ancestor_at(parent, s - H) along the block's own ancestry and creator_of_retained in its own frame. "
                "A failed read is StorageRead (local).", "Story 7.2"),
             nd("new", "Payload + reward", "<code>transaction_fee</code> per tx &#xB7; <code>replay_reward</code>",
                "transaction_fee: the one fee definition (D30). replay_reward: the literal ID 28 when is_replay_bearing (balance, chain-config, or a carry-forward).",
                "Story 7.2"),
             nd("new", "Credit fits?", "balance + mined + fees + reward &#x2264; <code>u64</code>", "The overflow check now includes FR36(c).", "Story 7.2 (changed)"),
             stk(nd("ok", "BlockDerivation", "fees, <b>replay_reward</b>, <b>liveness</b>", "Carried to commit_block, which then cannot fail on a read."),
                 nd("ev", "Evidence", "<code>MinedAmountMismatch</code> / <code>BalanceOverflow</code>", "FR5 in the FR3 pass, deletion with descendants in Ready."),
                 nd("loc", "Local", "<code>StorageRead</code>", "s - H not held or unreadable (IntegrityFailure matched apart, DEC-320).")))
    c = lane("C &#xB7; commit_block + vote engine", "the atomic engine apply, then the infallible tail", ["blockchain", "vote"],
             nd("new", "Confirm reads", "<code>reads_hold(view, liveness)</code>", "fact.rs: the FR72 predicate's reads for every vote target and now the candidate, "
                "before the engine (DEC-280).", O["drop"] + " / 7.2", w=0.8),
             nd("new", "Engine apply, per node", "<code>apply_value_for</code> &#xD7; 2 (preflight, commit)",
                "vote: 1 interest; 2 one credit if named by any counted tx (DEC-176); 3 creator / deviation top / equivocator -> 0 and return; 4 +F to the target "
                "(DEC-178). An overflow anywhere fails before any write.", "Story 7.2",
                sub="F = &#x2308;vs / vi&#x2309;: 10 at the default 1000 / 100"),
             nd("new", "Credit", "mined + fees + <b>reward</b>", "node_info.credit(creator, ...) for a seeded, non-exempt creator.", "Story 7.2 (changed)"),
             nd("old", "Tail", "seed moves, UTXO bits", "Unchanged commit tail.", O["commit"], w=0.7),
             nd("ok", "Committed", "", "The block is applied on every path alike."))
    d = lane("D &#xB7; Inverse and rewind", "the switch undo and the evidence rewind pass the same candidate", ["blockchain", "vote"],
             stk(nd("old", "Switch undo", "<code>undo_active_head</code>", "switch.rs: undo of the active head during a switch walk.", O["uah"]),
                 nd("old", "Evidence rewind", "<code>vote_projection</code> &#x2192; <code>vote_step</code>", "proposer.rs: DEC-238/258 rewind for the evidence builder and judge.",
                    O["rewind"])),
             nd("new", "Candidate first", "<code>liveness_candidate(idx, s, 0)</code>", "Read before the undo's / step's own buffer (sibling frames, DEC-136). "
                "seed_from 0: argued unreachable below a + H (DEC-211 switch bound, DEC-262 window condition).", "Story 7.2"),
             nd("new", "Engine undo per node", "&#x2212;F, &#x2212;one credit, snapshots", "undo_value_for: snapshot nodes (creator, deviation victim, twin) restored; "
                "else minus F if target, minus vote_scale if credited, then the interest pre-image.", "Story 7.2"),
             nd("new", "Debit", "mined + fees + reward (re-resolved)", "undo_committed_block: replay_reward resolved again (the same locked literal, AC5).",
                "Story 7.2 (changed)"),
             nd("loc", "Any failure", "local, nothing changed", "A failed read or engine refusal: Err(()) / false, never evidence."))
    e = lane("E &#xB7; Off the step", "Tier 2, the FR51 tail, the proposer", ["blockchain"],
             nd("new", "Tier 2 side block", "<code>tier2_check</code>: <code>mined_amount_mismatch(view, false)</code>",
                "forward.rs: first check of a side block; the source declines, so a literal reward is judged now and a chain-info one at the switch replay.",
                O["tier2"] + " / 7.2"),
             nd("new", "Tail obligation fee", "<code>tail_obligation(dropped, served)</code>",
                "window.rs: custodian_fee resolved at the pre-state; a declined read returns TailObligation::None (not judged). Deferred from Story 7.1.",
                O["tail"] + " / 7.2"),
             nd("new", "Proposer", "<code>approval_step</code> (FR29 delay), <code>post_deviation_header</code> (mined)",
                "proposer.rs: both bound to chain_info_at_head (DEC-197), so the built header carries the reward the validator resolves.", "Story 7.2"))
    f = lane("F &#xB7; Configuration and encoder", "build-time and founder-time", ["configuration", "config-encoder"],
             nd("new", "ID 7 default", "<code>vote_interest</code> 5 &#x2192; 100", "REGISTRY: 50 by DEC-176 b in the dev-story, 100 by DEC-343 after the review "
                "(the vote_interest sweep). The blockchain suite runs at this default.", "Story 7.2"),
             nd("new", "ID 28 literal-only", "<code>APPLIED_AMOUNT_IDS</code> + compile-time assert", "DEC-341: an applied amount may not be a program.", "Story 7.2"),
             nd("new", "Accessor", "<code>ActiveConfig::mining_reward()</code>", "AC6.", "Story 7.2"),
             nd("new", "Founder report", "<code>founder_report</code>, <code>--network-size</code>", "DEC-179: N* = ceil(5 vs / vi) and warnings on stderr; bytes and verdict unchanged.",
                "Story 7.2"))
    return '<div class="ag">%s</div>' % (a + b + c + d + e + f)


# --------------------------------------------------------------------------- worked example 1: FR37 on real values
VS = 1000


def bump(av, vi, vs=VS):
    return min(av * vi // vs, vs)


def grow(av, vi):
    return av + bump(av, vi)


def pre_image(after, vi):
    xs = [x for x in range(max(0, after - VS - 1), after + 1) if grow(x, vi) == after]
    assert len(xs) == 1, (after, xs)
    return xs[0]


def F(vi):
    return -(-VS // vi)


_VTS = "\n".join(show(VT, HEAD[VT], "src/lib.rs"))
_VTT = Bodies(show(VT, HEAD[VT], "src/lib.rs"))
assert "const TEST_VOTE_INTEREST: u8 = 50;" in _VTS and "const TEST_VOTE_SCALE: u32 = 1000;" in _VTS
VI_V = 50
_t1 = _VTT["a_node_named_by_several_transactions_gets_one_credit_and_undo_removes_one"]
assert "set_accumulated_vote_for_test(3, 2000)" in _t1 and "&[3, 3, 3, 5]" in _t1 and "make_votes_block(1, 0, 1, 0," in _t1
assert "assert_eq!(engine.accumulated_vote[3], 2100 + TEST_VOTE_SCALE);" in _t1
_t2 = _VTT["the_liveness_credit_goes_to_the_candidate_and_undo_removes_it"]
assert "set_accumulated_vote_for_test(7, 100)" in _t2 and "&[7]" in _t2 and "Some(7)" in _t2
assert "assert_eq!(engine.accumulated_vote[7], 105 + TEST_VOTE_SCALE + 20);" in _t2
_t3 = _VTT["the_liveness_credit_is_the_smallest_vote_that_earns_interest"]
assert "assert_eq!(engine.accumulated_vote[4], 34);" in _t3 and F(30) == 34 and grow(34, 30) == 35 and grow(33, 30) == 33
_t4 = _VTT["the_liveness_credit_skips_every_excluded_candidate"]
assert "set_accumulated_vote_for_test(3, 400)" in _t4 and "make_block_view(5, 0, 3, 420, None" in _t4 and grow(400, VI_V) == 420

# (node, test, pre, named, creator?, candidate?)
ROWS1 = [(3, "t1", 2000, 3, False, False), (5, "t1", 0, 1, False, False), (1, "t1", 0, 0, True, False),
         (7, "t2", 100, 1, False, True)]
assert F(VI_V) == 20


def ex1_rows():
    out = []
    for node, t, pre, named, creator, cand in ROWS1:
        g = grow(pre, VI_V)
        cr = VS if named else 0
        v = g + cr
        reset = creator
        if reset:
            v = 0
        liv = F(VI_V) if cand and not reset else 0
        post = v + liv
        old = 0 if creator else g + named * VS
        # undo
        if creator:
            und = "snapshot 0 &#x2192; 0"
            restored = 0
        else:
            x = post - liv - cr
            restored = pre_image(x, VI_V)
            und = "%s%s = %s &#x2192; pre-image <b>%s</b>" % (nb(post), (" &#x2212; %d" % liv if liv else "") + (" &#x2212; %s" % nb(cr) if cr else ""),
                                                              nb(x), nb(restored))
        assert restored == pre
        if t == "t1" and node == 3:
            assert post == 2100 + VS == 3100 and old == 5100
        if t == "t2":
            assert post == 105 + VS + 20 == 1125
        tn = {"t1": "a_node_named_by_several_transactions_gets_one_credit_and_undo_removes_one",
              "t2": "the_liveness_credit_goes_to_the_candidate_and_undo_removes_it"}[t]
        sep = ' class="sep"' if (node == 7) else ""
        out.append('<tr%s data-tip="%s"><td class="n">node %d%s</td><td class="m">%s</td><td class="m">+%s &#x2192; %s<small>min(&#x230A;%s&#xB7;50/1000&#x230B;, 1000)</small></td>'
                   '<td class="m new">%s</td><td class="%s">%s</td><td class="m new">%s</td><td class="res">%s</td><td class="old">%s</td><td class="undo">%s</td></tr>'
                   % (sep, attr("From vote test " + tn + " (vote_scale 1000, vote_interest 50)."), node, " (creator)" if creator else "",
                      nb(pre), nb(bump(pre, VI_V)), nb(g), nb(pre),
                      ("named %d&#xD7; &#x2192; +%s" % (named, nb(VS))) if named else "not named",
                      "zero" if reset else "na", "&#x2192; 0" if reset else "&#x2014;",
                      ("+%d (candidate)" % liv) if liv else ("&#x2014;" if not cand else "skipped"), nb(post), nb(old), und))
    return "".join(out)


SKIPS = [("creator of <i>s</i> (node 2, empty block by node 2)", "0", "reset first: <code>reset_by</code> returns 0"),
         ("the deviation&#x2019;s originally-top node (node 3 at 400; block by 5 names 3, snapshot 420)", "0", "DEC-342, by the same return"),
         ("the fact block&#x2019;s equivocator (node 3, snapshot 420)", "0", "the twin reset, same return"),
         ("credit-excluded (node 3 at 400, empty block)", "420", "interest 400 &#x2192; 420, no F (<code>liveness_target</code>)"),
         ("an id &#x2265; <code>MAX_NODES</code>", "unchanged", "<code>liveness_target</code> drops it silently"),
         ("<code>vote_interest = 0</code>", "0", "no interest, no F")]


def skip_rows():
    return "".join('<tr><td>%s</td><td class="res">%s</td><td>%s</td></tr>' % r for r in SKIPS)


# the W6 harness: H = 3, the registry default vote_interest 100 (the blockchain test configurations declare none)
_CR = "\n".join(show(BC, HEAD[BC], "src/api/tests/crediting.rs"))
_CRT = Bodies(show(BC, HEAD[BC], "src/api/tests/crediting.rs"))
_MODT = "\n".join(show(BC, HEAD[BC], "src/api/tests/mod.rs"))
assert "TEST_VOTE_INTEREST" not in _MODT and "parameter::VOTE_INTEREST" not in _MODT, "the suite declares no vote_interest"
assert "const TEST_W: u32 = 16;" in _MODT and "const TEST_H: u32 = 8;" in _MODT
assert "spec_of(parameter::VOTE_INTEREST, 1, true, 100)," in src(CF, "src/lib.rs")
VI_B = 100
assert F(VI_B) == 10
_FIX = src(BC, "src/api/tests/fixtures.rs")
assert "    av + (av / 10).min(1000)\n" in _FIX and all(grow(av, VI_B) == av + min(av // 10, 1000) for av in range(0, 30000, 7))
assert grow(1000, VI_B) == 1100 and grow(1100 + 1000, VI_B) == 2310 and grow(10, VI_B) == 11 and grow(20, VI_B) == 22
_lt = _CRT["the_liveness_credit_reaches_the_creator_of_s_minus_h"]
for _k in ("register(3, b2.view().hash(), 1, NODE_ONE_KEY)", "votes_for(4, 1, 1, 70)", "assert_eq!(bc.vote_engine.accumulated_vote_of(0), 10);",
           "assert_eq!(bc.liveness_candidate(NONE_REF, 2, 0), Ok(None), \"s < H\");", "assert_eq!(bc.liveness_candidate(b4_idx, 4, 0), Ok(Some(0)));",
           "assert_eq!(bc.liveness_candidate(b3_idx, 3, 0), Ok(Some(0)), \"s = H\");",
           "assert_eq!(bc.liveness_candidate(b4_idx, 4, 5), Ok(None));", "same_projection(&bc, &replica, \"the liveness credit undone\");"):
    assert _k in _lt, _k
H6 = 3
CHAIN = [(0, 0, "genesis #0"), (1, 0, "genesis #1 (config)"), (2, 0, "transfer"), (3, 0, "registers node 1"), (4, 1, "votes for node 1")]


def chain_table():
    cr = {s: c for s, c, _ in CHAIN}
    rows = {"blk": [], "cr": [], "pl": [], "sh": [], "cand": [], "out": []}
    for s, c, what in CHAIN:
        rows["blk"].append("<th>#%d</th>" % s)
        rows["cr"].append("<td>node %d</td>" % c)
        rows["pl"].append("<td><small>%s</small></td>" % what)
        if s < H6:
            rows["sh"].append('<td class="skip">s &lt; H</td>')
            rows["cand"].append('<td class="skip">None</td>')
            rows["out"].append('<td class="skip">&#x2014;</td>')
        else:
            k = s - H6
            rows["sh"].append("<td>#%d</td>" % k)
            rows["cand"].append("<td>node %d</td>" % cr[k])
            if cr[k] == c:
                rows["out"].append('<td class="skip" data-tip="%s">reset as the creator of #%d: 0</td>' % (
                    attr("apply_value_for returns the creator's reset 0 before the liveness credit."), s))
            else:
                rows["out"].append('<td class="hit" data-tip="%s">node %d: 0 + %d = %d</td>' % (
                    attr("Node 0 was reset at #3 (its own block); at #4 interest on 0 is 0, no vote names it, F = ceil(1000 / 100) = 10 at the default vote_interest."), cr[k], F(VI_B), F(VI_B)))
    lab = {"blk": "block <i>s</i>", "cr": "creator", "pl": "payload", "sh": "<i>s</i> &#x2212; H", "cand": "candidate (creator of <i>s</i> &#x2212; H)",
           "out": "liveness credit"}
    body = "".join('<tr><td>%s</td>%s</tr>' % (lab[k], "".join(rows[k])) for k in ("cr", "pl", "sh", "cand", "out"))
    return '<table class="chn"><thead><tr><th>%s</th>%s</tr></thead><tbody>%s</tbody></table>' % (lab["blk"], "".join(rows["blk"]), body)


# --------------------------------------------------------------------------- worked example 2: the credit and the source
_FWT = Bodies(show(BC, HEAD[BC], "src/api/tests/forward.rs"))
_ACT = Bodies(show(BC, HEAD[BC], "src/api/tests/acquisition.rs"))
_rf = _FWT["registration_fee_reaches_the_creator_when_the_initializer_is_unseeded"]
assert "balance_block(100, cfg_hash, &[(0, 1_000, 0, 0)], 4)" in _rf and "1_101," in _rf and 1000 + 100 + 1 == 1101
_s1 = _ACT["a_sequence_one_transaction_block_gets_the_ordinary_fr36_credit"]
assert "rewarded_test_chain(5)" in _s1 and "1_000 + 5 + 5 + 100," in _s1 and "genesis_zero_block(1_000)" in _s1
_rb = _CRT["a_replay_bearing_block_pays_the_reward_once_and_undoes_it"]
assert _rb.count("before + 100") == 2 and "&[&carry_a, &carry_b]" in _rb and "transfer(2, b1.view().hash(), 0, 10)" in _rb
assert "NodeTransfer::new_signed(0, seq - 1, 0, receiver, amount, 1, 0, &signer)" in src(BC, "src/api/tests/fixtures.rs")   # fee 1
_bb = _FWT["balance_block_repeats_the_pre_state_in_ready"]
assert ".add_literal(parameter::MINING_REWARD, &3u32.to_le_bytes())" in _bb and "balance + 3 + 100," in _bb and "mined_balance_block(4, prev, &[(owner, balance, votes, 0)], 1, 3)" in _bb
_ut = Bodies(show(BC, HEAD[BC], "src/api/tests/utxo.rs"))["utxo_output_is_not_paid_out_as_fee"]
assert "rewarded_test_chain(7)" in _ut and 'assert_eq!(bc.node_info.balance_of(3), 7, "mined 7, fee 0");' in _ut
assert "spec_of(parameter::REPLAY_BLOCK_REWARD, 8, false, 100)," in src(CF, "src/lib.rs")
CREDITS = [
    ("registration_fee_&#x200B;reaches_the_creator_&#x200B;when_the_initializer_&#x200B;is_unseeded", "window-anchored FR3 pass; reward literal 0 (default)",
     [("#100 balance block, node 0", "seeded 1&#xA0;000", 0, 0, 100, "1&#xA0;100"), ("#101 registration (fee 1)", "", 0, 1, 0, "<b>1&#xA0;101</b>")]),
    ("a_sequence_one_&#x200B;transaction_block_gets_&#x200B;the_ordinary_fr36_credit", "genesis-anchored FR3 pass; <code>mining_reward</code> literal 5",
     [("#0 genesis mint", "1&#xA0;000", None, None, None, "1&#xA0;000"), ("#1 transfer (fee 0)", "", 5, 0, 0, "1&#xA0;005"),
      ("#2 chain-config block", "", 5, 0, 100, "<b>1&#xA0;110</b>")]),
    ("a_replay_bearing_&#x200B;block_pays_the_reward_&#x200B;once_and_undoes_it", "Ready; reward 0",
     [("#2 balance block", "", 0, 0, 100, "+100, undo = replica"), ("#2 two carry-forwards (5, 6)", "", 0, 0, 100, "+100 once, undo = replica"),
      ("#2 self-transfer of 10 (fee 1, paid to itself)", "", 0, 1, 0, "net 0")]),
    ("balance_block_&#x200B;repeats_the_pre_state_&#x200B;in_ready", "Ready; <code>mining_reward</code> literal 3 (review patch)",
     [("#4 balance block, matching snapshot", "", 3, 0, 100, "balance + 103")]),
    ("utxo_output_&#x200B;is_not_paid_out_&#x200B;as_fee", "FR3 pass; <code>mining_reward</code> literal 7 (review patch); creator node 3",
     [("#101 balance 100 &#x2192; one UTXO output of 100", "node 3: 0", 7, 0, 0, "<b>7</b>")]),
]


def credit_rows():
    out = []
    for t, path, rows in CREDITS:
        for i, (blk, seed, m, f, r, after) in enumerate(rows):
            cells = ('<td class="m">%s</td><td class="m">%s</td><td class="m new">%s</td><td class="m">%s</td>'
                     % ("&#x2014;" if m is None else m, "&#x2014;" if f is None else f, "&#x2014;" if r is None else ("+%d" % r if r else "0"),
                        "&#x2014;" if m is None else "+%d" % (m + f + r)))
            out.append('<tr%s>%s<td>%s%s</td>%s<td class="res">%s</td></tr>'
                       % (' class="sep"' if i == 0 else "",
                          ('<td rowspan="%d" class="m"><small>%s</small><small>%s</small></td>' % (len(rows), t, path)) if i == 0 else "",
                          blk, ("<small>%s</small>" % seed) if seed else "", cells, after))
    return "".join(out)


# the size-dependent reward: 10 * GETCHAININFO 1
for _k in ("0x71,", "chain_info::REGISTERED_NODE_COUNT,", "0x10,", "10,", "0x42,", "0x01,"):
    assert _k in _CR.split("const REWARD_PER_NODE_PROGRAM")[1][:200], _k
_vm = open(WS + "/moonblokz-vm/src/lib.rs", encoding="utf-8").read()
for _k in ("pub const GETCHAININFO: u8 = 0x71;", "pub const PUSH_U8: u8 = 0x10;", "pub const MUL: u8 = 0x42;", "pub const RET: u8 = 0x01;",
           "pub const GETCONFIG: u8 = 0x70;"):
    assert _k in _vm, _k
_sz = _CRT["a_size_dependent_reward_is_judged_at_the_pre_state"]
for _k in ("registration_with_reward(2, b1.view().hash(), 1, 10)", "transfer_with_mined(3, b2.view().hash(), 10)",
           "transfer_with_mined(3, b2.view().hash(), 20)", "assert!(joiner.vote_engine == g.vote_engine", "for block in [&stale, &b2, &b1, &b0] {",
           "assert_eq!(head_of(&refusing), (2, b2.view().hash()));", "refusing.blocks.find(3, &stale.view().hash()).is_none(),"):
    assert _k in _sz, _k
_dc = _CRT["a_declined_chain_info_read_skips_the_check"]
for _k in ("transfer_with_mined(2, b1.view().hash(), 999)", "!g.mined_amount_mismatch(&wrong.view(), false)",
           "assert!(!g.mined_amount_mismatch(&zero.view(), false));", "literal.mined_amount_mismatch(&wrong.view(), false)"):
    assert _k in _dc, _k
_ns = _CRT["a_nested_decline_is_recorded"]
assert 'assert_eq!(reward, 100, "the nested price fell through to its default");' in _ns and 'assert_eq!(reward, 10, "one node: 10");' in _ns
assert "spec_of(parameter::REGISTRATION_PRICE" in src(CF, "src/lib.rs") and re.search(r"spec_of\(parameter::REGISTRATION_PRICE, \d+, true, 100\)", src(CF, "src/lib.rs"))
reward = lambda count: 10 * count
SRCROWS = [
    ("#2 registers node 1", "0", "served", "1", reward(1), "10", "ok", "accepted (genesis node and joiner)"),
    ("#3 transfer", "1", "served", "2", reward(2), "10", "no", "<code>MinedAmountMismatch</code> (the stale value of #2&#x2019;s position)"),
    ("#3 transfer", "1", "served", "2", reward(2), "20", "ok", "accepted; joiner agrees on head, watermark, balances, keys, votes"),
    ("#3 transfer, at a genesis-anchored joiner", "1", "served", "2", reward(2), "10", "no", "deleted in the FR3 pass; the joiner goes Ready on #2"),
    ("#2 transfer", "0", "declined", "None &#x2192; decline recorded", "falls through to 0", "999", "na", "skipped (not judged)"),
    ("#2 transfer", "0", "declined", "None &#x2192; decline recorded", "falls through to 0", "0", "na", "skipped &#x2014; the fall-through 0 is not a match either"),
    ("#2 transfer, literal chain (reward 0)", "0", "declined", "never asked", "0", "1", "no", "<code>MinedAmountMismatch</code>: a literal is always checked"),
]


def src_rows():
    return "".join('<tr><td>%s</td><td class="m">%s</td><td class="m %s">%s</td><td class="m">%s</td><td class="m new">%s</td><td class="m">%s</td><td class="%s">%s</td></tr>'
                   % (b, w, "ok" if s == "served" else "na", s, c, r, m, o, out) for b, w, s, c, r, m, o, out in SRCROWS)


SITES = [
    ("y", "Ready head extension", "direct intake and stored child", "served", "a_wrong_mined_amount_is_refused_in_ready_and_at_tier_two"),
    ("y", "Switch replay", "<code>apply_stored_child</code>, complete", "served", "no fixture of its own (same derive_block)"),
    ("y", "Genesis-anchored FR3 pass", "<code>Projection::complete</code>", "served", "a_size_dependent_reward_is_judged_at_the_pre_state; a_wrong_mined_amount_is_deleted_by_the_fr3_pass"),
    ("y", "Proposer (head post-state)", "<code>chain_info_at_head</code>: FR29 delay, post-deviation <code>mined_amount</code>", "served in Ready",
     "the_post_deviation_header_carries_the_mining_reward"),
    ("n", "Window-anchored FR3 pass", "every position (DEC-340)", "declined", "unit level only: a_declined_chain_info_read_skips_the_check"),
    ("n", "Side-block Tier 2", "<code>tier2_check</code>", "declined", "a_wrong_mined_amount_is_refused_in_ready_and_at_tier_two (literal)"),
    ("y", "Tail obligation (Ready, FR12)", "<code>tail_obligation(.., true)</code>", "served", "a_chain_info_custodian_fee_binds_the_tail_classification"),
    ("n", "Tail obligation (window-anchored pass)", "<code>tail_obligation(.., false)</code>", "declined &#x2192; not judged", "the same test, declined arm"),
]


def sites():
    return '<div class="sites s4">%s</div>' % "".join(
        '<div class="site %s" data-tip="%s"><b>%s</b>%s<span class="v">%s</span></div>' % (c, attr("Test: " + t), h, "<small>%s</small>" % s, v)
        for c, h, s, v, t in SITES)


# --------------------------------------------------------------------------- worked examples A / B
_ENT = Bodies(show(CF, HEAD[CF], "tools/config-encoder/src/lib.rs"))
NSTAR = lambda vs, vi: -(-(5 * vs) // vi)
assert NSTAR(1000, 100) == 50 and NSTAR(1000, 50) == 100 and NSTAR(1000, 49) == 103 and NSTAR(5101, 255) == 101
assert 'assert_eq!(report.n_star, Some(50), "5 · 1000 / 100 (DEC-343)");' in _ENT["the_defaults_report_n_star_50_and_no_warning"]
_ns_t = _ENT["the_expected_network_size_is_measured_against_n_star"]
assert 'founder_report("", Some(49))' in _ns_t and "n_star: 50" in _ns_t and 'founder_report("", Some(50))' in _ns_t
_lj = _ENT["a_literal_is_judged_even_when_the_other_parameter_is_a_program"]
assert "vote_scale = {\\n    PUSH_U16 1000\\n    RET\\n}\\nvote_interest = 0\\n" in _lj and "FounderWarning::InterestZero" in _lj
assert 'founder_report("vote_interest = {\\n    PUSH_U8 9\\n    RET\\n}\\n", Some(5))' in _ENT["a_program_valued_vote_parameter_is_not_evaluated"]
assert "assert_eq!(report.n_star, Some(103));" in _ENT["each_founder_warning_fires_on_its_condition"]
assert "assert_eq!(report.n_star, Some(101));" in _ENT["each_founder_warning_fires_on_its_condition"]
FOUNDER = [
    ("(empty: defaults)", "1000", "100", "10.0 %", nb(NSTAR(1000, 100)), "&#x2014;", "none"),
    ("<code>vote_interest = 49</code>", "1000", "49", "4.9 %", nb(NSTAR(1000, 49)), "&#x2014;", "InterestBelowFivePercent"),
    ("<code>vote_scale = 5101</code>, <code>vote_interest = 255</code>", "5101", "255", "4.999 %", nb(NSTAR(5101, 255)), "&#x2014;",
     "VoteScaleAbove5100, InterestBelowFivePercent"),
    ("<code>vote_interest = 0</code>", "1000", "0", "0", "not reported", "&#x2014;", "InterestZero"),
    ("(defaults), <code>--network-size 49</code>", "1000", "100", "10.0 %", nb(NSTAR(1000, 100)), "49", "NetworkBelowNStar"),
    ("(defaults), <code>--network-size 50</code>", "1000", "100", "10.0 %", nb(NSTAR(1000, 100)), "50", "none (at N* the interest protects)"),
    ("<code>vote_interest = { PUSH_U8 9; RET }</code>", "1000", "program", "&#x2014;", "not reported", "5", "NotEvaluated(vote_interest) only"),
    ("<code>vote_scale = { PUSH_U16 1000; RET }</code>, <code>vote_interest = 0</code>", "program", "0", "&#x2014;", "not reported", "&#x2014;",
     "NotEvaluated(vote_scale), <b>InterestZero</b> (code-review patch: was NotEvaluated only)"),
]


def founder_rows():
    return "".join('<tr><td>%s</td><td class="m">%s</td><td class="m">%s</td><td class="m">%s</td><td class="m new">%s</td><td class="m">%s</td><td>%s</td></tr>' % r
                   for r in FOUNDER)


_cf = _CRT["a_chain_info_custodian_fee_binds_the_tail_classification"]
assert "(&[Ok(5), Ok(5)][..], TailObligation::None)" in _cf and "(&[Ok(60), Ok(40)][..], TailObligation::Utxo)" in _cf
assert "spec_of(parameter::CUSTODIAN_FEE, 8, true, 1)," in src(CF, "src/lib.rs")
TAILS = [("5, 5", "10 (10 &#xB7; 1 node)", "<code>None</code>: no output &gt; 10", "<code>Utxo</code> (5 &gt; 1)", "<code>None</code> (not judged)"),
         ("60, 40", "10", "<code>Utxo</code>: 60 &gt; 10", "<code>Utxo</code>", "<code>None</code> (not judged)")]


def tail_rows():
    return "".join('<tr><td class="m">%s</td><td class="m">%s</td><td class="new">%s</td><td class="old">%s</td><td>%s</td></tr>' % r for r in TAILS)


# --------------------------------------------------------------------------- API, ACs, tests, mutants
API_ROWS = [
    ("<code>VoteEngine::apply_block(&amp;mut self, block, credit_excluded, liveness: Option&lt;u32&gt;)</code>", "changed, public (vote)",
     "New third argument: the creator of <i>s</i> &#x2212; H when the liveness credit is due; the engine applies its own exclusions. One credit per named node.", "Story 7.2 (DEC-176, DEC-178)"),
    ("<code>VoteEngine::undo_block(.., liveness: Option&lt;u32&gt;)</code>", "changed, public (vote)", "The exact inverse with the same candidate.", "Story 7.2"),
    ("<code>ActiveConfig::mining_reward(&amp;self) -&gt; u32</code>", "new, public (configuration)", "ID 5 resolved; may be a program (a check).", "Story 7.2 (AC6)"),
    ("configuration ID 7 <code>vote_interest</code>", "registry default changed", "5 &#x2192; <b>100</b> (10&#xA0;% per block at vs 1000; F = 10, N* = 50). The dev-story set 50; "
     "DEC-343 raised it after the review.", "Story 7.2 (DEC-176 b, amended by DEC-343)"),
    ("configuration ID 28 <code>replay_block_reward</code>", "registry changed", "Literal-only (<code>bytecode_allowed</code> false; <code>APPLIED_AMOUNT_IDS</code>, "
     "compile-time); default 100 unchanged.", "Story 7.2 (DEC-341)"),
    ("<code>founder_report(source, network_size: Option&lt;u64&gt;) -&gt; Result&lt;FounderReport, EncodeError&gt;</code>, <code>FounderWarning</code>, <code>FounderReport</code>",
     "new, public (config-encoder)", "N* and five warning kinds; <code>--network-size N</code> on the CLI.", "Story 7.2 (DEC-179)"),
    ("<code>ValidationReason::MinedAmountMismatch</code>", "new variant, crate-private", "Evidence from <code>derive_block</code> and <code>tier2_check</code>.", "Story 7.2"),
    ("<code>mined_amount_mismatch(&amp;self, view, served) -&gt; bool</code>, <code>liveness_candidate(&amp;self, idx, seq, seed_from) -&gt; Result&lt;Option&lt;u32&gt;, ()&gt;</code>",
     "new, <code>pub(super)</code>", "The check with the rule-5 skip; the <i>s</i> &#x2212; H read.", "built; 7.3 binds IDs 24&#x2013;26 to the same source"),
    ("<code>transaction_fee(tx, is_genesis_zero) -&gt; u64</code>, <code>replay_reward(config, view) -&gt; u64</code>", "new, <code>pub(super)</code>", "One fee definition (D30); the FR36(c) amount.", "built"),
    ("<code>projection_chain_info(served) -&gt; ProjectionChainInfo</code>; <code>ProjectionChainInfo::declined()</code>", "new / renamed, <code>pub(super)</code>",
     "The source over the projections as they stand (the per-block pre-state inside a step); the type was <code>ChainInfoAtHead</code>. Replaced the dev-story&#x2019;s "
     "<code>chain_info_pre_state</code> / <code>chain_info_served</code> (review).", "built; 7.3, 7.6 consumers"),
    ("<code>tail_obligation(&amp;self, dropped, served)</code>", "signature changed, <code>pub(super)</code>", "The custodian fee bound at the pre-state.", "Story 7.1 &#x2192; 7.2"),
    ("<code>post_deviation_header</code>", "visibility <code>pub(super)</code>", "For the test; writes the reward.", "Story 7.2"),
    ("<code>is_replay_bearing</code>, <code>carries_carry_forward</code>", "new, <code>pub(crate)</code> (snake_chain)", "FR36(c) predicate; the shared carry-forward test.", "built; 9.x replay generators"),
]

AC_ROWS = [
    ("AC1", "ID 7 default 50, first", "Registry 5 &#x2192; 50; the four pinning tests follow; suites re-run, fixtures updated with a note, <b>not</b> by declaring ID 7 = 5.",
     "configuration <code>REGISTRY</code>: <b>100</b> now (DEC-343 amended the story&#x2019;s 50); the blockchain test configurations declare no <code>vote_interest</code>",
     "<code>empty_override_set_resolves_every_default</code>, the trap / fuel tests and <code>code_baked_defaults_reproduce_the_retired_stub</code> (100); "
     "<code>the_defaults_report_n_star_50_and_no_warning</code>; the whole blockchain suite at the default. The dev-story&#x2019;s vi-5 pinning was resolved by review decision 1."),
    ("AC2", "Per-target credit cap", "One credit per named node; carry-forwards uncounted; credit-excluded drops it; preflight and undo subtract one.",
     "vote <code>apply_value_for</code>, <code>credited</code>, <code>undo_value_for</code>",
     "<code>a_node_named_by_several_transactions_&#x2026;</code> (3&#xA0;100, not 5&#xA0;100), <code>a_creator_naming_itself_twice_still_ends_at_zero</code>; "
     "the twin / fact / switch / forward fixtures follow (3&#xA0;015 &#x2192; 1&#xA0;100, 5&#xA0;025 / 3&#xA0;015 &#x2192; 1&#xA0;100 / 0, 2&#xA0;000 &#x2192; 1&#xA0;000)"),
    ("AC3", "Liveness credit", "F to the creator of <i>s</i> &#x2212; H after the resets, with five skips; engine API; one header read in the derive, the undo&#x2019;s "
     "preparation and the rewind; <code>None</code> below H and below <i>a</i> + H in a window-anchored pass; local failure.",
     "vote <code>liveness_target</code>, <code>liveness_credit</code>; blockchain <code>liveness_candidate</code>, <code>creator_of_retained</code>, "
     "<code>BlockDerivation.liveness</code>, <code>reads_hold</code>, <code>undo_active_head</code>, <code>vote_step</code>",
     "vote: four liveness tests; blockchain: <code>the_liveness_credit_reaches_the_creator_of_s_minus_h</code> (the exact s = H boundary and the whole-projection undo, both review patches), "
     "<code>an_unreadable_liveness_ancestor_is_local</code>; rewind via the evidence tests M4 killed. <b>Not built:</b> a blockchain-level D7 case with the rewind; "
     "the window-anchored skip end to end (unit: <code>liveness_candidate(b4, 4, 5) = None</code>; M5 killed by the FR2 tests)."),
    ("AC4", "Pre-state chain-info source", "Decline record; built before registrations; served iff complete; rule-5 skip; mining_reward and custodian_fee bound; FR29 delay "
     "and post-deviation header at the head; the joiner test; nested decline.",
     "<code>ProjectionChainInfo</code>, <code>projection_chain_info</code>, <code>mined_amount_mismatch</code>, <code>tail_obligation</code>, <code>approval_step</code>, "
     "<code>post_deviation_header</code>",
     "five <code>crediting.rs</code> tests (figure 3, example B), the joiner&#x2019;s refusal of a stale reward added by the review. <b>Not built end to end:</b> a "
     "window-anchored joiner with a chain-info reward (deferred-work)."),
    ("AC5", "FR36(c) replay reward", "Predicate by bytes shared with the FR48 binding; credit + overflow + inverse; one fee definition; doc fix; tests.",
     "<code>is_replay_bearing</code>, <code>carries_carry_forward</code>, <code>replay_reward</code>, <code>transaction_fee</code>",
     "<code>a_replay_bearing_block_pays_the_reward_once_and_undoes_it</code>, <code>a_replay_reward_that_overflows_the_creator_is_invalid</code>, "
     "<code>replay_block_reward_is_literal_only</code>; M3, M7, M9 killed. The approval-run attribution test was not added."),
    ("AC6", "<code>mined_amount = mining_reward</code>", "Accessor; evidence before the payload; Tier 2 with the declined source; fixtures declare a reward; negative tests on every site.",
     "configuration <code>mining_reward</code>; <code>derive_block</code> (d), <code>tier2_check</code>; fixtures <code>rewarded_test_chain</code>, <code>*_mined</code>",
     "Ready direct and stored child, Tier 2, FR3: the two <code>a_wrong_mined_amount_&#x2026;</code> tests; M1, M2, M10 killed. Switch replay: no separate fixture. "
     "The credit tests the review found zeroing the header now declare the reward (<code>utxo_output_is_not_paid_out_as_fee</code> 7, "
     "<code>balance_block_repeats_the_pre_state_in_ready</code> 3)."),
    ("AC7", "Late-node penalty", "Moved to Story 7.7 (DEC-336).", "&#x2014;", "&#x2014;"),
    ("AC8", "config-encoder founder warnings", "N*, four warnings, not-evaluated, <code>--network-size</code>, stderr, bytes unchanged.",
     "<code>founder_report</code>, <code>FounderWarning</code>, <code>main.rs</code>", "five founder tests (example A); the &#x201C;bytes unchanged&#x201D; assert compares <code>encode</code> with itself"),
    ("AC9", "Verification items", "FR35 triggers, seed-source restore, watermark, FR6 invariant, deferred-work 669 (with a test), NFR5.", "Completion Notes",
     "669 closed <b>by argument, no test</b> (review decision 2: accepted as an assumption, panel); <code>same_projection</code> in <code>crediting.rs</code>"),
    ("AC10", "Measurements", "Before / after per scheme, same path.", "the two footprint JSONs", "the footprint panel"),
    ("AC11", "Knowledge base", "DEC-336..342 and the status updates; PRD, specification, operating model, risk register.", "moonblokz-info PR #96, six commits (DEC-343 and I-08 included)",
     "listed under Tests and knowledge base"),
    ("AC12", "Gates", "Tests, clippy, Miri, dependency graph, fmt, builds, footprint per scheme.", "every touched repository",
     "blockchain 607 / 607, vote 71 / 71, configuration 72 + 1, config-encoder 32 per scheme (after the review and DEC-343); clippy 0; Miri <code>init_</code> 6/6 and 2/2; fmt"),
]
AC_SHORT = {"AC1": "vote_interest 50", "AC2": "one credit per named node", "AC3": "liveness credit", "AC4": "pre-state chain-info source",
            "AC5": "replay reward", "AC6": "mined_amount = mining_reward", "AC8": "founder warnings", "D6": "ID 28 literal-only"}

TEST_DESC = {
    (VT, "a_node_named_by_several_transactions_gets_one_credit_and_undo_removes_one"):
        ("Node 3 at 2000 named by three transactions, node 5 by one (vi 50): 3100 and 1000; undo restores every slot.", "AC2"),
    (VT, "a_creator_naming_itself_twice_still_ends_at_zero"): ("Creator 1 named twice and node 2 once: 0 and 1000; undo to all zeros.", "AC2"),
    (VT, "the_liveness_credit_goes_to_the_candidate_and_undo_removes_it"): ("Node 7 at 100, named once, candidate 7: 105 + 1000 + 20 = 1125; undo exact.", "AC3"),
    (VT, "the_liveness_credit_is_the_smallest_vote_that_earns_interest"): ("At vi 30, F = 34 and 34 grows to 35 (33 would earn nothing).", "AC3"),
    (VT, "the_liveness_credit_skips_every_excluded_candidate"):
        ("Candidate = creator of s, a deviation's top node, a fact equivocator, credit-excluded, beyond MAX_NODES, vi = 0: no F; each undo exact.", "AC3"),
    (VT, "a_liveness_credit_that_would_overflow_fails_closed"): ("u32::MAX - 1010 grows to u32::MAX - 10; +20 overflows; nothing applied.", "AC3"),
    (BC, "a_wrong_mined_amount_is_refused_in_ready_and_at_tier_two"):
        ("Reward 0: mined 7 at direct intake refused, nothing stored; a side block with 9 refused at Tier 2 before it is written; a stored child with 7 deleted when its parent arrives.", "AC6"),
    (BC, "a_wrong_mined_amount_is_deleted_by_the_fr3_pass"): ("Genesis-anchored mesh join: #2 with mined 7 deleted, Ready on #1.", "AC6"),
    (BC, "a_size_dependent_reward_is_judged_at_the_pre_state"):
        ("Reward 10 * GETCHAININFO 1: #2 carries 10, #3 20 (a stale 10 refused); a genesis-anchored joiner reaches the same head, watermark, balances, keys and votes; "
         "a joiner given the stale #3 deletes it in its pass and goes Ready on #2 (review patch).", "AC4"),
    (BC, "a_declined_chain_info_read_skips_the_check"):
        ("Served: 999 and 0 judged; declined: both skipped; a literal reward is judged even under a declined source.", "AC4"),
    (BC, "a_nested_decline_is_recorded"): ("Reward = GETCONFIG(price = 10 * GETCHAININFO 1): declined gives 100 with declined() true; served gives 10.", "AC4"),
    (BC, "the_post_deviation_header_carries_the_mining_reward"): ("One registered node: the proposer's post-deviation header carries 10.", "AC4"),
    (BC, "a_replay_bearing_block_pays_the_reward_once_and_undoes_it"):
        ("Balance block +100; two carry-forwards +100 once; both undone equal a replica; a self-transfer nets 0; genesis holds the mint only.", "AC5"),
    (BC, "a_replay_reward_that_overflows_the_creator_is_invalid"): ("Mint u64::MAX - 50, a balance block's 100 reward: BalanceOverflow.", "AC5"),
    (BC, "the_liveness_credit_reaches_the_creator_of_s_minus_h"):
        ("W6 (H 3, the default vi 100): at #3 (s = H) the candidate is Some(0) but it is #3's own creator, so no credit; node 0 +10 at #4; None below H and below "
         "seed_from; the undo restores the whole projection of a replica stopped at #3 (review patch: the s = H boundary and the whole-projection check).", "AC3"),
    (BC, "an_unreadable_liveness_ancestor_is_local"): ("Block #0's slot unreadable: #3 stays Stored, never refused as evidence.", "AC3"),
    (BC, "a_chain_info_custodian_fee_binds_the_tail_classification"):
        ("Fee 10 * GETCHAININFO 1: outputs [5,5] owe nothing, [60,40] owe a carry-forward; declined, neither is judged (killed M8).", "AC4"),
    (CF, "mining_reward_resolves_its_default_a_literal_and_a_program"): ("The accessor: default 0, literal 100, program 7.", "AC6"),
    (CF, "replay_block_reward_is_literal_only"): ("A program for ID 28 is BytecodeNotPermitted; a literal 250 is accepted and resolves.", "D6"),
    (CF, "the_defaults_report_n_star_50_and_no_warning"): ("Empty source: N* = 50 (5 * 1000 / 100, the DEC-343 default), no warning.", "AC8"),
    (CF, "each_founder_warning_fires_on_its_condition"): ("vi 49: N* 103 and below-5 %; vs 5101 / vi 255: N* 101 and two warnings; vi 0: InterestZero, no N*.", "AC8"),
    (CF, "the_expected_network_size_is_measured_against_n_star"): ("--network-size 49 warns (below N* = 50), 50 does not.", "AC8"),
    (CF, "a_literal_is_judged_even_when_the_other_parameter_is_a_program"):
        ("vote_scale a program, vote_interest = 0: no N*, NotEvaluated(vote_scale) and InterestZero (review patch).", "AC8"),
    (CF, "a_program_valued_vote_parameter_is_not_evaluated"): ("A program for vote_interest: no N*, only NotEvaluated.", "AC8"),
    (CF, "warnings_change_neither_the_verdict_nor_the_bytes"):
        ("vi 1 warns and still encodes; encode equals encode (determinism, not with-vs-without); a parse error surfaces.", "AC8"),
    (CF, "a_program_for_the_replay_block_reward_is_refused"): ("The encoder refuses a program for ID 28 (line 1, literal-only).", "D6"),
}

_MR = open(MUTRES, encoding="utf-8").read()
MUTANTS = [
    ("M1", "The mined check off", "mined_amount = mining_reward (AC6)", "killed"),
    ("M2", "The declined skip off", "rule-5 skip (DEC-340)", "killed"),
    ("M3", "The replay reward always 0", "FR36(c) (AC5)", "killed"),
    ("M4", "No liveness candidate passed to the engine", "liveness credit; rewind agreement (AC3)", "killed"),
    ("M5", "The <i>a</i> + H skip off", "window-anchored zone (DEC-210)", "killed"),
    ("M6", "A failed <i>s</i> &#x2212; H read ignored", "local, never silent (DEC-339)", "killed"),
    ("M7", "The undo drops the reward", "exact inverse (AC5)", "killed"),
    ("M8", "A declined custodian fee ignored", "tail binding skip (AC4)", "survived in the run; killed after <code>a_chain_info_custodian_fee_binds_&#x2026;</code> (a4ee3a1)"),
    ("M9", "A carry-forward block not replay-bearing", "replay predicate (AC5)", "killed"),
    ("M10", "Tier-2 mined check off", "Tier 2 (AC6)", "killed"),
    ("V1", "Intended: cap off. Written: <code>+ vs&#xB7;0 + vs</code>", "one credit per node (AC2)", "equivalent (the mutant changed nothing); the cap is pinned by the 3&#xA0;100 assert, not by a mutant"),
    ("V2", "The explicit reset skip in <code>liveness_target</code> replaced by &#x201C;not the creator&#x201D;", "D7 skip (DEC-342)",
     "survived: the check was unreachable; removed (vote cec93cc)"),
    ("V3", "The liveness undo off", "exact inverse (AC3)", "killed"),
]
for _m, _, _, _r in MUTANTS:
    _line = next(l for l in _MR.split("\n") if l.startswith(_m + " "))
    assert ("KILLED" in _line) == (_r == "killed"), (_m, _line)

# --------------------------------------------------------------------------- implemented algorithms
_STEP = src(BC, "src/api/step.rs")
_dv = _STEP[_STEP.index("    pub(super) fn derive_block("):]
_order = ["self.check_run_rules(view, idx, projection)?;", "match self.verify_block_creator_signature(view) {",
          "if !is_genesis && self.mined_amount_mismatch(view, projection.complete) {", ".liveness_candidate(idx, seq, projection.vote_seed_from)",
          "replay_reward: replay_reward(&self.chain_config, view),", "match view.payload_type() {", ".and_then(|credit| credit.checked_add(derivation.replay_reward))"]
_pos = [_dv.index(k) for k in _order]
assert _pos == sorted(_pos), _pos
_cm = _STEP[_STEP.index("    pub(super) fn commit_block("):]
_order = ["if !drop.reads_hold(view, derivation.liveness) {", ".apply_block(v, |node| drop.excluded(node), derivation.liveness)",
          "view.mined_amount() as u64 + derivation.total_fees + derivation.replay_reward,"]
_pos = [_cm.index(k) for k in _order]
assert _pos == sorted(_pos), _pos
_av = _VTS[_VTS.index("    fn apply_value_for("):]
_order = ["Self::apply_growth_to_value(params, self.accumulated_vote[node_id])?;", "if Self::credited(block, node_id) && !credit_excluded(node_id as u32) {",
          "if Self::reset_by(block, node_id) {", "            return Ok(0);", "if target == Some(node_id) {"]
_pos = [_av.index(k) for k in _order]
assert _pos == sorted(_pos), _pos
_uv = _VTS[_VTS.index("    fn undo_value_for("):]
_order = ["return Self::undo_growth_value(params, pre_credit);", "if target == Some(node_id) {", "if Self::credited(block, node_id) && !credit_excluded(node_id as u32) {"]
_pos = [_uv.index(k) for k in _order]
assert _pos == sorted(_pos), _pos
_WIN = src(BC, "src/api/window.rs")
_order = ["classify_tail_drop(&self.blocks, &self.node_info, dropped)?;", "let source = self.projection_chain_info(served);", ".custodian_fee();",
          "if source.declined() {", "self.dropping_block_carries_output_above(dropped, fee)?"]
_pos = [_WIN.index(k) for k in _order]
assert _pos == sorted(_pos), _pos
_ENC = src(CF, "tools/config-encoder/src/lib.rs")
_fr = _ENC[_ENC.index("pub fn founder_report("):]
_order = ["let overrides = parse(source)?;", "if scale.is_none() {", "if interest.is_none() {", "&& vs > 5100", "if interest == Some(0) {",
          "let (Some(vs), Some(vi)) = (scale, interest) else {", "if vi == 0 {", "if vi * 20 < vs {", "let n_star = (5 * vs).div_ceil(vi);",
          "if let Some(size) = network_size"]
_pos = [_fr.index(k) for k in _order]
assert _pos == sorted(_pos), _pos
_CC = src(BC, "src/api/chain_config.rs")
assert "            _ => None,\n        };\n        if value.is_none() {\n            self.declined.set(true);" in _CC
_CFS = src(CF, "src/lib.rs")
assert "if args.len() != chain_info_arity(selector)? as usize {\n                return None;\n            }\n            return self.chain_info.read(selector, args);" in _CFS
assert "const CHAIN_INFO_ARITY: [u8; 1] = [0];" in _CFS


def fn(x):
    return ' <span class="fn">%s</span>' % x


MK = {"m": "matches", "d": "differs", "e": "elsewhere"}
NM = {"n": "new", "c": "changed", "u": "unchanged", "": ""}


def spec(head, items):
    return ('<div class="spec"><span class="sh">%s</span><ul>%s</ul></div>'
            % (head, "".join('<li><span class="mk %s">%s</span>%s</li>' % (k, MK[k], t) for k, t in items)))


def ol(steps):
    return "<ol>%s</ol>" % "".join("<li>%s%s</li>" % ('<span class="nm %s">%s</span>' % (m, NM[m]) if m else "", t) for m, t in steps)


ALGOS = [
    ("A", "The shared per-block step and its inverse", ["derive_block", "commit_block", "undo_active_head", "undo_committed_block"],
     "<p class=\"step\" style=\"margin:0\"><code>derive_block</code> (fallible; on <code>Err</code> every effect is inverted)</p>" + ol([
         ("u", "Size &#x2264; the locked limit; previous-hash link; FR27 run rules / FR48 slot; creator signature unless already verified." + fn("(a)&#x2013;(c)")),
         ("n", "Non-genesis: <code>mined_amount_mismatch(view, complete)</code> (procedure D). Mismatch &#x2192; <code>MinedAmountMismatch</code>; nothing applied yet."),
         ("n", "<code>liveness_candidate(idx, s, vote_seed_from)</code> (procedure C). <code>Err</code> &#x2192; <code>StorageRead</code> (local)."),
         ("n", "<code>replay_reward</code>: 0 if FR36-exempt or not replay-bearing, else the literal ID 28 (0 without a configuration)."),
         ("c", "Per transaction: its checks and invertible effects; its fee is <code>transaction_fee(tx)</code>, summed checked (<code>ValueOverflow</code>)."),
         ("u", "Balance-block D9 checks, first-voted range, <code>check_header</code> (the vote snapshot)."),
         ("c", "Seeded creator: balance + mined + fees + <b>reward</b> must fit <code>u64</code>, else <code>BalanceOverflow</code>."),
     ]) + "<p class=\"step\"><code>commit_block</code> (infallible after the engine)</p>" + ol([
         ("c", "<code>reads_hold(view, liveness)</code>: confirm reads for every vote target <b>and the candidate</b>; a failure inverts the derive &#x2192; <code>StorageRead</code>."),
         ("c", "<code>apply_block(view, excluded, liveness)</code> (procedure B); a refusal inverts the derive."),
         ("c", "Credit the seeded, non-exempt creator mined + fees + <b>reward</b>; seed moves; UTXO bits; mark."),
     ]) + "<p class=\"step\">Inverse: <code>undo_active_head</code> &#x2192; <code>undo_committed_block</code></p>" + ol([
         ("u", "Balance owners and their previous seed sources (own frames)."),
         ("n", "<code>liveness_candidate(idx, s, 0)</code> before the undo&#x2019;s read buffer; <code>Err</code> &#x2192; local, nothing changed."),
         ("c", "<code>reads_hold(v, liveness)</code>; <code>undo_block(v, excluded, liveness)</code>."),
         ("c", "Seed sources restored; debit mined + fees + <code>replay_reward</code> (re-resolved); transactions inverted."),
     ]) + '<span class="bd">Bounds: one extra header read per applied block (derive), per undone block and per rewind step; no new RAM state. The rewind '
          '(<code>vote_step</code>) reads the same candidate with <code>seed_from</code> 0.</span>',
     spec("Story AC3 / AC5 / AC6", [
         ("m", "&#x201C;one header read of block <i>s</i> &#x2212; H &#x2026; done in <code>derive_block</code> and carried in <code>BlockDerivation</code>&#x201D;"),
         ("d", "&#x201C;<code>undo_committed_block</code> reads it in its preparation&#x201D; &#x2014; read in its caller <code>undo_active_head</code>."),
         ("m", "&#x201C;credit = <code>mined_amount</code> + fees + (replay_bearing ? reward : 0) &#x2026; the overflow check includes it&#x201D;"),
         ("m", "&#x201C;before the payload is applied (so a failure inverts nothing)&#x201D;"),
         ("e", "Order of the mined check among the block-level checks: not specified (after the signature here)."),
     ])),
    ("B", "Vote engine: apply per node, and its undo", ["apply_block", "apply_value_for", "liveness_target", "undo_value_for"],
     ol([("n", "<i>target</i> = the candidate unless <code>vote_interest = 0</code>, id &#x2265; <code>MAX_NODES</code>, or <code>credit_excluded(candidate)</code>." + fn("liveness_target")),
         ("c", "For every node, first as a preflight (compute only; any overflow &#x2192; <code>Err</code>, nothing written), then as the commit:<ol>"
               "<li>v = av + min(&#x230A;av&#xB7;vi/vs&#x230B;, vs) (checked);</li>"
               "<li><b>changed</b>: if any counted transaction (not a zero-input complex) names the node and it is not credit-excluded: v += vs <b>once</b> (was once per transaction);</li>"
               "<li>if the node is the creator, the first-voted node of a deviation, or the fact block&#x2019;s equivocator: v = 0, <b>return</b>;</li>"
               "<li><b>new</b>: if the node is <i>target</i>: v += &#x2308;vs/vi&#x2309; (checked).</li></ol>" + fn("apply_value_for")),
         ("u", "Undo, per node, preflight then commit: a snapshot node (creator, deviation victim, twin) is restored from its snapshot."),
         ("n", "Else: if <i>target</i>, v &#x2212;= F (underflow &#x2192; <code>Err</code>)."),
         ("c", "If credited and not excluded: v &#x2212;= vs once; then the exact interest pre-image." + fn("undo_value_for")),
         ]) + '<span class="bd">Bounds: 2 &#xD7; <code>MAX_NODES</code> calls per apply, each scanning the block&#x2019;s transactions (<code>credited</code>): '
              '2&#xB7;N&#xB7;tx vote reads, against N&#xB7;tx + tx before. No new state.</span>',
     spec("Story AC2 / AC3, DEC-342", [
         ("m", "&#x201C;exactly one <code>vote_scale</code> credit &#x2026; per node, as the preflight and the undo already count&#x201D;"),
         ("m", "&#x201C;unless <code>vote_interest = 0</code>, <i>n</i> is the creator of <i>s</i>, &#x2026; the equivocator, &#x2026; the originally-top node, or <code>credit_excluded(n)</code>&#x201D; "
               "&#x2014; three of the five by the reset&#x2019;s early return, not by a test of the candidate."),
         ("m", "&#x201C;the preflight includes the F overflow check, so a failing apply mutates nothing&#x201D;"),
         ("e", "The rewrite of steps 1 and 3 into the per-node function: not asked."),
     ])),
    ("C", "The liveness candidate", ["liveness_candidate", "creator_of_retained"],
     ol([("n", "H = <code>verification_horizon()</code>; none (no configuration) &#x2192; <code>None</code>."),
         ("n", "<i>s</i> &lt; H or <i>s</i> &lt; <code>seed_from</code> &#x2192; <code>None</code>."),
         ("n", "parent = the block&#x2019;s RAM entry&#x2019;s <code>parent_ref</code> (no entry &#x2192; <code>Err</code>)."),
         ("n", "target = <code>ancestor_at(parent, s &#x2212; H)</code>, a RAM walk; not held &#x2192; <code>Err</code>."),
         ("n", "<code>creator_of_retained(target)</code>: one read into a <code>MAX_BLOCK_SIZE</code> buffer in its own frame &#x2192; the header&#x2019;s creator; "
               "a failed read, <code>IntegrityFailure</code> (matched apart) or unparseable bytes &#x2192; <code>Err</code>."),
         ]) + '<span class="bd"><code>seed_from</code>: the FR3 pass passes <code>vote_seed_from</code> (<i>a</i> + H window-anchored, 0 complete); the undo and the rewind pass 0.</span>',
     spec("Story AC3, DEC-339", [
         ("m", "&#x201C;passes <code>None</code> when <i>s</i> &lt; H, and in a window-anchored FR3 pass when <i>s</i> &lt; <i>a</i> + H&#x201D;"),
         ("m", "&#x201C;follows the applied block&#x2019;s own ancestry (<code>ancestor_at</code> from its parent)&#x201D;"),
         ("m", "&#x201C;through <code>read_retained</code> so <code>IntegrityFailure</code> stays distinct; a failed read is local&#x201D;"),
     ])),
    ("D", "<code>mined_amount</code> check with the decline record", ["mined_amount_mismatch", "projection_chain_info", "ProjectionChainInfo (was ChainInfoAtHead)"],
     ol([("n", "source = <code>projection_chain_info(served)</code> = { count: served ? watermark + 1 : <code>None</code>, declined: false }, from the current (pre-state) projections."),
         ("n", "No active configuration &#x2192; no mismatch."),
         ("n", "reward = <code>mining_reward()</code> under the source. The VM&#x2019;s <code>GETCHAININFO</code> host first refuses an unallocated id or a wrong arity "
               "(not recorded, the program falls through); otherwise it asks the source, which records a decline on <b>every</b> <code>None</code>. A nested "
               "<code>GETCONFIG</code> evaluates under the same source."),
         ("n", "declined &#x2192; no mismatch (skipped)."),
         ("n", "else mismatch iff <code>mined_amount &#x2260; reward</code>."),
         ]) + '<span class="bd">Sites: <code>derive_block</code> (served = complete) and <code>tier2_check</code> (served = false). No read, no new state.</span>',
     spec("Story AC4, DEC-305 / DEC-340", [
         ("m", "&#x201C;records whether it declined (interior <code>Cell&lt;bool&gt;</code>, set on every <code>None</code>)&#x201D;"),
         ("m", "&#x201C;A nested <code>GETCONFIG</code> reads through the same source, so its declines are recorded too&#x201D;"),
         ("m", "&#x201C;served when <code>Projection::complete</code>; declined in a window-anchored pass at every position and in side-block <code>tier2_check</code>&#x201D;"),
         ("e", "Without a configuration: not specified (no check here)."),
     ])),
    ("E", "Tail obligation with the custodian-fee binding", ["tail_obligation"],
     ol([("u", "<code>classify_tail_drop</code> RAM pre-filter; anything but <code>Utxo</code> is returned."),
         ("n", "source = <code>projection_chain_info(served)</code>: FR3 pass <code>projection.complete</code>; Ready extension and FR12 <code>true</code>."),
         ("c", "fee = <code>custodian_fee()</code> under the source (no configuration &#x2192; <code>TailUnreadable</code>)."),
         ("n", "declined &#x2192; <code>TailObligation::None</code> (the binding passes for any extension)."),
         ("u", "One read: an unspent output &gt; fee &#x2192; <code>Utxo</code>, else <code>None</code>; a failed read &#x2192; <code>TailUnreadable</code>."),
         ]),
     spec("Story AC4 (the 7.1 deferral)", [
         ("m", "&#x201C;a declined fee skips the binding judgement &#x2014; the tail is trusted to drop as carried&#x201D;"),
         ("e", "Encoded as &#x201C;no obligation&#x201D; rather than a distinct verdict: not specified."),
     ])),
    ("F", "Founder report (config-encoder)", ["founder_report", "run: --network-size and the diagnostics"],
     ol([("n", "Parse the source (an error is <code>EncodeError</code>)."),
         ("n", "vs, vi: the declared literal; a program &#x2192; unknown (one <code>NotEvaluated</code> each); absent &#x2192; the code-baked default (1000 / 100)."),
         ("n", "A known vs &gt; 5100 &#x2192; <code>VoteScaleAbove5100</code>; a known vi = 0 &#x2192; <code>InterestZero</code> &#x2014; each on its own literal, "
               "even when the other is a program (code-review patch)."),
         ("n", "Either unknown, or vi = 0 &#x2192; no N*, return."),
         ("n", "vi&#xB7;20 &lt; vs &#x2192; <code>InterestBelowFivePercent</code> (strict)."),
         ("n", "N* = &#x2308;5&#xB7;vs / vi&#x2309;; <code>--network-size</code> &lt; N* &#x2192; <code>NetworkBelowNStar</code>."),
         ]) + '<span class="bd"><code>main.rs</code> prints after a successful encode: <code>config-encoder: N* = &#x2026;</code> and <code>config-encoder: warning: &#x2026;</code> on stderr.</span>',
     spec("Story AC8, DEC-179 (N* = 50 at the DEC-343 default)", [
         ("m", "&#x201C;warns &#x2026; when <code>vote_interest / vote_scale</code> &lt; 5 %, when <code>vote_scale</code> &gt; 5100, when <code>vote_interest</code> = 0 (N* then not reported)&#x201D;"),
         ("m", "&#x201C;A program-valued ID 6 or 7 is reported as not evaluated (no N*, no ratio warnings)&#x201D; &#x2014; the other literal&#x2019;s own warnings now still fire."),
         ("d", "&#x201C;the encoded bytes are identical with and without warnings&#x201D; &#x2014; true by structure (<code>encode</code> never calls the report); the test compares <code>encode</code> with itself."),
     ])),
]


def algos_html():
    out = []
    for k, title, cards, steps, sp in ALGOS:
        links = " &#xB7; ".join('<a href="#%s">%s</a>' % (cid(t), esc(t.split(" ")[0].split(":")[0])) for t in cards)
        out.append('<div class="alg"><h4>%s. %s <span class="fn">&#x2192; %s</span></h4><div>%s</div>%s</div>' % (k, title, links, steps, sp))
    return "".join(out)


# --------------------------------------------------------------------------- algorithmic changes nobody decided (read from the code)
_STY = open(STORY, encoding="utf-8").read()
_DW = open(DEFER, encoding="utf-8").read()
assert "the explicit check was removed after the mutation run showed it unreachable" in _STY
assert "The test configurations declare `vote_interest = 5`" in _DW and "The `alt` fixture now gives one credit however many votes it casts" in _DW
assert "`post_deviation_header` binds the active head's post-state" in _DW
assert "vote_projection(" in src(BC, "src/api/proposer.rs") and "fn vote_step(&mut self, idx: u32, undo: bool" in src(BC, "src/api/proposer.rs")
assert "    #[inline(never)]\n    fn vote_step_with(" in src(BC, "src/api/proposer.rs")
assert "    #[inline(never)]\n    fn vote_step(" in "\n".join(show(BC, BASE[BC], "src/api/proposer.rs"))
assert src(BC, "src/api/step.rs").count("liveness_candidate(") == 2 and src(BC, "src/api/switch.rs").count("liveness_candidate(") == 1
_FW = src(BC, "src/api/forward.rs")
_t2c = _FW[_FW.index("pub(super) fn tier2_check("):]
assert _t2c.index("self.mined_amount_mismatch(view, false)") < _t2c.index("match self.deviation_run_at(parent_idx) {")
assert "resolve_with(spec, fuel)" in _CFS
assert "received.min(1)" in src(BC, "src/api/tests/fixtures.rs")
assert "Story 7.7" in _STY and "D7 ratified (b) (DEC-342), reversing the create-story recommendation" in _STY

# (title, before -> after, who decided, alternatives, consequence if wrong, test, cards)
UNDECIDED = [
    ("The liveness skip for reset nodes rests on line order alone",
     "&#x2192; <code>apply_value_for</code> returns a reset node&#x2019;s 0 before the liveness credit, and <code>undo_value_for</code> returns a snapshot node before the "
     "subtraction; <code>liveness_target</code> tests only vi = 0, the id range and <code>credit_excluded</code>. The explicit &#x201C;not reset by the block&#x201D; test "
     "was written, then removed when mutant V2 showed it unreachable.",
     "Nobody: DEC-342 / AC3 decided <i>that</i> the creator, the deviation&#x2019;s top node and the equivocator are skipped and that &#x201C;the engine owns the "
     "conditions&#x201D;; the mechanism (order, no test of the candidate) is the implementation&#x2019;s, after the mutation run.",
     "Keep the explicit <code>!reset_by(block, candidate)</code> in <code>liveness_target</code> (belt and braces, unreachable today).",
     "A later reorder &#x2014; e.g. Story 7.7 adding the hold beside the reset, or moving the credit before the resets &#x2014; would silently credit F to a node the "
     "block resets: DEC-342 broken, and an undo restoring from a snapshot would then miss the F (inexact inverse).",
     "<code>the_liveness_credit_skips_every_excluded_candidate</code> (creator, deviation top, equivocator)", ["apply_value_for", "liveness_target"]),
    ("The whole engine apply rewritten into one per-node function, run twice",
     "Four sequential steps (interest to all; a credit per transaction; creator reset; deviation and twin resets) after a preflight &#x2192; "
     "<code>apply_value_for</code> called for every node in a preflight and again in the commit, each call scanning all transactions (<code>credited</code>).",
     "Nobody: AC2 asked for step 2 per node (&#x201C;as the preflight and the undo already count&#x201D;); folding interest and the resets in is the implementation&#x2019;s.",
     "Keep the step loops and change step 2 only (one credit per named node, as the old preflight already computed).",
     "Results are equal by the per-node independence argument. Cost: 2&#xB7;N&#xB7;tx vote reads per applied block (N = 1&#xA0;000 on Schnorr) instead of N&#xB7;tx + tx &#x2014; "
     "about twice the scan, on every head extension, FR3 block and rewind step; not measured (the footprint tool measures stack, not time). The code review "
     "deferred it: measure with the Epic 12 radio story&#x2019;s per-block timing, optimise only if material.",
     "the 71 vote tests; equality of apply / undo in every new test", ["apply_block", "apply_value_for", "credited"]),
    ("Any <code>None</code> from the source is a decline &#x2014; including an id the blockchain does not serve",
     "<code>ChainInfoAtHead</code> answered <code>None</code> for any other id and nothing noticed &#x2192; <code>ProjectionChainInfo</code> sets <code>declined</code> on every "
     "<code>None</code>, whatever the id; every caller then skips its check. (An <b>unallocated</b> id never reaches the source: the configuration host refuses it first, "
     "the program falls through and the check is judged against the fall-through.)",
     "The story (AC4: &#x201C;set on every <code>None</code>&#x201D;); what this means for an allocated id the source does not serve was not discussed.",
     "Record a decline only for an id the source knows but cannot serve here (ID 1 unserved); treat an unknown allocated id as a build defect (panic in tests / assert that "
     "every allocated id has an arm).",
     "If the configuration crate allocates a new chain-info id (7.6&#x2019;s currency) before this source serves it, a reward or fee reading it is skipped on <b>every</b> "
     "node, Ready included &#x2014; and since the credit is the header&#x2019;s <code>mined_amount</code>, any creator can mint an arbitrary amount (up to the overflow check).",
     "none for the <code>_ =&gt; None</code> arm (deferred-work owner: Story 7.6 allocates and serves chain-info ID 2 in one change)",
     ["ProjectionChainInfo (was ChainInfoAtHead)", "mined_amount_mismatch"]),
    ("The rewind and the switch undo pass <code>seed_from</code> 0",
     "&#x2192; <code>undo_active_head</code> and <code>vote_step</code> ask for the candidate with no <i>a</i> + H floor, while the live window-anchored step used "
     "<code>vote_seed_from</code>. The doc argues both never reach below <i>a</i> + H: the switch bound keeps <i>A</i> &#x2265; <i>a</i> + H (DEC-211); a rewind&#x2019;s blocks "
     "lie at or above <i>p</i> &#x2212; 1 with <i>p</i> &#x2212; W &#x2265; <i>a</i> in the FR3 pass (DEC-262), and H &lt; W.",
     "AC3 for the switch (&#x201C;a switch never reaches below <i>a</i> + H&#x201D;); for the rewind, nobody &#x2014; the argument is the implementation&#x2019;s doc comment.",
     "Thread the projection&#x2019;s <code>vote_seed_from</code> into the rewind as the live step does.",
     "If a rewind ever covered a block below <i>a</i> + H, it would undo / re-apply an F the live step never gave (or fail locally reading below the segment): the evidence "
     "check would read a different engine than the live one &#x2014; an honest evidence refused or a wrong one accepted, in a joiner only.",
     "evidence tests that killed M4 (<code>a_window_anchored_pass_checks_its_exact_zone</code>, <code>the_window_condition_is_judged_before_d</code>)",
     ["liveness_candidate", "undo_active_head", "vote_step"]),
    ("Where the reads sit: the undo&#x2019;s in its caller, the rewind split into two functions",
     "&#x2192; the candidate is read in <code>undo_active_head</code>, not in <code>undo_committed_block</code>&#x2019;s preparation as AC3 wrote; <code>vote_step</code> loses "
     "<code>#[inline(never)]</code> and becomes a wrapper around the new <code>vote_step_with</code>, so the two read buffers are siblings.",
     "DEC-339 / DEC-136 decided &#x201C;before the engine, in its own frame&#x201D;; the placement in the caller and the split are the implementation&#x2019;s.",
     "Read inside <code>undo_committed_block</code> before its buffer (needs its own <code>#[inline(never)]</code> helper).",
     "A second caller of <code>undo_committed_block</code> must remember to read the candidate itself (it is now an argument). Stack: probe <code>receive_block</code> "
     "+40 / +24 / +24&#xA0;B, node peak +8&#xA0;B on <code>bls-min-sig</code> (footprint panel).",
     "<code>the_liveness_credit_reaches_the_creator_of_s_minus_h</code> (undo); the footprint", ["undo_active_head", "vote_step", "vote_step_with"]),
    ("No configuration: no <code>mined_amount</code> check and a zero replay reward; the check sits after the signature",
     "&#x2192; <code>mined_amount_mismatch</code> returns <code>false</code> and <code>replay_reward</code> returns 0 without an active configuration. In <code>derive_block</code> the "
     "check runs after the run rules and the creator signature; in <code>tier2_check</code> it runs first, before the ancestry read.",
     "AC6 fixed &#x201C;before the payload&#x201D;; the place among the block-level checks and the no-configuration fallback: nobody.",
     "A missing configuration as a local failure (as <code>tail_obligation</code> does: <code>TailUnreadable</code>).",
     "Order: only which evidence reason is reported. Fallback: if a step ever ran without a configuration, a wrong <code>mined_amount</code> would be credited unchecked "
     "and the reward silently not paid &#x2014; a balance diverging from nodes that hold one. The page does not show this unreachable.",
     "none", ["mined_amount_mismatch", "replay_reward", "derive_block"]),
    ("&#x201C;Not judged&#x201D; for a declined custodian fee is returned as <code>TailObligation::None</code>",
     "&#x2192; <code>tail_obligation</code> returns &#x201C;nothing owed&#x201D; when the fee read declined; the fee is resolved only after the RAM pre-filter said "
     "<code>Utxo</code>.",
     "AC4 decided that a declined fee skips the binding judgement; the encoding as <code>None</code> is the implementation&#x2019;s.",
     "A distinct verdict (<code>Trusted</code>) that the binding maps to <code>Advance</code>.",
     "None today (the binding is the only consumer). A creator-side reuse (Stories 8.3 / 9.5 build carry-forwards from this classification) would read it as "
     "&#x201C;build none&#x201D;, and its block would be refused by Ready nodes that serve the fee.",
     "<code>a_chain_info_custodian_fee_binds_the_tail_classification</code> (M8)", ["tail_obligation"]),
    ("Deferred-work 669 closed by an argument, accepted without an answer",
     "&#x2192; the builder reads <code>last_node</code> (for <code>is_late</code> / <code>deviation_sum</code>) at the active head, the validator at the evidence&#x2019;s tip; "
     "the dev-story closed the item by argument (a node registered inside <i>d</i> has vote 0 and an id above the proposer&#x2019;s at <i>p</i> &#x2212; 1, so it is never "
     "late and never ranks above <i>x</i>) instead of the test AC9 asked for.",
     "Nobody: the code review raised it as a decision; the Project Lead did not answer, so option (a), the argument, was recorded as an assumption.",
     "Build the test: a deviation whose block registers a node, the evidence built and judged, builder and validator agree.",
     "If the argument has a hole (a tie rule, a non-zero vote for a fresh id), builder and validator count a different late set: an honest proposer&#x2019;s evidence "
     "refused, or a wrong one accepted &#x2014; in the DEC-200 sibling case only.",
     "none", []),
    ("The <code>alt</code> fixture clamps <code>received</code> to one credit",
     "&#x2192; <code>vote_snapshot(1000 &#xB7; received.min(1))</code>; tests that needed distinct branch values withhold a credit instead of counting several "
     "(<code>branch_value_follows_&#x2026;</code>: 5&#xA0;025 / 3&#xA0;015 &#x2192; 1&#xA0;100 / 0 at the default rate).",
     "Nobody (test code; deferred-work, owner none).", "A fixture parameter for the number of distinct credited nodes.",
     "Tests of FR21 ordering now compare &#x201C;one credit vs none&#x201D; rather than magnitudes; a magnitude bug in branch values is less likely to show.",
     "the rewritten forward / switch tests", []),
    ("Founder-report edges",
     "&#x2192; the 5 % test is strict (exactly 5 % passes); the report is printed only after a successful encode and its error is dropped. (A third edge &#x2014; a "
     "program for one of IDs 6 / 7 hid the other&#x2019;s literal warnings &#x2014; was fixed by the code review.)",
     "AC8 decided the warnings; these edges: nobody.", "&#x201C;At most 5 %&#x201D;; print the report even when encoding fails.",
     "Advisory only: no verdict, bytes or consensus effect.",
     "<code>each_founder_warning_fires_on_its_condition</code>, <code>a_literal_is_judged_even_when_the_other_parameter_is_a_program</code>", ["founder_report"]),
    ("An out-of-roster candidate is dropped silently",
     "&#x2192; <code>liveness_target</code> returns <code>None</code> for a candidate &#x2265; <code>MAX_NODES</code> (no credit, no error).",
     "Nobody.", "An engine error (local refusal).", "None on a valid chain: a creator id is below the build&#x2019;s node cap.",
     "<code>the_liveness_credit_skips_every_excluded_candidate</code> (beyond capacity)", ["liveness_target"]),
]
STORY_UNWEIGHED = [
    ("The post-deviation header binds the active head",
     "&#x2192; <code>post_deviation_header</code> writes <code>mining_reward</code> resolved under <code>chain_info_at_head</code>.",
     "The story (AC4: &#x201C;the head post-state is the built block&#x2019;s pre-state&#x201D;). The implementation found the DEC-200 sibling case where it is not: the "
     "proposer&#x2019;s tip is another branch; deferred to Story 8.5 (deferred-work).",
     "Bind the tip&#x2019;s state (the builder&#x2019;s rewind to the tip).",
     "With a chain-info reward, a sibling proposer&#x2019;s own evidence would fail <code>MinedAmountMismatch</code>. Unreachable before 8.5 and with a literal reward.",
     "<code>the_post_deviation_header_carries_the_mining_reward</code> (active head only)", ["post_deviation_header"]),
]
RESOLVED = [
    ("The blockchain suite pinned <code>vote_interest</code> 5",
     "Dev-story: every blockchain test configuration declared <code>TEST_VOTE_INTEREST = 5</code> (against AC1 bullet 3), so the 607 tests ran at F = 200, never "
     "the production rate.",
     "Code review decision 1, Project Lead: run the suite at the default (&#x201C;DEC-176&#x2019;s rate behaves better algorithmically&#x201D;) &#x2014; the configurations "
     "declare no <code>vote_interest</code> (blockchain <code>503a154</code>). Then the default itself moved to 100 (DEC-343, <code>533f4a7</code>): the suite now runs at "
     "I(1000) = 1&#xA0;100, F = 10."),
    ("The registry default: 50 &#x2192; 100",
     "Dev-story: 50, the specification&#x2019;s value (DEC-176 b, AC1).",
     "DEC-343, Project Lead after a <code>vote_interest</code> sweep under the rules as built: every safety and fairness metric improves with vi, only vote steering "
     "falls; the protection threshold N&#xB7;vi/vs &#x2273; 5 drops from about 100 to about 50 nodes. Rejected: keep 50 (unprotected below ~100 nodes, the typical "
     "community size); 255 (vote steering fades to the population share); 5 (51-block private runs up to N = 300). Safe: no chain exists. Evidence below."),
    ("A program for one vote parameter hid the other literal&#x2019;s warnings",
     "Dev-story: <code>founder_report</code> returned early when either of IDs 6 / 7 was a program, so a literal <code>vote_interest = 0</code> gave no "
     "<code>InterestZero</code>.",
     "Code-review patch (configuration <code>bc3e6c2</code>): each literal is judged on its own; a new test pins it."),
    ("A passthrough pair for one source",
     "Dev-story: <code>chain_info_pre_state(served)</code> only called <code>chain_info_served(served)</code>.",
     "Code-review patch (blockchain <code>503a154</code>): one function, <code>projection_chain_info(served)</code>; no behaviour change."),
]
_RD = open(WS + "/vote-interest-analysis/README.md", encoding="utf-8").read()
assert "**Outcome:** the default was raised from 50 to 100 (DEC-343" in _RD
_REG = git(KB, "show", BR + ":moonblokz-decision-register.md")
_d343 = next(l for l in _REG.split("\n") if l.startswith("| DEC-343 |"))
for _k in ("raised from 50 to 100", "every safety and fairness metric improving with `vi`", "only vote steering falling", "Rejected: keeping 50",
           "255 (vote steering fades", "5 (a 20 % coalition holds 51-block private runs up to `N = 300`)"):
    assert _k in _d343, _k


def sweep():
    """The DEC-343 sweep rows vi 5 / 50 / 100 / 255 at N = 30 / 100, read from vote-interest-analysis/README.md."""
    rows = {}
    for l in _RD.split("\n"):
        m = re.match(r"\| \**(\d+)\**(?: \(default\))? \| (.*) \|$", l)
        if m:
            rows[int(m.group(1))] = [c.strip() for c in m.group(2).split(" | ")]
    assert sorted(rows) == [5, 10, 20, 30, 50, 100, 255], sorted(rows)
    cols = [("E1 longest private run (cap 51)", 0, "lower"), ("E2 vote steering, popular 20&#xA0;%", 1, "the price"),
            ("E3 coalition share, quiet traffic", 2, "lower"), ("E4 honest share under censorship", 3, "higher")]
    head = "".join("<th>vi = %d</th>" % v for v in (5, 50, 100, 255))
    body = []
    for name, i, better in cols:
        cells = []
        for v in (5, 50, 100, 255):
            parts = rows[v][i].replace(" %", "").split(" / ")
            cells.append('<td class="m%s">%s</td>' % (" new" if v == 100 else "", " / ".join(parts[:2]) + ("&#xA0;%" if "%" in rows[v][i] else "")))
        body.append("<tr><td>%s<small>%s</small></td>%s</tr>" % (name, better, "".join(cells)))
    assert rows[50][0].startswith("14 / 7") and rows[100][0].startswith("7 / 5") and rows[50][1].startswith("59 / 44") and rows[100][1].startswith("53 / 37")
    return ('<table class="vt" style="min-width:640px"><thead><tr><th>Metric (N = 30 / 100)</th>%s</tr></thead><tbody>%s</tbody></table>' % (head, "".join(body)))


# the suite's hand-computed values, before (vi 5, at the pre-review head) and now (vi 100)
_P = lambda path: "\n".join(show(BC, PRE[BC], path))
assert "assert_eq!(bc.vote_engine.accumulated_vote_of(1), 10);" in _P("src/api/tests/acquisition.rs")
assert "assert_eq!(bc.vote_engine.accumulated_vote_of(1), 11);" in src(BC, "src/api/tests/acquisition.rs")
assert "below `b4` + `c5` (2 015)." in _P("src/api/tests/switch.rs") and "(`I(1100 + 1000)` = 2 310)" in src(BC, "src/api/tests/switch.rs")
assert "assert_eq!(bc.active_branch_value, 1005);" in _P("src/api/tests/fixtures.rs") and "assert_eq!(bc.active_branch_value, 1100);" in src(BC, "src/api/tests/fixtures.rs")
assert "assert_eq!(bc.vote_engine.accumulated_vote_of(0), 200);" in _P("src/api/tests/crediting.rs")
SUITE = [("<code>I(1000)</code>: a node credited once (<code>two_creator_chain</code>&#x2019;s <code>a3</code>, the <code>alt</code> fixture)", grow(1000, 5), grow(1000, 100)),
         ("<code>I(I(1000) + 1000)</code>: <code>c5</code> in <code>fr22_compares_after_the_continuation</code>", grow(grow(1000, 5) + 1000, 5), grow(grow(1000, 100) + 1000, 100)),
         ("FR3 balance-block seeds 10 and 20 after one block (<code>fr3_derives_balance_block_seed_and_watermark</code>)", "%d / %d" % (grow(10, 5), grow(20, 5)),
          "%d / %d" % (grow(10, 100), grow(20, 100))),
         ("Liveness credit F (<code>the_liveness_credit_reaches_the_creator_of_s_minus_h</code>)", F(5), F(100))]
assert [r[1:] for r in SUITE] == [(1005, 1100), (2015, 2310), ("10 / 20", "11 / 22"), (200, 10)]


def suite_rows():
    return "".join('<tr><td>%s</td><td class="m old">%s</td><td class="m new">%s</td></tr>' % (a, b if isinstance(b, str) else nb(b), c if isinstance(c, str) else nb(c))
                   for a, b, c in SUITE)


CORRECTED = [
    ("D7 &#xB7; the deviation&#x2019;s top node and the liveness credit", "Create-story recommendation (a): the DEC-178 exclusions as written, so <i>u</i> can receive F at its own deviation block.",
     "Ratified (b), DEC-342: skip <i>u</i> &#x2014; otherwise silence pays (it would end at F, above every recent creator) and Story 7.7&#x2019;s inverse breaks."),
    ("D2 &#xB7; the late-node penalty&#x2019;s form", "DEC-184 as written: exclusion from the creator order and <i>A</i> for W blocks (option (b)), or reset + hold + exclusion for H blocks (a).",
     "The Project Lead, from a vote-model run: reset + hold at 0, no exclusion (c&#x2032;, DEC-337) &#x2014; the exclusion changed nothing in 96 configurations outside zero-vote states."),
    ("D2 &#xB7; the hold&#x2019;s length", "L = H.", "The Project Lead: L = min(H, 255), so the per-node count fits a <code>u8</code> on every build (DEC-337); built by Story 7.7."),
]
DECIDED = [
    ("The <i>s</i> &#x2212; H read in <code>derive_block</code>, carried in <code>BlockDerivation</code>", "the commit tail stays infallible", "D4 (DEC-339)", "M6"),
    ("A window-anchored pass serves no chain-info anywhere; checks only", "a literal is still judged; amounts must be literal", "D5 (DEC-340)", "<code>a_declined_chain_info_read_skips_the_check</code>"),
    ("ID 28 literal-only, enforced at compile time", "<code>APPLIED_AMOUNT_IDS</code>", "D6 (DEC-341)", "<code>replay_block_reward_is_literal_only</code>"),
    ("The undo re-resolves the replay reward", "the same locked literal", "AC5", "M7"),
    ("Replay-bearing by bytes, once per block", "balance, chain-config, or a carry-forward", "AC5 (DEC-306)", "M9"),
    ("One fee definition; saturating sums", "exact under Tier 1&#x2019;s u64 bound (<code>AmountOverflow</code>) and the step&#x2019;s inputs &#x2265; outputs", "D30 (AC5)",
     "the credit tests"),
    ("A wrong <code>mined_amount</code> is evidence on every route", "FR5, deletion with descendants, Tier-2 refusal", "AC6 (DEC-217)", "M1, M10"),
    ("A failed <i>s</i> &#x2212; H read is local; <code>IntegrityFailure</code> in its own arm, same result", "never evidence", "D4, DEC-320", "<code>an_unreadable_liveness_ancestor_is_local</code>"),
    ("The FR29 delay and the post-deviation header at the head post-state", "DEC-197", "AC4", "<code>the_post_deviation_header_carries_the_mining_reward</code>"),
    ("F = &#x2308;vs / vi&#x2309; after the resets; none at vi = 0", "the smallest vote that earns interest", "DEC-178", "the vote liveness tests"),
    ("<code>tail_obligation</code> served <code>true</code> on the Ready and FR12 paths", "both run in the complete context (FR12 is Ready-gated)", "AC4", "&#x2014;"),
    ("ID 7 default 100", "every chain that omits ID 7 runs at 100 (F = 10, N* = 50) &#x2014; chain-compatibility-relevant; amends DEC-176&#x2019;s 50",
     "DEC-343 (after the review)", "<code>empty_override_set_resolves_every_default</code>, <code>code_baked_defaults_reproduce_the_retired_stub</code>, "
     "<code>the_defaults_report_n_star_50_and_no_warning</code>"),
    ("The blockchain suite declares no <code>vote_interest</code>", "it runs at the registry default", "Review decision 1 (Project Lead)", "the whole suite"),
]


def nd_html():
    def und(items, cls, label):
        return "".join(
            '<article class="und %s"><h4><span class="vp %s">%s</span> %s</h4><dl>'
            '<dt>Before &#x2192; after</dt><dd>%s</dd><dt>Who decided</dt><dd>%s</dd><dt>Alternatives</dt><dd>%s</dd>'
            '<dt>If the choice is wrong</dt><dd>%s</dd><dt>Test</dt><dd>%s</dd><dt>Code</dt><dd>%s</dd></dl></article>'
            % (cls, "dev" if cls == "" else "st", label, t, ba, who, alt, cons, test,
               " &#xB7; ".join('<a href="#%s">%s</a>' % (cid(c), esc(c.split(" ")[0].split(":")[0])) for c in cards) or "test fixtures")
            for t, ba, who, alt, cons, test, cards in items)
    cor = "".join('<tr><td><b>%s</b></td><td>%s</td><td>%s</td></tr>' % r for r in CORRECTED)
    res = "".join('<tr><td><b>%s</b></td><td>%s</td><td>%s</td></tr>' % r for r in RESOLVED)
    dec = "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in DECIDED)
    return ('<h3 class="ndh">Undecided &#x2014; %d choices the implementation made on its own</h3><div class="unds">%s</div>'
            '<h3 class="ndh">Decided by the story text, with a consequence nobody weighed</h3><div class="unds">%s</div>'
            '<h3 class="ndh">Resolved since the first page &#x2014; by the code review and DEC-343</h3><div class="scroll"><table class="ndt"><thead><tr><th>About</th>'
            '<th>Dev-story state</th><th>Now, and who decided</th></tr></thead><tbody>%s</tbody></table></div>'
            '<p class="step">The evidence behind DEC-343 (<code>vote-interest-analysis/README.md</code>; a model without timing or approvals: trends, not guarantees)</p>'
            '<div class="scroll">%s</div>'
            '<p class="step">What the suite&#x2019;s hand-computed values became (recomputed here at both rates; the old literals asserted at the pre-review head)</p>'
            '<div class="scroll"><table class="vt" style="min-width:640px"><thead><tr><th>Value</th><th class="num">vi 5 (dev-story)</th><th class="num">vi 100 (now)</th>'
            '</tr></thead><tbody>%s</tbody></table></div>'
            '<h3 class="ndh">Proposals the Project Lead corrected</h3><div class="scroll"><table class="ndt"><thead><tr><th>About</th><th>Proposed</th>'
            '<th>Corrected to</th></tr></thead><tbody>%s</tbody></table></div>'
            '<h3 class="ndh">Decided &#x2014; for completeness</h3><div class="scroll"><table class="ndt"><thead><tr><th>Choice</th><th>In short</th><th>Decided by</th>'
            '<th>Test</th></tr></thead><tbody>%s</tbody></table></div>'
            % (len(UNDECIDED), und(UNDECIDED, "", "nobody decided"), und(STORY_UNWEIGHED, "st", "story, unweighed"), res, sweep(), suite_rows(), cor, dec))


# --------------------------------------------------------------------------- code-review findings (story file, "### Review Findings")
_RF = _STY[_STY.index("### Review Findings"):_STY.index("## Dev Notes")]
assert "2 decision-needed, 10 patch, 2 defer, 27 dismissed" in _RF
assert [_RF.count("- [x] [Review][%s]" % k) for k in ("Decision", "Patch", "Defer")] == [2, 10, 2]
assert _RF.count("- [ ]") == 0, "every finding is ticked"
# (category, kind, finding in words, resolution class, resolution in words, key the story's line contains)
FINDINGS = [
    ("decision", "test coverage &#xB7; AC1", "The blockchain test configurations declared <code>vote_interest = 5</code>, which AC1 forbade: every blockchain test ran at F = 200, "
     "never the production rate; the default was pinned only in the configuration and vote crates.",
     "fixed", "Project Lead: run the suite at the default. The configurations declare no <code>vote_interest</code>; <code>vote_snapshot</code> and the hand-computed "
     "values follow (<code>503a154</code>; at 100 since DEC-343, <code>533f4a7</code>: I(1000) = 1&#xA0;100, F = 10; stale test docs fixed in <code>1705191</code>).", "run the suite at 50"),
    ("decision", "verification &#xB7; AC9", "Deferred-work 669 (the builder and the validator read <code>last_node</code> at different positions) was closed by an argument, "
     "without the test AC9 asked for.",
     "accepted", "Option (a), the argument, recorded as an assumption &#x2014; the Project Lead did not answer; a test can still be asked for (undecided panel).",
     "Accepted (a), the argument"),
    ("patch", "test", "<code>utxo_output_is_not_paid_out_as_fee</code> made its block pass the new check by zeroing <code>mined_amount</code> instead of declaring a reward, "
     "though AC6 names it among the credit tests.", "fixed", "Runs on a chain with <code>mining_reward = 7</code>: the creator gets 7 and no fee.", "`utxo_output_is_not_paid_out_as_fee`"),
    ("patch", "test", "<code>balance_block_repeats_the_pre_state_in_ready</code> no longer observed the mined credit (its 3 had become 0).", "fixed",
     "Runs on a chain whose reward is 3; the creator credit is balance + 3 + 100.", "`balance_block_repeats_the_pre_state_in_ready`"),
    ("patch", "story record", "<code>extended_genesis</code>&#x2019;s mint changed <code>mined_amount</code> 25 &#x2192; 0 without a note in the Completion Notes.", "fixed",
     "Declared there, with the list of tests that still observe a non-zero mined credit.", "`extended_genesis`"),
    ("patch", "test", "The liveness test did not pin the exact boundary <i>s</i> = H (a <code>seq &lt;= h</code> mutant would survive) and checked the undo on two fields only.",
     "fixed", "Asserts <code>liveness_candidate(#3, 3) = Some(0)</code> at <i>s</i> = H; the undo is compared with a replica stopped at #3 over the whole projection.",
     "exact boundary `s = H`"),
    ("patch", "test", "The genesis-anchored joiner&#x2019;s refusal of a stale size-dependent reward was not tested (only the genesis node&#x2019;s step).", "fixed",
     "A joiner given the stale #3 deletes it in its pass and goes Ready on #2.", "refusal of a stale size-dependent reward"),
    ("patch", "doc", "Vote module docs: step 4 said &#x201C;after the resets below&#x201D; and the list left out the deviation penalty and the twin reset that run between "
     "steps 3 and 4.", "fixed", "Step 3 is now &#x201C;Resets&#x201D; and names all three; step 4 says the reset wins over the credit.", "Vote module docs"),
    ("patch", "structure &#xB7; doc", "<code>chain_info_pre_state</code> was a passthrough to <code>chain_info_served</code>; <code>chain_info_at_head</code>&#x2019;s doc still said "
     "Story 7.2 would complete the update set; the type doc said &#x201C;values read once&#x201D; although it now records declines.", "fixed",
     "One function, <code>projection_chain_info(served)</code>; both docs corrected. No behaviour change.", "`chain_info_pre_state` is a passthrough"),
    ("patch", "behaviour (advisory)", "<code>founder_report</code>: a literal <code>vote_interest = 0</code> gave no <code>InterestZero</code> when <code>vote_scale</code> "
     "was a program (the early return came first).", "fixed", "Each literal is judged on its own; a new encoder test.", "`founder_report`: a literal"),
    ("patch", "test doc", "<code>twin_of_a3</code>&#x2019;s doc still said &#x201C;three credits for node #0&#x201D;.", "fixed", "&#x201C;Three votes, one credit (DEC-176)&#x201D;.",
     "`twin_of_a3`"),
    ("patch", "knowledge base", "The operating model&#x2019;s I-08 row (the FR3 pass credits the header&#x2019;s <code>mined_amount</code>) still said &#x201C;not built&#x201D;.",
     "fixed", "Marked built (KB <code>523a20c</code>).", "Operating model I-08"),
    ("defer", "performance", "The engine apply now scans the payload per node in two passes, about 2&#xB7;<code>MAX_NODES</code>&#xB7;tx per block (the old commit was O(tx)); "
     "unmeasured on hardware.", "deferred", "Measure with the Epic 12 radio story&#x2019;s per-block timing; optimise only if material.", "scans the payload per node"),
    ("defer", "error classification", "<code>creator_of_retained</code> matches <code>IntegrityFailure</code> in its own arm but returns the same local error as a backend failure.",
     "deferred", "Owned by the open ruling on how a node releases a slot that fails its integrity check (O-026, DEC-320), as 7.1&#x2019;s <code>window.rs</code> precedent.", "`creator_of_retained` matches"),
]
for _c, _k, _f, _r, _w, _key in FINDINGS:
    assert _key in _RF, _key
assert [sum(f[0] == c for f in FINDINGS) for c in ("decision", "patch", "defer")] == [2, 10, 2]
# Stale text found while rebuilding this page (not review findings): asserted so the page drops them once fixed.
STALE = [
]
for _w, _t, _needle, _text in STALE:
    assert _needle in _text, _w


def findings_html():
    pill = {"fixed": "as", "accepted": "int", "deferred": "def"}
    rows = "".join('<tr><td><span class="vp add">%s</span><small>%s</small></td><td>%s</td><td><span class="vp %s">%s</span> %s</td></tr>'
                   % (c, k, f, pill[r], r, w) for c, k, f, r, w, _ in FINDINGS)
    stale = "".join("<li><b>%s</b>: %s.</li>" % (w, t) for w, t, _, _ in STALE)
    return ('<div class="scroll"><table class="ndt rf"><thead><tr><th>Category &#xB7; kind</th><th>Finding</th><th>Resolution</th></tr></thead><tbody>%s'
            '<tr><td><span class="vp add">dismissed</span></td><td colspan="2">27 findings dismissed by the triage (the story records only the count).</td></tr>'
            '</tbody></table></div>%s' % (rows, ('<p class="step">Found while rebuilding this page &#x2014; stale text, not review findings (the generator asserts each is still there)</p>'
            '<ul class="kbl">%s</ul>' % stale) if STALE else ''))


_PREV = lambda h: True
REVIEW_CARDS = [
    hunk_card(BC, "src/api/chain_config.rs", "review patch", "projection_chain_info replaces chain_info_pre_state / chain_info_served", [MOD_T, T_SRC, T_REV],
              "The passthrough pair becomes one function; <code>chain_info_at_head</code> calls it; the docs of both and of the type are corrected.",
              "Every caller of the per-block source (<code>mined_amount_mismatch</code>, <code>tail_obligation</code>) and the head binding.",
              prod(BC, "src/api/chain_config.rs", "projection_chain_info", "FR34 projections"), base=PRE[BC]),
    hunk_card(BC, "src/api/step.rs", "review patch", "mined_amount_mismatch: the renamed constructor", [MOD_T, T_REV],
              "One line: the source now comes from <code>projection_chain_info</code>. <code>tail_obligation</code> (<code>window.rs</code>) changes the same line the same way.",
              "The <code>mined_amount</code> check and, in <code>window.rs</code>, the FR51 tail binding.",
              prod(BC, "src/api/step.rs", "projection_chain_info"), base=PRE[BC]),
    hunk_card(VT, "src/lib.rs", "review patch", "vote module docs: step 3 names the resets", [MOD_T, T_LIV, T_REV],
              "Doc only: step 3 &#x201C;Resets&#x201D; lists the creator, the deviation&#x2019;s first-voted node and the twin equivocator; step 4 states that the reset wins.",
              "The crate&#x2019;s description of FR37; the order it states is the one <code>apply_value_for</code> runs.", lambda h: "Resets" in h, base=PRE[VT]),
    hunk_card(CF, "tools/config-encoder/src/lib.rs", "review patch", "founder_report: each literal judged on its own", [MOD_T, T_FND, T_REV],
              "<code>VoteScaleAbove5100</code> and <code>InterestZero</code> move above the both-known early return.",
              "The founder diagnostics; advisory only.", prod(CF, "tools/config-encoder/src/lib.rs", "Each literal is judged on its own"), base=PRE[CF]),
    hunk_card(CF, "src/lib.rs", "DEC-343 &#xB7; the default 100", "REGISTRY: vote_interest 50 -> 100", [MOD_T, T_DEF],
              "The one production line the follow-up decision (DEC-343, after the <code>vote_interest</code> sweep) changed.", "Every chain that omits ID 7.", prod(CF, "src/lib.rs", "spec_of(parameter::VOTE_INTEREST"), base=PRE[CF]),
]
assert git(BC, "diff", "--stat", "%s..%s" % (PRE[BC], HEAD[BC]), "--", "src/api/step.rs", "src/api/window.rs").count("|") == 2
_wd = git(BC, "diff", "-U0", "%s..%s" % (PRE[BC], HEAD[BC]), "--", "src/api/window.rs")
assert "-        let source = self.chain_info_pre_state(served);" in _wd and "+        let source = self.projection_chain_info(served);" in _wd
REVIEW_TEST_CARDS = [
    hunk_card(BC, "src/api/tests/crediting.rs", "review patch (test)", "the_liveness_credit_reaches_the_creator_of_s_minus_h: s = H and the whole projection", [MOD_T, T_LIV, T_REV],
              "Pins the exact boundary and compares the undo with a replica; the credit is 10 at the default rate.", "AC3.",
              lambda h: "s = H" in h or "same_projection" in h or "accumulated_vote_of(0), 10" in h, base=PRE[BC]),
    hunk_card(BC, "src/api/tests/crediting.rs", "review patch (test)", "a_size_dependent_reward_is_judged_at_the_pre_state: the joiner refuses", [MOD_T, T_SRC, T_REV],
              "A joiner fed the stale #3 deletes it and goes Ready on #2.", "AC4.", lambda h: "refusing" in h, base=PRE[BC]),
    hunk_card(BC, "src/api/tests/utxo.rs", "review patch (test)", "utxo_output_is_not_paid_out_as_fee on a rewarded chain", [MOD_T, T_MIN, T_REV],
              "Declares <code>mining_reward = 7</code> instead of zeroing the header.", "AC6.", _PREV, base=PRE[BC]),
    hunk_card(BC, "src/api/tests/forward.rs", "review patch (test)", "balance_block_repeats_the_pre_state_in_ready on a rewarded chain", [MOD_T, T_MIN, T_REV],
              "Declares <code>mining_reward = 3</code>; the credit is balance + 3 + 100.", "AC5 / AC6.",
              lambda h: "mined_balance_block" in h or "MINING_REWARD" in h or "tx_block(3, reg" in h, base=PRE[BC]),
    hunk_card(BC, "src/api/tests/mod.rs", "review decision 1 (test)", "the base configuration declares no vote_interest", [MOD_T, T_DEF, T_REV],
              "<code>TEST_VOTE_INTEREST</code> and its three entries go; the content regions shrink by three bytes.", "Every blockchain test.", _PREV,
              base=PRE[BC]),
    hunk_card(BC, "src/api/tests/fixtures.rs", "review decision 1 (test)", "vote_snapshot at the default rate", [MOD_T, T_DEF, T_REV],
              "<code>I(av) = av + min(&#x230A;av/10&#x230B;, 1000)</code>; the fixture docs follow (1&#xA0;100).", "Every hand-computed vote value in the suite.",
              lambda h: "vote_snapshot" in h or "av / 10" in h, base=PRE[BC]),
]


# --------------------------------------------------------------------------- files, tests
def ns(repo, path):
    a, d = next((x, y) for x, y, p in NS[repo] if p == path)
    return "+%d &#x2212;%d" % (a, d)


def is_test_file(repo, path):
    """A test file, or a source file whose every changed line (old and new side) lies inside its `mod tests`."""
    if "/tests/" in path or path.endswith("tests.rs"):
        return True
    t_new = test_start(repo, path)
    t_old = next((i + 1 for i, l in enumerate(show(repo, BASE[repo], path)) if l.startswith("mod tests")), 10 ** 9)
    o = n = 0
    for l in git(repo, "diff", "%s..%s" % (BASE[repo], HEAD[repo]), "--", path).split("\n"):
        if l.startswith(("diff --git", "index ", "--- ", "+++ ")):
            continue
        m = re.match(r"@@ -(\d+)(?:,\d+)? \+(\d+)", l)
        if m:
            o, n = int(m.group(1)), int(m.group(2))
        elif l.startswith("+"):
            if n < t_new:
                return False
            n += 1
        elif l.startswith("-"):
            if o < t_old:
                return False
            o += 1
        elif l.startswith(" "):
            o += 1
            n += 1
    return True


assert is_test_file(BC, "src/intake.rs") and not is_test_file(BC, "src/api/step.rs")
_ik = git(BC, "diff", "%s..%s" % (BASE[BC], HEAD[BC]), "--", "src/intake.rs")
assert "+    const OTHER_CONFIG_CONTENT: [u8; 29] = [" in _ik and "-    const OTHER_CONFIG_CONTENT: [u8; 26] = [" in _ik and "+        parameter::MINING_REWARD," in _ik

FILES = [
    ("f-vote", VT, "src/lib.rs", "vote src/lib.rs", "The engine: one credit per named node, the liveness credit, per-node apply and undo."),
    ("f-step", BC, "src/api/step.rs", "blockchain src/api/step.rs", "The shared step: the mined check, the <i>s</i> &#x2212; H read, the replay reward, one fee definition."),
    ("f-mod", BC, "src/api/mod.rs", "blockchain src/api/mod.rs", "The evidence reason and the derivation&#x2019;s two new fields."),
    ("f-cc", BC, "src/api/chain_config.rs", "blockchain src/api/chain_config.rs", "The pre-state chain-info source and its decline record."),
    ("f-sw", BC, "src/api/switch.rs", "blockchain src/api/switch.rs", "The inverse: candidate first, the reward debited."),
    ("f-prop", BC, "src/api/proposer.rs", "blockchain src/api/proposer.rs", "The rewind&#x2019;s candidate; the proposer&#x2019;s head bindings."),
    ("f-fwd", BC, "src/api/forward.rs", "blockchain src/api/forward.rs", "Tier 2&#x2019;s mined check; the Ready tail binding."),
    ("f-win", BC, "src/api/window.rs", "blockchain src/api/window.rs", "The custodian fee bound at the pre-state."),
    ("f-fact", BC, "src/api/fact.rs", "blockchain src/api/fact.rs", "The confirm reads cover the candidate."),
    ("f-sc", BC, "src/snake_chain.rs", "blockchain src/snake_chain.rs", "The replay predicate and the shared carry-forward test."),
    ("f-acq", BC, "src/api/acquisition.rs", "blockchain src/api/acquisition.rs", "Caller: the FR3 pass&#x2019;s tail binding."),
    ("f-sup", BC, "src/api/support.rs", "blockchain src/api/support.rs", "Caller: FR12 eligibility."),
    ("f-cfg", CF, "src/lib.rs", "configuration src/lib.rs", "ID 7 default, ID 28 literal-only, the accessor."),
    ("f-enc", CF, "tools/config-encoder/src/lib.rs", "configuration tools/config-encoder/src/lib.rs", "The founder report."),
    ("f-main", CF, "tools/config-encoder/src/main.rs", "configuration tools/config-encoder/src/main.rs", "The CLI option and the stderr lines."),
]
COVERED = {(r, p) for _, r, p, _, _ in FILES}
for repo in REPOS:
    for _, _, p in SRC[repo]:
        assert (repo, p) in COVERED or is_test_file(repo, p), p


def files_html():
    return "".join('<section class="filesec" id="%s"><div class="fh"><h3>%s</h3><span class="badge">%s</span><p>%s</p></div>%s</section>'
                   % (fid, title, ns(repo, path), role, file_cards(repo, path)) for fid, repo, path, title, role in FILES)


def test_rows():
    out = []
    files = [(VT, "src/lib.rs"), (BC, "src/api/tests/crediting.rs"), (CF, "src/tests.rs"), (CF, "tools/config-encoder/src/lib.rs")]
    for repo, path in files:
        old = tests_of(show(repo, BASE[repo], path))
        for name in tests_of(show(repo, HEAD[repo], path)):
            if name in old:
                continue
            d, ac = TEST_DESC[(repo, name)]
            out.append('<tr><td class="mono">%s</td><td class="mono">%s %s</td><td>%s</td><td>%s</td></tr>'
                       % (name, SHORTN[repo], path.replace("src/", "").replace("tools/config-encoder/", "encoder "), esc(d), "%s (%s)" % (AC_SHORT[ac], ac)))
    # no other test file gained a test
    for repo in REPOS:
        for _, _, p in SRC[repo]:
            if (repo, p) in files:
                continue
            assert set(tests_of(show(repo, HEAD[repo], p))) <= set(tests_of(show(repo, BASE[repo], p))), p
    assert len(out) == len(TEST_DESC), (len(out), len(TEST_DESC))
    return "".join(out)


TESTFILE_ROWS = "".join('<tr><td>%s</td><td class="mono">%s%s</td><td class="num">+%d &#x2212;%d</td></tr>'
                        % (SHORTN[r], p, "" if ("/tests/" in p or p.endswith("tests.rs")) else " <small>(its <code>mod tests</code> only)</small>", a, d)
                        for r in REPOS for a, d, p in SRC[r] if is_test_file(r, p))
KB_ROWS = "".join('<tr><td>#96</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (p, a, d) for a, d, p in NS_KB)
COMMIT_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td>%s</td></tr>' % (r, h, esc(s)) for r, (h, s) in COMMITS + KB_COMMITS)
MUT_ROWS = "".join('<tr><td class="mono">%s</td><td>%s</td><td>%s</td><td class="%s">%s</td></tr>' % (m, c, g, "ok" if r == "killed" else "warn", r)
                   for m, c, g, r in MUTANTS)
SIDE_FILES = "".join('<li><a href="#%s">%s</a></li>' % (fid, t.replace("configuration tools/config-encoder/src/", "encoder ")) for fid, _, _, t, _ in FILES)
RANGES = " &#xB7; ".join("%s %s &#x2192; %s (PR %s)" % (SHORTN[r], BASE[r], HEAD[r], PR[r]) for r in REPOS)
seg = lambda k: 100.0 * B[k] / B["tot"]
FPSUB = "".join('<th class="num grp">before</th><th class="num">after</th><th class="num">change</th>' for _ in SCHEMES)

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 7.2 review</title>
__CSS__
</head><body>
<div id="tip"></div>
<div class="layout">
<aside>
  <div class="side-h">Story 7.2</div>
  <ul>
    <li><a href="#top">Overview</a></li>
    <li><a href="#footprint">Node footprint</a></li>
    <li><a href="#glance">At a glance</a></li>
    <li><a href="#undecided">Changes nobody decided</a></li>
    <li><a href="#algos">Implemented algorithms</a></li>
    <li><a href="#essence">What this story is</a></li>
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
    <p class="kicker">configuration &#xB7; vote &#xB7; blockchain &#xB7; FR6, FR9, FR35, FR36, FR37 &#xB7; DEC-176, DEC-178, DEC-179, DEC-217, DEC-305, DEC-306, DEC-336..343</p>
    <h1>Story 7.2 &#x2014; Incremental projection maintenance and creator crediting</h1>
    <p class="dim" style="margin-top:6px">Status: <b>done</b> &#x2014; the final state of the story branches, after the code review (2 decisions, 10 patches applied, 2 deferred,
      27 dismissed) and the follow-up decision DEC-343 (the <code>vote_interest</code> default 100, from a sweep). Every create-story decision ratified (D1 (b), D2 (c&#x2032;),
      D3&#x2013;D6 (a), D7 (b)). Draft PRs: configuration #13, vote #12, blockchain #47, KB #96. The shared per-block step and its exact inverse now give one vote
      credit per named node and the liveness credit, check <code>mined_amount</code> against the reward at the block&#x2019;s pre-state (skipping where chain-info
      declines), and pay the replay reward &#x2014; on the FR3 pass, the head extension, the switch walk and the evidence rewind alike. The late-node penalty moved to Story 7.7.</p>
    <p class="dim mono" style="margin-top:4px">__RANGES__ &#xB7; KB PR #96</p>
    <div class="stats">
      <div class="stat"><span class="k">source files</span><span class="v">__NFILES__</span><span class="n">3 code repositories (23 + 1 + 4); no manifest touched</span></div>
      <div class="stat"><span class="k">lines (source)</span><span class="v">+__ADD__ / &#x2212;__DEL__</span><span class="n">__LOGIC__ production logic</span></div>
      <div class="stat"><span class="k">tests</span><span class="v">+__NEWT__</span><span class="n">blockchain __BC0__ &#x2192; __BC1__, vote __VT0__ &#x2192; __VT1__, configuration __CF0__ &#x2192; __CF1__, config-encoder __EN0__ &#x2192; __EN1__ (static counts; runs: 607, 71, 72 + 1, 32 per scheme)</span></div>
      <div class="stat"><span class="k">clippy</span><span class="v">0</span><span class="n">new warnings, <code>-D warnings</code>, all three schemes; Miri <code>init_</code> 6/6 and 2/2</span></div>
      <div class="stat"><span class="k">code review</span><span class="v">14 + 27</span><span class="n">2 decisions, 10 patches (all applied), 2 deferred; 27 dismissed</span></div>
      <div class="stat"><span class="k">new unsafe</span><span class="v">0</span><span class="n">in production, asserted over all diffs; one new test constructor uses the tests&#x2019; usual <code>assume_init</code> after <code>init</code></span></div>
      <div class="stat"><span class="k">margin</span><span class="v">&#x2212;10&#xA0;B</span><span class="n">bls-min-sig only (peak +8&#xA0;B); static RAM unchanged; flash +732 / +720 / +692&#xA0;B (re-measured after the review)</span></div>
      <div class="stat"><span class="k">mutants</span><span class="v">11 / 13</span><span class="n">killed incl. M8 after a new test; V1 equivalent; V2 exposed an unreachable check (removed)</span></div>
    </div>
    <div class="budget">
      <div class="bar"><div class="seg add" style="width:__S_CODE__%"></div><div class="seg doc" style="width:__S_DOC__%"></div>
        <div class="seg" style="width:__S_TEST__%;background:var(--muted)"></div><div class="seg misc" style="width:__S_MISC__%"></div></div>
      <div class="legend"><span class="lg"><i class="add"></i>production logic __B_CODE__</span>
        <span class="lg"><i class="doc"></i>doc-comments __B_DOC__</span>
        <span class="lg"><i style="background:var(--muted)"></i>test code __B_TEST__</span>
        <span class="lg"><i class="misc"></i>comments / blank / attributes __B_MISC__</span></div>
      <p class="note">Added Rust lines over the three repositories (a line inside a file&#x2019;s <code>mod tests</code> or a test file counts as test code). Only the
        production-logic slice is rendered as diffs below, item by item; long doc-comments collapse behind a marker (hover it), long functions collapse their
        unchanged runs. Tests are tabulated; the knowledge base is listed.</p>
    </div>
    <div class="callout"><b>Reading order that works.</b> <i>What does 7.2 do, and where?</i> Figure 1 (at a glance): six lanes, the new parts accented.
      <i>Was the task understood?</i> Algorithmic changes nobody decided: __NUND__ choices the implementation made on its own &#x2014; start with the first three
      (the liveness skip by line order, the per-node rewrite, the decline on any <code>None</code>) &#x2014; then one story-text choice with an unweighed
      consequence, what the code review and DEC-343 resolved (the vi-5 test pinning, the default 100 with its sweep evidence) and the Project Lead&#x2019;s corrections.
      <i>What did the review change?</i> The findings panel lists all 14 findings in words and shows the review patches as diffs (pre-review head &#x2192; final). <i>Which algorithms run now?</i> Procedures A&#x2013;F, steps marked new / changed / unchanged beside the
      story&#x2019;s own sentences. <i>How does it work on real values?</i> Figure 2 (one block&#x2019;s FR37 steps and their undo, then the liveness credit on the W6
      chain) and Figure 3 (the credit mined + fees + reward, and the pre-state source serving vs declining); then the code cards, starting with
      <code>apply_value_for</code>, <code>derive_block</code>, <code>mined_amount_mismatch</code> and <code>ProjectionChainInfo</code>. Rates: the vote-crate tests use
      <code>vote_interest</code> 50 explicitly (F = 20); the blockchain suite runs at the registry default 100 (F = 10).</div>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose">The node&#x2019;s own ELF, <code>footprint.py --scheme S --json</code> in the same checkout path: <i>before</i> on <code>main</code>, <i>after</i> on the
      final story branches (re-measured after the code review and DEC-343: unchanged against the dev-story measurement &#x2014; the review touched tests, docs, a rename
      and the encoder, DEC-343 one registry byte). Bytes; from <code>story-7-2-review.base.footprint.json</code> and <code>story-7-2-review.footprint.json</code>. No new RAM state: static RAM, the task
      <code>POOL</code> and the probe <code>SLOT</code> are unchanged on every scheme. The new <i>s</i> &#x2212; H read frame (<code>creator_of_retained</code>, a
      <code>MAX_BLOCK_SIZE</code> buffer) sits beside the deepest paths, so the node peak moves only on <code>bls-min-sig</code> (+8&#xA0;B, margin &#x2212;10&#xA0;B);
      <code>max_nodes_fit</code> is unchanged. Flash grows with the new checks. Change is tinted by effect:
      <span style="color:var(--warn)">worse</span> / <span style="color:var(--ok)">better</span>.</p>
    <div class="scroll"><table class="fp"><thead>
      <tr><th></th><th class="num grp" colspan="3">schnorr</th><th class="num grp" colspan="3">bls-min-sig</th><th class="num grp" colspan="3">bls-min-pk</th></tr>
      <tr><th>Metric</th>__FPSUB__</tr></thead><tbody>__FOOTPRINT__</tbody></table></div>
    <p class="prose" style="margin-top:10px">The probe rows are the footprint probe&#x2019;s per-entry-point worst cases (opaque storage): <code>receive_block</code>
      +40 / +24 / +24&#xA0;B, <code>initialize_from_storage</code> +16 / +8 / +8&#xA0;B, <code>process_genesis</code> +48 / +48 / 0&#xA0;B, <code>on_tick</code> +8&#xA0;B,
      <code>receive_support</code> 0. All three schemes pass the stack gate (<code>stack_ok</code>, margin &#x2265; 0).</p>
  </section>

  <section class="b" id="glance">
    <h2>At a glance</h2>
    <div class="dia">
      <div class="dia-h">Figure 1 &#x2014; what Story 7.2 does, and where: the shared step, its inverse, its drivers, and the parts off the step</div>
      <div class="strip-legend"><span><i class="g-new"></i>new or changed in 7.2</span><span><i class="g-old"></i>existing (the story that built it)</span>
        <span><i class="g-ok"></i>accepted / applied / served</span><span><i class="g-ev"></i>refused as evidence</span>
        <span><i class="g-loc"></i>local failure, or a declined source (skip)</span></div>
      __GLANCE__
      <p class="dia-c"><b>A.</b> Every driver builds the per-block chain-info source at the block&#x2019;s pre-state: served when the projection is complete, declined at
        every position of a window-anchored pass. <b>B.</b> <code>derive_block</code> gains every new fallible step: the <code>mined_amount</code> check (skipped where
        its resolution read a declined value), the one header read of block <i>s</i> &#x2212; H, the replay reward and the extended overflow check. <b>C.</b> The commit
        hands the candidate to the vote engine, which now computes each node&#x2019;s value on its own: interest, one credit however many name it, the resets, then
        F. <b>D.</b> The switch undo and the evidence rewind read the same candidate first and undo exactly. <b>E.</b> Tier 2 judges a literal reward; the FR51 tail
        binding and the proposer read the configured values at the right state. <b>F.</b> The configuration side: ID 7 = 100 (DEC-343), ID 28 literal-only, the accessor, and the
        founder report. Hover any box for its function and rule.</p>
    </div>
  </section>

  <section class="b" id="undecided">
    <h2>Algorithmic changes nobody decided</h2>
    <p class="prose">Was the task understood? Not conformance to the acceptance criteria (the AC table keeps that), but the choices about how the algorithms work that
      no decision, requirement or the story fixed &#x2014; an order, what a failure counts as, a fallback, a mechanism. Each is read from the code at the branch heads
      (the generator asserts the lines it cites): before &#x2192; after, who decided, the alternatives, the consequence if wrong, and the pinning test.</p>
    __UNDECIDED__
  </section>

  <section class="b" id="algos">
    <h2>Implemented algorithms</h2>
    <p class="prose">The procedures the code now runs, written from the source in its order (the generator asserts the order of the key lines). Each step is marked
      <span class="nm n">new</span><span class="nm c">changed</span><span class="nm u">unchanged</span> against <code>main</code>. On the right, the story&#x2019;s own
      sentences, each marked as matching, differing, or not specified (&#x201C;elsewhere&#x201D;).</p>
    __ALGOS__
  </section>

  <section class="b" id="essence">
    <h2>What this story is</h2>
    <div class="dia">
      <div class="dia-h">Figure 2 &#x2014; one block&#x2019;s FR37 steps 1&#x2013;4 on real values, its undo, and the liveness credit on a chain</div>
      <p class="step" style="margin-top:4px">The vote engine on two test blocks (vote crate: <code>vote_scale</code> 1000, <code>vote_interest</code> 50, so F = &#x2308;1000/50&#x2309; = 20)</p>
      <div class="scroll"><table class="vt"><thead><tr><th>Node</th><th class="num">before</th><th>(1) interest</th><th>(2) credit</th><th>(3) reset</th><th>(4) liveness</th>
        <th class="num">after</th><th class="num">before 7.2</th><th>undo</th></tr></thead><tbody>__EX1__</tbody></table></div>
      <p class="dia-c">Rows 1&#x2013;3: <code>a_node_named_by_several_transactions_gets_one_credit_and_undo_removes_one</code> &#x2014; a block by node 1 with four transfers voting
        3, 3, 3, 5. Node 3 is named three times and gains <b>one</b> credit: 2&#xA0;000 + 100 + 1&#xA0;000 = <b>3&#xA0;100</b>; before 7.2 it gained three (5&#xA0;100).
        Row 4: <code>the_liveness_credit_goes_to_the_candidate_and_undo_removes_it</code> &#x2014; a block by node 1 voting 7, with node 7 as the creator of
        <i>s</i> &#x2212; H: 100 + 5 + 1&#xA0;000 + 20 = <b>1&#xA0;125</b>. The undo runs the steps backwards per node: minus F, minus the one credit, then the unique
        interest pre-image (105 &#x2192; 100, 2&#xA0;100 &#x2192; 2&#xA0;000); the creator is restored from its snapshot. Every number recomputed here with the engine&#x2019;s
        rules and asserted against the tests&#x2019; literals.</p>
      <p class="step">When the candidate gets nothing (<code>the_liveness_credit_skips_every_excluded_candidate</code>, vi 50)</p>
      <div class="scroll"><table class="vt" style="min-width:640px"><thead><tr><th>Candidate</th><th>its value after the block</th><th>why</th></tr></thead><tbody>__SKIPS__</tbody></table></div>
      <p class="step">Through the shared step: the W6 harness (H = 3, the registry default <code>vote_interest</code> 100 the blockchain suite now runs at, so F = &#x2308;1000/100&#x2309; = 10)</p>
      <div class="scroll">__CHAIN__</div>
      <p class="dia-c"><code>the_liveness_credit_reaches_the_creator_of_s_minus_h</code>: at #3 (<i>s</i> = H, the boundary) the candidate is node 0, the creator of #0 &#x2014;
        and also of #3, so its reset wins and it stays 0. At #4 (by node 1) the candidate is node 0 again (creator of #1), now not reset: <b>0 + 10 = 10</b>. The test
        also pins <code>liveness_candidate</code>: <code>Some(0)</code> at the exact boundary <i>s</i> = H (#3), <code>None</code> at <i>s</i> = 2 &lt; H,
        <code>Some(0)</code> at #4, <code>None</code> at #4 with <code>seed_from</code> 5 (a window-anchored pass below <i>a</i> + H); <code>undo_active_head</code> takes the
        10 back and the whole projection equals a replica stopped at #3 (the boundary and the whole-projection check are review patches; before the review and DEC-343 the
        test ran at vi 5 and the credit was 200).</p>
    </div>
    <div class="dia">
      <div class="dia-h">Figure 3 &#x2014; the creator credit mined + fees + reward, and the pre-state source serving vs declining</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Test / path</th><th>Block</th><th class="num">mined</th><th class="num">fees</th><th class="num">replay reward</th>
        <th class="num">credit</th><th>creator balance</th></tr></thead><tbody>__CREDITS__</tbody></table></div>
      <p class="dia-c">The replay reward is configuration ID 28&#x2019;s default 100, literal-only (DEC-341). A balance block (FR50) and a chain-config block (FR49) are
        replay-bearing by type; a transaction block only with a zero-input carry-forward (FR51), and then once however many it carries. The genesis blocks earn
        nothing. <code>mined</code> must equal the chain&#x2019;s <code>mining_reward</code>, so the tests that observe it declare one (5 in the sequence-one test; 3 and 7 in
        the two tests the code review moved onto rewarded chains instead of zeroing the header).</p>
      <p class="step"><code>mining_reward = 10 &#xB7; GETCHAININFO 1</code> (program <code>71 01 00 10 0A 42 01</code>: GETCHAININFO 1, PUSH_U8 10, MUL, RET)</p>
      <div class="scroll"><table class="vt"><thead><tr><th>Block</th><th class="num">pre-state watermark</th><th>source</th><th>GETCHAININFO 1</th><th>reward</th>
        <th class="num">carried <code>mined_amount</code></th><th>verdict</th></tr></thead><tbody>__SRCROWS__</tbody></table></div>
      <p class="dia-c">Rows 1&#x2013;4: <code>a_size_dependent_reward_is_judged_at_the_pre_state</code> &#x2014; the count is read <b>before</b> the block&#x2019;s own registration,
        so #2 (which registers node 1) pays 10 and #3 pays 20; a #3 carrying #2&#x2019;s 10 is refused. A genesis-anchored joiner serves the same counts and agrees, and
        a joiner given the stale #3 deletes it in its FR3 pass and goes Ready on #2 (row 4, added by the review).
        Rows 5&#x2013;7: <code>a_declined_chain_info_read_skips_the_check</code> &#x2014; declined, the program traps, resolution falls through to the default 0, and the check is
        <b>skipped</b>: neither 999 nor the fall-through 0 is judged. A literal reward never asks the source, so it is judged even there. Nested
        (<code>a_nested_decline_is_recorded</code>): <code>mining_reward = GETCONFIG(registration_price)</code> with a chain-info price gives 100 (the price&#x2019;s default)
        with <code>declined()</code> true when declined, 10 when served.</p>
      <p class="step">Where the source serves</p>
      <div class="scroll">__SITES__</div>
      <p class="dia-c">Accented: served; dashed: declined (hover for the pinning test). The window-anchored pass declines at every position (no chain-info in a window-anchored pass, D5 / DEC-340), so a joiner trusts a
        chain-info reward over its segment and judges it from Ready on.</p>
    </div>
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <div class="scroll"><table><thead><tr><th>Item</th><th>State</th><th>What it does</th><th>Built / reused by</th></tr></thead>
      <tbody>__API__</tbody></table></div>
  </section>

  <section class="b" id="acs">
    <h2>AC &#x2194; code &#x2194; test</h2>
    <div class="scroll"><table><thead><tr><th>Acceptance criterion</th><th>Requires</th><th>Where</th><th>Covered by</th></tr></thead>
      <tbody>__ACS__</tbody></table></div>
  </section>

  <section class="b" id="review">
    <h2>Code-review findings</h2>
    <p class="prose">Code review 2026-11-27, full mode: Blind Hunter and Edge Case Hunter over the production diff, Acceptance Auditor over the whole diff with the story and the
      knowledge base. The review&#x2019;s own categories (decision / patch / defer); the kind is this page&#x2019;s one-word reading of the area. Each finding is asserted against
      the story file&#x2019;s &#x201C;Review Findings&#x201D; list. Commits: blockchain <code>503a154</code>, vote <code>7e7c413</code>, configuration <code>bc3e6c2</code>, KB
      <code>523a20c</code>; then DEC-343: configuration <code>a54cb20</code>, blockchain <code>533f4a7</code>, KB <code>12fc426</code>; then the stale
      <code>vote_interest</code> test docs: blockchain <code>1705191</code> (the matching <code>deferred-work.md</code> line was corrected beside it).</p>
    __FINDINGS__
    <p class="step">The review patches and DEC-343 in production code, as diffs from the pre-review heads (__PRERANGES__)</p>
    <div class="review-cards">__REVIEWCARDS__</div>
    <p class="step">The review&#x2019;s test patches</p>
    <div class="review-cards">__REVIEWTESTCARDS__</div>
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <div class="dia">
      <div class="dia-h">Example A &#x2014; the founder report (config-encoder, DEC-179)</div>
      <div class="scroll"><table class="vt"><thead><tr><th>Source</th><th class="num">vs</th><th class="num">vi</th><th class="num">vi / vs</th><th class="num">N*</th>
        <th class="num">--network-size</th><th>warnings</th></tr></thead><tbody>__FOUNDER__</tbody></table></div>
      <p class="dia-c">N* = &#x2308;5&#xB7;vs / vi&#x2309;, recomputed here and asserted against the six founder tests: 5&#xA0;000 / 100 = <b>50</b> at the DEC-343 defaults
        (100 at the dev-story&#x2019;s 50); 5&#xA0;000 / 49 = 102.04 &#x2192; 103; 25&#xA0;505 / 255 = 100.02 &#x2192; 101. 255 / 5&#xA0;101 is just under 5 %, which is why
        5&#xA0;100 is the scale limit. The last row is the code-review patch: a literal&#x2019;s own warning fires even when the other parameter is a program. The report
        changes neither the verdict nor the bytes; the CLI prints it to stderr after the byte count.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example B &#x2014; the custodian fee bound at the pre-state (FR51 tail obligation, the 7.1 deferral)</div>
      <div class="scroll"><table class="vt" style="min-width:720px"><thead><tr><th>Unspent outputs</th><th>fee (served)</th><th>served verdict</th>
        <th>with the unbound default fee 1</th><th>declined</th></tr></thead><tbody>__TAILS__</tbody></table></div>
      <p class="dia-c"><code>a_chain_info_custodian_fee_binds_the_tail_classification</code>: <code>custodian_fee = 10 &#xB7; GETCHAININFO 1</code>, one registered node. Served,
        the program&#x2019;s 10 decides: two outputs of 5 owe nothing although the old unbound read (falling through to the default 1) would have demanded a
        carry-forward. Declined, the binding is not judged at all &#x2014; returned as <code>None</code>. Mutant M8 survived until this test was added.</p>
    </div>
  </section>

  <section class="b" id="files">
    <h2>Per-file changes</h2>
    __FILES__
    <section class="filesec" id="f-other"><div class="fh"><h3>Tests and knowledge base</h3><p>Listed, not diffed.</p></div>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Test file</th><th class="num">Lines</th></tr></thead><tbody>__TESTFILES__</tbody></table></div>
      <p class="prose" style="margin-top:10px">Beyond the new tests: the blockchain test configurations declare no <code>vote_interest</code>, so the suite runs at the
        registry default 100 (review decision 1, then DEC-343; <code>vote_snapshot</code> = <code>av + min(&#x230A;av/10&#x230B;, 1000)</code>; the second content region
        differs from the base by a <code>mining_reward</code> 0 literal, and <code>SMALL_BLOCK_SIZE_LIMIT</code> follows the 32-byte content); <code>rewarded_test_chain</code>, <code>rewarded_config_builder</code>,
        <code>chain_config_block_mined</code>, <code>balance_block_mined</code> and <code>admit_rewarded_anchor</code> let the credit tests carry a non-zero
        <code>mined_amount</code>; fixtures that used one with reward 0 now carry 0; the <code>alt</code> fixture clamps <code>received</code> to one credit, and the
        expected vote values follow the cap and the rate (3&#xA0;015 &#x2192; 1&#xA0;100, 2&#xA0;000 &#x2192; 1&#xA0;000, <code>vote_snapshot(6000)</code> &#x2192; <code>vote_snapshot(1000)</code>);
        the credit tests the review flagged run on rewarded chains; <code>intake.rs</code>&#x2019;s test <code>OTHER_CONFIG_CONTENT</code> now differs from its base by a
        <code>mining_reward</code> 0 literal instead of <code>vote_interest</code> 5 (26 &#x2192; 29 bytes, <code>1705191</code>); <code>long_chain</code> re-signs each block
        with its creator&#x2019;s real vote so the liveness credit is in it; <code>reads_hold</code> / <code>undo_block</code> callers pass <code>None</code>.</p>
      <ul class="kbl">
        <li><b>Decisions</b> (register): DEC-336 late-node penalty to Story 7.7; DEC-337 reset + hold at 0 for min(H, 255); DEC-338 the <code>u8</code> hold count;
          DEC-339 one header read of <i>s</i> &#x2212; H; DEC-340 no chain-info in a window-anchored pass, checks only; DEC-341 ID 28 literal-only; DEC-342 the
          deviation&#x2019;s top node skips F; DEC-343 (after the review) the <code>vote_interest</code> default 100, amending DEC-176 (b).</li>
        <li><b>Built figures</b>: operating model (I-08 built, from the review; the Built cells 7.2 left), register statuses, measured figures; PRD FR12 / FR36 / FR37 / FR38;
          specification &#xA7;4.1 (ID 7 = 100), &#xA7;4.6 rule 5, &#xA7;11; F = 10 and N* = 50 where the KB quoted the defaults.</li>
      </ul>
      <div class="scroll"><table><thead><tr><th>PR</th><th>File</th><th class="num">Lines</th></tr></thead><tbody>__KBROWS__</tbody></table></div>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Commit</th><th>Subject</th></tr></thead><tbody>__COMMITS__</tbody></table></div>
    </section>
  </section>

  <section class="b" id="tests">
    <h2>Tests and mutants</h2>
    <p class="prose">Static <code>#[test]</code> counts: blockchain __BC0__ &#x2192; __BC1__, vote __VT0__ &#x2192; __VT1__, configuration __CF0__ &#x2192; __CF1__,
      config-encoder __EN0__ &#x2192; __EN1__ (the review added one encoder test and assertions inside existing tests). Runs at the final heads: blockchain 607 / 607, vote
      71 / 71, configuration 72 + 1, config-encoder 32 per scheme; clippy 0; Miri <code>init_</code> 6/6 (blockchain) and 2/2 (vote). Every added test:</p>
    <div class="scroll"><table><thead><tr><th>Test</th><th>File</th><th>Asserts</th><th>Covers</th></tr></thead>
      <tbody>__TESTROWS__</tbody></table></div>
    <p class="prose" style="margin-top:12px">The mutation pass over the new checks (dev run: sources backed up, restored with a fresh mtime and byte-compared;
      <code>cargo test --lib</code> parsed without <code>-q</code>). Results from the run&#x2019;s <code>result.txt</code>; M8&#x2019;s later kill and V2&#x2019;s removal from the
      Completion Notes and commits <code>a4ee3a1</code> / <code>cec93cc</code>. The run predates the review; not re-run since (the review&#x2019;s <i>s</i> = H assert now
      also catches a <code>seq &lt;= h</code> mutant, which the review flagged as surviving).</p>
    <div class="scroll"><table><thead><tr><th>Mutant</th><th>Change</th><th>What it guards</th><th>Result</th></tr></thead>
      <tbody>__MUTROWS__</tbody></table></div>
  </section>

  <section class="b" id="checklist">
    <h2>Reviewer checklist</h2>
    <ol class="checklist">
      <li><label><input type="checkbox"><span>The liveness skip by order (<code>apply_value_for</code>): <code>reset_by</code> returns 0 before <code>target == Some(node_id)</code>;
        in <code>undo_value_for</code> snapshot nodes return before the &#x2212;F. Decide whether to restore the explicit check for Story 7.7&#x2019;s sake.</span></label></li>
      <li><label><input type="checkbox"><span><code>ProjectionChainInfo</code>&#x2019;s <code>_ =&gt; None</code> records a decline: confirm every allocated chain-info id is served
        (today ID 1 only) and that Story 7.6 allocates and serves the currency in one change &#x2014; otherwise the <code>mined_amount</code> check is skipped on every node
        and the header&#x2019;s value is credited.</span></label></li>
      <li><label><input type="checkbox"><span>The rewind&#x2019;s <code>seed_from</code> 0: the argument in <code>liveness_candidate</code>&#x2019;s doc (the switch bound <i>A</i> &#x2265; <i>a</i> + H for the switch,
        DEC-211; the window condition <i>p</i> &#x2212; W &#x2265; <i>a</i> with H &lt; W for the rewind, DEC-262) holds for every caller of <code>vote_projection</code>.</span></label></li>
      <li><label><input type="checkbox"><span>The per-node apply&#x2019;s cost: 2&#xB7;N&#xB7;tx vote reads per block at N = 1&#xA0;000 &#x2014; the review deferred it to the Epic 12
        per-block timing; accept, or time one apply on the board now.</span></label></li>
      <li><label><input type="checkbox"><span>Deferred-work 669 closed by argument (review decision 2, recorded as an assumption without an answer): accept the argument, or ask
        for the test (a deviation whose block registers a node; evidence built and judged).</span></label></li>
      <li><label><input type="checkbox"><span>The <code>vote_interest</code> default 100 (DEC-343; F = 10, N* = 50) is what the suite now exercises; the vote crate&#x2019;s own tests stay at an explicit
        50. Confirm the sweep evidence (panel) is enough before the first chain &#x2014; the default is consensus-relevant.</span></label></li>
      <li><label><input type="checkbox"><span>Not built end to end: a window-anchored joiner over a chain-info reward, and the switch-replay refusal of a chain-info
        reward (both share <code>derive_block</code>; unit-level skip tests only). Also not built: a blockchain-level case of the deviation top-node skip (D7) through the rewind, and AC5&#x2019;s approval-run attribution test.</span></label></li>
      <li><label><input type="checkbox"><span><code>tail_obligation</code> returns <code>None</code> for &#x201C;not judged&#x201D;: note for Stories 8.3 / 9.5 that a creator-side
        caller must not read it as &#x201C;no carry-forward to build&#x201D;.</span></label></li>
      <li><label><input type="checkbox"><span>No configuration: <code>mined_amount_mismatch</code> answers <code>false</code> and <code>replay_reward</code> 0 &#x2014; confirm no step path
        runs without one, or make it local like <code>tail_obligation</code>.</span></label></li>
      <li><label><input type="checkbox"><span><code>warnings_change_neither_the_verdict_nor_the_bytes</code> compares <code>encode</code> with itself: the guarantee is structural
        (<code>encode</code> never calls the report). Accept or strengthen.</span></label></li>
      <li><label><input type="checkbox"><span>Chain compatibility: a chain that omits ID 7 now runs at 100, and a chain with an ID 28 program is refused at acceptance.</span></label></li>
      <li><label><input type="checkbox"><span>Merge order: configuration #13 (ID 7 = 100, ID 28, the accessor) and vote #12 (the API change) with or before blockchain #47 (its suite
        assumes the default 100); KB #96.</span></label></li>
    </ol>
  </section>

  <footer>Generated by <code>story-7-2-review.gen.py</code> from git (final branch heads, and the pre-review heads for the review deltas), the story file&#x2019;s review findings,
    the decision register and the <code>vote_interest</code> sweep README, the two footprint JSONs and the mutation run&#x2019;s result file; local working file, not published.</footer>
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
    "__CF0__": str(TC[CF][0]), "__CF1__": str(TC[CF][1]), "__EN0__": str(TC_ENC[0]), "__EN1__": str(TC_ENC[1]),
    "__S_CODE__": "%.2f" % seg("code"), "__S_DOC__": "%.2f" % seg("doc"), "__S_TEST__": "%.2f" % seg("tests"),
    "__S_MISC__": "%.2f" % seg("misc"), "__B_CODE__": nb(B["code"]), "__B_DOC__": nb(B["doc"]), "__B_TEST__": nb(B["tests"]),
    "__B_MISC__": nb(B["misc"]), "__NUND__": str(len(UNDECIDED)),
    "__FPSUB__": FPSUB, "__FOOTPRINT__": footprint_rows(), "__GLANCE__": glance(),
    "__EX1__": ex1_rows(), "__SKIPS__": skip_rows(), "__CHAIN__": chain_table(), "__CREDITS__": credit_rows(), "__SRCROWS__": src_rows(),
    "__SITES__": sites(), "__FOUNDER__": founder_rows(), "__TAILS__": tail_rows(),
    "__API__": "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in API_ROWS),
    "__ACS__": "".join('<tr><th scope="row">%s (%s)</th><td>%s</td><td>%s</td><td>%s</td></tr>' % (r[1], r[0], r[2], r[3], r[4]) for r in AC_ROWS),
    "__UNDECIDED__": nd_html(), "__ALGOS__": algos_html(),
    "__FINDINGS__": findings_html(), "__REVIEWCARDS__": "".join(REVIEW_CARDS), "__REVIEWTESTCARDS__": "".join(REVIEW_TEST_CARDS),
    "__PRERANGES__": " &#xB7; ".join("%s %s &#x2192; %s" % (SHORTN[r], PRE[r], HEAD[r]) for r in REPOS),
    "__FILES__": files_html(), "__SIDEFILES__": SIDE_FILES, "__TESTFILES__": TESTFILE_ROWS,
    "__KBROWS__": KB_ROWS, "__COMMITS__": COMMIT_ROWS, "__TESTROWS__": test_rows(), "__MUTROWS__": MUT_ROWS,
}
page = PAGE
for k in sorted(rep, key=len, reverse=True):
    page = page.replace(k, rep[k])
for blk in re.findall(r"<script>.*?</script>|<style>.*?</style>", page, flags=re.S):
    assert all(ord(c) < 128 for c in blk), "non-ASCII inside script/style"
    assert not re.search(r"&#x?[0-9A-Fa-f]+;|&[a-z]+;", blk), "entity inside script/style"
page = "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in page)
with open(OUT, "w", encoding="ascii") as fh:
    fh.write(page)
left = sorted(set(re.findall(r"__[A-Z0-9_]+__", re.sub(r"<script>.*?</script>", "", page, flags=re.S))))
assert not left, left
for _a in set(re.findall(r'href="#([^"]+)"', page)):
    assert ('id="%s"' % _a) in page, _a
_ids = re.findall(r'\sid="([^"]+)"', page)
assert len(_ids) == len(set(_ids)), sorted({i for i in _ids if _ids.count(i) > 1})
print("wrote", OUT, len(page), "bytes; budget:", B, "tests:", {SHORTN[r]: v for r, v in TC.items()}, "encoder:", TC_ENC, "origins:", ORIG)

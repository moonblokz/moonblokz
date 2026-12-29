#!/usr/bin/env python3
"""Generates story-7-1-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 7.1, complex-
transaction input signatures and the FR34 projection audit: the DEC-196 input
preimage in chain-types (DEC-331), every input signature verified in the shared
per-block step in the order resolve -> verify -> spend (DEC-332..334), a complex
transaction needs an output (DEC-308), the FR51 tail-drop obligation reads the
dropping block (DEC-330), and the available-UTXO bitfield sized in bytes by a
const generic, 4 B in production (DEC-318). Final, post-code-review state (story done).

Code lines come verbatim from git (`main..story-7-1-input-signatures` in every
touched repository; whole function units, old vs new, or git -U3 hunks; the
shared helpers are copied from story-12-2-review.gen.py). Footprint numbers come
from story-7-1-review.base.footprint.json ('before', main) and
story-7-1-review.footprint.json ('after'), both `footprint.py --scheme S --json`
in the same checkout path.

Figure 2's bytes were computed with the code's own functions: a scratch binary
linking moonblokz-chain-types at the branch (path dependency) built the fixture
transactions of `a_failed_input_signature_leaves_nothing_applied` exactly as
`utxo_tx` / `sign_inputs` build them, took `input_signing_preimage`, and checked
the signatures with moonblokz-crypto, once per scheme. Its outputs are the FX_*
constants below; the layout is recomputed here from the chain-types source
constants and asserted against them.
Run: python3 -I story-7-1-review.gen.py
"""
import ast, difflib, json, os, re, subprocess, sys

WS = __file__.rsplit("/", 1)[0]
CT = WS + "/moonblokz-chain-types"
CF = WS + "/moonblokz-configuration"
BC = WS + "/moonblokz-blockchain"
RT = WS + "/moonblokz-node-runtime"
ND = WS + "/moonblokz-node-rp2040"
KB = WS + "/moonblokz-info"
OUT = WS + "/story-7-1-review.html"
FPJ_B = WS + "/story-7-1-review.base.footprint.json"
FPJ_A = WS + "/story-7-1-review.footprint.json"
STORY = WS + "/_bmad-output/implementation-artifacts/7-1-complex-transaction-input-signatures-fr34-projection-audit.md"
BR = "story-7-1-input-signatures"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo] + list(args), text=True)


def short(repo, ref):
    return git(repo, "rev-parse", "--short", ref).strip()


REPOS = (CT, CF, BC, RT, ND)
BASE = {r: short(r, "main") for r in REPOS}
HEAD = {r: short(r, BR) for r in REPOS}
NAME = {CT: "moonblokz-chain-types", CF: "moonblokz-configuration", BC: "moonblokz-blockchain",
        RT: "moonblokz-node-runtime", ND: "moonblokz-node-rp2040"}
SHORTN = {CT: "chain-types", CF: "configuration", BC: "blockchain", RT: "node-runtime", ND: "node-rp2040"}
PR = {CT: "#13", CF: "#12", BC: "#46", RT: "#2", ND: "#3"}
# The story's baselines (story file, "Baselines"): main has not moved since.
assert BASE == {CT: "5a7d4d7", CF: "e723f76", BC: "53f25ec", RT: "01a1e0b", ND: "7fd1c1b"}, BASE
# The final, post-review heads (code review 2026-11-26: blockchain 81dec70 + e484f75, chain-types d72c2fa).
assert HEAD == {CT: "d72c2fa", CF: "84df572", BC: "37b56e4", RT: "4809f82", ND: "d48bc3e"}, HEAD
for r in REPOS:
    assert short(r, "origin/main") == BASE[r], r


def show(repo, ref, path):
    try:
        return subprocess.check_output(["git", "-C", repo, "show", "%s:%s" % (ref, path)], text=True,
                                       stderr=subprocess.DEVNULL).split("\n")
    except subprocess.CalledProcessError:
        return []


# --------------------------------------------------------------------------- shared helpers (verbatim from story-12-1-review.gen.py)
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


def py_doc_lines(lines):
    """1-based line numbers of the module's and every function's docstring."""
    tree = ast.parse("\n".join(lines))
    out = set()
    for node in [tree] + [n for n in ast.walk(tree) if isinstance(n, (ast.FunctionDef, ast.ClassDef))]:
        body = node.body
        if body and isinstance(body[0], ast.Expr) and isinstance(getattr(body[0], "value", None), ast.Constant) \
                and isinstance(body[0].value.value, str):
            out.update(range(body[0].lineno, body[0].end_lineno + 1))
    return out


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


def all_rs(repo, ref):
    try:
        return [p for p in git(repo, "ls-tree", "-r", "--name-only", ref, "src").split() if p.endswith(".rs")]
    except subprocess.CalledProcessError:
        return []


def count_tests(repo, ref):
    return sum(len(tests_of(show(repo, ref, p))) for p in all_rs(repo, ref))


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


def py_units(lines):
    out = {}
    for i, l in enumerate(lines):
        m = re.match(r"def (\w+)\(", l)
        if not m:
            continue
        e = i + 1
        while e < len(lines) and (lines[e] == "" or lines[e].startswith((" ", "\t"))):
            e += 1
        j = e - 1
        while lines[j] == "":
            j -= 1
        out[m.group(1)] = (i, lines[i:j + 1])
    return out


def block_unit(lines, pattern):
    """The item whose declaration line contains `pattern`, with its doc-comments, to its closing brace."""
    i = next(k for k, l in enumerate(lines) if pattern in l)
    ind = re.match(r"\s*", lines[i]).group(0)
    s = i
    while s > 0 and lines[s - 1].strip().startswith(("///", "#[", "//")):
        s -= 1
    e = i
    while lines[e] != ind + "}":
        e += 1
    return s, lines[s:e + 1]


def range_unit(lines, start_pat, end_pat, back=True):
    """Lines from the one containing `start_pat` (with its doc-comments) to the one containing `end_pat`."""
    i = next(k for k, l in enumerate(lines) if start_pat in l)
    s = i
    while back and s > 0 and lines[s - 1].strip().startswith(("///", "#[", "//")):
        s -= 1
    e = next(k for k in range(i, len(lines)) if end_pat in lines[k])
    return s, lines[s:e + 1]


def tip_for(text):
    for sub, tip in TIPS:
        if sub in text:
            return tip
    return None


CTX = 4


def render_seq(seq, collapse=False):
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
        if t.strip().startswith(("///", "//!")):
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


def card(kind, title, tags, what, why, notes, code, cap, scrutiny=""):
    tg = "".join('<span class="tag %s"%s>%s</span>' % (c, (' data-tip="%s"' % attr(t)) if t else "", esc(x)) for c, x, t in tags)
    nt = ("<ul class=\"notes\">%s</ul>" % "".join("<li>%s</li>" % n for n in notes)) if notes else ""
    return ('<article class="card"><header><p class="kicker">%s</p><h4><code>%s</code></h4><div class="tags">%s</div></header>'
            '<div class="expl"><p><span class="lab">What</span>%s</p><p><span class="lab">Why / where it runs</span>%s</p>%s%s</div>'
            '<div class="codewrap"><div class="cap">%s</div><div class="code">%s</div></div></article>'
            % (kind, esc(title), tg, what, why, nt, scrutiny, cap, code))


def scrut(level, glyph, head, body):
    return '<div class="scrutiny %s"><span class="glyph">%s</span><div><b>%s</b> %s</div></div>' % (level, glyph, head, body)


def hunk_card(repo, path, kind, title, tags, what, why, pred, notes=()):
    d = git(repo, "diff", "-U3", "%s..%s" % (BASE[repo], HEAD[repo]), "--", path)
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
            parts.append(render_seq(cur))
            cur = []
        else:
            cur.append((k, t))
    a, dl = counts([x for x in seq if x[0] != "gap"])
    code = '<div class="cl el">&#x22EF;</div>'.join(p for p in parts if p)
    return card("%s &#xB7; +%d &#x2212;%d" % (kind, a, dl), title, tags, what, why, list(notes), code,
                "%s:%d &#xB7; git diff -U3 hunks, %s &#x2192; %s" % (path, start, BASE[repo], HEAD[repo]))


def fp_cell(x, y, better, unit, est):
    d = y - x
    cls = "flat" if d == 0 else ("better" if (d < 0) == (better == "lower") else "worse")
    ch = ("+" if d > 0 else "&#x2212;") + nb(abs(d)) + ("&#xA0;" + unit if unit else "") if d else "0"
    return ('<td class="num gl%s">%s</td><td class="num">%s</td><td class="num %s">%s</td>'
            % (" est" if est else "", nb(x), nb(y), cls, ch))


def budget():
    """The skill's awk split of the added source lines (Rust); Python: docstrings = doc, '#' = comment."""
    b = dict(tot=0, code=0, doc=0, tests=0, misc=0)
    for repo in REPOS:
        for _, _, path in SRC[repo]:
            py = path.endswith(".py")
            docl = py_doc_lines(show(repo, HEAD[repo], path)) if py else set()
            intest = path.endswith("tests.rs") or "/tests/" in path
            n = 0
            for l in git(repo, "diff", "%s..%s" % (BASE[repo], HEAD[repo]), "--", path).split("\n"):
                if l.startswith(("diff --git", "index ", "--- ", "+++ ", "new file", "deleted file")):
                    continue
                if not py and "mod tests" in l:
                    intest = True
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
                if intest:
                    b["tests"] += 1
                elif py:
                    if n in docl:
                        b["doc"] += 1
                    elif body == "" or body.startswith("#"):
                        b["misc"] += 1
                    else:
                        b["code"] += 1
                elif body.startswith(("///", "//!")):
                    b["doc"] += 1
                elif body.startswith("//") or body == "" or body.startswith("#["):
                    b["misc"] += 1
                else:
                    b["code"] += 1
                n += 1
    return b


# =========================================================================== 7.1 page
_C = _consts(WS + "/story-6-17-review.gen.py", ("CSS", "SCRIPTS", "EXTRA_CSS"))
_C12 = _consts(WS + "/story-6-12-review.gen.py", ("MY_CSS",))
JS = "<script>" + _C["SCRIPTS"].split("</script>\n<script>", 1)[1]   # no mermaid on this page
MY_CSS = _C12["MY_CSS"] + """
table.fp{max-width:none}
table.fp th.grp{text-align:center;border-left:1px solid var(--border)}
table.fp td.gl{border-left:1px solid var(--border)}
td.worse{color:var(--warn);font-weight:600}td.better{color:var(--ok);font-weight:600}
table.fp tr.sub td:first-child{padding-left:22px;color:var(--muted)}
.bs{display:flex;min-width:900px;border:1px solid var(--border);border-radius:6px;overflow:hidden;font-size:.7rem}
.bs i{display:block;font-style:normal;padding:6px 6px;border-right:1px solid var(--border);cursor:help;overflow:hidden;
  white-space:nowrap;background:var(--surface);min-width:66px}
.bs i:last-child{border-right:0}
.bs i b{display:block;font-family:var(--mono);font-size:.72rem}
.bs i small{display:block;color:var(--muted);font-family:var(--mono);font-size:.66rem}
.bs .hd{background:var(--accent-soft)}.bs .bl{background:var(--surface2)}.bs .ot{background:var(--add-bg)}
.bs .sg{background:repeating-linear-gradient(45deg,var(--del-bg) 0 5px,var(--surface) 5px 10px)}
.strip-legend i.hd{background:var(--accent-soft)}.strip-legend i.bl{background:var(--surface2)}
.strip-legend i.ot{background:var(--add-bg)}.strip-legend i.sg{background:repeating-linear-gradient(45deg,var(--del-bg) 0 3px,var(--surface) 3px 6px)}
.strip-legend i.hd,.strip-legend i.bl,.strip-legend i.ot,.strip-legend i.sg,.strip-legend i.ut{border:1px solid var(--border)}
.strip-legend i.ut{background:var(--surface)}
.bit{display:inline-block;min-width:22px;text-align:center;font-family:var(--mono);font-weight:700;border-radius:3px;
  border:1px solid var(--border);padding:0 4px;margin-right:3px}
.bit.on{background:var(--add-bg);border-color:var(--ok);color:var(--ok)}
.bit.off{background:var(--surface);color:var(--faint)}
.bit.chg{box-shadow:0 0 0 2px var(--accent)}
.bit.amt{font-weight:400;color:var(--ink)}
table.stp{min-width:980px}
table.stp td{vertical-align:top}
table.stp td.k{font-family:var(--mono);font-size:.74rem;color:var(--muted);white-space:nowrap}
table.stp td.o.ok{color:var(--ok);font-weight:600}table.stp td.o.no{color:var(--risk);font-weight:600}
table.stp td.o.na{color:var(--muted)}
table.stp tr.fail td{background:var(--del-bg)}
table.stp tr.undo td{background:var(--accent-soft)}
table.stp td.bits{white-space:nowrap}
table.stp td small{display:block;color:var(--muted);font-size:.72rem}
.sites{display:grid;grid-template-columns:repeat(5,minmax(160px,1fr));gap:8px;min-width:880px}
.site{border:1px solid var(--border);border-radius:5px;padding:8px 10px;background:var(--surface);font-size:.78rem;line-height:1.4;cursor:help}
.site b{display:block;font-size:.84rem}
.site small{display:block;color:var(--muted);margin-top:3px}
.site.y{border-color:var(--accent);background:var(--accent-soft)}
.site.n{border-style:dashed;background:var(--surface2)}
.site .v{display:inline-block;margin-top:5px;font-family:var(--mono);font-size:.72rem;font-weight:700}
.site.y .v{color:var(--accent)}.site.n .v{color:var(--muted)}
table.tob{min-width:1000px;width:100%;table-layout:fixed}
table.tob th:nth-child(1){width:12%}table.tob th:nth-child(2){width:9%}table.tob th:nth-child(3){width:8%}
table.tob th:nth-child(4){width:10%}table.tob th:nth-child(5){width:11%}table.tob th:nth-child(6){width:13%}
table.tob th:nth-child(7){width:11%}table.tob th:nth-child(8){width:26%}
table.tob td,table.tob th{overflow-wrap:anywhere}
table.tob td{vertical-align:top}
table.tob td.res{font-family:var(--mono);font-weight:700}
table.tob td.res.u{color:var(--warn)}table.tob td.res.z{color:var(--ok)}table.tob td.res.e{color:var(--risk)}
table.tob tr.hole td.was{color:var(--risk);font-weight:600}
table.tob td small{display:block;color:var(--muted);font-size:.72rem}
table.lay td.num,table.lay th.num{min-width:70px}
table.lay tr.tot td{font-weight:700;border-top:2px solid var(--border)}
table.lay td.chg{color:var(--ok);font-weight:600}
ol.ord{font-size:.84rem;max-width:100ch;padding-left:22px}
ol.ord li{margin:3px 0}
ol.ord li.new{background:var(--accent-soft);border-left:3px solid var(--accent);padding:2px 8px;margin-left:-11px}
.nores{border:1px dashed var(--border);border-radius:6px;padding:12px 14px;background:var(--surface2);font-size:.86rem;max-width:100ch}
.layout>*{min-width:0}
.ndh{font-size:.95rem;margin:16px 0 6px}
.unds{display:grid;grid-template-columns:repeat(auto-fill,minmax(440px,1fr));gap:10px}
.und{border:1px solid var(--border);border-left:3px solid var(--risk);border-radius:5px;background:var(--surface);padding:9px 12px}
.und h4{margin:0 0 6px;font-size:.86rem;line-height:1.35}
.und h4 .vp{margin-right:6px;vertical-align:1px}
.und dl{display:grid;grid-template-columns:118px minmax(0,1fr);gap:3px 10px;margin:0;font-size:.78rem;line-height:1.4}
.und dt{color:var(--muted);font-size:.68rem;text-transform:uppercase;letter-spacing:.06em;padding-top:2px}
.und dd{margin:0;overflow-wrap:break-word}
table.ndt{width:100%;font-size:.8rem}
table.ndt td{vertical-align:top}
.nm{display:inline-block;font-family:var(--mono);font-size:.6rem;font-weight:700;border-radius:3px;padding:0 4px;margin-right:5px;border:1px solid;vertical-align:1px}
.nm.n{color:var(--accent);border-color:var(--accent);background:var(--accent-soft)}
.nm.c{color:var(--warn);border-color:var(--warn)}
.nm.u{color:var(--faint);border-color:var(--border)}
@media (max-width:760px){.unds{grid-template-columns:1fr}.und dl{grid-template-columns:1fr}}
.vp{display:inline-block;font-family:var(--mono);font-size:.68rem;font-weight:700;border-radius:999px;padding:1px 8px;border:1px solid;white-space:nowrap}
.vp.as{color:var(--ok);border-color:var(--ok);background:var(--add-bg)}
.vp.int{color:var(--accent);border-color:var(--accent);background:var(--accent-soft)}
.vp.dev{color:var(--risk);border-color:var(--risk);background:var(--del-bg)}
.vp.def{color:var(--warn);border-color:var(--warn);background:var(--surface)}
.vp.add{color:var(--ink);border-color:var(--muted);background:var(--surface2)}
.alg{display:grid;grid-template-columns:minmax(0,3fr) minmax(0,2fr);gap:10px 14px;margin-top:16px;padding-top:12px;border-top:1px solid var(--border);align-items:start}
.alg h4{grid-column:1/-1;margin:0;font-size:.92rem}
.alg h4 a{font-weight:400;font-size:.76rem;margin-left:6px}
.alg ol{margin:0;padding-left:22px;font-size:.82rem;line-height:1.45}
.alg ol li{margin:3px 0}
.alg ol ol{margin-top:2px;list-style:lower-alpha}
.alg .fn{font-family:var(--mono);font-size:.7rem;color:var(--muted)}
.alg .bd{display:block;font-size:.76rem;color:var(--muted);margin-top:6px;border-top:1px dashed var(--border);padding-top:5px}
.spec{border:1px solid var(--border);border-radius:5px;background:var(--surface2);padding:8px 10px;font-size:.78rem;line-height:1.42}
.spec .sh{font-size:.66rem;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);font-weight:600;display:block;margin-bottom:4px}
.spec ul{margin:0;padding-left:16px}.spec li{margin:3px 0}
.mk{display:inline-block;font-family:var(--mono);font-size:.64rem;font-weight:700;border-radius:3px;padding:0 5px;margin-right:4px;border:1px solid}
.mk.m{color:var(--ok);border-color:var(--ok)}.mk.d{color:var(--risk);border-color:var(--risk)}.mk.e{color:var(--muted);border-color:var(--border)}
@media (max-width:900px){.alg{grid-template-columns:1fr}}
.ag{display:flex;flex-direction:column;gap:10px}
.lane{display:grid;grid-template-columns:132px minmax(0,1fr);gap:10px;border:1px solid var(--border);border-radius:6px;
  padding:10px;background:var(--surface)}
.lh{font-size:.78rem;line-height:1.35;border-right:1px solid var(--border);padding-right:8px}
.lh b{display:block;font-size:.84rem}
.lh small{display:block;color:var(--muted);margin-top:2px;overflow-wrap:anywhere}
.lh small code{font-size:.64rem}
.lh .cr{margin-top:6px}
.cr{display:inline-block;font-family:var(--mono);font-size:.62rem;letter-spacing:.04em;padding:0 5px;border-radius:3px;
  border:1px solid var(--border);color:var(--muted);background:var(--surface2);margin:1px 2px 0 0}
.flow{display:flex;align-items:stretch;gap:0;min-width:0}
.ar{flex:0 0 18px;display:flex;align-items:center;justify-content:center;color:var(--muted);font-size:15px}
.ar::before{content:"\\2192"}
.stk{flex:1 1 0;min-width:0;display:flex;flex-direction:column;gap:5px}
.nd{flex:1 1 0;min-width:0;border:1px solid var(--border);border-radius:5px;padding:5px 7px;font-size:.72rem;line-height:1.32;
  background:var(--surface2);color:var(--muted);cursor:help;overflow-wrap:break-word}
.stk .nd{flex:1 1 auto}
.nd b{display:block;color:var(--ink);font-size:.76rem}
.nd code{font-size:.66rem}
.nd .st{display:block;font-family:var(--mono);font-size:.62rem;color:var(--faint);margin-top:2px}
.nd .cond{display:block;font-family:var(--mono);font-size:.62rem;text-transform:uppercase;letter-spacing:.05em;color:var(--muted)}
.nd.new{background:var(--accent-soft);border:1.5px solid var(--accent);color:var(--ink)}
.nd.new .st{color:var(--accent)}
.nd.ok{background:var(--add-bg);border-color:var(--ok);color:var(--ink)}
.nd.ev{background:var(--del-bg);border-color:var(--risk);color:var(--ink)}
.nd.loc{background:var(--surface);border:1px dashed var(--warn);color:var(--ink)}
.nd .sub{display:block;margin-top:4px;padding:3px 5px;border-radius:3px;border:1px dashed var(--accent);background:var(--surface)}
.strip-legend i.g-new{background:var(--accent-soft);border:1.5px solid var(--accent)}
.strip-legend i.g-old{background:var(--surface2);border:1px solid var(--border)}
.strip-legend i.g-ok{background:var(--add-bg);border:1px solid var(--ok)}
.strip-legend i.g-ev{background:var(--del-bg);border:1px solid var(--risk)}
.strip-legend i.g-loc{background:var(--surface);border:1px dashed var(--warn)}
@media (max-width:760px){
  .lane{grid-template-columns:1fr}
  .lh{border-right:0;border-bottom:1px solid var(--border);padding:0 0 6px}
  .flow{flex-direction:column}
  .ar{flex:0 0 16px}
  .ar::before{content:"\\2193"}
}
.kbl{columns:2;column-gap:28px;max-width:100ch;font-size:.86rem;padding-left:18px}
.kbl li{margin-bottom:5px;break-inside:avoid}
@media (max-width:900px){.kbl{columns:1}}
"""
CSS = _C["CSS"].replace("</style>", _C["EXTRA_CSS"] + MY_CSS + "</style>")


# --------------------------------------------------------------------------- the diff
NS = {r: numstat(r, BASE[r], HEAD[r]) for r in REPOS}
is_src = lambda p: p.endswith((".rs", ".py"))
SRC = {r: [(a, d, p) for a, d, p in NS[r] if is_src(p)] for r in REPOS}
OTHER = {r: [(a, d, p) for a, d, p in NS[r] if not is_src(p)] for r in REPOS}
assert not any(OTHER[r] for r in REPOS), OTHER          # no manifest touched
ADD = sum(a for r in REPOS for a, _, _ in SRC[r])
DEL = sum(d for r in REPOS for _, d, _ in SRC[r])
NFILES = sum(len(SRC[r]) for r in REPOS)
B = budget()
assert B["tot"] == ADD, (B, ADD)

COMMITS = []
for repo in REPOS:
    COMMITS += [(SHORTN[repo], c.split(" ", 1)) for c in
                git(repo, "log", "--reverse", "--format=%h %s", "%s..%s" % (BASE[repo], HEAD[repo])).strip().split("\n")]
# The Story 7.1 commits on KB PR #94 (epic-7-reconciliation): ratification, built figures, the review's budget tables and
# DEC-330 / I-30 status, and two stale operating-model cells from 6.13 fixed in the same pass.
KB_STORY = ("87114e2", "d81a4e8", "b404531", "97b6934", "b25097e", "36097f7", "d939fca")
KB_COMMITS = [("info #94", c.split(" ", 1)) for c in
              git(KB, "log", "--reverse", "--format=%h %s", "%s^..%s" % (KB_STORY[0], KB_STORY[-1])).strip().split("\n")]
assert [h for _, (h, _) in KB_COMMITS] == list(KB_STORY), KB_COMMITS
NS_KB = numstat(KB, KB_STORY[0] + "^", KB_STORY[-1])

TC = {r: (count_tests(r, BASE[r]), count_tests(r, HEAD[r])) for r in (CT, CF, BC, RT)}
assert TC[CT][1] - TC[CT][0] == 4, TC[CT]
assert TC[BC] == (580, 596), TC[BC]
assert TC[CF][1] == TC[CF][0] and TC[RT][1] == TC[RT][0], (TC[CF], TC[RT])

UNSAFE = [(repo, p, l) for repo in REPOS for _, _, p in SRC[repo]
          for l in git(repo, "diff", "%s..%s" % (BASE[repo], HEAD[repo]), "--", p).split("\n")
          if l.startswith("+") and not l.startswith("+++") and re.search(r"\bunsafe\b", l)]
# Two `+` lines name `unsafe`: the existing in-place init's block in blocks.rs, re-wrapped for the generic cast (its `-` twin
# below), and a review test's `slot.assume_init()` after `Blockchain::init`, the tests' usual in-place construction.
assert UNSAFE == [(BC, "src/api/tests/utxo.rs", "+    let mut bc = unsafe { slot.assume_init() };"),
                  (BC, "src/blocks.rs", "+        let blocks_ptr = unsafe { &raw mut (*slot.as_mut_ptr()).blocks }")], UNSAFE
assert "-        let blocks_ptr = unsafe { &raw mut (*slot.as_mut_ptr()).blocks }.cast::<BlockEntry>();" in git(BC, "diff", "%s..%s" % (BASE[BC], HEAD[BC]), "--", "src/blocks.rs")

# --------------------------------------------------------------------------- tooltips
TIPS = [
    # chain-types
    ("pub fn input_signing_preimage<'b>(&self, buf: &'b mut [u8]) -> Option<&'b [u8]> {",
     "New public API (DEC-331): writes the DEC-196 input preimage into the caller's buffer and returns it. None for a transaction that is not complex, inputs that do not frame, or a short buffer."),
    ("if self.tx_type() != TX_TYPE_COMPLEX {", "Only a complex transaction (type 3) has input signatures."),
    ("let out = buf.get_mut(..self.data.len())?;", "A buffer shorter than the transaction is refused (None), never a panic; MAX_TRANSACTION_SIZE always suffices."),
    ("out.copy_from_slice(self.data);", "The whole transaction: type, vote, counts, every input, every output. Nothing is prepended: domain separation is by message form (type byte 3; DEC-248, DEC-272)."),
    ("let mut offset = TX_HEADER_SIZE + 2;", "The first input starts after type (1) + vote (4) + the two counts (2): offset 7."),
    ("for _ in 0..out[TX_HEADER_SIZE] {", "out[5] is input_count."),
    ("let (size, signature) = input_layout(out, offset)?;", "The one layout function, shared with set_input_signature: signer and verifier cannot drift."),
    ("out.get_mut(signature)?.fill(0);", "Every input's signature field zeroed; nothing else. Each input therefore signs all inputs, all outputs and the vote."),
    ("fn input_layout(tx: &[u8], offset: usize) -> Option<(usize, core::ops::Range<usize>)> {",
     "Private: the size and signature range of the input at offset."),
    ("INPUT_TYPE_UTXO => (UTXO_INPUT_SIZE, 1 + UTXO_INPUT_SIGNATURE_OFFSET),", "UTXO input: 15 + S bytes, signature at +15 (type 1, block_sequence 4, output_index 2, amount 8)."),
    ("INPUT_TYPE_BALANCE => (BALANCE_INPUT_SIZE, 1 + BALANCE_INPUT_SIGNATURE_OFFSET),", "Balance input: 25 + S bytes, signature at +25 (type 1, anchor 4, initializer 4, amount 8, comment 8)."),
    ("_ => return None,", "An unknown input type does not frame."),
    ("if offset + size > tx.len() {", "An input running past the bytes does not frame: None."),
    ("Some((size, start..start + SIGNATURE_SIZE))", "The input's size (to step to the next) and its signature field."),
    ("pub fn set_input_signature(", "New public builder API: put a signature into input `index` after the transaction is complete (DEC-196, DEC-331)."),
    ("if index >= self.data[TX_HEADER_SIZE] {", "The input count, read at TX_HEADER_SIZE as the preimage reads it (review patch): a missing input is an error."),
    ("tx[range].copy_from_slice(signature);", "Only the signature field changes, so the preimage (with every signature zeroed) stays the same for every input."),
    ("/// Zero-copy view of a UTXO input body (`14 + SIGNATURE_SIZE` bytes, excluding the", "The Schnorr-only '78 bytes' restated as a formula and per scheme (AC1)."),
    ("/// Zero-copy view of a balance input body (`24 + SIGNATURE_SIZE` bytes, excluding", "The Schnorr-only '88 bytes' restated as a formula and per scheme (AC1)."),
    ("/// Zero-copy view of a UTXO output body (`PUBLIC_KEY_SIZE + 8` bytes, excluding the", "The Schnorr-only '40 bytes' restated as a formula and per scheme (AC1)."),
    # blockchain step.rs
    ("if !self.signatures_accepted(idx)", "Bit 6 (DEC-334): a block whose signatures this node accepted skips the verification only; resolution, the bit, the amount and the spend still run."),
    ("&& !self.verify_balance_input(tx, bi.signature(), binit)", "Balance input: against the initializer's key, after the balance check and before the debit. Only reached for a seeded initializer: an unseeded one in an incomplete pass is trusted."),
    ("return Err(invalid(ValidationReason::InputSignatureInvalid));", "Exact evidence: FR5 inside the FR3 pass, deletion with descendants in Ready, refused at a switch replay. Nothing of this input was applied; earlier inputs are inverted by the caller."),
    ("let resolved = self", "Resolve only: causality, the distance bound, the ancestor walk, the bit, one read, the amount. Nothing is spent yet."),
    ("if let Some((ref_idx, address)) = resolved {", "None is a trusted below-anchor input (DEC-129, DEC-333): no address exists, so its signature is trusted with its existence and amount, and there is no bit to clear."),
    ("&& !self.verify_input_signature(tx, ui.signature(), &address)", "UTXO input: against the referenced output's address, the raw public key (DEC-253)."),
    (".set_utxo_available(ref_idx, ui.output_index() as usize, false);", "The spend, only after the verification (DEC-332): a failed verification leaves the bit set."),
    ("self.resolve_and_spend_utxo(", "Before: resolve and spend in one call, and the returned address was discarded: no input signature was checked at all (I-21)."),
    ("fn verify_balance_input(", "New: the balance input's key, then the shared verifier."),
    ("let key = if initializer == 0 {", "Node #0's key is the trust anchor (node_zero_public_key), as in verify_tx_signature."),
    ("None => return false,", "A node with no registered key fails."),
    ("#[inline(never)]", "Its own frame (DEC-136): the block- or transaction-sized buffer lives only here, a sibling of the caller's other read frames, never nested in them."),
    ("pub(crate) fn verify_input_signature(", "The per-transaction seam: Story 7.3's intake calls it with a resolved key, Story 7.4 composes a per-entry skip on top of the bit-6 skip."),
    ("let mut buf = [0u8; MAX_TRANSACTION_SIZE];", "The preimage buffer, MAX_TRANSACTION_SIZE (1 892 / 1 908 / 1 860 B on the 2016 tier); rebuilt for each input, never live across a read."),
    ("let Some(preimage) = tx.input_signing_preimage(&mut buf) else {", "The chain-types definition (DEC-331): the same bytes the signer signed."),
    ("verify_signature_bytes(&self.crypto, preimage, signature, key)", "Bad key or signature bytes fail closed."),
    ("crate::approval::test_seams::count(", "cfg(test) only: every input verification is counted (DEC-334), so the bit-6 test can assert zero."),
    ("pub(crate) fn resolve_utxo(", "Renamed from resolve_and_spend_utxo; now &self and spends nothing, so Story 7.3's intake can resolve without spending."),
    (") -> Result<Option<(u32, [u8; PUBLIC_KEY_SIZE])>, UtxoSpendError> {", "Returns the referenced block's slot with the address, so the caller clears the bit there after verifying."),
    ("Ok(Some((ref_idx, address)))", "Resolved: the slot and the key, by value. No bit cleared."),
    ("self.blocks.set_utxo_available(ref_idx, bit, false);", "The spend leaves the resolver: the caller does it after the verification."),
    ("let drop = fact::credit_drop::<_, MAX_BLOCKS, MAX_NODES, AVAILABLE_UTXO_BYTES>(", "Mechanical: the BlockTable's new parameter in the turbofish."),
    # mod.rs
    ("InputSignatureInvalid,", "New evidence reason: a complex-transaction input signature does not verify against its own key."),
    ("pub(crate) const UTXO_BITFIELD_WIDTH: u16 = {", "An associated const of the generic impl: AVAILABLE_UTXO_BYTES * 8 computed as a value, which needs no generic_const_exprs."),
    ("assert!(AVAILABLE_UTXO_BYTES >= 1);", "Compile-time: a build holds at least one byte (8 outputs)."),
    ("assert!(AVAILABLE_UTXO_BYTES * 8 <= u16::MAX as usize);", "Compile-time: the bit count fits the u16 the chain's max_block_utxo_output is declared in."),
    ("const UTXO_BITFIELD_WIDTH: u16 = (AVAILABLE_UTXO_BYTES * 8) as u16;", "The module constant over the fixed 32-byte field goes."),
    ("const AVAILABLE_UTXO_BYTES: usize,", "Was MAX_BLOCK_UTXO_OUTPUT, an output count read nowhere; now the bitfield in bytes, in the same position (DEC-318)."),
    ("blocks: BlockTable<MAX_BLOCKS, AVAILABLE_UTXO_BYTES>,", "The table is sized by the generic: 600 x 52 B at 4 B."),
    # staged_validation
    ("ComplexWithoutOutput,", "New crate-private Tier-1 failure; the caller sees RejectReason::InvalidEvidence."),
    ("pub(crate) fn complex_has_output(cx: &ComplexTransactionView) -> bool {", "The DEC-308 predicate, pub(crate) for Story 7.3's FR14 intake."),
    ("cx.output_count() != 0", "Exact once the output count is coherent with the bytes, which Tier 1's output pass has checked above."),
    ("if !complex_has_output(cx) {", "After AmountOverflow (an overflowing transaction still reports the overflow); before the zero-input exemption, so the empty carry-forward is refused too."),
    # window.rs / available_utxo.rs
    ("pub(super) fn tail_obligation(&self, dropped: u32) -> Result<TailObligation, TailUnreadable> {",
     "DEC-330: the one tail-drop classification for the Ready extension, the FR3 pass and FR12 eligibility."),
    ("let obligation = classify_tail_drop(&self.blocks, &self.node_info, dropped)?;", "The unchanged RAM decision first: chain-config, seed source, any set bit."),
    ("if obligation != TailObligation::Utxo {", "No set bit, or another obligation: decided from RAM, no read."),
    (".custodian_fee();", "The custodian fee (ID 23, code-baked default 1) from the held configuration. Binding it to the carrying head's pre-state is Story 7.2 (DEC-305)."),
    (".ok_or(TailUnreadable)?", "No configuration held, or a block that does not parse: the node's own failure, never 'no obligation'."),
    ("if self.dropping_block_carries_output_above(dropped, fee)? {", "A set bit: one read of the dropping block decides."),
    ("fn dropping_block_carries_output_above(", "New read site: one read of the dropping block into its own 2 KB buffer, in its own frame."),
    ("Err(StorageError::IntegrityFailure) => return Err(TailUnreadable),", "Matched apart from BackendIo (DEC-320 at a new read site), though both are the same local failure until Epic 9 releases the slot."),
    ("Err(_) => return Err(TailUnreadable),", "Any other storage error: local."),
    ("let n = match self.blocks.get(idx).map(|entry| entry.len() as usize) {", "The stored length trims the zero-padded read-back; an unknown length parses the whole buffer."),
    ("|bit| self.blocks.utxo_available(idx, bit) == Some(true),", "Only still-unspent outputs count."),
    ("if (0..Self::UTXO_BITFIELD_WIDTH as usize)", "Review patch: the undo's bit check reads the associated const instead of computing the width inline."),
    ("/// This is the RAM **pre-filter** only. Since DEC-330 a set bit owes a", "Review patch: the doc no longer claims a set bit needs no read; every caller uses tail_obligation."),
    ("pub(crate) fn carries_output_above(", "DEC-330's predicate over the block bytes and the bitfield."),
    (".flat_map(|cx| cx.outputs())", "Every complex transaction's outputs in order; the UTXO ones are enumerated as one stream, the bitfield's indexing (ADR-016)."),
    (") -> Option<bool> {", "Review patch: None when the block's transactions do not parse. A block with a set bit always holds them, so that is storage and RAM disagreeing: the caller's local failure, never 'no obligation'."),
    ("view.transactions()?", "No transaction list: None (was: false, i.e. 'no obligation')."),
    (".ok_or(TailUnreadable)", "Review patch: an unknown answer (unparseable transactions) is TailUnreadable, the node's own failure."),
    (".any(|(i, utxo)| available(i) && utxo.amount() > fee)", "Strictly above the fee: an output at most the fee is discarded at the drop (DEC-196(d)), so it owes nothing."),
    # callers
    ("match self.tail_obligation(*dropped) {", "The FR3 pass: the shared classification, at the pre-state. An Err, now also a failed read, ends the pass as MissingBlock: local."),
    ("let Ok(obligation) = self.tail_obligation(dropped) else {", "The Ready head extension: a failed classification or read is Extension::Local, never evidence."),
    ("match self.tail_obligation(dropped) {", "FR12 support eligibility (DEC-240): an unreadable tail answers 'does not preserve'."),
    # blocks.rs
    ("pub(crate) struct BlockEntry<const AVAILABLE_UTXO_BYTES: usize> {", "The entry is generic over the bitfield bytes: 48 + B, 52 B at B = 4 (80 B at the former fixed 32)."),
    ("pub(crate) const AVAILABLE_UTXO_BYTES: usize = 32;", "The fixed 32-byte module constant goes (DEC-318)."),
    ("pub(crate) struct BlockTable<const MAX_BLOCKS: usize, const AVAILABLE_UTXO_BYTES: usize> {", "600 x 52 B = 31 200 B (was 600 x 80 = 48 000 B)."),
    ("blocks: [BlockEntry<AVAILABLE_UTXO_BYTES>; MAX_BLOCKS],", "The array the bitfield bytes now size."),
    (".cast::<BlockEntry<AVAILABLE_UTXO_BYTES>>();", "The in-place init writes the generic entry (Miri's init_ tests cover it)."),
    # chain_config / genesis
    (".map_or(Self::UTXO_BITFIELD_WIDTH, |config| {", "With no configuration held, the build's capacity is the cap: 32 outputs at 4 B."),
    ("utxo_unspent_bits: Self::UTXO_BITFIELD_WIDTH,", "The capacity stated to the configuration module: 32 at 4 B. A chain declaring more than 32 UTXO outputs per block is refused at acceptance."),
    # fact.rs (representative)
    ("pub(super) fn credit_drop<", "Representative of the mechanical threading: every free function and struct holding a &BlockTable gains the B parameter."),
    ("blocks: &'a BlockTable<MAX_BLOCKS, B>,", "The table type now names its bitfield bytes."),
    # configuration
    ("spec_of(parameter::MAX_BLOCK_UTXO_OUTPUT, 2, false, 32),", "ID 4 default 255 -> 32: what a 4-byte build holds, so every chain that omits ID 4 (every test and hardware genesis) is accepted by it."),
    ("utxo_unspent_bits: 32,", "The reference build limits follow the 32-output default."),
    # node
    ("const AVAILABLE_UTXO_BYTES: usize = 4;", "Bytes now: 4 B = 32 outputs per block. Was MAX_BLOCK_UTXO_OUTPUT = 256, an output count read nowhere."),
    ("AVAILABLE_UTXO_BYTES,", "The byte count in the former MAX_BLOCK_UTXO_OUTPUT position."),
    ("    4,", "AVAILABLE_UTXO_BYTES in the probe, in step with the node (else footprint.py reports an implausible pool overhead)."),
]

# --------------------------------------------------------------------------- tags
ADD_T = ("add", "added", None)
MOD_T = ("mod", "modified", None)
MOV_T = ("mod", "renamed", None)
T_PRE = ("fr", "one input preimage", "DEC-331 (D2): the DEC-196 preimage defined once in chain-types for signers and the verifier.")
T_SIG = ("fr", "input signatures", "DEC-196, I-21: every complex-transaction input verified against its own key in the shared per-block step.")
T_ORD = ("fr", "resolve, verify, then spend", "DEC-332 (D3): the bit is cleared only after the verification; the verifier in its own frame.")
T_SKIP = ("fr", "accepted-signature skip", "DEC-334 (D5): bit 6 skips the verification only.")
T_BELOW = ("fr", "trusted below-anchor input", "DEC-333 (D4): no address below the anchor; its signature is trusted like its amount.")
T_OUT = ("fr", "an output is required", "DEC-308 (I-55): a complex transaction with no output is invalid at Tier 1.")
T_TAIL = ("fr", "tail obligation reads the block", "DEC-330 (D1 (b)): FR51 owes a carry-forward only when an unspent output exceeds the custodian fee.")
T_BYTES = ("fr", "bitfield in bytes", "DEC-318: the available-UTXO bitfield sized by a const generic in bytes, 4 B in production.")
T_MECH = ("mod", "mechanical", "The generic's rename and the new BlockTable parameter threaded through; no logic change.")
E = ""

UNITS = [
    # (repo, path, unit, tags, what, why, notes, scrutiny, collapse, mode)
    (CT, "src/transaction.rs", "input_signing_preimage", [ADD_T, T_PRE],
     "Copies the transaction into the caller&#x2019;s buffer and zeroes every input&#x2019;s signature field; returns the preimage.",
     "Every signer (wallets, tests, Story 10.5) and the verifier (<code>verify_input_signature</code>) take the input preimage here. Figure 2 shows its bytes.",
     ["Mirrors <code>BlockView::signing_preimage</code> (DEC-272): one definition. A zero-input transaction&#x2019;s preimage is its bytes."], E, False, "add"),
    (CT, "src/transaction.rs", "input_layout", [ADD_T, T_PRE],
     "The size and the signature range of one input, from its type byte; <code>None</code> for an unknown type or an input that runs past the bytes.",
     "Shared by the view&#x2019;s preimage and the builder&#x2019;s <code>set_input_signature</code>.", [], E, False, "add"),
    (CT, "src/transaction.rs", "set_input_signature", [ADD_T, T_PRE],
     "Walks to input <code>index</code> and writes the signature into its field.",
     "A signer builds the whole transaction (signatures zero), takes the preimage, signs it once per input key and fills each input.",
     ["<code>add_utxo_input</code> / <code>add_balance_input</code> keep their signature argument, so the mempool and older tests compile unchanged."], E, False, "add"),
    # blockchain step.rs
    (BC, "src/api/step.rs", "apply_complex", [MOD_T, T_SIG, T_ORD, T_SKIP, T_BELOW],
     "Each balance input is verified before its debit; each UTXO input is resolved, verified against the output&#x2019;s address, and only then spent.",
     "The shared per-block step (FR6), so it runs in the FR3 pass, on every Ready head extension and at a switch&#x2019;s forward replay, never at Tier 2. Figure 2 walks it.",
     ["<code>applied.0</code> counts an input only after it fully applied, so <code>invert_complex</code> undoes exactly the earlier ones on a failure.",
      "Unchanged runs collapsed (hover the markers)."],
     scrut("risk", "&#x26A0;", "The order is the safety property.",
           "Verify that the bit is cleared only after <code>verify_input_signature</code> returned true, that a failure returns before "
           "<code>applied.0 += 1</code>, and that the bit-6 skip skips nothing but the verification. Mutants M1&#x2013;M4 (verification off, "
           "spend before verify, skip ignored) each fail the tests."), True, "diff"),
    (BC, "src/api/step.rs", "verify_balance_input", [ADD_T, T_SIG],
     "Picks the initializer&#x2019;s key (node #0: the trust anchor; else the registered key; none: fail) and calls the shared verifier.",
     "<code>apply_complex</code>, for a seeded initializer only.", [], E, False, "add"),
    (BC, "src/api/step.rs", "verify_input_signature", [ADD_T, T_SIG, T_ORD],
     "Rebuilds the preimage in its own buffer and verifies one signature against one key.",
     "Both input kinds in <code>apply_complex</code>; Story 7.3&#x2019;s intake and 7.4&#x2019;s mempool skip later.",
     ["<code>#[inline(never)]</code>: the ~1.9&#xA0;KB buffer is a sibling of <code>utxo_output_of</code>&#x2019;s 2&#xA0;KB read frame, not nested in it. "
      "Rebuilt per input: one copy is negligible next to a 209&#xA0;ms Schnorr or ~12&#xA0;s BLS verification (story estimate)."],
     E, False, "add"),
    (BC, "src/api/step.rs", "resolve_utxo", [MOV_T, T_ORD],
     "<code>resolve_and_spend_utxo</code> without its last step: it returns the referenced slot and the address and spends nothing (<code>&amp;self</code>).",
     "<code>apply_complex</code>; the Story 6.8 tests call it directly.", [], E, True, "moved:resolve_and_spend_utxo"),
    # window.rs
    (BC, "src/api/window.rs", "tail_obligation", [ADD_T, T_TAIL],
     "The RAM classification, then, only for <code>Utxo</code>, the custodian fee and one read deciding whether an unspent output exceeds it.",
     "Every tail drop: the Ready head extension, the FR3 pass, FR12 support eligibility (the three caller cards below). Figure 3 works the cases.",
     [],
     scrut("warn", "&#x25B2;", "Which fee, and what a failure means.",
           "The fee is the held configuration&#x2019;s, not the carrying head&#x2019;s pre-state: the per-block binding is Story 7.2 (DEC-305); with "
           "the code-baked default 1 both agree today. Every failure (no configuration, empty slot, failed read, unparsable block) is "
           "<code>TailUnreadable</code>, never &#x201C;no obligation&#x201D;."), False, "add"),
    (BC, "src/api/window.rs", "dropping_block_carries_output_above", [ADD_T, T_TAIL],
     "Reads the dropping block into its own buffer, parses it at its stored length and asks <code>carries_output_above</code>; an unknown answer is <code>TailUnreadable</code>.",
     "<code>tail_obligation</code>, only when the dropping block has a set bit.",
     ["The tail advance&#x2019;s existing read (DEC-213) is not on this path, so this is a new read site (AC4b&#x2019;s first check)."], E, False, "add"),
    (BC, "src/available_utxo.rs", "carries_output_above", [ADD_T, T_TAIL],
     "Whether some still-available UTXO output of the block has an amount strictly above the fee; <code>None</code> when the block&#x2019;s transactions do not parse.",
     "<code>dropping_block_carries_output_above</code>.",
     ["Review patch: it returned <code>false</code> (&#x201C;no obligation&#x201D;) for an unparseable block; now <code>None</code>, which the caller maps to <code>TailUnreadable</code>."],
     E, False, "add"),
]


_card0 = card


def cid(title):
    return "c-" + re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")


def card(kind, title, *rest, **kw):
    """The shared card, with an id derived from its title so the panels can link to it."""
    return _card0(kind, title, *rest, **kw).replace('<article class="card">', '<article class="card" id="%s">' % cid(title), 1)


def unit_new_old(repo, path, unit):
    old_l, new_l = show(repo, BASE[repo], path), show(repo, HEAD[repo], path)
    return fn_units(old_l), fn_units(new_l)


def unit_cards(repo, path):
    old_u, new_u = unit_new_old(repo, path, None)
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
        elif mode.startswith("moved:"):
            src = mode.split(":")[1]
            assert unit not in old_u and src not in new_u, unit
            o, kind = old_u[src][1], "renamed + modified (vs. old %s)" % src
        assert o != n, unit
        seq = diff_seq(o, n)
        a, d = counts(seq)
        code = render_seq(seq, collapse)
        out.append(card("%s &#xB7; +%d &#x2212;%d" % (kind, a, d), unit, tags, what, why, notes, code,
                        "%s:%d &#xB7; whole item%s, %s &#x2192; %s" % (path, s + 1, ", unchanged runs collapsed" if collapse else "",
                                                                     BASE[repo], HEAD[repo]), sc))
    return "".join(out)


def prod(repo, path, *subs, tests=False):
    """A hunk predicate: the hunk contains one of `subs` and starts before the file's `mod tests` (or inside it)."""
    lines = show(repo, HEAD[repo], path)
    t = next((i + 1 for i, l in enumerate(lines) if l.startswith("mod tests")), 10 ** 9)

    def pred(h):
        st = int(re.match(r"@@ -\d+(?:,\d+)? \+(\d+)", h).group(1))
        return (st >= t if tests else st < t) and any(x in h for x in subs)
    return pred


EXTRA = {
    (CT, "src/transaction.rs"): [hunk_card(CT, "src/transaction.rs", "modified", "UtxoInputView / BalanceInputView / UtxoOutputView docs", [MOD_T, T_PRE],
                                           "The view sizes restated as formulas with the three schemes&#x2019; values.",
                                           "Documentation only (AC1): the old &#x201C;78 / 88 / 40 bytes&#x201D; held for Schnorr alone.",
                                           prod(CT, "src/transaction.rs", "Zero-copy view of a"))],
    (BC, "src/api/mod.rs"): [
        hunk_card(BC, "src/api/mod.rs", "modified", "ValidationReason::InputSignatureInvalid", [ADD_T, T_SIG],
                  "A new evidence reason beside <code>TransactionSignatureInvalid</code>; the resolver error&#x2019;s doc names <code>resolve_utxo</code>.",
                  "Returned by <code>apply_complex</code>; routed like every Tier-3 failure of the step.",
                  prod(BC, "src/api/mod.rs", "InputSignatureInvalid", "Blockchain::resolve_utxo")),
        hunk_card(BC, "src/api/mod.rs", "modified", "UTXO_BITFIELD_WIDTH and the generic", [MOD_T, T_BYTES],
                  "The module constant becomes an associated const of the generic impl, with two compile-time asserts; the struct&#x2019;s "
                  "<code>MAX_BLOCK_UTXO_OUTPUT</code> becomes <code>AVAILABLE_UTXO_BYTES</code>; the comment explaining why the generic was unused goes.",
                  "Read by <code>BUILD_LIMITS</code>, <code>held_max_utxo_outputs</code> / <code>enforceable_max_utxo_outputs</code> and the width-generic tests.",
                  prod(BC, "src/api/mod.rs", "UTXO_BITFIELD_WIDTH", "Deliberately no standalone placeholder", "blocks: BlockTable<MAX_BLOCKS",
                       "AVAILABLE_UTXO_BYTES = 4 (DEC-318"),
                  ["The 15 <code>impl</code> headers across the crate change the same way; one is shown in the mechanical card."]),
    ],
    (BC, "src/staged_validation.rs"): [
        hunk_card(BC, "src/staged_validation.rs", "added", "Tier1Failure::ComplexWithoutOutput + complex_has_output", [ADD_T, T_OUT],
                  "A new Tier-1 failure, the <code>pub(crate)</code> predicate, and the check in <code>tier1_complex_tx</code> after <code>AmountOverflow</code>.",
                  "Tier 1 of every block carrying a complex transaction, before the durable lock; Story 7.3&#x2019;s intake reuses the predicate. "
                  "Worked example 2 shows the check order.",
                  prod(BC, "src/staged_validation.rs", "ComplexWithoutOutput", "complex_has_output"),
                  ["<code>tier1_complex_tx</code>&#x2019;s own doc comment moves with it (the review&#x2019;s doc-order fix), so the hunk shows those two lines as moved."]),
    ],
    (BC, "src/api/forward.rs"): [hunk_card(BC, "src/api/forward.rs", "modified", "judge_head_extension: the tail binding", [MOD_T, T_TAIL],
                                           "<code>classify_tail_drop</code> &#x2192; <code>self.tail_obligation</code>.",
                                           "The Ready head extension&#x2019;s FR48 binding of the block it drops.",
                                           prod(BC, "src/api/forward.rs", "tail_obligation"))],
    (BC, "src/api/acquisition.rs"): [hunk_card(BC, "src/api/acquisition.rs", "modified", "run_processing_pass: the tail binding", [MOD_T, T_TAIL],
                                               "<code>classify_tail_drop</code> &#x2192; <code>self.tail_obligation</code>.",
                                               "The FR3 pass, before each block&#x2019;s step (the pre-state a head extension sees).",
                                               prod(BC, "src/api/acquisition.rs", "tail_obligation"),
                                               ["A failed read of the dropping block now lands in the <code>Err</code> arm too, as <code>MissingBlock</code> (both local); its comment says so."])],
    (BC, "src/api/support.rs"): [hunk_card(BC, "src/api/support.rs", "modified", "extension_preserves", [MOD_T, T_TAIL],
                                           "<code>classify_tail_drop</code> &#x2192; <code>self.tail_obligation</code>.",
                                           "FR12 support eligibility (DEC-240). With a set bit above the fee it now reads twice, in sequence: the "
                                           "dropping block (its own frame), then <code>x</code>.",
                                           prod(BC, "src/api/support.rs", "tail_obligation"))],
    (BC, "src/blocks.rs"): [hunk_card(BC, "src/blocks.rs", "modified", "BlockEntry<B> / BlockTable<MAX_BLOCKS, B>", [MOD_T, T_BYTES],
                                      "The fixed <code>AVAILABLE_UTXO_BYTES = 32</code> goes; the entry and the table take the byte count as a const generic.",
                                      "Every retained block&#x2019;s RAM entry: 52&#xA0;B at 4 (worked example 1).",
                                      prod(BC, "src/blocks.rs", "AVAILABLE_UTXO_BYTES", "45.6 KB", "size_of::<BlockEntry<B>>()"))],
    (BC, "src/api/switch.rs"): [hunk_card(BC, "src/api/switch.rs", "modified", "undo_committed_block: the bit check", [MOD_T, T_BYTES],
                                          "The undo&#x2019;s check that the block holds exactly its own outputs iterates <code>Self::UTXO_BITFIELD_WIDTH</code> bits.",
                                          "The chain switch&#x2019;s undo of a committed block (Story 6.3); also the representative <code>credit_drop</code> turbofish.",
                                          prod(BC, "src/api/switch.rs", "UTXO_BITFIELD_WIDTH", "credit_drop::<"))],
    (BC, "src/snake_chain.rs"): [hunk_card(BC, "src/snake_chain.rs", "modified", "classify_tail_drop: the RAM pre-filter", [MOD_T, T_TAIL, T_MECH],
                                           "The doc states it is the pre-filter and names <code>tail_obligation</code>; the signature gains <code>B</code>; the logic is unchanged.",
                                           "Called only through <code>tail_obligation</code> (and the ready-entry bookkeeping, whose result is unused).",
                                           prod(BC, "src/snake_chain.rs", "pre-filter", "const B: usize"))],
    (BC, "src/api/chain_config.rs"): [hunk_card(BC, "src/api/chain_config.rs", "modified", "held / enforceable_max_utxo_outputs", [MOD_T, T_BYTES],
                                                "The fallback cap reads the associated const.", "Tier 1&#x2019;s UTXO-output cap before a configuration is held.",
                                                prod(BC, "src/api/chain_config.rs", "UTXO_BITFIELD_WIDTH"))],
    (BC, "src/api/genesis.rs"): [hunk_card(BC, "src/api/genesis.rs", "modified", "BUILD_LIMITS.utxo_unspent_bits", [MOD_T, T_BYTES],
                                           "The capacity stated to the configuration module reads the associated const; the size doc follows (31.2&#xA0;KB).",
                                           "Chain acceptance (configuration &#xA7;6): a chain whose ID 4 exceeds 32 is refused by a 4-byte build.",
                                           prod(BC, "src/api/genesis.rs", "utxo_unspent_bits", "45.6 KB"))],
    (BC, "src/api/fact.rs"): [hunk_card(BC, "src/api/fact.rs", "modified", "credit_drop (representative of the mechanical threading)", [MOD_T, T_MECH, T_BYTES],
                                        "<code>CreditDrop</code>, <code>credit_drop</code> and <code>fact_creator</code> gain the <code>B</code> parameter.",
                                        "The same edit as every row of the table below; shown once.",
                                        prod(BC, "src/api/fact.rs", "pub(super) fn credit_drop<"))],
    (CF, "src/lib.rs"): [hunk_card(CF, "src/lib.rs", "modified", "REGISTRY: ID 4 max_block_utxo_output", [MOD_T, T_BYTES],
                                   "The default 255 &#x2192; 32; the <code>limits_are_expressible</code> doc example follows.",
                                   "Every chain that does not declare ID 4. Merged with or before the blockchain: a 4-byte build refuses a 255 default.",
                                   lambda h: True)],
    (CF, "tools/config-encoder/src/lib.rs"): [hunk_card(CF, "tools/config-encoder/src/lib.rs", "modified", "REFERENCE_BUILD_LIMITS", [MOD_T, T_BYTES],
                                                        "256 &#x2192; 32.", "The encoder&#x2019;s acceptance check of an authored chain.", lambda h: True)],
    (ND, "src/main.rs"): [hunk_card(ND, "src/main.rs", "modified", "AVAILABLE_UTXO_BYTES", [MOD_T, T_BYTES],
                                    "<code>MAX_BLOCK_UTXO_OUTPUT = 256</code> &#x2192; <code>AVAILABLE_UTXO_BYTES = 4</code>.", "The board&#x2019;s <code>Blockchain</code> type.",
                                    lambda h: True)],
    (ND, "tools/footprint/probe/src/main.rs"): [hunk_card(ND, "tools/footprint/probe/src/main.rs", "modified", "probe Chain", [MOD_T, T_BYTES],
                                                          "The positional 256 &#x2192; 4.", "The probe&#x2019;s <code>Blockchain</code> must match the node&#x2019;s.",
                                                          lambda h: True)],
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
    assert b["node"]["ram_static"] - a["node"]["ram_static"] == 16800, s
    assert b["node"]["chain_pool"] - a["node"]["chain_pool"] == 16800, s
    assert b["blockchain"]["ram"] - a["blockchain"]["ram"] == 16800, s
    assert abs(a["node"]["peak"] - b["node"]["peak"]) <= 16, s
    assert a["budget"]["stack_ok"] and a["budget"]["margin"] >= 0, s
    assert a["budget"]["stack_required"] == -(-a["node"]["peak"] * 5 // 4), s
assert [FPB[s]["budget"]["margin"] for s in SCHEMES] == [3649, 4499, 2857]
assert [FPA[s]["budget"]["margin"] for s in SCHEMES] == [20469, 21309, 19677]
assert [FPA[s]["blockchain"]["stack"]["process_genesis"] - FPB[s]["blockchain"]["stack"]["process_genesis"] for s in SCHEMES] == [1744, 1856, -56]
for s in SCHEMES:                                   # the probe's genesis root stays under the node's peak
    assert FPA[s]["blockchain"]["stack"]["process_genesis"] < FPA[s]["node"]["peak"], s


def profile(ref, path):
    src = "\n".join(show(ND, ref, path))
    return {s: int(re.search(r'#\[cfg\(feature = "%s"\)\]\nconst (?:PROFILE_)?MAX_NODES: usize = (\d+);' % s, src).group(1)) for s in SCHEMES}


PROF = profile(HEAD[ND], "src/main.rs")
assert PROF == profile(BASE[ND], "src/main.rs") == {"schnorr": 1000, "bls-min-sig": 258, "bls-min-pk": 211}

FP_ROWS = [
    ("Binary size (node flash)", lambda x: x["node"]["flash"], "lower", ""),
    ("Static RAM (<code>.data + .bss + .uninit</code>)", lambda x: x["node"]["ram_static"], "lower", ""),
    ("blockchain task <code>POOL</code> (<code>chain_pool</code>: the <code>Blockchain</code> + argument copies)", lambda x: x["node"]["chain_pool"], "lower", "sub"),
    ("probe <code>SLOT</code> (the blockchain alone)", lambda x: x["blockchain"]["ram"], "lower", "sub"),
    ("Blockchain stack peak (node ELF, from the task poll)", lambda x: x["node"]["peak"], "lower", ""),
    ("Core 0 main stack required (1.25 &#xD7; peak)", lambda x: x["budget"]["stack_required"], "lower", "sub"),
    ("Core 0 main stack available", lambda x: x["budget"]["main_stack_available"], "higher", "sub"),
    ("264&#xA0;KB margin", lambda x: x["budget"]["margin"], "higher", ""),
    ("<code>MAX_NODES</code> profile (unchanged)", None, "higher", ""),
    ("Largest <code>MAX_NODES</code> that fits (<code>max_nodes_fit</code>)", lambda x: x["budget"]["max_nodes_fit"], "higher", ""),
    ("probe entry point: <code>receive_block</code> (the continuation path)", lambda x: x["blockchain"]["stack"]["receive_block"], "lower", ""),
    ("probe entry point: <code>initialize_from_storage</code> (the FR3 restore)", lambda x: x["blockchain"]["stack"]["initialize_from_storage"], "lower", ""),
    ("probe entry point: <code>process_genesis</code>", lambda x: x["blockchain"]["stack"]["process_genesis"], "lower", ""),
]


def footprint_rows():
    out = []
    for label, f, better, cls in FP_ROWS:
        cells = []
        for s in SCHEMES:
            b, a = FPB[s], FPA[s]
            x, y = (PROF[s], PROF[s]) if f is None else (f(b), f(a))
            cells.append(fp_cell(x, y, better, "B" if f is not None and "fits" not in label else "", False))
        out.append('<tr%s><td>%s</td>%s</tr>' % (' class="%s"' % cls if cls else "", label, "".join(cells)))
    return "".join(out)



# --------------------------------------------------------------------------- at a glance: the architecture / flow diagram
# Every label checked against the branch heads: the functions exist where named (asserted below); the earlier stories are the
# commits that introduced each function on main (git log -S).
_GL_SRC = {
    (BC, "src/api/admission.rs"): ["tier1_gate("],
    (BC, "src/staged_validation.rs"): ["fn tier1_gate", "fn tier1_complex_tx(", "pub(crate) fn complex_has_output(", "Tier1Failure::AmountOverflow",
                                       "Tier1Failure::UtxoInputNotBeforeBlock", "Tier1Failure::ComplexWithoutOutput"],
    (BC, "src/api/step.rs"): ["fn derive_block", "fn apply_complex(", "fn verify_balance_input(", "pub(crate) fn resolve_utxo(",
                              "pub(crate) fn verify_input_signature(", "fn invert_complex(", "self.node_zero_public_key",
                              "ValidationReason::InputSignatureInvalid", "!self.signatures_accepted(idx)", "tx.input_signing_preimage(&mut buf)"],
    (BC, "src/api/window.rs"): ["pub(super) fn tail_obligation(", "fn dropping_block_carries_output_above(", ".custodian_fee();"],
    (BC, "src/available_utxo.rs"): ["pub(crate) fn carries_output_above("],
    (BC, "src/snake_chain.rs"): ["pub(crate) fn classify_tail_drop<", "pub(crate) fn tail_drop_binding("],
    (BC, "src/api/forward.rs"): ["fn judge_head_extension(", "self.tail_obligation(dropped)"],
    (BC, "src/api/acquisition.rs"): ["self.tail_obligation(*dropped)"],
    (BC, "src/api/support.rs"): ["fn extension_preserves(", "self.tail_obligation(dropped)"],
    (BC, "src/api/mod.rs"): ["pub(crate) const UTXO_BITFIELD_WIDTH: u16 = {"],
    (BC, "src/api/genesis.rs"): ["utxo_unspent_bits: Self::UTXO_BITFIELD_WIDTH,"],
    (BC, "src/blocks.rs"): ["available_utxo: [u8; AVAILABLE_UTXO_BYTES],"],
    (CT, "src/transaction.rs"): ["pub fn input_signing_preimage<'b>("],
    (CF, "src/lib.rs"): ["fn check_build_limit(", "parameter::MAX_BLOCK_UTXO_OUTPUT => declared <= limits.utxo_unspent_bits as u64,",
                         "spec_of(parameter::MAX_BLOCK_UTXO_OUTPUT, 2, false, 32),", "spec_of(parameter::CUSTODIAN_FEE, 8, true, 1),"],
    (ND, "src/main.rs"): ["const AVAILABLE_UTXO_BYTES: usize = 4;"],
}
for (_r, _p), _frags in _GL_SRC.items():
    _t = "\n".join(show(_r, HEAD[_r], _p))
    for _f in _frags:
        assert _f in _t, (_p, _f)
for _r, _n, _story in ((BC, "fn tier1_complex_tx", "4.2"), (BC, "fn derive_block", "6.0"), (BC, "fn invert_complex", "6.0"),
                       (BC, "fn judge_head_extension", "6.0"), (BC, "fn classify_tail_drop", "9.1"), (BC, "fn tail_drop_binding", "9.1"),
                       (BC, "pub const BUILD_LIMITS", "5.8"), (BC, "fn run_processing_pass", "5.3")):
    _c = git(_r, "log", "--reverse", "--format=%s", "-S" + _n, BASE[_r], "--", "src").split("\n")[0]
    assert "Story %s" % _story in _c, (_n, _c)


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
    a = lane("A &#xB7; Block intake", "Tier 1, from the bytes only, before anything is stored", ["blockchain"],
             nd("old", "Tier-1 gate", "<code>tier1_gate</code>", "admission.rs tier1_admit -> staged_validation::tier1_gate: the byte-level checks of every arriving block.",
                "Story 4.2"),
             nd("old", "Complex-tx checks", "causality, the <code>u64</code> sum bound, counts", "staged_validation::tier1_complex_tx: an input's block before this one "
                "(UtxoInputNotBeforeBlock, 6.8), both sums fit u64 (AmountOverflow, 6.8 review), the counts match the bytes.", "Story 4.2 / 6.8"),
             nd("new", "An output is required", "<code>complex_has_output</code>", "NEW (DEC-308, I-55): checked right after AmountOverflow and before the zero-input "
                "exemption, so the empty 7-byte transaction is refused too. pub(crate) for Story 7.3's FR14 intake.", "Story 7.1"),
             stk(nd("ok", "Admitted", "stored; Tiers 2 / 3 follow", "Every Tier-1 check passed: the block is stored and judged later.", cond="has an output"),
                 nd("ev", "Refused as evidence", "<code>ComplexWithoutOutput</code>", "Tier1Failure::ComplexWithoutOutput; the caller sees RejectReason::InvalidEvidence.",
                    cond="no output")))
    b = lane("B &#xB7; Per-block step", "FR3 pass, Ready head extension, switch replay; never Tier 2", ["blockchain", "chain-types"],
             nd("old", "Derive the block", "<code>derive_block</code> &#x2192; <code>apply_complex</code>",
                "api/step.rs: the shared FR6 step (Story 6.0) run by run_processing_pass (FR3, 5.3), the Ready head extension and the switch's forward replay "
                "(apply_stored_child, 6.3). tier2_check never verifies input signatures (DEC-259).", "Story 6.0"),
             stk(nd("new", "Balance input", "key = the initializer&#x2019;s registered key; node 0 &#x2192; the trust anchor; unseeded in an incomplete pass &#x2192; trusted",
                    "verify_balance_input: node_info.public_key_of(initializer), node #0 -> node_zero_public_key. An unseeded initializer in an incomplete "
                    "(window-anchored) pass is trusted with its other effects: no verification.", "Story 7.1", cond="per input"),
                 nd("new", "UTXO input", "<code>resolve_utxo</code>: bit set, one read &#x2192; address + amount; no spend; below the anchor &#x2192; trusted",
                    "resolve_utxo (was resolve_and_spend_utxo, 5.4 / 6.8): causality, distance, ancestor walk, the bit, one read, the amount; returns the slot and "
                    "the output's address. Below a window-anchored anchor: Ok(None), trusted with its amount and signature (DEC-333).", "Story 7.1")),
             nd("new", "Verify the input signature", "<code>verify_input_signature</code>, its own frame",
                "#[inline(never)]: rebuilds the preimage per input in a MAX_TRANSACTION_SIZE buffer and verifies against the input's key (DEC-196, "
                "resolve -> verify -> spend: DEC-332). Skipped when the block's signatures were already accepted, bit 6 (DEC-334).", "Story 7.1",
                sub='<span class="cr">chain-types</span> <code>input_signing_preimage</code>: every input&#x2019;s signature zeroed &#xB7; skipped under bit 6'),
             stk(nd("ok", "Applied", "UTXO bit cleared / balance debited", "Only after the verification: blocks.set_utxo_available(.., false), or node_info.debit.",
                    cond="verifies"),
                 nd("ev", "Refused as evidence", "<code>InputSignatureInvalid</code>; <code>invert_complex</code> leaves nothing applied",
                    "ValidationReason::InputSignatureInvalid: FR5 in the FR3 pass, deletion with descendants in Ready, refused at the replay. "
                    "apply_transaction calls invert_complex on the applied prefix (6.0), so no bit or balance stays changed.", cond="fails")))
    c = lane("C &#xB7; FR48 tail drop", "when an extension drops a block: in Ready, at a switch replay, in the FR3 pass, and for FR12 eligibility", ["blockchain", "configuration"],
             nd("new", "Tail obligation", "<code>tail_obligation</code>",
                "api/window.rs (DEC-330): the one classification for every caller (forward.rs judge_head_extension, acquisition.rs run_processing_pass, "
                "support.rs extension_preserves). Pre-filter in RAM, then the read only for Utxo.", "Story 7.1", w=0.9),
             nd("old", "RAM pre-filter", "<code>classify_tail_drop</code>",
                "snake_chain::classify_tail_drop (Story 9.1): chain-config block, some node's seed source, or a set available-UTXO bit; no read.", "Story 9.1", w=0.8),
             stk(nd("new", "One read: an unspent output &gt; the custodian fee?", "<code>dropping_block_&#x200B;carries_output_above</code>",
                    "Its own 2 KB frame; carries_output_above over the still-unspent outputs. The fee is configuration ID 23 (default 1) read from the held "
                    "configuration; its per-block pre-state binding is deferred to Story 7.2 (DEC-305).", "Story 7.1", cond="a set bit"),
                 nd("old", "No read", "the RAM answer stands", "No available bit: decided from RAM, no storage read.", cond="no set bit"), w=1.5),
             stk(nd("ev", "Carry-forward owed", "<code>Utxo</code>", "An unspent output exceeds the fee: the extension must carry a zero-input complex transaction."),
                 nd("ok", "Drops with nothing", "<code>None</code>", "Every unspent output is at most the fee: discarded at the drop (DEC-196(d)); no empty carry-forward (DEC-308)."),
                 nd("loc", "Local failure", "<code>TailUnreadable</code>", "A failed read (BackendIo or IntegrityFailure) or unparseable transactions: the node's own failure, "
                    "never evidence (Extension::Local, MissingBlock, 'does not preserve').")),
             nd("old", "Binding", "<code>tail_drop_binding</code>", "snake_chain::tail_drop_binding (Story 9.1): Utxo needs a zero-input complex transaction in the "
                "extension, else TailBinding::Invalid (evidence).", "Story 9.1", w=0.8))
    d = lane("D &#xB7; Build time", "the UTXO bitfield sized in bytes", ["node-rp2040", "blockchain", "configuration"],
             nd("new", "Board constant", "<code>AVAILABLE_UTXO_BYTES = 4</code>", "node-rp2040 src/main.rs (and the footprint probe): the Blockchain's last const generic, "
                "now a byte count (was MAX_BLOCK_UTXO_OUTPUT = 256, read nowhere). DEC-318.", "Story 7.1"),
             nd("new", "Block-table entry", "<code>available_utxo: [u8; 4]</code>, 52&#xA0;B (was 80)", "BlockEntry<B>: 48 + B bytes; 600 entries = 31 200 B, 16 800 B less static RAM.",
                "Story 7.1"),
             nd("new", "Capacity", "<code>UTXO_BITFIELD_WIDTH</code> = 32", "Blockchain::UTXO_BITFIELD_WIDTH, an associated const with compile-time asserts (B >= 1, B*8 <= u16::MAX).",
                "Story 7.1"),
             nd("old", "Build limits", "<code>BUILD_LIMITS</code>: <code>utxo_unspent_bits</code> = 32", "Blockchain::BUILD_LIMITS (Story 5.8), stated once to the configuration module.",
                "Story 5.8"),
             nd("new", "Chain acceptance", "refuses ID 4 <code>max_block_utxo_output</code> &gt; 32; default now 32",
                "configuration check_build_limit: declared <= utxo_unspent_bits. The default of ID 4 moved 255 -> 32 so chains that omit it are accepted.",
                "Story 7.1", sub='<span class="cr">configuration</span>'))
    return '<div class="ag">%s</div>' % (a + b + c + d)

# --------------------------------------------------------------------------- figure 2: one complex transaction through the step
_CTSRC = "\n".join(show(CT, HEAD[CT], "src/transaction.rs"))
_BLK = "\n".join(show(CT, HEAD[CT], "src/block.rs"))
_CRYPTO = open(WS + "/moonblokz-crypto-lib/src/lib.rs", encoding="utf-8").read()
for d in ("const TX_HEADER_SIZE: usize = 5;", "const UTXO_INPUT_BLOCK_SEQUENCE_OFFSET: usize = 0;",
          "const UTXO_INPUT_OUTPUT_INDEX_OFFSET: usize = UTXO_INPUT_BLOCK_SEQUENCE_OFFSET + 4;",
          "const UTXO_INPUT_AMOUNT_OFFSET: usize = UTXO_INPUT_OUTPUT_INDEX_OFFSET + 2;",
          "const UTXO_INPUT_SIGNATURE_OFFSET: usize = UTXO_INPUT_AMOUNT_OFFSET + 8;",
          "const UTXO_INPUT_SIZE: usize = 1 + UTXO_INPUT_BODY_SIZE;",
          "const BALANCE_INPUT_SIGNATURE_OFFSET: usize = 24;",
          "const BALANCE_INPUT_SIZE: usize = 1 + BALANCE_INPUT_SIGNATURE_OFFSET + SIGNATURE_SIZE;",
          "const UTXO_OUTPUT_SIZE: usize = 1 + PUBLIC_KEY_SIZE + 8;", "const BALANCE_OUTPUT_SIZE: usize = 13;",
          "let protocol = TX_HEADER_SIZE + 2 + 255 * BALANCE_INPUT_SIZE + 255 * UTXO_OUTPUT_SIZE;",
          "let payload = MAX_PAYLOAD_SIZE - 2;"):
    assert d in _CTSRC, d
SZ = {}
for s in SCHEMES:
    m = re.search(r'#\[cfg\(feature = "%s"\)\]\n/// Size of a `Signature` in bytes.\npub const SIGNATURE_SIZE: usize = (\d+);' % s, _CRYPTO)
    p = re.search(r'#\[cfg\(feature = "%s"\)\]\n/// Size of a `PublicKey` in bytes.\npub const PUBLIC_KEY_SIZE: usize = (\d+);' % s, _CRYPTO)
    SZ[s] = (int(m.group(1)), int(p.group(1)))
assert SZ == {"schnorr": (64, 32), "bls-min-sig": (48, 96), "bls-min-pk": (96, 48)}, SZ
SIGOFF = int(re.search(r"const SIGNATURE_OFFSET: usize = (\d+);", _BLK).group(1))
MBS = int(re.search(r'feature = "block-size-2016"\)\]\npub const MAX_BLOCK_SIZE: usize = (\d+);', _BLK).group(1))


def max_tx(s):
    S, P = SZ[s]
    return min(5 + 2 + 255 * (25 + S) + 255 * (1 + P + 8), MBS - (SIGOFF + S) - 2)


MAXTX = {s: max_tx(s) for s in SCHEMES}
assert MAXTX == {"schnorr": 1892, "bls-min-sig": 1908, "bls-min-pk": 1860}, MAXTX

# The scratch binary's results (module docstring), per scheme: the spend's length, the preimage equal to the
# unsigned bytes, input 0's key-[1] signature verifying against output 0's address, input 1's key-[2] signature
# failing against node #0's key (key [1]) and verifying against key [2]; the spend's unsigned bytes (Schnorr).
FX = {"schnorr": dict(len=188, mint=178, addr="1b84c5567b126440"),
      "bls-min-sig": dict(len=156, mint=290, addr="8b9a051b77956975"),
      "bls-min-pk": dict(len=252, mint=242, addr="aa1a1c26055a3298")}
FX_CHECKS = dict(preimage_eq_unsigned=True, utxo_ok_k1=True, bal_bad_k1=False, bal_bad_k2=True)
FX_UNSIGNED_SCHNORR = ("030000000002010003000000" "00003c00000000000000" + "00" * 64 +
                       "0103000000000000000a000000000000000000000000000000" + "00" * 64 + "01010000004600000000000000")


def layout(s):
    S, P = SZ[s]
    u0 = 7
    b0 = u0 + 15 + S
    o0 = b0 + 25 + S
    return dict(u0=u0, usig=(u0 + 15, u0 + 15 + S), b0=b0, bsig=(b0 + 25, b0 + 25 + S), o0=o0, end=o0 + 13)


LAY = {s: layout(s) for s in SCHEMES}
for s in SCHEMES:
    assert LAY[s]["end"] == FX[s]["len"], s
    S, P = SZ[s]
    assert FX[s]["mint"] == 7 + 25 + S + 2 * (1 + P + 8), s          # the mint: one balance input, two UTXO outputs


def _le(v, n):
    return v.to_bytes(n, "little")


_tx = (bytes([3]) + _le(0, 4) + bytes([2, 1]) + bytes([0]) + _le(3, 4) + _le(0, 2) + _le(60, 8) + bytes(64)
       + bytes([1]) + _le(3, 4) + _le(0, 4) + _le(10, 8) + _le(0, 8) + bytes(64) + bytes([1]) + _le(1, 4) + _le(70, 8))
assert _tx.hex() == FX_UNSIGNED_SCHNORR and len(_tx) == 188
# The fixture text the figure narrates.
_FWD = "\n".join(show(BC, HEAD[BC], "src/api/tests/forward.rs"))
_FIX = "\n".join(show(BC, HEAD[BC], "src/api/tests/fixtures.rs"))
for frag in ("let mint_tx = utxo_tx(3, &[], Some((0, 100)), &[Ok(60), Ok(40)]);",
             "let mut cx = utxo_tx(4, &[(3, 0, 60)], Some((0, 10)), &[Err((1, 70))]);",
             "let foreign = other_key().sign(&buf[..len]);", "cx.set_input_signature(1, foreign.serialize())",
             "assert_eq!(bc.blocks.utxo_available(mi, 0), Some(true), \"not spent\");",
             "assert_same_state(&bc, &replica, \"failed input signature\");"):
    assert frag in _FWD, frag
assert "Crypto::new([2u8; PRIVATE_KEY_SIZE]).ok().expect(\"test key\")" in _FIX     # other_key(), moved to the fixtures in the review
for frag in ("let signer = Crypto::new([1u8; PRIVATE_KEY_SIZE]).ok().expect(\"test key\");",
             "cx.add_balance_input(seq - 1, initializer, amount, 0, &[0u8; SIGNATURE_SIZE])",
             "Ok(amount) => cx.add_utxo_output(&address, amount),"):
    assert frag in _FIX, frag
assert "let private_key = [1u8; PRIVATE_KEY_SIZE];" in "\n".join(show(BC, HEAD[BC], "src/api/tests/mod.rs"))


def byte_strip():
    L = LAY["schnorr"]
    segs = [
        ("hd", "header", "[0, 5)", 5, "[0, 5): type 3 (complex), vote u32 = 0. Signed by every input."),
        ("hd", "counts", "[5, 7)", 2, "[5, 7): input_count 2, output_count 1."),
        ("ut", "UTXO in", "[7, 22)", 15, "[7, 22): type 0, block_sequence 3, output_index 0, amount 60 (declared, DEC-131)."),
        ("sg", "its signature &#x2192; 0", "[%d, %d)" % L["usig"], 64, "[%d, %d): 64 B, zeroed in the preimage; signed by key [1u8], the owner of output (3, 0)." % L["usig"]),
        ("bl", "balance in", "[%d, %d)" % (L["b0"], L["bsig"][0]), 25,
         "[%d, %d): type 1, anchor_sequence 3, initializer 0, amount 10, comment 0." % (L["b0"], L["bsig"][0])),
        ("sg", "its signature &#x2192; 0", "[%d, %d)" % L["bsig"], 64, "[%d, %d): 64 B, zeroed in the preimage; the test signs it with key [2u8], not node #0's." % L["bsig"]),
        ("ot", "output", "[%d, %d)" % (L["o0"], L["end"]), 13, "[%d, %d): balance output: type 1, receiver 1, amount 70. Signed by every input." % (L["o0"], L["end"])),
    ]
    assert sum(n for *_, n, _ in segs) == FX["schnorr"]["len"]
    return '<div class="bs">%s</div>' % "".join(
        '<i class="%s" style="flex:%d 0 0" data-tip="%s"><b>%s</b><small>%s</small></i>' % (c, n, attr(t.replace("&#xB7;", "/")), lab, rng)
        for c, lab, rng, n, t in segs)


def scheme_table():
    rows = []
    for s in SCHEMES:
        S, P = SZ[s]
        L = LAY[s]
        rows.append('<tr><td>%s</td><td class="num">%d / %d</td><td class="num">%d</td><td class="num">[%d, %d)</td><td class="num">[%d, %d)</td>'
                    '<td class="num">[%d, %d)</td><td class="num">[%d, %d)</td><td class="num">[%d, %d)</td><td class="num">%s</td></tr>'
                    % (s, S, P, FX[s]["len"], L["u0"], L["b0"], L["usig"][0], L["usig"][1], L["b0"], L["o0"], L["bsig"][0], L["bsig"][1],
                       L["o0"], L["end"], nb(MAXTX[s])))
    return ('<table class="fld"><thead><tr><th>scheme</th><th class="num">S / P</th><th class="num">tx B</th><th class="num">UTXO input (15+S)</th>'
            '<th class="num">its signature</th><th class="num">balance input (25+S)</th><th class="num">its signature</th><th class="num">output</th>'
            '<th class="num">preimage buffer</th></tr></thead><tbody>%s</tbody></table>' % "".join(rows))


def bits(b0, b1, chg=None):
    def one(i, v):
        return '<span class="bit %s%s">%d</span>' % ("on" if v else "off", " chg" if chg == i else "", v)
    return one(0, b0) + one(1, b1)


STEPS = [
    ("", "before", "Block #3 (the mint, committed): node #0&#x2019;s balance input of 100 paid two UTXO outputs, 60 and 40, to key [1u8].",
     "&#x2014;", ("na", "&#x2014;"), bits(1, 1), "0", "utxo_genesis(): ready_genesis, node 2 registered at #2, the mint at #3"),
    ("", "input 0 &#xB7; resolve", "UTXO (3, 0, 60): 3 &lt; 4; ancestor #3 within W; bit 0 set; one read of #3: output 0 = (key [1u8], 60); 60 = declared.",
     "returns (slot of #3, address)", ("ok", "resolved"), bits(1, 1), "0", "resolve_utxo -> locate_utxo_source -> utxo_output_of (its own 2 KB read frame)"),
    ("", "input 0 &#xB7; verify", "Preimage rebuilt (188&#xA0;B, both signature fields zero); input 0&#x2019;s signature against the output&#x2019;s address.",
     "address of output (3, 0)", ("ok", "true"), bits(1, 1), "0", "verify_input_signature (#[inline(never)], its own preimage buffer)"),
    ("", "input 0 &#xB7; spend", "Only now: bit 0 of #3 cleared. <code>applied.0</code> = 1; in_sum = 60.",
     "&#x2014;", ("ok", "spent"), bits(0, 1, 0), "1", "blocks.set_utxo_available(ref_idx, 0, false)"),
    ("fail", "input 1 &#xB7; verify", "Balance (node 0, 10): seeded, vote target in range, balance &#x2265; 10; preimage rebuilt; the signature was made with key [2u8].",
     "node #0 &#x2192; node_zero_public_key (key [1u8])", ("no", "false &#x2192; InputSignatureInvalid"), bits(0, 1), "1",
     "verify_balance_input -> verify_input_signature; returns before the debit and before applied.0 += 1"),
    ("undo", "rollback", "<code>apply_transaction</code> sees the error and inverts the applied prefix: one input, no output. The UTXO input&#x2019;s bit is set again; no balance was debited or credited.",
     "&#x2014;", ("ok", "bit 0 restored"), bits(1, 1, 0), "&#x2014;", "invert_complex(cx, idx, applied.0 = 1, applied.1 = 0, ..) -> ancestor_at(parent, 3) -> set_utxo_available(slot, 0, true)"),
    ("", "result", "<code>step_reason</code> = <code>InputSignatureInvalid</code>; <code>utxo_available(#3, 0) = Some(true)</code>; every projection equals a replica&#x2019;s (<code>assert_same_state</code>).",
     "&#x2014;", ("na", "nothing applied"), bits(1, 1), "&#x2014;", "a_failed_input_signature_leaves_nothing_applied"),
]


def step_table():
    rows = []
    for cls, k, what, key, (oc, ov), bt, ap, tip in STEPS:
        rows.append('<tr%s data-tip="%s"><td class="k">%s</td><td>%s</td><td>%s</td><td class="o %s">%s</td><td class="bits">%s</td><td class="num">%s</td></tr>'
                    % (' class="%s"' % cls if cls else "", attr(tip), k, what, key, oc, ov, bt, ap))
    return ('<table class="fld stp"><thead><tr><th>step</th><th>what runs (hover a row for the function)</th><th>key used</th><th>outcome</th>'
            '<th>bits of #3 (0, 1)</th><th class="num">applied inputs</th></tr></thead><tbody>%s</tbody></table>' % "".join(rows))


SITES = [
    ("y", "Ready head extension", "receive_block &#x2192; derive_block", "verified",
     "input_signatures_are_verified_on_the_ready_extension: foreign key (UTXO, balance), a lifted signature (vote rewritten), a zeroed signature: each refused at intake."),
    ("y", "FR3 processing pass", "run_processing_pass &#x2192; derive_block", "verified",
     "the_fr3_pass_verifies_input_signatures (a foreign key on a UTXO input and on a balance input) and the_fr3_pass_refuses_lifted_and_zeroed_input_signatures: each exact evidence. an_unseeded_balance_initializer_is_trusted_in_an_incomplete_pass: an unseeded initializer is trusted."),
    ("y", "chain switch, forward replay", "apply_stored_child &#x2192; derive_block", "verified",
     "a_side_blocks_input_signature_is_verified_at_the_switch_replay: a foreign-key UTXO input, and a foreign-key balance input, each admitted at Tier 2, refused at the replay, deleted, the old head restored."),
    ("n", "Tier 2 (side block)", "tier2_check", "not verified",
     "Tier 2 reads the referenced output for its amount and ignores the address (DEC-259: input signatures are Tier-3 only)."),
    ("n", "bit 6 set (signatures accepted)", "a restore over accepted blocks", "skipped",
     "accepted_signatures_skip_input_verification_only: deriving the mint again verifies 0 inputs with bit 6 set, 1 without. the_bit_six_skip_still_resolves_and_spends: re-deriving an accepted spend verifies nothing and clears the referenced bit again."),
]


def sites():
    return '<div class="sites">%s</div>' % "".join(
        '<div class="site %s" data-tip="%s"><b>%s</b><small>%s</small><span class="v">%s</span></div>' % (c, attr(t), h, f, v) for c, h, f, v, t in SITES)


# --------------------------------------------------------------------------- figure 3: the tail obligation
_UTX = "\n".join(show(BC, HEAD[BC], "src/api/tests/utxo.rs"))
for frag in ("(&[Ok(1), Ok(1)][..], TailObligation::None),", "(&[Ok(1), Ok(2)][..], TailObligation::Utxo),",
             "(&[Ok(60), Ok(40)][..], TailObligation::Utxo),", "let tx = utxo_tx(101, &[], Some((1, 100)), &[Ok(1), Ok(50)]);",
             "let spend = utxo_tx(102, &[(101, 1, 50)], None, &[Err((2, 50))]);", "assert_eq!(bc.storage.reads.get(), reads, \"no set bit, no read\");",
             "assert_eq!(bc.storage.reads.get(), reads + 1, \"one read\");", "assert_eq!(bc.tail_obligation(mi), Err(TailUnreadable));"):
    assert frag in _UTX, frag
_CFGSRC = "\n".join(show(CF, HEAD[CF], "src/lib.rs"))
assert "spec_of(parameter::CUSTODIAN_FEE, 8, true, 1)," in _CFGSRC
FEE = 1


def outs(amounts, bitsv):
    return "".join('<span class="bit amt %s">%s</span>' % ("on" if b else "off", a) for a, b in zip(amounts, bitsv))


TOB = [
    # (cls, case, tests, amounts, bits, prefilter, read, above, result_cls, result, was, plain)
    ("", "the mint [60, 40], admitted, not yet derived", "the_tail_obligation_reads_only_with_a_set_bit_and_a_failed_read_is_local",
     (60, 40), (0, 0), "None", "0 reads (storage armed to fail every read)", "&#x2014;", "z", "None", "None", "Advance"),
    ("hole", "outputs [1, 1]", "the_tail_obligation_owes_a_carry_forward_only_above_the_custodian_fee; "
     "a_tail_whose_outputs_are_all_at_most_the_fee_drops_without_a_carry_forward",
     (1, 1), (1, 1), "Utxo", "1 read", "no (1 &#x2264; 1, 1 &#x2264; 1)", "z", "None", "Utxo &#x2192; an empty carry-forward",
     "<b>Advance</b>. End to end (W6): a plain #9 drops the mint at #3, accepted in Ready and in the FR3 pass; both outputs are discarded (DEC-196(d))"),
    ("", "outputs [1, 2]", "the_tail_obligation_owes_a_carry_forward_only_above_the_custodian_fee; "
     "a_tail_whose_outputs_are_all_at_most_the_fee_drops_without_a_carry_forward",
     (1, 2), (1, 1), "Utxo", "1 read", "yes (2 &gt; 1)", "u", "Utxo", "Utxo",
     "<b>Invalid</b>. End to end (W6): a plain #9 is refused at intake (<code>InvalidEvidence</code>) and is <code>TailDropUnpreserved</code> in the FR3 pass; "
     "it must carry a zero-input complex transaction (content: Story 9.5)"),
    ("", "outputs [60, 40]", "the_tail_obligation_owes_a_carry_forward_only_above_the_custodian_fee",
     (60, 40), (1, 1), "Utxo", "1 read", "yes", "u", "Utxo", "Utxo", "<b>Invalid</b>: a zero-input complex transaction is owed"),
    ("hole", "outputs [1, 50], output 1 spent at #102", "a_spent_output_above_the_fee_no_longer_owes_a_carry_forward",
     (1, 50), (1, 0), "Utxo", "1 read", "no (only output 0 is unspent: 1 &#x2264; 1)", "z", "None", "Utxo &#x2192; an empty carry-forward", "Advance"),
    ("", "the mint [60, 40], derived; its read fails", "the_tail_obligation_reads_only_with_a_set_bit_and_a_failed_read_is_local",
     (60, 40), (1, 1), "Utxo", "1 read: <code>BackendIo</code>", "&#x2014;", "e", "Err(TailUnreadable)", "Utxo (no read)", "&#x2014; local"),
    ("", "a slot whose read fails its own hash, bit 0 set", "an_integrity_failure_on_the_dropping_block_is_local",
     ("?",), (1,), "Utxo", "1 read: <code>IntegrityFailure</code>", "&#x2014;", "e", "Err(TailUnreadable)", "Utxo (no read)", "&#x2014; local"),
    ("", "set bits, but the block&#x2019;s transactions do not parse (a chain-config payload)", "an_unparseable_dropping_block_owes_an_unknown_obligation",
     ("?",), (1,), "n/a", "&#x2014; (the reader called directly)", "unknown: <code>carries_output_above</code> = <code>None</code>", "e", "Err(TailUnreadable)",
     "before the review fix: <code>false</code> = no obligation", "&#x2014; local"),
]


def tob_table():
    rows = []
    for cls, case, test, am, bv, pre, rd, above, rc, res, was, needs in TOB:
        rows.append('<tr%s data-tip="%s"><td>%s</td><td>%s</td><td class="res %s">%s</td><td>%s</td><td>%s</td><td class="res %s">%s</td>'
                    '<td class="was">%s</td><td>%s</td></tr>'
                    % (' class="%s"' % cls if cls else "", attr("Tests: " + test), case, outs(am, bv),
                       "u" if pre == "Utxo" else "", pre, rd, above, rc, res, was, needs))
    return ('<table class="fld tob"><thead><tr><th>dropping block (case)</th><th>UTXO outputs: amount, green = bit set</th>'
            '<th>RAM pre-filter<br><small>classify_tail_drop</small></th><th>read</th><th>an unspent output &gt; fee 1?</th>'
            '<th>tail_obligation<br><small>this story</small></th><th>before the story</th><th>a plain extension that drops it (<code>tail_drop_binding</code>)</th></tr></thead>'
            '<tbody>%s</tbody></table>' % "".join(rows))


# --------------------------------------------------------------------------- worked examples
_BLOCKS = "\n".join(show(BC, HEAD[BC], "src/blocks.rs"))
FIELDS = [("hash", "[u8; 32]", 32, 32), ("parent_ref", "u32", 4, 4), ("sequence", "u32", 4, 4),
          ("available_utxo", "[u8; B]", 32, 4), ("head_ref_count", "u8", 1, 1), ("flags", "u8", 1, 1), ("len", "u32", 4, 4),
          ("equivocator", "u16", 2, 2)]
_struct = _BLOCKS[_BLOCKS.index("pub(crate) struct BlockEntry<const AVAILABLE_UTXO_BYTES: usize> {"):]
_struct = _struct[:_struct.index("\n}")]
assert re.findall(r"^    (\w+):", _struct, re.M) == [f for f, *_ in FIELDS], _struct
assert "assert_eq!(core::mem::size_of::<BlockEntry<4>>(), 52);" in _BLOCKS and "assert_eq!(core::mem::size_of::<BlockEntry<32>>(), 80);" in _BLOCKS
E32, E4 = sum(f[2] for f in FIELDS), sum(f[3] for f in FIELDS)
assert (E32, E4) == (80, 52)
MAXB = 600
assert "const MAX_BLOCKS: usize = 600;" in "\n".join(show(ND, HEAD[ND], "src/main.rs"))


def layout_table():
    rows = "".join('<tr><td class="mono">%s</td><td class="mono">%s</td><td class="num">%d</td><td class="num%s">%d</td></tr>'
                   % (f, t, a, " chg" if a != b else "", b) for f, t, a, b in FIELDS)
    rows += '<tr class="tot"><td>entry (4-byte aligned; no padding needed)</td><td></td><td class="num">%d</td><td class="num chg">%d</td></tr>' % (E32, E4)
    rows += ('<tr class="tot"><td><code>BlockTable</code> at <code>MAX_BLOCKS</code> = %d</td><td></td><td class="num">%s</td><td class="num chg">%s</td></tr>'
             % (MAXB, nb(MAXB * E32), nb(MAXB * E4)))
    return ('<table class="fld lay"><thead><tr><th>field</th><th>type</th><th class="num">before (fixed 32 B)</th><th class="num">after (B = 4)</th></tr></thead>'
            '<tbody>%s</tbody></table>' % rows)


_SV = "\n".join(show(BC, HEAD[BC], "src/staged_validation.rs"))
_t1 = _SV[_SV.index("fn tier1_complex_tx("):]
_t1 = _t1[:_t1.index("\n}\n")]
ORDER_KEYS = ["AnchorSequenceNotBeforeBlock", "check_no_self_vote", "UtxoInputNotBeforeBlock", "MalformedPayload",
              "AmountOverflow", "ComplexWithoutOutput", "if input_seen == 0", "InputsLessThanOutputs"]
_pos = [_t1.index(k) for k in ORDER_KEYS]
assert _pos == sorted(_pos), ORDER_KEYS


# --------------------------------------------------------------------------- API, ACs, tests, mutants
API_ROWS = [
    ("<code>TransactionView::input_signing_preimage(&amp;self, buf: &amp;mut [u8]) -&gt; Option&lt;&amp;[u8]&gt;</code>", "new, public (chain-types)",
     "The DEC-196 input preimage into a caller buffer; <code>None</code> for a non-complex transaction, unframed inputs or a short buffer.", "Story 7.1 (DEC-331)"),
    ("<code>ComplexTransaction::set_input_signature(&amp;mut self, index: u8, signature: &amp;[u8; SIGNATURE_SIZE]) -&gt; Result&lt;&amp;mut Self, BlockError&gt;</code>",
     "new, public (chain-types)", "Fills input <code>index</code>&#x2019;s signature of a finished transaction; a missing input is an error.", "Story 7.1 (DEC-331)"),
    ("<code>Blockchain&lt;.., MAX_BRANCH_COUNT, AVAILABLE_UTXO_BYTES&gt;</code>", "generic renamed + re-meant",
     "Was <code>MAX_BLOCK_UTXO_OUTPUT</code> (an output count, read nowhere); now the bitfield in <b>bytes</b>. Callers pass 4.", "Story 7.1 (DEC-318)"),
    ("<code>Blockchain::BUILD_LIMITS.utxo_unspent_bits</code>", "value changed", "<code>AVAILABLE_UTXO_BYTES &#xD7; 8</code>: 256 &#x2192; 32 in production.", "Story 7.1 (DEC-318)"),
    ("configuration ID 4 <code>max_block_utxo_output</code>", "default changed", "255 &#x2192; 32; the wire identifier keeps its name.", "Story 7.1 (DEC-318)"),
    ("<code>verify_input_signature(&amp;self, tx, signature, key) -&gt; bool</code>", "new, <code>pub(crate)</code>",
     "One input signature against a resolved key, in its own frame.", "built; reused by 7.3 (intake), 7.4 (mempool skip)"),
    ("<code>resolve_utxo(..) -&gt; Result&lt;Option&lt;(u32, [u8; PUBLIC_KEY_SIZE])&gt;, UtxoSpendError&gt;</code>", "renamed, <code>pub(crate)</code>",
     "Was <code>resolve_and_spend_utxo</code> (<code>&amp;mut self</code>); now resolves only.", "built; reused by 7.3"),
    ("<code>complex_has_output(cx) -&gt; bool</code>", "new, <code>pub(crate)</code>", "The DEC-308 predicate.", "built; reused by 7.3"),
    ("<code>tail_obligation(&amp;self, dropped) -&gt; Result&lt;TailObligation, TailUnreadable&gt;</code>", "new, <code>pub(super)</code>",
     "The FR48 / FR51 classification with DEC-330&#x2019;s read.", "built; 8.3 / 9.5 reuse it on the creator side"),
    ("<code>ValidationReason::InputSignatureInvalid</code>, <code>Tier1Failure::ComplexWithoutOutput</code>", "new variants, crate-private",
     "Evidence reason of the step; Tier-1 failure (the caller sees <code>RejectReason::InvalidEvidence</code>).", "Story 7.1"),
]
AC_ROWS = [
    ("AC1", "The input preimage lives in chain-types (DEC-331)",
     "A view method writing the whole transaction with every input signature zeroed, <code>None</code> on a short buffer; a builder <code>set_input_signature</code>; a round trip per scheme; per-scheme size docs.",
     "chain-types <code>input_signing_preimage</code>, <code>input_layout</code>, <code>set_input_signature</code>; the three view docs",
     "the four chain-types tests (tests table); 109 chain-types tests pass"),
    ("AC2", "Every input signature verified in the shared step",
     "UTXO input against the referenced output&#x2019;s address; balance input against the initializer&#x2019;s key (node #0: the anchor); bit 6 skips only the "
     "verification; an unseeded initializer in an incomplete pass and a below-anchor input are trusted; exact evidence; never at Tier 2.",
     "blockchain <code>apply_complex</code>, <code>verify_balance_input</code>, <code>verify_input_signature</code>; <code>InputSignatureInvalid</code>",
     "Ready: <code>input_signatures_are_verified_on_the_ready_extension</code>; FR3: <code>the_fr3_pass_verifies_input_signatures</code>; switch replay (and "
     "admitted at Tier 2): <code>a_side_blocks_input_signature_is_verified_at_the_switch_replay</code>; bit 6: <code>accepted_signatures_skip_input_verification_only</code>; "
     "below anchor: <code>a_trusted_below_anchor_input_needs_no_key</code>; unseeded initializer: <code>an_unseeded_balance_initializer_is_trusted_in_an_incomplete_pass</code>"),
    ("AC3", "Resolve, verify, then spend (DEC-332)",
     "The bit cleared only after the verification; a failure leaves nothing applied; the resolver usable without spending; the verifier in its own frame, the "
     "preimage rebuilt per input; no new block read.",
     "<code>resolve_utxo</code> (no spend), <code>apply_complex</code>, <code>verify_input_signature</code> <code>#[inline(never)]</code>",
     "<code>a_failed_input_signature_leaves_nothing_applied</code> (figure 2); mutant M3 (spend before verify) killed; probe <code>receive_block</code> "
     "+272 / &#x2212;64 / &#x2212;40&#xA0;B"),
    ("AC4", "A complex transaction needs an output (DEC-308)",
     "A crate-private Tier-1 failure after <code>AmountOverflow</code>, with or without inputs; a <code>pub(crate)</code> predicate; zero-output fixtures gain an output.",
     "<code>staged_validation</code> <code>ComplexWithoutOutput</code>, <code>complex_has_output</code>, <code>tier1_complex_tx</code>",
     "<code>tier1_rejects_a_complex_transaction_without_output</code> (worked example 2); <code>spend_verdict</code> and <code>utxo_value_overflow_is_invalid</code> "
     "gain a 0-amount output; mutant M5 killed"),
    ("AC4b", "The FR51 obligation reads the dropping block (DEC-330)",
     "An obligation only when an unspent output exceeds the custodian fee; no set bit, no read; one classification for every caller; a new read keeps "
     "<code>IntegrityFailure</code> apart and stays local.",
     "<code>tail_obligation</code>, <code>dropping_block_carries_output_above</code>, <code>carries_output_above</code>; callers in <code>forward.rs</code>, "
     "<code>acquisition.rs</code>, <code>support.rs</code>",
     "the <code>utxo.rs</code> classification tests, an <code>IntegrityFailure</code> read and an unparseable block (figure 3); end to end on a W6 founder, Ready and "
     "the FR3 pass: <code>a_tail_whose_outputs_are_all_at_most_the_fee_drops_without_a_carry_forward</code>; mutants M6, M7 killed. The switch replay has no separate "
     "fixture: it judges through the same <code>judge_head_extension</code>. The fee&#x2019;s pre-state binding and the rule-5 skip are deferred to Story 7.2."),
    ("AC5", "The bitfield sized in bytes by a const generic (DEC-318)",
     "<code>BlockEntry&lt;B&gt;</code>, <code>BlockTable&lt;MAX_BLOCKS, B&gt;</code>; the capacity as an associated const with compile-time asserts; 52&#xA0;B entries; "
     "callers at 4; configuration default 32; Miri <code>init_</code>.",
     "<code>blocks.rs</code>, <code>api/mod.rs</code>, <code>chain_config.rs</code>, <code>genesis.rs</code>, the mechanical threading; configuration; node, probe, runtime",
     "<code>block_entry_size_is_within_budget</code> (52 / 80); <code>utxo_out_of_bounds_index_is_unavailable</code> (index B&#xB7;8); the configuration "
     "default tests; footprint &#x2212;16&#xA0;800&#xA0;B static RAM on every scheme"),
    ("AC6", "The fixtures sign with real keys",
     "A signing helper; outputs pay real keys; negative tests (foreign key per input kind, a lifted signature, a zeroed one) on Ready, FR3 and a switch replay; "
     "positive tests (below anchor, zero verifications under bit 6).",
     "<code>fixtures.rs</code> <code>utxo_tx_signed</code>, <code>sign_inputs</code>; outputs pay <code>pubkey([1u8])</code>",
     "the full matrix after the review: foreign key per input kind at Ready, FR3 and the switch replay; lifted and zeroed signatures at Ready and FR3; "
     "<code>the_bit_six_skip_still_resolves_and_spends</code>; the unseeded initializer"),
    ("AC7", "FR34 projection audit",
     "The six projections checked against the code; stale module docs fixed.", "<code>node_info.rs</code> module doc (sizes per scheme, the scope paragraph); <code>blocks.rs</code> (31.2&#xA0;KB)",
     "verification only: the six outcomes are recorded in the story&#x2019;s Completion Notes"),
    ("AC8", "Measurements", "Before / after per scheme in the same path; all three schemes pass the gate.",
     "<code>story-7-1-review.base.footprint.json</code>, <code>story-7-1-review.footprint.json</code>",
     "the footprint panel: margins 3&#xA0;649 / 4&#xA0;499 / 2&#xA0;857 &#x2192; 20&#xA0;469 / 21&#xA0;309 / 19&#xA0;677&#xA0;B"),
    ("AC9", "Knowledge base", "Register rows DEC-330..335 and amendments; PRD, algorithms, operating model.",
     "moonblokz-info PR #94 (<code>epic-7-reconciliation</code>), seven Story 7.1 commits (two from the review, two stale 6.13 cells)", "listed under Tests and knowledge base"),
    ("AC10", "Gates", "Tests, clippy, Miri, dependency graph, fmt, builds, footprint per scheme.", "every touched repository",
     "post-review: blockchain 580 &#x2192; 596 on all three schemes, clippy 0; chain-types 109; mutation pass 7 / 7 killed (dev run, before the review)"),
]

TEST_DESC = {
    (CT, "the_input_preimage_is_the_whole_transaction_with_every_input_signature_zeroed"):
        ("Sign a UTXO + balance transaction with keys 1 and 2: the view's preimage equals the unsigned bytes; each signature verifies against its own key only.", "AC1"),
    (CT, "every_input_signature_commits_to_the_vote_and_the_outputs"):
        ("Flip one vote byte, or the last output byte, after signing: neither input verifies.", "AC1"),
    (CT, "the_input_preimage_refuses_a_short_buffer_and_a_non_complex_transaction"):
        ("An 8-byte buffer and a node transfer give None; a zero-input transaction's preimage is its bytes.", "AC1"),
    (CT, "set_input_signature_refuses_a_missing_input"):
        ("Input 2 of a two-input transaction is an error; input 1 is filled.", "AC1"),
    (BC, "tier1_rejects_a_complex_transaction_without_output"):
        ("With inputs and no output, and the empty 7-byte transaction: ComplexWithoutOutput; an overflowing one still AmountOverflow; one 0-amount output passes.", "AC4"),
    (BC, "the_tail_obligation_owes_a_carry_forward_only_above_the_custodian_fee"):
        ("Outputs [1,1] owe nothing, [1,2] and [60,40] owe a carry-forward (fee 1); the RAM pre-filter says Utxo for all three; a plain extension's binding is Advance / Invalid accordingly (review patch).", "AC4b"),
    (BC, "an_unparseable_dropping_block_owes_an_unknown_obligation"):
        ("The amount reader over a block without a transaction list answers None (unknown), never 'no obligation' (review patch).", "AC4b"),
    (BC, "an_integrity_failure_on_the_dropping_block_is_local"):
        ("A dropping block with a set bit whose read is IntegrityFailure: tail_obligation is Err(TailUnreadable) (review patch).", "AC4b"),
    (BC, "an_unseeded_balance_initializer_is_trusted_in_an_incomplete_pass"):
        ("Node 0 unseeded by the harness: its balance input, signed by a foreign key, passes the incomplete FR3 pass (review patch).", "AC2, AC6"),
    (BC, "the_fr3_pass_refuses_lifted_and_zeroed_input_signatures"):
        ("FR3 pass: a signature lifted onto a different vote and a zeroed signature are each InputSignatureInvalid (review patch).", "AC6"),
    (BC, "the_bit_six_skip_still_resolves_and_spends"):
        ("Re-deriving an accepted spend after undoing it: 0 verifications, and the referenced bit is cleared again (review patch).", "AC2 (DEC-334)"),
    (BC, "a_tail_whose_outputs_are_all_at_most_the_fee_drops_without_a_carry_forward"):
        ("W6 founder, mint at #3 dropped by a plain #9: outputs [1,1] accepted in Ready and in the FR3 pass; [1,2] refused at intake and TailDropUnpreserved in the pass (review decision: built).", "AC4b"),
    (BC, "a_spent_output_above_the_fee_no_longer_owes_a_carry_forward"):
        ("Outputs [1,50] with 50 spent at #102: no obligation.", "AC4b"),
    (BC, "the_tail_obligation_reads_only_with_a_set_bit_and_a_failed_read_is_local"):
        ("No set bit: None with zero reads; a set bit: one read, Utxo; a failed read: Err(TailUnreadable).", "AC4b"),
    (BC, "the_fr3_pass_verifies_input_signatures"):
        ("FR3 pass: a foreign-key UTXO input and a foreign-key balance input are each InputSignatureInvalid.", "AC2, AC6"),
    (BC, "a_trusted_below_anchor_input_needs_no_key"):
        ("Two inputs below a window-anchored candidate's anchor, signed by a foreign key: the pass accepts and credits node 2 with 70.", "AC2 (DEC-333)"),
    (BC, "input_signatures_are_verified_on_the_ready_extension"):
        ("Ready intake refuses a foreign key on each input kind, signatures lifted onto a different vote, and a zeroed signature; the correctly signed block is accepted.", "AC2, AC6"),
    (BC, "a_failed_input_signature_leaves_nothing_applied"):
        ("Input 0 verifies and is spent, input 1 fails: InputSignatureInvalid, bit (3,0) set again, every projection equal to a replica's.", "AC3"),
    (BC, "accepted_signatures_skip_input_verification_only"):
        ("Deriving the mint again: 0 input verifications with bit 6 set, 1 without.", "AC2 (DEC-334)"),
    (BC, "a_side_blocks_input_signature_is_verified_at_the_switch_replay"):
        ("A foreign-key side block, once with a UTXO input and once with a balance input (review patch), is stored at Tier 2; the switch replay refuses and deletes it and restores the old head.", "AC2, AC6"),
}
MUTANTS = [
    ("M1", "The UTXO-input verification turned off", "every input is checked (AC2)"),
    ("M2", "The balance-input verification turned off", "every input is checked (AC2)"),
    ("M3", "The UTXO bit cleared before the verification", "resolve, verify, then spend (AC3)"),
    ("M4", "The bit-6 skip ignored (always verify)", "the accepted-signature skip (DEC-334)"),
    ("M5", "The no-output Tier-1 check removed", "an output is required (DEC-308)"),
    ("M6", "The tail obligation ignores the amounts (any set bit owes)", "the obligation reads the block (DEC-330)"),
    ("M7", "The fee comparison <code>&gt;</code> made <code>&gt;=</code>", "an output equal to the fee owes nothing (DEC-330)"),
]


AC_SHORT = {"AC1": "one input preimage", "AC2": "every input verified", "AC3": "resolve, verify, spend",
            "AC4": "an output is required", "AC4b": "tail obligation reads the block", "AC6": "real-key fixtures"}


FINDINGS = [
    ("D1", "warn", "deferred", "The custodian fee is read unbound, with no rule-5 skip",
     "AC4b asks that the fee be the carrying head&#x2019;s pre-state value and that a computed fee whose chain-info read declines skips the binding check; "
     "<code>tail_obligation</code> reads <code>active_configuration().custodian_fee()</code> from the held configuration and falls through.",
     "Project Lead: deferred to Story 7.2, which builds the DEC-305 pre-state source; the default fee is a literal, so nothing diverges today. "
     "DEC-330&#x2019;s register status and I-30 say so (KB <code>b25097e</code>)."),
    ("D2", "warn", "fixed", "AC4b&#x2019;s end-to-end fee-equal tests were not built",
     "Only <code>tail_obligation</code> was unit-tested (no W-long UTXO fixture existed).",
     "Project Lead: build now. <code>a_tail_whose_outputs_are_all_at_most_the_fee_drops_without_a_carry_forward</code> (W6 founder) in Ready and the FR3 pass; the "
     "switch replay goes through the same <code>judge_head_extension</code> and has no separate fixture."),
    ("P1", "risk", "fixed", "A dropping block with set bits whose transactions do not parse was &#x201C;no obligation&#x201D;",
     "<code>carries_output_above</code> returned <code>false</code> when <code>view.transactions()</code> is <code>None</code>: storage and RAM disagree, which must be local.",
     "It returns <code>Option&lt;bool&gt;</code>; the caller maps <code>None</code> to <code>TailUnreadable</code>; <code>an_unparseable_dropping_block_owes_an_unknown_obligation</code>."),
    ("P2", "info", "fixed", "<code>classify_tail_drop</code>&#x2019;s doc still said a set bit needs no read", "",
     "The doc names it the RAM pre-filter and points to <code>tail_obligation</code>."),
    ("P3", "warn", "fixed", "No <code>IntegrityFailure</code> test on the dropping block&#x2019;s read", "",
     "<code>an_integrity_failure_on_the_dropping_block_is_local</code>."),
    ("P4", "warn", "fixed", "The above-fee case asserted only <code>Utxo</code>, not the binding", "",
     "The classification test now asserts a plain extension is <code>TailBinding::Invalid</code> when owed, <code>Advance</code> otherwise."),
    ("P5", "warn", "fixed", "No test that an unseeded balance initializer is trusted in an incomplete pass", "",
     "<code>an_unseeded_balance_initializer_is_trusted_in_an_incomplete_pass</code>."),
    ("P6", "warn", "fixed", "The negative matrix was partial", "The FR3 pass lacked the lifted and zeroed signatures, the switch replay the foreign balance key.",
     "<code>the_fr3_pass_refuses_lifted_and_zeroed_input_signatures</code>; the switch test loops over both input kinds."),
    ("P7", "warn", "fixed", "The bit-6 skip test had no UTXO input", "&#x201C;Resolution and the spend still run under the skip&#x201D; was not shown.",
     "<code>the_bit_six_skip_still_resolves_and_spends</code>."),
    ("P8", "info", "fixed", "Architecture &#xA7;6.2 / &#xA7;7.1 / &#xA7;7.2 still showed the 80&#xA0;B entry", "",
     "Measured figures in architecture and system constraints &#xA7;3.1 (KB <code>97b6934</code>)."),
    ("P9", "info", "fixed", "<code>undo_committed_block</code> computed the bitfield width inline", "",
     "It reads <code>Self::UTXO_BITFIELD_WIDTH</code>."),
    ("P10", "info", "fixed", "<code>set_input_signature</code> read the input count at <code>data[5]</code>", "The preimage reads it at <code>TX_HEADER_SIZE</code>.",
     "The constant (chain-types <code>d72c2fa</code>)."),
    ("P11", "info", "fixed", "The record overclaimed", "Tasks 4b.2 / 4b.3 ticked; DEC-330&#x2019;s status said built.",
     "Story record and register status corrected."),
    ("W1", "info", "deferred", "A discarded <code>let _ = classify_tail_drop(..)</code> in the ready-entry window bookkeeping", "", "Pre-existing (since 9.1)."),
    ("W2", "info", "deferred", "A signed balance-input complex transaction can be included again in a later block", "",
     "Pre-existing: the window duplicate check (I-22), owned by Story 7.3 (DEC-307)."),
]
DISMISSED = ("20 dismissed (the story file records the count, not the list; the categories, as summarised by the review run): no complex transaction can "
             "occur in block #0; the stored-length fallback in <code>dropping_block_carries_output_above</code> is the pattern <code>view_retained</code> shares; "
             "ratified decisions re-argued (D3&#x2019;s per-input preimage rebuild, D4&#x2019;s trusted below-anchor signature, DEC-318&#x2019;s default 32); the "
             "thread-local verification counter is not flaky; the stack cost was measured (the footprint panel).")


def findings_html():
    return "".join('<article class="finding %s"><header><span class="fid">%s</span><h4>%s</h4><span class="state %s">%s</span>'
                   '</header>%s<p class="res"><span class="lab">Resolution</span>%s</p></article>'
                   % (sev, fid, title, st, st, ("<p>%s</p>" % what) if what else "", res)
                   for fid, sev, st, title, what, res in FINDINGS)


def test_rows():
    out = []
    files = [(CT, p) for _, _, p in SRC[CT]] + [(BC, p) for _, _, p in SRC[BC]]
    for repo, path in files:
        old = tests_of(show(repo, BASE[repo], path))
        for name in tests_of(show(repo, HEAD[repo], path)):
            if name in old:
                continue
            d, ac = TEST_DESC[(repo, name)]
            ac = "; ".join(AC_SHORT[x.split(" ")[0]] + " (" + x + ")" for x in ac.split(", "))
            out.append('<tr><td class="mono">%s</td><td class="mono">%s %s</td><td>%s</td><td>%s</td></tr>'
                       % (name, SHORTN[repo], path.replace("src/", ""), esc(d), ac))
    assert len(out) == len(TEST_DESC), len(out)
    return "".join(out)


def ns(repo, path):
    a, d = next((x, y) for x, y, p in NS[repo] if p == path)
    return "+%d &#x2212;%d" % (a, d)


FILES = [
    ("f-ct", CT, "src/transaction.rs", "chain-types src/transaction.rs", "The DEC-196 input preimage and the builder&#x2019;s signature setter."),
    ("f-step", BC, "src/api/step.rs", "blockchain src/api/step.rs", "The per-block step: input signatures, resolve &#x2192; verify &#x2192; spend."),
    ("f-mod", BC, "src/api/mod.rs", "blockchain src/api/mod.rs", "The new evidence reason; the generic and its capacity const."),
    ("f-sv", BC, "src/staged_validation.rs", "blockchain src/staged_validation.rs", "Tier 1: a complex transaction needs an output."),
    ("f-win", BC, "src/api/window.rs", "blockchain src/api/window.rs", "The tail obligation reads the dropping block."),
    ("f-au", BC, "src/available_utxo.rs", "blockchain src/available_utxo.rs", "The amount predicate over the block&#x2019;s unspent outputs."),
    ("f-fwd", BC, "src/api/forward.rs", "blockchain src/api/forward.rs", "Caller: the Ready head extension."),
    ("f-acq", BC, "src/api/acquisition.rs", "blockchain src/api/acquisition.rs", "Caller: the FR3 pass."),
    ("f-sup", BC, "src/api/support.rs", "blockchain src/api/support.rs", "Caller: FR12 support eligibility."),
    ("f-blk", BC, "src/blocks.rs", "blockchain src/blocks.rs", "The block table, generic over the bitfield bytes."),
    ("f-sw", BC, "src/api/switch.rs", "blockchain src/api/switch.rs", "The undo&#x2019;s bit check reads the width const."),
    ("f-sc", BC, "src/snake_chain.rs", "blockchain src/snake_chain.rs", "The RAM classification, now documented as the pre-filter."),
    ("f-cc", BC, "src/api/chain_config.rs", "blockchain src/api/chain_config.rs", "The fallback UTXO-output cap."),
    ("f-gen", BC, "src/api/genesis.rs", "blockchain src/api/genesis.rs", "The build limits stated to the configuration module."),
    ("f-fact", BC, "src/api/fact.rs", "blockchain src/api/fact.rs + the mechanical threading", "One representative of the generic threading; the rest tabulated."),
    ("f-cfg", CF, "src/lib.rs", "configuration src/lib.rs", "ID 4&#x2019;s default."),
    ("f-enc", CF, "tools/config-encoder/src/lib.rs", "configuration tools/config-encoder/src/lib.rs", "The encoder&#x2019;s reference build."),
    ("f-nd", ND, "src/main.rs", "node-rp2040 src/main.rs", "The board&#x2019;s byte count."),
    ("f-probe", ND, "tools/footprint/probe/src/main.rs", "node-rp2040 tools/footprint/probe/src/main.rs", "The probe in step."),
]
MECH = [
    (BC, "src/api/admission.rs", "<code>impl</code> header"), (BC, "src/api/calls.rs", "<code>impl</code> header"),
    (BC, "src/api/evidence.rs", "<code>impl</code> header"), (BC, "src/api/restart.rs", "<code>impl</code> header"),
    (BC, "src/api/proposer.rs", "<code>impl</code> header; the <code>credit_drop</code> turbofish; its doc names <code>tail_obligation</code>"),
    (BC, "src/chain_heads.rs", "13 <code>&amp;BlockTable</code> signatures gain <code>B</code>"),
    (BC, "src/intake.rs", "<code>classify_block</code>&#x2019;s generics; its test chain at 4"),
    (BC, "src/node_info.rs", "module doc only: sizes per scheme at the profiles; the FR34 scope paragraph (AC7)"),
    (RT, "src/lib.rs", "<code>run</code>, <code>restore</code>, <code>tick</code>, <code>found_chain</code> generics renamed"),
]
COVERED = {(r, p) for _, r, p, _, _ in FILES} | {(r, p) for r, p, _ in MECH}
for repo in REPOS:
    for _, _, p in SRC[repo]:
        assert (repo, p) in COVERED or "/tests/" in p or p.endswith("tests.rs"), p
for r, p, _ in MECH:
    assert any(q == p for _, _, q in SRC[r]), p


def files_html():
    out = []
    for fid, repo, path, title, role in FILES:
        body = file_cards(repo, path)
        if fid == "f-fact":
            rows = "".join('<tr><td>%s</td><td class="mono">%s</td><td class="num">%s</td><td>%s</td></tr>' % (SHORTN[r], p, ns(r, p), w) for r, p, w in MECH)
            body += ('<div class="scroll"><table><thead><tr><th>Repo</th><th>File</th><th class="num">Lines</th><th>What changed</th></tr></thead>'
                     '<tbody>%s</tbody></table></div>' % rows)
        out.append('<section class="filesec" id="%s"><div class="fh"><h3>%s</h3><span class="badge">%s</span><p>%s</p></div>%s</section>'
                   % (fid, title, ns(repo, path), role, body))
    return "".join(out)


TESTFILE_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (SHORTN[r], p, a, d)
                        for r in REPOS for a, d, p in SRC[r] if "/tests/" in p or p.endswith("tests.rs"))
KB_ROWS = "".join('<tr><td>#94</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (p, a, d) for a, d, p in NS_KB)
COMMIT_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td>%s</td></tr>' % (r, h, esc(s)) for r, (h, s) in COMMITS + KB_COMMITS)
MUT_ROWS = "".join('<tr><td class="mono">%s</td><td>%s</td><td>%s</td><td class="ok">killed</td></tr>' % m for m in MUTANTS)
SIDE_FILES = "".join('<li><a href="#%s">%s</a></li>' % (fid, t.replace(" + the mechanical threading", " + mechanical")) for fid, _, _, t, _ in FILES)
RANGES = " &#xB7; ".join("%s %s &#x2192; %s (PR %s)" % (SHORTN[r], BASE[r], HEAD[r], PR[r]) for r in REPOS)
seg = lambda k: 100.0 * B[k] / B["tot"]

# --------------------------------------------------------------------------- implemented algorithms (written from the code)
_STEP = "\n".join(show(BC, HEAD[BC], "src/api/step.rs"))
_ac = _STEP[_STEP.index("    fn apply_complex("):]
_ac = _ac[:_ac.index("\n    }\n")]
_ord = ["!self.node_info.is_seeded(binit)", "UnseededActor", "check_node_id_in_range(binit)", "self.check_vote_target(vote)",
        "InsufficientBalance", "self.verify_balance_input(tx, bi.signature(), binit)", "self.node_info.debit(binit, bi.amount())",
        ".resolve_utxo(", "if let Some((ref_idx, address)) = resolved", "self.verify_input_signature(tx, ui.signature(), &address)",
        ".set_utxo_available(ref_idx, ui.output_index() as usize, false)", "applied.0 += 1", "TooManyUtxoOutputs", "BalanceOverflow",
        "in_sum.saturating_sub(out_sum)"]
assert [_ac.index(k) for k in _ord] == sorted(_ac.index(k) for k in _ord), "apply_complex order"
_rs = _STEP[_STEP.index("    pub(crate) fn resolve_utxo("):]
_rs = _rs[:_rs.index("\n    }\n")]
_ord = ["self.locate_utxo_source(", "None if trust_below_anchor => return Ok(None)", "UtxoUnresolvable", "self.blocks.utxo_available(ref_idx, bit) != Some(true)",
        ".utxo_output_of(ref_idx, output_index)?", "amount != declared_amount", "Ok(Some((ref_idx, address)))"]
assert [_rs.index(k) for k in _ord] == sorted(_rs.index(k) for k in _ord), "resolve_utxo order"
_ls = _STEP[_STEP.index("    pub(super) fn locate_utxo_source("):]
_ls = _ls[:_ls.index("\n    }\n")]
_ord = ["block_sequence >= consuming_seq", "consuming_seq - block_sequence > w", "self.ancestor_at(parent_idx, block_sequence)"]
assert [_ls.index(k) for k in _ord] == sorted(_ls.index(k) for k in _ord), "locate order"
_CTX = "\n".join(show(CT, HEAD[CT], "src/transaction.rs"))
_pre = _CTX[_CTX.index("    pub fn input_signing_preimage<'b>("):]
_pre = _pre[:_pre.index("\n    }\n")]
_ord = ["self.tx_type() != TX_TYPE_COMPLEX", "buf.get_mut(..self.data.len())?", "out.copy_from_slice(self.data)", "let mut offset = TX_HEADER_SIZE + 2",
        "for _ in 0..out[TX_HEADER_SIZE]", "input_layout(out, offset)?", ".fill(0)", "offset += size", "Some(out)"]
assert [_pre.index(k) for k in _ord] == sorted(_pre.index(k) for k in _ord), "preimage order"
_WIN = "\n".join(show(BC, HEAD[BC], "src/api/window.rs"))
_to = _WIN[_WIN.index("    pub(super) fn tail_obligation("):]
_to = _to[:_to.index("\n    /// The [`TailStep`]")]
_ord = ["classify_tail_drop(&self.blocks, &self.node_info, dropped)?", "obligation != TailObligation::Utxo", ".active_configuration()",
        ".ok_or(TailUnreadable)?", ".custodian_fee()", "self.dropping_block_carries_output_above(dropped, fee)?",
        "let mut buf = [0u8; MAX_BLOCK_SIZE];", "match self.read_retained(idx, &mut buf) {", "Ok(view) => view.ok_or(TailUnreadable)?,",
        "Err(StorageError::IntegrityFailure) => return Err(TailUnreadable)", "        carries_output_above(\n", ".ok_or(TailUnreadable)\n"]
assert [_to.index(k) for k in _ord] == sorted(_to.index(k) for k in _ord), "tail_obligation order"
_SC = "\n".join(show(BC, HEAD[BC], "src/snake_chain.rs"))
_ct = _SC[_SC.index("pub(crate) fn classify_tail_drop<"):]
_ct = _ct[:_ct.index("\n}\n")]
_ord = ["blocks.get(tail_idx).ok_or(TailUnreadable)?", "PAYLOAD_TYPE_CHAIN_CONFIG", "is_seed_source(tail_idx)", "has_available_utxo(tail_idx) == Some(true)",
        "Ok(TailObligation::None)"]
assert [_ct.index(k) for k in _ord] == sorted(_ct.index(k) for k in _ord), "classify order"
_AU = "\n".join(show(BC, HEAD[BC], "src/available_utxo.rs"))
for _k in ("view.transactions()?", ".filter_map(|tx| tx.as_complex())", ".filter_map(|output| output.as_utxo())", ".enumerate()",
           ".any(|(i, utxo)| available(i) && utxo.amount() > fee)"):
    assert _k in _AU, _k


def lk(title):
    return '<a href="#%s">card</a>' % cid(title)


def fn(x):
    return ' <span class="fn">%s</span>' % x


MK = {"m": "matches", "d": "differs", "e": "elsewhere"}


def spec(head, items):
    return ('<div class="spec"><span class="sh">%s</span><ul>%s</ul></div>'
            % (head, "".join('<li><span class="mk %s">%s</span>%s</li>' % (k, MK[k], t) for k, t in items)))


ALGOS = [
    ("A", "Complex-transaction input verification, per input in byte order", ["apply_complex", "resolve_utxo", "verify_input_signature"],
     '''<ol>
      <li><b>Balance input</b> (initializer <i>n</i>, amount <i>a</i>):<ol>
        <li>complete projection and <i>n</i> unseeded &#x2192; <code>UnseededActor</code>; a roster-bounded pass checks <i>n</i> in range.''' + fn("check_node_id_in_range") + '''</li>
        <li>only if <i>n</i> is seeded: the vote target in range; balance(<i>n</i>) &#x2265; <i>a</i> else <code>InsufficientBalance</code>.</li>
        <li>unless bit 6 (signatures accepted): key = node 0 &#x2192; <code>node_zero_public_key</code>, else the registered key, none &#x2192; fail;
          verify over the preimage of procedure B else <code>InputSignatureInvalid</code>.''' + fn("verify_balance_input") + '''</li>
        <li>debit <i>a</i> from <i>n</i>. An unseeded <i>n</i> in an incomplete pass skips 2&#x2013;4: trusted.</li></ol></li>
      <li><b>UTXO input</b> (block_sequence <i>b</i>, index <i>i</i>, amount <i>a</i>) in the consuming block <i>s</i>:<ol>
        <li><i>b</i> &#x2265; <i>s</i> &#x2192; <code>UtxoUnresolvable</code>; <i>s</i> &#x2212; <i>b</i> &gt; W &#x2192; <code>UtxoUnresolvable</code>.''' + fn("locate_utxo_source") + '''</li>
        <li>walk <code>parent_ref</code> in RAM to the ancestor at <i>b</i>; reaching the anchor first &#x2192; <code>Ok(None)</code> in a window-anchored pass
          (trusted: amount and signature; skip c&#x2013;f), else <code>UtxoUnresolvable</code>.''' + fn("ancestor_at") + '''</li>
        <li>bit <i>i</i> of that block &#x2260; 1 &#x2192; <code>UtxoUnavailable</code>.</li>
        <li>one read of that block (its own 2&#xA0;KB frame): output <i>i</i>&#x2019;s (address, amount); a failed read or a missing output &#x2192;
          <code>StorageRead</code> (local); amount &#x2260; <i>a</i> &#x2192; <code>UtxoAmountMismatch</code>. Before, the address was read and discarded; now it is returned with the slot.''' + fn("utxo_output_of") + '''</li>
        <li>unless bit 6: verify against the address over the same preimage else <code>InputSignatureInvalid</code>.</li>
        <li>clear bit <i>i</i>: the spend, only now (before, the resolver cleared it at the end of 2d).</li></ol></li>
      <li>The input counts as applied (<code>applied.0 += 1</code>); next input.</li>
      <li>Outputs: the UTXO-output cap (<code>TooManyUtxoOutputs</code>), balance credits (<code>BalanceOverflow</code>); fee = &#x3A3;in &#x2212; &#x3A3;out when there are inputs.</li>
      <li>Any <code>Err</code>: <code>apply_transaction</code> calls <code>invert_complex</code> on the applied prefix (bits set again, debits credited back).</li>
    </ol>
    <span class="bd">Bounds: &#x2264; 255 inputs (a <code>u8</code> count); one block read per resolved UTXO input; one signature verification per input
      unless bit 6; one preimage buffer of <code>MAX_TRANSACTION_SIZE</code> (__MAXTX__&#xA0;B) live at a time, rebuilt per input.</span>''',
     spec("PRD FR6 (complex transaction) and DEC-196 / DEC-332", [
         ("d", "&#x201C;inside the consuming block&#x2019;s own window, <code>s &#x2212; W + 1 &#x2264; block_sequence &lt; s</code>&#x201D; &#x2014; the code allows "
               "<code>s &#x2212; b = W</code>; owned by Story 7.3 (step 2a)."),
         ("m", "&#x201C;the corresponding bit &#x2026; is 1 (the output exists and is unspent)&#x201D; (2c)."),
         ("m", "&#x201C;every input signature is valid &#x2026; a UTXO input with the key named by the referenced output&#x2019;s address, a balance input with "
               "its <code>initializer</code>&#x2019;s key&#x201D; (1c, 2e)."),
         ("m", "DEC-332: resolve &#x2192; verify &#x2192; spend; nothing applied on failure (2f, 5)."),
         ("e", "&#x201C;total inputs &#x2265; total outputs&#x201D; is Tier 1 (procedure D); the duplicate rule and the balance-input anchor window are "
               "outside this procedure (duplicate: Story 7.3)."),
     ])),
    ("B", "The input-signing preimage (chain-types)", ["input_signing_preimage", "input_layout"],
     '''<ol>
      <li>Not a complex transaction (type byte &#x2260; 3) &#x2192; <code>None</code>.</li>
      <li>The caller&#x2019;s buffer shorter than the transaction &#x2192; <code>None</code> (never a panic).</li>
      <li>Copy the whole transaction into the buffer.</li>
      <li>From offset 7 (type 1 + vote 4 + two counts), for each of <code>input_count</code> inputs: read the type byte &#x2192; size and signature offset
        (UTXO: 15&#xA0;+&#xA0;S, signature at +15; balance: 25&#xA0;+&#xA0;S, at +25); an unknown type or an input past the end &#x2192; <code>None</code>.''' + fn("input_layout") + '''</li>
      <li>Zero that input&#x2019;s <code>SIGNATURE_SIZE</code> bytes; advance by its size.</li>
      <li>Return the buffer slice of the transaction&#x2019;s length.</li>
    </ol>
    <span class="bd">Bounds: one pass over at most 255 inputs; the buffer is the caller&#x2019;s (<code>MAX_TRANSACTION_SIZE</code> always suffices).
      <code>set_input_signature</code> walks the same layout to write input <i>k</i>&#x2019;s signature.</span>''',
     spec("PRD FR6 / DEC-196 / DEC-331", [
         ("m", "&#x201C;the transaction&#x2019;s full serialized bytes &#x2014; type, <code>vote</code>, counts, every input and every output &#x2014; with every "
               "input&#x2019;s signature field set to zero&#x201D; (3&#x2013;5)."),
         ("m", "&#x201C;Nothing else is zeroed &#x2026; nothing is prepended&#x201D; (AC1)."),
         ("m", "One definition for signer and verifier (DEC-331): the verifier calls this method; tests sign through it."),
     ])),
    ("C", "The tail-drop obligation of the block an extension drops", ["tail_obligation", "dropping_block_carries_output_above", "carries_output_above"],
     '''<ol>
      <li>RAM pre-filter, first match wins: empty slot &#x2192; <code>TailUnreadable</code>; a chain-config block &#x2192; <code>ChainConfig</code>; some
        node&#x2019;s seed source &#x2192; <code>SeedSource</code>; any available bit set &#x2192; <code>Utxo</code>; else <code>None</code>.''' + fn("classify_tail_drop") + '''</li>
      <li>Not <code>Utxo</code> &#x2192; that answer, no read (before, <code>Utxo</code> was final too).</li>
      <li>fee = the held configuration&#x2019;s custodian fee (ID 23); no configuration held &#x2192; <code>TailUnreadable</code>.</li>
      <li>Read the dropping block once into its own 2&#xA0;KB buffer through <code>read_retained</code> (the error-keeping form of
        <code>view_retained</code>); <code>IntegrityFailure</code> (own arm) or any other error &#x2192; <code>TailUnreadable</code>.''' + fn("dropping_block_carries_output_above") + '''</li>
      <li>Parse at the entry&#x2019;s stored length (<code>BlockEntry.len</code> if 0 &lt; len &#x2264; <code>MAX_BLOCK_SIZE</code>, else the whole buffer);
        unparseable &#x2192; <code>TailUnreadable</code>.</li>
      <li>Walk the UTXO outputs of the block&#x2019;s complex transactions in stream order, <i>i</i> = 0, 1, &#x2026;: if bit <i>i</i> is set and amount
        &gt; fee &#x2192; <code>Utxo</code>; none &#x2192; <code>None</code>; no transaction list &#x2192; <code>TailUnreadable</code>.''' + fn("carries_output_above") + '''</li>
    </ol>
    <span class="bd">Bounds: zero reads without a set bit, one read otherwise; one pass over the block&#x2019;s outputs (at most 32 with a bit). The callers then
      apply <code>tail_drop_binding</code>: <code>Utxo</code> needs a zero-input complex transaction in the extension.</span>''',
     spec("PRD FR51 (KB #94, DEC-330)", [
         ("m", "&#x201C;an obligation exists when at least one of them has an amount above the custodian fee&#x201D; (6)."),
         ("m", "&#x201C;a block with no set bit has none without a read, and a block with a set bit is read once&#x201D; (1&#x2013;4)."),
         ("d", "&#x201C;the custodian fee resolved at the carrying head&#x2019;s pre-state&#x201D; &#x2014; the code reads the held configuration (step 3); "
               "deferred to Story 7.2."),
         ("m", "&#x201C;when every unspent output is at most the fee there is no obligation and the block drops with no carry-forward&#x201D; (6)."),
     ])),
    ("D", "Where Tier 1 refuses a complex transaction without an output", ["Tier1Failure::ComplexWithoutOutput + complex_has_output"],
     '''<ol>
      <li>Each input: a balance input&#x2019;s anchor before the block and no self-vote; a UTXO input&#x2019;s block before this one; an unknown kind &#x2192;
        <code>MalformedPayload</code>; sum the declared amounts.</li>
      <li>The input count matches the bytes.</li>
      <li>Each output: sum the amounts, count the UTXO outputs; an unknown kind &#x2192; <code>MalformedPayload</code>.</li>
      <li>The output count matches the bytes.</li>
      <li>Both sums fit <code>u64</code> else <code>AmountOverflow</code>.</li>
      <li><b>New:</b> no output &#x2192; <code>ComplexWithoutOutput</code>.''' + fn("complex_has_output") + '''</li>
      <li>Zero inputs (a carry-forward) &#x2192; accepted here, exempt from step 8.</li>
      <li>&#x3A3; inputs &#x2265; &#x3A3; outputs else <code>InputsLessThanOutputs</code>.</li>
    </ol>
    <span class="bd">Bytes only, no state; worked example 2 runs the test&#x2019;s blocks through it.</span>''',
     spec("DEC-308 and AC4", [
         ("m", "&#x201C;with or without inputs, the zero-input carry-forward included&#x201D; (6 before 7)."),
         ("m", "&#x201C;Place it <b>after</b> the <code>AmountOverflow</code> check&#x201D; (5 before 6)."),
     ])),
    ("E", "The build&#x2019;s UTXO capacity", ["BlockEntry<B> / BlockTable<MAX_BLOCKS, B>", "UTXO_BITFIELD_WIDTH and the generic", "BUILD_LIMITS.utxo_unspent_bits"],
     '''<ol>
      <li>The board picks <code>AVAILABLE_UTXO_BYTES</code> = B = 4 (node and probe); was <code>MAX_BLOCK_UTXO_OUTPUT</code> = 256, read nowhere.</li>
      <li><code>BlockEntry&lt;B&gt;.available_utxo: [u8; B]</code>; the entry is (48 + B) rounded up to 4 = 52&#xA0;B; 600 entries = 31&#xA0;200&#xA0;B (was a fixed 32&#xA0;B field: 80&#xA0;B, 48&#xA0;000&#xA0;B).</li>
      <li><code>UTXO_BITFIELD_WIDTH</code> = B &#xB7; 8 = 32, compiled only if B &#x2265; 1 and B &#xB7; 8 &#x2264; <code>u16::MAX</code> (was a module constant, 256).</li>
      <li><code>BUILD_LIMITS.utxo_unspent_bits</code> = 32 is stated to the configuration module (was 256).</li>
      <li>Chain acceptance: ID 4 <code>max_block_utxo_output</code> (default 32, was 255) must be &#x2264; 32 (was 256), else the chain is refused; before a configuration is
        held, Tier 1 caps a block&#x2019;s UTXO outputs at 32.''' + fn("check_build_limit, enforceable_max_utxo_outputs") + '''</li>
    </ol>''',
     spec("DEC-318", [
         ("m", "&#x201C;the byte count itself the generic, defaulting to 4&#xA0;B (32 outputs)&#x201D; (1&#x2013;3)."),
         ("m", "&#x201C;lowers the chain default of <code>max_block_utxo_output</code> (ID 4) from 255 to 32&#x201D; (5)."),
     ])),
]


STEP_MARKS = {   # per <li>, in source order; "" for a heading item. Against main (5a7d4d7 / 53f25ec / e723f76 / 7fd1c1b).
    "A": ["", "u", "u", "n", "u", "", "u", "u", "u", "c", "n", "c", "u", "u", "u"],
    "B": ["n"] * 6,
    "C": ["u", "c", "n", "n", "n", "n"],
    "D": ["u", "u", "u", "u", "u", "n", "u", "u"],
    "E": ["c"] * 5,
}
NM = {"n": "new", "c": "changed", "u": "unchanged"}


def mark_steps(k, steps):
    parts = steps.split("<li>")
    marks = STEP_MARKS[k]
    assert len(parts) - 1 == len(marks), (k, len(parts) - 1)
    return parts[0] + "".join("<li>" + ('<span class="nm %s">%s</span>' % (m, NM[m]) if m else "") + p for m, p in zip(marks, parts[1:]))


def algos_html():
    out = []
    for k, title, cards, steps, sp in ALGOS:
        steps = mark_steps(k, steps)
        links = " &#xB7; ".join('<a href="#%s">%s</a>' % (cid(t), esc(t.split(" ")[0].split(":")[0])) for t in cards)
        out.append('<div class="alg"><h4>%s. %s <span class="fn">&#x2192; %s</span></h4><div>%s</div>%s</div>'
                   % (k, title, links, steps.replace("__MAXTX__", " / ".join(nb(MAXTX[s]) for s in SCHEMES)), sp))
    return "".join(out)


# --------------------------------------------------------------------------- algorithmic changes nobody decided (read from the code at the branch heads)
# Each claim below is asserted against the source where it names code.
_ACQ = "\n".join(show(BC, HEAD[BC], "src/api/acquisition.rs"))
for _k in ("match self.tail_obligation(*dropped) {", "result = Err(ProcessingError::MissingBlock);",
           "let repair_index = matches!(err, ProcessingError::MissingBlock);", "self.unlink_dangling_parents();"):
    assert _k in _ACQ, _k
_MOD = "\n".join(show(BC, HEAD[BC], "src/api/mod.rs"))
assert "self.read_retained(idx, buf).ok().flatten()" in _MOD.split("fn view_retained")[1][:300]     # one copy of the read rule (37b56e4)
assert "Some(len) if len > 0 && len <= MAX_BLOCK_SIZE => len," in _MOD.split("fn read_retained")[1][:600]
assert "Some(len) if len > 0" not in _WIN
_NI = "\n".join(show(BC, HEAD[BC], "src/node_info.rs"))
assert "if self.public_keys[slot] == [0u8; PUBLIC_KEY_SIZE] {" in _NI
assert "let Some(key) = self.node_info.public_key_of(signer_node_id) else {" in _STEP          # verify_tx_signature: the model copied
assert "None => return false," in _STEP.split("fn verify_balance_input(")[1][:700]
for _k in ("let Some(preimage) = tx.input_signing_preimage(&mut buf) else {", "            return false;"):
    assert _k in _STEP.split("pub(crate) fn verify_input_signature(")[1][:900], _k
_SUP = "\n".join(show(BC, HEAD[BC], "src/api/support.rs"))
assert "if let Some(dropped_sequence) = p.checked_sub(w) {" in _SUP and "if !self.extension_preserves(x_idx, dropped) {" in _SUP
_FWDS = "\n".join(show(BC, HEAD[BC], "src/api/forward.rs"))
assert "if let Some(w) = self.active_chain_length() {" in _FWDS
assert "let w = self.active_chain_length().map(|w| w as usize);" in _ACQ
assert ".active_configuration()\n            .map(|config| config.active_chain_length())" in "\n".join(show(BC, HEAD[BC], "src/api/chain_config.rs"))
for _k in ("for bit in 0..derivation.utxo_outputs {",):
    assert _k in _STEP, _k
assert ".nth(output_index as usize)" in _AU and ".filter_map(|output| output.as_utxo())" in _AU
_UTS = "\n".join(show(BC, HEAD[BC], "src/api/tests/utxo.rs"))
assert "fn utxo_spend_clears_the_bit_and_credits_the_amount()" in _UTS
_REG = git(KB, "show", "epic-7-reconciliation:moonblokz-decision-register.md")
assert "removing the generic and keeping a fixed constant (no per-build lever)" in _REG
assert "the custodian fee's pre-state binding with the rule-5 skip deferred to 7.2 (DEC-305, 7.1 code review)" in _REG
_STY = open(STORY, encoding="utf-8").read()
assert "D1 departs from the recommendation" in _STY and "but Task 4b.2 is ticked and DEC-330 says built" in _STY

# (title, before -> after, who decided, alternatives, consequence if wrong, test, cards)
UNDECIDED = [
    ("A balance input&#x2019;s signature is checked last",
     "No signature check &#x2192; checked <b>after</b> the vote-target and the balance-sufficiency checks, and only for a seeded initializer. A forged, "
     "underfunded input is refused as <code>InsufficientBalance</code>, not <code>InputSignatureInvalid</code>.",
     "Nobody: AC2 asks that it be verified, D3 that it be verified before the debit; the place among the existing checks is the implementation&#x2019;s.",
     "Verify first, before the state checks.",
     "Only the evidence reason differs; the block is refused either way. Checking last also skips one crypto verification for an input that fails cheaper checks.",
     "none for the order", ["apply_complex"]),
    ("A seeded initializer without a key: evidence, not a local fault",
     "&#x2192; <code>verify_balance_input</code> returns <code>false</code> when <code>public_key_of</code> has no key (an all-zero key slot), so the block "
     "is refused as <code>InputSignatureInvalid</code>. Node #0 &#x2192; <code>node_zero_public_key</code> is AC2&#x2019;s; the missing-key rule is copied from "
     "<code>verify_tx_signature</code>.",
     "Nobody (for the missing key).",
     "A local failure (the node&#x2019;s own projection is inconsistent).",
     "If a seeded node&#x2019;s key slot were ever empty through a node-local defect, an honest block would be refused as evidence and deleted (FR5) instead of retried.",
     "none", ["verify_balance_input"]),
    ("A failed read of the dropping block in the FR3 pass counts as <code>MissingBlock</code>",
     "The classification never read storage &#x2192; a failed read is <code>TailUnreadable</code>, which the pass maps to <code>MissingBlock</code> (the arm "
     "written for an empty slot), not <code>StorageRead</code>.",
     "Nobody: AC4b asks only that it stay local. The arm&#x2019;s comment was updated in the review; the mapping was not discussed.",
     "A distinct <code>TailUnreadable</code> cause mapped to <code>StorageRead</code>.",
     "Both are local, so nothing is evidence; but <code>MissingBlock</code> makes the FR5 recovery run the index self-repair "
     "(<code>unlink_dangling_parents</code>, an O(<code>MAX_BLOCKS</code>) scan, DEC-134) after a mere read error.",
     "none in the FR3 pass (<code>tail_obligation</code> alone)", ["run_processing_pass: the tail binding"]),
    ("No held configuration: <code>TailUnreadable</code>, not the default fee",
     "&#x2192; <code>tail_obligation</code> returns a local failure when <code>active_configuration()</code> is <code>None</code>. Unreachable from today&#x2019;s "
     "callers: each first reads <code>W</code> from the same configuration and skips the tail drop without it.",
     "Nobody.", "The code-baked custodian fee (1).",
     "None today. A future caller without <code>W</code> (the creator side, Stories 8.3 / 9.5) would get a local failure where a default would answer.",
     "none", ["tail_obligation"]),
    ("The spend is left to each caller of the resolver",
     "<code>resolve_and_spend_utxo</code> cleared the bit itself &#x2192; <code>resolve_utxo</code> returns (slot, address) and <code>apply_complex</code> calls "
     "<code>set_utxo_available(slot, i, false)</code> itself.",
     "D3 decided the split (resolve, verify, then spend); the shape &#x2014; no paired spend helper, the slot handed out &#x2014; is the implementation&#x2019;s.",
     "A <code>spend_utxo(slot, i)</code> helper, or a resolved-input value that must be consumed.",
     "A future caller that resolves and forgets to spend would let the same output be spent twice within a block.",
     "<code>utxo_spend_clears_the_bit_and_credits_the_amount</code> pins today&#x2019;s caller", ["resolve_utxo", "apply_complex"]),
    ("A preimage that cannot be built counts as a bad signature",
     "&#x2192; <code>verify_input_signature</code> returns <code>false</code> (evidence) when <code>input_signing_preimage</code> gives <code>None</code>. "
     "Unreachable for a Tier-1-admitted transaction: its inputs frame, and <code>MAX_TRANSACTION_SIZE</code> holds any transaction a block can carry.",
     "Nobody.", "A local failure.", "None today; it would matter only if the framing rules of Tier 1 and chain-types drifted apart.",
     "none", ["verify_input_signature"]),
]
CORRECTED = [
    ("The bitfield&#x2019;s const generic",
     "Remove the unread <code>MAX_BLOCK_UTXO_OUTPUT</code> generic and keep a fixed constant (the implementer, at the Epic 7 reconciliation).",
     "The Project Lead&#x2019;s proposal, ratified: the byte count <i>is</i> the generic, <code>AVAILABLE_UTXO_BYTES</code>, default 4 &#x2014; it sizes the "
     "per-block bitfield the UTXO algorithm depends on. The register lists &#x201C;removing the generic and keeping a fixed constant&#x201D; as rejected (DEC-318)."),
    ("D1 &#xB7; an empty carry-forward",
     "Recommended (a): the no-output rule only for transactions with inputs, so an empty zero-input carry-forward stays valid.",
     "Ratified (b): the rule for every complex transaction, and the FR51 obligation reads the dropping block so an empty carry-forward is never owed "
     "(DEC-330; the story records &#x201C;D1 departs from the recommendation&#x201D;)."),
    ("The custodian fee&#x2019;s binding",
     "During development the fee was left unbound with a &#x201C;7.2&#x201D; note while Task 4b.2 was ticked and DEC-330 marked built.",
     "The code review made it an explicit deferral to Story 7.2 by the Project Lead; DEC-330&#x2019;s status and I-30 now say so."),
    ("The dropping-block read",
     "A second copy of <code>view_retained</code>&#x2019;s read, length trim and <code>MAX_BLOCK_SIZE</code> fallback in "
     "<code>dropping_block_carries_output_above</code>, copied so the DEC-320 <code>IntegrityFailure</code> arm could exist (flagged on this page as undecided).",
     "The Project Lead, after this page: no second copy. <code>view_retained</code> now wraps <code>read_retained</code>, which keeps the storage error; "
     "the dropping-block read matches <code>IntegrityFailure</code> on it (blockchain <code>37b56e4</code>; the intermediate <code>9722d16</code> called "
     "<code>view_retained</code> and lost the DEC-320 arm). Node flash &#x2212;4&#xA0;B, RAM and stack unchanged."),
]
DECIDED = [
    ("The input preimage in chain-types", "one definition for signers and the verifier", "D2 (DEC-331)", "the four chain-types tests"),
    ("Resolve, verify, then spend, per input in byte order", "a failure at input k inverts the k applied inputs (6.0 D1)", "D3 (DEC-332)",
     "<code>a_failed_input_signature_leaves_nothing_applied</code>"),
    ("A below-anchor UTXO input needs no key", "trusted with its existence and amount", "D4 (DEC-333)", "<code>a_trusted_below_anchor_input_needs_no_key</code>"),
    ("Bit 6 skips only the verification", "resolution and the spend still run", "D5 (DEC-334)",
     "<code>accepted_signatures_skip_input_verification_only</code>, <code>the_bit_six_skip_still_resolves_and_spends</code>"),
    ("An invalid output address is a burn", "no address validated; a spend fails closed", "D6 (DEC-335)", "none (no code)"),
    ("The no-output check after the <code>u64</code> bound", "an overflowing transaction still reports the overflow", "AC4 (DEC-308)",
     "<code>tier1_rejects_a_complex_transaction_without_output</code>"),
    ("The obligation reads the dropping block; strictly above the fee", "no set bit, no read; one read otherwise", "D1 (b) (DEC-330)",
     "the <code>utxo.rs</code> and <code>window.rs</code> tail tests"),
    ("FR12 eligibility now pays that read too", "one more 2&#xA0;KB block read per support evaluation whose dropped block has a set bit "
     "(probe <code>receive_support</code> stack unchanged)", "AC4b names <code>support.rs</code> as a caller", "through <code>tail_obligation</code> only"),
    ("<code>IntegrityFailure</code> in its own arm, same result", "both local until Epic 9 releases the slot", "AC4b, DEC-320",
     "<code>an_integrity_failure_on_the_dropping_block_is_local</code>"),
    ("Bit i is the i-th UTXO output of the block, in stream order", "the same order in the commit tail, <code>utxo_output_at</code> and "
     "<code>carries_output_above</code>", "ADR-016", "single-transaction fixtures only"),
    ("B = 4, ID 4 default 32", "a chain that omits ID 4 now means 32 outputs per block, not 255 &#x2014; chain-compatibility-relevant", "DEC-318",
     "the configuration default tests"),
]


def nd_html():
    und = "".join(
        '<article class="und"><h4><span class="vp dev">nobody decided</span> %s</h4><dl>'
        '<dt>Before &#x2192; after</dt><dd>%s</dd><dt>Who decided</dt><dd>%s</dd><dt>Alternatives</dt><dd>%s</dd>'
        '<dt>If the choice is wrong</dt><dd>%s</dd><dt>Test</dt><dd>%s</dd><dt>Code</dt><dd>%s</dd></dl></article>'
        % (t, ba, who, alt, cons, test, " &#xB7; ".join('<a href="#%s">%s</a>' % (cid(c), esc(c.split(":")[0])) for c in cards))
        for t, ba, who, alt, cons, test, cards in UNDECIDED)
    cor = "".join('<tr><td><b>%s</b></td><td>%s</td><td>%s</td></tr>' % r for r in CORRECTED)
    dec = "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in DECIDED)
    return ('<h3 class="ndh">Undecided &#x2014; %d choices the implementation made on its own</h3><div class="unds">%s</div>'
            '<h3 class="ndh">Proposals the Project Lead corrected</h3><div class="scroll"><table class="ndt"><thead><tr><th>About</th><th>Proposed</th>'
            '<th>Corrected to</th></tr></thead><tbody>%s</tbody></table></div>'
            '<h3 class="ndh">Decided &#x2014; for completeness</h3><div class="scroll"><table class="ndt"><thead><tr><th>Choice</th><th>In short</th><th>Decided by</th>'
            '<th>Test</th></tr></thead><tbody>%s</tbody></table></div>' % (len(UNDECIDED), und, cor, dec))





PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 7.1 review</title>
__CSS__
</head><body>
<div id="tip"></div>
<div class="layout">
<aside>
  <div class="side-h">Story 7.1</div>
  <ul>
    <li><a href="#top">Overview</a></li>
    <li><a href="#footprint">Node footprint</a></li>
    <li><a href="#glance">At a glance</a></li>
    <li><a href="#undecided">Changes nobody decided</a></li>
    <li><a href="#algos">Implemented algorithms</a></li>
    <li><a href="#essence">What this story is</a></li>
    <li><a href="#api">API surface</a></li>
    <li><a href="#acs">AC &#x2194; code &#x2194; test</a></li>
    <li><a href="#findings">Code review</a></li>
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
    <p class="kicker">chain-types &#xB7; configuration &#xB7; blockchain &#xB7; node-runtime &#xB7; node-rp2040 &#xB7; FR34, FR6, FR9, FR51 &#xB7; DEC-196, DEC-308, DEC-318, DEC-330..335</p>
    <h1>Story 7.1 &#x2014; Complex-transaction input signatures and the FR34 projection audit</h1>
    <p class="dim" style="margin-top:6px">Status: <b>done</b> &#x2014; every decision ratified (D1 (b), D2&#x2013;D6 (a)); code review resolved (11 patches applied, the
      custodian-fee binding deferred to Story 7.2); draft PRs open. This page shows the final, post-review code. Until now any node could spend anyone&#x2019;s UTXO output or debit anyone&#x2019;s balance inside a complex transaction: no input signature was checked.</p>
    <p class="dim mono" style="margin-top:4px">__RANGES__ &#xB7; KB PR #94</p>
    <div class="stats">
      <div class="stat"><span class="k">source files</span><span class="v">__NFILES__</span><span class="n">5 code repositories; no manifest touched</span></div>
      <div class="stat"><span class="k">lines (source)</span><span class="v">+__ADD__ / &#x2212;__DEL__</span><span class="n">__LOGIC__ production logic</span></div>
      <div class="stat"><span class="k">tests</span><span class="v">+20</span><span class="n">blockchain __BC0__ &#x2192; __BC1__ (596 / 596 on each scheme); chain-types __CT0__ &#x2192; __CT1__; 6 of the 20 added by the review</span></div>
      <div class="stat"><span class="k">clippy</span><span class="v">0</span><span class="n">blockchain <code>-D warnings</code> on all three schemes after the review; the other repositories per the dev gates</span></div>
      <div class="stat"><span class="k">new unsafe</span><span class="v">0</span><span class="n">in production, asserted over all five diffs: <code>BlockTable::init</code>&#x2019;s existing block is only re-wrapped; one review test uses the tests&#x2019; usual <code>assume_init</code> after <code>init</code></span></div>
      <div class="stat"><span class="k">static RAM</span><span class="v">&#x2212;16&#xA0;800&#xA0;B</span><span class="n">every scheme; margins 3&#xA0;649 / 4&#xA0;499 / 2&#xA0;857 &#x2192; 20&#xA0;469 / 21&#xA0;309 / 19&#xA0;677&#xA0;B</span></div>
      <div class="stat"><span class="k">mutants</span><span class="v">7 / 7</span><span class="n">killed (dev run, before the review)</span></div>
    </div>
    <div class="budget">
      <div class="bar"><div class="seg add" style="width:__S_CODE__%"></div><div class="seg doc" style="width:__S_DOC__%"></div>
        <div class="seg" style="width:__S_TEST__%;background:var(--muted)"></div><div class="seg misc" style="width:__S_MISC__%"></div></div>
      <div class="legend"><span class="lg"><i class="add"></i>production logic __B_CODE__</span>
        <span class="lg"><i class="doc"></i>doc-comments __B_DOC__</span>
        <span class="lg"><i style="background:var(--muted)"></i>test code __B_TEST__</span>
        <span class="lg"><i class="misc"></i>comments / blank / attributes __B_MISC__</span></div>
      <p class="note">Added Rust lines over the five code repositories. Only the production-logic slice is rendered as diffs below, item by item; long
        doc-comments collapse behind a marker (hover it), long functions collapse their unchanged runs. A large part of the production slice is
        the mechanical generic rename (<code>impl</code> headers, <code>chain_heads</code>, <code>snake_chain</code>, <code>fact</code>): it is shown once
        and tabulated. Tests are tabulated; the knowledge base is listed.</p>
    </div>
    <div class="callout"><b>Reading order that works.</b> The page answers three questions. <i>What does 7.1 do, and where?</i> Figure 1 (at a
      glance): the four places it changes. <i>Was the task understood?</i> Algorithmic changes nobody decided: six choices the implementation made on
      its own, then the four proposals the Project Lead corrected. <i>Which algorithms run now?</i> Implemented algorithms A&#x2013;E, each step marked new,
      changed or unchanged and set beside the specification. <i>How does it work on real values?</i> Figure 2 walks one complex transaction through the
      step, Figure 3 the tail-drop cases; then the code cards, starting with <code>apply_complex</code>, <code>verify_input_signature</code>,
      <code>input_signing_preimage</code> and <code>tail_obligation</code>.</div>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose">Both sides are the node&#x2019;s own ELF, <code>footprint.py --scheme S --json</code> measured in the same checkout path:
      <i>before</i> on <code>main</code>, <i>after</i> on the story branches, <b>re-measured after the code review and after <code>37b56e4</code></b> (the shared <code>read_retained</code>: node flash &#x2212;4&#xA0;B, RAM and stack unchanged) on all three schemes. Bytes; from <code>story-7-1-review.base.footprint.json</code> and
      <code>story-7-1-review.footprint.json</code>. The 4-byte bitfield takes 28&#xA0;B off each of the 600 block-table entries: 16&#xA0;800&#xA0;B of static
      RAM on every scheme, all of it margin (the profiles stay 1000 / 258 / 211, DEC-300). The node&#x2019;s stack peaks move by 8&#x2013;16&#xA0;B. Change is
      tinted by effect: <span style="color:var(--warn)">worse</span> / <span style="color:var(--ok)">better</span>.</p>
    <div class="scroll"><table class="fp"><thead>
      <tr><th></th><th class="num grp" colspan="3">schnorr</th><th class="num grp" colspan="3">bls-min-sig</th><th class="num grp" colspan="3">bls-min-pk</th></tr>
      <tr><th>Metric</th>__FPSUB__</tr></thead><tbody>__FOOTPRINT__</tbody></table></div>
    <p class="prose" style="margin-top:10px">The probe rows are the footprint probe&#x2019;s per-entry-point worst cases (an opaque storage).
      <code>receive_block</code> carries the new verification frame beside the resolver&#x2019;s read frame (+272 / &#x2212;64 / &#x2212;40&#xA0;B).
      The probe&#x2019;s <code>process_genesis</code> moves +1&#xA0;744 / +1&#xA0;856 / &#x2212;56&#xA0;B; this is probe-only and stays under the node peak:
      the node&#x2019;s real genesis path (inside the task poll) is unchanged. Flash grows +1&#xA0;308 / +992 / +1&#xA0;324&#xA0;B for the new checks.</p>
  </section>

  <section class="b" id="glance">
    <h2>At a glance</h2>
    <div class="dia">
      <div class="dia-h">Figure 1 &#x2014; what Story 7.1 does, and where: four places in the node, the new parts accented</div>
      <div class="strip-legend"><span><i class="g-new"></i>new or changed in 7.1</span><span><i class="g-old"></i>existing (the story that built it)</span>
        <span><i class="g-ok"></i>accepted / applied</span><span><i class="g-ev"></i>refused as evidence (or an owed carry-forward)</span>
        <span><i class="g-loc"></i>local failure, never evidence</span></div>
      __GLANCE__
      <p class="dia-c"><b>A.</b> Tier 1 now refuses a complex transaction without an output (DEC-308), from the bytes alone.
        <b>B.</b> In the shared per-block step every input of a complex transaction is checked against its own key &#x2014; a balance input against its
        initializer&#x2019;s key, a UTXO input against the address of the output it spends &#x2014; over one preimage defined in chain-types, and the UTXO bit is
        cleared only after the signature verified, so a failure leaves nothing applied (DEC-196, DEC-331..334).
        <b>C.</b> When an extension drops a block off the tail, the carry-forward obligation now reads that block and is owed only when an unspent output
        exceeds the custodian fee, which keeps the new no-output rule from making such a tail undroppable (DEC-330).
        <b>D.</b> The per-block UTXO bitfield is a const generic in bytes, 4 on the board: 32 outputs per block, 16&#xA0;800&#xA0;B less static RAM, and chains
        declaring more are refused at acceptance (DEC-318). Hover any box for its function and rule.</p>
    </div>
  </section>

  <section class="b" id="undecided">
    <h2>Algorithmic changes nobody decided</h2>
    <p class="prose">Was the task understood? Not conformance to the acceptance criteria (the AC &#x2194; code &#x2194; test table below keeps that), but the
      choices about how the algorithms work that no decision, requirement or the story fixed &#x2014; an order of checks, what a failure counts as, a
      fallback, an API shape. Each is read from the code at the branch heads (the generator asserts the lines it cites): before &#x2192; after, who decided,
      the alternatives, the consequence if the choice is wrong, and the pinning test. Then the proposals the Project Lead corrected, and the decided
      changes in one line each.</p>
    __UNDECIDED__
  </section>

  <section class="b" id="algos">
    <h2>Implemented algorithms</h2>
    <p class="prose">Which procedures does the code now run? Each is written from the source, in the order the code runs it (the generator asserts the
      order of the key lines), with bounds and failure handling; the function names are secondary. Each step is marked
      <span class="nm n">new</span><span class="nm c">changed</span><span class="nm u">unchanged</span> against <code>main</code>. On the right, the specification&#x2019;s own sentences,
      each marked as matching, differing (with the step), or handled elsewhere.</p>
    __ALGOS__
  </section>

  <section class="b" id="essence">
    <h2>What this story is</h2>
    <div class="dia">
      <div class="dia-h">Figure 2 &#x2014; one complex transaction through the per-block step: preimage, keys, verify, spend, and the failure rollback</div>
      <p class="step" style="margin-top:4px">The spend at #4, as signed (Schnorr, 188&#xA0;B)</p>
      <div class="strip-legend"><span><i class="hd"></i>header and counts</span><span><i class="ut"></i>UTXO input fields</span>
        <span><i class="bl"></i>balance input fields</span><span><i class="sg"></i>signature: zeroed in the preimage</span><span><i class="ot"></i>output</span></div>
      <div class="scroll">__BYTES__</div>
      <p class="dia-c">The fixture of <code>a_failed_input_signature_leaves_nothing_applied</code>: <code>utxo_tx(4, &amp;[(3, 0, 60)], Some((0, 10)),
        &amp;[Err((1, 70))])</code>, i.e. vote 0, one UTXO input spending output 0 of block #3 (60), one balance input of node #0 (10, anchor #3), one
        balance output of 70 to node 1 (fee 0). The preimage is these bytes with both signature fields zero (the hatched segments): every input signs
        the type, the vote, the counts, every input and every output (widths to scale, small fields widened; hover a segment). The same layout per
        scheme, computed by the chain-types code itself:</p>
      <div class="scroll">__SCHEMES__</div>
      <p class="dia-c">For each scheme a scratch build of <code>moonblokz-chain-types</code> at the branch built this transaction, took
        <code>input_signing_preimage</code> and found it equal to the unsigned bytes; the UTXO input&#x2019;s key-[1u8] signature verifies against
        output (3, 0)&#x2019;s address (key [1u8]&#x2019;s public key begins <code>__ADDRS__</code>); the balance input&#x2019;s key-[2u8] signature fails against node #0&#x2019;s key (also key [1u8] in the tests) and
        verifies against key [2u8]. The test&#x2019;s mint at #3 is <code>utxo_tx(3, &amp;[], Some((0, 100)), &amp;[Ok(60), Ok(40)])</code>: two outputs to key [1u8].</p>
      <p class="step">The step, input by input (Schnorr; the test&#x2019;s path)</p>
      <div class="scroll">__STEPS__</div>
      <p class="dia-c">Resolve, verify, then spend (DEC-332): the bit is cleared only after its input verified, and an input counts as applied only
        once complete, so the rollback is exact &#x2014; the step&#x2019;s own inverse re-sets the one bit the applied prefix spent. Before the story the
        resolver cleared the bit itself and nothing was verified. If input 1 had been signed with key [1u8], it would debit node #0 by 10, the
        output would credit node 1 with 70, and bit 0 would stay cleared in the committed block.</p>
      <p class="step">Where the step runs, and where it does not verify</p>
      <div class="scroll">__SITES__</div>
      <p class="dia-c">The same <code>derive_block</code> runs in the three Tier-3 sites; each has its own new test (hover). A failed input
        signature is exact evidence there (FR5 inside the FR3 pass, deletion with descendants in Ready, refusal at the replay).</p>
    </div>
    <div class="dia">
      <div class="dia-h">Figure 3 &#x2014; the tail-drop obligation reads the dropping block (DEC-330), so &#x201C;an output is required&#x201D; (DEC-308) can stand</div>
      <div class="scroll">__TOB__</div>
      <p class="dia-c">The dropping block is the one a head extension pushes off the tail. The cases are the new <code>utxo.rs</code> and <code>window.rs</code> tests (hover a
        row): the UTXO test chain, a mint at #101 paying node 1&#x2019;s balance input into the outputs shown, custodian fee 1 (configuration ID 23&#x2019;s
        code-baked default). The bitfield stays the cheap pre-filter: no set bit, no read. With a set bit, one read of the dropping block compares
        each <b>still-unspent</b> output with the fee. <b>Why the story needs this:</b> FR51 discards an output at most the fee, so the exact
        carry-forward of an all-at-most-the-fee tail has no output &#x2014; the 7-byte transaction (type, vote, two zero counts). Before, the RAM decision
        alone said <code>Utxo</code> and the binding demanded a zero-input complex transaction; with DEC-308 that transaction is invalid, so such a tail
        could never drop (a liveness hole, the red cells). Reading the amounts removes the obligation exactly where the carry-forward would be empty.
        The last column is the binding a plain extension (no carry-forward) meets; the review added the end-to-end W6 run of the two first
        cases, and made an unparseable dropping block a local failure instead of &#x201C;no obligation&#x201D;.</p>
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

  <section class="b" id="findings">
    <h2>Code review</h2>
    <p class="prose">2026-11-26, three layers (Blind Hunter and Edge Case Hunter on Sonnet, Acceptance Auditor on Opus), against the story:
      2 decisions (one deferred to Story 7.2 by the Project Lead, one turned into a patch), 11 patches (all applied: blockchain <code>e484f75</code>,
      chain-types <code>d72c2fa</code>, KB <code>97b6934</code> / <code>b25097e</code>), 2 pre-existing items deferred, 20 dismissed. Blockchain
      <code>81dec70</code> before it fixed doc drift this page had noted. From the story file&#x2019;s Review Findings.</p>
    __FINDINGS__
    <p class="prose" style="margin-top:10px">__DISMISSED__</p>
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <div class="dia">
      <div class="dia-h">Example 1 &#x2014; the block-table entry, 80 &#x2192; 52&#xA0;B (DEC-318)</div>
      <div class="scroll">__LAYOUT__</div>
      <p class="dia-c">Fields from <code>blocks.rs</code> (asserted against the struct); <code>block_entry_size_is_within_budget</code> pins
        <code>size_of::&lt;BlockEntry&lt;B&gt;&gt;() == (48 + B).next_multiple_of(4)</code>: 52 at 4, 80 at 32. Rust reorders the fields, so
        <code>equivocator</code> fills what would be padding. 600 &#xD7; (80 &#x2212; 52) = 600 &#xD7; 28 = <b>16&#xA0;800&#xA0;B</b>, exactly the measured static-RAM,
        <code>POOL</code> and probe-<code>SLOT</code> change on all three schemes. The price: 32 UTXO outputs per block (was 256 bits for a chain default
        of 255); configuration ID 4&#x2019;s default follows to 32, and a chain declaring more is refused by this build at acceptance.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 2 &#x2014; where the no-output check sits in <code>tier1_complex_tx</code> (DEC-308)</div>
      <ol class="ord">
        <li>Each input: a balance input&#x2019;s anchor before the block (<code>AnchorSequenceNotBeforeBlock</code>) and no self-vote; a UTXO input&#x2019;s block before this one (<code>UtxoInputNotBeforeBlock</code>); an unknown kind is <code>MalformedPayload</code>.</li>
        <li>The input count matches the bytes (<code>MalformedPayload</code>).</li>
        <li>The output pass; the output count matches the bytes (<code>MalformedPayload</code>).</li>
        <li>Both sums fit <code>u64</code> (<code>AmountOverflow</code>).</li>
        <li class="new"><b>New:</b> at least one output (<code>ComplexWithoutOutput</code>).</li>
        <li>A zero-input transaction (a carry-forward) returns here, exempt from the sum rule.</li>
        <li>&#x3A3; inputs &#x2265; &#x3A3; outputs (<code>InputsLessThanOutputs</code>).</li>
      </ol>
      <p class="dia-c">Order asserted against the source. <code>tier1_rejects_a_complex_transaction_without_output</code> walks it: a balance input
        of 30 plus a UTXO input of 20 with no output, and the empty 7-byte transaction, each stop at step 5; two balance inputs of
        <code>u64::MAX</code> and 1 with no output stop at step 4 first (so <code>utxo_value_overflow_is_invalid</code> keeps its meaning); one 0-amount
        balance output is enough to pass. Because step 5 precedes step 6, the empty zero-input carry-forward is refused too &#x2014; which is why
        figure 3 had to exist.</p>
    </div>
  </section>

  <section class="b" id="files">
    <h2>Per-file changes</h2>
    __FILES__
    <section class="filesec" id="f-other"><div class="fh"><h3>Tests and knowledge base</h3><p>Listed, not diffed.</p></div>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Test file</th><th class="num">Lines</th></tr></thead><tbody>__TESTFILES__</tbody></table></div>
      <p class="prose" style="margin-top:10px">Beyond the new tests: the fixtures sign with real keys (<code>utxo_tx_signed</code>, <code>sign_inputs</code>;
        every UTXO output pays <code>pubkey([1u8])</code>, the key every seeded test node holds); the test chains take
        <code>TEST_UTXO_BYTES = 4</code>; <code>spend_verdict</code> and <code>utxo_value_overflow_is_invalid</code> gain a 0-amount output (DEC-308);
        the width loops read <code>TestChain::UTXO_BITFIELD_WIDTH</code>; <code>utxo_out_of_bounds_index_is_unavailable</code> adds index B&#xB7;8; the
        default-value tests follow ID 4 to 32. The new tests inside <code>transaction.rs</code> and <code>staged_validation.rs</code> live in their
        <code>mod tests</code>, counted in the test-code slice above.</p>
      <ul class="kbl">
        <li><b>Decisions</b> (register): DEC-330 the obligation reads the dropping block; DEC-331 the preimage in chain-types; DEC-332 resolve, verify,
          spend; DEC-333 below-anchor signatures trusted; DEC-334 bit 6 skips verification only; DEC-335 an invalid output address is an accepted burn;
          DEC-132&#x2019;s no-read clause superseded; DEC-308, DEC-129, DEC-253 amended.</li>
        <li><b>Built figures</b>: the measured RAM in architecture and system constraints; operating model I-21, I-30 / I-34, I-55; PRD FR9 / FR51.</li>
      </ul>
      <div class="scroll"><table><thead><tr><th>PR</th><th>File</th><th class="num">Lines</th></tr></thead><tbody>__KBROWS__</tbody></table></div>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Commit</th><th>Subject</th></tr></thead><tbody>__COMMITS__</tbody></table></div>
    </section>
  </section>

  <section class="b" id="tests">
    <h2>Tests and mutants</h2>
    <p class="prose">Static <code>#[test]</code> counts: blockchain __BC0__ &#x2192; __BC1__ (the run: 596 / 596 on each scheme after the review),
      chain-types __CT0__ &#x2192; __CT1__ (109 run). Every added test (&#x201C;review patch&#x201D; marks the six the code review added and the two it extended):</p>
    <div class="scroll"><table><thead><tr><th>Test</th><th>File</th><th>Asserts</th><th>Covers</th></tr></thead>
      <tbody>__TESTROWS__</tbody></table></div>
    <p class="prose" style="margin-top:12px">The mutation pass over the new checks (dev run: sources backed up and byte-compared, restored with a fresh
      mtime; run before the review and not re-run for this page). Which test killed each mutant was not recorded.</p>
    <div class="scroll"><table><thead><tr><th>Mutant</th><th>Change</th><th>What it guards</th><th>Result</th></tr></thead>
      <tbody>__MUTROWS__</tbody></table></div>
  </section>

  <section class="b" id="checklist">
    <h2>Reviewer checklist</h2>
    <ol class="checklist">
      <li><label><input type="checkbox"><span>Resolve &#x2192; verify &#x2192; spend in <code>apply_complex</code> (figure 2): the bit cleared only after
        <code>verify_input_signature</code> returned true; a failure returns before <code>applied.0 += 1</code>; <code>invert_complex</code> re-sets exactly the
        applied prefix&#x2019;s bits and credits, so the rollback is exact (6.0 D1).</span></label></li>
      <li><label><input type="checkbox"><span>Each input&#x2019;s key: a UTXO input against the referenced output&#x2019;s address; a balance input against the
        initializer&#x2019;s registered key, node #0 against <code>node_zero_public_key</code>; the bit-6 skip skips only the verification; a trusted
        below-anchor input (<code>Ok(None)</code>) needs no key (DEC-333).</span></label></li>
      <li><label><input type="checkbox"><span>One preimage definition: <code>input_signing_preimage</code> and <code>set_input_signature</code> share
        <code>input_layout</code>; the verifier calls the same method.</span></label></li>
      <li><label><input type="checkbox"><span>The deferred custodian-fee binding (D1): <code>tail_obligation</code> reads the held configuration&#x2019;s fee and
        has no rule-5 skip. Confirm Story 7.2 carries it (DEC-305&#x2019;s consumer list) and that the fee stays the code-baked literal until then.</span></label></li>
      <li><label><input type="checkbox"><span>The switch replay of a fee-equal tail has no fixture of its own: it judges each replayed block through the same
        <code>judge_head_extension</code> with a virtual tail, which the W6 test covers in Ready. Accept that or ask for a two-creator W6 fixture.</span></label></li>
      <li><label><input type="checkbox"><span>DEC-318&#x2019;s chain default 32 is chain-compatibility-relevant: a chain declaring ID 4 above 32 is refused by
        every 4-byte build, and the generic now counts <b>bytes</b> at every caller (node 4, probe 4, runtime, tests 4) &#x2014; a caller passing an output
        count would compile with an 8&#xD7; wider bitfield.</span></label></li>
      <li><label><input type="checkbox"><span>The <code>IntegrityFailure</code> arm of the new read returns the same <code>TailUnreadable</code> as
        <code>BackendIo</code> until Epic 9 releases the slot (DEC-320); every caller keeps it local.</span></label></li>
      <li><label><input type="checkbox"><span>The two deferred pre-existing items have owners: the discarded <code>classify_tail_drop</code> in the
        ready-entry bookkeeping, and re-inclusion of a signed balance input (I-22, Story 7.3).</span></label></li>
      <li><label><input type="checkbox"><span>The stale doc line this page found during its review (<code>resolve_utxo</code>&#x2019;s opening paragraph said it
        spends the output) is fixed in blockchain <code>b89ffd3</code>: confirm the doc now matches the code.</span></label></li>
      <li><label><input type="checkbox"><span>Merge order: configuration (ID 4 = 32) with or before the blockchain, or a 4-byte build refuses every
        chain that omits ID 4; chain-types #13, configuration #12, blockchain #46, node-runtime #2, node-rp2040 #3, KB #94.</span></label></li>
    </ol>
  </section>

  <footer>Generated by <code>story-7-1-review.gen.py</code> from git (final post-review heads), the two footprint JSONs and a scratch build of the chain-types code; local
    working file, not published.</footer>
</main>
</div>
__JS__
</body></html>
"""

FPSUB = "".join('<th class="num grp">before</th><th class="num">after</th><th class="num">change</th>' for _ in SCHEMES)
rep = {
    "__CSS__": CSS, "__JS__": JS, "__RANGES__": RANGES,
    "__NFILES__": str(NFILES), "__ADD__": nb(ADD), "__DEL__": nb(DEL), "__LOGIC__": nb(B["code"]),
    "__CT0__": str(TC[CT][0]), "__CT1__": str(TC[CT][1]), "__BC0__": str(TC[BC][0]), "__BC1__": str(TC[BC][1]),
    "__S_CODE__": "%.2f" % seg("code"), "__S_DOC__": "%.2f" % seg("doc"), "__S_TEST__": "%.2f" % seg("tests"),
    "__S_MISC__": "%.2f" % seg("misc"), "__B_CODE__": nb(B["code"]), "__B_DOC__": nb(B["doc"]), "__B_TEST__": nb(B["tests"]),
    "__B_MISC__": nb(B["misc"]),
    "__FPSUB__": FPSUB, "__FOOTPRINT__": footprint_rows(),
    "__BYTES__": byte_strip(), "__SCHEMES__": scheme_table(), "__STEPS__": step_table(), "__SITES__": sites(), "__TOB__": tob_table(),
    "__API__": "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in API_ROWS),
    "__ACS__": "".join('<tr><th scope="row">%s (%s)</th><td>%s</td><td>%s</td><td>%s</td></tr>' % (r[1], r[0], r[2], r[3], r[4]) for r in AC_ROWS),
    "__FINDINGS__": findings_html(), "__DISMISSED__": DISMISSED,
    "__LAYOUT__": layout_table(), "__UNDECIDED__": nd_html(), "__ALGOS__": algos_html(), "__GLANCE__": glance(), "__ADDRS__": " / ".join(FX[s]["addr"] for s in SCHEMES),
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
assert len(UNDECIDED) == 6 and len(CORRECTED) == 4     # the callout's numbers
for _a in set(re.findall(r'href="#([^"]+)"', page)):
    assert ('id="%s"' % _a) in page, _a
print("wrote", OUT, len(page), "bytes; unreplaced:", left, "budget:", B, "tests:", {SHORTN[r]: v for r, v in TC.items()})

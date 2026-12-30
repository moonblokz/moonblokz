#!/usr/bin/env python3
"""Generates story-12-2-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 12.2, the node
stack diet: the rp2040 byte-level chain-config write (DEC-299), genesis blocks
built in place (DEC-301, with chain-types BlockBuilder::build_signed_into), the
evidence key array built in place (DEC-302) and the profiles restored to
1000 / 258 / 211 (DEC-300).

Code lines come verbatim from git (whole function units, old vs new; the
shared helpers are copied from story-12-1-review.gen.py). Footprint numbers come
from story-12-2-review.footprint.json ('before' = Story 12.1's 'after' on main,
reproduced byte for byte by a same-path rebuild; 'after' = the final
post-review build). The deepest node-ELF stack paths 'after' were computed for
this page: the node built per scheme exactly as footprint.py builds it (dummy
anchor 32 / 96 / 48 B, 2 B genesis config, `--release --no-default-features
--features S`, a separate CARGO_TARGET_DIR), `arm-none-eabi-objdump -d
--no-show-raw-insn`, stack_depth.py over every task-poll root (footprint.py
NODE_ROOTS), names demangled with arm-none-eabi-c++filt. The 'before' paths are
Story 12.1's (its page). Both are asserted against the JSON peaks; if the
listings in $NP/np-<scheme>/node.dis still exist, the depth is recomputed.
Run: python3 -I story-12-2-review.gen.py
"""
import ast, difflib, json, os, re, subprocess, sys

WS = __file__.rsplit("/", 1)[0]
BC = WS + "/moonblokz-blockchain"
ST = WS + "/moonblokz-storage"
CT = WS + "/moonblokz-chain-types"
RT = WS + "/moonblokz-node-runtime"
ND = WS + "/moonblokz-node-rp2040"
KB = WS + "/moonblokz-info"
HW = WS + "/hw-run-12-1"
OUT = WS + "/story-12-2-review.html"
FPJ = WS + "/story-12-2-review.footprint.json"
STORY = WS + "/_bmad-output/implementation-artifacts/12-2-node-stack-diet-genesis-path-storage-rmw-bls-hash-to-g2.md"
NP = "/Users/slp/.claude/jobs/860ce979/tmp"
BR = "story-12-2-stack-diet"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo] + list(args), text=True)


def short(repo, ref):
    return git(repo, "rev-parse", "--short", ref).strip()


REPOS = (ST, CT, BC, ND)
BASE = {r: short(r, "origin/main") for r in REPOS}
HEAD = {r: short(r, BR) for r in REPOS}
NAME = {ST: "moonblokz-storage", CT: "moonblokz-chain-types", BC: "moonblokz-blockchain", ND: "moonblokz-node-rp2040"}
SHORTN = {ST: "storage", CT: "chain-types", BC: "blockchain", ND: "node-rp2040"}
PR = {ST: "#10", CT: "#12", BC: "#45", ND: "#2"}
# The runtime is untouched: no story branch, nothing ahead of main.
assert subprocess.call(["git", "-C", RT, "rev-parse", "--verify", "-q", BR], stdout=subprocess.DEVNULL) != 0
assert git(RT, "rev-list", "--count", "origin/main..main").strip() == "0"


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


# =========================================================================== 12.2 page
_C = _consts(WS + "/story-6-17-review.gen.py", ("CSS", "SCRIPTS", "EXTRA_CSS"))
_C12 = _consts(WS + "/story-6-12-review.gen.py", ("MY_CSS",))
JS = "<script>" + _C["SCRIPTS"].split("</script>\n<script>", 1)[1]   # no mermaid on this page
MY_CSS = _C12["MY_CSS"] + """
.sw5{grid-template-columns:34px repeat(5,minmax(168px,1fr));min-width:1080px}
.sw .act.same{background:var(--surface)}
.bars{display:flex;flex-direction:column;gap:6px;min-width:860px}
.bars .grp{font-size:.82rem;font-weight:600;margin:10px 0 0}
.brow{display:grid;grid-template-columns:150px 1fr 140px;gap:10px;align-items:center;font-size:.78rem}
.brow .sbl b{display:block;font-family:var(--mono)}.brow .sbl small{color:var(--muted)}
.trk{display:flex;height:30px;border:1px solid var(--border);border-radius:3px;overflow:hidden;background:var(--surface)}
.trk i{display:block;height:100%;cursor:help;font-style:normal;font-size:.66rem;line-height:30px;white-space:nowrap;
  overflow:hidden;text-overflow:clip;padding:0 4px;border-right:1px solid var(--surface);color:var(--ink)}
.k-bc{background:var(--accent);color:var(--surface)!important}
.k-node{background:var(--muted);color:var(--surface)!important}
.k-c1{background:var(--warn);color:var(--surface)!important}
.k-stk{background:var(--risk);color:var(--surface)!important}
.k-est{background:repeating-linear-gradient(45deg,var(--border) 0 4px,var(--surface2) 4px 8px)}
.k-mar{background:var(--add-bg);box-shadow:inset 2px 0 0 var(--ok)}
.strip-legend i.k-bc,.strip-legend i.k-node,.strip-legend i.k-c1,.strip-legend i.k-stk,.strip-legend i.k-est,.strip-legend i.k-mar{border:1px solid var(--border)}
.bnum{font-family:var(--mono);font-size:.74rem;color:var(--muted);white-space:nowrap}
.bnum b{color:var(--ink)}
.bnum.bad b{color:var(--risk)}
table.fp{max-width:none}
table.fp th.grp{text-align:center;border-left:1px solid var(--border)}
table.fp td.gl{border-left:1px solid var(--border)}
td.est{font-style:italic}
td.worse{color:var(--warn);font-weight:600}td.better{color:var(--ok);font-weight:600}
table.stk td.fn{font-family:var(--mono);font-size:.76rem;overflow-wrap:anywhere;white-space:normal}
table.stk td.role{font-size:.8rem;color:var(--muted);min-width:240px;white-space:normal}
table.stk{table-layout:auto}
table.stk tr.sum td{font-weight:700;border-top:2px solid var(--border)}
table.stk tr.tail td{color:var(--faint)}
.stkcols{display:grid;grid-template-columns:1fr;gap:14px}
.fld td.ok{color:var(--ok);font-weight:600}.fld td.no{color:var(--risk);font-weight:600}.fld td.wn{color:var(--warn);font-weight:600}
.fld td code{overflow-wrap:anywhere}
.fld td.log{font-family:var(--mono);font-size:.74rem}
.kbl{columns:2;column-gap:28px;max-width:100ch;font-size:.86rem;padding-left:18px}
.kbl li{margin-bottom:5px;break-inside:avoid}
@media (max-width:900px){.kbl{columns:1}}
"""
PAGE_CSS = """
.pg{display:grid;grid-template-columns:150px 1fr 230px;gap:10px;align-items:center;font-size:.78rem;margin:5px 0}
.pg .sbl b{display:block;font-family:var(--mono)}.pg .sbl small{color:var(--muted)}
.pg .bnum{white-space:normal}
.seg-ok{background:var(--surface2)}
.seg-hdr{background:var(--accent-soft)}
.seg-bad{background:var(--risk);color:var(--surface)!important}
.seg-junk{background:repeating-linear-gradient(45deg,var(--warn) 0 3px,var(--surface2) 3px 7px)}
.seg-zero{background:var(--surface)}
.seg-new{background:var(--accent);color:var(--surface)!important}
.seg-crc{background:var(--ok);color:var(--surface)!important}
.seg-old{background:var(--muted);color:var(--surface)!important}
.step{font-size:.8rem;font-weight:600;margin:14px 0 2px}
.step small{font-weight:400;color:var(--muted)}
.strip-legend i.seg-ok,.strip-legend i.seg-hdr,.strip-legend i.seg-bad,.strip-legend i.seg-junk,.strip-legend i.seg-zero,.strip-legend i.seg-new,.strip-legend i.seg-crc,.strip-legend i.seg-old{border:1px solid var(--border)}
table.var td.fn{font-family:var(--mono);font-size:.76rem}
.bars .brow{grid-template-columns:150px 1fr 220px}
.bars .brow .bnum{white-space:normal}
.trk i.seg-junk{color:var(--ink)!important;text-shadow:0 0 3px var(--surface),0 0 3px var(--surface),0 0 2px var(--surface)}
"""
CSS = _C["CSS"].replace("</style>", _C["EXTRA_CSS"] + MY_CSS + PAGE_CSS + "</style>")


# --------------------------------------------------------------------------- the diff
NS = {r: numstat(r, BASE[r], HEAD[r]) for r in REPOS}
is_src = lambda p: p.endswith((".rs", ".py"))
SRC = {r: [(a, d, p) for a, d, p in NS[r] if is_src(p)] for r in REPOS}
OTHER = {r: [(a, d, p) for a, d, p in NS[r] if not is_src(p)] for r in REPOS}
assert not any(OTHER[r] for r in REPOS), OTHER          # no manifest touched: no opt-level change (AC2c)
ADD = sum(a for r in REPOS for a, _, _ in SRC[r])
DEL = sum(d for r in REPOS for _, d, _ in SRC[r])
NFILES = sum(len(SRC[r]) for r in REPOS)
B = budget()
assert B["tot"] == ADD, (B, ADD)

COMMITS = []
for repo in REPOS:
    COMMITS += [(SHORTN[repo], c.split(" ", 1)) for c in
                git(repo, "log", "--reverse", "--format=%h %s", "%s..%s" % (BASE[repo], HEAD[repo])).strip().split("\n")]
KB_COMMITS = [("info #93", c.split(" ", 1)) for c in
              git(KB, "log", "--reverse", "--format=%h %s", "origin/main..%s" % BR).strip().split("\n")]
NS_KB = numstat(KB, "origin/main", BR)
REVIEW_COMMITS = {"storage": "9303056", "chain-types": "8a36d40", "blockchain": "9ba89fc"}
assert all(any(r == k and h == v for r, (h, _) in COMMITS) for k, v in REVIEW_COMMITS.items())

TC = {r: (count_tests(r, BASE[r]), count_tests(r, HEAD[r])) for r in (ST, CT, BC)}
assert TC[ST][1] - TC[ST][0] == 3, TC[ST]
assert TC[CT][1] - TC[CT][0] == 1, TC[CT]
assert TC[BC][1] == TC[BC][0], TC[BC]

UNSAFE = [l for repo in REPOS for l in git(repo, "diff", "%s..%s" % (BASE[repo], HEAD[repo])).split("\n")
          if l.startswith("+") and not l.startswith("+++") and re.search(r"\bunsafe\b", l)]
assert not UNSAFE, UNSAFE

# --------------------------------------------------------------------------- tooltips
TIPS = [
    # storage
    ("fn validate_control_entry(bytes: &[u8; CONTROL_PLANE_ENTRY_SIZE]) -> Result<(), StorageError> {",
     "The one entry validator (AC1 (a)): all-0x00/0xFF, CRC, version and sizes, then the chain-config block through a borrowed view. Shared by the decode and the byte-level write, so both classify a replica alike."),
    ("BlockView::from_bytes(", "A borrowed parse of the region: no 2 KB Block copy (the old decode built one with Block::from_bytes)."),
    ("Self::validate_control_entry(bytes)?;", "The decode now runs the shared validator first, then only decodes."),
    ("fn classify_control_replica(&self, replica_index: usize) -> Result<(), StorageError> {",
     "Reads one replica into page_buffer and validates it in place; out of line, so its frame is popped between replicas. The page_buffer borrow ends when it returns."),
    ("let (source, invalid) = self.classify_control_replicas()?;",
     "One classifier for both paths (review patch: it was a hand copy): the first valid replica and which ones are invalid."),
    ("let record = self.read_control_record_from_replica(source)?;",
     "The load path decodes the chosen replica with a second read; the decode re-validates it, so a disturbed second read is an error, not a bad record."),
    ("fn classify_control_replicas(", "Error priority when nothing is valid: Incompatible > Corrupted > Uninitialized, as before (the priority-swap mutant fails the tests)."),
    ("None if saw_incompatible => Err(StorageError::ControlPlaneIncompatible),", "Incompatible wins over Corrupted and Uninitialized."),
    ("Self::validate_control_entry(entry)?;",
     "Review patch (two reviewers): the re-read source page is validated again before its CRC is recomputed. A disturbed read is ControlPlaneCorrupted and nothing is written (test chain_config_write_refuses_a_disturbed_reread)."),
    ("page[CONTROL_PLANE_ENTRY_SIZE..].fill(0);",
     "The page tail is outside the CRC; the record-level path wrote it from a zeroed buffer, so it is zeroed here, or tail garbage would spread to every replica (mutant: tail not zeroed)."),
    ("let already_set = page[CP_CHAIN_CONFIG_OFFSET] != 0;", "A set configuration is a non-zero first region byte (a block's version)."),
    ("Some(StorageError::ChainConfigurationAlreadySet)", "Refused first, as before."),
    ("} else if BlockView::from_bytes(bytes).is_err() {", "The 213 check stays after AlreadySet (AC1 (d)). Unreachable for a Block, which only exists parsed."),
    ("region.fill(0);", "A None region is written all zero on every path, whatever stood behind its first byte (mutant: region not zeroed)."),
    ("region[..bytes.len()].copy_from_slice(bytes);", "The block's bytes only; the rest of the 2016 B region stays zero, as Block's own zero padding was."),
    ("let crc = Self::crc32(&page[..CP_CRC32_OFFSET]);", "The CRC over the entry before the CRC field, as serialize_control_record computes it."),
    ("if let Some(refusal) = refusal {", "A refusal still repairs the invalid replicas with the valid page, as the record-level load did before either check (test chain_config_already_set_still_repairs_invalid_replicas)."),
    ("for index in 0..CONTROL_PLANE_COUNT {", "Success: every replica erased and programmed once (AC1 (c)); an invalid one is no longer written twice."),
    ("flip_read: core::cell::Cell<Option<(usize, usize)>>,", "cfg(test) only: lets a test disturb one later read. Not in the firmware or the simulator."),
    ("out[at] ^= 0xFF;", "The disturbed read: one byte of what the mock returns is flipped, once."),
    # chain-types
    ("pub fn build_signed_into<Crypto: CryptoTrait>(",
     "New public API: builds and signs straight into a caller's Block (DEC-301's in-place build). On Err, out is unchanged."),
    ("self.build_signed_into(crypto, &mut block)?;", "build_signed is now the wrapper: one copy of the build logic."),
    ("let data = &mut out.data;", "Writes the caller's buffer, not a 2 KB local returned by value: build_signed's own 2 216 B frame becomes build_signed_into's 184 B."),
    ("data.fill(0);", "The whole 2016 B buffer is zeroed first, so a longer block that was there leaves nothing behind (mutant: no zeroing)."),
    ("out.len = len;", "Set last: both refusals return before anything is written (tested on both branches)."),
    # blockchain
    (".is_none_or(|len| len > MAX_PAYLOAD_SIZE)", "Review patch: the content-size refusal runs before anything is built or signed, as before the in-place build."),
    ("let mut genesis = unbuilt_genesis();", "The return value, built once (two header-only blocks), then filled in place. Every path from here returns it: moved once into the caller's slot (the accepted safe-Rust floor, DEC-301)."),
    ("&& let Err(reason) = self.build_and_commit_genesis(", "The rest of genesis, unchanged in substance, writing into the blocks of the value being returned."),
    ("genesis = Err(reason);", "A refusal replaces the value; the refusal order is unchanged."),
    ("fn build_and_commit_genesis(", "Moved out of process_genesis: the body after the storage probe, now writing into &mut GenesisBlocks."),
    ("&mut blocks.block_zero,", "Block #0 built straight into the returned value."),
    ("&mut blocks.block_one,", "Block #1 built straight into the returned value."),
    ("fn genesis_block_one(", "Out of line: the framed payload (1 984 B) and the builder live only in this frame, popped before the storage writes (4 096 B on bls-min-pk, was 8 144 before build_signed_into)."),
    ("let payload_len = content_len + SIGNATURE_SIZE;", "Bounded by process_genesis's size check, which runs before any signature."),
    ("if cfg_builder.build_signed_into(&self.crypto, out).is_err() {", "Signs straight into the returned value's block #1."),
    ("fn unbuilt_genesis() -> Result<GenesisBlocks, GenesisRejectReason> {", "Out of line, so the value is built in process_genesis's slot rather than assembled and copied (a 4 040 B copy measured otherwise)."),
    ("pub(super) fn genesis_block_zero<C: CryptoTrait>(", "Now builds into out (the returned value's block #0); out of line, so its builder lives only in its frame."),
    ("out: &mut Block,", "The block to overwrite."),
    ("if builder.build_signed_into(crypto, out).is_err() {", "Block #0 signed in place."),
    ("[const { None }; MAX_AGGREGATED_SIGNATURES];", "DEC-302: the key array is built in place; core::array::from_fn built a temporary that was then copied (a 4 850 B memcpy in a 13 408 B frame, now 8 840 B)."),
    ("core::array::from_fn(|_| None);", "Before: a temporary of 50 x 97 B, then copied into keys."),
    # node
    ("const MAX_NODES: usize = 1000;", "Restored exactly (DEC-300): margin 3 649 B, largest fit 1 072."),
    ("const MAX_NODES: usize = 258;", "Restored exactly (DEC-300): margin 4 499 B, largest fit 297."),
    ("const MAX_NODES: usize = 211;", "Restored exactly (DEC-300): margin 2 857 B, largest fit 254."),
    ("const PROFILE_MAX_NODES: usize = 1000;", "Kept in step with the node's MAX_NODES; fit() exits on an implausible pool overhead otherwise."),
]

# --------------------------------------------------------------------------- tags
ADD_T = ("add", "added", None)
MOD_T = ("mod", "modified", None)
MOV_T = ("mod", "moved", None)
T_BYTE = ("fr", "byte-level chain-config write", "DEC-299 (D2): set_chain_configuration on the page bytes; persisted bytes unchanged.")
T_GEN = ("fr", "genesis blocks built in place", "DEC-301 (D4): built once into the returned GenesisBlocks, by two out-of-line steps.")
T_EVI = ("fr", "evidence keys in place", "DEC-302 (D5): no from_fn temporary copied into the key array.")
T_FIT = ("fr", "profiles restored", "DEC-300 (D3): MAX_NODES exactly 1000 / 258 / 211, surplus kept as headroom.")
T_REV = ("mod", "code-review patch", "Story 12.2 code review, 2026-11-25.")
T_SEAM = ("fr", "test seam", "cfg(test) only.")
E = ""

UNITS = [
    # (repo, path, unit, tags, what, why, notes, scrutiny, collapse, mode)
    (ST, "src/backend_rp2040.rs", "validate_control_entry", [ADD_T, T_BYTE],
     "The entry checks <code>deserialize_control_record</code> ran inline, without decoding anything; the stored configuration block is "
     "checked through a borrowed <code>BlockView</code>.",
     "Every replica classification: the chain-config write and (since the review) the load-and-repair path.",
     ["One validator for both paths (AC1 (a)): the byte-level write classifies a replica exactly as the decode does."], E, True, "add"),
    (ST, "src/backend_rp2040.rs", "deserialize_control_record", [MOD_T, T_BYTE],
     "Runs the shared validator, then only decodes.", "Every control-record read (<code>load_control_data</code>, <code>load_private_key</code>).",
     ["Its <code>Block::from_bytes</code> still re-parses the region it just validated: the cost of one shared validator (dismissed in the review)."], E, True, "diff"),
    (ST, "src/backend_rp2040.rs", "classify_control_replica", [ADD_T, T_BYTE],
     "Reads one replica into <code>page_buffer</code> and validates its entry in place.", "Called once per replica by <code>classify_control_replicas</code>.", [], E, False, "add"),
    (ST, "src/backend_rp2040.rs", "load_primary_control_record_and_repair", [MOD_T, T_REV],
     "Now: classify, decode the chosen replica, repair the invalid ones.",
     "Boot (<code>load_control_data</code>), the genesis storage probe, <code>load_private_key</code>. The deepest Schnorr path now runs through it (figure 1).",
     ["The first valid replica is read twice (classify, then decode); the decode re-validates."], E, False, "diff"),
    (ST, "src/backend_rp2040.rs", "classify_control_replicas", [ADD_T, T_REV],
     "The replica loop and its error priority, moved out of <code>load_primary_control_record_and_repair</code> (previous card) so both paths share it.",
     "The load-and-repair path and the chain-config write.", [], E, False, "add"),
    (ST, "src/backend_rp2040.rs", "set_chain_configuration", [MOD_T, T_BYTE, T_REV],
     "Classify, re-read and re-validate the source page in <code>page_buffer</code>, zero its tail, refuse AlreadySet / 213 (repairing the invalid "
     "replicas), else zero the region, copy the block, recompute the CRC and write every replica once.",
     "Node #0&#x2019;s genesis, once per chain: <code>process_genesis</code> &#x2192; the durable chain-config commit. Worked through in figure 2.",
     ["Before: a decoded <code>ControlRecord</code> (with its 2&#xA0;KB block), a <code>Block::from_bytes</code> copy, then a record-level write "
      "&#x2014; 17&#xA0;232&#xA0;B on Schnorr&#x2019;s peak."],
     scrut("risk", "&#x26A0;", "Safety-critical flash code; the bytes are the contract.",
           "Verify against figure 2: the tail and the None region zeroed on every path, the CRC range <code>[..CP_CRC32_OFFSET]</code>, "
           "the re-read validated before anything is written, refusals repairing only the invalid replicas. "
           "<code>chain_config_write_matches_the_record_level_pages</code> compares whole pages of all three replicas with "
           "<code>serialize_control_record</code> over a zeroed page; six mutants (offset, tail, region, refusal repair, priority, "
           "re-validation) all fail the tests."), True, "diff"),
    # chain-types
    (CT, "src/block.rs", "build_signed", [MOD_T, T_GEN],
     "Now a thin wrapper: a zeroed <code>Block</code>, then <code>build_signed_into</code>.",
     "Every block build that wants an owned value (tests, and later the proposer).",
     ["The body moved to <code>build_signed_into</code> (next card); the wrapper zeroes 2&#xA0;KB twice (dismissed: negligible, no production caller today)."],
     E, True, "diff"),
    (CT, "src/block.rs", "build_signed_into", [ADD_T, T_GEN],
     "The former <code>build_signed</code> body, writing <code>out</code> instead of a local: zero the buffer, write the header and payload, "
     "hash, sign, store the signature, set <code>len</code>.",
     "Genesis blocks #0 and #1, built straight into the value <code>process_genesis</code> returns.",
     [], scrut("warn", "&#x25B2;", "A new public API in a shared crate.",
               "Its doc promises <code>out</code> unchanged on <code>Err</code>; both refusals return before <code>data.fill(0)</code>, and "
               "the test checks both (a check moved after the fill fails it)."), True, "moved:build_signed"),
    # blockchain
    (BC, "src/api/genesis.rs", "process_genesis", [MOD_T, T_GEN, T_REV],
     "Checks 1&#x2013;4 and the content-size check unchanged in order; then the return value is built once and filled by "
     "<code>build_and_commit_genesis</code>; every path returns that one value.",
     "Node #0&#x2019;s <code>/G_</code>, through the runtime&#x2019;s <code>found_chain</code> (inlined there).",
     ["The body after the storage probe moved to <code>build_and_commit_genesis</code> (next card); it is elided here behind the marker."],
     scrut("warn", "&#x25B2;", "Refusal order and contract.",
           "The nine refusals keep their order (AC2); block #0 is built before the content-load refusal, which cannot change the outcome "
           "(it cannot be refused). The value is moved once into the caller&#x2019;s slot: <code>found_chain</code> holds two "
           "<code>Result&lt;GenesisBlocks&gt;</code> (8&#xA0;352&#x2013;8&#xA0;360&#xA0;B), accepted by the Project Lead (DEC-301)."), True, "head:let node_zero_public_key"),
    (BC, "src/api/genesis.rs", "build_and_commit_genesis", [MOV_T, T_GEN],
     "The rest of genesis, moved from <code>process_genesis</code>: the two in-place build steps, the size-limit check, the derivation, "
     "the three storage writes, the tree.",
     "Called once by <code>process_genesis</code>.",
     ["Shown against the old <code>process_genesis</code> body it came from: apart from the build steps, only <code>block_0</code> &#x2192; "
      "<code>blocks.block_zero</code> renames."], E, True, "movedtail:process_genesis:let node_zero_public_key"),
    (BC, "src/api/genesis.rs", "genesis_block_one", [ADD_T, T_GEN],
     "Block #1: frames the content with node #0&#x2019;s signature, loads it tentatively, builds and signs it into <code>out</code>.",
     "<code>build_and_commit_genesis</code>; the code came from the old <code>process_genesis</code> (deleted lines in the previous card).",
     [], E, False, "add"),
    (BC, "src/api/genesis.rs", "unbuilt_genesis", [ADD_T, T_GEN],
     "Two header-only blocks: the value the steps fill.", "<code>process_genesis</code>, once.",
     ["An <code>unreachable!</code> if <code>Block::from_bytes</code> ever refused a version-1 header; every genesis test would fail first."], E, False, "add"),
    (BC, "src/api/genesis.rs", "genesis_block_zero", [MOD_T, T_GEN],
     "Builds block #0 into <code>out</code>; out of line.", "<code>build_and_commit_genesis</code> and the <code>genesis_zero_block</code> test fixture.", [], E, True, "diff"),
    (BC, "src/api/evidence.rs", "verify_evidence_aggregate", [MOD_T, T_EVI],
     "The signer-key array is initialized in place.", "The FR3 pass and intake when a block carries approval evidence; bls-min-sig&#x2019;s deepest path (figure 1).",
     [], E, True, "diff"),
]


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
        tail_html = ""
        if mode == "add":
            assert unit not in old_u, unit
            o, kind = [], "added"
        elif mode == "diff":
            o, kind = old_u[unit][1], "modified"
        elif mode.startswith("moved:"):
            o, kind = old_u[mode.split(":")[1]][1], "moved + modified (vs. old %s)" % mode.split(":")[1]
        elif mode.startswith("head:"):
            old = old_u[unit][1]
            k = next(i for i, l in enumerate(old) if mode.split(":", 1)[1] in l)
            o, kind = old[:k] + [old[-1]], "modified"
        elif mode.startswith("movedtail:"):
            _, src, pat = mode.split(":", 2)
            old = old_u[src][1]
            k = next(i for i, l in enumerate(old) if pat in l)
            o, kind = old[k:], "moved + modified (vs. the old %s body)" % src
        assert o != n, unit
        seq = diff_seq(o, n)
        a, d = counts(seq)
        code = render_seq(seq, collapse)
        if mode.startswith("head:"):
            # the moved remainder sits between the last changed line and the closing brace
            code = render_seq(seq[:-1], collapse) + ('<div class="cl el" data-tip="%s">%s</div>'
                                                     % (attr("The old body from this point on moved to build_and_commit_genesis: next card."),
                                                        esc("        old body continues in build_and_commit_genesis"))) + render_seq(seq[-1:])
        out.append(card("%s &#xB7; +%d &#x2212;%d" % (kind, a, d), unit, tags, what, why, notes, code,
                        "%s:%d &#xB7; whole item%s, %s &#x2192; %s" % (path, s + 1, ", unchanged runs collapsed" if collapse else "",
                                                                     BASE[repo], HEAD[repo]), sc))
    return "".join(out)


EXTRA = {
    (ST, "src/backend_rp2040.rs"): [hunk_card(ST, "src/backend_rp2040.rs", "modified", "MockFlash: flip_read seam", [MOD_T, T_SEAM, T_REV],
                                              "A <code>cfg(test)</code> field and a branch in <code>read</code> that flip one byte of one later read.",
                                              "Only the disturbed re-read test uses it; the firmware and the simulator build without it.",
                                              lambda h: "flip_read" in h)],
    (ND, "src/main.rs"): [hunk_card(ND, "src/main.rs", "modified", "MAX_NODES", [MOD_T, T_FIT],
                                    "1000 / 258 / 211 (was 800 / 240 / 95).", "The board&#x2019;s capacity profile, per scheme.", lambda h: True)],
    (ND, "tools/footprint/probe/src/main.rs"): [hunk_card(ND, "tools/footprint/probe/src/main.rs", "modified", "PROFILE_MAX_NODES", [MOD_T, T_FIT],
                                                          "Kept in step with the node.", "The probe&#x2019;s <code>Blockchain</code> must match the node&#x2019;s.",
                                                          lambda h: True)],
}


def file_cards(repo, path):
    return unit_cards(repo, path) + "".join(EXTRA.get((repo, path), []))


# --------------------------------------------------------------------------- footprint
FP = json.load(open(FPJ, encoding="utf-8"))
SCHEMES = ("schnorr", "bls-min-sig", "bls-min-pk")
LIMIT = FP["after"]["schnorr"]["budget"]["limit"]
assert LIMIT == 270336
F121 = json.load(open(WS + "/story-12-1-review.footprint.json", encoding="utf-8"))["after"]
assert all(FP["before"][s] == F121[s] for s in SCHEMES), "before is not 12.1's after"


def profile(ref, path):
    src = "\n".join(show(ND, ref, path))
    return {s: int(re.search(r'#\[cfg\(feature = "%s"\)\]\nconst (?:PROFILE_)?MAX_NODES: usize = (\d+);' % s, src).group(1)) for s in SCHEMES}


PROF_B = profile(BASE[ND], "src/main.rs")
PROF_A = profile(HEAD[ND], "src/main.rs")
assert PROF_A == profile(HEAD[ND], "tools/footprint/probe/src/main.rs") == {"schnorr": 1000, "bls-min-sig": 258, "bls-min-pk": 211}
assert PROF_B == {"schnorr": 800, "bls-min-sig": 240, "bls-min-pk": 95}
for s in SCHEMES:
    a = FP["after"][s]
    assert a["budget"]["stack_ok"] and a["budget"]["margin"] >= 0 and a["budget"]["max_nodes_fit"] >= PROF_A[s], s
    assert a["budget"]["stack_required"] == -(-a["node"]["peak"] * 5 // 4), s

FP_ROWS = [
    ("Binary size (flash)", lambda x: x["node"]["flash"], "lower"),
    ("Static RAM (<code>.data + .bss + .uninit</code>)", lambda x: x["node"]["ram_static"], "lower"),
    ("&#xA0;&#xA0;RAM without stack (static minus <code>CORE1_STACK</code>)", lambda x: x["estimate"]["ram_other"], "lower"),
    ("&#xA0;&#xA0;blockchain task <code>POOL</code> (the <code>Blockchain</code> + argument copies)", lambda x: x["node"]["chain_pool"], "lower"),
    ("&#xA0;&#xA0;pool overhead (<code>POOL</code> &#x2212; probe <code>SLOT</code>)", lambda x: x["budget"]["pool_overhead"], "lower"),
    ("Core 1 stack reservation (<code>CORE1_STACK</code>)", lambda x: x["node"]["core1_stack"], "lower"),
    ("Blockchain stack peak (node ELF, from the task poll)", lambda x: x["node"]["peak"], "lower"),
    ("&#xA0;&#xA0;task poll frame (its first frame)", lambda x: x["node"]["poll_frame"], "lower"),
    ("Core 0 main stack required (1.25 &#xD7; peak)", lambda x: x["budget"]["stack_required"], "lower"),
    ("Core 0 main stack available", lambda x: x["budget"]["main_stack_available"], "higher"),
    ("264&#xA0;KB margin", lambda x: x["budget"]["margin"], "higher"),
    ("<code>MAX_NODES</code> profile", None, "higher"),
    ("Largest <code>MAX_NODES</code> that fits", lambda x: x["budget"]["max_nodes_fit"], "higher"),
]
for ep in FP["after"]["schnorr"]["blockchain"]["stack"]:
    FP_ROWS.append(("probe entry point: <code>%s</code>" % ep, lambda x, ep=ep: x["blockchain"]["stack"][ep], "lower"))


def footprint_rows():
    out = []
    for label, f, better in FP_ROWS:
        cells = []
        for s in SCHEMES:
            b, a = FP["before"][s], FP["after"][s]
            x, y = (PROF_B[s], PROF_A[s]) if f is None else (f(b), f(a))
            cells.append(fp_cell(x, y, better, "B" if f is not None and "fits" not in label else "", False))
        out.append("<tr><td>%s</td>%s</tr>" % (label, "".join(cells)))
    return "".join(out)


# --------------------------------------------------------------------------- figure 1: node #0's deepest stack path, before / after
PATHS_B = _consts(WS + "/story-12-1-review.gen.py", ("PATHS",))["PATHS"]
# Computed for this page (module docstring); names demangled, hashes dropped, generic arguments shortened.
PATHS_A = {
    "schnorr": [
        (4032, "embassy_executor::raw::TaskStorage<F>::poll"),
        (8360, "moonblokz_node_runtime::found_chain"),
        (4344, "<Rp2040Backend<_> as StorageTrait>::load_control_data"),
        (6528, "Rp2040Backend<_>::load_primary_control_record_and_repair"),
        (4224, "Rp2040Backend<_>::read_control_record_from_replica"),
        (2048, "moonblokz_chain_types::block::Block::from_bytes"),
        (48, "panic tail: copy_from_slice / len_mismatch_fail / panic_fmt / rust_begin_unwind / rp2040_hal::reset (16 + 4 x 8 B)"),
    ],
    "bls-min-sig": [
        (4120, "embassy_executor::raw::TaskStorage<F>::poll"),
        (4592, "moonblokz_node_runtime::restore"),
        (192, "acquisition::<impl Blockchain<..>>::drive_dominant_chain_acquisition"),
        (4744, "acquisition::<impl Blockchain<..>>::run_processing_pass"),
        (48, "evidence::<impl Blockchain<..>>::judge_evidence_step"),
        (904, "evidence::<impl Blockchain<..>>::judge_evidence"),
        (8840, "evidence::<impl Blockchain<..>>::verify_evidence_aggregate"),
        (336, "<bls_zkcrypto_signer::PublicKey as PublicKeyTrait>::new"),
        (432, "<bls_zkcrypto_signer::MinSig as Variant>::parse_key"),
        (18024, "bls12_381::g2::G2Affine::from_compressed"),
        (3144, "bls12_381::g2::G2Projective::add"),
        (552, "bls12_381 field tail: Fp2::mul / Fp::sum_of_products / Fp::subtract_p (240 + 200 + 112 B)"),
    ],
    "bls-min-pk": [
        (3976, "embassy_executor::raw::TaskStorage<F>::poll"),
        (8352, "moonblokz_node_runtime::found_chain"),
        (4096, "genesis::<impl Blockchain<..>>::genesis_block_one"),
        (184, "moonblokz_chain_types::block::BlockBuilder::build_signed_into"),
        (24, "<bls_zkcrypto_signer::Crypto as CryptoTrait>::sign"),
        (9488, "<bls_zkcrypto_signer::MinPk as Variant>::sign"),
        (3224, "moonblokz_crypto::bls_zkcrypto_signer::hash_g2"),
        (1408, "bls12_381::hash_to_curve::map_g2::<impl MapToCurve for G2Projective>::map_to_curve"),
        (26288, "bls12_381::hash_to_curve::map_g2::map_to_curve_simple_swu"),
        (864, "bls12_381 field tail: Iterator::fold / Fp2::square / Fp::mul / Fp::subtract_p (232 + 184 + 336 + 112 B)"),
    ],
}
for s in SCHEMES:
    assert sum(f for f, _ in PATHS_B[s]) == FP["before"][s]["node"]["peak"], s
    assert sum(f for f, _ in PATHS_A[s]) == FP["after"][s]["node"]["peak"], s
    assert PATHS_A[s][0][0] == FP["after"][s]["node"]["poll_frame"], s


def _recheck():
    sd = ND + "/tools/footprint/stack_depth.py"
    done = []
    for s in SCHEMES:
        dis = "%s/np-%s/node.dis" % (NP, s)
        if not os.path.exists(dis):
            continue
        txt = open(dis).read()
        roots = sorted(set(re.findall(r"^[0-9a-f]+ <(\S*(?:TaskStorage\$LT\$F\$GT\$4poll|__blockchain_task_task_inner_function\S*closure)\S*)>:$", txt, re.M)))
        out = subprocess.check_output([sys.executable, "-I", sd, dis] + roots, text=True)
        d = max(int(x) for x in re.findall(r"worst-case (\d+) B", out))
        assert d == FP["after"][s]["node"]["peak"], (s, d)
        done.append(s)
    return done


RECHECKED = _recheck()

# Hardware (Story 12.1 run and the Story 12.2 AC5 run), painted Core 0 high-water marks; checked against results.md.
HWR = {"schnorr": dict(g12=37868, g=27596, r12=25888, r=25856, gt="3.0 s", rt="1 s"),
       "bls-min-sig": dict(g12=46768, g=36464, r12=37552, r=37552, gt="64.8 s", rt="66 s"),
       "bls-min-pk": dict(g12=66200, g=57952, r12=48168, r=48168, gt="81.5 s", rt="72 s")}
_RES = open(HW + "/results.md", encoding="utf-8").read()
_R122 = _RES[_RES.index("## Story 12.2 AC5 hardware smoke"):]
for s, h in HWR.items():
    row = next(l for l in _R122.split("\n") if l.startswith("| %s |" % s))
    for k in ("g", "r", "g12", "r12"):
        assert "{:,}".format(h[k]).replace(",", " ") in row, (s, k)
    assert h["gt"] in row and h["rt"] in row, s


def kind_of(name):
    if "TaskStorage" in name:
        return "k-node", "task poll"
    if any(k in name for k in ("Rp2040Backend", "Block::from_bytes", "panic tail")):
        return "k-c1", "storage"
    if any(k in name for k in ("bls12_381", "bls_zkcrypto", "hash_g2", "MinPk", "MinSig", "build_signed")):
        return "k-stk", "signing / curve"
    return "k-bc", "runtime / blockchain"


def path_bar(path, side, s):
    total = sum(f for f, _ in path)
    mx = max(sum(f for f, _ in PATHS_B[x]) for x in SCHEMES)
    cells = "".join('<i class="%s" style="width:%.3f%%" data-tip="%s">%s</i>'
                    % (kind_of(n)[0], 100.0 * f / mx, attr("%s B: %s (%s)" % ("{:,}".format(f).replace(",", " "), n, kind_of(n)[1])),
                       esc(short_name(n)) if f / mx > 0.075 else "") for f, n in path)
    rest = 100.0 * (mx - total) / mx
    h = HWR[s]
    hw = "genesis %s / restart %s" % ((nb(h["g12"]), nb(h["r12"])) if side == "before" else (nb(h["g"]), nb(h["r"])))
    return ('<div class="brow"><div class="sbl"><b>%s</b><small>%s</small></div><div class="trk">%s<i style="width:%.3f%%;background:transparent"></i></div>'
            '<div class="bnum">static <b>%s&#xA0;B</b><br>painted: %s&#xA0;B</div></div>'
            % (side, "Story 12.1 (main)" if side == "before" else "Story 12.2", cells, rest, nb(total), hw))


def short_name(n):
    n = re.sub(r"<impl [^>]*>+::", "", n)
    return n.split("::")[-1].split(" ")[0].rstrip(">")


def figure1():
    out = []
    for s in SCHEMES:
        out.append('<div class="grp">%s &#x2014; %s</div>' % (s, {"schnorr": "node #0&#x2019;s genesis: <code>/G_</code> &#x2192; the storage",
                                                                  "bls-min-sig": "boot: the FR3 restore pass &#x2192; an evidence block&#x2019;s aggregate",
                                                                  "bls-min-pk": "node #0&#x2019;s genesis: signing block #1 (hash to G2)"}[s]))
        out.append(path_bar(PATHS_B[s], "before", s))
        out.append(path_bar(PATHS_A[s], "after", s))
    return '<div class="bars">%s</div>' % "".join(out)


def stack_tables():
    out = []
    mx = max(f for s in SCHEMES for f, _ in PATHS_A[s])
    for s in SCHEMES:
        rows = []
        for f, n in PATHS_A[s]:
            tail = "tail:" in n
            rows.append('<tr%s><td class="num">%s</td><td><span class="mb"><i style="width:%.1f%%"></i></span></td><td class="fn">%s</td><td class="role">%s</td></tr>'
                        % (' class="tail"' if tail else "", nb(f), 100.0 * f / mx, esc(n), ROLE.get(short_name(n), "") if not tail else "Small frames below the last large one."))
        rows.append('<tr class="sum"><td class="num">%s</td><td></td><td>= node-ELF peak; &#xD7; 1.25 = %s&#xA0;B required</td><td></td></tr>'
                    % (nb(FP["after"][s]["node"]["peak"]), nb(FP["after"][s]["budget"]["stack_required"])))
        out.append('<div><div class="strip-h">%s &#x2014; after, deepest root <code>TaskStorage&lt;F&gt;::poll</code></div>'
                   '<div class="scroll"><table class="stk fld"><thead><tr><th class="num">frame B</th><th></th><th>function</th><th>what the frame holds</th></tr></thead>'
                   '<tbody>%s</tbody></table></div></div>' % (s, "".join(rows)))
    return '<div class="stkcols">%s</div>' % "".join(out)


ROLE = {
    "poll": "The blockchain task&#x2019;s poll (<code>blockchain_task</code> + <code>run</code> inlined): argument copies, select state.",
    "found_chain": "<code>process_genesis</code> inlined: two <code>Result&lt;GenesisBlocks&gt;</code> (the value and the caller&#x2019;s slot, ~4&#xA0;KB each). Was 18.6&#xA0;KB.",
    "load_control_data": "The genesis storage probe (<code>StorageNotInitialized</code>): one decoded <code>ControlData</code>.",
    "load_primary_control_record_and_repair": "The decoded <code>ControlRecord</code> (its 2&#xA0;KB block inside). Now the deepest Schnorr path: the probe, not the write.",
    "read_control_record_from_replica": "The deserialized record, decoded from <code>page_buffer</code>.",
    "from_bytes": "The returned 2&#xA0;KB <code>Block</code>.",
    "restore": "<code>initialize_from_storage</code> inlined.",
    "run_processing_pass": "The FR3 pass over the stored chain.",
    "verify_evidence_aggregate": "The aggregate&#x2019;s public keys, now built in place: was 13&#xA0;408&#xA0;B (DEC-302).",
    "from_compressed": "Decompressing a G2 public key (bls-min-sig): the scheme&#x2019;s floor.",
    "genesis_block_one": "The framed payload (1&#xA0;984&#xA0;B) and the builder; was 8&#xA0;144&#xA0;B before <code>build_signed_into</code>.",
    "build_signed_into": "Signs into the caller&#x2019;s block: no 2&#xA0;KB local (was <code>build_signed</code>, 2&#xA0;216&#xA0;B).",
    "sign": "min-pk signatures live in G2: hash the message to G2, multiply.",
    "map_to_curve_simple_swu": "The single largest frame in any build (26.3&#xA0;KB): bls12_381 at <code>opt-level &quot;z&quot;</code>, kept (DEC-298).",
}

# --------------------------------------------------------------------------- figure 2: the byte-level write, on the test fixture
_STSRC = "\n".join(show(ST, HEAD[ST], "src/backend_rp2040.rs"))
_CTSRC = "\n".join(show(CT, HEAD[CT], "src/block.rs"))
_CRYPTO = open(WS + "/moonblokz-crypto-lib/src/lib.rs", encoding="utf-8").read()
_LIB = "\n".join(show(ST, HEAD[ST], "src/lib.rs"))
for d in ("const CP_VERSION_OFFSET: usize = 0;", "const CP_PRIVATE_KEY_SIZE_OFFSET: usize = CP_VERSION_OFFSET + 1;",
          "const CP_PRIVATE_KEY_OFFSET: usize = CP_PRIVATE_KEY_SIZE_OFFSET + 1;",
          "const CP_OWN_NODE_ID_OFFSET: usize = CP_PRIVATE_KEY_OFFSET + PRIVATE_KEY_SIZE;",
          "const CP_INIT_PARAMS_SIZE_OFFSET: usize = CP_OWN_NODE_ID_OFFSET + 4;",
          "const CP_INIT_PARAMS_OFFSET: usize = CP_INIT_PARAMS_SIZE_OFFSET + 1;",
          "const CP_MAX_BLOCK_SIZE_OFFSET: usize = CP_INIT_PARAMS_OFFSET + INIT_PARAMS_SIZE;",
          "const CP_CHAIN_CONFIG_OFFSET: usize = CP_MAX_BLOCK_SIZE_OFFSET + 4;",
          "const CP_CRC32_OFFSET: usize = CP_CHAIN_CONFIG_OFFSET + MAX_BLOCK_SIZE;",
          "const CONTROL_PLANE_ENTRY_SIZE: usize = CP_CRC32_OFFSET + 4;", "pub const FLASH_PAGE_SIZE: usize = 4096;"):
    assert d in _STSRC, d
PKS = int(re.search(r"pub const PRIVATE_KEY_SIZE: usize = (\d+);", _CRYPTO).group(1))
SIG_SCHNORR = int(re.search(r'feature = "schnorr"\)\]\n///[^\n]*\npub const SIGNATURE_SIZE: usize = (\d+);', _CRYPTO).group(1))
IPS = int(re.search(r"pub const INIT_PARAMS_SIZE: usize = (\d+);", _LIB).group(1))
MBS = int(re.search(r'feature = "block-size-2016"\)\]\npub const MAX_BLOCK_SIZE: usize = (\d+);', _CTSRC).group(1))
SIGOFF = int(re.search(r"const SIGNATURE_OFFSET: usize = (\d+);", _CTSRC).group(1))
NCP = int(re.search(r"pub const CONTROL_PLANE_COUNT: usize = (\d+);", _LIB).group(1))
O_NODE = 1 + 1 + PKS
O_CFG = O_NODE + 4 + 1 + IPS + 4
O_CRC = O_CFG + MBS
ENTRY = O_CRC + 4
PG_SIZE = 4096
HDR = SIGOFF + SIG_SCHNORR          # HEADER_SIZE under the tests' schnorr feature
TBLK = HDR + 10
assert (PKS, IPS, MBS, NCP, ENTRY, HDR) == (32, 100, 2016, 3, 2163, 122), (PKS, IPS, MBS, NCP, ENTRY, HDR)
_T = "\n".join(show(ST, HEAD[ST], "src/backend_rp2040.rs")[_STSRC.split("\n").index("mod tests {"):])
for frag in ("fn chain_config_write_matches_the_record_level_pages()", ".init([7u8; PRIVATE_KEY_SIZE], 4, [9u8; INIT_PARAMS_SIZE])",
             "flash.data[replica(0) + CP_OWN_NODE_ID_OFFSET] ^= 0xFF;", ".fill(0xA5);", "flash.data[region + 1..region + MAX_BLOCK_SIZE].fill(0x5A);",
             "let mut bytes = [0u8; moonblokz_chain_types::HEADER_SIZE + 10];", "bytes[moonblokz_chain_types::HEADER_SIZE..].fill(0x3C);",
             "fn chain_config_already_set_still_repairs_invalid_replicas()", "fn chain_config_write_refuses_a_disturbed_reread()"):
    assert frag in _T, frag


def strip(segs):
    """segs: (class, label, from, to, tip)"""
    out = []
    for c, lab, a, b, tip in segs:
        w = max(100.0 * (b - a) / PG_SIZE, 1.1)
        out.append('<i class="%s" style="width:%.3f%%" data-tip="%s">%s</i>' % (c, w, attr("[%d, %d) %d B: %s" % (a, b, b - a, tip)), esc(lab) if w > 7 else ""))
    tot = sum(max(100.0 * (b - a) / PG_SIZE, 1.1) for _, _, a, b, _ in segs)
    return '<div class="trk" style="width:%.2f%%">%s</div>' % (min(100.0, tot), "".join(out))


def page_row(name, sub, segs, note):
    return ('<div class="pg"><div class="sbl"><b>%s</b><small>%s</small></div><div>%s</div><div class="bnum">%s</div></div>'
            % (name, sub, strip(segs), note))


def figure2():
    F = (0, O_CFG)
    hdr_ok = ("seg-hdr", "entry fields", F[0], F[1], "version, key size, the private key, own_node_id, init params size and bytes, max block size: valid")
    hdr_bad = ("seg-bad", "own_node_id flipped", F[0], F[1], "the test flips the own_node_id byte at offset %d: the CRC no longer matches (Corrupted)" % O_NODE)
    reg_none = ("seg-zero", "config: None", O_CFG, O_CRC, "the chain-config region: first byte 0 = None, zero behind it")
    reg_junk = ("seg-junk", "None + 0x5A behind byte 0", O_CFG, O_CRC, "first byte 0 = None, but 0x5A in the rest, under a recomputed (valid) CRC: a None entry reads only the first byte")
    crc_ok = ("seg-ok", "CRC", O_CRC, ENTRY, "CRC32 over [0, %d)" % O_CRC)
    tail0 = ("seg-zero", "tail (zero)", ENTRY, PG_SIZE, "the page tail, outside the CRC")
    tailj = ("seg-junk", "tail 0xA5", ENTRY, PG_SIZE, "garbage in the source page's tail, outside the CRC: must not spread")
    newblk = ("seg-new", "block", O_CFG, O_CFG + TBLK, "the block's %d bytes (HEADER_SIZE %d + 10 payload bytes 0x3C)" % (TBLK, HDR))
    newzero = ("seg-zero", "zeroed", O_CFG + TBLK, O_CRC, "the rest of the region, zeroed")
    newcrc = ("seg-crc", "CRC", O_CRC, ENTRY, "recomputed: CRC32 over [0, %d)" % O_CRC)
    rows = []
    rows.append('<div class="step">1. On flash before the call <small>(the fixture: init with key [7; 32], node id 4, init params [9; 100]; then the test damages replicas 0 and 1)</small></div>')
    rows.append(page_row("replica 0", "page 0", [hdr_bad, reg_none, crc_ok, tail0], "CRC mismatch &#x2192; <b>Corrupted</b>"))
    rows.append(page_row("replica 1", "page 1", [hdr_ok, reg_junk, crc_ok, tailj], "valid (None) &#x2014; garbage behind byte 0 and in the tail"))
    rows.append(page_row("replica 2", "page 2", [hdr_ok, reg_none, crc_ok, tail0], "valid (None)"))
    rows.append('<div class="step">2. Classify every replica, one read each, with the shared validator <small>(<code>classify_control_replicas</code>)</small></div>')
    rows.append('<p class="dia-c" style="margin:2px 0 0">invalid = [true, false, false]; source = the first valid = <b>replica 1</b>. '
                'With none valid: Incompatible &gt; Corrupted &gt; Uninitialized.</p>')
    rows.append('<div class="step">3. Re-read replica 1 into <code>page_buffer</code> and validate it again <small>(review patch: a disturbed read stops here, nothing written)</small></div>')
    rows.append(page_row("page_buffer", "source = replica 1", [hdr_ok, reg_junk, crc_ok, tailj], "validated again"))
    rows.append('<div class="step">4. Patch in <code>page_buffer</code> <small>(not AlreadySet: region byte %d is 0; the block parses, so no 213)</small></div>' % O_CFG)
    rows.append(page_row("page_buffer", "patched", [hdr_ok, newblk, newzero, newcrc, tail0],
                         "tail [%d, %d) zeroed; region zeroed, block copied; CRC recomputed" % (ENTRY, PG_SIZE)))
    rows.append('<div class="step">5. Write: erase + program every replica once <small>(replica 0 is repaired by this same write)</small></div>')
    for i in range(NCP):
        rows.append(page_row("replica %d" % i, "page %d" % i, [hdr_ok, newblk, newzero, newcrc, tail0],
                             "= <code>serialize_control_record</code> of the updated record over a zeroed page"))
    rows.append('<div class="step">Refusal path <small>(<code>chain_config_already_set_still_repairs_invalid_replicas</code>: a configuration is already set, replica 0 corrupted, replica 1&#x2019;s tail 0xA5)</small></div>')
    setreg = ("seg-old", "config: set", O_CFG, O_CRC, "a configuration is already stored: region byte %d is non-zero" % O_CFG)
    rows.append(page_row("replica 0", "written", [hdr_ok, setreg, crc_ok, tail0], "repaired with the source page (tail zeroed), then <b>AlreadySet</b>"))
    rows.append(page_row("replica 1, 2", "untouched", [hdr_ok, setreg, crc_ok, tailj], "valid replicas are not written (replica 1 keeps its 0xA5 tail)"))
    return "".join(rows)


# --------------------------------------------------------------------------- worked examples
GEN_VARIANTS = [
    ("Story 12.1 (main)", "the two owned blocks, the framed payload and both builders, all inlined", "18&#xA0;616 / 18&#xA0;664", "&#x2014;"),
    ("two out-of-line steps, each returning a <code>Block</code>", "owned locals + the <code>GenesisBlocks</code> + the returned <code>Result</code>", "12&#xA0;368", "8&#xA0;144"),
    ("<code>Result&lt;GenesisBlocks&gt;</code> filled through <code>&amp;mut</code>", "placeholder blocks assembled in the frame, then the final copy", "8&#xA0;424", "8&#xA0;144"),
    ("+ <code>unbuilt_genesis()</code> out of line, every path returns the one local", "the value + the caller&#x2019;s slot (the safe-Rust floor)", "8&#xA0;392", "8&#xA0;144"),
    ("+ <code>build_signed_into</code> (chain-types)", "the same; the step no longer holds a returned block or a moved builder", "8&#xA0;392", "4&#xA0;096"),
    ("final, after the review fixes", "the same", "8&#xA0;360 / 8&#xA0;352", "4&#xA0;096"),
]
assert PATHS_A["schnorr"][1][0] == 8360 and PATHS_A["bls-min-pk"][1][0] == 8352 and PATHS_A["bls-min-pk"][2][0] == 4096


def gen_table():
    rows = "".join('<tr><td>%s</td><td>%s</td><td class="num">%s</td><td class="num">%s</td></tr>' % r for r in GEN_VARIANTS)
    return ('<table class="fld var"><thead><tr><th>variant (in development order)</th><th>what <code>found_chain</code> holds</th>'
            '<th class="num"><code>found_chain</code> B</th><th class="num">block #1 step B (min-pk)</th></tr></thead><tbody>%s</tbody></table>' % rows)


FLASH_FN = [(-1308, "moonblokz_node_runtime::found_chain", "process_genesis no longer inlines the block builds"),
            (844, "genesis::genesis_block_zero", "now out of line (it was inlined into found_chain)"),
            (-492, "BlockBuilder::build_signed", "now a wrapper"),
            (412, "BlockBuilder::build_signed_into", "the moved build"),
            (348, "<&mut T as StorageTrait>::set_chain_configuration", "the byte-level write, inlined into the forwarding impl"),
            (348, "genesis::genesis_block_one", "new step"),
            (228, "step::derive_b..", "LTO inlining shift"),
            (-188, "Rp2040Backend::read_control_record_from_replica", "the checks moved into the validator"),
            (168, "Rp2040Backend::validate_control_entry", "the shared validator"),
            (144, "genesis::unbuilt_genesis", "new"),
            (56, "Rp2040Backend::read_page", "inlining shift"),
            (54, "Rp2040Backend::classify_control_replica", "new")]


def flash_table():
    rows = "".join('<tr><td class="num %s">%s%s</td><td class="fn">%s</td><td>%s</td></tr>'
                   % ("worse" if d > 0 else "better", "+" if d > 0 else "&#x2212;", nb(abs(d)), esc(n), w) for d, n, w in FLASH_FN)
    return ('<table class="fld var"><thead><tr><th class="num">.text B</th><th>function</th><th>why</th></tr></thead><tbody>%s</tbody></table>' % rows)


def hw_table():
    rows = []
    for s in SCHEMES:
        h = HWR[s]
        rows.append('<tr><td>%s</td><td class="num better">%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td>'
                    '<td class="num">%s</td><td>%s</td><td>%s</td><td class="ok">genesis, reset, <code>ResumedReady</code>; no WARN / ERROR</td></tr>'
                    % (s, nb(h["g"]), nb(h["g12"]), nb(FP["after"][s]["node"]["peak"]), nb(FP["after"][s]["budget"]["stack_required"]),
                       nb(h["r"]), nb(h["r12"]), h["gt"], h["rt"]))
    return ('<table class="fld"><thead><tr><th>scheme</th><th class="num">genesis peak</th><th class="num">12.1</th><th class="num">static peak</th>'
            '<th class="num">required</th><th class="num">restart peak</th><th class="num">12.1</th><th>genesis</th><th>restart</th><th>result</th></tr></thead>'
            '<tbody>%s</tbody></table>' % "".join(rows))


# --------------------------------------------------------------------------- API, ACs, findings, tests
API_ROWS = [
    ("<code>BlockBuilder::build_signed_into(&amp;self, crypto, out: &amp;mut Block) -&gt; Result&lt;(), BlockError&gt;</code>", "new, public (chain-types)",
     "Builds and signs into a caller&#x2019;s block; <code>out</code> unchanged on <code>Err</code>.", "Story 12.2 (DEC-301)"),
    ("<code>BlockBuilder::build_signed(self, crypto) -&gt; Result&lt;Block, BlockError&gt;</code>", "unchanged signature",
     "Now a wrapper over <code>build_signed_into</code>.", "&#x2014;"),
    ("<code>Blockchain::process_genesis</code>, <code>GenesisBlocks</code>, <code>GenesisRejectReason</code>", "unchanged",
     "Same signature, refusals and order; internally built in place.", "&#x2014;"),
    ("<code>genesis_block_zero(crypto, pk, amount, out: &amp;mut Block)</code>", "changed, <code>pub(super)</code>",
     "Builds into <code>out</code> (was by value); callers: genesis and a test fixture.", "Story 12.2"),
    ("<code>StorageTrait</code>", "unchanged", "Same methods and errors; the rp2040 backend&#x2019;s write path is internal.", "&#x2014;"),
]
AC_ROWS = [
    ("AC1", "Byte-level chain-config write (DEC-299)",
     "One shared validator; classify then re-read; region and tail zeroed; AlreadySet repair then 213; each replica written once; whole-page test + mutants.",
     "storage <code>set_chain_configuration</code>, <code>validate_control_entry</code>, <code>classify_control_replica(s)</code>",
     "the three new storage tests; 6.9 golden <code>control_plane_layout_matches_pre_split_bytes</code>; mutants (offset, tail, region, refusal repair, priority, re-validation)"),
    ("AC2", "Genesis frame shrinks (DEC-301)",
     "Both blocks built in place by two out-of-line steps; refusal order unchanged; budgets: min-pk &#x2264; ~12.5&#xA0;KB above the poll to <code>build_signed</code>, Schnorr residual + probe &#x2264; ~28.4&#xA0;KB.",
     "blockchain <code>process_genesis</code>, <code>build_and_commit_genesis</code>, <code>genesis_block_one</code>, <code>unbuilt_genesis</code>; chain-types <code>build_signed_into</code>",
     "every genesis test unchanged (580 &#xD7; 3 schemes); measured 8&#xA0;352 + 4&#xA0;096 = 12&#xA0;448&#xA0;B (min-pk), 8&#xA0;360 + 17&#xA0;144 = 25&#xA0;504&#xA0;B (Schnorr). Deviation accepted: moved once into the caller&#x2019;s slot."),
    ("AC2b", "Evidence frame shrinks (DEC-302)", "<code>keys</code> built in place.", "blockchain <code>verify_evidence_aggregate</code>",
     "evidence tests unchanged; frame 13&#xA0;408 &#x2192; 8&#xA0;840&#xA0;B"),
    ("AC2c", "No optimization-level change (DEC-298)", "Flash grows only by the diet&#x2019;s own code.", "no manifest in the diff (asserted)",
     "same-path flash +308 / +852 / +416&#xA0;B (worked example 3)"),
    ("AC3", "Re-fit to exactly 1000 / 258 / 211 (DEC-300)", "Board and probe in step; margin &#x2265; 0, <code>stack_ok</code>; JSON saved.",
     "board <code>MAX_NODES</code>, probe <code>PROFILE_MAX_NODES</code>", "<code>footprint.py</code> exits 0 &#xD7; 3: margins 3&#xA0;649 / 4&#xA0;499 / 2&#xA0;857&#xA0;B"),
    ("AC4", "Gates", "Tests, clippy, fmt, Miri, board builds, footprint, mutants.", "all repos",
     "storage <code>run_tests.sh</code>; clippy rp2040 6 (baseline 10) / memory 0; chain-types, blockchain, board clippy 0; Miri <code>init_</code> 6; runtime 7 &#xD7; 3"),
    ("AC5", "Hardware smoke", "Genesis &#x2192; power-cycle &#x2192; <code>ResumedReady</code> per scheme; painted marks; no timing regression.", "RP2040",
     "passed on all three (section Hardware)"),
    ("AC6", "Knowledge base", "DEC-298..302, DEC-297 restored, profile tables, storage write path, index.", "moonblokz-info PR #93", "four commits"),
]
FINDINGS = [
    ("DN1", "warn", "decided", "&#x201C;Both blocks exist exactly once&#x201D; (AC2 / DEC-301) is not met",
     "<code>process_genesis</code> fills a local <code>Result&lt;GenesisBlocks&gt;</code> and moves it once into the caller&#x2019;s slot: "
     "<code>found_chain</code> holds it twice (8&#xA0;392&#xA0;B); the min-pk budget is met with ~0.2&#xA0;KB to spare.",
     "Project Lead: accepted; DEC-301 reworded (built once in place, moved once). A caller-provided slot rejected: a public API change, "
     "changed genesis tests and an empty-block constructor, while DEC-300&#x2019;s exact counts would not grow."),
    ("P1", "risk", "fixed", "The re-read source page was sealed under a fresh CRC without being validated",
     "Found by two reviewers: a disturbed second read would be written, under a valid CRC, to every replica (the private key and node id included).",
     "Validated again before any write; a <code>cfg(test)</code> flip-on-read seam and <code>chain_config_write_refuses_a_disturbed_reread</code> (storage 9303056)."),
    ("P2", "warn", "fixed", "A refusal could spread garbage behind a None region", "Only on the unreachable 213 branch; the record-level path wrote zeros.",
     "The None region is zeroed on every path (9303056)."),
    ("P3", "warn", "fixed", "The replica classification was a hand copy", "The loop and its error priority duplicated <code>load_primary_control_record_and_repair</code>.",
     "One <code>classify_control_replicas</code> for both paths (9303056); the priority-swap mutant fails the tests."),
    ("P4", "info", "fixed", "Block #0 was signed before the cheap size check", "Two signatures (BLS: seconds) spent on a refused genesis.",
     "<code>InitialChainConfigTooLarge</code> checked before anything is built (blockchain 9ba89fc)."),
    ("P5", "info", "fixed", "A comment claimed the returned local is the caller&#x2019;s slot", "Measured, it is copied once.", "Reworded (9ba89fc)."),
    ("P6", "info", "fixed", "Only one of <code>build_signed_into</code>&#x2019;s two refusals was tested", "",
     "The <code>InputTooLarge</code> branch too (chain-types 8a36d40)."),
    ("P7", "info", "fixed", "The refusal-repair test did not check the valid replicas", "", "Replicas 1 and 2 compared byte for byte (9303056)."),
    ("P8", "info", "fixed", "The Dev Agent Record mixed intermediate and final peaks", "", "Final figures in the story record."),
]
DISMISSED = ("16 dismissed: NRVO is not guaranteed (the footprint gate measures the node ELF and fails closed); an I/O error on one replica "
             "aborts (as before); <code>page_buffer</code> held across <code>erase_page</code> / <code>write_page</code> (they borrow only the flash); "
             "<code>BlockView</code> trailing tolerance (the 6.9 goldens pass); bytes the decoder ignores (every entry byte is a field); "
             "<code>block_zero.hash()</code> four times (as before); <code>build_signed</code> zeroes twice (negligible); profile not re-measured "
             "(it is: the JSON); an <code>unreachable!</code> if <code>from_bytes</code> got stricter (every genesis test would fail); "
             "let-chains (edition 2024); the double parse in the decode; disclosed deviations; and comments citing decisions.")


def findings_html():
    return "".join('<article class="finding %s"><header><span class="fid">%s</span><h4>%s</h4><span class="state %s">%s</span>'
                   '</header>%s<p class="res"><span class="lab">Resolution</span>%s</p></article>'
                   % (sev, fid, title, st, st, ("<p>%s</p>" % what) if what else "", res)
                   for fid, sev, st, title, what, res in FINDINGS)


TEST_DESC = {
    (ST, "chain_config_write_matches_the_record_level_pages"):
        ("Short block (HEADER_SIZE + 10), corrupted replica 0, region garbage behind byte 0 and tail garbage in the source: every replica's whole "
         "4096 B page equals serialize_control_record of the updated record over a zeroed page.", "byte-level write (AC1)",
         "offset +1, tail not zeroed, region not zeroed"),
    (ST, "chain_config_already_set_still_repairs_invalid_replicas"):
        ("A second write with replica 0 corrupted: AlreadySet; replica 0 repaired with the source page (tail zeroed); replicas 1 and 2 untouched.",
         "refusal repair (AC1)", "no refusal repair, no tail zeroing"),
    (ST, "chain_config_write_refuses_a_disturbed_reread"):
        ("The re-read after classification is disturbed (one byte flipped): ControlPlaneCorrupted, and the three control pages are unchanged.",
         "re-validation (review P1)", "no re-validation"),
    (CT, "build_signed_into_overwrites_a_longer_block_exactly"):
        ("Built over a block that held a 300 B payload: equal to a fresh build outside the signature, tail zero, signature verifies; both refusals "
         "leave out unchanged.", "in-place build (AC2)", "no zeroing, length check after the fill"),
}


def test_rows():
    out = []
    for repo, path, label in ((ST, "src/backend_rp2040.rs", "storage backend_rp2040.rs"), (CT, "src/block.rs", "chain-types block.rs")):
        old = tests_of(show(repo, BASE[repo], path))
        for name in tests_of(show(repo, HEAD[repo], path)):
            if name in old:
                continue
            d, ac, m = TEST_DESC[(repo, name)]
            out.append('<tr><td class="mono">%s</td><td class="mono">%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (name, label, esc(d), ac, esc(m)))
    assert len(out) == len(TEST_DESC), len(out)
    return "".join(out)


def ns(repo, path):
    a, d = next((x, y) for x, y, p in NS[repo] if p == path)
    return "+%d &#x2212;%d" % (a, d)


FILES = [
    ("f-st", ST, "src/backend_rp2040.rs", "storage src/backend_rp2040.rs", "The byte-level chain-config write and the shared replica classification."),
    ("f-ct", CT, "src/block.rs", "chain-types src/block.rs", "The in-place block build."),
    ("f-gen", BC, "src/api/genesis.rs", "blockchain src/api/genesis.rs", "Genesis blocks built in place."),
    ("f-evi", BC, "src/api/evidence.rs", "blockchain src/api/evidence.rs", "The evidence key array in place."),
    ("f-nd", ND, "src/main.rs", "node-rp2040 src/main.rs", "The restored profile."),
    ("f-probe", ND, "tools/footprint/probe/src/main.rs", "node-rp2040 tools/footprint/probe/src/main.rs", "The probe in step."),
]
COVERED = {(r, p) for _, r, p, _, _ in FILES}
for repo in REPOS:
    for _, _, p in SRC[repo]:
        assert (repo, p) in COVERED or "/tests/" in p, p


def files_html():
    return "".join('<section class="filesec" id="%s"><div class="fh"><h3>%s</h3><span class="badge">%s</span><p>%s</p></div>%s</section>'
                   % (fid, title, ns(repo, path), role, file_cards(repo, path)) for fid, repo, path, title, role in FILES)


TESTFILE_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (SHORTN[r], p, a, d)
                        for r in REPOS for a, d, p in SRC[r] if "/tests/" in p)
KB_ROWS = "".join('<tr><td>#93</td><td class="mono">%s</td><td class="num">+%d &#x2212;%d</td></tr>' % (p, a, d) for a, d, p in NS_KB)
COMMIT_ROWS = "".join('<tr><td>%s</td><td class="mono">%s</td><td>%s</td></tr>' % (r, h, esc(s)) for r, (h, s) in COMMITS + KB_COMMITS)
SIDE_FILES = "".join('<li><a href="#%s">%s</a></li>' % (fid, t) for fid, _, _, t, _ in FILES)
RANGES = " &#xB7; ".join("%s %s &#x2192; %s (PR %s)" % (SHORTN[r], BASE[r], HEAD[r], PR[r]) for r in REPOS)
seg = lambda k: 100.0 * B[k] / B["tot"]

SCHN_PROBE = sum(f for f, n in PATHS_A["schnorr"][2:])
MINPK_TOP = PATHS_A["bls-min-pk"][1][0] + PATHS_A["bls-min-pk"][2][0]
AC_ROWS[1] = AC_ROWS[1][:4] + (AC_ROWS[1][4].replace("8&#xA0;360 + 17&#xA0;144 = 25&#xA0;504", "%s + %s = %s" % (
    nb(PATHS_A["schnorr"][1][0]), nb(SCHN_PROBE), nb(PATHS_A["schnorr"][1][0] + SCHN_PROBE))).replace(
    "8&#xA0;352 + 4&#xA0;096 = 12&#xA0;448", "%s + %s = %s" % (nb(PATHS_A["bls-min-pk"][1][0]), nb(PATHS_A["bls-min-pk"][2][0]), nb(MINPK_TOP))),)
assert MINPK_TOP <= 12800 and PATHS_A["schnorr"][1][0] + SCHN_PROBE <= 28400

PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 12.2 review</title>
__CSS__
</head><body>
<div id="tip"></div>
<div class="layout">
<aside>
  <div class="side-h">Story 12.2</div>
  <ul>
    <li><a href="#top">Overview</a></li>
    <li><a href="#footprint">Node footprint</a></li>
    <li><a href="#essence">What this story is</a></li>
    <li><a href="#api">API surface</a></li>
    <li><a href="#acs">AC &#x2194; code &#x2194; test</a></li>
    <li><a href="#findings">Code review</a></li>
    <li><a href="#hardware">Hardware smoke</a></li>
    <li><a href="#examples">Worked examples</a></li>
  </ul>
  <div class="side-h">Files</div>
  <ul>__SIDEFILES__<li><a href="#f-other">tests, knowledge base</a></li></ul>
  <div class="side-h">Closing</div>
  <ul>
    <li><a href="#tests">Tests</a></li>
    <li><a href="#checklist">Checklist</a></li>
  </ul>
</aside>
<main>
  <section id="top">
    <p class="kicker">storage &#xB7; chain-types &#xB7; blockchain &#xB7; node-rp2040 &#xB7; moonblokz-info &#xB7; NFR1, FR54, DEC-298..302</p>
    <h1>Story 12.2 &#x2014; Node stack diet: the genesis path, the storage chain-config write, the evidence frame</h1>
    <p class="dim" style="margin-top:6px">Status: <b>done</b> &#x2014; code review resolved, hardware smoke passed on all three schemes; the PRs await merge.
      The runtime (<code>moonblokz-node-runtime</code>) is untouched.</p>
    <p class="dim mono" style="margin-top:4px">__RANGES__ &#xB7; KB PR #93</p>
    <div class="stats">
      <div class="stat"><span class="k">source files</span><span class="v">__NFILES__</span><span class="n">4 code repositories; no manifest touched</span></div>
      <div class="stat"><span class="k">lines (source)</span><span class="v">+__ADD__ / &#x2212;__DEL__</span><span class="n">__LOGIC__ production logic</span></div>
      <div class="stat"><span class="k">tests</span><span class="v">+4</span><span class="n">storage __ST0__ &#x2192; __ST1__, chain-types __CT0__ &#x2192; __CT1__ (static <code>#[test]</code>); blockchain __BC1__ unchanged</span></div>
      <div class="stat"><span class="k">clippy</span><span class="v">0 new</span><span class="n">storage rp2040 6 (main 10: the hand-copied loop&#x2019;s warning left with it); others 0</span></div>
      <div class="stat"><span class="k">new unsafe</span><span class="v">0</span><span class="n">asserted over all four diffs</span></div>
      <div class="stat"><span class="k">profiles</span><span class="v">1000 / 258 / 211</span><span class="n">from 800 / 240 / 95; margins 3&#xA0;649 / 4&#xA0;499 / 2&#xA0;857&#xA0;B</span></div>
    </div>
    <div class="budget">
      <div class="bar"><div class="seg add" style="width:__S_CODE__%"></div><div class="seg doc" style="width:__S_DOC__%"></div>
        <div class="seg" style="width:__S_TEST__%;background:var(--muted)"></div><div class="seg misc" style="width:__S_MISC__%"></div></div>
      <div class="legend"><span class="lg"><i class="add"></i>production logic __B_CODE__</span>
        <span class="lg"><i class="doc"></i>doc-comments __B_DOC__</span>
        <span class="lg"><i style="background:var(--muted)"></i>test code __B_TEST__</span>
        <span class="lg"><i class="misc"></i>comments / blank / attributes __B_MISC__</span></div>
      <p class="note">Rust source in the four code repositories. Only the production-logic slice is rendered as diffs below, item by item; long
        doc-comments collapse behind a marker (hover it), and the long functions collapse their unchanged runs. Tests are tabulated; the
        knowledge base is listed.</p>
    </div>
    <div class="callout"><b>Reading order that works.</b> Figure 1 shows what the story is for: node #0&#x2019;s deepest stack path per scheme,
      frame by frame, before and after &#x2014; which frames shrank and which path is deepest now. Figure 2 is the core mechanism: the
      rp2040 chain-config write on the bytes, walked through the real test fixture. Then read <code>set_chain_configuration</code> (the flash
      contract), <code>process_genesis</code> with <code>build_and_commit_genesis</code> (the in-place build and the refusal order), and
      <code>build_signed_into</code> (a new public API).</div>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose">Both sides are the node&#x2019;s own ELF (<code>footprint.py --scheme S</code>, measured in the workspace path).
      <i>Before</i> is Story 12.1&#x2019;s <i>after</i> on <code>main</code> at 800 / 240 / 95 (a same-path rebuild of <code>main</code>
      reproduced its flash byte for byte, so no <code>--base</code> run was needed); <i>after</i> is the final post-review build at
      1000 / 258 / 211. Bytes; from <code>story-12-2-review.footprint.json</code>. Static RAM and the pool grow by design (more nodes);
      the stack falls. Change is tinted by effect: <span style="color:var(--warn)">worse</span> /
      <span style="color:var(--ok)">better</span>. The probe rows are the footprint probe&#x2019;s per-entry-point stack (an opaque
      storage), for continuity.</p>
    <div class="scroll"><table class="fp"><thead>
      <tr><th></th><th class="num grp" colspan="3">schnorr</th><th class="num grp" colspan="3">bls-min-sig</th><th class="num grp" colspan="3">bls-min-pk</th></tr>
      <tr><th>Metric</th>__FPSUB__</tr></thead><tbody>__FOOTPRINT__</tbody></table></div>
  </section>

  <section class="b" id="essence">
    <h2>What this story is</h2>
    <div class="dia">
      <div class="dia-h">Figure 1 &#x2014; node #0&#x2019;s deepest stack path per scheme, frame by frame, before and after</div>
      <div class="strip-legend"><span><i class="k-node"></i>task poll</span><span><i class="k-bc"></i>runtime / blockchain</span>
        <span><i class="k-c1"></i>storage</span><span><i class="k-stk"></i>signing / curve</span></div>
      <div class="scroll">__FIG1__</div>
      <p class="dia-c">Each bar is the worst-case call path from the blockchain task&#x2019;s poll on the node ELF, one segment per frame, to one
        scale (hover a segment). <b>Schnorr:</b> node #0&#x2019;s <code>/G_</code> runs <code>process_genesis</code> (inlined into the runtime&#x2019;s
        <code>found_chain</code>) and then the chain-config write; after the story <code>found_chain</code> is 18&#xA0;616 &#x2192; 8&#xA0;360&#xA0;B
        and the write path no longer the deepest &#x2014; the genesis storage probe is. <b>bls-min-sig:</b> the boot&#x2019;s FR3 pass checking an
        evidence block&#x2019;s aggregate; its key array frame is 13&#xA0;408 &#x2192; 8&#xA0;840&#xA0;B. <b>bls-min-pk:</b> genesis signing block #1,
        whose hash-to-G2 frames (26.3&#xA0;KB) stay: D1 kept the curve crate at <code>opt-level &quot;z&quot;</code>. Right: the static peak, and the
        painted Core 0 high-water marks node #0 reached on the RP2040 in its genesis and in its restart (12.1 run, 12.2 AC5 run): a fresh chain
        has no evidence block, so bls-min-sig&#x2019;s static path is not exercised there. The saved bytes bought the profile restore:
        200 / 18 / 116 more nodes.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Figure 2 &#x2014; the byte-level chain-config write on the test fixture (DEC-299)</div>
      <div class="strip-legend"><span><i class="seg-hdr"></i>entry fields</span><span><i class="seg-bad"></i>corrupted</span>
        <span><i class="seg-junk"></i>garbage</span><span><i class="seg-zero"></i>zero</span><span><i class="seg-old"></i>a stored configuration</span>
        <span><i class="seg-new"></i>the new block</span><span><i class="seg-crc"></i>recomputed CRC</span></div>
      <div class="scroll">__FIG2__</div>
      <p class="dia-c">Three control-plane replicas of one 4&#xA0;096&#xA0;B flash page each; widths to scale (segments under 1.1&#xA0;% widened to
        be visible; hover for the byte range). Layout read from <code>backend_rp2040.rs</code>: entry fields [0, __OCFG__), the chain-config region
        [__OCFG__, __OCRC__) (<code>MAX_BLOCK_SIZE</code> __MBS__), the CRC [__OCRC__, __ENTRY__), the tail to __PAGE__ (outside the CRC). Steps 1&#x2013;5 are
        <code>chain_config_write_matches_the_record_level_pages</code> (block = <code>HEADER_SIZE</code> __HDR__ + 10 = __TBLK__&#xA0;B under the
        tests&#x2019; Schnorr build). Before the story the same call decoded a <code>ControlRecord</code> (2&#xA0;KB block inside), copied the block
        through <code>Block::from_bytes</code> and re-serialized: 17&#xA0;232&#xA0;B of stack. The page test pins the bytes to what that path wrote.</p>
    </div>
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <div class="scroll"><table><thead><tr><th>Item</th><th>State</th><th>What it does</th><th>Built</th></tr></thead>
      <tbody>__API__</tbody></table></div>
  </section>

  <section class="b" id="acs">
    <h2>AC &#x2194; code &#x2194; test</h2>
    <div class="scroll"><table><thead><tr><th>Acceptance criterion</th><th>Requires</th><th>Where</th><th>Covered by</th></tr></thead>
      <tbody>__ACS__</tbody></table></div>
  </section>

  <section class="b" id="findings">
    <h2>Code review</h2>
    <p class="prose">Three layers (Blind Hunter, Edge Case Hunter, Acceptance Auditor), 2026-11-25, over the four code repositories: 1
      decision (resolved by the Project Lead), 8 patches (all applied; mutants and the footprint re-run afterwards), 0 deferred.</p>
    __FINDINGS__
    <p class="prose" style="margin-top:10px">__DISMISSED__</p>
  </section>

  <section class="b" id="hardware">
    <h2>Hardware smoke (AC5)</h2>
    <p class="prose">2026-11-25, the code-review build, <code>max_node_count</code> 1000 / 258 / 211. Driven over the USB console with no
      hands on the board (<code>hw-run-12-1/hwsmoke.py</code>): <code>/BS</code> to BOOTSEL, one UF2 with the firmware plus <code>0xFF</code> over the
      storage region, the node-0 <code>/I_</code>, <code>/G_1000000_</code>, then <code>/RS</code> (a chip reset standing in for the power-cycle);
      Schnorr was also run by hand with a real power-cycle, with the same marks. Painted Core 0 high-water marks, bytes; restart timed from
      <code>booting the blockchain</code> to <code>ResumedReady</code>, as in 12.1.</p>
    <div class="scroll">__HW__</div>
    <p class="prose" style="margin-top:10px">Genesis peaks fall by 10.3 / 10.3 / 8.2&#xA0;KB; the restart peaks and every timing are unchanged.
      bls-min-pk again runs 48&#xA0;B over its static figure (interrupt and executor frames the static walk does not follow), inside DEC-137&#x2019;s
      1.25. On bls-min-sig the restart is now the deepest measured path; the static worst case, the evidence check, is not exercised by a
      fresh chain.</p>
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <div class="dia">
      <div class="dia-h">Example 1 &#x2014; the genesis frame, variant by variant (DEC-301)</div>
      <div class="scroll">__GENTAB__</div>
      <p class="dia-c">Measured during development on the node ELF (<code>found_chain</code> inlines <code>process_genesis</code>; the block #1 step is
        <code>genesis_block_one</code>). Safe Rust cannot fill a caller&#x2019;s return slot through <code>&amp;mut</code>: rustc does not merge a
        borrowed local into the return place, and LLVM&#x2019;s alloca merge is blocked because the blocks&#x2019; address escapes (<code>BlockView</code>).
        So two <code>Result&lt;GenesisBlocks&gt;</code> (~4&#xA0;KB each) is the floor, accepted in the review. <code>build_signed_into</code> removed
        the step&#x2019;s returned block and moved builder, and its own 2&#xA0;KB local: <code>build_signed</code> 2&#xA0;216 &#x2192;
        <code>build_signed_into</code> 184&#xA0;B.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 2 &#x2014; the deepest paths after, frame by frame</div>
      __STACKS__
      <p class="dia-c">Computed for this page from the final node ELFs (module docstring); each sum equals the JSON&#x2019;s node peak and the first frame
        its poll frame (asserted__RECHECK__). Names demangled, hashes dropped, generic arguments shortened.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Example 3 &#x2014; where the flash went (bls-min-sig, <code>.text</code> by function)</div>
      <div class="scroll">__FLASH__</div>
      <p class="dia-c">A per-function <code>nm</code> diff of the bls-min-sig node ELF, <code>main</code> against the branch before the review fixes
        (+836&#xA0;B <code>.text</code>; the twelve largest moves shown). The genesis restructure is about &#x2212;50&#xA0;B net, the storage byte-level
        write about +460&#xA0;B, the rest LTO inlining shifts. The final same-path flash deltas are +308 / +852 / +416&#xA0;B: no optimization level
        changed (AC2c).</p>
    </div>
  </section>

  <section class="b" id="files">
    <h2>Per-file changes</h2>
    __FILES__
    <section class="filesec" id="f-other"><div class="fh"><h3>Tests and knowledge base</h3><p>Listed, not diffed.</p></div>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Test file</th><th class="num">Lines</th></tr></thead><tbody>__TESTFILES__</tbody></table></div>
      <p class="prose" style="margin-top:10px">The fixture <code>genesis_zero_block</code> builds into a header-only block for the new
        <code>genesis_block_zero</code> signature. The new tests live inside <code>backend_rp2040.rs</code> and <code>block.rs</code> (their
        <code>mod tests</code>), counted in the test-code slice above.</p>
      <ul class="kbl">
        <li><b>Decisions:</b> keep bls12_381 at <code>opt-level &quot;z&quot;</code> (&quot;s&quot; 30&#x2013;36&#xA0;% slower, <code>opt-level 2</code>
          +468&#xA0;KB; DEC-298); the byte-level chain-config write (DEC-299); exactly 1000 / 258 / 211 (DEC-300); genesis blocks in place, reworded
          after the review (DEC-301); evidence keys in place (DEC-302); the 12.1 re-fit marked restored (DEC-297).</li>
        <li><b>Numbers:</b> system constraints &#xA7;1 / &#xA7;3.2&#x2013;&#xA7;3.4 and architecture &#xA7;7.3 / &#xA7;7.4 / &#xA7;8 / &#xA7;12.2 / &#xA7;15 at
          the restored profiles; the hardware marks; the index profile line.</li>
        <li><b>Storage:</b> the algorithm&#x2019;s <code>set_chain_configuration</code> steps and the implementation note (re-validation, one
          classifier, each replica written once).</li>
      </ul>
      <div class="scroll"><table><thead><tr><th>PR</th><th>File</th><th class="num">Lines</th></tr></thead><tbody>__KBROWS__</tbody></table></div>
      <div class="scroll"><table><thead><tr><th>Repo</th><th>Commit</th><th>Subject</th></tr></thead><tbody>__COMMITS__</tbody></table></div>
    </section>
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Static <code>#[test]</code> counts: storage __ST0__ &#x2192; __ST1__ (all backends&#x2019; files; the rp2040 run is 37 &#x2192; 40 per
      scheme), chain-types __CT0__ &#x2192; __CT1__, blockchain __BC1__ (unchanged; the genesis and evidence tests pass as they were, under all three
      schemes). Each new test is shown with the mutants it kills (backed up and byte-compared; every mutated source restored identical).</p>
    <div class="scroll"><table><thead><tr><th>Test</th><th>File</th><th>Asserts</th><th>Covers</th><th>Mutants it kills</th></tr></thead>
      <tbody>__TESTROWS__</tbody></table></div>
  </section>

  <section class="b" id="checklist">
    <h2>Reviewer checklist</h2>
    <ol class="checklist">
      <li><label><input type="checkbox"><span>The chain-config write on bytes (figure 2): the re-read validated before any write; tail and None
        region zeroed on every path; the CRC over <code>[..CP_CRC32_OFFSET]</code>; refusals repair only the invalid replicas.</span></label></li>
      <li><label><input type="checkbox"><span>One replica classifier for the load and the write, with the Incompatible &gt; Corrupted &gt;
        Uninitialized priority; the load now reads the chosen replica twice.</span></label></li>
      <li><label><input type="checkbox"><span>The <code>page_buffer</code> borrow in <code>set_chain_configuration</code> spans only
        <code>read_page</code> / <code>erase_page</code> / <code>write_page</code>, which borrow the flash alone.</span></label></li>
      <li><label><input type="checkbox"><span>Genesis: the nine refusals in their order; the content-size check before any signature; the
        value moved once into the caller&#x2019;s slot (DEC-301 as reworded).</span></label></li>
      <li><label><input type="checkbox"><span><code>build_signed_into</code>, a new public chain-types API: <code>out</code> unchanged on both
        refusals; <code>build_signed</code> a wrapper with no second copy of the logic.</span></label></li>
      <li><label><input type="checkbox"><span>The evidence key array: <code>[const { None }; N]</code>, nothing else changed.</span></label></li>
      <li><label><input type="checkbox"><span>The profiles 1000 / 258 / 211, board and probe in step; margins 3&#xA0;649 / 4&#xA0;499 /
        2&#xA0;857&#xA0;B kept for the mempool link and the radio roots.</span></label></li>
      <li><label><input type="checkbox"><span>Flash +308 / +852 / +416&#xA0;B, all diet code; no <code>Cargo.toml</code> touched (bls12_381 stays
        at <code>&quot;z&quot;</code>).</span></label></li>
      <li><label><input type="checkbox"><span>Merge together: storage #10, chain-types #12, blockchain #45, node-rp2040 #2, KB #93.</span></label></li>
    </ol>
  </section>

  <footer>Generated by <code>story-12-2-review.gen.py</code> from git, the footprint JSON, node-ELF builds made for this page and the hardware
    results; local working file, not published.</footer>
</main>
</div>
__JS__
</body></html>
"""

FPSUB = "".join('<th class="num grp">before</th><th class="num">after</th><th class="num">change</th>' for _ in SCHEMES)
rep = {
    "__CSS__": CSS, "__JS__": JS, "__RANGES__": RANGES,
    "__NFILES__": str(NFILES), "__ADD__": nb(ADD), "__DEL__": nb(DEL), "__LOGIC__": nb(B["code"]),
    "__ST0__": str(TC[ST][0]), "__ST1__": str(TC[ST][1]), "__CT0__": str(TC[CT][0]), "__CT1__": str(TC[CT][1]), "__BC1__": str(TC[BC][1]),
    "__S_CODE__": "%.2f" % seg("code"), "__S_DOC__": "%.2f" % seg("doc"), "__S_TEST__": "%.2f" % seg("tests"),
    "__S_MISC__": "%.2f" % seg("misc"), "__B_CODE__": nb(B["code"]), "__B_DOC__": nb(B["doc"]), "__B_TEST__": nb(B["tests"]),
    "__B_MISC__": nb(B["misc"]),
    "__FPSUB__": FPSUB, "__FOOTPRINT__": footprint_rows(), "__FIG1__": figure1(), "__FIG2__": figure2(),
    "__OCFG__": str(O_CFG), "__OCRC__": str(O_CRC), "__ENTRY__": str(ENTRY), "__PAGE__": str(PG_SIZE), "__MBS__": str(MBS),
    "__HDR__": str(HDR), "__TBLK__": str(TBLK),
    "__API__": "".join('<tr><td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in API_ROWS),
    "__ACS__": "".join('<tr><th scope="row">%s (%s)</th><td>%s</td><td>%s</td><td>%s</td></tr>' % (r[1], r[0], r[2], r[3], r[4]) for r in AC_ROWS),
    "__FINDINGS__": findings_html(), "__DISMISSED__": DISMISSED, "__HW__": hw_table(),
    "__GENTAB__": gen_table(), "__STACKS__": stack_tables(), "__FLASH__": flash_table(),
    "__RECHECK__": ("; recomputed from the listings for " + ", ".join(RECHECKED)) if RECHECKED else "",
    "__FILES__": files_html(), "__SIDEFILES__": SIDE_FILES, "__TESTFILES__": TESTFILE_ROWS,
    "__KBROWS__": KB_ROWS, "__COMMITS__": COMMIT_ROWS, "__TESTROWS__": test_rows(),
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
print("wrote", OUT, len(page), "bytes; unreplaced:", left, "budget:", B, "tests:", TC, "rechecked:", RECHECKED)

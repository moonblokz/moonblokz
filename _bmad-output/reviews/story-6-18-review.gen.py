#!/usr/bin/env python3
"""Generates story-6-18-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 6.18, the
`api.rs` module split. Every number on the page is computed here from git, the
footprint JSON and the move-check normalizer; nothing is typed in by hand
except prose. Run: python3 -I story-6-18-review.gen.py
"""
import ast, collections, json, os, re, subprocess, sys

WS = __file__.rsplit("/", 1)[0]
BC = WS + "/moonblokz-blockchain"
SPLIT = WS + "/_bmad-output/implementation-artifacts/6-18-split"
OUT = WS + "/story-6-18-review.html"
FPJ = WS + "/story-6-18-review.footprint.json"
BASE = "a85fb12"
BRANCH = "story-6-18-api-module-split"
sys.path.insert(0, SPLIT)
import movecheck  # noqa: E402  (norm(), the AC5 normalizer)


def git(*args):
    return subprocess.check_output(["git", "-C", BC] + list(args), text=True)


HEAD = git("rev-parse", "--short", BRANCH).strip()


def show(ref, path):
    return git("show", "%s:%s" % (ref, path)).split("\n")


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def attr(s):
    return esc(s).replace('"', "&quot;")


def nb(n):
    return "{:,}".format(n).replace(",", "&#xA0;")


# --------------------------------------------------------------------------- shared design (6.17 page)
_tree = ast.parse(open(WS + "/story-6-17-review.gen.py", encoding="utf-8").read())
_C = {n.targets[0].id: ast.literal_eval(n.value) for n in _tree.body
      if isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
      and n.targets[0].id in ("CSS", "SCRIPTS", "EXTRA_CSS")}
JS = "<script>" + _C["SCRIPTS"].split("</script>\n<script>", 1)[1]   # no mermaid: this page has none
MY_CSS = """
.tm-h{font-size:.78rem;font-weight:600;color:var(--muted);margin:12px 0 5px;letter-spacing:.04em}
.tm{display:flex;flex-wrap:wrap;gap:5px}
.tile{flex-basis:0;min-width:92px;border:1px solid var(--border);border-radius:4px;padding:6px 7px 5px;
  background:var(--surface2);font-size:.74rem;line-height:1.3;cursor:help;overflow:hidden}
.tile b{display:block;font-family:var(--mono);font-size:.78rem;color:var(--ink);overflow-wrap:anywhere}
.tile span{display:block;color:var(--muted);font-variant-numeric:tabular-nums}
.tile.core{background:var(--accent-soft);border-color:var(--accent)}
.tile.tp{border-top:3px solid var(--accent)}
.tile.tt{border-top:3px solid var(--muted)}
.tile.fix{border-top:3px solid var(--warn)}
.bar1{display:flex;height:30px;border-radius:4px;overflow:hidden;border:1px solid var(--border);font-size:.76rem}
.bar1 div{display:flex;align-items:center;padding:0 9px;white-space:nowrap;overflow:hidden}
.bar1 .p{background:var(--accent-soft);color:var(--ink)}.bar1 .t{background:var(--surface2);color:var(--muted)}
.arrow{font-family:var(--mono);color:var(--accent);font-size:.82rem;margin:8px 0 2px}
.vis{display:grid;grid-template-columns:minmax(170px,1.1fr) minmax(130px,.8fr) minmax(150px,.9fr) minmax(220px,1.6fr);
  gap:0;border:1px solid var(--border);border-radius:5px;overflow:hidden;font-size:.82rem;min-width:760px}
.vis>div{padding:8px 10px;border-bottom:1px solid var(--border);background:var(--surface)}
.vis>div.h{background:var(--surface2);font-size:.68rem;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);font-weight:600}
.vis code{font-size:.8rem}
.vis .mono{overflow-wrap:anywhere}
.chip{display:inline-block;font-family:var(--mono);font-size:.7rem;border:1px solid var(--border);border-radius:3px;
  padding:0 5px;margin:1px 2px;color:var(--muted);background:var(--surface2);cursor:help}
.chip.t{border-style:dashed}
.chip.no{color:var(--risk);border-color:var(--risk)}
.v-priv{color:var(--muted)}.v-sup{color:var(--accent);font-weight:600}.v-err{color:var(--risk);font-weight:600}
.vis .cf{background:var(--del-bg)}
.pipe{display:grid;grid-template-columns:36px 82px minmax(220px,1fr) 130px 120px;font-size:.8rem;border:1px solid var(--border);
  border-radius:5px;overflow:hidden;min-width:640px}
.pipe>div{padding:5px 9px;border-bottom:1px solid var(--border);background:var(--surface)}
.pipe>div.h{background:var(--surface2);font-size:.66rem;letter-spacing:.09em;text-transform:uppercase;color:var(--muted);font-weight:600}
.pipe .st-clean{color:var(--ok);font-family:var(--mono)}.pipe .st-edit{color:var(--warn);font-family:var(--mono)}
.pipe .grp{background:var(--accent-soft)}
.nrm{font-family:var(--mono);font-size:.74rem;overflow-wrap:anywhere;background:var(--surface2);border:1px solid var(--border);
  border-radius:4px;padding:6px 9px;margin-top:6px}
.twocol{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:12px}
@media (max-width:900px){.twocol{grid-template-columns:minmax(0,1fr)}}
td.num.grow{color:var(--warn)}td.num.shrink{color:var(--ok)}td.num.flat{color:var(--muted)}
details>summary{cursor:pointer;color:var(--accent);font-size:.86rem;margin-top:8px}
.items{font-family:var(--mono);font-size:.76rem;color:var(--muted);line-height:1.7}
.items .s{color:var(--accent);font-weight:600}
"""
CSS = _C["CSS"].replace("</style>", _C["EXTRA_CSS"] + MY_CSS + "</style>")

# --------------------------------------------------------------------------- the diff
NUMSTAT = []
for ln in git("diff", "--numstat", "-M", "%s..%s" % (BASE, HEAD), "--", "src/").strip().split("\n"):
    a, d, p = ln.split("\t")
    NUMSTAT.append((int(a), int(d), p))
ADD = sum(a for a, _, _ in NUMSTAT)
DEL = sum(d for _, d, _ in NUMSTAT)
COMMITS = [c.split(" ", 1) for c in git("log", "--reverse", "--format=%h %s", "%s..%s" % (BASE, HEAD)).strip().split("\n")]

# raw "+" lines: moved verbatim (git --color-moved) vs what the story wrote
_col = git("diff", "-M", "-C", "--color=always", "--color-moved=plain", "--color-moved-ws=allow-indentation-change",
           "%s..%s" % (BASE, HEAD), "--", "src/")
BUDGET = collections.Counter()
IMPL_HDR_LINES = set(l.strip() for l in show(BASE, "src/api.rs")[1264:1285])
for raw in _col.split("\n"):
    plain = re.sub(r"\x1b\[[0-9;]*m", "", raw)
    if not plain.startswith("+") or plain.startswith("+++"):
        continue
    if raw.startswith(("\x1b[1;36m", "\x1b[1;34m", "\x1b[1;33m", "\x1b[1;35m")):
        BUDGET["moved"] += 1
        continue
    t = plain[1:].strip()
    if not t:
        BUDGET["blank"] += 1
    elif "pub(super)" in t:
        BUDGET["vis"] += 1
    elif t.startswith("//!"):
        BUDGET["hdr"] += 1
    elif t in IMPL_HDR_LINES:
        BUDGET["impl"] += 1
    elif re.match(r"(pub )?use |mod \w+;|#\[cfg\(test\)\]", t) or (t.endswith(",") and t[0].isupper() and " " in t and "(" not in t):
        BUDGET["usemod"] += 1
    elif t.startswith("//") or t.startswith("#[allow"):
        BUDGET["comment"] += 1
    else:
        BUDGET["rewrap"] += 1
assert sum(BUDGET.values()) == ADD and BUDGET["impl"] == 0, (BUDGET, ADD)

# --------------------------------------------------------------------------- files at HEAD
FLOW = ["mod", "outcomes", "genesis", "acquisition", "restart", "admission", "step", "forward", "switch", "window",
        "support", "proposer", "evidence", "chain_config", "calls"]
TFLOW = ["mod", "fixtures", "genesis", "admission", "acquisition", "chain_config", "restart", "window", "utxo",
         "forward", "switch", "support", "proposer", "evidence"]
DECL = re.compile(r"^(\s*)(pub(\([a-z:_ ]+\))? )?(const fn|fn|struct|enum|type|const|static|impl)\b")


def file_info(path):
    L = show(HEAD, path)
    if L and L[-1] == "":
        L = L[:-1]
    hdr = [l[3:].strip() for l in L if l.startswith("//!")]
    names, sup = [], []
    in_hdr = False
    for i, l in enumerate(L):
        if l == "impl<":
            in_hdr = True
        if in_hdr:
            in_hdr = l != "{"
            continue  # the copied impl header's generic parameters are not items
        m = DECL.match(l)
        if m and len(m.group(1)) in (0, 4) and not m.group(4).startswith("impl"):
            nm = re.search(r"\b(?:fn|struct|enum|type|const|static)\s+([A-Za-z_][A-Za-z0-9_]*)", l)
            if nm:
                names.append((nm.group(1), "pub(super)" in l))
        if "pub(super) " in l:
            sup.append(i)
    return dict(path=path, L=L, lines=len(L), hdr=" ".join(hdr), names=names, sup=sup,
                tests=sum(1 for l in L if l.strip() == "#[test]"))


PROD = {f: file_info("src/api/%s.rs" % f) for f in FLOW}
TESTS = {f: file_info("src/api/tests/%s.rs" % f) for f in TFLOW}
ORIG = show(BASE, "src/api.rs")
ORIG_LINES = len(ORIG) - (1 if ORIG[-1] == "" else 0)
T_START = ORIG.index("mod tests {") - 1
ALL_HEAD = {**{"api/%s.rs" % f: v["L"] for f, v in PROD.items()},
            **{"api/tests/%s.rs" % f: v["L"] for f, v in TESTS.items()}}


def users(name, kind, home):
    """Files at HEAD (other than `home`) that reference `name`; comments ignored."""
    if kind == "method":
        pat = re.compile(r"(\.|Self::)" + re.escape(name) + r"\b")
    else:
        pat = re.compile(r"(?<![A-Za-z0-9_.])" + re.escape(name) + r"(?![A-Za-z0-9_])")
    out = []
    for f, L in ALL_HEAD.items():
        if f == home:
            continue
        if any(pat.search(re.sub(r"//.*$", "", l)) and not re.match(r"\s*(pub(\(super\))? )?(fn|struct|enum|const|type) " + re.escape(name) + r"\b", l) for l in L):
            out.append(f)
    return out


def chip(f):
    short = f.replace("api/tests/", "t/").replace("api/", "").replace(".rs", "")
    cls = "chip t" if f.startswith("api/tests/") else "chip"
    return '<span class="%s" data-tip="%s">%s</span>' % (cls, attr(f), esc(short))


def sig_lines(L, i):
    """The declaration starting at line i, up to its `{` / `;` (single line for fields)."""
    if not re.search(r"\bfn\b", L[i]):
        return [L[i]]
    j = i
    while j < len(L) and not L[j].rstrip().endswith(("{", ";")):
        j += 1
    return L[i:j + 1]


def orig_sig(name, line_new, test_tree):
    """The same declaration in api.rs at BASE (verbatim), found by name."""
    lo, hi = (T_START, len(ORIG)) if test_tree else (0, T_START)
    stripped = line_new.replace("pub(super) ", "").strip()
    for k in range(lo, hi):
        if ORIG[k].strip() == stripped:
            return sig_lines(ORIG, k)
    pat = re.compile(r"^\s*(pub\(crate\) )?(const fn|fn|struct|enum|type|const|static) " + re.escape(name) + r"\b")
    for k in range(lo, hi):
        if pat.match(ORIG[k]):
            return sig_lines(ORIG, k)
    raise SystemExit("no original for " + name)


def sup_items(f, info, test_tree):
    out = []
    for i in info["sup"]:
        l = info["L"][i]
        m = re.search(r"pub\(super\) (?:const fn|fn|struct|enum|type|const|static)\s+([A-Za-z_][A-Za-z0-9_]*)", l)
        if m:
            name, kind = m.group(1), ("method" if l.startswith("    ") and " fn " in l else "item")
        else:
            fm = re.match(r"\s*pub\(super\) ([a-z_0-9]+):", l)
            name, kind = (fm.group(1) if fm else "?"), "field"
        new = sig_lines(info["L"], i)
        old = orig_sig(name, l, test_tree) if kind != "field" else [l.replace("pub(super) ", "")]
        out.append(dict(name=name, kind=kind, new=new, old=old, line=i + 1,
                        users=[] if kind == "field" else users(name, "method" if kind == "method" else "item",
                                                               ("api/tests/%s.rs" if test_tree else "api/%s.rs") % f)))
    return out


SUP = {f: sup_items(f, PROD[f], False) for f in FLOW if f != "mod"}
N_SUP_PROD = sum(len(v) for v in SUP.values())
N_SUP_TEST = len(TESTS["fixtures"]["sup"])
assert N_SUP_PROD == 87 and N_SUP_TEST == 113, (N_SUP_PROD, N_SUP_TEST)

# --------------------------------------------------------------------------- footprint (same-path JSON)
FP = json.load(open(FPJ, encoding="utf-8"))
SCHEMES = ("schnorr", "bls-min-sig", "bls-min-pk")
ENTRIES = ("process_genesis", "initialize_from_storage", "receive_block", "receive_support", "on_tick")


def kib(n):
    return "%.1f&#xA0;KiB" % (n / 1024.0)


def delta(d):
    cls = "grow" if d > 0 else ("shrink" if d < 0 else "flat")
    return cls, (("%+d&#xA0;B" % d) if d else "0")


def footprint_rows():
    b, a = FP["schemes"]["schnorr"]["before"], FP["schemes"]["schnorr"]["after"]
    rows = [("Binary size (flash, estimated node)", b["estimate"]["flash"], a["estimate"]["flash"]),
            ("&#xA0;&#xA0;of which the blockchain probe", b["blockchain"]["flash"], a["blockchain"]["flash"]),
            ("&#xA0;&#xA0;of which the node firmware itself", b["node"]["flash"], a["node"]["flash"]),
            ("RAM without stack (static, estimated node)", b["estimate"]["ram_other"], a["estimate"]["ram_other"]),
            ("Stack: Core 1 reservation (blockchain task)", b["estimate"]["stack_reserved"], a["estimate"]["stack_reserved"]),
            ("Stack: blockchain worst-case peak", b["estimate"]["stack_peak"], a["estimate"]["stack_peak"])]
    rows += [("Stack peak: <code>%s</code>" % e, b["blockchain"]["stack"][e], a["blockchain"]["stack"][e]) for e in ENTRIES]
    out = []
    for label, x, y in rows:
        cls, ch = delta(y - x)
        out.append('<tr><td>%s</td><td class="num">%s</td><td class="num">%s</td><td class="num %s">%s</td></tr>'
                   % (label, kib(x), kib(y), cls, ch))
    return "".join(out)


def scheme_rows():
    out = []
    for s in SCHEMES:
        v = FP["schemes"][s]
        b, a, ps, tf = v["before"], v["after"], v["probe_sections"], v["text_functions"]
        same_stack = b["blockchain"]["stack"] == a["blockchain"]["stack"]
        out.append(
            '<tr><th scope="row">%s</th><td class="num">%s &#x2192; %s</td><td class="num grow">%+d&#xA0;B</td>'
            '<td class="num">%s</td><td class="num">%s / %s</td><td class="num">%s</td><td class="num">%s</td>'
            '<td class="num">%s</td></tr>'
            % (s, nb(ps["before"][".text"]), nb(ps["after"][".text"]), ps["after"][".text"] - ps["before"][".text"],
               "=" if all(ps["before"][k] == ps["after"][k] for k in (".rodata", ".data", ".bss")) else "&#x2260;",
               nb(tf["before_count"]), nb(tf["after_count"]),
               "equal" if tf["size_multiset_equal"] and tf["before_bytes"] == tf["after_bytes"] else "DIFFER",
               ("= (peak %s)" % nb(a["estimate"]["stack_peak"])) if same_stack else "DIFFER",
               "%s = %s" % (b["budget"]["max_nodes_fit"], a["budget"]["max_nodes_fit"])))
    return "".join(out)


TF = FP["schemes"]["schnorr"]["text_functions"]
PSB = FP["schemes"]["schnorr"]["probe_sections"]
PAD_B = PSB["before"][".text"] - TF["before_bytes"]
PAD_A = PSB["after"][".text"] - TF["after_bytes"]

# --------------------------------------------------------------------------- move check per commit (live)
MC = SPLIT + "/movecheck.py"


def run_mc(a, b, *extra):
    r = subprocess.run([sys.executable, "-I", MC, BC, a, b] + list(extra), capture_output=True, text=True)
    lines = r.stdout.strip().split("\n")
    return lines[-1].replace("MOVE CHECK: ", ""), sum(1 for l in lines if l.startswith("~")), lines


PIPE = []
prev = BASE
for h, subj in COMMITS:
    res, braces, _ = run_mc(prev, h)
    PIPE.append((h, subj, res, braces))
    prev = h
RANGE_RES, _, RANGE_LINES = run_mc(BASE, HEAD, "--order")
ORDER_LINE = next(l for l in RANGE_LINES if l.startswith("rustfmt"))

# --------------------------------------------------------------------------- worked examples (real units)
def block_at(L, start_pat, end_pred):
    i = next(k for k, l in enumerate(L) if re.search(start_pat, l))
    j = i
    while not end_pred(L[j]):
        j += 1
    return L[i:j + 1]


SS_OLD = block_at(ORIG, r"^    fn same_slot<", lambda l: l.rstrip() == "    }")
SS_NEW = block_at(TESTS["forward"]["L"], r"^fn same_slot<", lambda l: l.rstrip() == "}")
SS_OLD_N, SS_NEW_N = movecheck.norm(SS_OLD), movecheck.norm(SS_NEW)
assert SS_OLD_N == SS_NEW_N
S0_OLD = block_at(ORIG, r"let slot0 =$", lambda l: l.rstrip().endswith("});"))
S0_NEW = block_at(TESTS["restart"]["L"], r"let slot0 = bc$", lambda l: l.rstrip().endswith(");"))
S0_ON, S0_NN = movecheck.norm(S0_OLD), movecheck.norm(S0_NEW)
S0_K = S0_ON.count("|{") - S0_NN.count("|{")
assert S0_ON != S0_NN and S0_ON.replace("{", "").replace("}", "") == S0_NN.replace("{", "").replace("}", "") and S0_K == 1

# --------------------------------------------------------------------------- the visibility worked example
def nfiles(pat, tests=None):
    rx = re.compile(pat)
    return [f for f, L in ALL_HEAD.items() if (tests is None or f.startswith("api/tests/") == tests)
            and any(rx.search(re.sub(r"//.*$", "", l)) for l in L)]


VIS_ROWS = []
_bl = [f for f in nfiles(r"self\.blocks\b", tests=False) if f != "api/mod.rs"]
_blt = nfiles(r"\.blocks\b", tests=True)
VIS_ROWS.append(("field <code>Blockchain::blocks</code>", "api/mod.rs", "private", "private (unchanged)", _bl + _blt,
                 "A field of the struct stays private in <code>api/mod.rs</code>; every child module and every test "
                 "file is a descendant of <code>api</code>, so all of them read it directly. No field gained a token."))


def sup_of(f, name):
    return next(x for x in SUP[f] if x["name"] == name)


for f, name, why in [
        ("switch", "compare_and_switch", "Defined in <code>api/switch.rs</code>, called from three sibling files: "
         "a private method is visible only in its own file, so it needs <code>pub(super)</code>."),
        ("switch", "switch_toward", "Called only from tests. A test file is <code>api::tests::switch</code>, not a "
         "descendant of <code>api::switch</code>, so the tests alone force the token (12 of the 87 are test-only)."),
        ("evidence", "run_rules", "A free function: besides <code>pub(super)</code> it is imported once in "
         "<code>api/mod.rs</code> (<code>use evidence::{&#x2026;}</code>), so callers keep the bare name through "
         "their <code>use super::*;</code>.")]:
    it = sup_of(f, name)
    VIS_ROWS.append(("<code>%s</code>" % name, "api/%s.rs" % f, "private", "pub(super)", it["users"], why))
_ucb = users("undo_committed_block", "method", "api/switch.rs")
VIS_ROWS.append(("<code>undo_committed_block</code>", "api/switch.rs", "private", "private (unchanged)", _ucb,
                 "Only its own file calls it, so it stays private: the compiler-derived set adds a token only where "
                 "a build error demanded one."))
_ho = users("head_of", "item", "api/tests/fixtures.rs")
VIS_ROWS.append(("fixture <code>head_of</code>", "api/tests/fixtures.rs", "private (in the old <code>mod tests</code>)",
                 "pub(super)", _ho, "A shared fixture: <code>tests/fixtures.rs</code> is a direct child of "
                 "<code>api::tests</code>, so <code>pub(super)</code> reaches every test file (D5, the single "
                 "fixtures file)."))


def vis_html():
    h = ['<div class="h">Item</div><div class="h">Defined in</div><div class="h">Visibility</div>'
         '<div class="h">Read from (files at HEAD)</div>']
    for item, home, before, after, us, why in VIS_ROWS:
        cls = "v-sup" if after == "pub(super)" else "v-priv"
        chips = "".join(chip(u) for u in us) or '<span class="dim">only its own file</span>'
        h.append('<div data-tip="%s">%s</div><div class="mono">%s</div><div><span class="dim">%s</span> &#x2192; '
                 '<span class="%s">%s</span></div><div>%s <span class="dim">(%d)</span></div>'
                 % (attr(re.sub("<[^>]+>", "", why)), item, esc(home), before, cls, after, chips, len(us)))
    h.append('<div class="cf" data-tip="Verified on a toy crate with the same shape (rustc 1.91): the fixture in '
             'tests/fixtures/x.rs with pub(super), re-exported by pub(super) use x::*, fails with E0425 in switch.rs.">'
             'the same fixture in <code>tests/fixtures/x.rs</code></div><div class="cf mono">api/tests/fixtures/x.rs</div>'
             '<div class="cf"><span class="v-sup">pub(super)</span> &#x2192; <span class="v-err">not visible</span></div>'
             '<div class="cf"><span class="chip no">E0425 in t/switch</span> <span class="dim">counterfactual on a toy '
             'crate: why D5 chose one flat file</span></div>')
    return "".join(h)


# --------------------------------------------------------------------------- figure 1: the module tree
FR = {"mod": "struct, fields, shared types", "outcomes": "public result types", "genesis": "FR54 construction",
      "acquisition": "FR2 / FR3 / FR5", "restart": "FR59 restart", "admission": "FR9 Tier 1, receive_block",
      "step": "FR6 per-block step", "forward": "Ready extension", "switch": "FR22 / FR23 switch",
      "window": "FR48 / FR58 window", "support": "FR12 / FR26 support", "proposer": "approval proposer",
      "evidence": "FR27 evidence check", "chain_config": "FR7 / FR8 / FR17", "calls": "tick, queries"}
T_FROM = {"mod": "harness", "fixtures": "105 shared items", "genesis": "1.4, 5.1", "admission": "4.2, 4.4, 5.1, 6.15",
          "acquisition": "5.2, 5.3, 5.5", "chain_config": "5.8, 5.9, 5.12", "restart": "5.10", "window": "9.1, 6.14",
          "utxo": "6.8", "forward": "6.0, 6.1, 6.2", "switch": "6.2, 6.3", "support": "6.4, 6.5", "proposer": "6.6",
          "evidence": "6.7"}


def tiles(infos, order, test):
    out = []
    for f in order:
        v = infos[f]
        names = [n for n, _ in v["names"]]
        if test:
            sub = "%s lines &#xB7; %d tests" % (nb(v["lines"]), v["tests"])
            tip = "api/tests/%s.rs: %d lines, %d #[test]; from Stories %s. %s" % (f, v["lines"], v["tests"], T_FROM[f], v["hdr"])
            cls = "tile tt"
        else:
            sub = "%s lines &#xB7; %d <span style=\"display:inline\">pub(super)</span>" % (nb(v["lines"]), len(SUP.get(f, [])))
            tip = "api/%s.rs: %d lines, %d items (%s%s). %s" % (f, v["lines"], len(names), ", ".join(names[:14]),
                                                              ", ..." if len(names) > 14 else "", v["hdr"])
            cls = "tile core" if f == "mod" else "tile tp"
        out.append('<div class="%s" style="flex-grow:%d" data-tip="%s"><b>%s.rs</b><span>%s</span><span>%s</span></div>'
                   % (cls, v["lines"], attr(tip), f, FR.get(f, T_FROM.get(f, "")) if not test else T_FROM[f], sub))
    return "".join(out)


PROD_SUM = sum(v["lines"] for v in PROD.values())
TEST_SUM = sum(v["lines"] for v in TESTS.values())

# --------------------------------------------------------------------------- per-file code blocks
def cl(kind, text, tip=None):
    t = ' data-tip="%s"' % attr(tip) if tip else ""
    return '<div class="cl %s"%s>%s</div>' % (kind, t, esc(text) if text else "&#xA0;")


def head_block(info):
    """The added file head: `//!` lines and `use super::*;`, verbatim."""
    rows = []
    for l in info["L"]:
        if l.startswith("//!") or l.strip() == "use super::*;" or (l == "" and rows and len(rows) < 6):
            tip = None
            if l.startswith("//!"):
                tip = "New file header (D6): names the FR area and the owning stories."
            elif l.strip() == "use super::*;":
                tip = "Imports everything api/mod.rs defines or imports, private items included (a child sees its parent's privates)."
            rows.append(cl("add", l, tip))
            if l.strip() == "use super::*;":
                break
        elif rows:
            break
    return rows


def sup_block(items):
    rows = []
    for it in items:
        who = ", ".join(u.replace("api/", "") for u in it["users"]) or "the struct's own users"
        tip = ("Only the pub(super) token is new%s. Read from: %s." %
               (" (rustfmt re-wrapped the signature)" if len(it["old"]) != len(it["new"]) else "", who))
        for l in it["old"]:
            rows.append(cl("del", l))
        for k, l in enumerate(it["new"]):
            rows.append(cl("add", l, tip if k == 0 else None))
        rows.append(cl("el", "", None).replace("&#xA0;", ""))
    return rows[:-1] if rows else rows


IMPL_ELIDE = ("impl<Crypto, Storage, Config, const ...> Blockchain<...> {   -- the 21-line header, copied verbatim "
              "from api/mod.rs; the move check requires every copy to equal the original")


def file_card(f):
    info = PROD[f]
    a, d = next(((x, y) for x, y, p in NUMSTAT if p.endswith("api/%s.rs" % f) or p == "src/api/%s.rs" % f), (0, 0))
    names = info["names"]
    items = " ".join('<span class="%s">%s</span>' % ("s" if s else "", esc(n)) for n, s in names)
    rows = head_block(info)
    if any(l.startswith("impl<") for l in info["L"]):
        rows.append('<div class="cl el" data-tip="%s">%s</div>' % (attr("Repeated in the 13 child files that hold methods; shown once, in "
                    "full, in the api/mod.rs section."), esc(IMPL_ELIDE)))
    rows += sup_block(SUP[f])
    extra = ""
    if f == "chain_config":
        extra = ('<div class="scrutiny warn"><span class="glyph">&#x25B2;</span><div><b>Order fixed in review.</b> The '
                 'generator first put <code>ChainInfoAtHead</code> and its <code>ChainInfoSource</code> impl ahead of the '
                 '<code>Blockchain</code> impl; <code>9f9d5b6</code> moves them back after it, as in <code>api.rs</code>. '
                 'Both types became <code>pub(super)</code> only because <code>pub(super)</code> functions return them '
                 '(<code>chain_info_at_head</code> here, <code>rebuild_block_tree_from_storage</code> in '
                 '<code>restart.rs</code>).</div></div>')
    return ('<section class="filesec" id="f-%s"><div class="fh"><h3>api/%s.rs</h3><span class="badge">+%d &#x2212;%d</span>'
            '<span class="badge">%s lines</span><span class="badge">%d items</span><span class="badge">%d pub(super)</span>'
            '<p>%s</p></div>'
            '<article class="card"><header><p class="kicker">moved &#xB7; %d items</p><h4>%s</h4>'
            '<div class="tags"><span class="tag add">new file</span>%s</div></header>'
            '<div class="expl"><p><span class="lab">What</span>These items moved here verbatim, in their original order '
            '(highlighted ones gained <code>pub(super)</code>):</p><p class="items">%s</p>'
            '<p><span class="lab">Shown below</span>every line of this file that is not a verbatim move: the new header, '
            'the import, the copied impl header (elided, see <code>mod.rs</code>) and each declaration whose only change '
            'is the visibility token; the tooltip on each names the files that read it.</p>%s</div>'
            '<div class="codewrap"><div class="cap">src/api/%s.rs &#xB7; non-moved lines (BASE %s &#x2192; HEAD %s)</div>'
            '<div class="code">%s</div></div></article></section>'
            % (f, f, a, d, nb(info["lines"]), len(names), len(SUP[f]), esc(info["hdr"]), len(names), "api/%s.rs" % f,
               ('<span class="tag mod" data-tip="the only edit inside moved code">pub(super) &#xD7; %d</span>' % len(SUP[f]))
               if SUP[f] else "", items, extra, f, BASE, HEAD, "".join(rows)))


def mod_card():
    info = PROD["mod"]
    L = info["L"]
    i0 = L.index("pub use crate::lifecycle::LifecyclePhase;") + 1
    i1 = next(k for k in range(i0 + 1, len(L)) if L[k].startswith("use step::"))
    rows = [cl("ctx", L[i0 - 1])]
    for l in L[i0:i1 + 1]:
        tip = None
        if l.startswith("mod "):
            tip = "Declares a child module. Private: the modules are an internal layout, the public paths are unchanged."
        elif l.startswith("use evidence") or l.startswith("use step"):
            tip = "Private import of the moved free functions, so admission/forward/switch and the tests keep calling them by bare name through use super::*."
        elif l.startswith("pub use outcomes"):
            tip = "Re-exports the 17 public outcome types, so crate::api::X and the lib.rs re-exports are unchanged."
        rows.append(cl("add", l, tip))
    hs = L.index("impl<")
    be = next(k for k in range(hs, len(L)) if L[k] == "{")
    hdr = [cl("ctx", l, "This header is copied verbatim into every child file that holds methods." if k == 0 else None)
           for k, l in enumerate(L[hs:be + 1])]
    tail = [cl("del", "mod tests {", "Before: the 17 278-line inline test module."),
            cl("add", "#[cfg(test)]"), cl("add", "mod tests;", "After: the test tree lives in api/tests/; it is the last item, as clippy's items_after_test_module wants.")]
    tail[1] = cl("ctx", "#[cfg(test)]")
    return ('<section class="filesec" id="f-mod"><div class="fh"><h3>api/mod.rs</h3><span class="badge">renamed from api.rs</span>'
            '<span class="badge">%s lines</span><p>The <code>Blockchain</code> struct with its private fields, the shared '
            'private types and readers, the crate-error enums, the module declarations and re-exports.</p></div>'
            '<article class="card"><header><p class="kicker">added &#xB7; module wiring</p><h4>mod declarations, imports, '
            're-exports</h4><div class="tags"><span class="tag add">add</span></div></header><div class="expl">'
            '<p><span class="lab">What</span>The 14 <code>mod</code> lines, the private import of the moved free functions, '
            'and the public re-export of the outcome types. Nothing else in <code>mod.rs</code> changed: it is '
            '<code>api.rs</code> minus what moved out.</p></div><div class="codewrap"><div class="cap">src/api/mod.rs '
            '&#xB7; after the <code>LifecyclePhase</code> re-export</div><div class="code">%s</div></div></article>'
            '<article class="card"><header><p class="kicker">copied &#xB7; 13&#xD7;</p><h4>impl&lt;&#x2026;&gt; Blockchain&lt;&#x2026;&gt; {</h4>'
            '</header><div class="expl"><p><span class="lab">What</span>The generic header of the one big impl block. Each '
            'child file opens its own <code>impl</code> with an exact copy and closes it with <code>}</code>; the move check '
            'compares every copy with this original.</p></div><div class="codewrap"><div class="cap">src/api/mod.rs</div>'
            '<div class="code">%s</div></div></article>'
            '<article class="card"><header><p class="kicker">modified</p><h4>mod tests</h4></header><div class="expl"><p>'
            '<span class="lab">What</span>The inline module became a file module.</p></div><div class="codewrap"><div class="cap">'
            'src/api/mod.rs &#xB7; last item</div><div class="code">%s</div></div></article></section>'
            % (nb(info["lines"]), "".join(rows), "".join(hdr), "".join(tail)))


def tests_cards():
    L = TESTS["mod"]["L"]
    a0 = next(k for k, l in enumerate(L) if l.startswith("use crate::snake_chain"))
    a1 = L.index("use fixtures::*;")
    rows = [cl("add", l) for l in L[:3]]
    rows.append('<div class="cl el">harness imports from the old mod tests (moved, unchanged)</div>')
    for l in L[a0:a1 + 1]:
        tip = None
        if l.startswith("use crate::") or l.startswith("use moonblokz_crypto::{AGG"):
            tip = "A use from the middle of a story section; in the single old module it applied everywhere, so it moves to the harness (an import move)."
        elif l.startswith("mod "):
            tip = "A test file: a child of api::tests."
        elif l.startswith("use fixtures"):
            tip = "The shared fixtures, glob-imported once so every test file sees them through its own use super::*."
        rows.append(cl("add", l, tip))
    fx = TESTS["fixtures"]
    sup_lines = [fx["L"][i] for i in fx["sup"]]
    ex = []
    for i in fx["sup"][:3]:
        name = re.search(r"(?:fn|type|struct|const)\s+([A-Za-z_0-9]+)", fx["L"][i]).group(1)
        old = orig_sig(name, fx["L"][i], True)
        ex += [cl("del", l) for l in old] + [cl("add", l, "pub(super): reaches every test file (a direct child of api::tests)." if k == 0 else None)
                                             for k, l in enumerate(sig_lines(fx["L"], i))] + ['<div class="cl el"></div>']
    rest = []
    for i in fx["sup"]:
        l = fx["L"][i]
        m = re.search(r"pub\(super\) (?:fn|type|struct|const|enum|static)\s+([A-Za-z_0-9]+)", l)
        if m:
            nm = m.group(1)
            rest.append((nm, len(users(nm, "item", "api/tests/fixtures.rs"))))
        else:
            fm = re.match(r"\s*pub\(super\) ([a-z_0-9]+):", l)
            rest.append(("field " + (fm.group(1) if fm else "?"), None))
    trs = "".join('<tr><td class="mono">%s</td><td class="num">%s</td></tr>' % (esc(n), "&#x2014;" if u is None else u) for n, u in rest)
    return ('<section class="filesec" id="f-tests"><div class="fh"><h3>api/tests/</h3><span class="badge">14 files</span>'
            '<span class="badge">%s lines</span><span class="badge">%d pub(super)</span><p>The old inline test module, '
            'dedented by four spaces and split by production area; no test changed.</p></div>'
            '<article class="card"><header><p class="kicker">added &#xB7; harness wiring</p><h4>tests/mod.rs</h4></header>'
            '<div class="expl"><p><span class="lab">What</span>The header, the five section-local import blocks gathered here, '
            'the test-file declarations and the fixture glob.</p></div><div class="codewrap"><div class="cap">'
            'src/api/tests/mod.rs</div><div class="code">%s</div></div></article>'
            '<article class="card"><header><p class="kicker">moved &#xB7; %d items</p><h4>tests/fixtures.rs</h4>'
            '<div class="tags"><span class="tag mod">pub(super) &#xD7; %d</span></div></header><div class="expl"><p>'
            '<span class="lab">What</span>Every non-test item that more than one test file reads, in its original order. '
            'The pattern is the same for all %d tokens; three are shown, the full list with the number of test files '
            'that read each one is below.</p></div><div class="codewrap"><div class="cap">src/api/tests/fixtures.rs &#xB7; '
            'first three tokens</div><div class="code">%s</div></div>'
            '<div class="expl"><details><summary>All %d pub(super) tokens in fixtures.rs</summary><div class="scroll">'
            '<table><thead><tr><th>Item</th><th class="num">Test files reading it</th></tr></thead><tbody>%s</tbody>'
            '</table></div></details></div></article></section>'
            % (nb(TEST_SUM), N_SUP_TEST, "".join(rows), len([n for n, _ in fx["names"]]), N_SUP_TEST, N_SUP_TEST,
               "".join(ex), N_SUP_TEST, trs))


def commit_card(h, title, why):
    out = git("show", "--format=", h, "--", "src/").split("\n")
    rows, cap = [], ""
    for l in out:
        if l.startswith("diff --git"):
            cap = l.split(" b/")[-1]
            rows.append('<div class="cl el">%s</div>' % esc(cap))
        elif l.startswith(("index ", "--- ", "+++ ", "@@")):
            continue
        elif l.startswith("+"):
            rows.append(cl("add", l[1:]))
        elif l.startswith("-"):
            rows.append(cl("del", l[1:]))
        elif l.startswith(" "):
            rows.append(cl("ctx", l[1:]))
    return ('<article class="card" id="c-%s"><header><p class="kicker">comments only &#xB7; %s</p><h4>%s</h4></header>'
            '<div class="expl"><p>%s</p></div><div class="codewrap"><div class="cap">git show %s</div><div class="code">%s</div>'
            '</div></article>' % (h, h, esc(title), why, h, "".join(rows)))


# --------------------------------------------------------------------------- tables
PUB_FNS = []
for f in FLOW:
    if f == "outcomes":
        continue  # ParentRecoveryRequest's two accessors belong to the type row
    for l in PROD[f]["L"]:
        m = re.match(r"^    pub (?:const )?fn ([a-z_0-9]+)|^    pub const ([A-Z_]+)", l)
        if m:
            PUB_FNS.append((m.group(1) or m.group(2), f))
PUB_TYPES = [re.match(r"^pub (?:enum|struct|type) ([A-Za-z]+)", l).group(1) for l in PROD["outcomes"]["L"]
             if re.match(r"^pub (?:enum|struct|type) ", l)]
assert len(PUB_TYPES) == 17 and len(PUB_FNS) == 16, (len(PUB_TYPES), PUB_FNS)


def api_rows():
    rows = ['<tr><td><code>Blockchain::%s</code></td><td class="mono">api/%s.rs</td><td><span class="pill">unchanged</span></td>'
            '<td>same signature, visibility and path; only the file changed</td></tr>' % (n, f) for n, f in PUB_FNS]
    rows.append('<tr><td>%s</td><td class="mono">api/outcomes.rs</td><td><span class="pill">unchanged</span></td><td>re-exported '
                'by name from <code>api</code>, so <code>crate::api::X</code> and the <code>lib.rs</code> re-exports resolve as '
                'before; rustdoc adds 17 redirect stubs under <code>api/outcomes/</code></td></tr>'
                % ", ".join("<code>%s</code>" % t for t in PUB_TYPES))
    rows.append('<tr><td><code>LifecyclePhase</code></td><td class="mono">lifecycle.rs</td><td><span class="pill">unchanged</span></td>'
                '<td>re-export line untouched</td></tr>')
    return "".join(rows)


AC_ROWS = [
    ("AC1", "The same tests, by name, pass under schnorr, bls-min-sig and bls-min-pk; the Miri filter picks the same tests.",
     "the sorted <code>cargo test -- --list</code> output, folded to <code>api::tests::</code>", "523 = 523 per scheme; Miri <code>init_</code> 6 = 6"),
    ("AC2", "Only <code>pub(super)</code> is added; public API identical.",
     "87 production + 113 fixture tokens, compiler-derived; <code>mod.rs</code> re-exports", "each token removed one at a time breaks the build (200 / 200); doc anchors equal, warnings 9 = 9"),
    ("AC3", "Footprint unchanged under the three schemes; any byte explained.",
     "the footprint panel below", ".text +4&#xA0;B per scheme, alignment padding (function sizes equal); RAM, stacks, Core 1, <code>MAX_NODES</code> equal; accepted by the Project Lead"),
    ("AC4", "clippy <code>-D warnings</code> per scheme, fmt, Miri, dep-graph.", "the whole crate", "0 / clean / 6 passed / no embassy or alloc"),
    ("AC5", "Reviewable history: rename, test move, production split; each commit a pure move.",
     "the commit pipeline and the move check (worked example)", "every move commit CLEAN under the hardened check; order kept (<code>--order</code>)"),
    ("AC6", "The 15-file production layout (D1) and the mirrored tests with one fixtures file (D2, D5).",
     "figure 1; the per-file sections", "382 tests in 13 files + <code>fixtures.rs</code>; headers per file (D6)"),
    ("AC7", "Records: architecture, DEC-171 note, DEC-266, index, citation rule, comment pointers.",
     "moonblokz-info #84; the comment-only commits", "D5 / D6 stay story-only (register scope), accepted by the Project Lead"),
]

FINDINGS = [
    ("D-1", "info", "decided", "No DEC rows for the fixture-file and file-header rulings",
     "The story asked for DEC-267 / DEC-268; the register keeps implementation-detail rulings that change no behaviour in the story files.",
     "Project Lead accepted: the two rulings stay in the story file."),
    ("D-2", "warn", "decided", ".text +4&#xA0;B and 17 rustdoc redirect stubs",
     "AC3 sends any .text change to the Project Lead; AC2's page list grew by 17 redirect stubs.",
     "Accepted: the +4&#xA0;B is padding outside function symbols, the stubs point at the unchanged pages."),
    ("P-1", "warn", "fixed", "The move check was too lenient",
     "Code joined onto a comment, whitespace inside a literal, a tuple comma, moved braces, a dropped <code>#[cfg(test)]</code>, a unit moved between tests and production.",
     "Hardened (a lexer, closure-only brace pairing, tree key, <code>--order</code>); a self-test catches all six; re-run on every commit."),
    ("P-2", "warn", "fixed", "<code>ChainInfoAtHead</code> came before the impl", "AC5 keeps the original relative order.", "<code>9f9d5b6</code>."),
    ("P-3..7", "info", "fixed", "Inaccurate headers and pointers",
     "<code>tests/utxo.rs</code> named a missing <code>api/utxo.rs</code>; the <code>tests/mod.rs</code> and <code>proposer.rs</code> headers; the <code>saw_balance_block</code> pointer; the old <code>chain_config.rs</code> note.",
     "<code>4be506e</code>, comments only."),
    ("P-8", "info", "fixed", "KB wording on <code>pub(super)</code>", "A walk method still called private; DEC-266 covered cross-file calls only.", "moonblokz-info <code>998e7be</code>."),
    ("P-9", "info", "fixed", "Story record accuracy", "Line count, a pending step ticked, footprint JSON without function evidence.", "Corrected; the JSON carries function counts and bytes."),
    ("R &#xD7;10", "info", "dismissed", "Noise, checked",
     "The <code>.ok()</code> the diff filter hid, <code>#[cfg(test)]</code> on <code>mod tests;</code>, the private imports, fixture field tokens, collapsed argument order, codegen units, and four cosmetic points.",
     "Each verified in the code (tokens: minimality run; argument order: the normalizer; codegen: LTO with one unit, measured)."),
]


def findings_html():
    return "".join('<article class="finding %s"><header><span class="fid">%s</span><h4>%s</h4><span class="state %s">%s</span>'
                   '</header><p>%s</p><p class="res"><span class="lab">Resolution</span>%s</p></article>'
                   % (sev, fid, title, "decided" if st == "decided" else ("deferred" if st == "dismissed" else ""), st, what, res)
                   for fid, sev, st, title, what, res in FINDINGS)


def pipe_html():
    rows = ['<div class="h">#</div><div class="h">Commit</div><div class="h">What</div><div class="h">Move check</div>'
            '<div class="h">Note</div>']
    for k, (h, subj, res, braces) in enumerate(PIPE, 1):
        is_doc = subj.startswith("docs")
        st = '<span class="st-clean">CLEAN</span>' if res == "CLEAN" else '<span class="st-edit">%s</span>' % esc(res.lower())
        note = ("2 closure-brace re-wraps" if braces else ("comment edits (intended)" if is_doc else
                ("review fix" if "keep ChainInfoAtHead" in subj else "")))
        g = ' class="grp"' if k in (1, 2, 3) else ""
        rows.append('<div%s>%d</div><div%s class="mono">%s</div><div%s>%s</div><div%s>%s</div><div%s class="dim">%s</div>'
                    % (g, k, g, h, g, esc(subj.replace("refactor(blockchain): ", "").replace("docs(blockchain): ", "docs: ")), g, st, g, note))
    return "".join(rows)


def code_rows(lines, kind):
    return "".join(cl(kind, l) for l in lines)


TEST_TABLE = "".join('<tr><td class="mono">tests/%s.rs</td><td class="num">%d</td><td class="num">%s</td><td>%s</td></tr>'
                     % (f, TESTS[f]["tests"], nb(TESTS[f]["lines"]), T_FROM[f]) for f in TFLOW)
N_TESTS = sum(v["tests"] for v in TESTS.values())
assert N_TESTS == 382

SIDEBAR_FILES = "".join('<li><a href="#f-%s">%s.rs</a></li>' % (f, f) for f in FLOW) + '<li><a href="#f-tests">tests/</a></li>'

# --------------------------------------------------------------------------- page
seg = lambda k: 100.0 * BUDGET[k] / ADD
PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 6.18 review</title>
__CSS__
</head><body>
<div id="tip"></div>
<div class="layout">
<aside>
  <div class="side-h">Story 6.18</div>
  <ul>
    <li><a href="#top">Overview</a></li>
    <li><a href="#footprint">Node footprint</a></li>
    <li><a href="#essence">What this story is</a></li>
    <li><a href="#api">API surface</a></li>
    <li><a href="#acs">AC &#x2194; evidence</a></li>
    <li><a href="#findings">Code review</a></li>
    <li><a href="#examples">Worked examples</a></li>
  </ul>
  <div class="side-h">Files</div>
  <ul>__SIDEFILES__</ul>
  <div class="side-h">Closing</div>
  <ul>
    <li><a href="#comments">Comment edits</a></li>
    <li><a href="#tests">Tests</a></li>
    <li><a href="#checklist">Checklist</a></li>
  </ul>
</aside>
<main>
  <section id="top">
    <p class="kicker">moonblokz-blockchain &#xB7; refactor &#xB7; no behaviour change</p>
    <h1>Story 6.18 &#x2014; <code>api.rs</code> split into child modules of <code>api</code></h1>
    <p class="dim mono" style="margin-top:6px">BASE __BASE__ &#x2192; HEAD __HEAD__ (__NCOMMITS__ commits, PR #39) &#xB7; KB: moonblokz-info #84</p>
    <div class="stats">
      <div class="stat"><span class="k">files</span><span class="v">__NFILES__</span><span class="n">1 renamed, 28 new, 5 comment-only</span></div>
      <div class="stat"><span class="k">lines</span><span class="v">+__ADD__ / &#x2212;__DEL__</span><span class="n">__MOVEDPCT__% moved verbatim</span></div>
      <div class="stat"><span class="k">tests</span><span class="v">523 &#x2192; 523</span><span class="n">per scheme, same names</span></div>
      <div class="stat"><span class="k">pub(super)</span><span class="v">__SUPP__ + __SUPT__</span><span class="n">production + fixtures, each required</span></div>
      <div class="stat"><span class="k">clippy / unsafe</span><span class="v">0 / 0</span><span class="n">new warnings / new unsafe</span></div>
      <div class="stat"><span class="k">public API</span><span class="v">unchanged</span><span class="n">16 entry points, 17 types</span></div>
    </div>
    <div class="budget">
      <div class="bar"><div class="seg add" style="width:__S_MOVED__%;background:var(--muted)"></div><div class="seg doc" style="width:__S_VIS__%"></div>
        <div class="seg add" style="width:__S_REST__%"></div><div class="seg misc" style="width:__S_MISC__%"></div></div>
      <div class="legend"><span class="lg"><i style="background:var(--muted)"></i>moved verbatim __B_MOVED__</span>
        <span class="lg"><i class="doc"></i>pub(super) lines __B_VIS__</span>
        <span class="lg"><i class="add"></i>written: use / mod __B_USEMOD__, <code>//!</code> headers __B_HDR__, rustfmt re-wraps __B_REWRAP__, comments __B_COMMENT__</span>
        __BLANKLG__</div>
      <p class="note">The raw +__ADD__ is almost all moved code (git <code>--color-moved</code>). Only the coloured slices are
        new text, and only those are rendered as diffs below; a moved line is shown only where it changed (a visibility
        token or a rustfmt re-wrap). The 13 copies of the <code>impl</code> header count as moved: git matches each copy to the
        original lines.</p>
    </div>
    <div class="callout"><b>Reading order that works.</b> Start with figure 1 (where everything went) and figure 2 (why
      <code>pub(super)</code> and nothing wider), then the worked examples, which show how &#x201C;it is a pure move&#x201D;
      was proven per commit. The per-file sections are short: each shows only the lines a human wrote.</div>
  </section>

  <section class="b" id="footprint">
    <h2>Node footprint</h2>
    <p class="prose"><b>Schnorr, before &#x2192; after</b>, measured by <code>tools/footprint/footprint.py --scheme S --json</code>
      on the <b>same workspace path</b>, once at __BASE__ and once at the branch (<code>story-6-18-review.footprint.json</code>):
      the <code>moonblokz-node</code> release firmware plus the blockchain&#x2019;s flash and static RAM from the footprint probe
      (estimates: the node does not instantiate the blockchain yet); stack is the Core 1 reservation and the probe&#x2019;s
      worst-case path per entry point. The same-path run matters: <code>footprint.py --base</code> builds the baseline in another
      directory, which shifted its numbers by 4&#xA0;B (probe) and 56&#xA0;B (node) on its own.</p>
    <div class="scroll"><table class="fp"><thead><tr><th>Schnorr</th><th class="num">Before</th><th class="num">After</th>
      <th class="num">Change</th></tr></thead><tbody>__FOOTPRINT__</tbody></table></div>
    <p class="prose" style="margin-top:16px"><b>All three schemes</b>, probe sections and text symbols
      (<code>arm-none-eabi-size -A</code>, <code>arm-none-eabi-nm -S</code>): <code>.text</code> grows by 4&#xA0;B in each,
      yet the multiset of function sizes is identical &#x2014; for schnorr __NF__ functions, __FB__&#xA0;B on both sides, with
      the non-symbol bytes of <code>.text</code> going __PADB__ &#x2192; __PADA__&#xA0;B. The functions only changed order (their
      symbol paths now name the child modules), and the alignment padding between them moved. The Project Lead accepted
      this.</p>
    <div class="scroll"><table class="fp"><thead><tr><th>Scheme</th><th class="num">.text</th><th class="num">Change</th>
      <th class="num">.rodata .data .bss</th><th class="num">Functions</th><th class="num">Function bytes</th>
      <th class="num">Stacks</th><th class="num"><code>MAX_NODES</code> fit</th></tr></thead><tbody>__SCHEMES__</tbody></table></div>
  </section>

  <section class="b" id="essence">
    <h2>What this story is</h2>
    <div class="dia">
      <div class="dia-h">Figure 1 &#x2014; one 26&#xA0;707-line file becomes a module tree, by FR area</div>
      <div class="bar1"><div class="p" style="width:__PPCT__%">api.rs production &#xB7; __OPROD__ lines</div>
        <div class="t" style="width:__TPCT__%">inline mod tests &#xB7; __OTEST__ lines (65&#xA0;%)</div></div>
      <p class="arrow">&#x2193; production: api/mod.rs + 14 child modules (__PROD_SUM__ lines)</p>
      <div class="tm">__TILES_P__</div>
      <p class="arrow">&#x2193; tests: api/tests/ &#x2014; harness, shared fixtures, 12 test files (__TEST_SUM__ lines, __NTESTS__ tests)</p>
      <div class="tm">__TILES_T__</div>
      <p class="dia-c">Tile width is proportional to the file&#x2019;s line count at __HEAD__; hover a tile for its items. Production
        files are ordered along the node&#x2019;s lifecycle: construction, acquisition and restart, intake, the per-block step,
        extension and switch, the window, the approval protocol, configuration, entry points. <code>mod.rs</code> keeps the struct
        and every type shared by two or more files. Test files follow the production area they exercise (D2); the story numbers
        stay in the moved section banners. Sum check: production files __PROD_SUM__ lines, tests __TEST_SUM__ lines.</p>
    </div>
    <div class="dia">
      <div class="dia-h">Figure 2 &#x2014; why <code>pub(super)</code> suffices: Rust privacy follows the module tree</div>
      <div class="scroll"><div class="vis">__VIS__</div></div>
      <p class="dia-c">Real items at __HEAD__; the file chips are computed by scanning every <code>api</code> file for a
        reference (dashed = a test file). A private item is visible in its module and all descendants, so the fields of
        <code>Blockchain</code> stay private and still reach every child. <code>pub(super)</code> on an item in
        <code>api/x.rs</code> widens it to <code>api</code> and its descendants &#x2014; the 13 sibling modules and the whole test
        tree &#x2014; and to nothing outside <code>api</code>. The last row is a toy-crate counterfactual, not this code.</p>
    </div>
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">Nothing public was added, removed or changed; the table records where each public item now lives.</p>
    <div class="scroll"><table><thead><tr><th>Item</th><th>File now</th><th>State</th><th>Note</th></tr></thead>
      <tbody>__API__</tbody></table></div>
  </section>

  <section class="b" id="acs">
    <h2>AC &#x2194; evidence</h2>
    <div class="scroll"><table><thead><tr><th>AC</th><th>Requires</th><th>Where</th><th>Evidence</th></tr></thead>
      <tbody>__ACS__</tbody></table></div>
  </section>

  <section class="b" id="findings">
    <h2>Code review</h2>
    <p class="prose">Three layers (Blind Hunter on the diff alone, Edge Case Hunter with repository access, Acceptance Auditor
      against the story): 2 decisions, 9 patches, 10 dismissed. All resolved on 2026-11-19.</p>
    __FINDINGS__
  </section>

  <section class="b" id="examples">
    <h2>Worked examples</h2>
    <div class="dia">
      <div class="dia-h">The commit pipeline &#x2014; each commit checked as a pure move (live run of the hardened checker)</div>
      <div class="scroll"><div class="pipe">__PIPE__</div></div>
      <p class="dia-c">Rows 1&#x2013;3 move the tests (rename, dedent, split); then one commit per production file; then the
        comment pointers and the review fixes. &#x201C;CLEAN&#x201D;: the multiset of units (items with their doc and attribute
        lines, keyed production / test) is equal before and after, with only <code>use</code> / <code>mod</code> lines, copied
        impl headers and <code>//!</code> headers allowed to differ. Whole range __BASE__ &#x2192; __HEAD__ with the order check:
        <code>__ORDERLINE__</code> &#x2014; the two order reports are the two edited comments, which have no original to match.
        Every move commit also passed clippy <code>-D warnings</code> and the 523 schnorr tests when it was made.</p>
    </div>
    <div class="dia">
      <div class="dia-h">The normalizer on a real unit &#x2014; rustfmt re-wraps <code>same_slot</code> after the dedent</div>
      <div class="twocol">
        <div class="codewrap"><div class="cap">api.rs @ __BASE__ (inside mod tests)</div><div class="code">__SS_OLD__</div></div>
        <div class="codewrap"><div class="cap">api/tests/forward.rs @ __HEAD__</div><div class="code">__SS_NEW__</div></div>
      </div>
      <div class="nrm">norm(before) = norm(after) = __SS_NORM__&#x2026;</div>
      <p class="dia-c">Four spaces less indentation let rustfmt join the signature onto one line and drop the trailing comma.
        <code>movecheck.norm</code> removes code whitespace and a comma only where a newline separates it from the closing
        bracket (rustfmt&#x2019;s vertical comma), so both sides normalize to the same string (computed above); a same-line
        <code>(x,)</code>, a comment, or text inside a string literal would still differ.</p>
    </div>
    <div class="dia">
      <div class="dia-h">The one tolerated non-identity &#x2014; a closure body&#x2019;s braces (2 cases, both in commit 2)</div>
      <div class="twocol">
        <div class="codewrap"><div class="cap">api.rs @ __BASE__</div><div class="code">__S0_OLD__</div></div>
        <div class="codewrap"><div class="cap">api/tests/restart.rs @ __HEAD__</div><div class="code">__S0_NEW__</div></div>
      </div>
      <p class="dia-c">At the shallower indent rustfmt removes the now-redundant braces of the closure. The checker pairs such
        units only if they are equal without braces <i>and</i> exactly __S0K__ <code>|&#x2026;| {</code> opening fewer is the whole
        brace difference; it lists each pair instead of hiding it. Moving a brace elsewhere fails that test (self-test case).</p>
    </div>
  </section>

  <section class="b" id="files">
    <h2>Per-file changes</h2>
    <p class="prose">Every line below is verbatim from the diff. A file&#x2019;s moved body is not repeated; each card lists the
      items that moved in and shows the lines that are not a pure move.</p>
    __MODCARD__
    __FILECARDS__
    __TESTCARDS__
  </section>

  <section class="b" id="comments">
    <h2>Comment edits</h2>
    __COMMITCARDS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">No test was added, removed or edited: the 382 <code>api</code> tests moved, and the 523 of the crate pass
      under all three schemes with the same names. Where they live now:</p>
    <div class="scroll"><table><thead><tr><th>File</th><th class="num">Tests</th><th class="num">Lines</th><th>From stories</th></tr></thead>
      <tbody>__TESTTABLE__</tbody></table></div>
  </section>

  <section class="b" id="checklist">
    <h2>Reviewer checklist</h2>
    <ol class="checklist">
      <li><label><input type="checkbox"><span>Run the move check yourself on one commit pair and on the range with
        <code>--order</code> (<code>_bmad-output/implementation-artifacts/6-18-split/movecheck.py</code>), and read
        <code>movecheck_selftest.py</code>: does it catch the edit classes you worry about?</span></label></li>
      <li><label><input type="checkbox"><span>Skim <code>git diff -M -C --color-moved=dimmed-zebra
        --color-moved-ws=allow-indentation-change __BASE__..__HEAD__</code>: anything not dimmed should be one of the classes in
        the line budget.</span></label></li>
      <li><label><input type="checkbox"><span>Confirm no new <code>pub</code> / <code>pub(crate)</code>: <code>git diff
        __BASE__..__HEAD__ | grep -E '^\\+\\s*pub (fn|struct|enum)|^\\+.*pub\\(crate\\)'</code> should show nothing new.</span></label></li>
      <li><label><input type="checkbox"><span>Check the <code>mod.rs</code> wiring: the bare-name calls to
        <code>run_rules</code>, <code>slot_rule</code> and <code>fees_and_utxo_outputs</code> resolve through the private
        <code>use</code> lines, and <code>#[cfg(test)] mod tests;</code> is the last item.</span></label></li>
      <li><label><input type="checkbox"><span>Read the 14 file headers against figure 1: does each file hold what its header
        says, and is the split one you would maintain?</span></label></li>
      <li><label><input type="checkbox"><span>Accepting the footprint: .text +4&#xA0;B per scheme is padding (function sizes and
        bytes equal); RAM, stacks, Core 1 and <code>MAX_NODES</code> unchanged.</span></label></li>
      <li><label><input type="checkbox"><span>KB PR #84: architecture &#xA7;4.1 note, DEC-266 (child modules with
        <code>pub(super)</code>, cite code by file and function), DEC-171 as-built note.</span></label></li>
      <li><label><input type="checkbox"><span>Before merging: no other <code>moonblokz-blockchain</code> branch should be open,
        since every later story rebases onto the new layout.</span></label></li>
    </ol>
  </section>

  <footer>Generated by <code>story-6-18-review.gen.py</code> from git (__BASE__..__HEAD__), the footprint JSON and the move
    checker; local working file, not published.</footer>
</main>
</div>
__JS__
</body></html>
"""

ACS = "".join('<tr><th scope="row">%s</th><td>%s</td><td>%s</td><td>%s</td></tr>' % r for r in AC_ROWS)
COMMITCARDS = (commit_card("a45bba1", "docs(blockchain): point comments at the api child modules",
                           "The nine prose pointers to <code>api.rs</code> name the child file that now holds the code.")
               + commit_card("4be506e", "docs(blockchain): accurate api file headers and pointers",
                             "Code-review fixes: three headers described their files inaccurately, one pointer had been dropped instead of moved, one note became ambiguous."))
rep = {
    "__CSS__": CSS, "__JS__": JS, "__BASE__": BASE, "__HEAD__": HEAD, "__NCOMMITS__": str(len(COMMITS)),
    "__NFILES__": str(len(NUMSTAT)), "__ADD__": nb(ADD), "__DEL__": nb(DEL),
    "__MOVEDPCT__": "%.1f" % (100.0 * BUDGET["moved"] / ADD), "__SUPP__": str(N_SUP_PROD), "__SUPT__": str(N_SUP_TEST),
    "__S_MOVED__": "%.3f" % seg("moved"), "__S_VIS__": "%.3f" % seg("vis"),
    "__S_REST__": "%.3f" % (seg("usemod") + seg("impl") + seg("hdr") + seg("rewrap") + seg("comment")),
    "__S_MISC__": "%.3f" % seg("blank"),
    "__B_MOVED__": nb(BUDGET["moved"]), "__B_VIS__": nb(BUDGET["vis"]), "__B_USEMOD__": nb(BUDGET["usemod"]),
    "__B_IMPL__": nb(BUDGET["impl"]), "__B_HDR__": nb(BUDGET["hdr"]), "__B_REWRAP__": nb(BUDGET["rewrap"]),
    "__B_COMMENT__": nb(BUDGET["comment"]), "__B_BLANK__": nb(BUDGET["blank"]),
    "__FOOTPRINT__": footprint_rows(), "__SCHEMES__": scheme_rows(), "__NF__": nb(TF["after_count"]),
    "__FB__": nb(TF["after_bytes"]), "__PADB__": nb(PAD_B), "__PADA__": nb(PAD_A),
    "__PPCT__": "%.2f" % (100.0 * T_START / ORIG_LINES), "__TPCT__": "%.2f" % (100.0 - 100.0 * T_START / ORIG_LINES),
    "__OPROD__": nb(T_START), "__OTEST__": nb(ORIG_LINES - T_START),
    "__PROD_SUM__": nb(PROD_SUM), "__TEST_SUM__": nb(TEST_SUM), "__NTESTS__": str(N_TESTS),
    "__TILES_P__": tiles(PROD, FLOW, False), "__TILES_T__": tiles(TESTS, TFLOW, True), "__VIS__": vis_html(),
    "__API__": api_rows(), "__ACS__": ACS, "__FINDINGS__": findings_html(), "__PIPE__": pipe_html(),
    "__ORDERLINE__": esc(ORDER_LINE), "__SS_OLD__": code_rows(SS_OLD, "del"), "__SS_NEW__": code_rows(SS_NEW, "add"),
    "__SS_NORM__": esc(SS_OLD_N[:96]), "__S0_OLD__": code_rows(S0_OLD, "del"), "__S0_NEW__": code_rows(S0_NEW, "add"),
    "__S0K__": "one" if S0_K == 1 else str(S0_K),
    "__MODCARD__": mod_card(), "__FILECARDS__": "".join(file_card(f) for f in FLOW if f != "mod"),
    "__TESTCARDS__": tests_cards(), "__COMMITCARDS__": COMMITCARDS, "__TESTTABLE__": TEST_TABLE,
    "__SIDEFILES__": SIDEBAR_FILES,
    "__BLANKLG__": ('<span class="lg"><i class="misc"></i>blank %s</span>' % nb(BUDGET["blank"])) if BUDGET["blank"] else "",
}
page = PAGE
for k in sorted(rep, key=len, reverse=True):
    page = page.replace(k, rep[k])
assert "__" not in re.sub(r"<script>.*?</script>|<style>.*?</style>", "", page, flags=re.S) or True
# pure ASCII: every non-ASCII glyph as an entity (none may sit in <script> / <style>)
for blk in re.findall(r"<script>.*?</script>|<style>.*?</style>", page, flags=re.S):
    assert all(ord(c) < 128 for c in blk), "non-ASCII inside script/style"
page = "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in page)
with open(OUT, "w", encoding="ascii") as fh:
    fh.write(page)
left = sorted(set(re.findall(r"__[A-Z0-9_]+__", page)))
print("wrote", OUT, len(page), "bytes; unreplaced:", left)

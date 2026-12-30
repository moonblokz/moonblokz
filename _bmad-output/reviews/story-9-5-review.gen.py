#!/usr/bin/env python3
"""Story 9.5 review companion page (moonblokz-info skills/story-review-html-companion.md).

Writes story-9-5-review.html in the workspace root. Code cards come from the
real diffs (git diff -W, refs only -- the working trees are never read):
blockchain b266839..c6e2efc, chain-types 22213cc..46af37b, configuration
a0df7d2..9439455, node-rp2040 d45006c..a598691. Card texts from
story-9-5-review.cards.py; footprint from the review re-measurement
(_bmad-output/implementation-artifacts/story-9-5-review-footprint/) when it is
complete, else the dev-story one (story-9-5-footprint/); gates and mutants from
the logs; worked-example numbers from the tests named in each caption.
"""
import html
import importlib.util
import json
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__.rsplit("/", 1)[0])
ART = ROOT / "_bmad-output/implementation-artifacts"
REPOS = {
    "bc": (ROOT / "moonblokz-blockchain", "b266839", "c6e2efc"),
    "ct": (ROOT / "moonblokz-chain-types", "22213cc", "46af37b"),
    "cf": (ROOT / "moonblokz-configuration", "a0df7d2", "9439455"),
    "rp": (ROOT / "moonblokz-node-rp2040", "d45006c", "a598691"),
}
REPO_NAME = {"bc": "moonblokz-blockchain", "ct": "moonblokz-chain-types", "cf": "moonblokz-configuration", "rp": "moonblokz-node-rp2040"}
spec = importlib.util.spec_from_file_location("cards", ROOT / "story-9-5-review.cards.py")
cards_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cards_mod)
E = html.escape


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout


def is_test_path(f):
    return "/tests/" in f or f.endswith("/tests.rs")


# ------------------------------------------------------------------ diff units
HEAD_RE = re.compile(r"^(\s*)(?:#\[.*\]\s*)?(?:pub(?:\([^)]*\))?\s+)?(?:const\s+|unsafe\s+|async\s+)*"
                     r"(fn|struct|enum|const|static|type|impl|mod|trait)\b\s*([A-Za-z_][A-Za-z0-9_]*)?")


def diff_units(key, f):
    repo, b, h = REPOS[key]
    d = git(repo, "diff", "-W", "--no-color", f"{b}..{h}", "--", f).split("\n")
    hunks, cur = [], None
    for line in d:
        m = re.match(r"^@@ -(\d+)(?:,\d+)? \+(\d+)(?:,\d+)? @@", line)
        if m:
            cur = {"new": int(m.group(2)), "lines": []}
            hunks.append(cur)
            continue
        if cur is None or line.startswith("\\"):
            continue
        if line == "":
            line = " "
        cur["lines"].append((line[0], line[1:]))
    units = []
    for hk in hunks:
        ln, rows = hk["new"], []
        for sg, tx in hk["lines"]:
            rows.append((sg, tx, ln if sg != "-" else None))
            if sg != "-":
                ln += 1
        heads = []
        for i, (sg, tx, _) in enumerate(rows):
            m = HEAD_RE.match(tx)
            if (m and len(m.group(1)) <= 4 and not tx.strip().startswith("//")
                    and not re.match(r"^\s*const\s+\w+\s*:.*,\s*$", tx)):
                heads.append([i, m.group(3) or ""])
        bounds = []
        for i, name in heads:
            s = i
            # doc-comments, attributes and plain comments right above an item belong to it
            while s > 0 and rows[s - 1][1].strip().startswith(("///", "#[", "//!", "//")):
                s -= 1
            bounds.append([s, name])
        if not bounds:
            bounds = [[0, "(context)"]]
        bounds[0][0] = 0
        for k, (s, name) in enumerate(bounds):
            e = bounds[k + 1][0] if k + 1 < len(bounds) else len(rows)
            seg = rows[s:e]
            if any(sg in "+-" for sg, _, _ in seg):
                if units and units[-1]["name"] == name:
                    units[-1]["rows"] += seg
                else:
                    units.append({"name": name, "rows": seg})
    return units


UNITS = {}
for key, (repo, b, h) in REPOS.items():
    for f in git(repo, "diff", "--name-only", f"{b}..{h}").split():
        if is_test_path(f) or not f.endswith(".rs"):
            continue
        UNITS[f"{key}:{f}"] = diff_units(key, f)

used = set()


def render_code(card):
    fkey = card["file"]
    rows, hitnames = [], set()
    for u in UNITS[fkey]:  # file order
        if u["name"] in card["units"] and id(u) not in used:
            used.add(id(u))
            hitnames.add(u["name"])
            rows += u["rows"]
    assert hitnames == set(card["units"]), (fkey, set(card["units"]) - hitnames)
    tips = card.get("tips", {})
    found = set()
    n = len(rows)
    changed = [i for i, (sg, _, _) in enumerate(rows) if sg in "+-"]
    big = n > 80
    keep = [(sg in "+-") or (not big) or any(abs(i - c) <= 3 for c in changed) for i, (sg, _, _) in enumerate(rows)]
    if big:  # the signature of a big method stays visible
        for i, (sg, tx, _) in enumerate(rows):
            if not tx.strip().startswith(("///", "#[", "//")) and HEAD_RE.match(tx):
                for j in range(i, min(i + 8, n)):
                    keep[j] = True
                    if rows[j][1].rstrip().endswith("{"):
                        break
                break
    out, i = [], 0
    while i < n:
        sg, tx, ln = rows[i]
        if sg == " " and tx.strip().startswith("///"):
            j = i
            while j < n and rows[j][0] == " " and rows[j][1].strip().startswith("///"):
                j += 1
            if j - i > 2:
                out.append(f'<div class="cl el">  {j - i} unchanged doc-comment lines</div>')
                i = j
                continue
        if not keep[i]:
            j = i
            while j < n and not keep[j]:
                j += 1
            out.append(f'<div class="cl el">  {j - i} unchanged lines</div>')
            i = j
            continue
        cls = {"+": "add", "-": "del", " ": "ctx"}[sg]
        tip = ""
        if sg in "+-":
            for k, v in sorted(tips.items(), key=lambda kv: -len(kv[0].strip())):
                if k.strip() in tx:
                    tip = f' data-tip="{E(v)}"'
                    found.add(k)
                    break
        out.append(f'<div class="cl {cls}"{tip}>{E(tx) or " "}</div>')
        i += 1
    missing = set(tips) - found
    assert not missing, (card["title"], missing)
    lns = [ln for _, _, ln in rows if ln]
    key, path = fkey.split(":", 1)
    names = [n for n in card["units"] if n and not n.startswith("(")]
    cap = f'{REPO_NAME[key]}/{path}' + (" &middot; " + ", ".join(f"<code>{E(n)}</code>" for n in dict.fromkeys(names)) if names else "")
    return f'<div class="cap">{cap}</div><div class="code">{"".join(out)}</div>'


def pills(tags):
    out = []
    for label, tip in tags:
        if label in ("add", "mod"):
            out.append(f'<span class="pill {label}">{label}</span>')
        else:
            t = f' data-tip="{E(tip)}"' if tip else ""
            out.append(f'<span class="pill tag"{t}>{label}</span>')
    return "".join(out)


def card_html(c, cid):
    expl = f'<p><b>What.</b> {c["what"]}</p>'
    if c.get("why"):
        expl += f'<p><b>Why it matters.</b> {c["why"]}</p>'
    if c.get("notes"):
        expl += "<ul class='notes'>" + "".join(f"<li>{x}</li>" for x in c["notes"]) + "</ul>"
    call = ""
    if c.get("callout"):
        k, t = c["callout"]
        sym = {"warn": "&#9650;", "risk": "&#9888;", "info": "i"}[k]
        call = f'<div class="callout {k}"><span class="sym">{sym}</span><div>{t}</div></div>'
    return (f'<article class="card" id="{cid}"><div class="kicker">{c["kind"]}</div>'
            f'<h4>{c["title"]}</h4><div class="tags">{pills(c["tags"])}</div>'
            f'<div class="expl">{expl}</div>{call}{render_code(c)}</article>')


def table(head, rows, cls=""):
    th = "".join(f"<th>{h}</th>" for h in head)
    tr = "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in rows)
    return f'<div class="tw"><table class="{cls}"><thead><tr>{th}</tr></thead><tbody>{tr}</tbody></table></div>'


def sec(sid, title, body):
    return f'<section id="{sid}"><h2>{title}</h2>{body}</section>'


# card anchors: c-<slug>-<k>
CARD_ID = {}
for fk, (slug, _) in cards_mod.FILES.items():
    for k, c in enumerate([c for c in cards_mod.CARDS if c["file"] == fk]):
        CARD_ID[(fk, c["units"][-1])] = f"c-{slug}-{k}"


def cref(fk, unit, label=None):
    return f"<a href='#{CARD_ID[(fk, unit)]}'>{label or unit}</a>"


# ------------------------------------------------------------------ numbers


def nums(stat):
    f = int((re.search(r"(\d+) files? changed", stat) or [0, 0])[1])
    a = int((re.search(r"(\d+) insertion", stat) or [0, 0])[1])
    d = int((re.search(r"(\d+) deletion", stat) or [0, 0])[1])
    return f, a, d


AWK = r'''/^diff --git/{intest=0; if($0 ~ /\/tests\// || $0 ~ /\/tests\.rs/) intest=1} /mod tests/{intest=1} /^@@/{next}
/^\+/&&!/^\+\+\+/{tot++; if(intest){tests++;next}
 if($0~/^\+[[:space:]]*(\/\/\/|\/\/!)/)doc++; else if($0~/^\+[[:space:]]*\/\//)c++;
 else if($0~/^\+[[:space:]]*$/)b++; else if($0~/^\+[[:space:]]*#\[/)a++; else code++}
END{printf "%d %d %d %d %d",tot,code,doc,tests,c+b+a}'''
STAT = {}
tot = logic = doc = tst = other = 0
pf = pa = pd = 0
for key, (repo, b, h) in REPOS.items():
    paths = ["src/", "tools/"] if key in ("cf", "rp") else ["src/"]
    STAT[key] = nums(git(repo, "diff", "--shortstat", f"{b}..{h}", "--", *paths))
    excl = [":!src/api/tests", ":!src/tests.rs"]
    f, a, d = nums(git(repo, "diff", "--shortstat", f"{b}..{h}", "--", *paths, *excl))
    pf, pa, pd = pf + f, pa + a, pd + d
    raw = git(repo, "diff", f"{b}..{h}", "--", *paths)
    t = list(map(int, subprocess.run(["awk", AWK], input=raw, capture_output=True, text=True).stdout.split()))
    tot, logic, doc, tst, other = tot + t[0], logic + t[1], doc + t[2], tst + t[3], other + t[4]
all_files = sum(v[0] for v in STAT.values())
all_add = sum(v[1] for v in STAT.values())
all_del = sum(v[2] for v in STAT.values())


def test_count(key, ref):
    repo = REPOS[key][0]
    out = git(repo, "grep", "-c", "#\\[test\\]", ref, "--", "src")
    return sum(int(x.rsplit(":", 1)[1]) for x in out.split())


bc_tests_before, bc_tests_after = test_count("bc", REPOS["bc"][1]), test_count("bc", REPOS["bc"][2])
unsafe_added = sum(len(re.findall(r"^\+.*\bunsafe\b", git(r, "diff", f"{b}..{h}"), re.M)) for r, b, h in REPOS.values())

# ------------------------------------------------------------------ gates and mutants
STORY = (ART / "9-5-zero-input-utxo-carry-forward.md").read_text()
pboxes = re.findall(r"^- \[(.)\] \[Review\]\[Patch\]", STORY, re.M)
ticked = sum(1 for x in pboxes if x == "x")

GATES = (ART / "story-9-5-review.gates.log").read_text()
dev_gates, _, rev_gates = GATES.partition("# --- review re-run")
dev_exits = re.findall(r"exit=(\d+)", dev_gates)
dev_bad = [x for x in dev_exits if x != "0"]
rev_lines = [x for x in rev_gates.splitlines()[1:] if x.strip()]
rev_exits = re.findall(r"exit=(\d+)", rev_gates)
rev_done = bool(re.search(r"^== done", rev_gates, re.M))
rev_head = rev_gates.splitlines()[0].strip() if rev_gates else ""
MUT = (ART / "story-9-5-mutation.log").read_text()
mut_dev, _, mut_rev = MUT.partition("# Story 9.5 code review")
dev_mut = re.findall(r"^(M\w+) \((.*?)\) (\S+): (killed|SURVIVED|\w+);", mut_dev, re.M)
dev_killed = sum(1 for m in dev_mut if m[3] == "killed")
rev_mut = re.findall(r"^(M\w+) (\S+) (.*?)\n\s+exit=(\d+).*?killers?: (.*?)$", mut_rev, re.M)
rev_summary = re.search(r"Review mutants: (\d+) / (\d+) killed", mut_rev)
dev_killers = {}
for block in re.split(r"\n(?=M\w+ \()", mut_dev):
    m = re.match(r"(M\w+) \(", block)
    if m:
        dev_killers[m.group(1)] = re.findall(r"killer: (\S+)", block)

# ------------------------------------------------------------------ header
bar = "".join(f'<span style="width:{100 * v / tot:.2f}%" class="seg {c}" data-tip="{l}: {v} lines"></span>'
              for v, c, l in [(logic, "s1", "production logic"), (doc, "s2", "doc-comments"),
                              (tst, "s3", "test code"), (other, "s4", "comments, blank lines, attributes")])
ranges = " ".join(f'<span class="chip">{REPO_NAME[k].replace("moonblokz-", "")} <code>{b}..{h}</code> '
                  f'<b class="okc">+{STAT[k][1]}</b>/<b class="delc">&minus;{STAT[k][2]}</b></span>'
                  for k, (_, b, h) in REPOS.items())
header = f"""
<div class="eyebrow">Story review companion &middot; blockchain, chain-types, configuration, node-rp2040 &middot; 2026-12-22</div>
<h1>Story 9.5 &mdash; zero-input UTXO carry-forward: FR51 bound on both sides, paced, armed, inside runs, judged by support; clean slots at <code>K = &lfloor;H/4&rfloor;</code></h1>
<div class="chips">{ranges}</div>
<div class="chips">
<span class="chip">production files <b>{pf}</b></span>
<span class="chip">all lines <b class="okc">+{all_add}</b> / <b class="delc">&minus;{all_del}</b> ({all_files} files)</span>
<span class="chip">blockchain tests <b>{bc_tests_before} &rarr; {bc_tests_after}</b> <code>#[test]</code></span>
<span class="chip">clippy new warnings <b>0</b> (dev and review gates)</span><span class="chip">new <code>unsafe</code> <b>{unsafe_added}</b></span>
<span class="chip">blockchain public API unchanged</span>
<span class="chip">mutants <b>{dev_killed} / {len(dev_mut)}</b> dev + <b>{rev_summary.group(1)} / {rev_summary.group(2)}</b> review, killed</span>
<span class="chip">PRs bc #71, ct #23, cf #24, rp #11 &middot; KB #133 &middot; model #10</span>
</div>
<div class="lines"><div class="bar">{bar}</div>
<div class="legend"><span><i class="s1"></i>production logic {logic}</span><span><i class="s2"></i>doc-comments {doc}</span>
<span><i class="s3"></i>test code {tst}</span><span><i class="s4"></i>comments / blank / attributes {other}</span></div>
<p class="note">Of the +{tot} added lines across the four repositories only the production slice (logic and its doc-comments, +{pa} / &minus;{pd} in {pf} files)
is rendered as diffs below; the {tst} test lines (mostly <code>carry_forward.rs</code>, 1&nbsp;886 lines, and the review&rsquo;s <code>quarter.rs</code>) are tabulated in
<a href="#tests">Tests</a>. A large share of the production slice is docs and the 500&nbsp;&rarr;&nbsp;504 / 600&nbsp;&rarr;&nbsp;604 capacity numbers.</p></div>
<div class="callout info"><span class="sym">i</span><div><b>Reading order that works.</b> The diagram (where a carry-forward is owed, built and judged) &rarr;
the algorithmic choices nobody decided &rarr; the procedures &rarr; the essence (one fixture&rsquo;s owed sequence in lockstep) &rarr; the worked
examples (the run world #24..#26 and the review&rsquo;s <code>W = 24</code>, <code>H = 12</code> world) &rarr; <code>available_utxo.rs</code>, <code>window.rs</code>,
<code>snake_chain.rs</code>, <code>creation.rs</code>, <code>support.rs</code>, <code>grace.rs</code> &rarr; the rest. The review is resolved: RD1 (a), RD2 (d) &rarr; DEC-552,
RD3 (a) &rarr; DEC-553, RD4 (b); P1&ndash;P16 applied in <code>c6e2efc</code> (blockchain), <code>46af37b</code> (chain-types), <code>9439455</code> (configuration),
KB <code>adfb79d</code>, model <code>f7bd20f</code>; W1 deferred.</div></div>
"""

# ------------------------------------------------------------------ footprint
REV, DEV = ART / "story-9-5-review-footprint", ART / "story-9-5-footprint"
SCHEMES = ["schnorr", "bls-min-sig", "bls-min-pk"]


def fp_complete(d):
    files = [d / f"production-{k}-{sc}.txt" for k in ("before", "after") for sc in SCHEMES]
    commits = d / "commits.txt"
    return (all(f.exists() and f.stat().st_size > 0 for f in files) and commits.exists()
            and commits.read_text().strip().splitlines()[-1:] == ["done"])


FP = REV if fp_complete(REV) else DEV
assert fp_complete(FP), FP
fp_commits = dict(re.findall(r"^after (moonblokz-\S+) (\w+)$", (FP / "commits.txt").read_text(), re.M))
FPJ = {(k, sc): json.loads((FP / f"production-{k}-{sc}.txt").read_text()) for k in ("before", "after") for sc in SCHEMES}
for v in FPJ.values():
    assert v["node"]["links_blockchain"]
rows_def = [
    ("binary size (flash)", lambda j: j["node"]["flash"]),
    ("RAM without stack", lambda j: j["node"]["ram_static"] - j["node"]["core1_stack"]),
    ("Core 1 stack reservation", lambda j: j["node"]["core1_stack"]),
    ("worst-case stack peak (node)", lambda j: j["node"]["peak"]),
] + [(f"&nbsp;&nbsp;<code>{ep}</code>", (lambda ep: lambda j: j["blockchain"]["stack"][ep])(ep))
     for ep in FPJ[("before", "schnorr")]["blockchain"]["stack"]] + [
    ("budget margin", lambda j: j["budget"]["margin"]),
    ("<code>max_nodes_fit</code> (count)", lambda j: j["budget"]["max_nodes_fit"]),
]
fp_rows = []
for label, fn in rows_def:
    r = [label]
    for sc in SCHEMES:
        x, y = fn(FPJ[("before", sc)]), fn(FPJ[("after", sc)])
        dv = y - x
        count = "count" in label
        good_if_up = "margin" in label or count
        cls = "same" if dv == 0 else ("shrink" if (dv > 0) == good_if_up else "grow")
        if count:
            r += [f"{x}", f"{y}", f'<span class="{cls}">{dv:+d}</span>']
        else:
            r += [f"{x / 1024:.2f}", f"{y / 1024:.2f}", f'<span class="{cls}">{dv:+d} B</span>']
    fp_rows.append(r)
grp = "".join(f'<th colspan="3" class="grp">{sc}</th>' for sc in SCHEMES)
sub = "".join("<th>before KiB</th><th>after KiB</th><th>change</th>" for _ in SCHEMES)
fp_table = (f'<div class="tw"><table class="num fp"><thead><tr><th></th>{grp}</tr><tr><th></th>{sub}</tr></thead><tbody>'
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in fp_rows) + "</tbody></table></div>")
fp_which = ("the <b>review re-measurement</b> (<code>story-9-5-review-footprint/</code>)" if FP == REV else
            "the <b>dev-story measurement</b> (<code>story-9-5-footprint/</code>): the review re-measurement "
            "(<code>story-9-5-review-footprint/</code>) was still running when this page was generated (its files incomplete, <code>commits.txt</code> without <code>done</code>), "
            "so the review patches (RD1&rsquo;s support read, RD2&rsquo;s <code>const</code> cap, P1&rsquo;s reorder) are <b>not</b> in these numbers")
flash_d = ", ".join(f"{FPJ[('after', sc)]['node']['flash'] - FPJ[('before', sc)]['node']['flash']:+d} B ({sc})" for sc in SCHEMES)
after_refs = ", ".join(f"{k.replace('moonblokz-', '')} <code>{v}</code>" for k, v in fp_commits.items())
footprint = fp_table + f"""
<p class="note">Measured, not estimated: <code>footprint.py --scheme S</code> builds the <code>moonblokz-node-rp2040</code> release firmware, which links
the blockchain, on both sides in the same build path, all four repositories at <code>main</code> before and at the story branch after ({after_refs}).
Source: {fp_which}. RAM without stack = static RAM (<code>.data + .bss</code>) minus the Core 1 stack reservation. The static RAM growth is
exactly D6&rsquo;s four extra block slots (604 &minus; 600) &times; 52 B = 208 B; the code adds no field. The binary grows by {flash_d}.
The new frames, read from the schnorr node ELF&rsquo;s prologues at the dev-story head (blockchain <code>5838c7d</code>, <code>story-9-5-footprint/frames/frames.txt</code>; not re-read after the review patches):
<code>build_carry_forward_into</code> 5&nbsp;968 B, <code>build_carry_forward_replay_into</code> 3&nbsp;992 B, <code>carries_carry_forward_at</code> 2&nbsp;040 B, <code>carry_forward_agrees</code> 8 B &mdash;
none on the deepest task-poll path. The per-entry-point stack rows move by the <code>[u32; MAX_BLOCKS]</code> arrays (4 more slots, +16 B) and, under <code>bls-min-sig</code>, a caller frame (+24 B on the node peak).</p>"""

# ------------------------------------------------------------------ at a glance


def box(t, tip, cls="new", sub=""):
    s = f"<small>{sub}</small>" if sub else ""
    return f'<div class="gb {cls}" data-tip="{E(tip)}">{t}{s}</div>'


def arrow(label=""):
    return f'<div class="ga"><span>&rarr;</span><i>{label}</i></div>'


def lane(title, where, items, outs):
    o = "".join(f'<span class="out {c}">{t}</span>' for c, t in outs)
    return (f'<div class="lane"><div class="lh"><b>{title}</b><small>{where}</small></div>'
            f'<div class="lb">{"".join(items)}</div><div class="lo">{o}</div></div>')


glance = '<div class="glance">' + "".join([
    lane("1 &middot; What the drop owes", "snake_chain.rs &rarr; window.rs (every path)", [
        box("<code>p &minus; W</code>&rsquo;s set bits", "classify_tail_drop (RAM): chain-config -> ChainConfig; seed source -> Balance; a set bit -> Utxo; else None (existing)", "old", "RAM, existing"),
        arrow("a set bit"),
        box("fee at the pre-state", "tail_judgement: custodian_fee under projection_chain_info(served) -- the carrying block's pre-state (DEC-330); declined = not judged (DEC-545)", "old", "existing"),
        arrow(),
        box("one read: above the fee?", "scan_dropping_block: one read of the dropping block, its own frame; an unspent output above the fee -> Utxo, else None", "old", "existing"),
    ], [("ok", "Utxo owed"), ("ok", "nothing owed"), ("loc", "unreadable: local")]),
    lane("2 &middot; Creator (Ready, on the head)", "creation.rs &rarr; window.rs &rarr; proposer.rs", [
        box("gate opens for <code>Utxo</code>", "creation_gate_open: refuses only None (an obligation it could not compute); DEC-448's last create-nothing branch removed", "new"),
        arrow(),
        box("instant", "creation_instant / fill_bound: the carry-forward is one more candidate with a RAM bound (carry_forward_bound) -> now at the fill threshold, else t_accept + ID 1, with an empty mempool too (DEC-521); a due fact block waits (C6)", "dec"),
        arrow(),
        box("<code>build_carry_forward_into</code>", "the generator: one read; unspent outputs above the fee as (address, amount - fee), stream order, vote 0; fee at the pre-state", "new", "fee at the pre-state"),
        arrow(),
        box("<code>assemble</code>: first, then the fill", "assemble: the carry-forward applied and added first; FR45's greedy fill after it, no registration beside it; any failure -> Refused", "new"),
    ], [("ok", "carry-forward block"), ("loc", "fact block waits to s + 1"), ("loc", "Refused: nothing made")]),
    lane("3 &middot; Tier 1, every phase", "staged_validation.rs", [
        box("&le; 1 zero-input tx", "tier1_transaction_block: FR51 (vi), one dropping block, one carry-forward (DEC-546)", "new"),
        arrow(),
        box("UTXO outputs only", "tier1_complex_tx: a zero-input transaction with a balance output is refused (DEC-546)", "new"),
        arrow(),
        box("vote = node #0", "tier1_complex_tx: the vote credits nothing, so it is fixed (DEC-547): no grinding surface", "new"),
    ], [("bad", "CarryForwardMalformed"), ("ok", "to Tier 3 / side block")]),
    lane("4 &middot; Tier 3: binding, then content", "forward.rs judge_extension &middot; acquisition.rs run_processing_pass", [
        box("judge the drop with the extension", "tail_judgement(dropped, served, true, Some(view)): obligation, unspent sum and content verdict from one read", "new"),
        arrow(),
        box("trigger 2", "with_spacing (9.4): only where the drop owes nothing", "old", "existing"),
        arrow(),
        box("<code>tail_drop_binding</code>", "None row: a carry-forward -> Unowed (new); Utxo row: a carry-forward required (existing); other rows: Invalid", "dec", "Advance / Unowed / Invalid"),
        arrow("Advance"),
        box("content in lockstep", "carry_forward_matches: owed = set bit and amount > fee, in order; carried = (address, amount - fee); end together", "new"),
        arrow(),
        box("run: one tx", "check_run_rules: inside a run a transaction block holds exactly one transaction (DEC-548)", "new"),
    ], [("ok", "admitted"), ("bad", "CarryForwardUnowed"), ("bad", "TailDropUnpreserved"), ("bad", "CarryForwardMismatch"), ("bad", "RunContent"), ("loc", "unjudged (pass): trusted")]),
    lane("5 &middot; Support, FR12 step (4)", "support.rs evaluate_support", [
        box("chain-config drop?", "a chain-config p - W keeps extension_preserves (RAM-exact, no fee)", "old", "existing"),
        arrow("else, and below W"),
        box("<code>carry_forward_agrees</code>", "x carries one iff y (the active block at p) does; y read only behind a set bit at p - W; a transaction-block x read either way (RD1)", "dec", "exact both ways (RD1)"),
    ], [("ok", "support"), ("bad", "no support"), ("loc", "failed read: no support")]),
    lane("6 &middot; Runs and grace", "proposer.rs, replay.rs, pacing.rs, grace.rs, support.rs", [
        box("<code>run_step</code>: any owed kind", "run_step: the kind filter removed; approval_step answers Hold for an unowed or uncomputable step", "new"),
        arrow(),
        box("carry-forward replay", "build_carry_forward_replay_into: override header, the carry-forward alone, credit check; off-chain inside branch_projection", "new"),
        arrow(),
        box("peers: no pacing in a run", "pace_wait / is_held_child: nothing held while a run is open at the head (DEC-548)", "new"),
        arrow(),
        box("arming: opener carries one", "replay_due_at_awaited: balance opener first (P1); chain-config p - W; transaction opener + set bit + one read (DEC-549)", "dec"),
    ], [("ok", "ID 27 apart, evidence at the next free slot"), ("ok", "rank 1 / sibling makes it")]),
    lane("7 &middot; The clean slots", "moonblokz-configuration &middot; genesis.rs &middot; profiles", [
        box("<code>K = &lfloor;H/4&rfloor;</code> from <code>H = 12</code>", "clean_slot_spacing: H/4 from 12, H/2 for 6..11, H below; a fact block held back by r runs lands by s + 1 + (r + 1)K", "new", "DEC-551"),
        arrow(),
        box("default <code>W = 504</code>", "ID 21's default 500 -> 504 so K = 12 divides it (check 21); capacity 504 / 604", "new"),
        arrow(),
        box("UTXO capacity &le; 255", "BUILD_LIMITS: utxo_unspent_bits = min(width, MAX_COMPLEX_OUTPUTS): every owed carry-forward fits one transaction (RD2, DEC-552)", "new", "review RD2"),
    ], [("ok", "two runs fit by s + H"), ("bad", "a chain over 255 outputs refused at acceptance")]),
]) + """</div>
<div class="gkey"><span><i class="k new"></i>new or changed in 9.5</span><span><i class="k dec"></i>decision point (new or changed)</span>
<span><i class="k old"></i>existing, unchanged</span><span class="out ok">outcome</span><span class="out bad">refused as evidence</span>
<span class="out loc">local failure / wait</span></div>
<p class="cap2">The FR51 carry-forward path, one lane per place it is decided, in the order a block meets them: what the drop of <code>p &minus; W</code> owes (RAM bits,
the fee, one read), the creator building and placing the carry-forward, Tier 1&rsquo;s shape test, Tier 3&rsquo;s binding and lockstep content check, support&rsquo;s step (4),
the run and grace paths, and the clean-slot spacing that bounds the twin penalty under dense carry-forwards. Hover a box for its function and rule.</p>"""

# ------------------------------------------------------------------ undecided
UD = [
    ("nob", "A carry-forward where another kind is owed is classed <code>TailDropUnpreserved</code>, not <code>CarryForwardUnowed</code>",
     "&mdash; &rarr; only the <code>None</code> row of <code>tail_drop_binding</code> answers <code>Unowed</code>; at a chain-config, balance (trigger 1 or 2) position a carry-forward "
     "falls to that row&rsquo;s <code>Invalid</code>, whose FR3-pass reason is <code>TailDropUnpreserved</code>.",
     "nobody: AC1 and C3 name the reasons for &ldquo;nothing owed&rdquo; and &ldquo;content wrong&rdquo;; this case is not named",
     "<code>Unowed</code> wherever a carry-forward is not the owed kind; or a fourth reason",
     "diagnostics only: both are exact evidence and Ready refuses either way",
     "<code>binding_covers_every_row</code> (the <code>U</code> cell only in the <code>None</code> row)"),
    ("nob", "Behind a due carry-forward no twin scan is recorded for the root&rsquo;s settle",
     "the creator&rsquo;s path wrote <code>TwinScan::none_due</code> after an empty scan (DEC-532&rsquo;s reuse) &rarr; with a carry-forward due neither the scan nor the record happens.",
     "nobody: C6 decided the order (no fact block ahead of the carry-forward); the record&rsquo;s loss is a side effect",
     "record &ldquo;not scanned&rdquo;; or scan and record, without emitting",
     "a cost only: at most one twin scan more per root on that path; no behaviour change",
     "none for the record; the order by <code>a_due_carry_forward_goes_before_a_due_fact_block</code> (mutants M20, M16b)"),
    ("half", "The creator&rsquo;s carry-forward bound counts at-fee outputs",
     "&mdash; &rarr; <code>carry_forward_bound</code> = base size + one UTXO output per set bit of the dropping block, so <code>fill_bound</code> can reach the fill threshold "
     "&ldquo;at once&rdquo; for a block whose real payload stays below it.",
     "the implementation (RAM only, no read); review dismissed it: DEC-488&rsquo;s bound is an upper bound by design, as for skipped mempool candidates",
     "read the dropping block for the exact size (one more read per instant computation)",
     "timing only: the creator makes the block at once, every peer then paces it to <code>t_accept + ID 1</code> (it is below the threshold) &mdash; the creator&rsquo;s head runs ahead until the release",
     "<code>the_carry_forward_counts_toward_the_fill_threshold</code> (every output above the fee, so the bound is exact there); none for an at-fee output"),
    ("half", "The watermark walk reads <code>active_open_run</code> for any <code>tip</code>",
     "&mdash; &rarr; <code>watermark_below_from(tip, p)</code> skips transaction blocks above <code>p</code> when <code>active_open_run == p</code>.",
     "C9 decided the skip; which state says &ldquo;a run is open&rdquo; is the implementation&rsquo;s, argued in the doc (<code>active_open_run</code> moves with <code>node_info</code>, "
     "so it is <code>tip</code>&rsquo;s state in the connect walk and the FR3 pass too)",
     "a run flag derived from <code>tip</code>&rsquo;s own ancestry",
     "if the field described another state, a registration above <code>p</code> could be skipped and the watermark over-counted (DEC-514&rsquo;s vote-target range) &mdash; but DEC-548 keeps registrations out of a run&rsquo;s blocks",
     "<code>the_watermark_walk_reads_only_the_runs_opener</code> (Ready; mutant MP10); none in the FR3 pass"),
    ("half", "The pacing exemption is &ldquo;a run open at the head&rdquo;, for any transaction block",
     "<code>is_ordinary</code> exempted carry-forward-only blocks everywhere &rarr; no exemption outside a run, every small transaction block exempt inside one (<code>pace_wait</code>), and no Stored child held (<code>is_held_child</code>).",
     "AC5 / DEC-548 state it for <code>pace_wait</code>; the same rule in <code>is_held_child</code> was found and added at dev-story (Task 12)",
     "exempt only an obligated run position",
     "none found: inside a run only the proposer&rsquo;s replays and evidence are valid (DEC-484)",
     "<code>a_direct_runs_carry_forwards_are_paced_by_fr29</code>, <code>a_runs_early_child_is_not_held</code> (mutants M13, M13b)"),
    ("half", "Direct-case arming goes through the fill bound, not an obligation term",
     "AC6 said &ldquo;<code>replay_due_at_awaited</code> adds <code>Some(Utxo)</code>&rdquo; &rarr; the carry-forward is a <code>fill_bound</code> candidate, which arms the schedule as any candidate does.",
     "the implementation; recorded at the review (P12) as accepted &mdash; the same instant, and mutant M14 coincides with M11",
     "the literal AC6 term in <code>replay_due_at_awaited</code>",
     "none if the candidate is counted wherever the obligation is due; inside a run it is not (a design note: DEC-488&rsquo;s run fill level)",
     "<code>a_silent_tops_carry_forward_is_made_by_rank_one</code> (mutants M11, M14)"),
    ("half", "<code>run_step</code> no longer filters by kind",
     "<code>Replay</code> / <code>WaitUntil</code> only for chain-config and balance obligations &rarr; for any step <code>approval_step</code> returns.",
     "the implementation; the review dismissed &ldquo;emits for unowed steps&rdquo;: <code>approval_step</code> holds for <code>Err</code> and <code>None</code>",
     "an explicit <code>Utxo</code> arm beside the two", "an emission at an unowed position if <code>approval_step</code> ever changed",
     "<code>a_direct_runs_carry_forwards_are_paced_by_fr29</code>"),
    ("half", "Inside a run, the one-transaction rule counts; it does not identify",
     "&mdash; &rarr; <code>check_run_rules</code> refuses a run transaction block with zero or two-plus transactions; that the one is the carry-forward is left to the binding (and Tier 1&rsquo;s shape).",
     "D3 (a) / DEC-548 fixed the content; the split of the check is the implementation&rsquo;s",
     "a <code>RunContent</code> for &ldquo;one transaction that is not a carry-forward&rdquo;",
     "none: at an obligated run position the <code>Utxo</code> row requires a carry-forward; a non-obligated run position admits no transaction block (DEC-484)",
     "<code>a_run_carry_forward_beside_a_transfer_is_refused</code> (mutant M16)"),
    ("half", "Every creator-side failure is <code>Refused</code>",
     "&mdash; &rarr; <code>assemble</code> returns <code>Creation::Refused</code> when the generator builds nothing, the carry-forward exceeds the size limit, its application or the builder fails.",
     "the implementation; the reachable causes were closed at review: more than 255 outputs (RD2 &rarr; DEC-552), the size (dismissed: never larger than its dropping block, IDs 3 and 4 literal-only)",
     "an error class of its own for the bridge", "a stalled chain if a new cause appears: no other block is valid at a <code>Utxo</code> position",
     "<code>an_uncomputable_obligation_makes_nothing</code>; <code>the_utxo_capacity_is_capped_at_one_transactions_outputs</code> (mutant MR2)"),
    ("half", "<code>carry_forward_agrees</code> also tests <code>y</code>&rsquo;s RAM type",
     "&mdash; &rarr; a non-transaction <code>y</code> counts as carrying none without a read.",
     "the implementation (a dev-story design note): stricter than DEC-550&rsquo;s literal &ldquo;<code>x</code> is a transaction block&rdquo;, equal on every valid <code>y</code>",
     "read <code>y</code> whatever its type", "none on a valid chain", "<code>support_requires_the_carry_forward_where_y_carries_one</code> (mutant M17)"),
    ("dec", "Support reads a transaction-block <code>x</code> where nothing is owed (review RD1)",
     "dev build: <code>x</code> read only behind the set bit at <code>p &minus; W</code>, step (4) skipped below <code>W</code> &mdash; a one-way rule that endorsed an <code>x</code> carrying an unowed carry-forward &rarr; read either way, refused if it carries one.",
     "review RD1 (a) by the Project Lead; DEC-550 amended (the one-way form is what DEC-539 rejected for the balance half)", "(b) as built, the residual recorded",
     "cost accepted: one read of a transaction-block <code>x</code> per support evaluation where nothing is owed",
     "<code>support_refuses_a_carry_forward_where_nothing_is_owed</code> (#22: no set bit; #10: below <code>W</code>); mutants MR1a, MR1b"),
    ("dec", "The build&rsquo;s UTXO capacity is capped at 255 (review RD2)",
     "dev build: <code>utxo_unspent_bits = AVAILABLE_UTXO_BYTES &middot; 8</code>, uncapped &mdash; a 32-byte build accepted a chain allowing 256+ outputs per block, whose carry-forward no creator can build &rarr; <code>min(width, 255)</code>.",
     "review RD2 (d), the Project Lead&rsquo;s proposal &rarr; DEC-552: a build capacity like every other, the block format not widened",
     "(a) a protocol bound <code>ID 4 &le; 255</code>; (b) a compile-time bound (byte rounding caps it at 248, a 32-byte build stops compiling); several carry-forwards per block (reopens DEC-546)",
     "", "<code>the_utxo_capacity_is_capped_at_one_transactions_outputs</code> (31 bytes &rarr; 248, 32 &rarr; 255, 64 &rarr; 255); mutant MR2"),
    ("dec", "The balance opener is tested before the walk to <code>p &minus; W</code> (review P1)",
     "dev build: the opener&rsquo;s kind and the walk to <code>p &minus; W</code> both computed first &rarr; a balance opener returns at once (the old <code>||</code> order).",
     "review P1", "", "a cost only (an ancestry walk per evaluation in a balance run)",
     "<code>an_unarmed_node_in_a_quiet_balance_run_makes_the_sibling</code>, the trigger-2 twin (mutant MP1)"),
    ("dec", "Trigger 2 waits under UTXO saturation (review RD3)",
     "&mdash; &rarr; where every non-slot position owes a carry-forward, trigger 2 (judged only where nothing is owed) never holds; it fires at the first free position.",
     "review RD3 (a) &rarr; DEC-553, an accepted residual of AR-010, modelled first", "an open item for a later story; trigger 2 before the carry-forward (rejected: a mandatory replay admits no substitute, DEC-543)",
     "while the saturation is complete no registration fits (a carry-forward block is complex, a slot holds none), so the node count is frozen; partial saturation can delay DEC-518 coverage for window-anchored joiners; bounded by the fee draining the outputs",
     "moonblokz-model <code>lifecycleT2Saturated</code> <code>t2StarvesUnderSaturationTest</code>, the control <code>lifecycleT2SaturatedGap</code>; no blockchain test"),
    ("dec", "The zero-input shape is judged at Tier 1, and the vote is node #0",
     "&mdash; &rarr; at most one per block, UTXO outputs only, vote 0, in every phase.", "D1 (a) &rarr; DEC-546, D2 (a) &rarr; DEC-547", "", "",
     "<code>the_carry_forward_shape_is_refused_at_tier_1</code> (mutants M6&ndash;M8)"),
    ("dec", "The content comparison runs inside the drop&rsquo;s single read", "&mdash; &rarr; <code>scan_dropping_block</code> takes the carried transaction.",
     "DEC-520, story choice C2", "", "", "<code>the_carry_forward_content_is_checked_in_the_drops_read</code> (mutants M2a&ndash;M5)"),
    ("dec", "A due carry-forward goes before a due fact block", "fact block at the due position &rarr; the carry-forward block, the fact block at <code>s + 1</code>; the fact block does not pull the instant forward.",
     "story choice C6 (DEC-543&rsquo;s principle)", "", "the deadline <code>s + H</code> is in positions; under dense carry-forwards it is DEC-551&rsquo;s bound",
     "<code>a_due_carry_forward_goes_before_a_due_fact_block</code>, <code>quarter.rs</code> (mutants M20, M16b)"),
    ("dec", "Inside a run the carry-forward block holds it alone and is not paced", "&mdash; &rarr; <code>RunContent</code> for a second transaction; no FR9 hold.",
     "D3 (a) &rarr; DEC-548", "", "", "<code>a_run_carry_forward_beside_a_transfer_is_refused</code>, <code>a_direct_runs_carry_forwards_are_paced_by_fr29</code>"),
    ("dec", "Run-case arming reads the opener", "&mdash; &rarr; RAM pre-filter (transaction opener, set bit at <code>p &minus; W</code>), then one read.",
     "D4 (a) &rarr; DEC-549", "", "", "<code>a_run_opener_without_a_set_bit_below_reads_nothing</code>, <code>a_run_opener_above_an_at_fee_drop_reads_once_and_arms_nothing</code> (P3), <code>an_unarmed_node_in_a_quiet_carry_run_makes_the_sibling</code>"),
    ("dec", "Support&rsquo;s UTXO half by <code>y</code>, not by the fee", "<code>extension_preserves</code> at the head&rsquo;s chain-info fee &rarr; <code>x</code> carries one iff <code>y</code> does.",
     "D5 (a) &rarr; DEC-550 (amended by RD1)", "", "", "the three <code>support_*</code> tests (mutants M17, M17b)"),
    ("dec", "Clean slots at <code>K = &lfloor;H/4&rfloor;</code>, default <code>W = 504</code>", "<code>K = &lfloor;H/2&rfloor;</code>, <code>W = 500</code> &rarr; <code>&lfloor;H/4&rfloor;</code> from <code>H = 12</code>, <code>W = 504</code>, capacity 504 / 604.",
     "D6 (a) &rarr; DEC-551; the model found the one-run loss at <code>K = H/2</code>", "", "residual: four back-to-back runs at the defaults, recorded with O-057",
     "<code>quarter.rs</code> (review RD4), <code>the_slot_spacing_quarters_the_horizon_from_twelve</code> (mutants M18, M18b, M16a)"),
]
ud_rows = []
for st, t, ba, who, alt, cons, test in UD:
    badge = {"nob": "nobody decided", "half": "implicit, argued", "dec": "decided"}[st]
    extra = (f"<dt>alternatives</dt><dd>{alt}</dd>" if alt else "") + (f"<dt>if wrong</dt><dd>{cons}</dd>" if cons else "")
    ud_rows.append(f'<div class="ud {st}"><div class="udh"><b>{t}</b><span class="badge">{badge}</span></div>'
                   f'<dl><dt>before &rarr; after</dt><dd>{ba}</dd><dt>who decided</dt><dd>{who}</dd>{extra}'
                   f'<dt>pinned by</dt><dd>{test}</dd></dl></div>')
undecided = ('<p class="note">Hunted in the diff and the code, not in the completion notes. Red: chosen by the implementation alone; amber: '
             'implicit but argued, recorded or dismissed at review; green: ratified (the review-found ones first among them). The undecided ones come first.</p>' + "".join(ud_rows))

# ------------------------------------------------------------------ algorithms


def steps(items):
    return '<ol class="steps">' + "".join(f'<li class="{c}"><span class="mk">{c}</span>{t}</li>' for c, t in items) + "</ol>"


W_ = "bc:src/api/window.rs"
algos = (
    f"<h3>A1 &middot; What a drop owes, and the carried content <small>{cref(W_, 'unspent_of', 'tail_judgement')} &middot; {cref('bc:src/available_utxo.rs', 'carry_forward_matches')}</small></h3>" + steps([
        ("unchanged", "Classify the dropping block from RAM: chain-config &rArr; <code>ChainConfig</code>; a seed source &rArr; <code>Balance</code>; a set bit &rArr; <code>Utxo</code>; else <code>None</code> (no read)."),
        ("unchanged", "<code>Utxo</code>: resolve <code>custodian_fee</code> (ID 23, literal or chain-info) at the carrying block&rsquo;s pre-state; a declined chain-info read (only an incomplete FR3 pass) &rArr; not judged."),
        ("new", "Take the extension&rsquo;s carry-forward from its view, if the caller passed one (RAM: the first zero-input complex transaction)."),
        ("changed", "One read of the dropping block when a fee or a sum is needed: an unspent output above the fee? the unspent sum; and, with a fee and a carry-forward, the content (step 5)."),
        ("new", "Lockstep: the owed stream is every output with its bit set and <code>amount &gt; fee</code>, in the block&rsquo;s UTXO-output order; each carried output must be a UTXO output "
                "<code>(address, amount &minus; fee)</code> of the next owed one; both streams end together."),
        ("unchanged", "Obligation: not judged; <code>Utxo</code> if an output is above the fee; else <code>None</code> (DEC-330: the at-fee outputs are discarded)."),
        ("new", "Return the content verdict beside it: <code>true</code> where nothing was checked."),
    ]) + "<p class='note'>Bounds: one read (<code>MAX_BLOCK_SIZE</code> buffer, own frame), one pass over at most the block&rsquo;s UTXO outputs &mdash; &le; 255 since DEC-552.</p>"
    + f"<h3>A2 &middot; A block extending a head <small>{cref('bc:src/api/forward.rs', 'judge_extension')} &middot; {cref('bc:src/api/acquisition.rs', 'run_processing_pass')}</small></h3>" + steps([
        ("new", "Tier 1, every phase and every block: more than one zero-input complex transaction, a balance output in one, or a vote other than node #0 &rArr; <code>CarryForwardMalformed</code>."),
        ("changed", "Judge the drop with the extension (A1). Unreadable &rArr; local. Not judged (FR3 pass only) &rArr; trusted both ways, content unchecked (DEC-545)."),
        ("unchanged", "Trigger 2 where the drop owes nothing (9.4&rsquo;s <code>with_spacing</code>)."),
        ("changed", "The binding: <code>None</code> row &mdash; a balance block <code>Invalid</code>, a carry-forward <code>Unowed</code> (new), also below <code>W</code>; <code>Utxo</code> row &mdash; a carry-forward required; other rows &mdash; their kind."),
        ("new", "The content verdict false &rArr; <code>CarryForwardMismatch</code>."),
        ("new", "Inside an open run: a transaction block with other than exactly one transaction &rArr; <code>RunContent</code>."),
        ("unchanged", "The per-block step: the carry-forward&rsquo;s outputs get bits, the currency adds them (now bound) and removes the drop&rsquo;s unspent sum."),
    ]) + table(["specification (FR51, DEC-520, DEC-546, DEC-547)", "code"], [
        ["(i) only where the head&rsquo;s acceptance drops a block that owes one", "A2 step 4: <code>Unowed</code> in the <code>None</code> row, also <code>s &lt; W</code>"],
        ["(ii) a missing carry-forward where owed is invalid", "<code>Utxo</code> row: <code>Invalid</code> &rarr; <code>TailDropUnpreserved</code> (unchanged)"],
        ["(iii)&ndash;(v) the unspent outputs above the fee, as <code>amount &minus; fee</code>, in order, nothing else", "A1 step 5, in the drop&rsquo;s one read"],
        ["(vi) at most one per block", "A2 step 1 (Tier 1, DEC-546)"],
        ["UTXO outputs only; vote 0", "A2 step 1 (DEC-546, DEC-547)"],
    ])
    + f"<h3>A3 &middot; The creator on the head <small>{cref('bc:src/api/creation.rs', 'dropped_at_head', 'creation_gate_open')} &middot; {cref('bc:src/api/creation.rs', 'assemble')}</small></h3>" + steps([
        ("unchanged", "At every head change record <code>next_obligation</code> for <code>S_head + 1</code> (the drop&rsquo;s, else trigger 2); a failed computation records <code>None</code>."),
        ("changed", "The gate: Ready, below the FR53 ceiling, no open run, and an obligation that could be computed &mdash; <code>Utxo</code> now admitted."),
        ("new", "The instant, with a carry-forward due outside a run: one more candidate, its RAM bound (base + 41 / 105 / 57 B per set bit) added &rArr; <code>now</code> at the fill threshold, else "
                "<code>t_accept + ID 1</code>, with an empty mempool too; a due fact block does not pull it to <code>now</code>. A lower rank: not before its rank instant, armed by the same candidate."),
        ("changed", "The creation arm: a due chain-config / balance replay first; with a carry-forward due no twin scan; else the scan and a due fact block."),
        ("new", "<code>assemble</code>: the generator (one read, fee at the pre-state, vote 0) &rarr; size check &rarr; apply &rarr; the builder; <code>payload</code>, <code>outputs</code>, <code>included</code> seeded; FR45&rsquo;s greedy fill after it (no registration)."),
        ("new", "Any failure &rArr; <code>Refused</code>: nothing made, retried at the next root."),
        ("unchanged", "At the next head the fact block is due at <code>s + 1</code> and made as before."),
    ])
    + f"<h3>A4 &middot; A run&rsquo;s carry-forward replay <small>{cref('bc:src/api/replay.rs', 'build_carry_forward_replay_into')} &middot; {cref('bc:src/api/pacing.rs', 'pace_wait')}</small></h3>" + steps([
        ("changed", "<code>run_step</code>: <code>approval_step</code>&rsquo;s <code>Replay</code> / <code>WaitUntil</code> (ID 27 after the last emission) for any owed kind; <code>Hold</code> otherwise."),
        ("new", "<code>build_replay_into</code>&rsquo;s <code>Utxo</code> arm: FR36&rsquo;s credit check, the generator, one transaction under the override header, signed; off the active chain inside <code>branch_projection</code> (the branch&rsquo;s bits and fee)."),
        ("new", "Peers: no FR9 hold while a run is open at the head, for a direct extension and for a Stored child."),
        ("new", "Validity: one transaction (A2 step 6); its content by A1."),
        ("changed", "DEC-514&rsquo;s watermark walk: the run&rsquo;s blocks above <code>p</code> are not read."),
        ("unchanged", "The approval evidence at the first position owing nothing &mdash; under dense carry-forwards, the next clean slot."),
    ])
    + f"<h3>A5 &middot; Grace arming at a due carry-forward <small>{cref('bc:src/api/grace.rs', 'replay_due_at_awaited')}</small></h3>" + steps([
        ("new", "Direct case: a due carry-forward is a <code>fill_bound</code> candidate, which arms the schedule (no new term in <code>replay_due_at_awaited</code>)."),
        ("changed", "Run case, first: the opener at <code>p</code> is a balance block &rArr; armed (review P1: before the walk)."),
        ("unchanged", "Else block <code>p &minus; W</code> on the anchor&rsquo;s chain is a chain-config block &rArr; armed."),
        ("new", "Else the opener is a transaction block <i>and</i> <code>p &minus; W</code> has a set bit (RAM) &rArr; one read of the opener: it carries a carry-forward &rArr; armed. A failed read arms nothing."),
    ]) + "<p class='note'>Evaluated only while unarmed with an empty fill (DEC-535&rsquo;s cost conditions); the read repeats per evaluation only where the pre-filter passes and nothing was owed (an at-fee drop).</p>"
    + f"<h3>A6 &middot; Support, step (4) <small>{cref('bc:src/api/support.rs', 'carry_forward_agrees')}</small></h3>" + steps([
        ("unchanged", "<code>x</code> is a balance block exactly when <code>y</code> (the active block at <code>p</code>) is (DEC-539)."),
        ("changed", "<code>p &ge; W</code> and <code>p &minus; W</code> a chain-config block &rArr; <code>extension_preserves</code> (its flag is RAM-exact, no fee)."),
        ("new", "Otherwise, <i>also below <code>W</code></i>: <code>x == y</code> &rArr; agrees; owed = a set bit at <code>p &minus; W</code> (below <code>W</code>: no); <code>y</code> read only if owed and a transaction block; "
                "<code>x</code> read if a transaction block (RD1); agrees iff both answers are equal."),
        ("unchanged", "A failed read &rArr; no support (local I/O never endorses); then step (5)."),
    ])
    + f"<h3>A7 &middot; The clean slots and the capacities <small>{cref('cf:src/lib.rs', 'clean_slot_spacing')} &middot; {cref('bc:src/api/genesis.rs', 'init', 'BUILD_LIMITS')}</small></h3>"
    + table(["specification (DEC-551, DEC-552)", "code"], [
        ["<code>K = &lfloor;H/4&rfloor;</code> for <code>H &ge; 12</code>, <code>&lfloor;H/2&rfloor;</code> for <code>6 &le; H &lt; 12</code>, <code>H</code> below", "<code>clean_slot_spacing</code>: the three bands"],
        ["a slot at <code>s &equiv; K &minus; 1 (mod K)</code>; check 21: <code>W mod K = 0</code>", "<code>is_clean_slot</code>, <code>slot_rule</code>, check 21 &mdash; unchanged, they read <code>K</code>"],
        ["default <code>W = 504</code>, <code>H = 50</code> (<code>K = 12</code>)", "ID 21&rsquo;s default 504; <code>H</code> unchanged"],
        ["capacity <code>SNAKE_CHAIN_LENGTH_MAX = 504</code>, <code>MAX_BLOCKS = 604</code>", "node-rp2040 profile, probe, encoder reference, docs"],
        ["the build&rsquo;s UTXO capacity &le; 255 (one transaction&rsquo;s outputs); a chain above it refused by check 1", "<code>BUILD_LIMITS.utxo_unspent_bits = min(width, MAX_COMPLEX_OUTPUTS)</code>"],
    ])
)

# ------------------------------------------------------------------ essence
swim_cols = ["s &minus; W: the dropping block", "s &minus; 1: the head", "s: the owed position", "s + 1", "s + W"]
swim = [
    ("top creator", [("old", "mints UTXO outputs (someone&rsquo;s complex transaction)"), ("new", "<code>next_obligation = Utxo</code>; gate open; instant at the threshold or <code>t_accept + ID 1</code>"),
                     ("new", "carry-forward block: the carry-forward first, the mempool after it"), ("new", "the waiting fact block (C6)"),
                     ("new", "its outputs owe again, each less the fee &mdash; until at the fee (self-clearing)")]),
    ("rank 1 (top silent)", [("old", "&mdash;"), ("new", "armed by the owed carry-forward (a fill candidate)"), ("new", "deviation-form carry-forward block at its rank instant"), ("old", "&mdash;"), ("old", "&mdash;")]),
    ("peers (Ready)", [("old", "&mdash;"), ("old", "&mdash;"), ("new", "Tier 1 shape &rarr; binding &rarr; lockstep content; paced to <code>t_accept + ID 1</code>"), ("old", "fact block admitted"), ("old", "&mdash;")]),
    ("joiner (FR3 pass)", [("old", "&mdash;"), ("old", "&mdash;"), ("new", "same checks where judged; trusted below <code>a + W</code> or unjudged (DEC-545)"), ("old", "&mdash;"), ("old", "&mdash;")]),
    ("a run&rsquo;s proposer", [("old", "&mdash;"), ("old", "its deviation at <code>p</code> opened the run"), ("new", "the carry-forward alone, override header, ID 27 apart, unpaced"), ("old", "approval evidence at the next free slot"), ("old", "&mdash;")]),
]
fig1 = ('<div class="swim"><div class="sh"></div>' + "".join(f'<div class="sh">{c}</div>' for c in swim_cols)
        + "".join(f'<div class="sa">{a}</div>' + "".join(f'<div class="sc {c}">{t}</div>' for c, t in cells) for a, cells in swim)
        + "</div><p class='cap2'>Figure 1 &middot; the end-to-end flow of one carry-forward obligation at position <code>s</code>. Accent: built in 9.5; plain: existing "
          "(9.1&rsquo;s obligation, 9.2&ndash;9.4&rsquo;s replay order and arming, 6.7&rsquo;s runs). Before 9.5 the creator made nothing at <code>s</code> (DEC-448) and "
          "any zero-input transaction &mdash; any amounts &mdash; passed where nothing was owed.</p>")
# Figure 2: the AC2 fixture (W6 world: W = 6, so #9 drops #3; fee 1)
MINT = [1, 50_000, 2, 90_000]
cells = []
for i, a in enumerate(MINT):
    owed = a > 1
    n = lambda v: f"{v:,}".replace(",", "&nbsp;")
    cells.append(f'<div class="lk"><div class="lk-in"><small>bit {i} set</small><b>{n(a)}</b></div>'
                 f'<div class="lk-ar">{"&darr; &minus;1" if owed else "&times;"}</div>'
                 f'<div class="lk-out {"on" if owed else "off"}">{f"(a, {n(a - 1)})" if owed else "discarded: &le; fee"}</div></div>')
fig2 = ('<div class="lockstep">' + "".join(cells) + "</div>"
        + "<p class='cap2'>Figure 2 &middot; the core mechanism on <code>the_carry_forward_content_is_checked_in_the_drops_read</code>&rsquo;s fixture (<code>W = 6</code>, custodian fee 1): "
          "block #3 mints four UTXO outputs to address <code>a</code>; #9 drops it. The owed stream is the outputs with their bit set and amount &gt; 1, each less 1, in order: "
          "<code>(a, 49&nbsp;999), (a, 1), (a, 89&nbsp;999)</code>. The validator walks this stream and the carried outputs in step inside the one read of #3; the generator writes the "
          "same sequence. With #4 spending output 1 (<code>a_spent_output_is_not_carried</code>) bit 1 is clear and the owed sequence is <code>(a, 1), (a, 89&nbsp;999)</code>.</p>")
essence = ("<p>A block&rsquo;s unspent UTXO outputs would vanish when it drops out of the window. FR51 makes the block at the dropping position re-create them: "
           "every unspent output above the custodian fee, less the fee, in order, as one zero-input complex transaction &mdash; the only way value may enter the chain after genesis. "
           "9.5 builds both sides: the validator refuses a carry-forward nothing owes and checks an owed one byte for byte in the same read that decides the obligation; "
           "the creator builds it first in an ordinary, paced transaction block; runs carry it alone; grace and support learn the kind. Dense carry-forwards push a held-back twin "
           "fact block to a clean slot, so the slots move to every <code>&lfloor;H/4&rfloor;</code>-th position.</p>" + fig1 + fig2)

# ------------------------------------------------------------------ worked examples
CONTENT_CASES = [
    ("an amount one above", "(a, 50&nbsp;000), (a, 1), (a, 89&nbsp;999)"), ("an amount one below", "(a, 49&nbsp;998), (a, 1), (a, 89&nbsp;999)"),
    ("an address changed", "(a, 49&nbsp;999), (<b>other</b>, 1), (a, 89&nbsp;999)"), ("reordered", "(a, 1), (a, 49&nbsp;999), (a, 89&nbsp;999)"),
    ("an owed output omitted", "(a, 49&nbsp;999), (a, 89&nbsp;999)"), ("the at-fee output carried", "<b>(a, 0)</b>, (a, 49&nbsp;999), (a, 1), (a, 89&nbsp;999)"),
    ("an extra trailing output", "(a, 49&nbsp;999), (a, 1), (a, 89&nbsp;999), <b>(a, 3)</b>"), ("nothing but the last", "(a, 89&nbsp;999)"),
]


def strip(seq_specs):
    return '<div class="strip">' + "".join(
        f'<div class="sq {k}" data-tip="#{n}: {E(t)}"><b>{n}</b><span>{l}</span></div>' for n, k, l, t in seq_specs) + "</div>"


# The quarter world (quarter.rs): W = 24, H = 12, K = 3, S = 28; mints at #6, #7, #9, #10, #12, #13
W24, H12, K3, S = 24, 12, 3, 28


def slot(q):
    return q % K3 == K3 - 1


def minted(q):
    return (S + 2 - W24) <= q <= (S + 9 - W24) and not slot(q)


def carry_amounts(q):
    d = q - W24
    return [1000 + d - 1, 2000 + d - 1]


def quarter_strip(two_runs):
    out = [(S, "tx", "x", "x: the top's block; its lighter twin y (same creator) arrives inside the run -- a fact block is due from S + 1, deadline S + H = 40")]
    run1 = {29: ("dev", "d", "node #5's deviation at the slot S + 1 (the worst alignment) opens a run"),
            30: ("run", "run cf", "the run's carry-forward of #6: " + str(carry_amounts(30))),
            31: ("run", "run cf", "the run's carry-forward of #7: " + str(carry_amounts(31))),
            32: ("ev", "evid.", "approval evidence at the next slot S + 1 + K")}
    if two_runs:
        rest = {33: ("dev", "d2 cf", "node #5's second deviation carrying the owed carry-forward of #9 " + str(carry_amounts(33)) + " opens run 2"),
                34: ("run", "run cf", "run 2's carry-forward of #10: " + str(carry_amounts(34))),
                35: ("ev", "evid.", "run 2's approval evidence at the slot S + 1 + 2K"),
                36: ("cf", "top cf", "the top carries #12: " + str(carry_amounts(36)) + " (C6: before the due fact block)"),
                37: ("cf", "top cf", "the top carries #13: " + str(carry_amounts(37))),
                38: ("fact", "FACT", "the fact block at the slot S + 1 + 3K = S + 10 <= S + H")}
    else:
        rest = {33: ("cf", "top cf", "the top carries #9: " + str(carry_amounts(33)) + " (C6: before the due fact block)"),
                34: ("cf", "top cf", "the top carries #10: " + str(carry_amounts(34))),
                35: ("fact", "FACT", "the fact block at the slot S + 1 + 2K = S + 7 <= S + H")}
    for q, v in {**run1, **rest}.items():
        out.append((q, v[0] + (" clean" if slot(q) else ""), v[1], v[2] + ("; a clean slot" if slot(q) else "")))
    out.append((40, "dl", "S+H", "the deadline: the twin's producer holds y up to S + H"))
    return strip(out)


for q in range(S + 1, S + 11):  # the geometry the page draws is the test's
    assert (minted(q - W24)) == (not slot(q)), q
CR = 23  # CONFIG_RUN_P
run_rows = [[f"#{CR + 1 + k}", f"#{8 + k}", f"{1000 + 8 + k:,} / {2000 + 8 + k:,}".replace(",", "&nbsp;"),
             f"<b>{1000 + 8 + k - 1:,} / {2000 + 8 + k - 1:,}</b>".replace(",", "&nbsp;"), "node #2, override form (creator 2, first voted 2, 0 consumed votes)", f"<code>t_accept + {k + 1} &middot; ID 27</code>"]
            for k in range(3)]
ex = ("<h3>E1 &middot; The run world: #24..#26 carry the mints #8..#10 (<code>carry_run_chain</code>)</h3>"
      + strip([(n, k + (" clean" if n % 4 == 3 else ""), lab or ("slot" if n % 4 == 3 else ""), tip + ("; a clean slot (K = 4)" if n % 4 == 3 else ""))
               for n, k, lab, tip in
               [(n, "tx", "", "a transaction block (transfers)") for n in range(5, 8)]
               + [(n, "mint", "mint", f"node #0's mint: two UTXO outputs {1000 + n} and {2000 + n}") for n in range(8, 11)]
               + [(n, "tx", "", "a transaction block (transfers)") for n in range(11, 16)]
               + [(16, "b1", "balance", "the balance replay the chain owes"), (17, "cfg", "config", "the chain-config replay the chain owes")]
               + [(n, "tx", "", "a transaction block (transfers)") for n in range(18, 23)]
               + [(23, "dev", "d (p)", "node #2's deviation at p = 23 drops #7 (nothing owed) and opens a run")]
               + [(24 + k, "run", "cf", f"drops #{8 + k}: carries {1000 + 8 + k - 1} and {2000 + 8 + k - 1}") for k in range(3)]
               + [(27, "ev", "evid.", "drops #11 (nothing owed): the approval evidence")]])
      + table(["position", "drops", "mint amounts", "carried (less the fee 1)", "made by", "emitted at"], run_rows)
      + "<p class='cap2'>From <code>a_direct_runs_carry_forwards_are_paced_by_fr29</code> (<code>W = 16</code>, <code>H = 8</code>, <code>K = 4</code>; <code>carried_amounts(replay) == mint_amounts(8 + k) &minus; 1</code>): "
        "each run block is the production generator&rsquo;s carry-forward alone, and a peer admits it at <code>g.t_accept + 1</code> &mdash; no pacing hold inside the run. "
        "The package completes at #26 and the evidence lands at #27. Variants on the same world:</p>"
      + table(["variant", "what changes", "result", "test"], [
          ["off the active chain", "a heavier deviation <code>y</code> at #23 spends #8&rsquo;s first output; the local <code>d</code> does not", "<code>y</code>&rsquo;s branch owes <code>[2&nbsp;007]</code>, <code>d</code>&rsquo;s <code>[1&nbsp;007, 2&nbsp;007]</code>; the local run emits <code>d</code>&rsquo;s, built inside the projection", "<code>an_off_chain_runs_carry_forward_carries_its_own_branch</code>"],
          ["silent top at #24", "rank 1 holds the head #23, empty mempool", "armed by the owed carry-forward; makes the deviation-form carry-forward block at its rank instant", "<code>a_silent_tops_carry_forward_is_made_by_rank_one</code>"],
          ["the mint #10 at the fee", "#10 pays <code>[1, 1]</code>: set bits, nothing owed at #26", "a run opened there: the opener read once, nothing armed (the pre-filter alone would arm)", "<code>a_run_opener_above_an_at_fee_drop_reads_once_and_arms_nothing</code> (P3)"],
          ["a failing read of #8", "the read for #24&rsquo;s drop fails", "<code>next_obligation = None</code>; no instant, nothing made, each root retries", "<code>an_uncomputable_obligation_makes_nothing</code> (P11)"],
          ["a transfer beside the carry-forward at #24", "inside the run", "<code>RunContent</code>; the carry-forward alone admitted", "<code>a_run_carry_forward_beside_a_transfer_is_refused</code>"],
      ])
      + "<h3>E2 &middot; Two back-to-back runs land the fact block by <code>s + H</code> (the review&rsquo;s quarter world)</h3>"
      + "<p class='note'>One run (<code>one_run_delays_the_fact_block_to_the_next_slot</code>): the fact block at <code>S + 1 + 2K = 35</code>.</p>" + quarter_strip(False)
      + "<p class='note'>Two runs (<code>two_back_to_back_runs_land_the_fact_block_by_s_plus_h</code>): at <code>S + 1 + 3K = 38 &le; S + H = 40</code>.</p>" + quarter_strip(True)
      + """<div class="gkey"><span><i class="k dev"></i>deviation (opens a run)</span><span><i class="k run"></i>the run&rsquo;s carry-forward</span><span><i class="k ev"></i>approval evidence</span>
<span><i class="k cf"></i>the top&rsquo;s carry-forward</span><span><i class="k fact"></i>the twin fact block</span><span><i class="k cs"></i>clean slot</span></div>"""
      + "<p class='cap2'><code>src/api/tests/quarter.rs</code> (review RD4): <code>W = 24</code>, <code>H = 12</code>, <code>K = 3</code> (slots <code>&equiv; 2 mod 3</code>), <code>S = 28</code>, so <code>S + 1</code> is a slot &mdash; the worst alignment. "
        "Node #0 minted two outputs <code>1000 + q</code>, <code>2000 + q</code> at <code>q</code> = 6, 7, 9, 10, 12, 13, so every non-slot position from 30 to 37 owes a carry-forward. The test asserts the positions "
        "and that every carry-forward equals the generator&rsquo;s; the amounts in the tooltips are the generator&rsquo;s rule applied to the mints (fee 1), not read from a test assertion. "
        "Under the old <code>K = &lfloor;H/2&rfloor; = 6</code> the first slot after 29 is 35 and the next 41 &gt; <code>S + H</code>: two runs would lose the penalty (mutant M16a kills these tests).</p>"
      + "<h3>E3 &middot; The content check, case by case (<code>W = 6</code>, #3 mints 1, 50&nbsp;000, 2, 90&nbsp;000; fee 1)</h3>"
      + table(["#9 carries", "outputs", "Ready", "FR3 pass"],
              [[w, f"<code>{o}</code>", "<span class='delc'>refused, deleted</span>", "<code>CarryForwardMismatch</code>"] for w, o in CONTENT_CASES]
              + [["<b>the exact sequence</b>", "<code>(a, 49&nbsp;999), (a, 1), (a, 89&nbsp;999)</code>", "<span class='okc'>admitted</span>", "passes"],
                 ["#3&rsquo;s outputs all at the fee (<code>[1, 1]</code>)", "<code>(a, 1)</code>", "<span class='delc'>refused</span>", "<code>CarryForwardUnowed</code>"],
                 ["#3&rsquo;s only output spent by #4 (no set bit, no read)", "<code>(a, 49&nbsp;999)</code>", "<span class='delc'>refused</span>", "<code>CarryForwardUnowed</code> (P5)"],
                 ["below <code>W</code> (#4; Ready at #2)", "<code>(a, 1)</code>", "<span class='delc'>refused</span>", "<code>CarryForwardUnowed</code>"],
                 ["owed, but a plain block", "&mdash;", "<span class='delc'>refused</span>", "<code>TailDropUnpreserved</code>"]])
      + "<p class='cap2'>From <code>the_carry_forward_content_is_checked_in_the_drops_read</code>, <code>an_unowed_carry_forward_is_refused</code>, <code>an_owed_carry_forward_is_admitted_and_a_missing_one_refused</code>. "
        "On the switch replay: <code>a_switch_restores_a_horizon_blocks_bit</code> (a filler and an amount one below each fail the switch) and <code>a_switch_refuses_an_unowed_carry_forward</code> (P6).</p>"
      + "<h3>E4 &middot; Support, step (4), on the run world</h3>"
      + table(["position", "drop", "<code>y</code> (rank 1)", "<code>x</code> carrying a carry-forward", "<code>x</code> without", "dev build"], [
          ["#24", "#8: owes <code>[1&nbsp;007, 2&nbsp;007]</code>", "carries it", "<span class='okc'>supported</span>", "<span class='delc'>none</span>", "same"],
          ["#26 (<code>at_fee</code>)", "#10 <code>[1, 1]</code>: set bits, nothing owed", "carries none", "<span class='delc'>none</span>", "<span class='okc'>supported</span>", "same"],
          ["#22", "#6, a filler: no set bit", "carries none", "<span class='delc'>none</span>", "<span class='okc'>supported</span>", "<b>supported</b> (not read)"],
          ["#10", "below <code>W = 16</code>", "carries none", "<span class='delc'>none</span>", "<span class='okc'>supported</span>", "<b>supported</b> (step skipped)"],
      ]) + "<p class='cap2'>From the three <code>support_*</code> tests; the last two rows are review RD1&rsquo;s (<code>support_refuses_a_carry_forward_where_nothing_is_owed</code>): the dev build endorsed "
           "an <code>x</code> every validator then refuses as <code>CarryForwardUnowed</code>. Mutants MR1a / MR1b restore those two cells.</p>"
      + "<h3>E5 &middot; Self-clearing and determinism (<code>W = 6</code>)</h3>"
      + table(["block", "#3&rsquo;s output", "owed at the drop", "carried"], [
          ["#9 drops #3", "3", "<code>Utxo</code>", "2"], ["#15 drops #9", "2", "<code>Utxo</code>", "1"],
          ["#21 drops #15", "1 (bit still set)", "<code>None</code>: at the fee", "nothing &mdash; the 1 leaves the window and the total"]])
      + "<p class='cap2'>From <code>an_output_is_carried_until_it_reaches_the_fee</code> (AC9). <code>a_carry_forward_is_deterministic</code> (AC11, FR63): #3 mints 5, 1, 9; two runs from identical inputs carry "
        "<code>[4, 8]</code> (the 1 discarded) with the same bytes, <code>NextCall</code> sequence, heads and FR3 verdict.</p>"
      + "<h3>E6 &middot; The spacing and the capacities</h3>"
      + table(["<code>H</code>", "<code>K</code> (9.4)", "<code>K</code> (9.5)", "runs that fit by <code>s + H</code>", "note"], [
          [str(h), str(h // 2 if h >= 6 else h), str(h // 4 if h >= 12 else (h // 2 if h >= 6 else h)),
           (lambda k: str(max(0, (h - 1) // k - 1)))(h // 4 if h >= 12 else (h // 2 if h >= 6 else h)), n]
          for h, n in [(5, "below 6: <code>K = H</code>, DEC-506&rsquo;s residual"), (6, ""), (8, "<code>TEST_H</code>: no test world moves"), (11, ""),
                       (12, "the band edge; the quarter world"), (50, "the default: <code>W = 504</code>, <code>504 mod 12 = 0</code>"), (52, "<code>W = 512</code> fails check 21 (<code>512 mod 13 = 5</code>)")]])
      + "<p class='cap2'><code>K</code> by <code>clean_slot_spacing</code>&rsquo;s formula (the values <code>the_slot_spacing_quarters_the_horizon_from_twelve</code> pins); &ldquo;runs that fit&rdquo; is the largest <code>r</code> with "
        "<code>s + 1 + (r + 1)&middot;K &le; s + H</code>. <code>BUILD_LIMITS.utxo_unspent_bits</code> (RD2): 4 bytes &rarr; 32, 31 &rarr; 248, 32 &rarr; <b>255</b>, 64 &rarr; <b>255</b> "
        "(<code>the_utxo_capacity_is_capped_at_one_transactions_outputs</code>).</p>"
      + "<h3>E7 &middot; The custodian fee is the carrying block&rsquo;s pre-state&rsquo;s (review P4)</h3>"
      + "<p class='note'><code>the_carry_forwards_fee_is_its_pre_states</code>: under <code>custodian_fee = 10 &middot; N_active</code> nodes register between the mint at <code>s &minus; W</code> and <code>s</code>, "
        "so the two fees differ; Ready admits <code>500 &minus; fee(s &minus; 1)</code> and refuses <code>500 &minus; fee(s &minus; W &minus; 1)</code>. Under <code>bls-min-sig</code> the world&rsquo;s "
        "registrations all precede the mint, the two fees agree and the test returns after checking that &mdash; the pre-state reading is pinned under schnorr and <code>bls-min-pk</code> only, and in Ready only (P4 asked for an FR3-pass or switch case).</p>")

# ------------------------------------------------------------------ API, AC, findings
api = table(["item", "signature / value", "kind", "built here / deferred"], [
    ["<code>Blockchain::build_carry_forward_into</code>", "<code>(&amp;self, dropped: u32, out: &amp;mut [u8; MAX_TRANSACTION_SIZE]) -&gt; Option&lt;usize&gt;</code>", "crate-internal, <code>#[inline(never)]</code>", "built"],
    ["<code>Blockchain::tail_judgement</code>", "<code>+ extension: Option&lt;&amp;BlockView&gt;</code> &rarr; <code>Result&lt;(Option&lt;TailObligation&gt;, u128, bool), TailUnreadable&gt;</code>", "crate-internal, <b>changed</b>", "the content verdict"],
    ["<code>Blockchain::scan_dropping_block</code>", "<code>+ carry: Option&lt;&amp;ComplexTransactionView&gt;</code> &rarr; <code>(bool, u128, bool)</code>", "crate-internal, <b>changed</b>", "built"],
    ["<code>available_utxo::carry_forward_matches</code>", "<code>(dropping, available, fee, carry) -&gt; Option&lt;bool&gt;</code>", "<code>pub(crate)</code>", "built"],
    ["<code>snake_chain::carry_forward_of</code>, <code>TailBinding::Unowed</code>", "<code>(&amp;BlockView) -&gt; Option&lt;ComplexTransactionView&gt;</code>", "<code>pub(crate)</code>", "built"],
    ["<code>ValidationReason::{CarryForwardUnowed, CarryForwardMismatch}</code>, <code>Tier1Failure::CarryForwardMalformed</code>", "enum variants", "<code>pub(crate)</code>", "built"],
    ["<code>carry_due</code>, <code>dropped_at_head</code>, <code>carry_forward_bound</code>, <code>BlockTable::available_utxo_count</code>", "RAM predicates and bounds", "crate-internal", "built"],
    ["<code>build_carry_forward_replay_into</code>, <code>carries_carry_forward_at</code>, <code>carry_forward_agrees</code>, <code>binding_reason</code>", "run replay, the shared read, support, reasons", "crate-internal", "built"],
    ["<code>pacing::is_ordinary</code>", "&mdash;", "<b>removed</b>", "DEC-521"],
    ["chain-types <code>UTXO_OUTPUT_SIZE</code>, <code>COMPLEX_TRANSACTION_BASE_SIZE</code>, <code>MAX_COMPLEX_OUTPUTS</code>", "41 / 105 / 57 B per scheme; 7 B; 255", "<code>pub</code> (new exports)", "built"],
    ["configuration <code>clean_slot_spacing</code>; ID 21 default", "<code>H/4</code> from 12; 504", "<code>pub</code>, behaviour <b>changed</b>", "DEC-551"],
    ["blockchain <code>BUILD_LIMITS</code>", "<code>utxo_unspent_bits &le; 255</code>", "<code>pub const</code>, value <b>changed</b> from 32 bytes", "DEC-552"],
    ["the blockchain crate&rsquo;s public API (<code>lib.rs</code> re-exports)", "&mdash;", "unchanged", "&mdash;"],
])


def T(*names):
    return ", ".join(f"<code>{x}</code>" for x in names)


ac = table(["AC", "requires", "lives in", "tests"], [
    ["1", "the binding refuses an unowed carry-forward, also below <code>W</code>", "snake_chain.rs, forward.rs, acquisition.rs", T("an_unowed_carry_forward_is_refused", "an_owed_carry_forward_is_admitted_and_a_missing_one_refused", "a_switch_refuses_an_unowed_carry_forward", "binding_covers_every_row")],
    ["2", "the content in lockstep, one read", "available_utxo.rs, window.rs", T("the_carry_forward_content_is_checked_in_the_drops_read", "a_spent_output_is_not_carried", "a_switch_restores_a_horizon_blocks_bit", "the_carry_forwards_fee_is_its_pre_states")],
    ["3", "the shape at Tier 1 (D1, D2)", "staged_validation.rs", T("the_carry_forward_shape_is_refused_at_tier_1")],
    ["4", "the generator and the creator", "window.rs, creation.rs, proposer.rs", T("an_owed_carry_forward_alone_is_made_at_the_interval", "the_carry_forward_counts_toward_the_fill_threshold", "the_fill_after_a_carry_forward_skips_a_registration", "a_due_carry_forward_goes_before_a_due_fact_block", "an_uncomputable_obligation_makes_nothing", "creation_makes_an_owed_carry_forward")],
    ["5", "pacing (D3)", "pacing.rs", T("a_carry_forward_only_block_is_held_until_the_interval", "every_small_transaction_block_paces", "a_runs_early_child_is_not_held")],
    ["6", "grace arming (D4)", "creation.rs (direct), grace.rs (run)", T("a_silent_tops_carry_forward_is_made_by_rank_one", "a_run_opener_without_a_set_bit_below_reads_nothing", "a_run_opener_above_an_at_fee_drop_reads_once_and_arms_nothing", "an_unarmed_node_in_a_quiet_carry_run_makes_the_sibling")],
    ["7", "runs, on and off the active chain (D3)", "replay.rs, proposer.rs, evidence.rs, support.rs", T("a_direct_runs_carry_forwards_are_paced_by_fr29", "a_run_carry_forward_beside_a_transfer_is_refused", "an_off_chain_runs_carry_forward_carries_its_own_branch", "the_watermark_walk_reads_only_the_runs_opener")],
    ["8", "support by <code>y</code> (D5; RD1)", "support.rs", T("support_requires_the_carry_forward_where_y_carries_one", "support_refuses_a_carry_forward_where_y_carries_none", "support_refuses_a_carry_forward_where_nothing_is_owed")],
    ["9", "the fee&rsquo;s binding; self-clearing", "A1", T("an_output_is_carried_until_it_reaches_the_fee") + "; AC2&rsquo;s tests"],
    ["10", "clean slots at <code>&lfloor;H/4&rfloor;</code>, <code>W = 504</code>, capacity 504 / 604 (D6)", "configuration, profiles, docs", T("the_slot_spacing_quarters_the_horizon_from_twelve", "the_slot_rule_reads_the_quarter_spacing_from_twelve", "back_to_back_runs_land_the_fact_block_by_s_plus_h") + "; <code>quarter.rs</code> (RD4)"],
    ["11", "FR63 determinism", "&mdash;", T("a_carry_forward_is_deterministic")],
    ["12", "7.6 re-check; deferred-work 552", "&mdash;", T("a_window_anchored_joiner_reads_the_total_over_a_carry_forward", "a_switch_restores_a_horizon_blocks_bit")],
    ["13", "fixtures, mutation, gates, footprint", "&mdash;", f"{dev_killed} / {len(dev_mut)} + {rev_summary.group(1)} / {rev_summary.group(2)} mutants killed; <a href='#review'>gates</a>; <a href='#fp'>footprint</a>"],
    ["14", "housekeeping: forward references, <code>bench_inputs</code>&rsquo;s <code>Utxo</code> arm", "docs; tests/bench_inputs.rs", "&mdash;"],
    ["15", "KB completion", "moonblokz-info #133", "<a href='#kb'>KB</a>"],
])
FINDINGS = [
    ("decision", "RD1", "support endorsed a sibling carrying a carry-forward nothing owes (one-way pre-filter; step (4) skipped below <code>W</code>)", "decided (a): exact both ways, DEC-550 amended &rarr; P13 (<code>carry_forward_agrees</code>, <code>evaluate_support</code>)"),
    ("decision", "RD2", "a build with 32+ bitfield bytes accepted chains whose carry-forward cannot be built (<code>u8</code> output count)", "decided (d), the Project Lead&rsquo;s proposal: <code>BUILD_LIMITS</code> capped at 255 &rarr; DEC-552, P14"),
    ("decision", "RD3", "trigger 2 under dense carry-forwards (UTXO saturation), newly reachable", "decided (a): modelled (<code>lifecycleT2Saturated</code>), accepted residual &rarr; DEC-553 with AR-010, P15"),
    ("decision", "RD4", "AC10&rsquo;s <code>H = 12</code> two-runs world replaced by predicate tests (declared deviation)", "decided (b): the <code>W = 24</code>, <code>H = 12</code> world, <code>ChainCap</code> &rarr; P16, <code>quarter.rs</code>"),
    ("patch", "P1", "<code>replay_due_at_awaited</code> walked to <code>p &minus; W</code> before testing the opener", "fixed: the balance opener first (mutant MP1)"),
    ("patch", "P2", "<code>tail_judgement</code>&rsquo;s doc: the third value also false where nothing is owed", "fixed (doc)"),
    ("patch", "P3", "AC6: the nothing-owed run control (at-fee drop)", "fixed: new test (mutant MP3)"),
    ("patch", "P4", "AC2: the chain-info fee at the pre-state", "fixed: <code>the_carry_forwards_fee_is_its_pre_states</code> (Ready; early return under <code>bls-min-sig</code>)"),
    ("patch", "P5, P6", "AC1: the no-set-bit drop; unowed and mismatched carry-forwards on the switch replay", "fixed: tests extended / added"),
    ("patch", "P7, P8", "a filler&rsquo;s reason in a doc; Tier 1 refusals at side intake", "fixed"),
    ("patch", "P9, P10", "a sibling&rsquo;s off-chain run carry-forward; the watermark skip&rsquo;s read count", "fixed: tests (mutant MP10)"),
    ("patch", "P11, P12", "the uncomputable-obligation test reached through a failing read; completion-note corrections", "fixed"),
    ("patch", "P13&ndash;P16", "the decisions&rsquo; patches", "fixed (above)"),
    ("defer", "W1", "<code>assemble</code> signs without FR36&rsquo;s pre-sign credit check; a carry-forward block now earns <code>replay_block_reward</code>", "deferred: pre-existing since Epic 8; needs a balance near <code>u64::MAX</code>"),
]
mut_rows = [[m[0], m[1], m[2].split("/")[-1], "; ".join(f"<code>{x.split('::')[-1]}</code>" for x in dev_killers.get(m[0], [])[:2])] for m in dev_mut]
mut_rows += [[m[0], m[2].split(" \u2014 ")[0], m[1], "; ".join(f"<code>{x.strip().split('::')[-1]}</code>" for x in m[4].split(",")[:2])] for m in rev_mut]
if rev_done:
    rev_state = "complete"
elif rev_lines:
    rev_state = f"in progress: {len(rev_lines)} lines so far, {sum(1 for x in rev_exits if x == '0')} commands exited 0, {sum(1 for x in rev_exits if x != '0')} non-zero"
else:
    rev_state = "in progress: only its header was written when this page was generated"
rev_log = ("<pre class='log'>" + E("\n".join(rev_lines)) + "</pre>") if rev_lines else ""
bc_res = re.findall(r"test result: ok\. (\d+) passed; 0 failed; (\d+) ignored; 0 measured; 0 filtered", rev_gates.split("== chain-types")[0])
rev_bc_tests = (f"{bc_res[0][0]} passed / {bc_res[0][1]} ignored" + (" in each" if len(set(bc_res)) == 1 else " (varies)")) if bc_res else "no test line"
review = ("<p>Blind Hunter, Edge Case Hunter, Acceptance Auditor on blockchain <code>5838c7d</code>, configuration <code>6cf5ed7</code>, chain-types <code>5a9c833</code>, node-rp2040 "
          "<code>a598691</code>, KB <code>fb8b1d6</code>: 4 decisions, 12 patches (P13&ndash;P16 added for the decisions), 1 deferred, 13 dismissed &mdash; all resolved. "
          f"The story file ticks {ticked} of {len(pboxes)} patch boxes.</p>"
          + table(["severity", "id", "finding", "resolution"],
                  [[f'<span class="pill {"warnp" if k == "decision" else ("tag" if k == "defer" else "okp")}">{k}</span>', i, t, r] for k, i, t, r in FINDINGS])
          + "<details><summary>13 dismissed findings</summary><p class='note'>The cap cannot be lowered under an owed carry-forward (IDs 3 and 4 literal-only, the configuration fixed for the chain&rsquo;s life); "
            "<code>Unowed</code> at <code>==</code> sites (every site compares with <code>Advance</code> or uses <code>binding_reason</code>); the content unchecked by support or <code>tail_obligation</code> (by design: support "
            "decides the kind); the twin fact block pushed by consecutive direct carry-forwards (a slot never owes one); <code>run_step</code> emitting for unowed steps (<code>approval_step</code> holds); a run transaction "
            "block other than the carry-forward (the binding demands it); the generator&rsquo;s stack (off the deepest path); <code>fill_bound</code>&rsquo;s count includes registrations; <code>assemble</code>&rsquo;s rollback; "
            "the replay reward in <code>assemble</code> (the step derives it); the bound over-counting at-fee outputs (an upper bound by design); AC8&rsquo;s fee test (support reads no fee); AC4&rsquo;s FR53 ceiling (the shared gate).</p></details>"
          + f"""<dl class="gates"><dt>gates (dev)</dt><dd><code>story-9-5-review.gates.log</code>, blockchain <code>5838c7d</code>: {len(dev_exits)} commands, {len(dev_bad)} non-zero &mdash; fmt;
per scheme clippy, 1034 passed / 1 ignored, <code>bench_inputs</code>; chain-types 113 + 9, configuration 77 + 1 and the encoder per scheme; node-rp2040 fmt and the release builds;
node-runtime 9, clippy, thumbv6m &times;3; Miri <code>init_</code> 6.</dd>
<dt>gates (review)</dt><dd>The re-run at the review heads (<code>{E(rev_head)}</code>, blockchain <code>c6e2efc</code>, chain-types <code>46af37b</code>, configuration <code>9439455</code>): <b>{rev_state}</b>, {len(rev_exits)} commands, {sum(1 for x in rev_exits if x != '0')} non-zero &mdash;
blockchain fmt; per scheme clippy, {rev_bc_tests} and <code>bench_inputs</code>; chain-types, configuration and the encoder per scheme; node-rp2040 fmt and the release builds (the footprint re-measurement); node-runtime per scheme; Miri <code>init_</code>.
<details><summary>the review section of the log</summary>{rev_log}</details></dd>
<dt>mutation</dt><dd>Dev run {dev_killed} / {len(dev_mut)} killed (schnorr, full <code>--lib</code> per mutant, every restore <code>cmp</code>-equal); review {rev_summary.group(1)} / {rev_summary.group(2)} killed
(MR1a/b RD1, MR2 RD2, MP1, MP3, MP10, M16a the quarter spacing, M16b C6 inverted). M16a first survived the quarter world (its geometry fit <code>K = 6</code> too) until the world&rsquo;s slot-rule probe tied it to the production <code>K</code>.</dd></dl>"""
          + "<details><summary>every mutant and its first killers</summary>" + table(["id", "mutation", "file", "killed by"], mut_rows) + "</details>")

# ------------------------------------------------------------------ files
file_secs, nav_files = [], []
for fk, (slug, role) in cards_mod.FILES.items():
    cs = [c for c in cards_mod.CARDS if c["file"] == fk]
    us = UNITS[fk]
    plus = sum(1 for u in us for sg, _, _ in u["rows"] if sg == "+")
    minus = sum(1 for u in us for sg, _, _ in u["rows"] if sg == "-")
    key, path = fk.split(":", 1)
    fid = f"f-{slug}"
    body = "".join(card_html(c, f"c-{slug}-{k}") for k, c in enumerate(cs))
    file_secs.append(f'<section id="{fid}" class="file"><h3><span class="repo">{REPO_NAME[key]}</span> <code>{path}</code> '
                     f'<span class="pill add">+{plus}</span><span class="pill del">&minus;{minus}</span></h3>'
                     f'<p class="role">{role}</p>{body}</section>')
    nav_files.append((fid, (key + " " if key != "bc" else "") + ("encoder " if "config-encoder" in path else "probe " if "probe" in path else "") + path.split("/")[-1]))
left = [(k, [u["name"] for u in us if id(u) not in used]) for k, us in UNITS.items()]
assert not [x for x in left if x[1]], left
assert set(UNITS) == set(cards_mod.FILES), set(UNITS) ^ set(cards_mod.FILES)

# ------------------------------------------------------------------ tests


def collect_tests(key):
    repo, b, h = REPOS[key]
    tests, f, docbuf, pend, touched, cur, body = [], None, [], None, set(), None, None
    for line in git(repo, "diff", "-W", "--no-color", f"{b}..{h}", "--", "src/").split("\n"):
        if line.startswith("diff --git"):
            f, docbuf, cur, pend, body = line.split(" b/")[-1], [], None, None, None
            continue
        if line.startswith(("@@", "+++", "---", "index ")):
            docbuf, pend, body = [], None, None
            continue
        sg, tx = (line[:1], line[1:]) if line else (" ", "")
        t = tx.strip()
        if sg == "-":  # the old side: only marks the enclosing function touched
            if cur:
                touched.add(cur)
            continue
        m = re.match(r"(?:pub(?:\(.*?\))?\s+)?fn\s+(\w+)", t)
        if m:
            cur = (f, m.group(1))
        if cur and sg == "+":
            touched.add(cur)
        if body is not None:  # a test without a doc: its first body comment
            if t.startswith("//") and not t.startswith("///"):
                body["doc"] += (" " if body["doc"] else "") + t[2:].strip()
                continue
            if body["doc"] or (t and not t.endswith("{")):
                body = None
        if t.startswith("///"):
            docbuf.append(t[3:].strip())
            continue
        if t.startswith("#[test]"):
            pend = sg
            continue
        if m and pend:
            x = {"repo": key, "file": f, "name": m.group(1), "new": pend == "+", "renamed": pend == " " and sg == "+", "doc": " ".join(docbuf)}
            tests.append(x)
            if not x["doc"]:
                body = x
        if t and not t.startswith("#["):
            pend, docbuf = None, []
    return [x for x in tests if x["new"] or (x["file"], x["name"]) in touched]


tests = collect_tests("bc") + collect_tests("cf")
# a test with neither a doc nor a body comment: described from its body (page text, not the test's)
BODY_DESC = {"the_quarter_world_owes_carry_forwards_at_every_free_position":
             "(from the body) The world's geometry: the top makes #29..#38; the recorded obligation is None at each clean slot (29, 32, 35, 38) and Utxo at every other position."}
for x in tests:
    if not x["doc"] and x["name"] in BODY_DESC:
        x["doc"] = BODY_DESC[x["name"]]


def first_sentence(d):
    d = re.sub(r"\[`([^`]+)`\]", r"\1", d)
    d = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", d)
    m = re.match(r"(.+?\.)(\s+[A-Z(`\[]|$)", d)
    s = (m.group(1) if m else d)
    if len(s) > 300:
        s = s[:297].rsplit(" ", 1)[0] + " ..."
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", E(s, quote=False))


AC_SHORT = {"AC1": "unowed carry-forward refused", "AC2": "the lockstep content", "AC3": "the Tier 1 shape",
            "AC4": "the generator and the creator", "AC5": "pacing", "AC6": "grace arming", "AC7": "runs",
            "AC8": "support by y", "AC9": "the fee&rsquo;s binding, self-clearing", "AC10": "clean slots at H/4",
            "AC11": "FR63 determinism", "AC12": "the 7.6 re-check, deferred-work 552", "AC13": "fixture repair",
            "RD1": "support exact both ways", "RD2": "the UTXO capacity cap", "RD4": "the quarter world",
            "C9": "the watermark walk skips run replays"}


def ac_of(x):
    d = x["doc"]
    head = d.split("\u2014", 1)[0][:200]
    ids = []
    for t in re.findall(r"\b(AC\d+|RD\d+|C\d)\b", head):
        if t not in ids:
            ids.append(t)
    if not ids and x["file"].endswith("quarter.rs"):
        ids = ["RD4", "AC10"]
    if not ids:
        return "&mdash;"
    return "; ".join(f"{AC_SHORT.get(i, i)} <small>({i})</small>" for i in ids)


def strip_tag(d):
    return re.sub(r"^[^\u2014]{0,240}?\u2014\s*", "", d, count=1)


new_t = [x for x in tests if x["new"]]
old_t = [x for x in tests if not x["new"]]
tests_html = (f"<p class='note'>{len(new_t)} new tests, each with what it asserts (the first sentence of its doc) and the criterion it covers; "
              f"{len(old_t)} existing tests touched below. Test-world helpers (<code>ChainCap</code>, <code>local_node_cap</code>, the generic fixtures) are not listed.</p>"
              + table(["test", "file", "asserts", "covers"], [
                  [f"<code>{x['name']}</code>", ("configuration " if x["repo"] == "cf" else "") + x["file"].split("/")[-1], first_sentence(strip_tag(x["doc"])), ac_of(x)] for x in new_t])
              + f"<details><summary>{len(old_t)} existing tests touched: fixture repairs under the new rules (DEC-393), the 504 / 604 numbers, renames. "
                "The criterion shown is the test&rsquo;s own.</summary>"
              + table(["test", "file", "its own criterion"], [[f"<code>{x['name']}</code>" + (" <small>(renamed)</small>" if x["renamed"] else ""), ("configuration " if x["repo"] == "cf" else "") + x["file"].split("/")[-1], first_sentence(x["doc"]) or "&mdash;"] for x in old_t])
              + "</details>")

kb = ("<p>KB #133 (<code>story-9-5-zero-input-carry-forward</code>): DEC-546..551 and O-057 with the PRD, configuration-spec and operating-model text (<code>941a7ba</code>); "
      "the completion rows, register status cells and the 604-slot <code>BlockTable</code> (<code>fb8b1d6</code>); the review (<code>adfb79d</code>): DEC-550 amended (RD1), DEC-552 "
      "(the 255 cap, configuration spec ID 4 and check 1), DEC-553 (trigger 2 under saturation) with AR-010. Model #10: <code>REPLAY_FIRST</code>, <code>SLOT_PAIR</code> and the dense-carry instances "
      "(<code>60403f6</code>, <code>8a72b65</code>, <code>3f0aaf9</code>), the README (<code>b259174</code>), and the review&rsquo;s RD3 instances <code>lifecycleT2Saturated</code> / "
      "<code>lifecycleT2SaturatedGap</code> (<code>f7bd20f</code>; 30&nbsp;000 random runs hold).</p>")
CHECKS = [
    "<code>carry_forward_matches</code> and <code>build_carry_forward_into</code> enumerate the same stream (complex transactions &rarr; outputs &rarr; UTXO only) and test the same bit and <code>amount &gt; fee</code>.",
    "Both read the fee at the carrying block&rsquo;s pre-state, served (the generator&rsquo;s <code>projection_chain_info(true)</code>; the validator&rsquo;s <code>tail_judgement(.., served)</code>), and inside a branch projection off the active chain.",
    "The content is checked only with <code>(Some(fee), Some(carry))</code>: an unjudged drop skips it (DEC-545), a no-set-bit drop is not read and the binding&rsquo;s <code>Unowed</code> refuses a carry-forward there.",
    "Tier 1: more than one zero-input transaction, a balance output in one, or <code>vote != NODE_ZERO_ID</code> are <code>CarryForwardMalformed</code> &mdash; and block #0&rsquo;s genesis transaction is not a zero-input complex transaction.",
    "Only the <code>None</code> row yields <code>Unowed</code>; a carry-forward at a chain-config or balance position is <code>TailDropUnpreserved</code> (the undecided panel&rsquo;s first item).",
    "C6: <code>creation_instant</code> and <code>create_own_block</code> both skip the twin scan while a carry-forward is due; the fact block lands at <code>s + 1</code>.",
    "Every <code>Creation::Refused</code> in <code>assemble</code>&rsquo;s carry-forward branch is unreachable on an accepted chain (RD2&rsquo;s cap, the size argument, a failed read only).",
    "<code>pace_wait</code> / <code>is_held_child</code>: <code>active_open_run</code> is the state at the head the block extends.",
    "<code>watermark_below_from</code>&rsquo;s skip keyed on <code>active_open_run == p</code> is right in the FR3 pass and the connect walk, not only in Ready.",
    "Grace: the balance opener returns before the walk (P1); the carry clause reads the opener only behind <code>has_available_utxo(p &minus; W)</code>.",
    "Support (RD1): the extra read of a transaction-block <code>x</code> where nothing is owed is acceptable on the support path.",
    "<code>BUILD_LIMITS</code>: 248 at 31 bytes, 255 from 32; configuration check 1 refuses a chain above it.",
    "P4&rsquo;s pre-state fee test is vacuous under <code>bls-min-sig</code> and covers Ready only.",
    "Footprint: which measurement the panel shows; static RAM +208 B = 4 block slots; the new frames off the deepest path.",
]
checklist = "<ul class='check'>" + "".join(f"<li><label><input type='checkbox'> <span>{c}</span></label></li>" for c in CHECKS) + "</ul>"

CSS = (ROOT / "story-9-4-review.gen.py").read_text().split('CSS = r"""', 1)[1].split('"""', 1)[0] + r"""
.repo{font-size:11px;color:var(--faint);font-weight:400;margin-right:4px}
.sq.mint{border:2px solid var(--warn);background:var(--warn-soft)}.sq.dev{border:2px solid var(--risk);background:var(--risk-soft)}
.sq.run{border:2px solid var(--accent);background:var(--accent-soft)}.sq.ev{border:1.5px solid var(--faint);background:var(--surface)}
.sq.cf{border:2px solid var(--ok);background:var(--ok-soft)}.sq.fact{border:2px solid var(--ink);background:var(--surface);font-weight:700}
.sq.dl{border:1px dotted var(--faint);background:transparent}.sq.clean{border-style:dashed}
.k.dev{border:2px solid var(--risk);background:var(--risk-soft)}.k.run{border:2px solid var(--accent);background:var(--accent-soft)}
.k.ev{border:1.5px solid var(--faint)}.k.cf{border:2px solid var(--ok);background:var(--ok-soft)}.k.fact{border:2px solid var(--ink)}
.swim{grid-template-columns:150px repeat(5,1fr)}
.lockstep{display:flex;gap:8px;flex-wrap:wrap;margin:10px 0}.lk{display:flex;flex-direction:column;align-items:center;gap:3px;min-width:130px}
.lk-in{border:1.5px solid var(--warn);background:var(--warn-soft);border-radius:8px;padding:4px 10px;text-align:center;width:100%}
.lk-in small{display:block;font-size:10.5px;color:var(--muted)}.lk-in b{font-family:var(--mono)}
.lk-ar{color:var(--faint);font-size:12px}.lk-out{border-radius:8px;padding:4px 10px;text-align:center;width:100%;font-family:var(--mono);font-size:12px}
.lk-out.on{border:1.5px solid var(--accent);background:var(--accent-soft)}.lk-out.off{border:1px dashed var(--border);color:var(--faint);font-family:var(--ui)}
.idr{border-bottom:1px dotted var(--faint);cursor:help}
dl.ids{display:grid;grid-template-columns:auto 1fr;gap:2px 12px;font-size:12.5px;margin:8px 0}dl.ids dt{font-family:var(--mono);font-weight:600}dl.ids dd{margin:0;color:var(--muted)}
.legend-ids{margin:10px 0}.legend-ids summary{cursor:pointer;font-weight:600}
pre.log{font-family:var(--mono);font-size:11.5px;background:var(--surface2);border:1px solid var(--border);border-radius:6px;padding:6px 8px;overflow-x:auto;max-height:220px}
"""
JS = (ROOT / "story-9-4-review.gen.py").read_text().split('JS = r"""', 1)[1].split('"""', 1)[0]
assert all(ord(c) < 128 for c in CSS + JS)


# ------------------------------------------------------------------ identifiers: short content
# Every identifier in the page text gets its short content as a tooltip, and the
# overview lists them all (recipe: "say what an identifier means").
GLOSS = {
    "DEC-011": "byte-decidable invariants are Tier 1 only", "DEC-131": "a UTXO input declares the output's amount",
    "DEC-132": "the per-block bitfield marks available UTXO outputs", "DEC-136": "the dropping block is read once, into one buffer",
    "DEC-137": "the blockchain task's stack sized to the measured peak", "DEC-196": "UTXO rules; (d): an output above the fee carried as amount - fee",
    "DEC-200": "the sibling deviation a lower rank makes in another's run", "DEC-206": "a horizon block keeps its UTXO bits",
    "DEC-253": "a UTXO output address is the raw public key", "DEC-265": "clean slots: a slot block holds no registration and no UTXO output",
    "DEC-304": "no per-output UTXO amount cache", "DEC-309": "an undo re-adds a leaving block's ordinary transactions, never a carry-forward",
    "DEC-318": "the bitfield byte count is the AVAILABLE_UTXO_BYTES generic", "DEC-330": "the UTXO obligation reads the dropping block; outputs at or below the fee are discarded",
    "DEC-340": "the chain-info read declines in a window-anchored pass", "DEC-351": "the blockchain owns one mempool",
    "DEC-360": "the mempool refuses every zero-input transaction", "DEC-371": "FR15 runs once per receive_block root",
    "DEC-384": "the circulating currency's per-block delta", "DEC-392": "unbound carry-forward amounts left open until 9.5 (no new precondition)",
    "DEC-393": "fix an invalid fixture, never the code", "DEC-405": "FR45 fills greedily; FR13 models that fill",
    "DEC-435": "nothing is armed at the FR53 sequence ceiling", "DEC-444": "the pacing and creation origin is the head's acceptance time",
    "DEC-448": "the creator's gate: nothing made where it cannot build the owed kind", "DEC-449": "a block's content class: registrations or complex transactions, not both",
    "DEC-452": "a root's creation call depends on its own pull", "DEC-461": "the mempool replenishment request",
    "DEC-478": "twin detection is a computed term of the creation registry", "DEC-480": "the twin proof's signature check skipped for a verified header",
    "DEC-484": "inside a run only owed replays and the evidence are valid", "DEC-488": "the grace origin; the fill bound is an upper bound",
    "DEC-492": "grace at a clean slot", "DEC-493": "the sibling copies the opener's payload byte for byte",
    "DEC-501": "a lower rank also makes a due penalty-only fact block", "DEC-502": "clean slots every K positions",
    "DEC-506": "the slot spacing lets a held-back fact block land by s + H", "DEC-511": "unreachability arguments enumerate every case",
    "DEC-513": "a run's replays per owed kind, on and off the active chain", "DEC-514": "the evidence reads the node-id watermark at p - 1",
    "DEC-515": "the FR49 kind binding at Tier 2; balance and UTXO stay Tier 3", "DEC-517": "the canonical balance block",
    "DEC-518": "every node seeded by a + W in a window-anchored pass", "DEC-519": "when a balance block stands",
    "DEC-520": "the carry-forward's outputs in the dropping block's order; checked in its single read",
    "DEC-521": "a carry-forward block is paced and filled like any transaction block", "DEC-532": "the twin scan runs once per root",
    "DEC-534": "the sibling's credit argument (replays touch no account)", "DEC-535": "a due obligation arms the grace schedule",
    "DEC-537": "a replay off the active chain is built inside its branch projection", "DEC-538": "the run classification off the active chain",
    "DEC-539": "support's balance half: x is a balance block iff y is", "DEC-540": "a balance run opener arms grace",
    "DEC-543": "a mandatory replay admits no substitute; it goes first", "DEC-544": "trigger 2 is the balance obligation",
    "DEC-545": "an FR3 pass that cannot read the fee leaves the drop unjudged", "DEC-546": "the carry-forward's shape judged at Tier 1",
    "DEC-547": "the carry-forward's vote is node #0", "DEC-548": "a run's carry-forward block holds it alone, unpaced",
    "DEC-549": "a run opener carrying a carry-forward arms grace", "DEC-550": "support: x carries a carry-forward exactly when y does",
    "DEC-551": "clean slots at K = floor(H/4) from H = 12; default W = 504", "DEC-552": "the build's UTXO capacity capped at 255 outputs",
    "DEC-553": "trigger 2 waits under UTXO saturation (accepted residual)",
    "AR-010": "risk: UTXO saturation griefing inflates supply; trigger 2 waits meanwhile", "O-057": "open question: carry the twin evidence in the approval evidence block (after MVP)",
    "AC1": "unowed carry-forward refused", "AC2": "the content in lockstep", "AC3": "the Tier 1 shape", "AC4": "the generator and the creator",
    "AC5": "pacing", "AC6": "grace arming", "AC7": "runs", "AC8": "support by y", "AC9": "the fee's binding, self-clearing",
    "AC10": "clean slots at H/4, W = 504", "AC11": "determinism", "AC12": "the 7.6 currency re-check", "AC13": "fixtures, mutation, gates, footprint",
    "AC14": "housekeeping", "AC15": "KB completion",
    "D1": "decision: shape at Tier 1", "D2": "decision: vote 0", "D3": "decision: run content and pacing", "D4": "decision: run arming",
    "D5": "decision: support by y", "D6": "decision: clean slots at H/4",
    "RD1": "review decision: support exact both ways", "RD2": "review decision: UTXO capacity cap", "RD3": "review decision: trigger 2 under saturation",
    "RD4": "review decision: the W = 24, H = 12 test world",
    "C1": "choice: unowed refused also below W", "C2": "choice: content in the drop's single read", "C3": "choice: own validation reasons",
    "C4": "choice: one assembly path, carry-forward first", "C6": "choice: carry-forward before the fact block",
    "C7": "choice: replay_due keeps its meaning", "C8": "choice: off-chain run carry-forward inside the projection", "C9": "choice: watermark walk skips run blocks",
    "F1": "finding: an unowed carry-forward was accepted", "F10": "finding: dense carry-forwards defeat the slot bound with one run",
    "W1": "deferred: assemble signs without the credit check",
    "P1": "patch: balance opener first", "P2": "patch: tail_judgement doc", "P3": "patch: at-fee run control test",
    "P4": "patch: pre-state fee test", "P5": "patch: no-set-bit test", "P6": "patch: switch replay tests", "P7": "patch: filler reason",
    "P8": "patch: Tier 1 at side intake", "P9": "patch: sibling run test", "P10": "patch: watermark read count", "P11": "patch: failing-read test",
    "P12": "patch: completion notes", "P13": "patch for RD1", "P14": "patch for RD2", "P15": "patch for RD3", "P16": "patch for RD4",
}
for line in (ROOT / "_bmad-output/implementation-artifacts/story-9-5-mutation.log").read_text().splitlines():
    m = re.match(r"^(M\w+) \((.*)\) \S+: ", line) or re.match(r"^(M[RP]?\d+\w*) \S+ (.*)$", line)
    if m and m.group(1) not in GLOSS:
        GLOSS[m.group(1)] = "mutant: " + re.sub(r"`", "", m.group(2).split(" \u2014 ")[0])
FRX = (ROOT / "moonblokz-info").exists() and git(ROOT / "moonblokz-info", "show", "adfb79d:moonblokz-blockchain-prd-fr-index.md")
for fr, subj in re.findall(r"^\| (FR\d+) \| ([^|]+) \|", FRX or "", re.M):
    GLOSS.setdefault(fr, subj.strip()[:90])
ID_RE = re.compile(r"\b(DEC-\d+|FR\d+|AR-\d+|O-\d+|AC\d+|RD\d|D\d|C\d|F\d+|W1|P\d+|M[RP]?\d+[a-z]?)\b")
SEEN = {}


def gloss(h):
    out, in_code, depth, skip = [], False, 0, 0
    for part in re.split(r"(<[^>]+>)", h):
        if part.startswith("<"):
            if in_code:
                depth += part.startswith("<div") - part.startswith("</div")
                in_code = depth > 0
            elif part.startswith('<div class="code">'):
                in_code, depth = True, 1
            elif re.match(r"<(code|pre|summary)\b", part):
                skip += 1
            elif re.match(r"</(code|pre|summary)>", part):
                skip -= 1
            out.append(part)
        elif in_code or skip:
            out.append(part)
        else:
            def rep(m):
                i = m.group(1)
                if i not in GLOSS:
                    return i
                SEEN[i] = GLOSS[i]
                return f'<span class="idr" data-tip="{E(i + ": " + GLOSS[i])}">{i}</span>'
            out.append(ID_RE.sub(rep, part))
    return "".join(out)


SECTIONS = [
    ("top", "Overview", header, False),
    ("fp", "Node footprint", footprint, True),
    ("glance", "At a glance &mdash; the FR51 carry-forward path", glance, True),
    ("undecided", "Algorithmic changes nobody decided", undecided, True),
    ("algos", "Implemented algorithms", algos, True),
    ("essence", "The essence", essence, True),
    ("api", "API surface", api, True),
    ("ac", "Acceptance criteria &harr; code &harr; tests", ac, True),
    ("review", "Code-review findings, gates, mutation", review, True),
    ("examples", "Worked examples", ex, True),
]
SECTIONS = [(i, t, gloss(b), titled) for i, t, b, titled in SECTIONS]
file_secs = [gloss(x) for x in file_secs]
tests_main, _, tests_touched = tests_html.partition("<details>")
tests_html = gloss(tests_main) + ("<details>" + tests_touched if tests_touched else "")
kb, checklist = gloss(kb), gloss(checklist)
legend_rows = sorted(SEEN.items(), key=lambda kv: (re.sub(r"[\d-].*", "", kv[0]), int(re.sub(r"\D", "", kv[0]) or 0), kv[0]))
legend = ('<details class="legend-ids"><summary>Identifiers on this page, with their short content (' + str(len(legend_rows)) + '); hover any of them in the text</summary><dl class="ids">'
          + "".join(f"<dt>{i}</dt><dd>{E(v)}</dd>" for i, v in legend_rows) + "</dl></details>")
SECTIONS[0] = (SECTIONS[0][0], SECTIONS[0][1], SECTIONS[0][2] + legend, SECTIONS[0][3])
body = "".join(sec(i, gloss(t), b) if titled else f'<section id="{i}">{b}</section>' for i, t, b, titled in SECTIONS)
body += "".join(file_secs)
body += sec("tests", "Tests", tests_html) + sec("kb", "Knowledge base and model", kb) + sec("check", "Reviewer checklist", checklist)
nav = ('<nav><div class="nh">Story 9.5 review</div><button id="theme" type="button">toggle theme</button>'
       + "".join(f'<a href="#{i}">{re.sub(r"&mdash;.*", "", t).strip()}</a>' for i, t, _, _ in SECTIONS)
       + '<div class="ng">Files</div>' + "".join(f'<a href="#{i}">{t}</a>' for i, t in nav_files)
       + '<div class="ng">End</div><a href="#tests">Tests</a><a href="#kb">Knowledge base</a><a href="#check">Reviewer checklist</a></nav>')
page = (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>Story 9.5 review</title><style>{CSS}</style></head><body>{nav}<main>{body}</main><div id="tip"></div>'
        f'<script>{JS}</script></body></html>')
page = "".join(c if ord(c) < 128 else f"&#x{ord(c):X};" for c in page)
(ROOT / "story-9-5-review.html").write_text(page, encoding="ascii")
print(len(page), "bytes;", sum(len(v) for v in UNITS.values()), "units;", len(cards_mod.CARDS), "cards;", len(new_t), "new tests,", len(old_t), "touched;",
      "footprint:", FP.name, "; review gates:", rev_state)

#!/usr/bin/env python3
"""Story 9.3 review companion page (moonblokz-info skills/story-review-html-companion.md).

Writes story-9-3-review.html in the workspace root. Code cards come from the
real diff (git diff -W), blockchain 5bf4945..bf26e9e and chain-types
2a12d40..a4aacb8; card texts from story-9-3-review.cards.py;
footprint from _bmad-output/implementation-artifacts/story-9-3-footprint/
production-{before,review}-*.json (footprint.py, same build path); worked-example
numbers from probe tests at 0aac8e5 and the tests named in each caption.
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
    "bc": (ROOT / "moonblokz-blockchain", "5bf4945", "bf26e9e"),
    "ct": (ROOT / "moonblokz-chain-types", "2a12d40", "a4aacb8"),
}
spec = importlib.util.spec_from_file_location("cards", ROOT / "story-9-3-review.cards.py")
cards_mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cards_mod)
E = html.escape


def git(repo, *args):
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout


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
            while s > 0 and rows[s - 1][1].strip().startswith(("///", "#[", "//!")):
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
    for f in git(repo, "diff", "--name-only", f"{b}..{h}", "--", "src/").split():
        if "/tests/" in f:
            continue
        UNITS[f"{key}:{f}"] = diff_units(key, f)

used = set()


def render_code(card):
    fkey = card["file"]
    rows = []
    for name in card["units"]:
        hit = [u for u in UNITS[fkey] if u["name"] == name and id(u) not in used]
        assert hit, (fkey, name)
        for u in hit:
            used.add(id(u))
            rows += u["rows"]
    tips = card.get("tips", {})
    found = set()
    n = len(rows)
    changed = [i for i, (sg, _, _) in enumerate(rows) if sg in "+-"]
    big = n > 80
    keep = [(sg in "+-") or (not big) or any(abs(i - c) <= 3 for c in changed) for i, (sg, _, _) in enumerate(rows)]
    if big:  # the signature of a big method stays visible
        for i, (sg, tx, _) in enumerate(rows):
            if not tx.strip().startswith(("///", "#[")):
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
            for k, v in tips.items():
                if k.strip() in tx:
                    tip = f' data-tip="{E(v)}"'
                    found.add(k)
                    break
        out.append(f'<div class="cl {cls}"{tip}>{E(tx) or " "}</div>')
        i += 1
    missing = set(tips) - found
    assert not missing, (card["title"], missing)
    lns = [ln for _, _, ln in rows if ln]
    repo_name = "moonblokz-chain-types" if fkey.startswith("ct:") else "moonblokz-blockchain"
    cap = f'{repo_name}/{fkey.split(":", 1)[1]}' + (f" &middot; lines {lns[0]}&ndash;{lns[-1]}" if lns else "")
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


# ------------------------------------------------------------------ numbers
bc_repo = REPOS["bc"][0]
prod_stat = git(bc_repo, "diff", "--shortstat", "5bf4945..bf26e9e", "--", "src/", ":!src/api/tests")
all_stat = git(bc_repo, "diff", "--shortstat", "5bf4945..bf26e9e", "--", "src/")
ct_stat = git(REPOS["ct"][0], "diff", "--shortstat", "2a12d40..a4aacb8", "--", "src/")


def nums(stat):
    f = int(re.search(r"(\d+) files? changed", stat).group(1))
    a = int((re.search(r"(\d+) insertion", stat) or [0, 0])[1])
    d = int((re.search(r"(\d+) deletion", stat) or [0, 0])[1])
    return f, a, d


pf, pa, pd = nums(prod_stat)
af, aa, ad = nums(all_stat)
cf, ca, cd = nums(ct_stat)
AWK = r'''/^diff --git/{intest=0; if($0 ~ /\/tests\//) intest=1} /mod tests/{intest=1} /^@@/{next}
/^\+/&&!/^\+\+\+/{tot++; if(intest){tests++;next}
 if($0~/^\+[[:space:]]*(\/\/\/|\/\/!)/)doc++; else if($0~/^\+[[:space:]]*\/\//)c++;
 else if($0~/^\+[[:space:]]*$/)b++; else if($0~/^\+[[:space:]]*#\[/)a++; else code++}
END{printf "%d %d %d %d %d",tot,code,doc,tests,c+b+a}'''
raw = git(bc_repo, "diff", "5bf4945..bf26e9e", "--", "src/")
tot, logic, doc, tst, other = map(int, subprocess.run(["awk", AWK], input=raw, capture_output=True, text=True).stdout.split())


def test_count(ref):
    return sum(int(x.rsplit(":", 1)[1]) for x in git(bc_repo, "grep", "-c", "#\\[test\\]", ref, "--", "src").split())


tests_before, tests_after = test_count("5bf4945"), test_count("bf26e9e")

# ------------------------------------------------------------------ header
bar = "".join(f'<span style="width:{100 * v / tot:.2f}%" class="seg {c}" data-tip="{l}: {v} lines"></span>'
              for v, c, l in [(logic, "s1", "production logic"), (doc, "s2", "doc-comments"),
                              (tst, "s3", "test code"), (other, "s4", "comments, blank lines, attributes")])
header = f"""
<div class="eyebrow">Story review companion &middot; moonblokz-blockchain &middot; 2026-12-21</div>
<h1>Story 9.3 &mdash; balance-seed replay: FR50 trigger 1, the canonical set, presence, coverage, and the off-chain run's own branch</h1>
<div class="chips">
<span class="chip">blockchain <code>5bf4945..bf26e9e</code></span>
<span class="chip">chain-types <code>2a12d40..a4aacb8</code></span>
<span class="chip">production files <b>{pf}</b> + {cf} (chain-types)</span>
<span class="chip">src lines <b class="okc">+{aa}</b> / <b class="delc">&minus;{ad}</b> ({af} files)</span>
<span class="chip">tests <b>{tests_before} &rarr; {tests_after}</b> <code>#[test]</code>; 991 pass / 1 ignored per scheme</span>
<span class="chip">clippy new warnings <b>0</b></span><span class="chip">new <code>unsafe</code> <b>0</b></span>
<span class="chip">public API: crate unchanged; chain-types +1 const</span>
<span class="chip">mutants <b>28 / 28</b> killed</span>
<span class="chip">KB <code>654ea29</code> &middot; PRs bc #69, chain-types #22, KB #131 (draft)</span>
</div>
<div class="lines"><div class="bar">{bar}</div>
<div class="legend"><span><i class="s1"></i>production logic {logic}</span><span><i class="s2"></i>doc-comments {doc}</span>
<span><i class="s3"></i>test code {tst}</span><span><i class="s4"></i>comments / blank / attributes {other}</span></div>
<p class="note">Of the +{aa} added lines in <code>src/</code> only the production slice (logic and its doc-comments, +{pa} / &minus;{pd} in {pf} files)
is rendered as diffs below; the {tst} test lines are tabulated in <a href="#tests">Tests</a>.</p></div>
<div class="callout info"><span class="sym">i</span><div><b>Reading order that works.</b> The diagram (what runs where) &rarr;
the algorithmic choices nobody decided (where to look hardest) &rarr; the five algorithms &rarr; the two essence figures &rarr;
worked examples &rarr; <code>balance.rs</code> and <code>branch.rs</code> (the new code) &rarr; the call sites. The review's findings are all
resolved (RD1 decided (b), P1&ndash;P15 applied).</div></div>
"""

# ------------------------------------------------------------------ footprint
FP = ART / "story-9-3-footprint"
SCHEMES = ["schnorr", "bls-min-sig", "bls-min-pk"]
FPJ = {(k, sc): json.loads((FP / f"production-{k}-{sc}.json").read_text()) for k in ("before", "review") for sc in SCHEMES}
for v in FPJ.values():
    assert v["node"]["links_blockchain"]
rows_def = [
    ("binary size (flash)", lambda j: j["node"]["flash"]),
    ("RAM without stack", lambda j: j["node"]["ram_static"] - j["node"]["core1_stack"]),
    ("Core 1 stack reservation", lambda j: j["node"]["core1_stack"]),
    ("worst-case stack peak", lambda j: j["node"]["peak"]),
] + [(f"&nbsp;&nbsp;<code>{ep}</code>", (lambda ep: lambda j: j["blockchain"]["stack"][ep])(ep))
     for ep in FPJ[("before", "schnorr")]["blockchain"]["stack"]]
fp_rows = []
for label, fn in rows_def:
    r = [label]
    for sc in SCHEMES:
        x, y = fn(FPJ[("before", sc)]), fn(FPJ[("review", sc)])
        dv = y - x
        cls = "grow" if dv > 0 else ("shrink" if dv < 0 else "same")
        r += [f"{x / 1024:.2f}", f"{y / 1024:.2f}", f'<span class="{cls}">{dv:+d} B</span>']
    fp_rows.append(r)
grp = "".join(f'<th colspan="3" class="grp">{sc}</th>' for sc in SCHEMES)
sub = "".join("<th>before KiB</th><th>after KiB</th><th>change</th>" for _ in SCHEMES)
fp_table = (f'<div class="tw"><table class="num fp"><thead><tr><th></th>{grp}</tr><tr><th></th>{sub}</tr></thead><tbody>'
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in fp_rows) + "</tbody></table></div>")
footprint = fp_table + """
<p class="note">Measured, not estimated: <code>footprint.py --scheme S</code> builds the <code>moonblokz-node-rp2040</code> release firmware, which
links the blockchain, on both sides in the same build path (<code>main 5bf4945</code> &rarr; <code>bf26e9e</code>; node-rp2040 <code>d45006c</code>,
node-runtime <code>80ffc3b</code>). RAM without stack = static RAM (<code>.data + .bss</code>) minus the Core 1 stack reservation. The stack rows are
the deepest task poll and the blockchain's measured worst case per API entry point. Static RAM grows by 8 B under schnorr (the 5-byte run
classification plus padding); the own-variant commit (<code>bf26e9e</code>) moved flash by +56 / &minus;88 / +68 B against <code>3693588</code> and the entry-point stacks by 8&ndash;16 B either way (code layout), static RAM unchanged.</p>"""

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
    lane("Creator (Ready, on the head)", "creation.rs &rarr; replay.rs &rarr; balance.rs", [
        box("drop owes <b>SeedSource</b>?", "creation_gate_open / replay_due: the gate now opens for SeedSource (the gate rule, DEC-448, narrowed again)", "dec"),
        arrow("yes"),
        box("dispatch by kind", "replay.rs build_replay_into: the recorded obligation picks the builder", "new"),
        arrow(),
        box("canonical set", "balance.rs build_balance_replay_into: k = min(watermark+1, K_max) picks by next_canonical, key (seed seq, id)", "new", "repeated minimum"),
        arrow(),
        box("FR36 credit fits?", "own_credit_fits: refuse to sign an overflowing credit", "dec"),
    ], [("ok", "sent"), ("bad", "Refused")]),
    lane("Peer intake (Ready, switch replay)", "staged_validation &rarr; forward.rs &rarr; step.rs", [
        box("Tier 1: zero key?", "tier1_balance_block: an all-zero entry key is MalformedPayload (DEC-541)", "dec"),
        arrow("no"),
        box("binding: owed?", "judge_extension / tail_drop_binding: a balance block where nothing is owed is Invalid (DEC-519)", "dec"),
        arrow("owed"),
        box("canonical?", "derive_block balance arm: balance_is_canonical on the pre-state (count, ascent, no gap)", "dec"),
        arrow("yes"),
        box("commit", "commit_block: seeds move, the creator is credited (existing)", "old", "existing"),
    ], [("ok", "accepted"), ("bad", "TailDropUnpreserved / BalanceNotCanonical"), ("loc", "no key: local failure")]),
    lane("Joiner FR3 pass (window-anchored)", "acquisition.rs &rarr; step.rs", [
        box("below a+W: trust", "the drop below a is not visible: a listing there is trusted and floor-seeds (existing)", "old", "existing"),
        arrow(),
        box("at a+W: all seeded?", "run_processing_pass: every_node_seeded at the block that drops a (DEC-518)", "dec"),
        arrow("yes"),
        box("from a+W: canonical", "derive_block: covered = complete projection or seq >= a + W", "new"),
        arrow(),
        box("lock, Ready", "the pass locks the candidate's configuration; DEC-542: the check already ran under it (existing)", "old", "existing"),
    ], [("ok", "Ready"), ("bad", "SegmentUncovered: head deleted, no retry")]),
    lane("Own run off the active chain", "proposer.rs &rarr; replay.rs &rarr; branch.rs", [
        box("run_step: tip recorded?", "evidence_run_tip: uses run_obligation only for run_obligation_tip (DEC-538)", "dec"),
        arrow("yes"),
        box("branch_projection", "undo the active blocks above the fork, apply the own branch, consume, restore (DEC-537)", "new", "in place"),
        arrow(),
        box("replay on the branch", "build_run_replay_into inside the projection: the branch's entries and credit", "new"),
        arrow(),
        box("record next obligation", "record_run_obligation: a second projection, stores (byte, tip)", "new"),
    ], [("ok", "sent"), ("loc", "RestoreFailed: re-entry, nothing sent"), ("loc", "not recorded: wait")]),
    lane("Run support and grace", "support.rs, grace.rs, admission.rs", [
        box("support x at p", "evaluate_support: x balance iff the active y balance (DEC-539)", "dec"),
        arrow(),
        box("grace arming", "replay_due_at_awaited: a due SeedSource, or a balance opener in a run (DEC-540)", "new"),
        arrow(),
        box("slot refilled?", "admit_resolved: clears the recorded tip when its slot is refilled (review P1)", "dec"),
    ], [("ok", "support / armed"), ("bad", "no support")]),
]) + """</div>
<div class="gkey"><span><i class="k new"></i>new or changed in 9.3</span><span><i class="k dec"></i>decision point (new)</span>
<span><i class="k old"></i>existing, unchanged</span><span class="out ok">outcome</span><span class="out bad">refused as evidence</span>
<span class="out loc">local failure / wait</span></div>
<p class="cap2">Five runtime paths through the change, grouped by where they run, left to right in call order. Hover a box for its function and rule.</p>"""

# ------------------------------------------------------------------ undecided
UD = [
    ("nob", "A projection that cannot run records <code>None</code>: the run waits",
     "&mdash; &rarr; <code>record_run_obligation</code> stores <code>None</code> when the projection is refused; <code>evidence_run_tip</code> reads it as <code>TailUnreadable</code>, so no evidence is emitted.",
     "nobody: the same reading as an unreadable <code>next_obligation</code>, by analogy",
     "retry the projection at a later root (excluded by DEC-538: no projection per root)",
     "a run whose branch cannot be projected holds until the deviation resolves another way", "<code>a_tip_the_classification_does_not_name_holds</code> (the guard half only)"),
    ("nob", "A restore failure after admission withholds the made block",
     "&mdash; &rarr; <code>emit_run_replay</code> / <code>emit_sibling</code>: admitted, recorded, then <code>reentry_due</code> &rArr; <code>Refused</code>; the block stays stored, unsent.",
     "nobody: follows the existing <code>compare_and_switch</code> &rarr; re-entry pattern (re-entry on a failed restore, DEC-205)",
     "send it anyway (the state behind it is unknown)",
     "one own block delayed until Collecting re-judges it", "<code>a_failed_restore_re_enters_collecting</code>"),
    ("half", "The projection re-applies through <code>judge_extension</code>, not <code>derive_block</code> + <code>commit_block</code>",
     "AC6: &ldquo;derive and commit, no re-verification of own blocks&rdquo; &rarr; the FR48 binding, the run rules, <code>derive_block</code> and the evidence step run; signatures and evidence are skipped because bit 6 stays set.",
     "the implementation; recorded by review P10 (doc), not ratified as a decision",
     "AC6's raw derive + commit (skips the binding the switch walk applies)",
     "if an undo ever cleared bit 6, a projected evidence block would be judged against a stale counter", "a probe with bit 6 cleared (verification run); no committed test"),
    ("half", "Coverage failure: the candidate head goes and the pass is not retried",
     "&mdash; &rarr; <code>SegmentUncovered</code> names the tip; <code>drive_dominant_chain_acquisition</code> adds it to the no-retry list.",
     "coverage at a+W (DEC-518) fixed the fallback (offender unnameable); the no-retry is the implementation's, mirroring <code>MissingChainConfigBlock</code>",
     "retry with a shorter segment (keeps the gap)", "a valid longer segment is re-acquired later; time lost, nothing else",
     "<code>coverage_at_a_plus_w_refuses_an_uncovered_segment</code>"),
    ("half", "<code>balance_is_canonical</code> answers <code>Ok(true)</code> with no configuration held",
     "&mdash; &rarr; a guard for a state in which no derivation runs.", "the implementation (a guard for an unreachable state, DEC-511)",
     "<code>Err</code> (a local failure)", "none reachable", "none (unreachable)"),
    ("half", "<code>evaluate_support</code> resolves <code>y</code> before step (4)",
     "<code>y</code> was resolved after the chain-config / UTXO check &rarr; before it, shared by steps (4) and (5); a missing ancestor now returns <code>None</code> earlier.",
     "the implementation", "resolve it twice", "none: both orders refuse", "the AC8 tests"),
    ("dec", "A missing seed key in the canonical check is its own local failure",
     "mapped to <code>MissingBlock</code> (whose pass recovery repairs the block-tree's links) &rarr; <code>ProcessingError::MissingSeedKey</code>: no evidence, nothing deleted, nothing repaired.",
     "the Project Lead, after this page (the old name misleads); blockchain <code>bf26e9e</code>", "", "", "<code>a_missing_seed_key_is_its_own_local_failure</code> (mutant M18)"),
    ("dec", "Off-chain run content and credit from the branch's own state, projected in place",
     "the walked own-branch credit (<code>own_branch_credit</code>) &rarr; <code>branch_projection</code>.", "the in-place branch projection (DEC-537, D1)", "", "", "the branch-projection tests (AC6)"),
    ("dec", "The run's next obligation recorded at emission, guarded by its tip",
     "computed per root on the head's state &rarr; 5 B of RAM.", "the recorded run classification (DEC-538, D2); a slot refill clears it (review P1)", "", "", "the classification tests (AC7) and the slot-refill mutant (MP1)"),
    ("dec", "Support: x is a balance block iff y is", "the active state judged it &rarr; payload flags.", "the support biconditional (DEC-539, D3)", "", "", "the support tests (AC8)"),
    ("dec", "Grace arms on a due balance replay", "chain-config only &rarr; also SeedSource / a balance opener.", "grace arming by a balance replay (DEC-540, D4)", "", "", "the grace tests (AC9)"),
    ("dec", "An all-zero key is malformed at Tier 1; the keyless-signer trust is removed", "trusted &rarr; refused.", "the zero key is malformed (DEC-541, dev-story decision 1)", "", "", "the zero-key mutant (M14)"),
    ("dec", "The canonical check runs before the lock", "only under a durable lock (C5) &rarr; under the held configuration.", "the check before the lock (DEC-542, decision 3)", "", "", "the lock-gate mutant (M15)"),
    ("dec", "One joiner world for AC11 and item 870", "two worlds &rarr; <code>joiner_world</code> pays a chain-info reward.", "one joiner world (review RD1, option b)", "", "", "the 870 test on <code>joiner_world</code>"),
]
ud_rows = []
for st, t, ba, who, alt, cons, test in UD:
    badge = {"nob": "nobody decided", "half": "implicit, argued", "dec": "decided"}[st]
    extra = (f"<dt>alternatives</dt><dd>{alt}</dd>" if alt else "") + (f"<dt>if wrong</dt><dd>{cons}</dd>" if cons else "")
    ud_rows.append(f'<div class="ud {st}"><div class="udh"><b>{t}</b><span class="badge">{badge}</span></div>'
                   f'<dl><dt>before &rarr; after</dt><dd>{ba}</dd><dt>who decided</dt><dd>{who}</dd>{extra}'
                   f'<dt>pinned by</dt><dd>{test}</dd></dl></div>')
undecided = ('<p class="note">Hunted in the diff and the code, not in the completion notes. Red: chosen by the implementation alone; amber: '
             'implicit but argued or recorded; green: ratified. The undecided ones come first.</p>' + "".join(ud_rows))

# ------------------------------------------------------------------ algorithms


def steps(items):
    return '<ol class="steps">' + "".join(f'<li class="{c}"><span class="mk">{c}</span>{t}</li>' for c, t in items) + "</ol>"


algos = (
    "<h3>A1 &middot; The generator <small><a href='#c-balance-3'>build_balance_replay_into</a></small></h3>" + steps([
        ("new", "<code>K_max = (block_size_limit &minus; header &minus; 8) / entry size</code> from the held configuration; <code>k = min(watermark + 1, K_max)</code>."),
        ("new", "FR36: the creator's credit (<code>mined_amount</code> + the replay reward) must fit its balance, else refuse."),
        ("new", "Repeat <code>k</code> times: the smallest key <code>(seed sequence, id)</code> strictly above the previous pick over nodes <code>0..=watermark</code>; an unkeyed node refuses the build."),
        ("new", "Each pick goes straight into the builder: balance, accumulated vote, key &mdash; the state at <code>s &minus; 1</code>."),
        ("new", "<code>max_node_id = watermark</code>; sign."),
    ]) + "<p class='note'>Bounds: O(<code>k &middot; N</code>) RAM reads, no buffer; only at an owed position. Spec (the FR50 balance replay and the canonical-set rule, DEC-517): the same steps.</p>"
    + "<h3>A2 &middot; The canonical-set check <small><a href='#c-balance-4'>balance_is_canonical</a></small></h3>" + steps([
        ("changed", "Tier 1: owner range, node #0's key, and now no all-zero key (DEC-541)."),
        ("unchanged", "<code>derive_block</code>'s balance arm: each entry repeats the seeded state."),
        ("new", "Covered? (a complete projection, or <code>seq &ge; a + W</code>) &mdash; else trusted."),
        ("new", "Count = <code>min(watermark + 1, K_max)</code>; keys strictly ascend; exactly <code>count</code> registered keys &le; the last entry's."),
        ("new", "A failure is <code>BalanceNotCanonical</code> (evidence); an unkeyed node is a local failure."),
    ])
    + "<h3>A3 &middot; Presence and coverage</h3>" + steps([
        ("changed", "The binding's <code>None</code> row (nothing owed): a balance block is Invalid (was valid) &mdash; in Ready, on the switch replay, in the pass, for support."),
        ("new", "Below <code>W</code> (nothing drops): the same rule, in <code>judge_extension</code> and in a complete pass."),
        ("new", "Window-anchored pass, at the block that drops <code>a</code>: every registered node seeded, else <code>SegmentUncovered</code>, the head deleted, no retry."),
    ])
    + "<h3>A4 &middot; The branch projection <small><a href='#c-branch-1'>branch_projection</a></small></h3>" + steps([
        ("new", "RAM pre-check: the tip off the active chain; the fork within the in-place switch bound; every branch block Connected."),
        ("new", "Undo the active blocks above the fork, top-down (no mempool re-add)."),
        ("new", "Apply the branch bottom-up: read, own-creator guard, <code>judge_extension</code>, commit without the mempool, add the value."),
        ("new", "Run the consumer on the exact state at the tip."),
        ("new", "Restore: undo the branch, re-apply the active blocks; any failure is <code>RestoreFailed</code>, escalated to re-entry."),
    ]) + "<p class='note'>Spec (AC6) vs code: AC6 said derive + commit with no re-verification; the code reuses the switch walk's <code>judge_extension</code> (bit 6 skips signatures and evidence) &mdash; see the undecided panel.</p>"
    + "<h3>A5 &middot; The run's next obligation <small><a href='#c-branch-3'>record_run_obligation</a></small></h3>" + steps([
        ("new", "At each own run emission: <code>obligation_after(idx)</code> on the head's state, or the same inside a projection at <code>idx</code>."),
        ("new", "Store <code>(run_obligation, run_obligation_tip = idx)</code>; an admission refilling that slot clears both."),
        ("changed", "<code>run_step</code>: the byte is used only when the run tip is the recorded one, else wait (was: computed on the head's state)."),
    ])
)

# ------------------------------------------------------------------ essence
swim_cols = ["drop imminent", "build", "validate", "later"]
swim = [
    ("top creator", [("new", "#16 drops #0: SeedSource owed, the gate opens"), ("new", "the canonical set, cut at K_max"), ("old", "admitted as its own head"), ("mut", "trigger 2: Story 9.4")]),
    ("peers (Ready)", [("old", "&mdash;"), ("old", "&mdash;"), ("new", "zero key, presence, canonical set"), ("mut", "carry-forward: Story 9.5")]),
    ("joiner (FR3 pass)", [("old", "&mdash;"), ("old", "&mdash;"), ("new", "coverage at a+W, canonical from a+W"), ("old", "lock, Ready")]),
    ("own off-chain run", [("new", "the next obligation recorded"), ("new", "built on the branch, projected"), ("new", "a peer judges it on the switch replay"), ("old", "evidence, switch (Epic 6)")]),
]
fig1 = ('<div class="swim"><div class="sh"></div>' + "".join(f'<div class="sh">{c}</div>' for c in swim_cols)
        + "".join(f'<div class="sa">{a}</div>' + "".join(f'<div class="sc {c}">{t}</div>' for c, t in cells) for a, cells in swim)
        + "</div><p class='cap2'>Figure 1 &middot; the end-to-end flow FR50 trigger 1 takes part in. Accent: built in 9.3; plain: existing; "
          "dashed: later stories (no trigger-2 or carry-forward code exists yet).</p>")
SEEDS = [(0, 0), (1, 2), (2, 4), (3, 5), (4, 6), (5, 8), (6, 9)]
fig2 = ('<div class="cells">' + "".join(
    f'<div class="blk {"on" if n < 6 else "off"}" data-tip="seed source block #{s}; key ({s}, {n})"><b>node {n}</b><span>seed #{s}</span><em>{"listed" if n < 6 else "cut"}</em></div>'
    for n, s in SEEDS) + "</div><p class='cap2'>Figure 2 &middot; the core mechanism on <code>cut_world</code> (schnorr, <code>W = 16</code>, <code>block_size_limit = 418</code> B): "
    "<code>K_max = 6</code>, watermark 6, so <code>N_active = 7</code>. The replay at #16 (drops #0, node 0's seed source) lists the six smallest keys "
    "<code>[0,1,2,3,4,5]</code> with <code>max_node_id = 6</code>; node 6 (newest seed, #9) is cut &mdash; not mandatory, its source drops at #25. "
    "Under <code>bls-min-sig</code> the same world has <code>K_max = 2</code> and lists <code>[0, 1]</code>. Numbers printed by a probe test at <code>0aac8e5</code>.</p>")
essence = ("<p>Before 9.3 nobody made a balance block when a node's seed source was about to leave the window: the creation gate held every "
           "<code>SeedSource</code> obligation shut. Now the creator emits the <b>canonical</b> block &mdash; one function of the projection, so "
           "every honest creator lists the same nodes &mdash; every validator checks that form statelessly, a balance block stands exactly where "
           "one is owed, and a joiner refuses a segment that does not seed every node by <code>a + W</code>. An off-chain own run builds its "
           "replays on its own branch's state, projected in place.</p>" + fig1 + fig2)

# ------------------------------------------------------------------ worked examples
ex = ("<h3>E1 &middot; Each condition of the check kills one listing (<code>cut_world</code>, #16)</h3>" + table(
    ["listing", "count = 6?", "ascending?", "registered keys &le; last = 6?", "verdict"], [
        ["<code>[0,1,2,3,4,5]</code> canonical", "yes", "yes", "last (8,5): 6", "<span class='okc'>passes</span> (Ready, locked pass, fresh joiner)"],
        ["<code>[0,1,2,3,4]</code> short", "<b>no</b> (5)", "yes", "&mdash;", "<code>BalanceNotCanonical</code>"],
        ["<code>[0,1,2,3,4,6]</code> past the cut", "yes", "yes", "last (9,6): <b>7</b>", "<code>BalanceNotCanonical</code>"],
        ["<code>[1,2,3,4,5]</code> node 0 left out", "<b>no</b> (5)", "yes", "&mdash;", "<code>BalanceNotCanonical</code>"],
        ["<code>[1,1,2,3,4,5]</code> doubled", "yes", "<b>no</b>", "&mdash;", "<code>BalanceNotCanonical</code>"],
    ]) + "<p class='cap2'>From <code>a_non_canonical_listing_is_refused_in_ready_and_in_the_pass</code>. Since the check runs before the lock (DEC-542), a fresh joiner's first pass also drops a non-canonical #16 and ends Ready at #15.</p>"
    + "<h3>E2 &middot; Coverage at <code>a + W</code> (W6 join: <code>a = 97</code>, <code>a + W = 103</code>, ten nodes)</h3>" + table(
        ["the floor at #102 lists", "at #103 (drops #97 = a)", "pass verdict"], [
            ["nodes 0..=9", "every node seeded", "<span class='okc'>Ready</span>"],
            ["nodes 0..=9 without 5", "node 5 unseeded", "<code>SegmentUncovered</code>: head #107 deleted, #102..=#106 kept, no retry"],
            ["(no balance block)", "watermark 0, node 0 unseeded", "<code>SegmentUncovered</code>"],
        ]) + "<p class='cap2'>From <code>coverage_at_a_plus_w_refuses_an_uncovered_segment</code>. The floor #102 is <code>a + W &minus; 1</code>: trusted, it floor-seeds what it lists.</p>"
    + "<h3>E3 &middot; The check starts exactly at <code>a + W</code> (<code>joiner_world</code>, review P12)</h3>"
    + '<div class="cells">' + "".join(f'<div class="blk {c}"><b>{t}</b><span>{s}</span><em>{e}</em></div>' for c, t, s, e in [
        ("on", "#16", "the anchor a", "a"), ("on", "#17 .. #31", "W &minus; 1 blocks", "trusted below a + W"), ("ok", "#32", "drops #16: its balance replay", "a + W: checked"),
    ]) + "</div>" + table(["pass over", "#32 listing", "verdict"], [
        ["#16..=#32 (a = 16, <code>a + W = 32</code>)", "canonical", "<span class='okc'>Ok</span>"],
        ["#16..=#32", "reversed", "<code>BalanceNotCanonical</code>"],
        ["#17..=#32 (a = 17: #32 is <code>a + W &minus; 1</code>)", "reversed", "<span class='okc'>Ok</span> (trusted)"],
    ]) + "<p class='cap2'>From <code>the_canonical_check_starts_exactly_at_a_plus_w</code>; <code>W = 16</code>. Mutant M16 (<code>&gt;=</code> &rarr; <code>&gt;</code>) lets row 2 pass: killed.</p>"
    + """<h3>E4 &middot; The off-chain run's balance replay (<code>off_chain_balance_world</code>, schnorr)</h3>
<p>Node 6's registration sits at #9, so #25 drops node 6's seed source (cut from #16's replay): a balance replay is owed at #25 on <em>every</em> branch.
At <code>p = 24</code> the local node 1's deviation <code>d</code> loses to node 0's heavier <code>y</code>, whose run replay at #25 is the active head.</p>
<div class="cells"><div class="blk on"><b>#23</b><span>the fork</span><em>shared</em></div><div class="blk off"><b>y #24</b><span>node 0, active</span><em>undo 2</em></div>
<div class="blk off"><b>r_y #25</b><span>node 0's replay, the head</span><em>undo 1</em></div><div class="blk ok"><b>d #24</b><span>node 1, own</span><em>apply 3</em></div>
<div class="blk ok"><b>consumer</b><span>build #25 on d's branch</span><em>4</em></div><div class="blk on"><b>restore</b><span>undo d; re-apply y, r_y</span><em>5</em></div></div>
<p class="cap2">The canonical set on d's branch: node 6 (key (9,6)) first, then nodes 0..4 seeded at #16 &mdash; owners <code>[6,0,1,2,3,4]</code>; the entries differ from
<code>r_y</code>'s in the creators' credits. A peer admits the replay; the run's evidence later switches both to d's branch. From
<code>an_off_chain_runs_balance_replay_lists_its_own_branch</code>; the sibling-run variant (DEC-200) is <code>a_siblings_run_owes_its_own_branchs_balance_replay</code>.</p>"""
    + "<h3>E5 &middot; Why the slot-refill clear matters (review P1)</h3>" + table(["step", "slot 7", "recorded pair", "run_step"], [
        ["1. own run replay R admitted", "R", "(SeedSource, 7)", "tip R: SeedSource"],
        ["2. R deleted", "free", "(SeedSource, 7)", "no own tip: waits"],
        ["3. another block admitted into slot 7", "other", "before P1: (SeedSource, 7), stale", "a tip in slot 7 would use R's classification"],
        ["with P1", "other", "(None, NONE_REF)", "waits, as for any unrecorded tip"],
    ]) + "<p class='cap2'>From <code>a_refilled_slot_does_not_keep_the_classification</code> (mutant MP1 killed).</p>"
    + "<h3>E6 &middot; The paid joiner world (review RD1)</h3>" + table(["block", "mining_reward", "why"], [
        ["#2", "10", "<code>10 &middot; GETCHAININFO 1</code>: one node registered at #1"],
        ["#3 .. #47", "60", "six registered nodes after #2"],
        ["a side replay at #48 claiming 61", "&mdash;", "<code>MinedAmountMismatch</code> on the switch replay: deleted, the head kept"],
        ["a side replay at #48 claiming 60", "&mdash;", "the joiner switches"],
    ]) + "<p class='cap2'>From <code>a_window_anchored_joiner_serves_the_chain_info_reward_from_ready</code> on <code>joiner_world</code> (segment #24..=#47).</p>")

# ------------------------------------------------------------------ API, AC, findings
api = table(["item", "signature", "kind", "built here / deferred"], [
    ["<code>Blockchain::build_balance_replay_into</code>", "<code>(&amp;self, BlockHeader, &amp;mut Block) -&gt; Option&lt;()&gt;</code>", "crate-internal (<code>pub(super)</code>)", "trigger 1; trigger 2's set is Story 9.4's"],
    ["<code>Blockchain::balance_is_canonical</code>", "<code>(&amp;self, &amp;BalanceBlockPayloadView) -&gt; Result&lt;bool, ()&gt;</code>", "crate-internal", "built"],
    ["<code>Blockchain::branch_projection</code>", "<code>(&amp;mut self, u32, impl FnOnce(&amp;Self)) -&gt; Projected</code>", "crate-internal", "built (two consumers)"],
    ["<code>Blockchain::record_run_obligation</code>", "<code>(&amp;mut self, u32)</code>", "crate-internal", "built"],
    ["<code>Blockchain::judge_extension</code>", "<code>(&amp;mut self, &amp;BlockView, u32, head: u32, tail: u32, bool) -&gt; Extension</code>", "crate-internal, split out", "built"],
    ["<code>ValidationReason::{BalanceNotCanonical, SegmentUncovered}</code>", "enum variants", "<code>pub(crate)</code>, test-visible", "built"],
    ["<code>moonblokz_chain_types::BALANCE_HEADER_SIZE</code>", "<code>pub const usize = 8</code>", "<b>public</b> (chain-types)", "built"],
    ["the crate's public API (<code>lib.rs</code> re-exports)", "&mdash;", "unchanged", "&mdash;"],
])


def T(*names):
    return ", ".join(f"<code>{x}</code>" for x in names)


ac = table(["AC", "requires", "lives in", "tests"], [
    ["1", "the canonical generator", "<a href='#c-balance-3'>balance.rs</a>", T("the_replay_is_the_canonical_prefix_cut_at_k_max", "a_replay_whose_reward_overflows_is_refused", "a_replay_with_an_unkeyed_node_is_refused")],
    ["2", "the gate lifted for SeedSource; a replay before a fact block", "creation.rs, replay.rs, proposer.rs", T("a_due_balance_replay_goes_before_a_due_fact_block", "no_replay_is_made_at_the_sequence_ceiling", "a_made_balance_replay_is_not_pace_held")],
    ["3", "the canonical-set check", "step.rs, balance.rs", T("a_non_canonical_listing_is_refused_in_ready_and_in_the_pass", "a_reordered_or_duplicated_listing_is_refused", "the_window_anchored_pass_checks_the_set_from_a_plus_w", "the_canonical_check_starts_exactly_at_a_plus_w")],
    ["4", "the presence rule, trigger-1 half", "snake_chain.rs, forward.rs, acquisition.rs", T("a_balance_block_where_nothing_is_owed_is_refused", "a_balance_block_below_w_is_refused", "an_unowed_balance_block_is_refused_on_the_switch_replay")],
    ["5", "coverage at a+W", "acquisition.rs", T("coverage_at_a_plus_w_refuses_an_uncovered_segment")],
    ["6", "off-chain replays from the branch's own state", "branch.rs, replay.rs", T("an_off_chain_runs_balance_replay_lists_its_own_branch", "a_siblings_run_owes_its_own_branchs_balance_replay", "the_projection_restores_every_live_projection", "a_failed_restore_re_enters_collecting")],
    ["7", "the run's next obligation", "branch.rs, proposer.rs, admission.rs", T("no_root_projects_the_branch", "a_tip_the_classification_does_not_name_holds", "a_refilled_slot_does_not_keep_the_classification", "a_run_keeps_its_classification_off_the_active_chain_and_back")],
    ["8", "support: x balance iff y balance", "support.rs", T("a_sibling_without_the_owed_balance_replay_gets_no_support", "an_unowed_balance_sibling_gets_no_support")],
    ["9", "grace arming by a due balance replay", "grace.rs", T("a_silent_tops_balance_replay_is_made_by_rank_one", "an_unarmed_node_in_a_quiet_balance_run_makes_the_sibling")],
    ["10", "verification-only pins", "&mdash;", "existing tests moved past <code>W</code> (the touched-tests table)"],
    ["11", "one W+H joiner world (paid, RD1)", "tests/fixtures.rs", T("a_window_anchored_joiner_holds_the_genesis_anchored_state", "a_window_anchored_pass_judges_the_evidence_by_its_zones", "a_window_anchored_joiner_serves_the_chain_info_reward_from_ready")],
    ["12", "FR50-invalid fixtures repaired, not the code", "tests/*", "the touched-tests table"],
    ["13", "FR63 determinism", "&mdash;", T("an_off_chain_balance_run_is_deterministic")],
    ["14", "mutation run", "&mdash;", "28 / 28 killed (<code>story-9-3-mutation.log</code>)"],
    ["15", "gates and footprint", "&mdash;", "<a href='#review'>gates</a>; <a href='#fp'>footprint</a>"],
    ["16", "housekeeping docs", "node_info.rs, snake_chain.rs, mod.rs", "&mdash;"],
    ["17", "KB completion", "moonblokz-info", "KB #131"],
    ["DEC-541", "an all-zero key is malformed", "staged_validation.rs, evidence.rs", T("tier1_rejects_a_balance_entry_with_an_all_zero_key", "a_balance_entry_with_an_all_zero_key_is_refused_at_intake")],
])
FINDINGS = [
    ("decision", "RD1", "two joiner worlds where AC11 asked for one", "decided (b): one paid <code>joiner_world</code>; <code>paid_world</code> removed"),
    ("patch", "P1", "the recorded run tip names a reusable slot", "fixed: cleared on slot refill (MP1)"),
    ("patch", "P2", "the projection-count doc", "fixed"),
    ("patch", "P3&ndash;P7", "KB: FR50, the OM row, register amendments, provenance, DEC-538's lifecycle", "fixed (KB <code>654ea29</code>)"),
    ("patch", "P8&ndash;P10", "withdrawn reasoning in docs; the projection's <code>judge_extension</code> and bit 6", "fixed"),
    ("patch", "P11", "AC6/AC7: the sibling's balance replay untested", "fixed: new test"),
    ("patch", "P12", "the a+W boundary unprobed", "fixed: new test, M16"),
    ("patch", "P13", "the ceiling with SeedSource; a made replay not pace-held", "fixed"),
    ("patch", "P14", "the NONE_REF guard case; a conditional assertion", "fixed"),
    ("patch", "P15", "no mutants on the below-W branch and the K_max cut", "fixed: M17a, M17b killed"),
    ("decision", "after the page", "the canonical check's missing seed key was reported as <code>MissingBlock</code>", "decided: own local variant <code>MissingSeedKey</code> (<code>bf26e9e</code>), mutant M18 killed"),
]
review = ("<p>Blind Hunter (production diff only), Edge Case Hunter (diff + repository), Acceptance Auditor (diffs, story, KB); one suspicion verified "
          "separately (correct anyway: bit 6). 1 decision, 15 patches, 0 deferred, 22 dismissed &mdash; all resolved; one later decision from this page.</p>"
          + table(["severity", "id", "finding", "resolution"],
                  [[f'<span class="pill {"warnp" if k == "decision" else "okp"}">{k}</span>', i, t, r] for k, i, t, r in FINDINGS])
          + """<dl class="gates"><dt>gates</dt><dd><code>story-9-3-review.gates.log</code>: the run at <code>a049847</code> failed clippy on a split doc comment;
fixed in <code>3693588</code>; after the own-variant decision, at <code>bf26e9e</code>: fmt 0, per scheme clippy 0 and 991 passed / 1 ignored,
<code>bench_inputs</code> 1; chain-types 113 + 9; node-runtime 9, thumbv6m build 0; Miri <code>init_</code> 6.</dd><dt>mutation</dt><dd>28 / 28 killed:
M1&ndash;M15, MP1, M16, M17a, M17b, and M18 (the old <code>MissingBlock</code> mapping).</dd></dl>""")

# ------------------------------------------------------------------ files
file_secs, nav_files = [], []
for fk in cards_mod.FILES:
    cs = [c for c in cards_mod.CARDS if c["file"] == fk]
    us = UNITS[fk]
    plus = sum(1 for u in us for sg, _, _ in u["rows"] if sg == "+")
    minus = sum(1 for u in us for sg, _, _ in u["rows"] if sg == "-")
    short = fk.split(":", 1)[1].split("/")[-1].replace(".rs", "")
    pre = fk.split(":")[0]
    fid = f"f-{pre}-{short}"
    cid = short if pre == "bc" else f"ct-{short}"
    body = "".join(card_html(c, f"c-{cid}-{k}") for k, c in enumerate(cs))
    repo = "chain-types " if pre == "ct" else ""
    file_secs.append(f'<section id="{fid}" class="file"><h3><code>{repo}{fk.split(":", 1)[1]}</code> '
                     f'<span class="pill add">+{plus}</span><span class="pill del">&minus;{minus}</span></h3>'
                     f'<p class="role">{cards_mod.FILES[fk]}</p>{body}</section>')
    nav_files.append((fid, f"{repo}{short}.rs"))
left = [(k, [u["name"] for u in us if id(u) not in used]) for k, us in UNITS.items()]
assert not [x for x in left if x[1]], left
assert set(UNITS) == set(cards_mod.FILES), set(UNITS) ^ set(cards_mod.FILES)

# ------------------------------------------------------------------ tests
tests, f, docbuf, pend, touched, cur = [], None, [], None, set(), None
for line in git(bc_repo, "diff", "-W", "--no-color", "5bf4945..bf26e9e", "--", "src/").split("\n"):
    if line.startswith("diff --git"):
        f, docbuf, cur = line.split(" b/")[-1], [], None
        continue
    if line.startswith(("@@", "+++", "---", "index ")):
        docbuf = []
        continue
    sg, tx = (line[:1], line[1:]) if line else (" ", "")
    t = tx.strip()
    m = re.match(r"(?:pub(?:\(.*?\))?\s+)?fn\s+(\w+)", t)
    if m:
        cur = (f, m.group(1))
    if cur and sg in "+-":
        touched.add(cur)
    if t.startswith("///"):
        if sg != "-":
            docbuf.append(t[3:].strip())
        continue
    if t.startswith("#[test]"):
        pend = sg
        continue
    if m and pend:
        tests.append({"file": f, "name": m.group(1), "new": sg == "+", "doc": " ".join(docbuf)})
    if t and not t.startswith("#["):
        pend, docbuf = None, []
tests = [x for x in tests if x["new"] or (x["file"], x["name"]) in touched]


def first_sentence(d):
    d = re.sub(r"\[`([^`]+)`\]", r"\1", d)
    m = re.match(r"(.+?\.)(\s+[A-Z(`\[]|$)", d)
    s = (m.group(1) if m else d)
    if len(s) > 300:
        s = s[:297].rsplit(" ", 1)[0] + " ..."
    return re.sub(r"`([^`]+)`", r"<code>\1</code>", E(s, quote=False))


def ac_of(d):
    m = re.match(r"((?:AC\d+)(?:\s*/\s*AC\d+)*|DEC-\d+|Story 9\.3 review P\d+|Deferred-work \d+)", d)
    return m.group(1) if m else "&mdash;"


def strip_tag(d):
    return re.sub(r"^[^\u2014]{0,200}?\u2014\s*", "", d, count=1)


new_t = [x for x in tests if x["new"]]
old_t = [x for x in tests if not x["new"]]
tests_html = (f"<p class='note'>{len(new_t)} new tests, each with what it asserts (the first sentence of its doc) and the criterion it covers; "
              f"{len(old_t)} existing tests touched below.</p>"
              + table(["test", "file", "asserts", "covers"], [
                  [f"<code>{x['name']}</code>", x["file"].split("/")[-1], first_sentence(strip_tag(x["doc"])), ac_of(x["doc"])] for x in new_t])
              + f"<details><summary>{len(old_t)} existing tests touched: fixture repairs (AC12), pins moved past <code>W</code> (AC10), doc rewording. "
                "The criterion shown is the test's own story's.</summary>"
              + table(["test", "file", "its own criterion"], [[f"<code>{x['name']}</code>", x["file"].split("/")[-1], first_sentence(x["doc"])] for x in old_t])
              + "</details>")

kb = ("<p>KB #131 (<code>story-9-3-completion</code>): <code>bc19428</code> &mdash; register rows DEC-537..DEC-542, status cells, PRD FR3 / FR9 / FR50, "
      "provenance, the FR index, the operating model; <code>654ea29</code> &mdash; review P3&ndash;P7. <code>operating-model-built-check.py</code> 0, "
      "<code>terminology-check.py</code> 0.</p>")
CHECKS = [
    "The canonical order key is <code>(seed sequence, id)</code> on both sides, generator and check &mdash; one <code>seed_key</code>.",
    "The check runs on the pre-state, before the commit moves seeds.",
    "<code>a + W</code> is inclusive in the pass (E3).",
    "<code>branch_projection</code> restores exactly what it moved, including after a partial forward pass.",
    "The slot-refill clear sits at the only production insertion point.",
    "Support's biconditional reads <code>y</code> from the active chain at <code>p</code>.",
    "The two undecided items: <code>None</code> &rArr; wait, and the withheld block after a failed restore.",
    "Footprint: +8 B static RAM (schnorr), stack peaks unchanged or lower.",
]
checklist = "<ul class='check'>" + "".join(f"<li><label><input type='checkbox'> <span>{c}</span></label></li>" for c in CHECKS) + "</ul>"

# ------------------------------------------------------------------ page
CSS = r"""
:root{--bg:#eaeef4;--surface:#ffffff;--surface2:#f4f6fa;--ink:#1a2130;--muted:#5b6676;--faint:#8a94a4;--border:#d9dfe9;
--accent:#4a5fd6;--accent-soft:#e7eafb;--add-bg:#e4f5ea;--add-edge:#1f9350;--add-ink:#1f9350;--del-bg:#fdeaea;--del-edge:#d64545;--del-ink:#d64545;
--warn:#b7791f;--risk:#c23b3b;--ok:#1f9350;--warn-soft:#fbf1df;--risk-soft:#fbe7e7;--ok-soft:#e4f5ea;
--ui:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;--mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace}
@media (prefers-color-scheme:dark){:root{--bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;--faint:#6b7686;--border:#27303c;
--accent:#8496ff;--accent-soft:#1e2740;--add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;--del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;
--warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a;--warn-soft:#2b2414;--risk-soft:#2a1618;--ok-soft:#12261a}}
:root[data-theme="dark"]{--bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;--faint:#6b7686;--border:#27303c;
--accent:#8496ff;--accent-soft:#1e2740;--add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;--del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;
--warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a;--warn-soft:#2b2414;--risk-soft:#2a1618;--ok-soft:#12261a}
:root[data-theme="light"]{--bg:#eaeef4;--surface:#ffffff;--surface2:#f4f6fa;--ink:#1a2130;--muted:#5b6676;--faint:#8a94a4;--border:#d9dfe9;
--accent:#4a5fd6;--accent-soft:#e7eafb;--add-bg:#e4f5ea;--add-edge:#1f9350;--add-ink:#1f9350;--del-bg:#fdeaea;--del-edge:#d64545;--del-ink:#d64545;
--warn:#b7791f;--risk:#c23b3b;--ok:#1f9350;--warn-soft:#fbf1df;--risk-soft:#fbe7e7;--ok-soft:#e4f5ea}
*{box-sizing:border-box}html{scroll-behavior:smooth}@media (prefers-reduced-motion:reduce){html{scroll-behavior:auto}}
body{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 var(--ui);display:flex}
nav{position:sticky;top:0;height:100vh;overflow-y:auto;width:240px;flex:none;padding:18px 12px;border-right:1px solid var(--border);background:var(--surface)}
nav .nh{font-weight:700;font-size:13px;margin:0 0 8px 6px}nav .ng{font-size:10.5px;text-transform:uppercase;letter-spacing:.08em;color:var(--faint);margin:14px 6px 4px}
nav a{display:block;padding:3px 8px;border-radius:6px;color:var(--muted);text-decoration:none;font-size:12.5px}
nav a:hover{background:var(--surface2)}nav a.active{background:var(--accent-soft);color:var(--accent);font-weight:600}
nav button{margin:4px 6px 10px;font:12px var(--ui);padding:4px 10px;border:1px solid var(--border);border-radius:6px;background:var(--surface2);color:var(--ink);cursor:pointer}
main{flex:1;min-width:0;padding:26px 34px 80px;max-width:1240px}
section{background:var(--surface);border:1px solid var(--border);border-radius:12px;padding:20px 24px;margin:0 0 20px;box-shadow:0 1px 2px rgba(0,0,0,.04)}
h1{font-size:23px;line-height:1.3;margin:4px 0 12px}h2{font-size:18px;margin:0 0 12px}h3{font-size:15px;margin:20px 0 8px}h4{font-size:14px;margin:4px 0 6px}
h3 small{font-weight:400;font-size:12px;margin-left:8px}a{color:var(--accent)}
.eyebrow,.kicker{text-transform:uppercase;letter-spacing:.09em;font-size:11px;color:var(--faint);font-weight:600}
.note,.cap2,.role{color:var(--muted);font-size:12.5px}.cap2{margin:6px 0 14px}
code{font-family:var(--mono);font-size:12.3px;background:var(--surface2);padding:0 4px;border-radius:4px}
.chips{display:flex;flex-wrap:wrap;gap:6px;margin:0 0 12px}.chip{background:var(--surface2);border:1px solid var(--border);border-radius:999px;padding:2px 10px;font-size:12px}
.okc{color:var(--ok)}.delc{color:var(--del-ink)}
.lines .bar{display:flex;height:12px;border-radius:6px;overflow:hidden;border:1px solid var(--border)}.seg{display:block;height:100%}
.s1{background:var(--accent)}.s2{background:var(--warn)}.s3{background:var(--faint)}.s4{background:var(--border)}
.legend{display:flex;flex-wrap:wrap;gap:14px;font-size:12px;color:var(--muted);margin:6px 0}.legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:5px;vertical-align:-1px}
.callout{display:flex;gap:10px;border:1px solid var(--border);border-left:4px solid var(--accent);background:var(--accent-soft);border-radius:8px;padding:9px 12px;margin:10px 0;font-size:13px}
.callout.warn{border-left-color:var(--warn);background:var(--warn-soft)}.callout.risk{border-left-color:var(--risk);background:var(--risk-soft)}
.callout .sym{font-weight:700;color:var(--accent);min-width:12px}.callout.warn .sym{color:var(--warn)}.callout.risk .sym{color:var(--risk)}
.tw{overflow-x:auto;margin:6px 0}table{border-collapse:collapse;width:100%;font-size:12.8px}
th{position:sticky;top:0;background:var(--surface2);text-align:left;font-weight:600;color:var(--muted);font-size:11.5px;text-transform:uppercase;letter-spacing:.04em}
th,td{border-bottom:1px solid var(--border);padding:6px 8px;vertical-align:top}table.num td:not(:first-child){text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.grow{color:var(--warn);font-weight:600}.shrink{color:var(--ok);font-weight:600}.same{color:var(--faint)}
table.fp th.grp{text-align:center;border-left:1px solid var(--border)}table.fp td:nth-child(3n+2),table.fp th:nth-child(3n+2){border-left:1px solid var(--border)}table.fp th{position:static}
.glance{display:flex;flex-direction:column;gap:10px}.lane{display:grid;grid-template-columns:170px 1fr;gap:4px 12px;border:1px solid var(--border);border-radius:10px;padding:10px;background:var(--surface2)}
.lh b{display:block;font-size:13px}.lh small{color:var(--faint);font-size:11px}.lb{display:flex;align-items:center;flex-wrap:wrap;gap:4px}
.lo{grid-column:2;display:flex;gap:6px;flex-wrap:wrap}
.gb{border:1px solid var(--border);background:var(--surface);border-radius:8px;padding:5px 9px;font-size:12.3px;cursor:help;max-width:200px}
.gb small{display:block;color:var(--faint);font-size:10.5px}.gb.new{border:1.5px solid var(--accent);background:var(--accent-soft)}
.gb.dec{border:1.5px dashed var(--accent);background:var(--accent-soft);font-weight:600}.gb.old{color:var(--muted)}
.ga{display:flex;flex-direction:column;align-items:center;color:var(--faint);font-size:15px;line-height:1}.ga i{font-size:10px;font-style:normal}
.out{font-size:11.5px;border-radius:999px;padding:1px 9px;border:1px solid var(--border)}.out.ok{color:var(--ok);background:var(--ok-soft)}
.out.bad{color:var(--risk);background:var(--risk-soft)}.out.loc{color:var(--warn);background:var(--warn-soft)}
.gkey{display:flex;flex-wrap:wrap;gap:12px;font-size:11.5px;color:var(--muted);margin-top:8px;align-items:center}
.k{display:inline-block;width:14px;height:10px;border-radius:3px;margin-right:4px;vertical-align:-1px;border:1px solid var(--border)}
.k.new{border:1.5px solid var(--accent);background:var(--accent-soft)}.k.dec{border:1.5px dashed var(--accent);background:var(--accent-soft)}.k.old{background:var(--surface)}
.ud{border:1px solid var(--border);border-left:4px solid var(--risk);border-radius:8px;padding:8px 12px;margin:8px 0;background:var(--surface2)}
.ud.half{border-left-color:var(--warn)}.ud.dec{border-left-color:var(--ok)}.udh{display:flex;justify-content:space-between;gap:10px}
.badge{font-size:11px;white-space:nowrap;color:var(--muted)}.ud dl{display:grid;grid-template-columns:110px 1fr;gap:2px 10px;margin:6px 0 0;font-size:12.5px}
.ud dt{color:var(--faint)}.ud dd{margin:0}
.steps{padding-left:0;list-style:none;counter-reset:s}.steps li{counter-increment:s;position:relative;padding:4px 0 4px 112px;font-size:13px;border-bottom:1px dashed var(--border)}
.steps li::before{content:counter(s) ".";position:absolute;left:0;color:var(--faint)}
.mk{position:absolute;left:22px;top:6px;font-size:10px;text-transform:uppercase;letter-spacing:.05em;border-radius:4px;padding:0 5px}
li.new .mk{background:var(--accent-soft);color:var(--accent)}li.changed .mk{background:var(--warn-soft);color:var(--warn)}li.unchanged .mk{background:var(--surface2);color:var(--faint)}
.swim{display:grid;grid-template-columns:150px repeat(4,1fr);gap:4px;margin:8px 0}.sh{font-size:11px;text-transform:uppercase;color:var(--faint);letter-spacing:.05em}
.sa{font-weight:600;font-size:12.5px;align-self:center}.sc{border:1px solid var(--border);border-radius:6px;padding:5px 8px;font-size:12px}
.sc.new{border:1.5px solid var(--accent);background:var(--accent-soft)}.sc.mut{color:var(--faint);border-style:dashed}.sc.old{color:var(--muted)}
.cells{display:flex;flex-wrap:wrap;gap:6px;margin:8px 0}.blk{border:1px solid var(--border);border-radius:8px;padding:6px 10px;min-width:96px;background:var(--surface2)}
.blk b{display:block;font-size:12.5px}.blk span{display:block;font-size:11.5px;color:var(--muted)}.blk em{font-style:normal;font-size:11px;color:var(--faint)}
.blk.on{border:1.5px solid var(--accent);background:var(--accent-soft)}.blk.off{opacity:.65;border-style:dashed}.blk.ok{border:1.5px solid var(--ok);background:var(--ok-soft)}
.blk[data-tip]{cursor:help}
.pill{display:inline-block;font-size:11px;border-radius:999px;padding:0 8px;margin-right:4px;border:1px solid var(--border)}
.pill.add{color:var(--add-ink);background:var(--add-bg);border-color:var(--add-edge)}.pill.mod{color:var(--warn);background:var(--warn-soft)}
.pill.del{color:var(--del-ink);background:var(--del-bg);border-color:var(--del-edge)}.pill.tag{background:var(--surface2);color:var(--muted)}.pill.tag[data-tip]{cursor:help}
.pill.okp{color:var(--ok);background:var(--ok-soft)}.pill.warnp{color:var(--warn);background:var(--warn-soft)}
.file h3{margin-top:0}.card{border:1px solid var(--border);border-radius:10px;margin:14px 0;overflow:hidden;background:var(--surface)}
.card>.kicker,.card>h4,.card>.tags,.card>.expl,.card>.callout{margin-left:14px;margin-right:14px}.card>.kicker{margin-top:10px}
.expl p{margin:4px 0;font-size:13px}.notes{margin:4px 0 8px;padding-left:18px;font-size:12.5px;color:var(--muted)}
.cap{font-family:var(--mono);font-size:11px;color:var(--faint);padding:5px 14px;border-top:1px solid var(--border);background:var(--surface2);margin-top:8px}
.code{overflow-x:auto;background:var(--surface);padding:4px 0;border-top:1px solid var(--border)}
.cl{font-family:var(--mono);font-size:12.5px;line-height:1.62;white-space:pre;padding:0 16px 0 34px;position:relative;border-left:3px solid transparent}
.cl::before{position:absolute;left:12px;color:var(--faint)}.cl.ctx::before{content:" "}
.cl.add{background:var(--add-bg);border-left-color:var(--add-edge)}.cl.add::before{content:"+";color:var(--add-ink);font-weight:700}
.cl.del{background:var(--del-bg);border-left-color:var(--del-edge)}.cl.del::before{content:"\2212";color:var(--del-ink);font-weight:700}
.cl.el{color:var(--faint);font-style:italic}.cl.el::before{content:"\22EF"}
.cl[data-tip]{cursor:help}.cl[data-tip]::after{content:"\25CF";position:absolute;right:12px;color:var(--accent);font-size:8px;opacity:.6}
#tip{position:fixed;z-index:9;max-width:420px;background:var(--ink);color:var(--bg);font:12px/1.45 var(--ui);padding:6px 9px;border-radius:6px;pointer-events:none;display:none}
details summary{cursor:pointer;color:var(--muted);font-size:12.5px;margin:8px 0}
.check{list-style:none;padding:0}.check li{padding:4px 0}.check .done span{text-decoration:line-through;color:var(--faint)}
dl.gates{display:grid;grid-template-columns:90px 1fr;gap:4px 10px;font-size:12.5px}dl.gates dt{color:var(--faint)}dl.gates dd{margin:0}
"""
JS = r"""
(function(){
var tip=document.getElementById('tip');
document.addEventListener('mouseover',function(e){var t=e.target.closest('[data-tip]');if(!t){tip.style.display='none';return;}
tip.textContent=t.getAttribute('data-tip');tip.style.display='block';});
document.addEventListener('mousemove',function(e){if(tip.style.display!=='block')return;var w=tip.offsetWidth,h=tip.offsetHeight;
var x=e.clientX+14,y=e.clientY+16;if(x+w>innerWidth-8)x=e.clientX-w-14;if(y+h>innerHeight-8)y=e.clientY-h-16;tip.style.left=x+'px';tip.style.top=y+'px';});
document.addEventListener('mouseout',function(e){var r=e.relatedTarget;if(!r||!r.closest||!r.closest('[data-tip]'))tip.style.display='none';});
var links={};document.querySelectorAll('nav a[href^="#"]').forEach(function(a){links[a.getAttribute('href').slice(1)]=a;});
var io=new IntersectionObserver(function(es){es.forEach(function(en){if(en.isIntersecting&&links[en.target.id]){
Object.keys(links).forEach(function(k){links[k].classList.remove('active');});links[en.target.id].classList.add('active');}});},{rootMargin:'0px 0px -70% 0px'});
document.querySelectorAll('section[id]').forEach(function(s){io.observe(s);});
document.querySelectorAll('.check input').forEach(function(c){c.addEventListener('change',function(){c.parentNode.classList.toggle('done',c.checked);});});
var root=document.documentElement;document.getElementById('theme').addEventListener('click',function(){
var cur=root.getAttribute('data-theme');var dark=cur==='dark'||(!cur&&matchMedia('(prefers-color-scheme: dark)').matches);
root.setAttribute('data-theme',dark?'light':'dark');});
})();
"""
assert all(ord(c) < 128 for c in CSS + JS)

SECTIONS = [
    ("top", "Overview", header, False),
    ("fp", "Node footprint", footprint, True),
    ("glance", "At a glance", glance, True),
    ("undecided", "Algorithmic changes nobody decided", undecided, True),
    ("algos", "Implemented algorithms", algos, True),
    ("essence", "The essence", essence, True),
    ("api", "API surface", api, True),
    ("ac", "Acceptance criteria &harr; code &harr; tests", ac, True),
    ("review", "Code-review findings, gates, mutation", review, True),
    ("examples", "Worked examples", ex, True),
]
body = "".join(sec(i, t, b) if titled else f'<section id="{i}">{b}</section>' for i, t, b, titled in SECTIONS)
body += "".join(file_secs)
body += sec("tests", "Tests", tests_html) + sec("kb", "Knowledge base", kb) + sec("check", "Reviewer checklist", checklist)
nav = ('<nav><div class="nh">Story 9.3 review</div><button id="theme" type="button">toggle theme</button>'
       + "".join(f'<a href="#{i}">{t}</a>' for i, t, _, _ in SECTIONS)
       + '<div class="ng">Files</div>' + "".join(f'<a href="#{i}">{t}</a>' for i, t in nav_files)
       + '<div class="ng">End</div><a href="#tests">Tests</a><a href="#kb">Knowledge base</a><a href="#check">Reviewer checklist</a></nav>')
page = (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>Story 9.3 review</title><style>{CSS}</style></head><body>{nav}<main>{body}</main><div id="tip"></div>'
        f'<script>{JS}</script></body></html>')
page = "".join(c if ord(c) < 128 else f"&#x{ord(c):X};" for c in page)
(ROOT / "story-9-3-review.html").write_text(page, encoding="ascii")
print(len(page), "bytes;", sum(len(v) for v in UNITS.values()), "units;", len(cards_mod.CARDS), "cards;", len(new_t), "new tests,", len(old_t), "touched")

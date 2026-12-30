#!/usr/bin/env python3
"""Story 9.4 review companion page (moonblokz-info skills/story-review-html-companion.md).

Writes story-9-4-review.html in the workspace root. Code cards come from the
real diff (git diff -W), blockchain 9987aa9 (main) .. 1bf5bb1 (review head + follow-up);
card texts from story-9-4-review.cards.py; footprint from
_bmad-output/implementation-artifacts/story-9-4-footprint/review/
production-{before,after}-*.txt (footprint.py, same build path); worked-example
numbers from probe tests at 1df3236 and the tests named in each caption.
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
    "bc": (ROOT / "moonblokz-blockchain", "9987aa9", "1bf5bb1"),
}
spec = importlib.util.spec_from_file_location("cards", ROOT / "story-9-4-review.cards.py")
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
BASE, HEAD = REPOS["bc"][1], REPOS["bc"][2]
prod_stat = git(bc_repo, "diff", "--shortstat", f"{BASE}..{HEAD}", "--", "src/", ":!src/api/tests")
all_stat = git(bc_repo, "diff", "--shortstat", f"{BASE}..{HEAD}", "--", "src/")


def nums(stat):
    f = int(re.search(r"(\d+) files? changed", stat).group(1))
    a = int((re.search(r"(\d+) insertion", stat) or [0, 0])[1])
    d = int((re.search(r"(\d+) deletion", stat) or [0, 0])[1])
    return f, a, d


pf, pa, pd = nums(prod_stat)
af, aa, ad = nums(all_stat)
AWK = r'''/^diff --git/{intest=0; if($0 ~ /\/tests\//) intest=1} /mod tests/{intest=1} /^@@/{next}
/^\+/&&!/^\+\+\+/{tot++; if(intest){tests++;next}
 if($0~/^\+[[:space:]]*(\/\/\/|\/\/!)/)doc++; else if($0~/^\+[[:space:]]*\/\//)c++;
 else if($0~/^\+[[:space:]]*$/)b++; else if($0~/^\+[[:space:]]*#\[/)a++; else code++}
END{printf "%d %d %d %d %d",tot,code,doc,tests,c+b+a}'''
raw = git(bc_repo, "diff", f"{BASE}..{HEAD}", "--", "src/")
tot, logic, doc, tst, other = map(int, subprocess.run(["awk", AWK], input=raw, capture_output=True, text=True).stdout.split())


def test_count(ref):
    return sum(int(x.rsplit(":", 1)[1]) for x in git(bc_repo, "grep", "-c", "#\\[test\\]", ref, "--", "src").split())


tests_before, tests_after = test_count(BASE), test_count(HEAD)

# ------------------------------------------------------------------ header
bar = "".join(f'<span style="width:{100 * v / tot:.2f}%" class="seg {c}" data-tip="{l}: {v} lines"></span>'
              for v, c, l in [(logic, "s1", "production logic"), (doc, "s2", "doc-comments"),
                              (tst, "s3", "test code"), (other, "s4", "comments, blank lines, attributes")])
header = f"""
<div class="eyebrow">Story review companion &middot; moonblokz-blockchain &middot; 2026-12-21</div>
<h1>Story 9.4 &mdash; spacing-driven balance blocks: FR50 trigger 2, balance first, one balance kind</h1>
<div class="chips">
<span class="chip">blockchain <code>{BASE}..{HEAD}</code> (<code>main</code> &rarr; review head + follow-up)</span>
<span class="chip">production files <b>{pf}</b></span>
<span class="chip">src lines <b class="okc">+{aa}</b> / <b class="delc">&minus;{ad}</b> ({af} files)</span>
<span class="chip">tests <b>{tests_before} &rarr; {tests_after}</b> <code>#[test]</code>; 1007 pass / 1 ignored per scheme</span>
<span class="chip">clippy new warnings <b>0</b></span><span class="chip">new <code>unsafe</code> <b>0</b></span>
<span class="chip">public API unchanged; no new field, no new byte</span>
<span class="chip">mutants <b>14 / 14</b> killed (review) + M13 (follow-up)</span>
<span class="chip">KB <code>c48376c</code> &middot; PRs bc #70, KB #132, model #9 (draft)</span>
</div>
<div class="lines"><div class="bar">{bar}</div>
<div class="legend"><span><i class="s1"></i>production logic {logic}</span><span><i class="s2"></i>doc-comments {doc}</span>
<span><i class="s3"></i>test code {tst}</span><span><i class="s4"></i>comments / blank / attributes {other}</span></div>
<p class="note">Of the +{aa} added lines in <code>src/</code> only the production slice (logic and its doc-comments, +{pa} / &minus;{pd} in {pf} files)
is rendered as diffs below &mdash; most of it is the <code>SeedSource</code> &rarr; <code>Balance</code> rename; the new logic is two functions
(<code>spacing_due</code>, <code>with_spacing</code>), three call sites and the review's &ldquo;not judged&rdquo; result. The {tst} test lines are tabulated in <a href="#tests">Tests</a>.</p></div>
<div class="callout info"><span class="sym">i</span><div><b>Reading order that works.</b> The diagram (where trigger 2 is judged) &rarr;
the algorithmic choices nobody decided (where to look hardest) &rarr; the two algorithms &rarr; the essence figures (a chain strip on the real
test world) &rarr; worked examples &rarr; <code>balance.rs</code>, <code>window.rs</code>, <code>acquisition.rs</code> &rarr; the renames. The review is
resolved: RD1 decided (a) &rarr; DEC-545, P1&ndash;P17 applied, W1&ndash;W2 deferred (model abstractions). After the review the Project Lead asked about <code>tail_obligation</code>'s &ldquo;not judged = owes nothing&rdquo;: shown unreachable, then unified with the Ready extension's reading (follow-up <code>1bf5bb1</code>, the <a href='#c-window-1'>window.rs card</a>).</div></div>
"""

# ------------------------------------------------------------------ footprint
FP = ART / "story-9-4-footprint" / "review"
SCHEMES = ["schnorr", "bls-min-sig", "bls-min-pk"]
FPJ = {(k, sc): json.loads((FP / f"production-{k}-{sc}.txt").read_text()) for k in ("before", "after") for sc in SCHEMES}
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
        x, y = fn(FPJ[("before", sc)]), fn(FPJ[("after", sc)])
        dv = y - x
        cls = "grow" if dv > 0 else ("shrink" if dv < 0 else "same")
        r += [f"{x / 1024:.2f}", f"{y / 1024:.2f}", f'<span class="{cls}">{dv:+d} B</span>']
    fp_rows.append(r)
grp = "".join(f'<th colspan="3" class="grp">{sc}</th>' for sc in SCHEMES)
sub = "".join("<th>before KiB</th><th>after KiB</th><th>change</th>" for _ in SCHEMES)
fp_table = (f'<div class="tw"><table class="num fp"><thead><tr><th></th>{grp}</tr><tr><th></th>{sub}</tr></thead><tbody>'
            + "".join("<tr>" + "".join(f"<td>{c}</td>" for c in r) + "</tr>" for r in fp_rows) + "</tbody></table></div>")
footprint = fp_table + f"""
<p class="note">Measured, not estimated: <code>footprint.py --scheme S</code> builds the <code>moonblokz-node-rp2040</code> release firmware, which
links the blockchain, on both sides in the same build path (<code>main {BASE}</code> &rarr; <code>{HEAD}</code>; node-runtime <code>80ffc3b</code>).
RAM without stack = static RAM (<code>.data + .bss</code>) minus the Core 1 stack reservation; the stack rows are the deepest task poll and the
blockchain's measured worst case per API entry point. The code adds no field and no byte of RAM. <code>spacing_due</code>'s own frame is 96 B
(<code>push {{r4&ndash;r7, lr}}</code> 20 B + <code>sub sp, #76</code>, read from the node ELF's prologue) and lies on no deepest path &mdash; it would add &ge; 96 B there;
the +8 B on the entry points and on the <code>bls-min-sig</code> node peak (47&nbsp;400 &rarr; 47&nbsp;408 B) is a caller-side frame, the size of
<code>with_spacing</code>'s (<code>push {{r7, lr}}</code>). The review's change (DEC-545) cost +48 / +24 / +20 B flash over the dev-story build; the follow-up (<code>tail_obligation</code> always served) saved 8 B per scheme, nothing else moved (the review build's measurement is kept as <code>production-after-1df3236-*.txt</code>).</p>"""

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
    lane("Creator (Ready, on the head)", "schedule.rs &rarr; creation.rs &rarr; balance.rs &rarr; proposer.rs", [
        box("drop owes?", "obligation_after(head): the dropping block's classification (existing, 9.1-9.3)", "old", "existing"),
        arrow("nothing"),
        box("trigger 2?", "with_spacing -> spacing_due(head): s >= W, no run, not a clean slot, no balance block in the last expected + 1", "dec"),
        arrow("yes"),
        box("<code>next_obligation = Balance</code>", "settle_call records it at every head change (DEC-544: the same kind trigger 1 owes)", "new"),
        arrow(),
        box("balance block first", "create_own_block: replay before a due fact block (existing order; DEC-543: the fact block waits to s + 1)", "old", "existing"),
    ], [("ok", "canonical balance block, at once"), ("loc", "fact block at s + 1")]),
    lane("Peer (Ready, switch replay, branch projection)", "forward.rs &rarr; balance.rs &rarr; snake_chain.rs", [
        box("judge the drop (served)", "tail_judgement(dropped, served = true): always judged", "old", "existing"),
        arrow(),
        box("trigger 2 at <code>head</code>?", "with_spacing(head, obligation) on the state at the block being extended", "dec"),
        arrow(),
        box("binding", "tail_drop_binding: where Balance is owed only a balance block is valid (DEC-543)", "old", "existing table"),
        arrow("balance"),
        box("canonical?", "derive_block's balance arm: 9.3's canonical-set check (existing)", "old", "existing"),
    ], [("ok", "accepted"), ("bad", "transfer / fact block: TailDropUnpreserved"), ("loc", "spacing unreadable: local")]),
    lane("Joiner FR3 pass (s &ge; a + W)", "acquisition.rs &rarr; window.rs &rarr; balance.rs", [
        box("judge the drop", "tail_judgement(dropped, served = projection.complete): a window-anchored pass declines a computed fee", "old", "existing"),
        arrow(),
        box("judged?", "DEC-545 (code review RD1): a UTXO drop whose fee read declined returns None", "dec"),
        arrow("no"),
        box("trust both ways", "no binding, no trigger 2, run content unknown -- as below a + W", "new"),
        arrow("yes"),
        box("trigger 2 at the parent", "with_spacing(marked[i + 1], ...) on the pass's derived state (DS1: the same predicate as Ready)", "dec"),
    ], [("ok", "derives, Ready"), ("bad", "TailDropUnpreserved"), ("loc", "MissingBlock: local")]),
    lane("Consumers, unchanged", "grace.rs, support.rs, replay.rs", [
        box("grace arms on <code>Balance</code>", "replay_due_at_awaited: a due Balance or a balance opener (DEC-535, DEC-540)", "old", "rename only"),
        arrow(),
        box("support: x balance iff y balance", "evaluate_support (DEC-539): exact at a trigger-2 position", "old", "doc only"),
        arrow(),
        box("build the canonical set", "build_balance_replay_into (9.3)", "old", "rename only"),
    ], [("ok", "rank 1 makes it when the top is silent")]),
]) + """</div>
<div class="gkey"><span><i class="k new"></i>new or changed in 9.4</span><span><i class="k dec"></i>decision point (new)</span>
<span><i class="k old"></i>existing, unchanged</span><span class="out ok">outcome</span><span class="out bad">refused as evidence</span>
<span class="out loc">local failure / wait</span></div>
<p class="cap2">Where trigger 2 is judged: four runtime paths, grouped by where they run, left to right in call order. The new code is one predicate
and one wrapper; every consumer after it is 9.3's, reached through the renamed <code>Balance</code> kind. Hover a box for its function and rule.</p>"""

# ------------------------------------------------------------------ undecided
UD = [
    ("half", "An unjudged drop leaves the run-content obligation unknown",
     "&mdash; &rarr; in the pass, <code>run_obligated</code> stays <code>None</code> at a declined drop, so DEC-484's rule (inside a run only a replay or the evidence) is trusted at that position.",
     "written into DEC-545's register text by the implementation; RD1's ratification said &ldquo;trusted both ways&rdquo;, the run rule was not discussed",
     "<code>Some(false)</code> (refuse a non-replay there) or <code>Some(true)</code>",
     "an incomplete pass could admit a non-replay block inside a run at an unjudged position (or, the other way, refuse an honest carry-forward replay); Ready judges it exactly",
     "none (no run over an unjudged drop in any test)"),
    ("half", "The pass reads <code>N_active</code> from its own derived watermark",
     "&mdash; &rarr; <code>spacing_due</code> in the pass uses <code>max_known_node_id</code> as the pass has derived it up to the parent; Ready uses its own.",
     "DS1 argued the pass's derived state is exact from <code>a + W</code> (the walk and the run state); the watermark's exactness there is implied, not stated",
     "a stated proof (coverage at <code>a + W</code>, DEC-518, plus <code>max_node_id</code> = watermark, I-33) or a dedicated test",
     "a joiner and Ready disagree on <code>expected</code>: a valid chain refused, or an invalid one adopted",
     "<code>the_pass_agrees_on_every_trigger_2_position</code> (one world, <code>a = s &minus; W</code>)"),
    ("half", "&ldquo;Cannot compute the spacing&rdquo; is a local failure, and in the pass it is <code>MissingBlock</code>",
     "&mdash; &rarr; <code>spacing_due</code> answers <code>None</code> (no configuration, a walk block not in the table); the creator then owes nothing and makes nothing, Ready keeps the block Stored, the pass reports <code>MissingBlock</code>.",
     "the implementation, following the <code>TailUnreadable</code> arm right above it; argued unreachable (every block above the tail is retained)",
     "an own variant (9.3 rejected borrowing <code>MissingBlock</code> for a missing seed key and made <code>MissingSeedKey</code>); or &ldquo;false&rdquo; (rejected: it would release a binding)",
     "none reachable; if reached, the pass's <code>MissingBlock</code> recovery repairs links that are not broken",
     "none (unreachable)"),
    ("half", "A <code>K_max</code> of 0 answers &ldquo;not due&rdquo;", "&mdash; &rarr; a guard before the division.",
     "the implementation (a guard for an unreachable state, DEC-511); configuration check 20 keeps room for a twin fact block, more than one entry",
     "a local failure", "none reachable", "none (unreachable)"),
    ("half", "The forward site treats a served <code>None</code> as a local failure",
     "&mdash; &rarr; <code>let Ok((Some(obligation), unspent)) = ... else Extension::Local</code>.",
     "the implementation; unreachable: a served read does not decline. Since the follow-up <code>tail_obligation</code> reads it the same way",
     "a panic; or trust", "none reachable", "<code>a_served_custodian_fee_read_does_not_decline</code> pins the premise"),
    ("dec", "Only the balance block is valid at a trigger-2 position; a due fact block waits",
     "DEC-519: a valid fact block could stand there, fact first &rarr; balance first, fact block at <code>s + 1</code>.",
     "trigger 2 first (DEC-543, D1 (b), re-ruled by the Project Lead)", "", "accepted residual: the penalty is lost when two runs stand back to back (DEC-506)",
     "<code>only_the_balance_block_stands_at_a_trigger_2_position</code>, the switch-replay test, the creator test"),
    ("dec", "Trigger 2 is the <code>Balance</code> obligation, not a kind of its own",
     "<code>SeedSource</code> (trigger 1 only) &rarr; <code>Balance</code> for both; every consumer unchanged.", "one balance kind (DEC-544, D2 (b2))", "", "",
     "<code>trigger_2_follows_the_spacing_rule</code>; mutant M8"),
    ("dec", "The pass calls the shared predicate per step", "the story's local tracker (C3) &rarr; <code>with_spacing</code> at <code>marked[i + 1]</code>.",
     "dev-story decision DS1", "", "", "<code>the_pass_agrees_on_every_trigger_2_position</code>; mutant M9b"),
    ("dec", "<code>tail_obligation</code> is always served, and &ldquo;not judged&rdquo; there is a local failure",
     "review build: a <code>served</code> flag, &ldquo;not judged&rdquo; read as &ldquo;owes nothing&rdquo; (only a test passed <code>false</code>) &rarr; no flag, <code>Err(TailUnreadable)</code>.",
     "the Project Lead after the review (follow-up <code>1bf5bb1</code>): proven unreachable (the host declines an unregistered identifier or a wrong count "
     "before the source), then unified with the Ready extension's <code>Extension::Local</code>. Rejected: keep it documented (three readings of one state stay); "
     "an <code>Option</code> to each caller (the same decision three times, for an unreachable case)", "",
     "if a served read ever declined, the creator would record no obligation and make nothing, like the Ready peers &mdash; no divergence",
     "<code>a_served_custodian_fee_read_does_not_decline</code> (the host-arity mutant is killed); <code>ok_or</code> itself unreachable"),
    ("dec", "An unjudged drop is trusted both ways in the pass", "&ldquo;owes nothing&rdquo;, then trigger 2 &rarr; no binding, no trigger 2.",
     "code review RD1 (a) &rarr; DEC-545", "", "", "<code>an_unjudged_drop_at_a_trigger_2_position_is_trusted</code>; mutants M12, M12b"),
    ("dec", "The wrong kind at exactly <code>a + W</code> is not built as a test", "&mdash; &rarr; covered by construction (no valid node makes it).",
     "dev-story decision DS2", "", "", "the zone boundary is 9.3's test; mutant M9b"),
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
    "<h3>A1 &middot; FR50 trigger 2 at a position <small><a href='#c-balance-0'>spacing_due</a></small></h3>" + steps([
        ("new", "Read <code>W</code>, <code>H</code>, <code>block_size_limit</code> from the held configuration; none held &rArr; cannot compute (<code>None</code>)."),
        ("new", "<code>s</code> = the tip's sequence + 1. <code>s &lt; W</code> &rArr; not due (nothing drops)."),
        ("new", "A run open at the tip &rArr; not due. <code>s</code> a clean slot &rArr; not due."),
        ("new", "<code>K_max</code> = entries one balance block holds (9.3); 0 &rArr; not due (guard)."),
        ("new", "<code>N_active</code> = watermark + 1; <code>expected = &lceil;W / &lceil;N_active / K_max&rceil;&rceil;</code>. <code>expected &ge; W</code> &rArr; not due, no walk (dormant)."),
        ("new", "Walk <code>expected + 1</code> cached entries from the tip by <code>parent_ref</code>: a balance block &rArr; not due; an entry missing &rArr; <code>None</code>."),
        ("new", "Otherwise due."),
    ]) + table(["specification (DEC-519, as amended by DEC-543)", "code"], [
        ["(i) the position drops a block: <code>s &ge; W</code>", "step 2"],
        ["(ii) no mandatory replay due", "<code>with_spacing</code>: the drop's obligation wins (A2)"],
        ["(iii) <code>s</code> is not a clean slot", "step 3"],
        ["(iv) not inside a run", "step 3"],
        ["<s>(v) no twin fact block due</s> &mdash; dropped by DEC-543", "absent: the fact block waits"],
        ["<code>blocks_since &gt; expected</code>, a RAM search inside the window", "steps 5&ndash;6: <code>expected + 1 &le; W</code> entries"],
    ]) + "<p class='note'>Bounds: O(<code>expected + 1</code>) RAM reads, no storage read, no buffer; 96 B frame.</p>"
    + "<h3>A2 &middot; The obligation of a position <small><a href='#c-balance-1'>with_spacing</a></small></h3>" + steps([
        ("unchanged", "Classify the dropping block (chain-config, seed source, UTXO above the fee) &mdash; <code>obligation_after</code> / <code>tail_judgement</code>."),
        ("new", "The drop owes something &rArr; that obligation (trigger 2 waits, and holds again at the next position if the spacing still exceeds <code>expected</code>)."),
        ("new", "The drop owes nothing &rArr; <code>Balance</code> if A1 holds, else nothing; A1 unreadable &rArr; a local failure at the caller."),
    ])
    + "<h3>A3 &middot; The binding sites, in call order</h3>" + steps([
        ("changed", "Creator: at every head change <code>next_obligation = with_spacing(head, obligation_after(head))</code> &mdash; the gate, the replay-first order and the grace arming read it (unchanged)."),
        ("changed", "Ready / switch replay / branch projection (<code>judge_extension</code>): served judgement &rarr; <code>with_spacing(head, &hellip;)</code> &rarr; the binding table &rarr; the per-block step."),
        ("changed", "FR3 pass, where the drop lies in the segment: judgement with <code>served = complete</code>; <b>not judged</b> &rArr; trust (no binding, no trigger 2, DEC-545); judged &rArr; <code>with_spacing(marked[i + 1], &hellip;)</code> &rarr; the binding."),
        ("unchanged", "Below <code>a + W</code> in a window-anchored pass: nothing is judged (trusted, 9.3's zone)."),
    ])
    + "<h3>A4 &middot; The drop's judgement <small><a href='#c-window-0'>tail_judgement</a></small></h3>" + table(["dropping block", "fee read", "before", "after"], [
        ["chain-config / seed source", "&mdash;", "ChainConfig / Balance", "<code>Some(&hellip;)</code>, unchanged"],
        ["unspent output above the fee", "served", "Utxo", "<code>Some(Utxo)</code>"],
        ["every unspent output &le; the fee", "served", "None", "<code>Some(None)</code>"],
        ["UTXO, fee computed from chain-info", "<b>declined</b> (window-anchored pass)", "<b>None</b> &mdash; then trigger 2 could demand a balance block", "<b><code>None</code>: not judged</b>, trusted (DEC-545)"],
    ])
)

# ------------------------------------------------------------------ essence
swim_cols = ["s &minus; 1: the head", "s: the owed block", "s + 1", "later"]
swim = [
    ("top creator", [("new", "next_obligation = Balance (trigger 2)"), ("old", "canonical balance block, at once (9.3 builder)"), ("new", "the waiting fact block (DEC-543)"), ("mut", "carry-forward: Story 9.5")]),
    ("rank 1 (top silent)", [("old", "grace armed by the owed Balance"), ("old", "deviation-form balance block at its rank instant"), ("old", "&mdash;"), ("old", "&mdash;")]),
    ("peers (Ready)", [("old", "&mdash;"), ("new", "only a balance block valid; transfer / fact refused"), ("old", "fact block admitted"), ("old", "&mdash;")]),
    ("joiner (FR3 pass)", [("old", "&mdash;"), ("new", "same predicate at the parent; an unjudged drop trusted"), ("old", "&mdash;"), ("old", "lock, Ready")]),
]
fig1 = ('<div class="swim"><div class="sh"></div>' + "".join(f'<div class="sh">{c}</div>' for c in swim_cols)
        + "".join(f'<div class="sa">{a}</div>' + "".join(f'<div class="sc {c}">{t}</div>' for c, t in cells) for a, cells in swim)
        + "</div><p class='cap2'>Figure 1 &middot; the end-to-end flow at a trigger-2 position <code>s</code>. Accent: built or changed in 9.4; plain: "
          "existing (9.3's builder, the replay-first order, the grace arming, the support rule); dashed: a later story.</p>")
# Figure 2: the spacing world's chain strip, schnorr, printed by a probe at 1df3236.
STRIP = [  # (seq, kind, label, tip)
    (16, "b1", "balance", "trigger 1: drops #0, node 0's seed source (9.3)"),
    (17, "cfg", "config", "chain-config replay (drops #1)"),
] + [(n, "clean" if n % 4 == 3 else "tx", "slot" if n % 4 == 3 else "", f"transaction block; blocks since #16: {n - 16}" + ("; clean slot" if n % 4 == 3 else "")) for n in range(18, 24)] + [
    (24, "b2", "balance", "trigger 2 alone: drop owes nothing, blocks_since 7 > expected 6"),
] + [(n, "clean" if n % 4 == 3 else "tx", "slot" if n % 4 == 3 else "", f"blocks since #24: {n - 24}" + ("; clean slot" if n % 4 == 3 else "")) for n in range(25, 32)] + [
    (32, "both", "balance", "drops #16 (a seed source: trigger 1) AND blocks_since 7: one balance block serves both"),
    (33, "cfg", "config", "drops #17: chain-config replay"),
    (34, "tx", "", ""), (35, "clean", "slot", "clean slot"),
    (36, "b1", "balance", "trigger 1: drops #20, a seed source of some node"),
    (37, "tx", "", ""), (38, "tx", "", ""), (39, "clean", "slot", "clean slot"),
    (40, "b1", "balance", "trigger 1: drops #24 -- the trigger-2 block of #24 re-seeded the nodes it listed, so it is a seed source now"),
]
fig2 = ('<div class="strip">' + "".join(
    f'<div class="sq {k}" data-tip="#{n}: {E(t)}"><b>{n}</b><span>{l}</span></div>' for n, k, l, t in STRIP)
    + """</div><div class="gkey"><span><i class="k b2"></i>trigger 2</span><span><i class="k b1"></i>trigger 1</span>
<span><i class="k bb"></i>both at once</span><span><i class="k cf"></i>chain-config replay</span><span><i class="k cs"></i>clean slot</span></div>
<p class='cap2'>Figure 2 &middot; the core mechanism on <code>spacing_world</code> (schnorr, <code>W = 16</code>, <code>H = 8</code>, 9.3's cut limit: <code>K_max = 6</code>,
13 registered nodes, so <code>expected = &lceil;16 / &lceil;13 / 6&rceil;&rceil; = 6</code>). #16 is the latest balance block; the drops of #17&hellip;#23 owe nothing, so at #24
<code>blocks_since = 7 &gt; 6</code> and trigger 2 alone owes a balance block. Eight positions later the same spacing coincides with #16's own drop (trigger 1):
one block serves both. #40 shows a consequence of the rule, not a choice: the trigger-2 block re-seeds the nodes it lists, so W later its drop owes a
trigger-1 replay. Values printed by a probe test at <code>1df3236</code>; <code>bls-min-sig</code> (<code>K_max = 2</code>, 5 nodes) reaches its trigger-2 position at #30.</p>""")
essence = ("<p>Trigger 1 (9.3) makes a balance block when a node's seed source is about to leave the window. Trigger 2 adds the steady part of FR50: "
           "when <code>expected</code> positions have passed without any balance block, the next free position owes one, so the projection is re-listed "
           "at a pace set by how many blocks a full listing needs. It is computed from the chain alone, so creator, validator and joiner agree; where it "
           "holds, only the canonical balance block is valid and a due twin fact block waits one position (DEC-543); and it is the same <code>Balance</code> "
           "obligation trigger 1 owes, so 9.3's builder, binding, reward, arming and support rule apply as they are (DEC-544).</p>" + fig1 + fig2)

# ------------------------------------------------------------------ worked examples
ex = ("<h3>E1 &middot; How often trigger 2 fires: <code>expected</code> against <code>N_active</code> (<code>W = 16</code>)</h3>" + table(
    ["N_active (schnorr, K_max = 6)", "N_active (bls-min-sig, K_max = 2)", "listing needs", "expected", "trigger 2"], [
        ["1 &ndash; 6", "1 &ndash; 2", "1 block", "16", "dormant (no walk)"],
        ["7 &ndash; 12", "3 &ndash; 4", "2 blocks", "8", "after 9 positions without a balance block"],
        ["13 &ndash; 18", "5 &ndash; 6", "3", "6", "after 7 &mdash; <b>the spacing world</b>"],
        ["19 &ndash; 30", "7 &ndash; 10", "4 &ndash; 5", "4", "after 5"],
        ["31 &ndash; 42", "11 &ndash; 14", "6 &ndash; 7", "3", "after 4"],
        ["43 &ndash; 90", "15 &ndash; 30", "8 &ndash; 15", "2", "after 3"],
        ["91 +", "31 +", "16 +", "1", "every other position"],
    ]) + "<p class='cap2'>Printed by the probe (the formula is the oracle's, which <code>trigger_2_boundaries</code> pins against <code>spacing_due</code> for every watermark up to "
    "<code>16 &middot; K_max</code>). Only 16, 8, 6, 4, 3, 2 and 1 occur at <code>W = 16</code> &mdash; the sweep asserts exactly that set. The row above 16 nodes exists "
    "only with the watermark forced past <code>MAX_NODES</code>.</p>"
    + "<h3>E2 &middot; What is valid at <code>s = #24</code> (the twin <code>y</code> at #23 held)</h3>" + table(["block at #24", "Ready", "locked FR3 pass", "at #25"], [
        ["the top's transfer", "<code>Rejected(InvalidEvidence)</code>; the step passes, the binding refuses", "<code>TailDropUnpreserved</code> at #24", "&mdash;"],
        ["a valid twin fact block proving <code>y</code>", "<code>Rejected(InvalidEvidence)</code>", "<code>TailDropUnpreserved</code> at #24", "admitted after the balance block"],
        ["the canonical balance block (the top's)", "admitted; credits <code>mined_amount + replay_block_reward</code>", "derives", "&mdash;"],
        ["the canonical set short by its last entry", "<code>BalanceNotCanonical</code>", "<code>BalanceNotCanonical</code>", "&mdash;"],
    ]) + "<p class='cap2'>From <code>only_the_balance_block_stands_at_a_trigger_2_position</code> and <code>a_non_canonical_trigger_2_block_is_refused</code>; on the switch replay the same "
    "transfer and fact block, each heavier than a lower rank's balance deviation, are refused while the top's balance block wins the switch "
    "(<code>a_transfer_at_a_trigger_2_position_is_refused_on_the_switch_replay</code>).</p>"
    + "<h3>E3 &middot; The creator: balance first, then the fact block</h3>" + table(["tick", "the top's mempool", "made", "instant"], [
        ["1", "empty; holds the twin <code>y</code>", "the canonical balance block at #24", "<code>t_accept</code> of #23 (at once)"],
        ["2", "empty", "the twin fact block at #25", "its own creation instant (the pacing after the own block)"],
    ]) + "<p class='cap2'>From <code>the_top_makes_the_trigger_2_block_at_once_before_a_due_fact_block</code>; the same two-step sequence, bytes and <code>NextCall</code> "
    "values, repeats exactly on a second build (<code>the_trigger_2_creation_is_deterministic</code>, FR63).</p>"
    + "<h3>E4 &middot; An unjudged drop (code review RD1, DEC-545)</h3>"
    + '<div class="cells">' + "".join(f'<div class="blk {c}"><b>{t}</b><span>{s}</span><em>{e}</em></div>' for c, t, s, e in [
        ("on", "#8", "the top's mint: one UTXO output of 500", "s &minus; W"), ("off", "#9 .. #23", "the spacing world", "no balance block after #16"),
        ("ok", "#24 = s", "drops #8", "trigger 2 holds too"),
    ]) + "</div>" + table(["who", "custodian fee <code>10 &middot; GETCHAININFO 1</code>", "owed at #24", "a carry-forward at #24", "the balance block at #24"], [
        ["Ready (served)", "130 (13 nodes)", "<code>Utxo</code>: 500 &gt; 130", "<span class='okc'>admitted</span>", "<code>InvalidEvidence</code>"],
        ["joiner, segment #8..=#31 (<code>a + W = #24</code>)", "declined", "<b>not judged</b>", "<span class='okc'>trusted, head #31 adopted</span>", "&mdash;"],
        ["joiner, segment #1..=#24 topped by the balance block", "declined", "<b>not judged</b>", "&mdash;", "<span class='okc'>trusted, head #24 adopted</span>"],
        ["before the fix", "declined", "&ldquo;owes nothing&rdquo; &rarr; trigger 2 &rarr; <code>Balance</code>", "<span class='delc'>refused</span>", "admitted"],
    ]) + "<p class='cap2'>From <code>an_unjudged_drop_at_a_trigger_2_position_is_trusted</code> (schnorr; <code>bls-min-sig</code>: mint #14, <code>s = #30</code>, fee 50). Mutant M12 "
    "(the old reading) fails the carry-forward row; M12b (&ldquo;owes Utxo&rdquo;) fails the balance-block row. The carry-forward itself is built by hand here: its generator is Story 9.5's.</p>"
    + "<h3>E5 &middot; A real run closes trigger 2's window (<code>config_run_chain</code>)</h3>" + table(["head", "run", "position s", "clean slot", "trigger 2"], [
        ["#23 deviation <code>d</code>", "open (p = 23)", "#24", "no", "false: inside the run"],
        ["#24, #25 replays", "open", "#25, #26", "no", "false"],
        ["#26 replay", "open", "#27", "yes", "false"],
        ["#27 approval evidence", "closed", "#28", "no", "<b>true</b>"],
    ]) + "<p class='cap2'>From <code>trigger_2_waits_for_the_approval_evidence</code>, with the watermark forced to <code>16 &middot; K_max &minus; 1</code> around each check so "
    "<code>expected = 1</code> and the latest balance block (#16) is long past it: only the run decides. Mutant M5 (the run test removed) is killed here.</p>"
    + "<h3>E6 &middot; The joiner agrees at <code>a + W</code></h3>" + table(["segment", "judged from", "verdict"], [
        ["#0..=#31, genesis-anchored, locked", "every position", "derives (the trigger-2 position #24 inside it, asserted)"],
        ["#8..=#31 (<code>a = s &minus; W</code>)", "#24 = <code>a + W</code>", "Ready, the same head #31"],
        ["#1..=#24 with the top's transfer at #24", "#17", "the transfer refused, never adopted"],
    ]) + "<p class='cap2'>From <code>the_pass_agrees_on_every_trigger_2_position</code> (mutant M9b, the pass site removed, is killed here and by E4).</p>")

# ------------------------------------------------------------------ API, AC, findings
api = table(["item", "signature", "kind", "built here / deferred"], [
    ["<code>Blockchain::spacing_due</code>", "<code>(&amp;self, tip: u32) -&gt; Option&lt;bool&gt;</code>", "crate-internal (<code>pub(super)</code>), <code>#[inline(never)]</code>", "built"],
    ["<code>Blockchain::with_spacing</code>", "<code>(&amp;self, tip: u32, TailObligation) -&gt; Option&lt;TailObligation&gt;</code>", "crate-internal", "built"],
    ["<code>Blockchain::tail_judgement</code>", "<code>-&gt; Result&lt;(Option&lt;TailObligation&gt;, u128), TailUnreadable&gt;</code>", "crate-internal, <b>changed</b>", "the &ldquo;not judged&rdquo; result (DEC-545)"],
    ["<code>Blockchain::tail_obligation</code>", "<code>(&amp;self, dropped: u32) -&gt; Result&lt;TailObligation, TailUnreadable&gt;</code> (was <code>, served: bool</code>)", "crate-internal, <b>changed</b>", "always served; not judged = <code>Err</code> (follow-up)"],
    ["<code>TailObligation::Balance</code>", "was <code>SeedSource</code>", "<code>pub(crate)</code>, renamed", "both triggers"],
    ["the crate's public API (<code>lib.rs</code> re-exports)", "&mdash;", "unchanged", "&mdash;"],
])


def T(*names):
    return ", ".join(f"<code>{x}</code>" for x in names)


ac = table(["AC", "requires", "lives in", "tests"], [
    ["1", "the trigger-2 predicate", "<a href='#c-balance-0'>balance.rs</a>", T("trigger_2_boundaries", "a_dormant_spacing_walks_no_block", "trigger_2_waits_for_the_approval_evidence")],
    ["2", "one <code>Balance</code> kind; the wrapper at every site", "balance.rs, snake_chain.rs, creation.rs, forward.rs, acquisition.rs", T("trigger_2_follows_the_spacing_rule")],
    ["3", "only the balance block valid where trigger 2 holds", "the binding sites", T("only_the_balance_block_stands_at_a_trigger_2_position", "a_transfer_at_a_trigger_2_position_is_refused_on_the_switch_replay", "a_non_canonical_trigger_2_block_is_refused")],
    ["4", "the creator: at once, balance before the fact block", "creation.rs (consumers unchanged)", T("the_top_makes_the_trigger_2_block_at_once_before_a_due_fact_block")],
    ["5", "grace arming", "grace.rs (rename)", T("a_silent_tops_trigger_2_block_is_made_by_rank_one", "an_unarmed_node_in_a_quiet_trigger_2_run_makes_the_sibling")],
    ["6", "support at a trigger-2 position", "support.rs (doc)", T("a_trigger_2_deviation_is_supported_only_as_a_balance_block", "a_trigger_2_sibling_gets_support_only_as_a_balance_block")],
    ["7", "the FR3 pass (DS1); an unjudged drop (DEC-545)", "acquisition.rs, window.rs", T("the_pass_agrees_on_every_trigger_2_position", "an_unjudged_drop_at_a_trigger_2_position_is_trusted")],
    ["8", "FR63 determinism", "&mdash;", T("the_trigger_2_creation_is_deterministic")],
    ["9", "fixtures re-checked (DEC-393)", "tests/chain_config.rs", T("fr9_size_limit_is_reevaluated_at_the_durable_lock") + " (repaired)"],
    ["10", "mutation run", "&mdash;", "12 / 12 at dev-story; 14 / 14 after review; M12, M12b re-killed and M13 killed after the follow-up (<code>story-9-4-mutation.log</code>)"],
    ["11", "gates, footprint, bench", "&mdash;", "<a href='#review'>gates</a>; <a href='#fp'>footprint</a>; the RP2040 bench deferred to the Epic 9 retro (DS3)"],
    ["12", "housekeeping, the rename", "every file above", "&mdash;"],
    ["13", "KB completion", "moonblokz-info", "KB #132"],
])
FINDINGS = [
    ("decision", "RD1", "a declined UTXO drop became trigger 2 in the pass, refusing a valid carry-forward", "decided (a): trusted both ways &rarr; DEC-545, P17"),
    ("patch", "P1, P11", "KB: FR45 / FR-index order, FR46 wording, OM &sect;7.9, DEC-535 / DEC-513 text; the model's <code>T2_FIRST</code> wording", "fixed (KB <code>c48376c</code>, model <code>b065c4a</code>)"),
    ("patch", "P2, P3", "support with <code>x &ne; y</code>; the fact block on the switch replay", "fixed: new test, extended test"),
    ("patch", "P4, P5", "the pass test: <code>s</code> inside the locked pass; its comment and a never-adopted assert", "fixed"),
    ("patch", "P6", "the run exclusion only on a forced field", "fixed: a real approval run"),
    ("patch", "P7, P8", "the frame; the AC4 dormant evidence and AC1's split recorded", "fixed (story)"),
    ("patch", "P9, P10", "a tautological fired count; one <code>NextCall</code> compared", "fixed"),
    ("patch", "P12", "three docs (<code>&le; W</code>, the seed-source test, a watermark claim)", "fixed"),
    ("patch", "P13, P14", "Ready refusals without a reason; &ldquo;at once&rdquo; not asserted", "fixed"),
    ("patch", "P15, P16", "world bounds; the oracle's clean slot from production code; a doc overclaim", "fixed"),
    ("patch", "P17", "RD1's code and test, mutants on the flag", "fixed (<code>655483f</code>), M12 / M12b killed"),
    ("patch", "follow-up", "after the review: <code>tail_obligation</code>'s &ldquo;not judged = owes nothing&rdquo; (Project Lead's question)", "unreachable, proven; unified as a local failure (<code>1bf5bb1</code>)"),
    ("defer", "W1, W2", "the model's spacing not reset by a trigger-1 replay; its sibling re-derives the balance flag", "deferred: model abstractions"),
]
review = ("<p>Blind Hunter (production diff only), Edge Case Hunter (diff + repository), Acceptance Auditor (diffs, story, KB, model). 1 decision, 16 patches "
          "(P17 added for the decision), 2 deferred, 7 dismissed &mdash; all resolved. The dev-story's own decisions DS1&ndash;DS4 were ratified before the review.</p>"
          + table(["severity", "id", "finding", "resolution"],
                  [[f'<span class="pill {"warnp" if k == "decision" else ("tag" if k == "defer" else "okp")}">{k}</span>', i, t, r] for k, i, t, r in FINDINGS])
          + f"""<dl class="gates"><dt>gates</dt><dd><code>story-9-4-review.gates.log</code>: the review run at <code>655483f</code> stopped on one clippy lint
(<code>verified</code> takes a shared reference), fixed in <code>1df3236</code>; there every command exits 0 &mdash; fmt; per scheme clippy and 1006 passed / 1 ignored,
<code>bench_inputs</code> 1; node-runtime 9, clippy, thumbv6m release build &times;3; Miri <code>init_</code> 6.</dd><dt>mutation</dt><dd>14 / 14 killed (schnorr,
full suite per mutant): M1&ndash;M8, M9a, M9b, M10, M12, M12b; M11 withdrawn with DS1. Follow-up <code>1bf5bb1</code>: M12, M12b re-killed (now also by the crediting test, which asserts <code>tail_judgement</code> directly); M13, the host's chain-info arity check removed in the path-dep <code>moonblokz-configuration</code>, killed by <code>a_served_custodian_fee_read_does_not_decline</code>.</dd><dt>follow-up</dt><dd>gates at <code>1bf5bb1</code>: every command exits 0 &mdash; fmt; per scheme clippy, 1007 passed / 1 ignored, <code>bench_inputs</code> 1; node-runtime 9, clippy, thumbv6m &times;3; Miri 6.</dd></dl>""")

# ------------------------------------------------------------------ files
file_secs, nav_files = [], []
for fk in cards_mod.FILES:
    cs = [c for c in cards_mod.CARDS if c["file"] == fk]
    us = UNITS[fk]
    plus = sum(1 for u in us for sg, _, _ in u["rows"] if sg == "+")
    minus = sum(1 for u in us for sg, _, _ in u["rows"] if sg == "-")
    short = fk.split(":", 1)[1].split("/")[-1].replace(".rs", "")
    fid = f"f-bc-{short}"
    body = "".join(card_html(c, f"c-{short}-{k}") for k, c in enumerate(cs))
    file_secs.append(f'<section id="{fid}" class="file"><h3><code>{fk.split(":", 1)[1]}</code> '
                     f'<span class="pill add">+{plus}</span><span class="pill del">&minus;{minus}</span></h3>'
                     f'<p class="role">{cards_mod.FILES[fk]}</p>{body}</section>')
    nav_files.append((fid, f"{short}.rs"))
left = [(k, [u["name"] for u in us if id(u) not in used]) for k, us in UNITS.items()]
assert not [x for x in left if x[1]], left
assert set(UNITS) == set(cards_mod.FILES), set(UNITS) ^ set(cards_mod.FILES)

# ------------------------------------------------------------------ tests
tests, f, docbuf, pend, touched, cur = [], None, [], None, set(), None
for line in git(bc_repo, "diff", "-W", "--no-color", f"{BASE}..{HEAD}", "--", "src/").split("\n"):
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


AC_SHORT = {"AC1": "the trigger-2 predicate", "AC2": "one Balance kind", "AC3": "only the balance block valid",
            "AC4": "the creator, balance first", "AC5": "grace arming", "AC6": "support", "AC7": "the FR3 pass",
            "AC8": "FR63 determinism", "RD1": "an unjudged drop trusted (DEC-545)"}


def ac_of(d):
    m = re.match(r"((?:AC\d+)(?:\s*/\s*AC\d+)*|RD\d+|DEC-\d+)", d)
    if not m:
        return "&mdash;"
    ids = [x.strip() for x in m.group(1).split("/")]
    return "; ".join(f"{AC_SHORT.get(x, x)} <small>({x})</small>" for x in ids)


def strip_tag(d):
    return re.sub(r"^[^\u2014]{0,200}?\u2014\s*", "", d, count=1)


new_t = [x for x in tests if x["new"]]
old_t = [x for x in tests if not x["new"]]
tests_html = (f"<p class='note'>{len(new_t)} new tests, each with what it asserts (the first sentence of its doc) and the criterion it covers; "
              f"{len(old_t)} existing tests touched below.</p>"
              + table(["test", "file", "asserts", "covers"], [
                  [f"<code>{x['name']}</code>", x["file"].split("/")[-1], first_sentence(strip_tag(x["doc"])), ac_of(x["doc"])] for x in new_t])
              + f"<details><summary>{len(old_t)} existing tests touched: the rename, one fixture repair (AC9, DEC-393), doc rewording. "
                "The criterion shown is the test's own story's.</summary>"
              + table(["test", "file", "its own criterion"], [[f"<code>{x['name']}</code>", x["file"].split("/")[-1], first_sentence(x["doc"])] for x in old_t])
              + "</details>")

kb = ("<p>KB #132 (<code>story-9-4-spacing-balance-smoothing</code>): DEC-543 and DEC-544 with the algorithm docs (<code>50d883f</code>), the completion rows "
      "(<code>02ff065</code>), and the review (<code>c48376c</code>): DEC-545, the PRD's FR45 order and FR46 wording, the FR index, the operating model's twin-conflict "
      "steps, rename notes. Model #9: the trigger-2-first instances, each holding over 30&nbsp;000 random runs, and the review's wording fix (<code>b065c4a</code>). "
      "<code>operating-model-built-check.py</code> 0, <code>terminology-check.py</code> 0.</p>")
CHECKS = [
    "<code>for _ in 0..=expected</code> walks <code>expected + 1</code> entries: due exactly at <code>blocks_since &gt; expected</code>.",
    "<code>s</code> comes from the tip's sequence, not the tail distance, so a switch replay's virtual tail does not move it.",
    "Only the FR3 pass calls <code>tail_judgement</code> with <code>served = complete</code>; <code>forward.rs</code> passes <code>true</code>; <code>tail_obligation</code> has no flag.",
    "The pass applies <code>with_spacing</code> at <code>marked[i + 1]</code>, the parent of the judged step.",
    "The pass's watermark at <code>s &ge; a + W</code> equals Ready's (the undecided panel's third item).",
    "An unjudged drop leaving <code>run_obligated = None</code> is acceptable inside a run (the undecided panel's second item).",
    "No consumer of <code>Balance</code> distinguishes the two triggers (gate, replay-first, builder, reward, arming, support).",
    "Footprint: no RAM; the +8 B stack is a caller frame, not the walk.",
]
checklist = "<ul class='check'>" + "".join(f"<li><label><input type='checkbox'> <span>{c}</span></label></li>" for c in CHECKS) + "</ul>"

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
.strip{display:flex;flex-wrap:wrap;gap:3px;margin:8px 0}.sq{width:52px;border:1px solid var(--border);border-radius:6px;padding:3px 4px;background:var(--surface2);cursor:help;text-align:center}
.sq b{display:block;font-size:12px}.sq span{display:block;font-size:9.5px;color:var(--muted);min-height:12px}
.sq.b2{border:2px solid var(--accent);background:var(--accent-soft)}.sq.b1{border:2px solid var(--ok);background:var(--ok-soft)}
.sq.both{border:2px solid var(--accent);background:var(--ok-soft)}.sq.cfg{border:1.5px solid var(--warn);background:var(--warn-soft)}.sq.clean{border-style:dashed;opacity:.7}
.k.b2{border:2px solid var(--accent);background:var(--accent-soft)}.k.b1{border:2px solid var(--ok);background:var(--ok-soft)}
.k.bb{border:2px solid var(--accent);background:var(--ok-soft)}.k.cf{border:1.5px solid var(--warn);background:var(--warn-soft)}.k.cs{border-style:dashed}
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
body += sec("tests", "Tests", tests_html) + sec("kb", "Knowledge base and model", kb) + sec("check", "Reviewer checklist", checklist)
nav = ('<nav><div class="nh">Story 9.4 review</div><button id="theme" type="button">toggle theme</button>'
       + "".join(f'<a href="#{i}">{t}</a>' for i, t, _, _ in SECTIONS)
       + '<div class="ng">Files</div>' + "".join(f'<a href="#{i}">{t}</a>' for i, t in nav_files)
       + '<div class="ng">End</div><a href="#tests">Tests</a><a href="#kb">Knowledge base</a><a href="#check">Reviewer checklist</a></nav>')
page = (f'<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
        f'<title>Story 9.4 review</title><style>{CSS}</style></head><body>{nav}<main>{body}</main><div id="tip"></div>'
        f'<script>{JS}</script></body></html>')
page = "".join(c if ord(c) < 128 else f"&#x{ord(c):X};" for c in page)
(ROOT / "story-9-4-review.html").write_text(page, encoding="ascii")
print(len(page), "bytes;", sum(len(v) for v in UNITS.values()), "units;", len(cards_mod.CARDS), "cards;", len(new_t), "new tests,", len(old_t), "touched")

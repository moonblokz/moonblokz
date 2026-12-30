#!/usr/bin/env python3
"""Story 9.6 review companion page (moonblokz-info skills/story-review-html-companion.md).

Writes story-9-6-review.html. Reuses the machinery of story-9-5-review.gen.py
(diff units, cards, tables, footprint table, test list, page JS / CSS); the
content below is this story's. Code comes from the refs, never the work trees.
"""
import pathlib
import re

HERE = pathlib.Path(__file__.rsplit("/", 1)[0])
G5 = (HERE / "story-9-5-review.gen.py").read_text()


def part(a, b):
    return G5[G5.index(a):G5.index(b, G5.index(a))]


R = "# ------------------------------------------------------------------ "
REPOS_SRC = '''REPOS = {
    "bc": (ROOT / "moonblokz-blockchain", "e4e8240", "@BC@"),
    "cf": (ROOT / "moonblokz-configuration", "b186b6f", "315de20"),
    "rp": (ROOT / "moonblokz-node-rp2040", "29f1f9e", "3378a3f"),
}
'''
import subprocess
BC = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=HERE / "moonblokz-blockchain", capture_output=True, text=True, check=True).stdout.strip()
pre = G5[:G5.index(R + "gates and mutants")].replace("story-9-5-review.cards.py", "story-9-6-review.cards.py")
pre = re.sub(r"REPOS = \{.*?\n\}\n", lambda m: REPOS_SRC.replace("@BC@", BC), pre, count=1, flags=re.S)
# in-file unit tests of chain_heads.rs belong to the test table, not to the cards
TRIM = '''
_u = UNITS["bc:src/chain_heads.rs"]
UNITS["bc:src/chain_heads.rs"] = _u[:next(i for i, u in enumerate(_u) if u["name"] == "recompute_head_ref_counts") + 1]
used = set()
'''
pre = pre.replace("used = set()\n", TRIM, 1)
exec(pre)

GATES = (ART / "story-9-6-review.gates.log").read_text()
_, _, rev_gates = GATES.rpartition("# --- review re-run")
rev_exits = re.findall(r"exit=(\d+)", rev_gates)
assert rev_exits and set(rev_exits) == {"0"}, rev_exits
bc_res = sorted(set(re.findall(r"test result: ok\. (\d{4}) passed; 0 failed; (\d+) ignored", rev_gates)))
assert len(bc_res) == 1, bc_res
passed = bc_res[0][0]
MUT = (ART / "story-9-6-mutation.log").read_text().rpartition("# Review run")[2]
mut_rows = re.findall(r"^(.+?) \| (KILLED|SURVIVED)(?: \d+: (.*))?$", MUT, re.M)
killed = sum(1 for m in mut_rows if m[1] == "KILLED")
assert len(mut_rows) - killed == 1

bar = "".join(f'<span style="width:{100 * v / tot:.2f}%" class="seg {c}" data-tip="{l}: {v} lines"></span>'
              for v, c, l in [(logic, "s1", "production logic"), (doc, "s2", "doc-comments"), (tst, "s3", "test code"), (other, "s4", "comments, blank lines, attributes")])
ranges = " ".join(f'<span class="chip">{REPO_NAME[k].replace("moonblokz-", "")} <code>{b}..{h}</code> <b class="okc">+{STAT[k][1]}</b>/<b class="delc">&minus;{STAT[k][2]}</b></span>' for k, (_, b, h) in REPOS.items())
header = f"""
<div class="eyebrow">Story review companion &middot; blockchain, configuration, node-rp2040 &middot; 2026-12-23</div>
<h1>Story 9.6 &mdash; when a table is full, one branch goes: one policy, own blocks kept, recovery kept alive</h1>
<div class="chips">{ranges}</div>
<div class="chips"><span class="chip">production files <b>{pf}</b></span>
<span class="chip">all lines <b class="okc">+{all_add}</b> / <b class="delc">&minus;{all_del}</b> ({all_files} files)</span>
<span class="chip">blockchain tests <b>{bc_tests_before} &rarr; {bc_tests_after}</b> <code>#[test]</code></span>
<span class="chip">clippy new warnings <b>0</b></span><span class="chip">new <code>unsafe</code> <b>{unsafe_added}</b></span>
<span class="chip">public API unchanged</span><span class="chip">mutants <b>{killed} / {len(mut_rows)}</b> killed, 1 equivalent</span>
<span class="chip">PRs blockchain #72, configuration #25, node-rp2040 #12 &middot; KB #135 &middot; model #12</span></div>
<div class="lines"><div class="bar">{bar}</div>
<div class="legend"><span><i class="s1"></i>production logic {logic}</span><span><i class="s2"></i>doc-comments {doc}</span><span><i class="s3"></i>test code {tst}</span><span><i class="s4"></i>comments / blank / attributes {other}</span></div>
<p class="note">Only the production slice is shown as diffs; the test lines are tabulated in <a href="#tests">Tests</a>. In-file unit tests of <code>chain_heads.rs</code> are counted in the first two slices of the bar where they carry no module marker in the diff.</p></div>
<div class="callout info"><span class="sym">i</span><div><b>Reading order that works.</b> The diagram &rarr; the choices nobody decided &rarr; the procedures &rarr; the two worked figures &rarr; <code>eviction.rs</code> &rarr; <code>chain_heads.rs</code> (<code>recompute_caches</code> first: the review&rsquo;s high finding) &rarr; the rest.</div></div>
"""

fp_src = part(R + "footprint", R + "at a glance").replace("story-9-5-", "story-9-6-")
fp_src = fp_src[:fp_src.index("fp_which = ")]
fp_src = fp_src.replace("json.loads(", "json.JSONDecoder().raw_decode(").replace(".read_text()) for k in", ".read_text())[0] for k in")
exec(fp_src)
assert FP == REV
def fpd(f):
    return " / ".join(f"{f(FPJ[('after', s)]) - f(FPJ[('before', s)]):+d}" for s in SCHEMES)
footprint = fp_table + f"""<p class="note">Measured with <code>footprint.py</code> on the node&rsquo;s release firmware, both sides in one build path, at the review heads
(<code>story-9-6-review-footprint/</code>). Static RAM {fpd(lambda j: j['node']['ram_static'])} B (50 more block slots at 52 B), flash {fpd(lambda j: j['node']['flash'])} B, peak stack {fpd(lambda j: j['node']['peak'])} B
(schnorr / bls-min-sig / bls-min-pk). No run on a board.</p>"""

exec(part("def box(t, tip", "glance = '<div"))
glance = '<div class="glance">' + "".join([
    lane("1 &middot; Does it fit?", "admission.rs &rarr; eviction.rs plan_eviction", [
        box("block passed Tier 1", "admit_resolved: every source, inbound and own", "old", "existing"), arrow(),
        box("free slot? free entry?", "next_free_index; needs_entry: the parent is a head, or a branch waits for the block -> no entry needed", "dec", "RAM only"), arrow("no"),
        box("<code>plan_eviction</code>", "changes nothing; one victim for both tables (DEC-566)", "new", "chosen first"),
    ], [("ok", "fits: no eviction"), ("bad", "nothing may go: Unstorable, unchanged")]),
    lane("2 &middot; Who goes first?", "eviction.rs victim, candidate, goes_before", [
        box("not eligible", "the active chain; outside Ready FR2's pick (DEC-559); a branch that waits for this block (DEC-555)", "new", "active head, pick, waiting"), arrow(),
        box("unconnected, farthest first", "class 0 by distance from the active head (DEC-522)", "new"), arrow("then"),
        box("connected, lightest first", "class 1 by value, tip sequence, creator, hash (FR57)", "new"), arrow("none"),
        box("last resorts", "Ready, slot: a waiting branch's tip (DEC-560), then an own branch for an extension of the head (DEC-558). Outside Ready: own branches (DEC-563)", "new"),
    ], [("ok", "a branch to try")]),
    lane("3 &middot; How far does it go?", "eviction.rs first_kept", [
        box("walk down from the tip", "stops at the active chain and at a shared block", "new"), arrow(),
        box("own block?", "slot: stop above it; entry: the branch may not go. An unreadable header counts as own (DEC-554, DEC-557)", "dec"), arrow(),
        box("arriving block&rsquo;s parent?", "the parent stays (DEC-555)", "dec"), arrow(),
        box("unconnected, for a slot", "only the tip goes (DEC-560)", "new", "one block"),
    ], [("ok", "victim: tip .. keep"), ("loc", "may not go: next branch")]),
    lane("4 &middot; When, and what is repaired", "admission.rs, eviction.rs evict", [
        box("slot short: now", "Eviction::BeforeSlot: before the slot is taken and before loads_tentative", "new"), arrow(),
        box("store, judge, save", "Tier 2 / 3 for an extension of the head", "old", "existing"), arrow(),
        box("entry short: only now", "Eviction::BeforeEntry: an invalid block costs no branch", "new"), arrow(),
        box("<code>evict</code>", "entry to the new tip, its value, the tentative configuration (DEC-567)", "new", "repair"), arrow(),
        box("<code>on_block_admitted</code>", "waiting branches are linked first (DEC-565)", "new", "link, then place"),
    ], [("ok", "stored")]),
    lane("5 &middot; Restart", "restart.rs, eviction.rs rebuild_chain_heads", [
        box("read all slots", "rebuild_block_tree_from_storage", "old", "existing"), arrow(),
        box("tentative configuration", "before the heads: the pick needs W and H", "new"), arrow(),
        box("count shared blocks", "recompute_head_ref_counts before any eviction (AC1)", "new"), arrow(),
        box("more tips than entries?", "pick again, evict one, repeat; own branches last", "dec"),
    ], [("ok", "every tip has an entry")]),
]) + """</div><div class="gkey"><span><i class="k new"></i>new or changed in 9.6</span><span><i class="k dec"></i>decision point</span><span><i class="k old"></i>existing</span>
<span class="out ok">outcome</span><span class="out bad">refused</span><span class="out loc">goes on</span></div>
<p class="cap2">What a full table does, from the arriving block to the repaired tables, and the same policy at a restart. Hover a box for its function and rule.</p>"""

UD = [
    ("nob", "A chain-config block is reloaded from the lowest slot", "&mdash; &rarr; after the tentative configuration&rsquo;s block is evicted, <code>reestablish_tentative_chain_config</code> takes the first loadable one in slot order.",
     "nobody named the order; DEC-567 says &ldquo;another retained one&rdquo;. It is the restart&rsquo;s existing rule", "the lowest sequence, or the pick&rsquo;s own", "two nodes may hold different tentative configurations for a while; adoption resolves it by the segment&rsquo;s own configuration", "<code>an_evicted_tentative_configuration_is_replaced</code>"),
    ("half", "A shortened branch of unknown value ranks at 0", "it kept the longer branch&rsquo;s value &rarr; 0 until it is judged again.", "found at review (P3), derived from DEC-570: the held value is a lower bound", "keep the old value; value it at once", "it may go early among the connected branches", "<code>an_unvalued_tip_is_judged_again</code>"),
    ("half", "A failed creator read lets the slot order decide among three tied branches", "&mdash; &rarr; the pair falls to the hash; pairwise results may then not be transitive.", "AC3.2 fixed the pair; the triple is a side effect", "treat an unreadable creator as the largest", "two nodes could evict different equal-valued branches after a local read fault; no effect on validity", "<code>an_unreadable_creator_leaves_the_tie_to_the_hash</code> (the pair, either operand); none for a triple"),
    ("half", "Reads are not bounded per block", "&mdash; &rarr; every tie in value and tip sequence reads both creators again: 39 tied branches cost 76 reads.", "AC4.6 said once per table; corrected at review (P13)", "cache the creators (RAM)", "time only, once per eviction", "<code>a_decision_reads_only_blocks_off_the_active_chain</code>, for the case without a tie"),
    ("dec", "The shared-block count is the number of stored children, stepped by edge", "a tip counted 1; full recompute after each deletion &rarr; a tip counts 0; +1 per linked child, &minus;1 per cut edge; a full count only at a rebuild.", "the Project Lead: DEC-573, against the full recompute the implementation had chosen", "recompute at every change; step with a tip at 1", "too low: a shared ancestor is deleted under another branch; too high: blocks stay for nothing", "<code>consistent</code> after every step of the eviction world, <code>admission_counts_child_edges</code>, <code>event_iv_recomputes_shared_fork_point_inside_deleted_subtree</code>"),
    ("dec", "In Collecting the awaited block may be refused", "a full block table refused every block &rarr; it makes room, but not when every tip waits for the arriving block.", "the Project Lead, at review: DEC-571", "give up the waiting branch&rsquo;s tip, or the whole branch", "a pause until the next block arrives", "<code>in_collecting_the_awaited_block_may_be_refused</code>"),
    ("dec", "Only one slot victim is looked at", "&mdash; &rarr; if it frees no entry, the block is refused.", "the Project Lead, at review: DEC-572", "search on, up to an own branch", "an extension of the head can wait; an own branch would be lost for good", "<code>the_slot_victim_serves_when_it_frees_the_entry_too</code>"),
    ("dec", "One eviction for a slot and an entry", "a full block table refused, a full <code>chain_heads</code> evicted its lowest branch &rarr; one victim serves both, the entry&rsquo;s.", "the Project Lead: DEC-566", "two evictions", "a second branch lost for nothing", "<code>one_eviction_frees_the_slot_and_the_entry</code>"),
]
LAB = {"nob": "nobody decided", "half": "implicit, argued", "dec": "decided"}
undecided = "<p class='note'>From the diff and the code. The undecided ones come first.</p>" + "".join(
    f'<div class="ud {k}"><div class="udh"><b>{t}</b><span class="badge">{LAB[k]}</span></div><dl><dt>before &rarr; after</dt><dd>{a}</dd><dt>who decided</dt><dd>{w}</dd><dt>alternatives</dt><dd>{al}</dd><dt>if it is wrong</dt><dd>{co}</dd><dt>pinned by</dt><dd>{te}</dd></dl></div>'
    for k, t, a, w, al, co, te in UD)

exec(part("def steps(items)", 'W_ = "bc'))
EV, CH, AQ = cards_mod.EV, cards_mod.CH, cards_mod.AQ
algos = (f"<h3>A1 &middot; An arriving block <small>{cref(EV, 'plan_eviction')} &middot; {cref('bc:src/api/admission.rs', 'admit_resolved')}</small></h3>" + steps([
    ("new", "Slot needed: no free slot. Entry needed: <code>chain_heads</code> is full, the parent is no head, no branch waits for the block."),
    ("new", "Neither: go on, no storage read."),
    ("new", "Outside Ready: find FR2&rsquo;s pick; it is exempt."),
    ("new", "Entry needed: look for the entry&rsquo;s victim (A2). Found: that is the only eviction, also when a slot is needed."),
    ("new", "Otherwise, slot needed: look for the slot&rsquo;s victim; accept it if an entry is not needed or becomes free."),
    ("new", "No victim: <code>TableFull</code>; nothing has changed."),
    ("changed", "Slot needed: evict now. Entry only: evict after the block is judged and saved."),
    ("changed", "Link the branches that waited for the block, then place it in <code>chain_heads</code>; one child more per new edge."),
]) + f"<h3>A2 &middot; The victim <small>{cref(EV, 'victim_by', 'victim')} &middot; {cref(EV, 'goes_before', 'order')} &middot; {cref(EV, 'is_kept_own', 'first_kept')}</small></h3>" + steps([
    ("new", "Resorts. Ready, entry: ordinary. Ready, slot: ordinary, a waiting branch&rsquo;s tip, and for an extension of the head an own branch. Outside Ready: ordinary, then own branches (not for an arriving block&rsquo;s entry)."),
    ("new", "Candidates: every tip but the active head and the pick; ordinary: not the branches that wait for the block."),
    ("changed", "Order in Ready: unconnected by distance (farthest first), hash; then connected by value, tip sequence, creator, hash. Outside Ready: tip sequence, hash."),
    ("new", "Walk down from the first candidate. Stop at the active chain, at a shared block, at the parent (entry), above an own block (slot). An unconnected branch gives one block for a slot."),
    ("new", "It may not go (own block for an entry, the parent for a slot, nothing freed): take the next candidate. At most one round per tip."),
]) + f"<h3>A3 &middot; The eviction <small>{cref(EV, 'count', 'evict')}</small></h3>" + steps([
    ("new", "Value of the rest: the branch&rsquo;s value minus the deleted blocks&rsquo; share; unknown if a read fails."),
    ("changed", "Delete the blocks; the entry moves to the new tip or goes; the block they hung on loses one child."),
    ("new", "New side tip: set its value; unknown: 0 and Stored, so it is judged again."),
    ("new", "The tentative configuration&rsquo;s block went: load another retained one."),
]) + f"<h3>A4 &middot; FR2&rsquo;s pick <small>{cref(AQ, 'evaluate_stopping_condition')}</small></h3>" + steps([
    ("changed", "Candidates: the tree&rsquo;s tips whose segment reaches block #0 or holds <code>W + H</code> blocks and names a configuration."),
    ("changed", "Within a tree: compare pairs by FR21 above their common ancestor; the loser drops out."),
    ("unchanged", "Across trees: the highest tip, then the lowest hash."),
]) + table(["specification", "code"], [
    ["FR57: unconnected branches first, the farthest first; then the order of FR57", "A2 step 3"], ["FR57: never an own block above the tail in Ready", "A2 steps 4&ndash;5; an unreadable one counts as own"],
    ["FR57: a refused block changes nothing", "A1 step 6; <code>&amp;self</code>"], ["FR59: a restart keeps FR2&rsquo;s pick", "<code>rebuild_chain_heads</code>, the pick again in every round"]]))


def sq(n, cls, tip):
    return f'<div class="sq {cls}" data-tip="{E(tip)}">{n}</div>'


def row(label, cells, note=""):
    return f'<div class="evr"><div class="evl">{label}</div><div class="evc">{"".join(cells)}</div><div class="evn">{note}</div></div>'


A = [sq(f"#{n}", "act", "active chain") for n in range(5)]
def side_cells(seqs, cls, pad, tip):
    return ['<div class="sq pad"></div>'] * pad + [sq(f"#{n}", cls, tip) for n in seqs]


essence = ("<h3>One block, two full tables</h3><div class='evb'>"
    + row("active chain", A, "head #4")
    + row("light", side_cells([3, 4, 5], "stay", 3, "connected, value 3: stays"), "connected")
    + row("near", side_cells([6, 7], "stay", 6, "unconnected, 3 above the head: stays"), "unconnected, distance 3")
    + row("far", side_cells([8, 9], "goes", 8, "unconnected, 5 above the head: goes"), "unconnected, distance 5: goes whole")
    + row("arriving", side_cells([4], "newb", 4, "a fork on #3: needs a slot and an entry"), "fork on #3")
    + "</div><p class='cap2'>12 of 12 slots and 4 of 4 entries are taken. The arriving block needs both. The farthest unconnected branch goes whole and frees both; nothing else is lost. Test <code>one_eviction_frees_the_slot_and_the_entry</code> (<code>W = 6</code>, <code>H = 3</code>).</p>"
    "<h3>An own block shortens the eviction</h3><div class='evb'>"
    + row("active chain", A, "head #4")
    + row("light", side_cells([4], "own", 4, "this node's own block: stays, now the tip, value 3") + [sq("#5", "goes", "goes"), sq("#6", "goes", "goes")], "value 9 &rarr; 3; the own #4 stays as the tip")
    + row("heavy", side_cells([3, 4, 5, 6], "stay", 3, "value 80: stays"), "value 80")
    + row("arriving", side_cells([4], "newb", 4, "a fork on #3"), "needs a slot")
    + "</div><p class='cap2'>Only a slot is short. The lightest connected branch goes down to the topmost own block, which records the node&rsquo;s signature. Test <code>for_a_slot_a_branch_goes_down_to_its_own_block</code>.</p>")
ex = ("<h3>The review&rsquo;s high finding: two fragments joined</h3>" + table(["step", "upper entry (tip #6)", "lower entry (tip #4)", "asked for next"], [
    ["#6 arrives, parent unknown", "tail #6, waits for #5", "&mdash;", "#5"],
    ["#4 arrives, parent unknown", "tail #6, waits for #5", "tail #4, waits for #3", "#5, #3"],
    ["#5 arrives, <b>before the fix</b>", "tail #4, still waits for <b>#5</b>", "gone", "<b>#5 again, never #3</b>"],
    ["#5 arrives, <b>fixed</b>", "tail #4, waits for <b>#3</b>", "gone", "#3"]])
    + "<p class='cap2'>The upper entry stood in the lower slot, wrote its new tail and then found itself when it looked for the entry with that tail. Test <code>a_reverse_arrival_that_joins_two_fragments_keeps_the_missing_parent</code>, both entry orders.</p>"
    "<h3>A long rival, fetched backwards</h3>" + table(["step", "rival blocks held", "active head", "what the full table did"], [
    ["#8, #7, #6, #5 arrive, newest first", "#5&ndash;#8", "#4", "12 of 12 slots taken"],
    ["#4 of the rival arrives", "#4&ndash;#7", "#7 of the rival", "the fragment gives its tip #8 for the slot of the block it waits for; the rival connects and wins"],
    ["#8 arrives again", "#4&ndash;#8", "#8 of the rival", "extends the head"]])
    + "<p class='cap2'>One block is fetched twice; the recovery ends. Whole-branch eviction would have started it again each time. Test <code>a_rival_requested_backwards_connects_and_wins</code>, which also has the rival growing by #9 meanwhile.</p>"
    "<h3>Collecting: the awaited block refused (DEC-571)</h3>" + table(["step", "outcome"], [
    ["#100 .. #103, then two forks #104&ndash;#107 on #103; 12 of 12 slots", "every tip waits for #99, none is long enough for FR2 (9 needed, 8 held)"],
    ["#99 arrives", "refused, nothing changes"], ["#108 arrives on one fork", "the other fork goes: 4 slots freed, one taken"], ["#99 arrives again", "stored"]])
    + "<p class='cap2'>Test <code>in_collecting_the_awaited_block_may_be_refused</code>; ratified as a residual.</p>")
api = table(["item", "signature", "kind", "status"], [
    ["public API", "&mdash;", "public", "unchanged; <code>Rejected(Unstorable)</code> stays reachable"],
    ["<code>plan_eviction</code>, <code>evict</code>, <code>rebuild_chain_heads</code>, <code>tips</code>", "<code>(&amp;self, hash, sequence, parent) -&gt; Result&lt;Eviction, AdmitError&gt;</code>; <code>(&amp;mut self, Victim)</code>; &hellip;", "crate-internal", "built"],
    ["<code>ChainHeadsTable::{is_head, waits_for, needs_entry}</code>", "RAM predicates", "crate-internal", "built"],
    ["<code>on_block_admitted</code>, <code>rebuild_from_blocks</code>, <code>segment_value</code>", "no active head; bounded <code>tips</code>; <code>Option&lt;u64&gt;</code>", "crate-internal", "changed"],
    ["<code>evict_one</code>, <code>select_eviction_victim</code>, <code>clear</code>", "&mdash;", "crate-internal", "removed"],
    ["the marked top of a matured chain (DEC-559, second half)", "&mdash;", "&mdash;", "Story 9.9"]])
STORY = (ART / "9-6-capacity-pressure-side-branch-eviction.md").read_text()
def md(s):
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", re.sub(r"`([^`]+)`", r"<code>\1</code>", E(s, quote=False)))
AC_REQ = {1: ("the restart keeps shared ancestors", "eviction.rs, restart.rs"), 2: ("one policy, own blocks too, deterministic", "eviction.rs"), 3: ("the order", "candidate, goes_before"), 4: ("own blocks", "first_kept, is_kept_own"),
          5: ("the parent and the waiting branch stay", "waits_for, first_kept"), 6: ("last resorts", "victim"), 7: ("one eviction; a refusal changes nothing", "plan_eviction, admission.rs"), 8: ("a reverse arrival needs no entry", "chain_heads.rs"),
          9: ("what an eviction leaves behind", "evict"), 10: ("the head&rsquo;s only child", "frees_entry"), 11: ("FR2&rsquo;s pick stays", "acquisition.rs, rebuild_chain_heads"), 12: ("654 slots", "configuration, node-rp2040"), 13: ("the model&rsquo;s scenarios", "tests/eviction.rs"), 14: ("determinism, gates, mutation", "&mdash;")}
led = dict(re.findall(r"^\| AC(\d+) \| (.+) \|$", STORY, re.M))
assert set(map(int, led)) == set(AC_REQ), led.keys()
ac = table(["AC", "requires", "lives in", "tests"], [[str(n), r, w, md(led[str(n)])] for n, (r, w) in AC_REQ.items()])
finds = re.findall(r"^- \[(.)\] \[Review\]\[(\w+)\] (.+)$", STORY, re.M)
assert all(f[0] == "x" for f in finds)
review = (f"<p>Three reviewers (blind, edge cases, acceptance) on blockchain <code>ad3fdc3</code>: 2 decisions, 15 patches, 1 deferred, 9 dismissed. All decisions ratified, all patches applied.</p>"
    + table(["kind", "finding and resolution"], [[f'<span class="pill {"warnp" if k == "Decision" else ("tag" if k == "Defer" else "okp")}">{k.lower()}</span>', md(t)] for _, k, t in finds])
    + f"""<dl class="gates"><dt>gates</dt><dd>At the review heads (blockchain <code>{BC}</code>): {len(rev_exits)} commands, all exit 0; {passed} passed, 0 failed, 1 ignored under each of the three schemes; clippy, fmt, Miri <code>init_</code>, the configuration, encoder and node-runtime suites.</dd>
<dt>mutation</dt><dd>{killed} of {len(mut_rows)} killed; the survivor (phase set after the rebuild at the re-entry) is equivalent. Six mutants are the review&rsquo;s own.</dd></dl>"""
    + "<details><summary>every mutant and its first killers</summary>" + table(["mutation", "result", "killed by"], [[E(a), b.lower(), ", ".join(f"<code>{x.strip()}</code>" for x in c.split(",")[:3]) if c else "&mdash;"] for a, b, c in mut_rows]) + "</details>")

exec(part(R + "files", R + "tests"))
ts = part("def collect_tests", "# a test with neither")
exec(ts)
exec(part("def first_sentence", "AC_SHORT ="))
cov = {}
for n, t in led.items():
    for name in re.findall(r"`(\w+)`", t):
        cov.setdefault(name, []).append(int(n))
new_t = [x for x in tests if x["new"]]
old_t = [x for x in tests if not x["new"]]
tests_html = (f"<p class='note'>{len(new_t)} new tests; {len(old_t)} existing ones touched.</p>" + table(["test", "file", "asserts", "covers"], [
    [f"<code>{x['name']}</code>", x["file"].split("/")[-1], first_sentence(x["doc"]) if x["doc"] else "&mdash;",
     "; ".join(f"{AC_REQ[n][0]} <small>(AC{n})</small>" for n in sorted(set(cov.get(x["name"], [])))) or "&mdash;"] for x in new_t])
    + "<details><summary>existing tests touched</summary>" + table(["test", "file"], [[f"<code>{x['name']}</code>", x["file"].split("/")[-1]] for x in old_t]) + "</details>")
kb = "<p>KB #135: DEC-566..573, PRD FR2 / FR19 / FR57 with index and summary, operating model, security model, configuration specification. Model #12: <code>evictBoth</code>, <code>evictTwice</code>, <code>evictBothCollect</code>; the rules hold in 2 &times; 3000 random runs on eleven instances. Random runs are evidence, not a proof.</p>"
CHECKS = ["<code>recompute_caches</code>: the lookup stands before both writes.", "<code>is_kept_own</code>: every failure path answers &ldquo;own&rdquo;.", "<code>plan_eviction</code> has no side effect; nothing before it in <code>admit_resolved</code> changes a table.",
          "The slot eviction stands before <code>loads_tentative</code>.", "<code>first_kept</code>: for an entry an own block ends the search, for a slot it only ends the walk.", "The two residuals (DEC-571, DEC-572) are acceptable as worded.",
          "The board has to be initialised again (storage region 1 320 KB).", "The three code PRs are merged together."]
checklist = "<ul class='check'>" + "".join(f"<li><label><input type='checkbox'> <span>{c}</span></label></li>" for c in CHECKS) + "</ul>"

exec(part("CSS = (ROOT", R + "identifiers"))
CSS += """.evb{margin:10px 0}.evr{display:grid;grid-template-columns:110px auto 1fr;gap:10px;align-items:center;margin:4px 0}.evc{display:flex;gap:4px}.evl{font-weight:600;font-size:13px}.evn{color:var(--muted);font-size:12.5px}
.evc .sq{width:38px;height:30px;display:flex;align-items:center;justify-content:center;border-radius:6px;font-family:var(--mono);font-size:12px;border:1.5px solid var(--faint)}
.evc .sq.pad{border:none;background:transparent}.evc .sq.act{background:var(--accent-soft);border-color:var(--accent)}.evc .sq.goes{background:var(--del-bg);border-color:var(--del-edge);text-decoration:line-through}
.evc .sq.own{background:var(--ok-soft);border:2px solid var(--ok)}.evc .sq.newb{border:2px dashed var(--accent)}.evc .sq.stay{background:var(--surface2)}
"""
GLOSS = {f"DEC-{n}": t for n, t in {522: "one eviction policy: unconnected branches first, then FR57's order", 554: "own blocks stay at both tables", 555: "the parent and the waiting branch stay", 557: "a branch goes down to its topmost own block",
    558: "an own branch yields to an extension of the active head", 559: "FR2's pick stays outside Ready", 560: "a waiting branch gives its tip; 654 slots", 562: "a child of the head has the active value", 563: "own branches last outside Ready",
    564: "chosen before anything changes", 565: "a reverse arrival needs no entry", 566: "one eviction for a slot and an entry", 567: "another chain-config block replaces the evicted tentative one", 568: "the head's only child goes only to another child", 569: "FR2's candidates come from the tree",
    570: "a branch reaching the active chain ranks as connected", 571: "in Collecting the awaited block may be refused", 572: "one slot victim is looked at", 573: "head_ref_count is stepped by edge"}.items()}
GLOSS |= {f"AC{n}": re.sub("&rsquo;", "'", r) for n, (r, _) in AC_REQ.items()}
FRX = git(ROOT / "moonblokz-info", "show", "HEAD:moonblokz-blockchain-prd-fr-index.md")
tail = G5[G5.index('for fr, subj in re.findall(r"^'):]
tail = tail.replace("story-9-5", "story-9-6").replace("Story 9.5", "Story 9.6").replace("the FR51 carry-forward path", "what a full table does").replace('"; review gates:", rev_state', '""')
tail = tail.replace('    ("examples", "Worked examples", ex, True),\n', "").replace('    ("api", "API surface", api, True),', '    ("examples", "Worked examples", ex, True),\n    ("api", "API surface", api, True),')
exec(tail)

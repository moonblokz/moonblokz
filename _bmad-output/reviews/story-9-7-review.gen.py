#!/usr/bin/env python3
"""Story 9.7 review companion page (moonblokz-info skills/story-review-html-companion.md).

Writes story-9-7-review.html. Reuses the machinery of story-9-5-review.gen.py
(diff units, cards, tables, footprint table, test list, page JS / CSS); the
content below is this story's. Code comes from the refs, never the work trees.
"""
import pathlib
import re
import subprocess

HERE = pathlib.Path(__file__.rsplit("/", 1)[0])
G5 = (HERE / "story-9-5-review.gen.py").read_text()


def part(a, b):
    return G5[G5.index(a):G5.index(b, G5.index(a))]


R = "# ------------------------------------------------------------------ "
BC = subprocess.run(["git", "rev-parse", "--short", "HEAD"], cwd=HERE / "moonblokz-blockchain", capture_output=True, text=True, check=True).stdout.strip()
pre = G5[:G5.index(R + "gates and mutants")].replace("story-9-5-review.cards.py", "story-9-7-review.cards.py")
pre = re.sub(r"REPOS = \{.*?\n\}\n", lambda m: 'REPOS = {"bc": (ROOT / "moonblokz-blockchain", "6ccc79d", "%s")}\n' % BC, pre, count=1, flags=re.S)
exec(pre)

GATES = (ART / "story-9-7-review.gates.log").read_text()
_, _, rev_gates = GATES.rpartition("# --- review re-run")
rev_exits = re.findall(r"exit=(\d+)", rev_gates)
assert rev_exits and set(rev_exits) == {"0"}, rev_exits
bc_res = sorted(set(re.findall(r"test result: ok\. (\d{4}) passed; 0 failed; (\d+) ignored", rev_gates)))
assert len(bc_res) == 1, bc_res
passed = bc_res[0][0]
MUT = (ART / "story-9-7-mutation.log").read_text().rpartition("# Review run")[2]
mut_rows = re.findall(r"^(.+?) \| (KILLED|SURVIVED)(?: \d+: (.*))?$", MUT, re.M)
killed = sum(1 for m in mut_rows if m[1] == "KILLED")
survivors = len(mut_rows) - killed

bar = "".join(f'<span style="width:{100 * v / tot:.2f}%" class="seg {c}" data-tip="{l}: {v} lines"></span>'
              for v, c, l in [(logic, "s1", "production logic"), (doc, "s2", "doc-comments"), (tst, "s3", "test code"), (other, "s4", "comments, blank lines, attributes")])
ranges = " ".join(f'<span class="chip">{REPO_NAME[k].replace("moonblokz-", "")} <code>{b}..{h}</code> <b class="okc">+{STAT[k][1]}</b>/<b class="delc">&minus;{STAT[k][2]}</b></span>' for k, (_, b, h) in REPOS.items())
header = f"""
<div class="eyebrow">Story review companion &middot; blockchain &middot; 2026-12-23</div>
<h1>Story 9.7 &mdash; after a failed switch, the next best branch: no block has to arrive first</h1>
<div class="chips">{ranges}</div>
<div class="chips"><span class="chip">production files <b>{pf}</b></span>
<span class="chip">all lines <b class="okc">+{all_add}</b> / <b class="delc">&minus;{all_del}</b> ({all_files} files)</span>
<span class="chip">blockchain tests <b>{bc_tests_before} &rarr; {bc_tests_after}</b> <code>#[test]</code></span>
<span class="chip">clippy new warnings <b>0</b></span><span class="chip">new <code>unsafe</code> <b>{unsafe_added}</b></span>
<span class="chip">public API unchanged</span><span class="chip">mutants <b>{killed} / {len(mut_rows)}</b> killed</span>
<span class="chip">PRs blockchain #73 &middot; KB #136 &middot; model #13</span></div>
<div class="lines"><div class="bar">{bar}</div>
<div class="legend"><span><i class="s1"></i>production logic {logic}</span><span><i class="s2"></i>doc-comments {doc}</span><span><i class="s3"></i>test code {tst}</span><span><i class="s4"></i>comments / blank / attributes {other}</span></div>
<p class="note">Only the production slice is shown as diffs; the test lines are tabulated in <a href="#tests">Tests</a>.</p></div>
<div class="callout info"><span class="sym">i</span><div><b>Reading order that works.</b> The diagram &rarr; the choices nobody decided &rarr; the procedures &rarr; the two worked figures &rarr; <code>switch.rs</code> &rarr; <code>acquisition.rs</code> &rarr; <code>proposer.rs</code>.</div></div>
"""

fp_src = part(R + "footprint", R + "at a glance").replace("story-9-5-", "story-9-7-")
fp_src = fp_src[:fp_src.index("fp_which = ")]
fp_src = fp_src.replace("json.loads(", "json.JSONDecoder().raw_decode(").replace(".read_text()) for k in", ".read_text())[0] for k in")
exec(fp_src)
assert FP == REV
def fpd(f):
    return " / ".join(f"{f(FPJ[('after', s)]) - f(FPJ[('before', s)]):+d}" for s in SCHEMES)
footprint = fp_table + f"""<p class="note">Measured with <code>footprint.py</code> on the node&rsquo;s release firmware, both sides in one build path, at the review heads
(<code>story-9-7-review-footprint/</code>). Static RAM {fpd(lambda j: j['node']['ram_static'])} B, flash {fpd(lambda j: j['node']['flash'])} B, peak stack {fpd(lambda j: j['node']['peak'])} B
(schnorr / bls-min-sig / bls-min-pk). No run on a board.</p>"""

exec(part("def box(t, tip", "glance = '<div"))
glance = '<div class="glance">' + "".join([
    lane("1 &middot; A block arrives", "admission.rs, compare_and_switch", [
        box("the heads this block valued", "connect_judged_side_block, connect_side_branches", "old", "existing"), arrow(),
        box("re-entry due?", "reentry_due: a read fault left the currency total or the vote engine unusable -> no walk now (DEC-579)", "dec", "yes: lane 3"), arrow("no"),
        box("best one outranks the head?", "switch_target: admissible heads only (FR21, FR22)", "dec"),
    ], [("ok", "no: nothing is read")]),
    lane("2 &middot; The switch and its retry", "switch.rs switch_with_retry", [
        box("walk to it in place", "switch_toward: undo down to the common ancestor, apply up", "old", "existing"), arrow(),
        box("how did it end?", "SwitchOutcome", "dec"), arrow("bad block"),
        box("original chain is back, bad block and all above it deleted", "delete_offender; the valid rest gets its own entry", "old", "existing"), arrow(),
        box("best of <b>all</b> side heads", "every entry of chain_heads, the valid rest included (DEC-574)", "new", "and again"),
    ], [("ok", "switched"), ("loc", "local failure: stop (DEC-575)")]),
    lane("3 &middot; Back to Collecting", "proposer.rs reenter_if_due", [
        box("leave Ready, look for a chain", "reenter_collecting = leave_ready + the acquisition drive", "old", "existing"), arrow(),
        box("recount failed again?", "build_active_set could not read a window block", "dec"), arrow("yes"),
        box("<code>leave_ready</code>", "nothing deleted; the next admission runs the pass again (DEC-579)", "new", "stay in Collecting"),
    ], [("ok", "no: Ready, one comparison with its retry")]),
    lane("4 &middot; A joiner&rsquo;s segment has a gap", "acquisition.rs", [
        box("node without a source at a + W", "SegmentUncovered (DEC-518)", "old", "existing"), arrow(),
        box("name a + W &minus; 1", "the lowest block that is certainly invalid (DEC-577)", "new", "not the tip"), arrow(),
        box("delete it and all above", "recover_from_failed_pass", "old", "existing"), arrow(),
        box("configuration gone too?", "another stored chain-config block is loaded (DEC-578)", "new"), arrow(),
        box("FR2 again", "every evidence verdict is followed by a new attempt", "new", "same call"),
    ], [("ok", "Ready on another branch"), ("loc", "none: Collecting")]),
]) + """</div><div class="gkey"><span><i class="k new"></i>new or changed in 9.7</span><span><i class="k dec"></i>decision point</span><span><i class="k old"></i>existing</span>
<span class="out ok">outcome</span><span class="out loc">goes on</span></div>
<p class="cap2">What happens after something fails: a switch (lanes 1 and 2), a re-entry (lane 3), a joining pass (lane 4). Hover a box for its function and rule.</p>"""

UD = [
    ("nob", "Which stored chain-config block replaces the lost one", "&mdash; &rarr; the first loadable one in slot order.", "nobody for this place; DEC-578 says &ldquo;another retained one&rdquo;. It is the restart&rsquo;s existing rule",
     "the lowest sequence; the next candidate&rsquo;s own", "one more pass: FR8&rsquo;s mismatch path adopts the candidate&rsquo;s configuration", "<code>a_joiner_that_loses_its_configuration_takes_the_retained_one</code> (one candidate only)"),
    ("half", "The reload runs after <b>every</b> evidence deletion, not only a coverage gap", "no reload &rarr; reload whenever the block that supplied the configuration goes.", "the Project Lead: DEC-578, option (c) rejected. Only the gap is tested",
     "a condition on the reason", "a stored block of a wrong chain is loaded; its signature is node #0&rsquo;s, so it is this chain&rsquo;s", "the coverage case; the other reasons share the line"),
    ("half", "A failed read of one head keeps the others waiting", "&mdash; &rarr; a better head that cannot be read ends the comparison, also when the retry has just freed a valid one.", "DEC-575 decided the stop; this order (evidence first, then a local failure) is its consequence",
     "skip the unreadable head", "the valid head waits for the next block on its branch", "<code>a_local_failure_ends_the_calls_comparison</code> for the first round; none for a later one"),
    ("half", "Up to all bad branches are walked in one call", "one walk per arriving block &rarr; as many as there are bad heads.", "D1 stated the cost: at most two failures per branch, 40 entries (AR-026)",
     "one retry per call", "a long call; the watchdog does not depend on it (DEC-431)", "attempts counted: <code>a_failed_switch_goes_on_to_the_next_ranked_head</code>"),
    ("dec", "After a failure every side head is compared", "the other heads of the same admission (never built) &rarr; all of <code>chain_heads</code>.", "the Project Lead: DEC-574; the model fails under the old wording and holds under this one",
     "DEC-193&rsquo;s list; the list plus the failed branch&rsquo;s rest", "the head depends on the order of arrival", "<code>the_failed_branchs_valid_rest_is_taken_in_either_order</code>"),
    ("dec", "A coverage gap deletes <code>H + 1</code> blocks or more", "the tip &rarr; the block at <code>a + W &minus; 1</code> and all above it.", "the Project Lead, against the author&rsquo;s first text: DEC-577",
     "the tip; an error variant of its own", "valid blocks deleted, if a valid chain could have a gap. It cannot: DEC-580", "<code>coverage_at_a_plus_w_refuses_an_uncovered_segment</code>, <code>every_window_around_a_cut_registration_is_covered</code>"),
    ("dec", "Two failed recounts in one call end in Collecting", "Ready with a stale total &rarr; Collecting until the next block.", "the Project Lead, at review: DEC-579", "stay Ready and re-enter at the next call; loop; leave it",
     "a valid block judged on a wrong total", "<code>a_second_failed_recount_ends_the_call_in_collecting</code>, at a join and a restart"),
]
LAB = {"nob": "nobody decided", "half": "implicit, argued", "dec": "decided"}
undecided = "<p class='note'>From the diff and the code. The undecided ones come first.</p>" + "".join(
    f'<div class="ud {k}"><div class="udh"><b>{t}</b><span class="badge">{LAB[k]}</span></div><dl><dt>before &rarr; after</dt><dd>{a}</dd><dt>who decided</dt><dd>{w}</dd><dt>alternatives</dt><dd>{al}</dd><dt>if it is wrong</dt><dd>{co}</dd><dt>pinned by</dt><dd>{te}</dd></dl></div>'
    for k, t, a, w, al, co, te in UD)

exec(part("def steps(items)", 'W_ = "bc'))
SW, AQ, PR = cards_mod.SW, cards_mod.AQ, cards_mod.PR
algos = (f"<h3>A1 &middot; Compare and switch <small>{cref(SW, 'compare_and_switch')} &middot; {cref(SW, 'switch_with_retry', 'retry')}</small></h3>" + steps([
    ("new", "A re-entry is due: stop. The root runs it (A2)."),
    ("unchanged", "Take the best admissible head among those this call valued. It must outrank the active head."),
    ("unchanged", "Walk to it in place."),
    ("new", "Restore failed, or a re-entry became due: return to Collecting, then compare once more, with this same retry."),
    ("new", "Switched, refused, or a local failure: stop."),
    ("new", "A bad block was deleted: take the best admissible head of <b>all</b> side heads and go to step 3."),
]) + f"<h3>A2 &middot; The end of a call <small>{cref(PR, 'reenter_if_due')}</small></h3>" + steps([
    ("unchanged", "No re-entry due: nothing."),
    ("unchanged", "Leave Ready, drop every derived value, look for a chain (FR2, FR3), value the side branches, compare (A1)."),
    ("new", "Due again: leave Ready. Nothing is deleted; the next admission tries again."),
]) + f"<h3>A3 &middot; Joining: a failed pass <small>{cref(AQ, 'run_processing_pass', 'pass')} &middot; {cref(AQ, 'recover_from_failed_pass', 'recovery')}</small></h3>" + steps([
    ("changed", "At <code>a + W</code> a registered node has no source: <code>Invalid</code> naming the block at <code>a + W &minus; 1</code>."),
    ("unchanged", "Delete the named block and all above it; repair the entries."),
    ("new", "The tentative configuration&rsquo;s block was among them: load another stored one."),
    ("changed", "Any <code>Invalid</code>: ask FR2 again, once per call; one more pass is possible for a different configuration (FR8). A local failure: stop, wait for the next admission."),
]) + table(["specification", "code"], [
    ["FR22: after a failure on evidence, the best of all valued side heads", "A1 step 6"], ["FR22: a local failure ends the comparison", "A1 step 5"],
    ["FR5: a check on a whole stretch names its last block", "A3 step 1"], ["DEC-390, DEC-579: no Ready node on a stale total", "A2 step 3"]]))


def sq(n, cls, tip):
    return f'<div class="sq {cls}" data-tip="{E(tip)}">{n}</div>'


def row(label, cells, note=""):
    return f'<div class="evr"><div class="evl">{label}</div><div class="evc">{"".join(cells)}</div><div class="evn">{note}</div></div>'


def pad(n):
    return ['<div class="sq pad"></div>'] * n


essence = ("<h3>One parent, three heads, one call</h3><div class='evb'>"
    + row("active chain", [sq(f"#{n}", "act", "active chain") for n in range(4)], "head #3 (<code>d3</code>), worth 0")
    + row("parent", pad(3) + [sq("#3", "newb", "g3 arrives last and connects the three heads")], "arrives last")
    + row("forged", pad(4) + [sq("#4", "goes", "claims 3000: tried first, refused, deleted")], "claims 3000: attempt 1, deleted")
    + row("forged", pad(4) + [sq("#4", "goes", "claims 2000: tried second, refused, deleted")], "claims 2000: attempt 2, deleted")
    + row("honest", pad(4) + [sq("#4", "own", "g4: tried third, becomes the head")], "attempt 3: the new head")
    + "</div><p class='cap2'>Before, the call ended after the first attempt and the honest #4 waited for a block of its own. Test <code>a_failed_switch_goes_on_to_the_next_ranked_head</code>, all 24 arrival orders; the attempts are counted.</p>"
    "<h3>A gap, and the configuration that went with it</h3><div class='evb'>"
    + row("shared", [sq(f"#{n}", "cfg" if n == 100 else "stay", "chain-config block, stays" if n == 100 else "stays") for n in range(97, 102)], "stays; #100 is a chain-config block")
    + row("bad branch", pad(5) + [sq(f"#{n}", "goes", "the configuration came from here" if n == 106 else "deleted") for n in range(102, 107)], "#102 leaves node #5 out; #106 supplied the configuration")
    + row("good branch", pad(5) + [sq(f"#{n}", "own", "the fork that lists every node") for n in range(102, 106)], "Ready on #105, same call")
    + "</div><p class='cap2'><code>W = 6</code>, <code>H = 3</code>, <code>a = 97</code>: the named block is #102 = <code>a + W &minus; 1</code>. Fetched from the top, #106 gave the configuration and goes; #100 gives it back. "
      "Without the reload the node stopped in Collecting. Test <code>a_joiner_that_loses_its_configuration_takes_the_retained_one</code>.</p>")
ex = ("<h3>The order of arrival no longer decides</h3>" + table(["order", "before", "now"], [
    ["valid #3, then the forged #4 on it", "#3 is the head; #4 is tried and deleted", "the same"],
    ["the forged #4, then #3", "#4 is tried and deleted; <b>#3 waits</b>, the old head stays", "#3 is the head"]])
    + "<p class='cap2'>Test <code>the_failed_branchs_valid_rest_is_taken_in_either_order</code>.</p>"
    "<h3>Two read faults in one call (RD2)</h3>" + table(["faults", "before", "now"], [
    ["none", "Ready", "Ready"], ["the recount at the Ready entry", "one re-entry, Ready, right total", "the same"],
    ["that one, and the recount of the re-entry", "<b>Ready with a total of 0</b> (the right one: 1 000 000 300)", "Collecting; the next block makes it Ready with the right total"]])
    + "<p class='cap2'>The figures are the review&rsquo;s probe run. Test <code>a_second_failed_recount_ends_the_call_in_collecting</code>, at a join and at a restart.</p>"
    "<h3>Can a valid chain have a gap? (RD3)</h3>" + table(["blocks a joiner holds from", "source of the last registered node (registered at <code>r</code>)"], [
    ["<code>a = r &minus; 1</code>, <code>a = r</code>", "the registration itself, until #(<code>r + W</code>) drops it"], ["<code>a = r + 1</code>, <code>a = r + 2</code>", "the balance block at <code>r + W</code>, which is mandatory there"]])
    + "<p class='cap2'>The chain has one node more than a balance block can list, so the one at #16 leaves this node out. All four joiners reach the chain&rsquo;s head. Test <code>every_window_around_a_cut_registration_is_covered</code>.</p>")
api = table(["item", "signature", "kind", "status"], [
    ["public API", "&mdash;", "public", "unchanged"],
    ["<code>switch_with_retry</code>", "<code>(&amp;mut self, [Option&lt;u32&gt;; 2]) -&gt; bool</code>", "crate-internal", "built"],
    ["<code>leave_ready</code>, <code>reenter_if_due</code>", "<code>(&amp;mut self)</code>", "crate-internal", "built (review)"],
    ["<code>switch_target</code>", "<code>impl IntoIterator&lt;Item = Option&lt;u32&gt;&gt;</code>", "crate-internal", "changed"],
    ["the log record of a reclaimed branch (FR64)", "&mdash;", "&mdash;", "Story 11.2"]])
STORY = (ART / "9-7-chain-switch-retry-fr58-residuals.md").read_text()
def md(s):
    return re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", re.sub(r"`([^`]+)`", r"<code>\1</code>", E(s, quote=False)))
AC_REQ = {1: ("the retry", "switch.rs switch_with_retry"), 2: ("the order of arrival does not decide", "switch.rs"), 3: ("when the retry stops", "switch.rs, proposer.rs"), 4: ("every trigger behaves the same", "compare_and_switch&rsquo;s callers"),
          5: ("a verdict on a segment names an invalid block", "acquisition.rs"), 6: ("the switch bound, verified", "reconciliation.rs"), 7: ("older residuals closed", "evidence.rs, forward.rs, tests"), 8: ("gates, mutation, footprint", "&mdash;")}
led = dict(re.findall(r"^\| AC(\d+) \| (.+) \|$", STORY, re.M))
assert set(map(int, led)) == set(AC_REQ), led.keys()
ac = table(["AC", "requires", "lives in", "tests"], [[str(n), r, w, md(led[str(n)])] for n, (r, w) in AC_REQ.items()])
finds = re.findall(r"^- \[(.)\] \[Review\]\[(\w+)\] (.+)$", STORY, re.M)
assert all(f[0] == "x" for f in finds)
review = (f"<p>Three reviewers (blind, edge cases, acceptance) on blockchain <code>68ba11a</code>: 4 decisions, 10 patches, 1 deferred. All decisions ratified, all patches applied. No reviewer found a fault in the retry rule.</p>"
    + table(["kind", "finding and resolution"], [[f'<span class="pill {"warnp" if k == "Decision" else ("tag" if k == "Defer" else "okp")}">{k.lower()}</span>', md(t)] for _, k, t in finds])
    + f"""<dl class="gates"><dt>gates</dt><dd>At the review head (blockchain <code>{BC}</code>): {len(rev_exits)} commands, all exit 0; {passed} passed, 0 failed, 1 ignored under each of the three schemes; clippy, fmt, Miri <code>init_</code>, the node-runtime suites and its thumbv6m build.</dd>
<dt>mutation</dt><dd>{killed} of {len(mut_rows)} killed. One survivor is the check without a test of its own (RD4: only a build with more than 65 536 node ids can tell); two are equivalent.</dd></dl>"""
    + "<details><summary>every mutant and its first killers</summary>" + table(["mutation", "result", "killed by"], [[E(a), b.lower(), ", ".join(f"<code>{x.strip()}</code>" for x in c.split(",")[:3]) if c else "&mdash;"] for a, b, c in mut_rows]) + "</details>")

exec(part(R + "files", R + "tests"))
ts = part("def collect_tests", "# a test with neither")
exec(ts.replace(' + collect_tests("cf")', ""))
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
kb = "<p>KB #136: DEC-574..580, PRD FR5 / FR22 / FR50 with index and summary, operating model, security model, risk register. Model #13: under the old wording (DEC-193) &ldquo;no admissible connected head is heavier than the active one&rdquo; fails, under DEC-574 it holds in random runs. The review&rsquo;s changes are not modelled: the model has no configuration block and no currency total.</p>"
CHECKS = ["<code>switch_with_retry</code>: only <code>Deleted</code> leads to another round.", "<code>marked[i + 1]</code> is the block at <code>a + W &minus; 1</code>.", "The reload stands after <code>on_blocks_deleted</code> and before the next FR2 choice.",
          "<code>reenter_after_failed_restore</code>: <code>leave_ready</code> clears <code>reentry_due</code>, so no call ends with it set.", "The one condition without a test is acceptable: <code>reentry_due</code> after a switch (RD4).",
          "The residual of DEC-575 is acceptable: after a local failure the other heads wait for their next block."]
checklist = "<ul class='check'>" + "".join(f"<li><label><input type='checkbox'> <span>{c}</span></label></li>" for c in CHECKS) + "</ul>"

exec(part("CSS = (ROOT", R + "identifiers"))
CSS += """.evb{margin:10px 0}.evr{display:grid;grid-template-columns:110px auto 1fr;gap:10px;align-items:center;margin:4px 0}.evc{display:flex;gap:4px}.evl{font-weight:600;font-size:13px}.evn{color:var(--muted);font-size:12.5px}
.evc .sq{width:38px;height:30px;display:flex;align-items:center;justify-content:center;border-radius:6px;font-family:var(--mono);font-size:12px;border:1.5px solid var(--faint)}
.evc .sq.pad{border:none;background:transparent}.evc .sq.act{background:var(--accent-soft);border-color:var(--accent)}.evc .sq.goes{background:var(--del-bg);border-color:var(--del-edge);text-decoration:line-through}
.evc .sq.own{background:var(--ok-soft);border:2px solid var(--ok)}.evc .sq.newb{border:2px dashed var(--accent)}.evc .sq.stay{background:var(--surface2)}.evc .sq.cfg{background:var(--accent-soft);border:2px solid var(--accent)}
"""
GLOSS = {f"DEC-{n}": t for n, t in {152: "an arriving block's own heads are compared first", 193: "the retry as first decided: the admission's other heads", 205: "a failed restore re-enters Collecting", 390: "a failed recount re-enters Collecting", 431: "the watchdog does not depend on a call's length",
    518: "coverage is checked at a + W", 553: "trigger 2 waits while UTXOs saturate the chain", 567: "another chain-config block replaces the evicted tentative one", 574: "after a failed switch every valued side head is compared", 575: "a local failure ends the comparison",
    576: "no repair rule for a differing branch value", 577: "a coverage gap names the block at a + W - 1", 578: "a lost tentative configuration is reloaded", 579: "a second failed recount ends in Collecting", 580: "a waiting trigger 2 leaves no gap"}.items()}
GLOSS |= {f"AC{n}": re.sub("&rsquo;", "'", r) for n, (r, _) in AC_REQ.items()}
FRX = git(ROOT / "moonblokz-info", "show", "HEAD:moonblokz-blockchain-prd-fr-index.md")
tail = G5[G5.index('for fr, subj in re.findall(r"^'):]
tail = tail.replace("story-9-5", "story-9-7").replace("Story 9.5", "Story 9.7").replace("the FR51 carry-forward path", "the retry after a failed switch").replace('"; review gates:", rev_state', '""')
tail = tail.replace('    ("examples", "Worked examples", ex, True),\n', "").replace('    ("api", "API surface", api, True),', '    ("examples", "Worked examples", ex, True),\n    ("api", "API surface", api, True),')
exec(tail)

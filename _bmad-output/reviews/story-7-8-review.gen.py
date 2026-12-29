#!/usr/bin/env python3
"""Generates story-7-8-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 7.8,
Deferred-first FR33 capacity eviction (DEC-383, DEC-394), after its code
review (RD1 (c) -> DEC-395: a Deferred arrival is own only by a signer
relation; 23 patches).

Code lines come verbatim from git (`main..story-7-8-deferred-first-eviction`
in moonblokz-mempool, production part only; the blockchain branch holds tests
only). Footprint numbers come from story-7-8-review.footprint.json (main and
branch, same checkout path). Worked-example counts are the class counts the
tests assert (named in each caption).
Run: python3 -I story-7-8-review.gen.py
"""
import html, json, re, subprocess

WS = __file__.rsplit("/", 1)[0]
MP = WS + "/moonblokz-mempool"
BC = WS + "/moonblokz-blockchain"
OUT = WS + "/story-7-8-review.html"
FPJ = WS + "/story-7-8-review.footprint.json"
BR = "story-7-8-deferred-first-eviction"


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo] + list(args), text=True)


BASE = {r: git(r, "rev-parse", "--short", "main").strip() for r in (MP, BC)}
HEAD = {r: git(r, "rev-parse", "--short", BR).strip() for r in (MP, BC)}


def ent(s):
    """HTML-escape, then every non-ASCII glyph as an entity."""
    s = html.escape(s, quote=True)
    return "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in s)


# ---- production hunks (before `mod tests`) -------------------------------
diff = git(MP, "diff", "-U3", "main.." + BR, "--", "src/lib.rs")
hunks, cur = [], None
for line in diff.splitlines():
    if line.startswith("@@"):
        cur = {"head": line, "lines": []}
        hunks.append(cur)
    elif cur is not None and not line.startswith(("diff ", "index ", "--- ", "+++ ")):
        cur["lines"].append(line)
prod = [h for h in hunks if "mod tests" not in h["head"]]
assert len(prod) == 9, [h["head"] for h in prod]

TIPS = {
    "const STAGES": "FR33's four victim classes in eviction order, (is_own, is_deferred): non-own Deferred, non-own ordinary, own Deferred, own ordinary (DEC-383).",
    "if !self.evict_for(": "Every full-pool admission goes through the one staged routine; the arrival's ownership and marker pick its path.",
    "let arriving_is_own = is_own_transaction(&tx, self.own_node_id, !is_deferred);": "DEC-395: a Deferred arrival is own only by a signer relation; a balance output to the local node counts only for an ordinary arrival.",
    "let pick = (self.prng.next_u64() % draws as u64) as usize;": "u64 arithmetic: the same victims on the 32-bit node and a 64-bit host for one seed (review P1).",
    "if pick == count {": "The extra draw value is the arrival itself: refused, evictions made so far stand (DEC-082, DEC-394).",
    "while count > 0 && !self.has_room_for(tx_len) {": "An empty class is left without a draw; the count is read once per class and decremented (review P5).",
    "count -= 1;": "Each eviction removed exactly one entry of this class.",
    "let is_own = entry.is_own": "DEC-395: on promotion the entry takes the full DEC-081 class (a receiver relation counts again).",
    "by_receiver": "DEC-395: the receiver clause applies only when the caller asks for it (an ordinary arrival, or a promotion).",
    "fn evict_for(": "Returns whether the arrival now fits; a refusal keeps the evictions already made (DEC-394).",
    "(true, _) => (STAGES.len(), STAGES.len()),": "Own arrival, Deferred or not: walks all four classes and never joins a draw, so it is always admitted.",
    "(false, false) => (STAGES.len(), 1),": "Non-own ordinary arrival: walks all four classes, joins the draws from the non-own ordinary class (index 1) on; never drawn against the junk class.",
    "(false, true) => (1, 0),": "Non-own Deferred arrival: walks only the non-own Deferred class and joins its draws; refused when the class runs out.",
    "let draws = count + usize::from(stage >= joins_from);": "count + 1 when the arrival joins this class's draw; the extra value is the arrival itself.",
    "let Some(slot) = self.nth_in(class_own, class_deferred, pick) else {": "Unreachable after the explicit pick == count check (review P4).",
    "self.has_room_for(tx_len)": "After the walk: a Deferred arrival whose class ran out (by bytes, with slots free) is refused here.",
    "fn count_in(": "Entries of one class: a linear scan of the index, as the old count_*_slots.",
    "fn nth_in(": "Slot of the n-th entry of one class in slot order; None past its last (the arrival).",
    "fn evict_for_non_own_arriving(": "Removed: the old Case 1 (non-own arrival in every draw, non-own then own).",
    "fn evict_for_own_arriving(": "Removed: the old Case 2 (drain non-own, then own).",
}


def card_lines(h):
    out = []
    for raw in h["lines"]:
        kind = {"+": "add", "-": "del"}.get(raw[:1], "ctx")
        code = raw[1:] if raw[:1] in "+- " else raw
        tip = next((t for k, t in TIPS.items() if k in code and kind != "ctx"), None)
        t = ' data-tip="%s"' % ent(tip) if tip else ""
        out.append('<div class="cl %s"%s>%s</div>' % (kind, t, ent(code) or "&#8203;"))
    return "\n".join(out)


def card(kicker, title, tags, what, why, h, callout=""):
    tg = "".join('<span class="tag %s" data-tip="%s">%s</span>' % (c, ent(tt), ent(t)) for c, t, tt in tags)
    return f"""<div class="card"><div class="kick">{ent(kicker)}</div><h3><code>{ent(title)}</code></h3><div class="tags">{tg}</div>
<dl><dt>What</dt><dd>{what}</dd><dt>Why / where it runs</dt><dd>{why}</dd></dl>{callout}
<div class="cap">moonblokz-mempool/src/lib.rs {ent(h['head'].split('@@')[1].strip())}</div><div class="code">{card_lines(h)}</div></div>"""


# ---- footprint -----------------------------------------------------------
fp = json.load(open(FPJ))
fprows = []
for s in ("schnorr", "bls-min-sig", "bls-min-pk"):
    a, b = fp[s]["main"], fp[s]["branch"]
    rows = [
        ("binary size (node flash)", a["node"]["flash"], b["node"]["flash"]),
        ("RAM without stack", a["node"]["ram_static"] - a["node"]["core1_stack"], b["node"]["ram_static"] - b["node"]["core1_stack"]),
        ("Core 1 stack reservation", a["node"]["core1_stack"], b["node"]["core1_stack"]),
        ("node stack peak (blockchain task)", a["node"]["peak"], b["node"]["peak"]),
    ] + [("blockchain stack: " + k, a["blockchain"]["stack"][k], b["blockchain"]["stack"][k]) for k in a["blockchain"]["stack"]] + [
        ("264 KB budget margin", a["budget"]["margin"], b["budget"]["margin"]),
        ("max_nodes that fit", a["budget"]["max_nodes_fit"], b["budget"]["max_nodes_fit"]),
    ]
    for name, x, y in rows:
        d = y - x
        cls = "" if d == 0 else ("grow" if (d > 0) != (name.startswith(("264", "max_nodes"))) else "shrink")
        fprows.append(f'<tr><td>{s}</td><td>{ent(name)}</td><td class="n">{x:,}</td><td class="n">{y:,}</td><td class="n {cls}">{d:+,}</td></tr>')
fr = fp["frames_schnorr_prologue"]
for k in fr["main"]:
    x, y = fr["main"][k], fr["branch"][k]
    d = y - x
    fprows.append(f'<tr><td>schnorr</td><td>frame of {ent(k)} (prologue; try_add / evict_for / settle_deferred inline here)</td><td class="n">{x:,}</td><td class="n">{y:,}</td><td class="n {"grow" if d > 0 else ""}">{d:+,}</td></tr>')

# ---- line breakdown ------------------------------------------------------
tot = logic = doc = tests = other = 0
intest = False
for line in diff.splitlines():
    if line.startswith("diff --git"):
        intest = False
    if "mod tests" in line:
        intest = True
    if line.startswith("@@") or not line.startswith("+") or line.startswith("+++"):
        continue
    tot += 1
    body = line[1:].strip()
    if intest:
        tests += 1
    elif body.startswith(("///", "//!")):
        doc += 1
    elif body.startswith("//") or body == "" or body.startswith("#["):
        other += 1
    else:
        logic += 1
dels = sum(1 for l in diff.splitlines() if l.startswith("-") and not l.startswith("---"))
bcstat = git(BC, "diff", "--shortstat", "main.." + BR).strip()

bar = "".join(f'<span style="flex:{n};background:var({c})" data-tip="{t}: {n}"></span>' for n, c, t in
              ((logic, "--accent", "production logic"), (doc, "--warn", "doc-comments"), (tests, "--ok", "test code"), (other, "--faint", "comments / blank / attributes")))

undecided = [
    ("nobody (story AC1, written at create-story)", "An empty class is skipped without a draw.",
     "Before: Case 1 / Case 2 drew only from non-empty sets, but there were only two sets. After: four classes; an empty one consumes no PRNG value.",
     "Draw anyway (one wasted value per empty class) &mdash; would shift every eviction sequence even in pools without Deferred entries.",
     "Only replay identity with pre-7.8 sequences; eviction is non-consensus (DEC-090), so a wrong choice costs nothing on the network.",
     "a_deferred_arrival_without_non_own_deferred_is_refused (PRNG twin compare); mutant M9 killed; every pre-7.8 eviction test unchanged."),
    ("nobody (implementation)", "The own arrival's defensive fallback now refuses.",
     "Before: Case 2 called insert_tx even if draining all left no room (unreachable: COMPACT_BYTES &ge; MAX_BLOCK_SIZE). After: the shared final has_room_for check returns Rejected.",
     "Keep the unconditional insert (it panics on a byte overrun, or returns Rejected on a missing slot).",
     "None reachable: draining all four classes empties the pool. The check is load-bearing only for the Deferred arrival (next row).",
     "a_deferred_arrival_into_a_byte_full_pool_is_refused (mutant M12)."),
    ("nobody (story AC1, written at create-story; carried into DEC-383's KB text)", "&ldquo;Deferred&rdquo; is the entry's live marker at the draw.",
     "Includes entries FR32 step (2) marked Deferred (competing UTXO variant, DEC-366), switch re-adds (DEC-309), scan-pending admissions (DEC-373); an FR15-promoted entry counts as ordinary.",
     "Freeze the class at admission (a stored bit) &mdash; extra state, and a promoted entry would stay in the junk class.",
     "Wrong class order for re-judged entries.",
     "the_scan_flag_survives_eviction (marker flipped in place); class tests read is_deferred directly."),
    ("nobody (implementation)", "A Deferred arrival into a byte-full pool with free slots is refused by the final room check.",
     "New path: the non-own Deferred class empty or exhausted, bytes still short, a slot free.",
     "None open: without the check insert_tx would write past byte_usage.",
     "A buffer overrun (panic) on the node.",
     "a_deferred_arrival_into_a_byte_full_pool_is_refused; mutant M12 survived the first pass and was killed after this test was added."),
    ("DEC-395 (code review RD1 (c))", "A Deferred arrival is own only by a signer relation; promotion restores the full class.",
     "Before: a balance output naming the local node made any complex transaction own (DEC-081), so free Deferred junk naming ~130 receivers was always admitted on each and drained every ordinary entry. After: for a Deferred arrival only the initializer or a balance-input initializer counts; settle_deferred recomputes the full class on promotion.",
     "Own Deferred arrivals walk only the Deferred classes (breaks the own re-add safety net); keep DEC-081 with an open item; the verified bit (re-adds are unverified too).",
     "DEC-383 bypassable per named node.", "a_deferred_arrival_is_own_only_by_a_signer_relation; mutants M16&ndash;M19."),
    ("code review P1 (implementation fix)", "Draws use u64 arithmetic.",
     "Before (and in 2.2): next_u64() as usize % n, which truncates to 32 bits on thumbv6m. After: next_u64() % n as u64, the same victims on the node and on a 64-bit host.",
     "Keep the truncation (host replay of a node log diverges).", "FR63 replay across targets.", "none on the host (equivalent there); by construction."),
    ("DEC-394 (D1 (a))", "A refused Deferred arrival keeps the evictions it already made.",
     "As DEC-082 for a drawn arrival.", "A feasibility pre-check (rejected in DEC-394).",
     "Honest Deferred entries lost for nothing in a byte-full corner.", "a_refused_deferred_arrival_keeps_its_evictions, an_ordinary_arrival_drawn_later_keeps_its_evictions."),
    ("DEC-383 + D2 (a)", "A non-own switch re-add never displaces an ordinary entry, and is not retried after the forward walk frees room.",
     "Before: the re-add drew against every non-own entry.", "D2 (b): re-adds evict like ordinary arrivals (rejected).",
     "A leaving-only non-own transaction dropped on most nodes; its initializer keeps it.", "a_restore_readd_never_displaces_an_ordinary_entry (blockchain)."),
]
undecided_html = "".join(
    f'<div class="ud {"nob" if who.startswith("nobody") else "dec"}"><div class="udh"><span class="pill {"risk" if who.startswith("nobody") else "ok"}">{who}</span> <b>{title}</b></div>'
    f'<dl><dt>Before &rarr; after</dt><dd>{ba}</dd><dt>Alternatives</dt><dd>{alt}</dd><dt>If wrong</dt><dd>{cons}</dd><dt>Pinned by</dt><dd>{test}</dd></dl></div>'
    for who, title, ba, alt, cons, test in undecided)

tests_rows = [
    ("an_ordinary_arrival_evicts_non_own_deferred_first", "crate", "An ordinary non-own arrival takes non-own Deferred entries first and is never refused while one remains (64 seeds).", "AC2"),
    ("an_ordinary_arrival_meets_own_deferred_before_own_ordinary", "crate", "In an own-only pool the arrival takes an own Deferred entry before any own ordinary one, and is refused for some seed (it joins the draw).", "AC2"),
    ("a_deferred_arrival_without_non_own_deferred_is_refused", "crate", "No non-own Deferred entry: refused, pool identical, no PRNG value consumed (64 seeds).", "AC3"),
    ("a_deferred_arrival_into_a_byte_full_pool_is_refused", "crate", "Byte-full pool with free slots, no non-own Deferred entry: refused, pool unchanged, no PRNG value consumed.", "AC3"),
    ("a_deferred_arrival_draws_only_among_non_own_deferred", "crate", "Only non-own Deferred entries are drawn; refused for some seed, admitted for another.", "AC3"),
    ("an_own_arrival_drains_the_classes_in_order", "crate", "Own ordinary and own Deferred arrivals: per-arrival class counts follow the order exactly.", "AC4"),
    ("a_large_own_arrival_evicts_across_classes_in_order", "crate", "One own arrival needing &ge;3 evictions by bytes removes a class-order prefix.", "AC4"),
    ("a_refused_deferred_arrival_keeps_its_evictions", "crate", "A large non-own Deferred arrival evicts the non-own Deferred entries as it goes and is refused; only that class is touched (DEC-394).", "AC3, review P8"),
    ("an_ordinary_arrival_drawn_later_keeps_its_evictions", "crate", "An ordinary arrival takes the non-own Deferred entry, is then drawn in a later class, and the eviction stands.", "AC2, review P8"),
    ("a_large_own_deferred_arrival_evicts_across_classes_in_order", "crate", "One own Deferred arrival by bytes crosses ND, NO, OD into OO in order and is admitted.", "AC4, review P9"),
    ("a_deferred_arrival_is_own_only_by_a_signer_relation", "crate", "A Deferred complex paying the local node is non-own (refused in a pool without non-own Deferred entries), stored non-own, own again on promotion; ordinary keeps DEC-081.", "DEC-395"),
    ("a_junk_flood_never_displaces_an_ordinary_entry", "crate", "200 junk arrivals: the ordinary count never drops; a real arrival evicts junk.", "rationale"),
    ("class_eviction_is_deterministic", "crate", "Same seed, all four arrival kinds &rarr; identical pools; another seed differs.", "AC6"),
    ("the_scan_flag_survives_eviction (updated)", "crate", "Case 1 now uses a pool with non-own Deferred entries (a Deferred arrival into an ordinary pool is refused).", "AC7.8"),
    ("a_junk_flood_never_displaces_an_ordinary_entry", "blockchain", "Unknown-initializer junk through receive_transaction: Deferred / Rejected, ordinary entries stay, a valid transfer is Accepted.", "AC7 bc 1"),
    ("a_restore_runs_through_the_step_pair_without_a_journal (updated)", "blockchain", "Half the fillers non-own Deferred, so x3's non-own re-add has entries to draw against.", "AC7 bc 2"),
    ("a_restore_readd_never_displaces_an_ordinary_entry", "blockchain", "All-ordinary pool: x3's re-add refused, every surviving filler stays, one slot left free after z3's re-apply.", "AC5, D2"),
]
tests_html = "".join(f"<tr><td><code>{ent(n)}</code></td><td>{r}</td><td>{d}</td><td>{a}</td></tr>" for n, r, d, a in tests_rows)

ac_rows = [
    ("AC1", "Class order ND &rarr; NO &rarr; OD &rarr; OO; empty class no draw; one routine, two helpers", "evict_for, count_in, nth_in, STAGES", "all class tests; M1, M2, M9"),
    ("AC2", "Ordinary non-own arrival: ND without it, then with it", "evict_for (false, false) =&gt; (4, 1)", "an_ordinary_arrival_*; M6, M8"),
    ("AC3", "Deferred non-own arrival: ND with it, else refused", "evict_for (false, true) =&gt; (1, 0); final has_room_for", "a_deferred_arrival_*; M5, M12, M13"),
    ("AC4", "Own arrival always admitted, drains in order", "evict_for (true, _) =&gt; (4, 4)", "an_own_arrival_*, a_large_own_*; M7, M10"),
    ("AC5", "Switch re-adds are Deferred arrivals", "unchanged readd_to_mempool (passes is_deferred = true)", "blockchain restore tests"),
    ("AC6", "Determinism, uniform within a class", "seeded prng, nth_in slot order", "class_eviction_is_deterministic"),
    ("AC7", "Tests + mutation", "21/21 mutants killed after the review (story-7-8-review.mutation.log)", "&mdash;"),
    ("AC8", "Measurements", "story-7-8-review.footprint.json", "node flash +108 / +108 / +100 B, RAM / peaks 0; frames +16 / +8 B"),
    ("AC9", "Gates", "story-7-8-review.gates.log", "all green"),
    ("AC10", "KB", "moonblokz-info #102", "DEC-383, DEC-394, DEC-395; FR14/31/32/33/56, digest, op model, ARCH §6.8, glossary".replace("§", "&sect;")),
]
ac_html = "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td><td>{d}</td></tr>" for a, b, c, d in ac_rows)

h1, h2, h3, h3b, h4, h5, h6, h7, h8 = prod
cards = "".join([
    card("added", "evict_for, count_in, nth_in (replace evict_for_non_own_arriving, evict_for_own_arriving and four helpers)",
         [("add", "class order", "DEC-383"), ("add", "no pre-check", "DEC-394")],
         "One staged routine walks the four classes of <code>STAGES</code>. The arrival's ownership and marker give how many classes it walks and from which class on it joins the draw. A draw over <code>count + 1</code> values whose last value is the arrival refuses it.",
         "Called from <code>try_add</code> whenever the pool is full; the blockchain reaches it from FR14 intake (<code>classify_and_admit</code>) and FR32 step (1) (<code>readd_to_mempool</code>).", h5,
         '<div class="callout warn">&#9650; Verify the stage table: an ordinary non-own arrival must <b>not</b> join the non-own Deferred draw (index 0), and a Deferred non-own arrival must stop after index 0. Mutants M5, M6, M8, M13 pin each value.</div>'),
    card("modified", "try_add (doc)", [("mod", "docs", "FR33")],
         "The Case 1 / Case 2 description gives way to a pointer at the class rule.",
         "FR31's add operation.", h3),
    card("modified", "try_add (dispatch)", [("mod", "dispatch", "FR33")],
         "The two-way own / non-own dispatch becomes one call; a refusal returns <code>Rejected</code> before <code>insert_tx</code>.",
         "Every full-pool admission.", h4),
    card("modified", "try_add (arrival class)", [("mod", "signer-only own", "DEC-395")],
         "A Deferred arrival is classified without the balance-output receiver clause.",
         "Closes the review's RD1: free Deferred junk naming the local node as a receiver stays non-own.", h3b),
    card("modified", "settle_deferred", [("mod", "promotion restores class", "DEC-395")],
         "On FR15 promotion the entry takes the full DEC-081 class.",
         "FR15's settlement (Story 7.5); an incoming payment that arrived Deferred regains its own protection once includable.", h6),
    card("modified", "is_own_transaction (doc)", [("mod", "docs", "DEC-395")], "Documents the new <code>by_receiver</code> flag.", "Classification policy.", h7),
    card("modified", "is_own_transaction", [("mod", "receiver clause gated", "DEC-395")],
         "The balance-output receiver clause applies only with <code>by_receiver</code>.",
         "Called by <code>try_add</code> (<code>!is_deferred</code>) and <code>settle_deferred</code> (<code>true</code>).", h8),
    card("added", "STAGES, AddResult docs", [("add", "victim classes", "DEC-383")],
         "The class order as a const table; <code>AddResult::Rejected</code>'s doc names the new refusal.", "Read by <code>evict_for</code> and by the tests (<code>class_counts</code>).", h2),
    card("modified", "crate header", [("mod", "docs", "")], "One sentence for Story 7.8.", "Crate documentation.", h1),
])

mermaid = """flowchart TD
  I1["blockchain: classify_and_admit (FR14 intake)"] --&gt; T
  I2["blockchain: readd_to_mempool (FR32 step 1, Deferred)"] --&gt; T
  T["try_add"] --&gt;|room| INS["insert_tx: Admitted"]
  T --&gt;|full| E["evict_for: arrival kind"]
  E --&gt;|own| S4["walk ND, NO, OD, OO - never drawn"]
  E --&gt;|non-own ordinary| S3["ND without arrival, then NO, OD, OO with arrival"]
  E --&gt;|non-own Deferred| S1["ND with arrival only"]
  S4 --&gt; L["per class: count = 0 skips, else draw pick in count or count+1"]
  S3 --&gt; L
  S1 --&gt; L
  L --&gt;|pick = count| R["Rejected (FR14: Rejected, capacity outcome)"]
  L --&gt;|entry| EV["evict_slot + compact, repeat until it fits"]
  EV --&gt; F["walk done: has_room_for?"]
  F --&gt;|yes| INS
  F --&gt;|no| R
  classDef new fill:var(--accent-soft),stroke:var(--accent);
  class E,S4,S3,S1,L,F new;"""

page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 7.8 review</title>
<style>
:root{{--bg:#eaeef4;--surface:#ffffff;--surface2:#f4f6fa;--ink:#1a2130;--muted:#5b6676;--faint:#8a94a4;--border:#d9dfe9;--accent:#4a5fd6;--accent-soft:#e7eafb;
--add-bg:#e4f5ea;--add-edge:#1f9350;--add-ink:#1f9350;--del-bg:#fdeaea;--del-edge:#d64545;--del-ink:#d64545;--warn:#b7791f;--risk:#c23b3b;--ok:#1f9350;
--ui:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;--mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace}}
@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]){{--bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;--faint:#6b7687;--border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;
--add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;--del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;--warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a}}}}
:root[data-theme="dark"]{{--bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;--faint:#6b7687;--border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;
--add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;--del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;--warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a}}
*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--ink);font:14px/1.55 var(--ui)}}
nav{{position:fixed;top:0;left:0;bottom:0;width:220px;padding:18px 14px;overflow:auto;background:var(--surface);border-right:1px solid var(--border)}}
nav a{{display:block;color:var(--muted);text-decoration:none;padding:4px 8px;border-radius:6px;font-size:13px}}nav a.active{{background:var(--accent-soft);color:var(--accent)}}
main{{margin-left:220px;padding:24px 32px;max-width:1200px}}@media (max-width:800px){{nav{{display:none}}main{{margin-left:0;padding:16px}}}}
section{{background:var(--surface);border:1px solid var(--border);border-radius:10px;padding:18px 22px;margin:0 0 18px;box-shadow:0 1px 2px rgba(0,0,0,.04)}}
h1{{font-size:22px;margin:0 0 6px}}h2{{font-size:17px;margin:0 0 12px}}h3{{font-size:14px;margin:4px 0}}
.chips span{{display:inline-block;background:var(--surface2);border:1px solid var(--border);border-radius:99px;padding:2px 10px;margin:2px 4px 2px 0;font-size:12px}}
table{{border-collapse:collapse;width:100%;font-size:13px}}th,td{{border-bottom:1px solid var(--border);padding:5px 8px;text-align:left;vertical-align:top}}th{{background:var(--surface2);position:sticky;top:0}}
td.n{{text-align:right;font-variant-numeric:tabular-nums;font-family:var(--mono)}}td.grow{{color:var(--warn)}}td.shrink{{color:var(--ok)}}
.bar{{display:flex;height:10px;border-radius:4px;overflow:hidden;margin:6px 0}}
.card{{border:1px solid var(--border);border-radius:8px;margin:14px 0;overflow:hidden}}.card>*:not(.code){{margin-left:14px;margin-right:14px}}
.kick{{text-transform:uppercase;letter-spacing:.08em;font-size:11px;color:var(--muted);margin-top:10px}}
.tag{{display:inline-block;font-size:11px;border-radius:4px;padding:1px 6px;margin-right:4px;background:var(--accent-soft);color:var(--accent)}}
dl{{display:grid;grid-template-columns:150px 1fr;gap:2px 10px;font-size:13px}}dt{{color:var(--muted)}}dd{{margin:0}}
.cap{{font-family:var(--mono);font-size:11px;color:var(--muted);margin-top:8px}}
.code{{overflow-x:auto;background:var(--surface2);border-top:1px solid var(--border);padding:6px 0}}
.cl{{font-family:var(--mono);font-size:12.5px;line-height:1.62;white-space:pre;padding:0 16px 0 34px;position:relative;border-left:3px solid transparent}}
.cl::before{{position:absolute;left:12px;color:var(--faint)}}.cl.ctx::before{{content:" "}}
.cl.add{{background:var(--add-bg);border-left-color:var(--add-edge)}}.cl.add::before{{content:"+";color:var(--add-ink);font-weight:700}}
.cl.del{{background:var(--del-bg);border-left-color:var(--del-edge)}}.cl.del::before{{content:"\\2212";color:var(--del-ink);font-weight:700}}
.cl[data-tip]{{cursor:help}}.cl[data-tip]::after{{content:"\\25CF";position:absolute;right:12px;color:var(--accent);font-size:8px;opacity:.6}}
.callout{{border-left:4px solid var(--warn);background:var(--surface2);padding:8px 12px;margin:10px 14px;font-size:13px}}
.pill{{font-size:11px;border-radius:99px;padding:1px 8px;color:#fff}}.pill.risk{{background:var(--risk)}}.pill.ok{{background:var(--ok)}}
.ud{{border:1px solid var(--border);border-radius:8px;padding:8px 12px;margin:8px 0}}.ud.nob{{border-left:4px solid var(--risk)}}.ud.dec{{border-left:4px solid var(--ok)}}
.strip{{display:flex;gap:4px;flex-wrap:wrap;margin:6px 0}}.cell{{min-width:46px;text-align:center;padding:4px 6px;border-radius:5px;font-family:var(--mono);font-size:12px;border:1px solid var(--border)}}
.nd{{background:var(--del-bg)}}.no{{background:var(--accent-soft)}}.od{{background:#f6ecd6}}.oo{{background:var(--add-bg)}}
:root[data-theme="dark"] .od{{background:#33291a}}@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]) .od{{background:#33291a}}}}
.mermaid-out svg{{max-width:100%;height:auto}}pre.mermaid{{display:none}}pre.mermaid.failed{{display:block;white-space:pre-wrap}}
#tip{{position:fixed;z-index:9;max-width:420px;background:var(--ink);color:var(--bg);font-size:12px;padding:6px 9px;border-radius:6px;pointer-events:none;display:none}}
label.done{{text-decoration:line-through;color:var(--muted)}}
</style></head><body>
<nav><b>Story 7.8</b><a href="#fp">Footprint</a><a href="#glance">At a glance</a><a href="#undecided">Nobody decided</a><a href="#algo">Algorithm</a><a href="#examples">Worked examples</a><a href="#review">Code review</a><a href="#ac">AC &harr; code &harr; test</a><a href="#code">moonblokz-mempool</a><a href="#tests">Tests and mutants</a><a href="#check">Checklist</a></nav>
<main>
<section><h1>Story 7.8 &mdash; Deferred-first FR33 capacity eviction</h1>
<div class="chips"><span>mempool {BASE[MP]}..{HEAD[MP]}</span><span>blockchain {BASE[BC]}..{HEAD[BC]} (tests: {ent(bcstat)})</span><span>1 file, +{tot} / &minus;{dels}</span><span>crate tests 43 &rarr; 56</span><span>blockchain tests 728 &rarr; 730</span><span>clippy: 0 new warnings</span><span>new unsafe: 0</span><span>public API: unchanged</span><span>mutants 21/21 killed</span><span>review: 1 decision, 23 patches</span></div>
<div class="bar">{bar}</div><div style="font-size:12px;color:var(--muted)">Added lines: production logic {logic} &middot; doc-comments {doc} &middot; test code {tests} &middot; comments/blank/attributes {other}. Only the production slice is rendered as diffs; tests are tabulated.</div>
<p><b>Reading order that works:</b> the diagram, then the &ldquo;nobody decided&rdquo; panel, then the <code>evict_for</code> card. The rule itself was ratified by the Project Lead (the Deferred-first rule, DEC-383; no pre-check, DEC-394).</p></section>

<section id="fp"><h2>Node footprint</h2><p style="font-size:12px;color:var(--muted)">Measured by <code>footprint.py --scheme S --json</code> on the node's own build (the blockchain task pool), <code>main</code> vs the branch, same checkout path. Bytes.</p>
<div style="overflow-x:auto"><table><tr><th>scheme</th><th>row</th><th>before</th><th>after</th><th>change</th></tr>{"".join(fprows)}</table></div></section>

<section id="glance"><h2>At a glance</h2>
<pre class="mermaid">{mermaid}</pre><div class="mermaid-out"></div>
<p style="font-size:12px;color:var(--muted)">FR33 now: a full pool sends every arrival through one staged walk over four victim classes (accented = new in 7.8). The blockchain callers are unchanged; they already pass the Deferred marker.</p></section>

<section id="undecided"><h2>Algorithmic changes nobody decided</h2><p style="font-size:13px">Undecided first (red edge), then the ones a decision fixed (green edge).</p>{undecided_html}</section>

<section id="algo"><h2>Implemented algorithm &mdash; <code>evict_for</code></h2><ol>
<li><b>[new]</b> Classify the arrival (a Deferred one is own only by a signer relation, DEC-395): own &rarr; walks 4 classes, joins none; non-own ordinary &rarr; walks 4, joins from class 2 (non-own ordinary); non-own Deferred &rarr; walks 1 (non-own Deferred), joins it. <i>(was: two functions, own vs non-own, marker ignored)</i></li>
<li><b>[changed]</b> For each walked class in order ND, NO, OD, OO: count the class once (index scan, &le; MAX_ENTRIES); while it is non-empty and the arrival does not fit, <code>pick = prng_u64 % (count + joins)</code> (an empty class: <b>no draw</b>).</li>
<li><b>[unchanged]</b> <code>pick == count</code> &rarr; refused (evictions made so far stand); else evict the pick-th entry of the class in slot order, compact (O(entries&sup2;), as before) and decrement the count.</li>
<li><b>[new]</b> After the walk: fits &rarr; <code>insert_tx</code>; else refused (a Deferred arrival whose class ran out).</li></ol>
<p style="font-size:13px">Specification side by side: PRD FR33's new &ldquo;Victim classes&rdquo; + Cases 1&ndash;3 (moonblokz-info #102) match steps 1&ndash;4 one to one.</p></section>

<section id="examples"><h2>Worked examples</h2>
<h3>1. Own ordinary arrivals into a pool of two per class</h3>
<p style="font-size:13px">Class counts [ND, NO, OD, OO] after each arrival, as <code>an_own_arrival_drains_the_classes_in_order</code> asserts for 32 seeds:</p>
<div class="strip">{"".join(f'<span class="cell" data-tip="after arrival {i}">{ent(str(c))}</span>' for i, c in enumerate([[2,2,2,2],[1,2,2,3],[0,2,2,4],[0,1,2,5],[0,0,2,6],[0,0,1,7],[0,0,0,8],[0,0,0,8]]))}</div>
<h3>2. Junk flood</h3><p style="font-size:13px">4 non-own ordinary entries, then 200 non-own Deferred arrivals (<code>a_junk_flood_never_displaces_an_ordinary_entry</code>, crate): the first 4 fill the free slots &rarr; [4, 4, 0, 0]; every later one draws among the 4 junk entries plus itself &rarr; the NO count stays 4 after each. A real ordinary arrival then evicts one junk entry without being drawn &rarr; [3, 5, 0, 0].</p>
<div class="strip"><span class="cell nd">ND 4</span><span class="cell no">NO 4</span><span class="cell" style="border-style:dashed">+ junk: draw 1 of 5</span><span class="cell">&rarr;</span><span class="cell nd">ND 3</span><span class="cell no">NO 5</span></div>
<h3>3. A Deferred arrival into an ordinary pool</h3><p style="font-size:13px">Pool of non-own ordinary + own entries, no non-own Deferred (<code>a_deferred_arrival_without_non_own_deferred_is_refused</code>): ND count 0 &rarr; no draw &rarr; walk ends &rarr; no room &rarr; Rejected. The pool and the PRNG stream are identical to an untouched twin.</p>
<h3>4. The restore re-add (blockchain)</h3><p style="font-size:13px"><code>a_restore_readd_never_displaces_an_ordinary_entry</code>: a pool of node #1 fillers (non-own, ordinary). The switch walk undoes node #0's <code>z3</code> &rarr; its own re-add is always admitted and evicts one filler; <code>x4</code> fails &rarr; the restore undoes <code>x3</code> &rarr; its node #1 transfer is a non-own Deferred arrival with no non-own Deferred entry &rarr; refused; re-applying <code>z3</code> removes its transfer &rarr; one slot stays free (the D2 consequence: the refused re-add is not retried).</p></section>

<section id="review"><h2>Code-review findings</h2><p style="font-size:13px">Three layers (diff only; diff + read access; diff + story + KB). 1 decision, 23 patches, 0 deferred, 8 dismissed &mdash; full list in the story file's Review Findings.</p>
<table><tr><th>finding</th><th>resolution</th></tr>
<tr><td><b>RD1</b> &mdash; free Deferred junk naming the local node as a balance-output receiver was own, always admitted, and drained every ordinary entry</td><td><span class="pill ok">DEC-395 (c)</span> own only by a signer relation for a Deferred arrival; promotion restores the class</td></tr>
<tr><td>P1 32-bit draw truncation; P2 bool order; P4 explicit pick == count; P5 one count per class</td><td><span class="pill ok">fixed</span> in <code>evict_for</code></td></tr>
<tr><td>P7&ndash;P15 weak or missing tests (DEC-394 path, own Deferred by bytes, PRNG twin, fixtures, docs)</td><td><span class="pill ok">fixed</span> 4 new crate tests; blockchain docs and the determinism leg</td></tr>
<tr><td>P16&ndash;P21 KB wording (non-own, FR56, FR33 spread caveat, glossary, DEC-090)</td><td><span class="pill ok">fixed</span> info PR #102</td></tr>
<tr><td>P22&ndash;P23 mutation targets, gates log, frames</td><td><span class="pill ok">fixed</span> 21/21; full gates log; frames recorded</td></tr></table></section>

<section id="ac"><h2>AC &harr; code &harr; test</h2><table><tr><th>AC</th><th>Requires</th><th>Where</th><th>Covered by</th></tr>{ac_html}</table></section>

<section id="code"><h2>moonblokz-mempool/src/lib.rs <span class="tag">+{tot} &minus;{dels}</span></h2>{cards}</section>

<section id="tests"><h2>Tests and mutants</h2><table><tr><th>test</th><th>repo</th><th>asserts</th><th>AC</th></tr>{tests_html}</table>
<p style="font-size:13px">Mutation pass (story-7-8-review.mutation.log): stage order ND/NO and OD/OO, class predicate in count_in and in nth_in, the Deferred arrival walking all / none, the ordinary arrival joining the ND draw, own joining, the join boundary, empty-class refusal, arrival always joining, the marker dropped, the final room check &mdash; 13/13 killed (the final room check after adding the byte-full test).</p></section>

<section id="check"><h2>Reviewer checklist</h2>
{"".join(f'<div><label><input type="checkbox"> {t}</label></div>' for t in [
 "The stage table matches PRD FR33 Cases 1&ndash;3 (who walks what, who joins from where).",
 "An empty class consuming no draw is acceptable (replay identity with pre-7.8 sequences).",
 "The byte-full Deferred refusal path cannot write past the buffer (final has_room_for).",
 "The KB PR (#102) wording of DEC-383 carries the D2 consequences accurately.",
 "The updated blockchain restore test still tests what it was written for (re-add through the step pair)."])}
</section>
</main><div id="tip"></div>
<script>
const tip=document.getElementById('tip');
document.addEventListener('mouseover',e=>{{const t=e.target.closest('[data-tip]');if(!t)return;tip.textContent=t.dataset.tip;tip.style.display='block';}});
document.addEventListener('mousemove',e=>{{if(tip.style.display!=='block')return;let x=e.clientX+14,y=e.clientY+14;const r=tip.getBoundingClientRect();if(x+r.width>innerWidth)x=e.clientX-r.width-10;if(y+r.height>innerHeight)y=e.clientY-r.height-10;tip.style.left=x+'px';tip.style.top=y+'px';}});
document.addEventListener('mouseout',e=>{{if(e.target.closest('[data-tip]'))tip.style.display='none';}});
document.querySelectorAll('input[type=checkbox]').forEach(c=>c.addEventListener('change',()=>c.parentElement.classList.toggle('done',c.checked)));
const links=[...document.querySelectorAll('nav a')];const obs=new IntersectionObserver(es=>es.forEach(en=>{{if(en.isIntersecting){{links.forEach(l=>l.classList.toggle('active',l.getAttribute('href')==='#'+en.target.id));}}}}),{{rootMargin:'0px 0px -70% 0px'}});
document.querySelectorAll('section[id]').forEach(s=>obs.observe(s));
</script>
<script type="module">
import mermaid from 'https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs';
const root=document.documentElement;
async function draw(){{const cs=getComputedStyle(root);const v=n=>cs.getPropertyValue(n).trim();
 mermaid.initialize({{startOnLoad:false,theme:'base',themeVariables:{{mainBkg:v('--surface2'),primaryColor:v('--surface2'),primaryTextColor:v('--ink'),lineColor:v('--muted'),primaryBorderColor:v('--border'),nodeBorder:v('--border'),edgeLabelBackground:v('--surface'),background:v('--surface'),fontFamily:'system-ui'}},themeCSS:'.arrowheadPath{{fill:'+v('--muted')+'}}'}});
 for(const [i,pre] of [...document.querySelectorAll('pre.mermaid')].entries()){{const out=pre.nextElementSibling;
  let src=pre.textContent.replace(/var\\(--accent-soft\\)/g,v('--accent-soft')).replace(/var\\(--accent\\)/g,v('--accent'));
  try{{const r=await mermaid.render('m'+i+'_'+Date.now(),src);out.innerHTML=r.svg;pre.classList.remove('failed');}}catch(err){{pre.classList.add('failed');out.innerHTML='';}}}}}}
draw();matchMedia('(prefers-color-scheme:dark)').addEventListener('change',draw);new MutationObserver(draw).observe(root,{{attributes:true,attributeFilter:['data-theme']}});
</script></body></html>
"""
open(OUT, "w", encoding="ascii").write(page)
print("wrote", OUT, len(page))

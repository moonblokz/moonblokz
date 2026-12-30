#!/usr/bin/env python3
"""Generates story-7-9-review.html: the Story Review HTML Companion page
(moonblokz-info/skills/story-review-html-companion.md) for Story 7.9, the
exact check of the vote-independent evidence content in a window-anchored FR3
pass (DEC-396, DEC-397).

Code lines come verbatim from git (`main..story-7-9-vote-independent-evidence-check`
in moonblokz-blockchain, production files only, `git diff -w`: the re-indent of
step 3 under `if votes_known` is whitespace-only and hidden). Footprint numbers
come from story-7-9-review.footprint.json (main and branch, same checkout path;
frames read from the thumbv6m prologues). Worked-example values are the ones
the named tests assert.
Run: python3 -I story-7-9-review.gen.py
"""
import html, json, subprocess

WS = __file__.rsplit("/", 1)[0]
BC = WS + "/moonblokz-blockchain"
OUT = WS + "/story-7-9-review.html"
FPJ = WS + "/story-7-9-review.footprint.json"
BR = "story-7-9-vote-independent-evidence-check"
PROD = ["src/api/evidence.rs", "src/api/fact.rs", "src/api/acquisition.rs", "src/api/proposer.rs", "src/api/window.rs"]


def git(repo, *args):
    return subprocess.check_output(["git", "-C", repo] + list(args), text=True)


BASE = git(BC, "rev-parse", "--short", "main").strip()
HEAD = git(BC, "rev-parse", "--short", BR).strip()


def ent(s):
    """HTML-escape, then every non-ASCII glyph as an entity."""
    s = html.escape(s, quote=True)
    return "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in s)


def hunks_of(path):
    diff = git(BC, "diff", "-w", "-U3", "main.." + BR, "--", path)
    out, cur = [], None
    for line in diff.splitlines():
        if line.startswith("@@"):
            cur = {"file": path, "head": line, "lines": []}
            out.append(cur)
        elif cur is not None and not line.startswith(("diff ", "index ", "--- ", "+++ ")):
            cur["lines"].append(line)
    return out


H = {p: hunks_of(p) for p in PROD}

TIPS = {
    "|| !projection.roster_bounded)": "DEC-396: the early return keeps only the window condition and the roster; the vote condition no longer returns here.",
    "let votes_known =": "DEC-396: whether every node's vote is seeded at p - 1 (DEC-177 / DEC-388 predicate). It gates step 3 only.",
    "!trusted_zone || (0..=last_node).all(|n| self.vote_seeded_below(n, p, w, projection));": "Outside a window-anchored pass (Ready, the walk, a genesis-anchored pass) the votes are always known.",
    "if votes_known {": "Step 3 (the rewind, u heads the order, the sum, the late list) runs as before when every vote is known.",
    "} else {": "Otherwise only the late entries the pass can judge (DEC-397).",
    "for i in 0..usize::from(evidence.late_count()) {": "DEC-397: each listed entry, in list order; no read, no rewind.",
    "return Err(ProcessingError::StorageRead);": "An entry the framing cannot read: local, as the exact path's at-tip closure treats it (Tier 1 already framed the list).",
    "if id > last_node": "DEC-397: an id above the watermark names no node - evidence, whatever the votes.",
    "|| id == creator_d": "DEC-398: the proposer never ranks above itself, so it is never late.",
    "|| (i == 0 && !twin && id != u)": "DEC-398: a deviation run's list opens with u, the originally-top node (DEC-344).",
    "|| (0..i).any(|k| evidence.late_entry(k).is_some_and(|(seen, _)| seen == id))": "DEC-398: no id twice (two restore values, a double hold).",
    "if late_count > late_room || (!twin && late_count == 0) {": "DEC-398: within the room the configured block size leaves; a deviation run's list is never empty.",
    "if !votes_known {": "DEC-397 / DEC-398: the late list as far as it is judged without the order - before the key fallback, since none of it needs a key.",
    "let room = (limit as usize)": "Hoisted: the room and late_room are read once for both branches.",
    "if (view.creator() == view.first_voted_node()) != (j == 0) {": "DEC-398: a normal-form opener carries round 0, a retry at least 1; a mismatch is a wrong round, as the exact branch refuses it.",
    "if j > last_node {": "DEC-398: a rank never exceeds the watermark - no grinding over 2^32 round seeds.",
    "if self.vote_seeded(id, projection) {": "DEC-397: only a node whose vote the pass knows at the tip (DEC-177's predicate at the current point) is judged.",
    ".map_err(|_| ProcessingError::StorageRead)?;": "An engine refusal is local, as in the exact path.",
    "if grown != vote {": "The listed value is the vote after the evidence's interest step, exactly what the exact path's at-tip closure compares.",
    "let window = !trusted_zone": "DEC-396: rule 6 runs wherever the window at P lies in the segment and the roster is known.",
    "let votes_known = !trusted_zone": "DEC-396: the opener's rank needs every vote at q - 1.",
    "let j = if votes_known {": "Votes known: the rank is computed and checked as before.",
    "proof": "",
    ".round()": "Votes unknown: the carried round index (rule 5 made m >= 1, so it is carried); the subgroup is recomputed for it.",
    ".ok_or(invalid(ValidationReason::TwinFactSubgroup))?": "Unreachable after rule 5; a missing index would be the block's fault.",
    "j\n": "",
}


def card_lines(h):
    out = []
    for raw in h["lines"]:
        kind = {"+": "add", "-": "del"}.get(raw[:1], "ctx")
        code = raw[1:] if raw[:1] in "+- " else raw
        tip = None
        if kind != "ctx":
            tip = next((t for k, t in TIPS.items() if t and k.strip() and k.strip() in code), None)
        t = ' data-tip="%s"' % ent(tip) if tip else ""
        out.append('<div class="cl %s"%s>%s</div>' % (kind, t, ent(code) or "&#8203;"))
    return "\n".join(out)


def card(kicker, title, tags, what, why, hs, callout=""):
    tg = "".join('<span class="tag" data-tip="%s">%s</span>' % (ent(tt), ent(t)) for t, tt in tags)
    code = "".join(f'<div class="cap">moonblokz-blockchain/{h["file"]} {ent(h["head"].split("@@")[1].strip())}</div><div class="code">{card_lines(h)}</div>' for h in hs)
    return f"""<div class="card"><div class="kick">{ent(kicker)}</div><h3><code>{ent(title)}</code></h3><div class="tags">{tg}</div>
<dl><dt>What</dt><dd>{what}</dd><dt>Why / where it runs</dt><dd>{why}</dd></dl>{callout}{code}</div>"""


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
for s, frames in fp["frames_thumbv6m_prologue"].items():
    for k in ("judge_evidence", "judge_twin_fact", "evidence_members", "verify_evidence_aggregate"):
        x, y = frames[k]["main"], frames[k]["branch"]
        d = y - x
        cls = "" if d == 0 else ("grow" if d > 0 else "shrink")
        fprows.append(f'<tr><td>{s}</td><td>frame of {k} (prologue)</td><td class="n">{x:,}</td><td class="n">{y:,}</td><td class="n {cls}">{d:+,}</td></tr>')

# ---- line breakdown (raw diff, not -w) -----------------------------------
raw = git(BC, "diff", "main.." + BR, "--", "src/")
tot = logic = doc = tests = other = 0
intest = False
for line in raw.splitlines():
    if line.startswith("diff --git"):
        intest = "/tests/" in line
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
dels = sum(1 for l in raw.splitlines() if l.startswith("-") and not l.startswith("---"))
files = len([l for l in raw.splitlines() if l.startswith("diff --git")])
bar = "".join(f'<span style="flex:{n};background:var({c})" data-tip="{t}: {n}"></span>' for n, c, t in
              ((logic, "--accent", "production logic (re-indent included)"), (doc, "--warn", "doc-comments"), (tests, "--ok", "test code"), (other, "--faint", "comments / blank / attributes")))

undecided = [
    ("nobody (consequence of the split)", "A read fault in the vote-trusted zone now fails the pass locally.",
     "Before: with a vote unknown at p &minus; 1 the check returned before resolving the deviation, so it read nothing and could not fail. After: it resolves the deviation and builds the active set over the window at p &minus; 1 (&le; W reads) and recounts the currency; a failed read is the pass's local failure (no verdict, the pass re-runs later).",
     "Fall back to trust on a read fault (silently accept what an honest read would judge).",
     "A restart on flaky storage fails its pass where it used to go Ready on trust; never a false verdict on a block.",
     "a_read_fault_in_the_vote_trusted_zone_is_local"),
    ("nobody (implementation, mirrors the exact path)", "An unreadable late entry, or an engine refusal while growing a listed vote, is a local fault in the per-node late check.",
     "The exact path's at-tip closure returns false for both, which the rewind turns into a local fault; the new loop maps them to the same StorageRead.",
     "Treat an unreadable entry as evidence (EvidenceLateList).",
     "None reachable: Tier 1 frames the list, and growth of a stored u32 vote does not overflow at sane parameters.",
     "none (unreachable)"),
    ("nobody (implementation)", "Votes unknown: a round-opening fact block whose round index is missing is refused as a wrong subgroup.",
     "New branch: proof.round() is None only for m = 0, which rule 5 already refused for a round-opening block.",
     "A local fault, or an assert.",
     "None reachable.", "none (unreachable)"),
    ("story 7.9 (create-story, AC1; DEC-396 names it since the code review)", "A signer without a seeded key leaves the aggregate (and the vote projection) unchecked.",
     "Unchanged from DEC-262 in kind, but since DEC-398 the late list's checks run before it.",
     "Treat it as a local fault, or as evidence.",
     "Only on a segment that breaks FR50 (Story 9.3 binds replay content); there the aggregate stays unchecked.",
     "none new (the fallback is pre-existing)"),
    ("DEC-396 (D1 (a))", "The window condition and the roster gate the check; the vote condition only the vote projection.",
     "Before: one early return on any of the three. After: subgroup, keys, currency and aggregate run wherever p &minus; W &ge; a and the roster is known.",
     "The epic's end-of-pass rewind from the top (judges the late list against itself); the same limited to the aggregate; DEC-262 unchanged; a reset seeding a vote (D4, no guaranteed gain).",
     "Too lax: a forged aggregate in the top H of every restart stays accepted. Too strict: an honest block refused, a chain split.",
     "a_vote_trusted_evidence_checks_its_subgroup_and_aggregate, the_pointer_fallback_alone_still_judges_the_aggregate, a_restart_judges_the_aggregate_of_its_vote_trusted_evidence, a_restart_refuses_a_junk_aggregate_in_its_vote_trusted_zone; mutants M1&ndash;M5"),
    ("DEC-397 (D2 (a))", "Where the vote projection is trusted, each late entry the pass can judge still is.",
     "New: an id above the watermark is refused; a known node's value must equal its grown vote at the tip.",
     "Trust the whole list.", "A junk value corrupts every later undo of the evidence on this node (the engine restores listed nodes from it).",
     "a_vote_trusted_evidence_checks_the_late_values_it_knows, a_late_value_is_judged_at_the_tip_not_at_p_minus_one; mutants M6&ndash;M10, M16"),
    ("DEC-396 (D1 (a), twin fact)", "Rule 6 with a vote unknown: the subgroup is recomputed for the carried round; only the rank itself is trusted.",
     "Before: the whole rule was skipped. After: the subgroup for the carried j, which DEC-398 binds.",
     "Skip rule 6 as before.", "A forged round subgroup accepted on a restart.",
     "a_vote_trusted_round_checks_its_subgroup_under_the_carried_round; mutants M11&ndash;M15, M23"),
    ("DEC-398 (code review RD1 (a))", "The late list's structure is judged without votes: within its room, never the proposer, no id twice, u first and non-empty in a deviation run &mdash; before the key fallback.",
     "Before (dev-story): only the watermark bound and known values; an unseeded signer key skipped even those. After: the structure the order does not decide, checked before the key fallback.",
     "Only the twin bounds; none (residual recorded).", "Duplicates or a self-listing corrupt the evidence's undo like a junk value.",
     "a_vote_trusted_evidence_checks_its_late_list_shape, a_vote_trusted_late_list_past_its_room_is_refused; mutants M17&ndash;M22 (the room bound M20 / M22 equivalent in a six-node world)"),
    ("DEC-398 (code review RD1 (a), twin fact)", "The carried round is bound to the opener's form and the watermark.",
     "Before (dev-story): any j up to 2^32 &mdash; an opener could grind round seeds. After: a normal-form opener carries 0, a retry 1..=watermark; a mismatch is TwinFactSubgroup, the verdict the exact branch gives the same block.",
     "Only one of the two bounds; none.", "An opener grinds a subgroup it controls.",
     "a_vote_trusted_round_checks_its_subgroup_under_the_carried_round; mutants M25, M26"),
    ("nobody (implementation, code review)", "A form mismatch of the carried round is TwinFactSubgroup, not TwinFactKind.",
     "The exact branch refuses a normal-form opener with a carried j &ne; 0 as a wrong round (its computed j is 0), so the vote-trusted branch gives the same verdict.",
     "TwinFactKind (the reason the exact branch gives a non-top normal-form opener).", "Only a diagnostic difference between zones; both refuse.",
     "a_vote_trusted_round_checks_its_subgroup_under_the_carried_round (Ready and vote-trusted give the same reason)"),
]
undecided_html = "".join(
    f'<div class="ud {"nob" if who.startswith("nobody") else "dec"}"><div class="udh"><span class="pill {"risk" if who.startswith("nobody") else "ok"}">{ent(who)}</span> <b>{title}</b></div>'
    f'<dl><dt>Before &rarr; after</dt><dd>{ba}</dd><dt>Alternatives</dt><dd>{alt}</dd><dt>If wrong</dt><dd>{cons}</dd><dt>Pinned by</dt><dd>{test}</dd></dl></div>'
    for who, title, ba, alt, cons, test in undecided)

tests_rows = [
    ("a_vote_trusted_evidence_checks_its_subgroup_and_aggregate", "w8 chain, node #0's vote unknown: the real evidence verifies its aggregate once; a junk aggregate, a wrong m and an off-subgroup bitmap are refused; a junk sum passes with its aggregate verified.", "AC1"),
    ("a_vote_trusted_evidence_checks_the_late_values_it_knows", "A junk value of a known listed node is refused, of an unknown one trusted; an id above the watermark refused in both.", "AC3"),
    ("a_read_fault_in_the_vote_trusted_zone_is_local", "A failed window read while the active set is built: no verdict, no aggregate verification.", "AC6.7"),
    ("the_pointer_fallback_alone_still_judges_the_aggregate", "Long W8 chain, only node 2 unknown (its seed pointer at p): junk sum trusted with the aggregate verified, junk aggregate refused; node 2 known &rarr; exact.", "AC6.4 (the 7.6 deferred item)"),
    ("a_restart_judges_the_aggregate_of_its_vote_trusted_evidence", "Restart over #5..#16 (a minimal window-anchored segment): Ready, one aggregate verification in the pass, bits 5 and 6 on e, projections equal to the founder's.", "AC6.6"),
    ("a_restart_refuses_a_junk_aggregate_in_its_vote_trusted_zone", "The same restart with e's aggregate corrupted (b15, r16 rebuilt on it): e and its descendants deleted, not Ready, d kept.", "AC6.6"),
    ("a_vote_trusted_round_checks_its_subgroup_under_the_carried_round", "Twin fact at q = 13 for y12: right members pass; a non-member and another round's subgroup under round 0 refused; a normal-form opener with j &ne; 0, a retry with j = 0 and a retry above the watermark refused; a retry with a wrong but possible round passes (Ready refuses it); s &minus; W &lt; a or no roster: rule 6 skipped.", "AC2, AC6.5, DEC-398"),
    ("a_window_anchored_pass_checks_its_exact_zone (updated)", "Without the window or the roster a junk aggregate passes with no verification; with only a vote unknown a junk sum passes with one.", "AC6.3"),
    ("a_vote_trusted_evidence_checks_its_late_list_shape", "Proposer listed, an id twice, a stand-in in u's place, an empty list, an id one above the watermark: refused with any or no vote known.", "DEC-398, review P8"),
    ("a_vote_trusted_late_list_past_its_room_is_refused", "A limit one entry below capacity: a list past its room is refused (in a six-node world also by another rule).", "DEC-398 (d)"),
    ("a_late_value_is_judged_at_the_tip_not_at_p_minus_one", "Long W8 chain, the restart's real projection: node 2 unknown at p &minus; 1, known at the tip; its junk late value is refused.", "DEC-397, review P7"),
]
tests_html = "".join(f"<tr><td><code>{ent(n)}</code></td><td>{d}</td><td>{a}</td></tr>" for n, d, a in tests_rows)

ac_rows = [
    ("AC1", "Evidence: window / roster gate the check, the vote condition only step 3", "judge_evidence (the early return, votes_known)", "a_vote_trusted_evidence_checks_its_subgroup_and_aggregate; M1&ndash;M5"),
    ("AC2", "Twin rule 6: subgroup under the carried j when the votes are unknown", "judge_twin_fact rule 6", "a_vote_trusted_round_checks_its_subgroup_under_the_carried_round; M11&ndash;M15"),
    ("AC3", "Per-node late check (watermark, known values) and, since the review, the list's structure (DEC-398)", "judge_evidence, the !votes_known block before the key fallback", "a_vote_trusted_evidence_checks_the_late_values_it_knows, _its_late_list_shape, a_late_value_is_judged_at_the_tip_not_at_p_minus_one; M6&ndash;M10, M16&ndash;M22"),
    ("AC4", "Bit 6 and the pass unchanged", "no change to commit_block / run_processing_pass", "a_restart_judges_the_aggregate_of_its_vote_trusted_evidence (bits 5, 6)"),
    ("AC5", "Docs", "judge_evidence, vote_seeded_below, circulating_currency_at, recount_currency", "&mdash;"),
    ("AC6", "Tests", "api/tests/evidence.rs, api/tests/fact.rs", "11 tests (10 new, 1 updated); 740 per scheme"),
    ("AC7", "Measurements", "story-7-9-review.footprint.json", "see the footprint panel (after the code review)"),
    ("AC8", "Gates", "story-7-9-review.gates.log", "see the log"),
    ("AC9", "KB", "moonblokz-info #103", "DEC-396, DEC-397; DEC-389 superseded; PRD FR3, ADR-015, digest FR3, op model I-15 / I-43 / I-50 / &sect;7.1"),
    ("AC10", "A reset fixes a vote (D4)", "not built: D4 (d) ratified", "&mdash;"),
]
ac_html = "".join(f"<tr><td>{a}</td><td>{b}</td><td>{c}</td><td>{d}</td></tr>" for a, b, c, d in ac_rows)

ev = H["src/api/evidence.rs"]
fa = H["src/api/fact.rs"]
docs = H["src/api/acquisition.rs"] + H["src/api/proposer.rs"] + H["src/api/window.rs"]
assert len(ev) >= 3, [h["head"] for h in ev]
cards = "".join([
    card("modified", "judge_evidence", [("window / vote split", "DEC-396"), ("per-node late check", "DEC-397")],
         "The early return keeps only the window condition (<code>p &minus; W &ge; a</code>) and the roster. The vote condition becomes <code>votes_known</code>: step 3 (the vote projection) runs under it as before; otherwise each late entry the pass can judge is checked without a rewind. Steps 1, 2 and 4 &mdash; active set, subgroup, signers, keys, aggregate &mdash; now run in the vote-trusted zone too.",
         "The Tier-3 evidence check at the per-block step of a window-anchored FR3 pass (restart, join). In Ready, on the switch walk and in a genesis-anchored pass <code>trusted_zone</code> is false, so nothing changes there.",
         ev,
         '<div class="callout">&#9650; Verify that the window-trusted zone still returns before <code>d</code> is resolved (no read below the anchor), and that outside a window-anchored pass <code>votes_known</code> is always true. Mutants M1, M2, M4 pin both.</div>'),
    card("modified", "judge_twin_fact, rule 6", [("window / vote split", "DEC-396")],
         "The window and roster condition gates the subgroup check; the vote condition only the opener's rank. With a vote unknown at <code>q &minus; 1</code>, the subgroup is recomputed for the carried round index.",
         "The Tier-3 check of a round-opening twin fact block, in the same per-block step.", fa),
    card("modified", "docs: vote_seeded_below, circulating_currency_at, recount_currency", [("docs", "DEC-396")],
         "The predicate now gates only the vote-dependent parts; the currency walk is asked by the vote-trusted checks too, at their own tip &ge; a + W.",
         "Documentation only.", docs),
])

mermaid = """flowchart TD
  P["FR3 pass, per-block step: an evidence block e at p, engine at e - 1"] --&gt; Z
  Z["window-anchored pass?"] --&gt;|no: Ready, walk, genesis-anchored| X["exact check, unchanged"]
  Z --&gt;|yes| W["p - W at or above a, roster known?"]
  W --&gt;|no| T["trusted, nothing read (DEC-262, unchanged)"]
  W --&gt;|yes| V["votes_known: every vote seeded at p - 1?"]
  V --&gt;|yes| X
  V --&gt;|no| S["steps 1-2: d, A' over the window, m, r_eff, signers, keys"]
  S --&gt; L["late entries: id above watermark refused; a known node's value must match"]
  L --&gt; A["step 4: currency at p - 1, aggregate verification"]
  A --&gt;|ok| C["commit, bits 5 and 6"]
  A --&gt;|bad| I["Invalid: FR5 deletes e and descendants"]
  S --&gt;|read fault| F["local: the pass fails, no verdict"]
  classDef new fill:var(--accent-soft),stroke:var(--accent);
  class V,S,L,A,F new;"""


page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Story 7.9 review</title>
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
.win{{background:var(--surface2)}}.top{{background:var(--accent-soft)}}.new{{background:var(--add-bg);border-color:var(--add-edge)}}
:root[data-theme="dark"] .od{{background:#33291a}}@media (prefers-color-scheme:dark){{:root:not([data-theme="light"]) .od{{background:#33291a}}}}
.mermaid-out svg{{max-width:100%;height:auto}}pre.mermaid{{display:none}}pre.mermaid.failed{{display:block;white-space:pre-wrap}}
#tip{{position:fixed;z-index:9;max-width:420px;background:var(--ink);color:var(--bg);font-size:12px;padding:6px 9px;border-radius:6px;pointer-events:none;display:none}}
label.done{{text-decoration:line-through;color:var(--muted)}}
</style></head><body>
<nav><b>Story 7.9</b><a href="#fp">Footprint</a><a href="#glance">At a glance</a><a href="#undecided">Nobody decided</a><a href="#algo">Algorithms</a><a href="#examples">Worked examples</a><a href="#ac">AC &harr; code &harr; test</a><a href="#code">moonblokz-blockchain</a><a href="#review">Code review</a><a href="#tests">Tests and mutants</a><a href="#check">Checklist</a></nav>
<main>
<section><h1>Story 7.9 &mdash; the vote-independent evidence check in a window-anchored FR3 pass</h1>
<div class="chips"><span>blockchain {BASE}..{HEAD}</span><span>{files} files, +{tot} / &minus;{dels} (raw)</span><span>tests 730 &rarr; 740 per scheme</span><span>clippy: 0 new warnings</span><span>new unsafe: 0</span><span>public API: unchanged</span><span>new state: none</span><span>mutants 25/27 killed, 2 equivalent</span><span>code review: 1 decision, 16 patches</span></div>
<div class="bar">{bar}</div><div style="font-size:12px;color:var(--muted)">Added lines: production logic {logic} &middot; doc-comments {doc} &middot; test code {tests} &middot; comments/blank/attributes {other}. The production count includes the re-indent of step 3 under <code>if votes_known</code>; the cards show <code>git diff -w</code>, so that whitespace-only move is hidden and every shown line is verbatim.</div>
<p><b>Reading order that works:</b> the diagram, then the &ldquo;nobody decided&rdquo; panel, then worked example 1 (a real restart segment). The shape was ratified by the Project Lead on 2026-12-01: the window condition gates the check and the vote condition only the vote projection (DEC-396); where the projection is trusted, the late entries the pass can judge are still checked (DEC-397). The epic's end-of-pass re-check (DEC-389) was superseded, and a reset seeding a vote (D4) rejected. The code review added DEC-398: the late list's structure and the carried twin round's bounds, checked without votes.</p></section>

<section id="fp"><h2>Node footprint</h2><p style="font-size:12px;color:var(--muted)">Measured by <code>footprint.py --scheme S --json</code> on the node's own build (the blockchain task pool), <code>main</code> vs the branch, same checkout path; frames read from the thumbv6m prologues of the node ELF. Bytes.</p>
<div style="overflow-x:auto"><table><tr><th>scheme</th><th>row</th><th>before</th><th>after</th><th>change</th></tr>{"".join(fprows)}</table></div></section>

<section id="glance"><h2>At a glance</h2>
<pre class="mermaid">{mermaid}</pre><div class="mermaid-out"></div>
<p style="font-size:12px;color:var(--muted)">The evidence check in a window-anchored FR3 pass after Story 7.9 (accented = new or changed). A twin fact block's rule 6 follows the same split: the window gate, then the subgroup under the computed rank (votes known) or the carried one (votes unknown).</p></section>

<section id="undecided"><h2>Algorithmic changes nobody decided</h2><p style="font-size:13px">Undecided first (red edge), then the ones a decision fixed (green edge).</p>{undecided_html}</section>

<section id="algo"><h2>Implemented algorithms</h2>
<h3><code>judge_evidence</code> in a window-anchored pass</h3><ol>
<li><b>[unchanged]</b> Parse; read W, required support, vote scale, block size limit; <code>last_node</code> = the watermark.</li>
<li><b>[changed]</b> Gate: <code>p &minus; W &lt; a</code> or the roster unknown &rarr; trusted, before anything is read. <i>(was: also any vote unknown at p &minus; 1)</i></li>
<li><b>[new]</b> <code>votes_known</code> = every node vote-seeded at <code>p &minus; 1</code> (DEC-177 / DEC-388 predicate; RAM only).</li>
<li><b>[unchanged, now also when a vote is unknown]</b> Resolve <code>d</code> (RAM) and read its header (1 read); members: <code>A'</code> over <code>[p &minus; W, p &minus; 1]</code> (&le; W reads), the currency at p &minus; 1 (recount at the tip &ge; a + W, then the walk), the ranking; <code>m</code>, <code>n = r_eff</code>, bitmap &rarr; signers. A read fault &rarr; local.</li>
<li><b>[new]</b> Votes unknown &rarr; the late list without the order: longer than its room, or empty in a deviation run &rarr; <code>EvidenceLateList</code>; per entry: above the watermark, the proposer, a repeated id, or (first entry of a deviation run) not <code>u</code> &rarr; <code>EvidenceLateList</code>; a node vote-seeded at the tip &rarr; its grown vote must equal the listed one. No read.</li>
<li><b>[unchanged, now after the late checks]</b> A signer without a seeded key &rarr; the rest trusted.</li>
<li><b>[unchanged]</b> Votes known &rarr; step 3 as before (the rewind: <code>u</code> heads the order, the sum, the late list).</li>
<li><b>[unchanged, now also when a vote is unknown]</b> The aggregate over the signers' keys in rank order.</li></ol>
<h3><code>judge_twin_fact</code>, rule 6</h3><ol>
<li><b>[changed]</b> Gate: <code>s &minus; W &lt; a</code> or the roster unknown &rarr; rule 6 skipped. <i>(was: also any vote unknown at q &minus; 1)</i></li>
<li><b>[changed]</b> Votes known &rarr; <code>j</code> = the opener's rank, the normal-form opener must have j = 0, the carried j must equal it. Votes unknown &rarr; <b>[new]</b> <code>j</code> = the carried round index, which must be 0 for a normal-form opener and 1..=watermark for a retry, else <code>TwinFactSubgroup</code>.</li>
<li><b>[unchanged]</b> <code>fact_subgroup_holds(j)</code>: A at P over the window from the segment, without c, ranked under the twin seed; must equal the carried members.</li></ol>
<p style="font-size:13px">Specification side by side: PRD FR3's evidence sentence and ADR-015's window-anchored paragraph (moonblokz-info #103) state exactly these zones.</p></section>

<section id="examples"><h2>Worked examples</h2>
<h3>1. The restart segment of <code>a_restart_judges_the_aggregate_of_its_vote_trusted_evidence</code></h3>
<p style="font-size:13px">W = 8, H = 4. The restart holds #5..#16, a minimal window-anchored segment (a = 5, a + H = 9, a + W = 13, top = 16). Node 0's entries are #8 (below a + H, so it does not seed its vote) and #16; nodes 1..5 are seeded by r10. So at p &minus; 1 = 12 node 0's vote is unknown and e's vote projection is trusted &mdash; but its active set (creators of #5..#12: nodes 0, 2, 3, 4, 5), subgroup (m = 4 of A' = {{0, 2, 3, 4}}, three signers), keys, currency and aggregate are checked at e's own step: one aggregate verification in the pass, bits 5 and 6 set. With the aggregate corrupted (the sibling test) the pass refuses e and FR5 deletes e, b15 and r16.</p>
<div class="strip"><span class="cell win" data-tip="#5 node 3">#5<br>a5</span><span class="cell win" data-tip="#6 node 2">#6<br>a6</span><span class="cell win" data-tip="#7 node 5">#7<br>a7</span><span class="cell win" data-tip="#8 node 0 replay: node 0's entry (below a + H)">#8<br>r8</span><span class="cell win" data-tip="#9 node 3: chain-config replay; a + H = 9: votes seed from here">#9<br>r9</span><span class="cell win" data-tip="#10 node 0 replay: nodes 1..5's entries (seed their votes)">#10<br>r10</span><span class="cell win" data-tip="#11 node 3 (clean slot)">#11<br>a11</span><span class="cell win" data-tip="#12 node 4; p - 1">#12<br>b12</span><span class="cell top" data-tip="#13 node 5's deviation, a balance block listing node 2; p = a + W">#13<br>d</span><span class="cell new" data-tip="#14 node 5's evidence: judged at its own step">#14<br>e</span><span class="cell top" data-tip="#15 node 3 (clean slot)">#15<br>b15</span><span class="cell top" data-tip="#16 node 0 replay of #8: node 0's vote seeded only here (top)">#16<br>r16</span></div>
<h3>2. Why the vote part is not checked later (illustrative numbers)</h3>
<p style="font-size:13px">Suppose e lists node X with a junk value 500 where the real one is 200. A rewind of the vote engine from the top through e restores X from e's own list (an FR37 reset is undone from the block's snapshot): X becomes the pre-image of 500, then steps back consistently to p &minus; 1. The at-tip comparison then compares 500 with 500, and the sum and the ranking at p &minus; 1 use the value the list supplied. Nothing contradicts it, which is why DEC-396 rejected the end-of-pass re-check. <i>(The numbers are invented; the mechanism is the vote crate's <code>undo_block</code>.)</i></p>
<h3>3. The unit fixture of <code>a_vote_trusted_evidence_checks_its_subgroup_and_aggregate</code></h3>
<p style="font-size:13px">w8 chain: d at p = 8 by node 5, W = 8, a = 0 so p &minus; W = a; A' = {{0, 2, 3, 4}}, m = 4, r_eff = 3. The projection marks nodes from 2 on as registered in the segment and node 1 seeded through #2, but node 0's source #0 lies below vote_seed_from = 1: votes unknown. A junk sum passes (one aggregate verification); a flipped aggregate byte, m = 5, or a bitmap marking rank 4 are refused.</p></section>

<section id="review"><h2>Code-review findings</h2><p style="font-size:13px">Three layers (diff only; diff + read access; diff + story + KB). 1 decision, 16 patches, 1 deferred, 3 dismissed &mdash; full list in the story file's Review Findings.</p>
<table><tr><th>finding</th><th>resolution</th></tr>
<tr><td><b>RD1</b> &mdash; the late list's structure and the carried twin round were unchecked where the votes are unknown (duplicates, a self-listing, u not first, an unbounded round index an opener could grind)</td><td><span class="pill ok">DEC-398 (a)</span> all checked without votes, before the key fallback</td></tr>
<tr><td>P1&ndash;P2 stale or overstated code docs (rule 6, the key fallback), long doc lines</td><td><span class="pill ok">fixed</span></td></tr>
<tr><td>P3&ndash;P6 KB: DEC-386's stale 2H bound, the roster gate and key fallback missing in I-15 / I-43 / digest / ADR-015 / DEC-396, &sect;7.1's built span, epics.md's disproved premise</td><td><span class="pill ok">fixed</span> info PR #103</td></tr>
<tr><td>P7&ndash;P14 tests: tip vs p &minus; 1, the watermark boundary, synthetic projections named, restart outcome, Tier-1 bitmap label, read-fault precondition, junk aggregate in the trusted cases, another round's subgroup</td><td><span class="pill ok">fixed</span> 3 new tests, 5 reworked</td></tr>
<tr><td>P15&ndash;P16 missing mutants; notes on W8, the compared projections, the flash and frame growth</td><td><span class="pill ok">fixed</span></td></tr>
<tr><td>An FR50-incomplete segment can make the vote-trusted subgroup check misjudge (a balance never seeded)</td><td><span class="pill risk">deferred</span> to 9.3 (FR50 content binding; DEC-393)</td></tr></table></section>

<section id="ac"><h2>AC &harr; code &harr; test</h2><table><tr><th>AC</th><th>Requires</th><th>Where</th><th>Covered by</th></tr>{ac_html}</table></section>

<section id="code"><h2>moonblokz-blockchain <span class="tag">production files</span></h2>{cards}</section>

<section id="tests"><h2>Tests and mutants</h2><table><tr><th>test</th><th>asserts</th><th>AC</th></tr>{tests_html}</table>
<p style="font-size:13px">Mutation pass after the code review (story-7-9-review.mutation.log, full suite per mutant): 27 mutants &mdash; the gates, <code>votes_known</code> both ways on both sites, the pre-7.9 early return and rule-6 skip, every DEC-397 / DEC-398 rule dropped or widened, the late values judged at p &minus; 1 instead of the tip, the twin form check and watermark bound. 25 killed; M20 / M22 (the room bound) are equivalent in a six-node world, where any list past its room also repeats an id. Two fixes along the way: the u-first test now puts a stand-in in u's place (removing u emptied the list), and the first &ldquo;votes_known false&rdquo; fact mutant was no mutant (operator precedence).</p></section>

<section id="check"><h2>Reviewer checklist</h2>
{"".join(f'<div><label><input type="checkbox"> {t}</label></div>' for t in [
 "The window-trusted zone still reads nothing (d is not resolved below the anchor).",
 "Outside a window-anchored pass (Ready, the walk, a genesis-anchored pass) the check is byte-for-byte the old one.",
 "A read fault in the vote-trusted zone failing the pass locally (instead of trusting) is acceptable for restarts.",
 "The per-node late check uses the same comparison as the exact path's at-tip closure (grown vote at the tip).",
 "The twin-fact carried round is the only change in rule 6; the subgroup computation is untouched.",
 "KB PR #103 states DEC-396 / DEC-397 and the superseded DEC-389 accurately."])}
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

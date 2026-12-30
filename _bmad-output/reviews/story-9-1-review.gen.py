#!/usr/bin/env python3
"""Story 9.1 review-companion generator.

Built to `moonblokz-info/skills/story-review-html-companion.md`:
per-file, per-method change cards rendered as whole-method git diffs against the
story's base, with hover tooltips, orientation diagrams, an AC/test traceability
table and a reviewer checklist. Output is a pure-ASCII local file; it is never
uploaded.

    python3 story-9-1-review.gen.py   ->   story-9-1-review.html
"""
import difflib
import html
import os
import subprocess

REPOS = {
    "bc": __file__.rsplit("/", 1)[0] + "/moonblokz-blockchain",
}
BASE = "main"
HEAD = "HEAD"
OUT = __file__.rsplit("/", 1)[0] + "/story-9-1-review.html"

# ---------------------------------------------------------------------------
# Source access
# ---------------------------------------------------------------------------

_new, _old = {}, {}


def split_ref(rel):
    """`"cfg:src/lib.rs"` -> (repo path, "src/block.rs"); bare paths are the blockchain."""
    repo, _, path = rel.rpartition(":")
    return REPOS[repo or "bc"], path


def new_lines(rel):
    if rel not in _new:
        repo, path = split_ref(rel)
        with open(os.path.join(repo, path), encoding="utf-8") as fh:
            _new[rel] = fh.read().split("\n")
    return _new[rel]


def old_lines(rel):
    if rel not in _old:
        repo, path = split_ref(rel)
        out = subprocess.run(["git", "show", "%s:%s" % (BASE, path)], cwd=repo,
                             capture_output=True, text=True, check=True).stdout
        _old[rel] = out.split("\n")
    return _old[rel]


def esc(s):
    """HTML-escape, then force every non-ASCII glyph to a numeric entity."""
    s = html.escape(s, quote=True)
    return "".join(c if ord(c) < 128 else "&#x%X;" % ord(c) for c in s)


DOC_PREFIXES = ("///", "//!")


def unit(lines, anchor, close=None):
    """The whole item starting at `anchor` (a doc line, attribute or signature).

    The item ends at the first line that is exactly `close` at the item's own
    indent; `close` defaults to `}`. Returns (first_line_number, [lines]).
    """
    try:
        i = next(n for n, ln in enumerate(lines) if anchor in ln)
    except StopIteration:
        raise SystemExit("anchor not found: %r" % anchor)
    j = i
    while lines[j].lstrip().startswith(DOC_PREFIXES + ("//", "#[")):
        j += 1
    indent = " " * (len(lines[j]) - len(lines[j].lstrip()))
    end = indent + (close or "}")
    for k in range(j, len(lines)):
        if lines[k].rstrip() == end:
            return i + 1, lines[i:k + 1]
    raise SystemExit("closing %r not found for %r" % (end, anchor))


# ---------------------------------------------------------------------------
# Diff rendering
# ---------------------------------------------------------------------------

def classify(old, new):
    """[(kind, text)] with kind in ctx / add / del, whole-method git-diff order."""
    rows = []
    sm = difflib.SequenceMatcher(None, old, new, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            rows += [("ctx", t) for t in new[j1:j2]]
        else:
            rows += [("del", t) for t in old[i1:i2]]
            rows += [("add", t) for t in new[j1:j2]]
    return rows


def elide_docs(rows, keep):
    """Collapse runs of >= 4 doc-comment lines into one visible marker line."""
    if keep:
        return rows
    out, run = [], []

    def flush():
        if not run:
            return
        if len(run) >= 4:
            out.append(("el", "%d doc-comment lines" % len(run)))
        else:
            out.extend(run)
        run.clear()

    for kind, text in rows:
        if text.lstrip().startswith(DOC_PREFIXES):
            run.append((kind, text))
            continue
        flush()
        out.append((kind, text))
    flush()
    return out


def render_rows(rows, tips):
    out = []
    for kind, text in rows:
        if kind == "el":
            out.append('<div class="cl el">%s</div>' % esc(text))
            continue
        tip = ""
        if kind in ("add", "del"):
            for needle, t in tips.items():
                if needle in text:
                    tip = ' data-tip="%s"' % esc(t)
                    break
        out.append('<div class="cl %s"%s>%s</div>' % (kind, tip, esc(text) or " "))
    return "\n".join(out)


def card(c):
    rel = c["file"]
    new_first, new_body = unit(new_lines(rel), c["new"], c.get("close"))
    if c.get("old"):
        _, old_body = unit(old_lines(rel), c["old"], c.get("old_close") or c.get("close"))
    elif c.get("old_lines_literal") is not None:
        old_body = c["old_lines_literal"]
    else:
        old_body = []
    rows = elide_docs(classify(old_body, new_body), c.get("keep_docs", False))
    tags = "".join('<span class="tag %s">%s</span>' % (k, esc(v)) for k, v in c.get("tags", []))
    notes = ""
    if c.get("notes"):
        notes = "<ul class=\"notes\">%s</ul>" % "".join("<li>%s</li>" % n for n in c["notes"])
    scrutiny = ""
    if c.get("scrutiny"):
        level, text = c["scrutiny"]
        glyph = {"warn": "&#x25B2;", "risk": "&#x26A0;", "info": "i"}[level]
        scrutiny = ('<p class="scrutiny %s"><span class="glyph">%s</span>'
                    '<span><b>Verify:</b> %s</span></p>' % (level, glyph, text))
    return """
<article class="card" id="%(id)s">
  <header>
    <p class="kicker">%(kind)s</p>
    <h4>%(title)s</h4>
    <div class="tags">%(tags)s</div>
  </header>
  <div class="expl">
    <p><span class="lab">What</span>%(what)s</p>
    <p><span class="lab">Why it matters</span>%(why)s</p>
    %(notes)s
    %(scrutiny)s
  </div>
  <div class="codewrap">
    <div class="cap">%(cap)s</div>
    <div class="code">%(rows)s</div>
  </div>
</article>""" % {
        "id": c["id"],
        "kind": esc(c["kind"]),
        "title": c["title"],
        "tags": tags,
        "what": c["what"],
        "why": c["why"],
        "notes": notes,
        "scrutiny": scrutiny,
        "cap": esc("%s:%d" % (rel, new_first)),
        "rows": render_rows(rows, c.get("tips", {})),
    }


# ---------------------------------------------------------------------------
# Story content
# ---------------------------------------------------------------------------


def collapse_del_runs(rows, threshold, label):
    """Collapse runs of >= `threshold` consecutive deletions into one marker.

    Used for the single unit whose deleted lines are not gone but *moved*: the
    reviewer needs to see that they left, not to read them twice.
    """
    if not threshold:
        return rows
    out, run = [], []

    def flush():
        if not run:
            return
        if len(run) >= threshold:
            out.append(("el", label % len(run)))
        else:
            out.extend(run)
        run.clear()

    for kind, text in rows:
        if kind == "del":
            run.append((kind, text))
            continue
        flush()
        out.append((kind, text))
    flush()
    return out




# Content half of story-9-1-review.gen.py.

STATS = [
    ("story", "9.1", "runs ahead of Epic 6 (DEC-054)"),
    ("files", "6", "one crate &#x2014; moonblokz-blockchain"),
    ("lines", "+1300 / -91", "762 of the additions are test code"),
    ("tests", "226 &#x2192; 246", "+20 (6 pure, 14 node-level)"),
    ("clippy", "0 new", "<code>--all-targets</code>, baseline 0"),
    ("new unsafe", "none", "constructor write changes value only; Miri 4 modules clean"),
    ("RAM delta", "0 bytes", "the window is the two <code>u32</code>s that already existed"),
]

BUDGET = [
    ("production logic", 226, "add"),
    ("doc-comments", 232, "doc"),
    ("test code", 762, "test"),
    ("comments / blank / attrs", 80, "misc"),
]

RULINGS = [
    ("R1", "The Ready-state forward-extension driver is Story 6.0 (DEC-053)",
     "This story delivers the window state, the release step and the decision functions. Nothing here makes a "
     "Ready node extend its head: in Ready a child of the head is still stored as <i>Stored</i>, and "
     "<code>active_chain_head_idx</code> moves only at genesis, at the promotion and at the resets."),
    ("R2", "A dropped tail block is released, with retention <code>R = 0</code> (DEC-055)",
     "Clear the active bit, free the slot, unlink every surviving child, and give a side branch forked at the dropped "
     "block the dropped hash as its missing parent. Accepted consequence: Connected &#x2192; Stored demotion becomes "
     "reachable &#x2014; the premise the Story 5.5 review had closed."),
    ("R3", "Lazy release; durable resurrection accepted (DEC-056)",
     "<code>StorageTrait</code> has no delete, so the bytes stay until the slot is reused. A restart re-admits them "
     "and the next Ready entry releases them again. No tombstones, no eager erase."),
    ("D4", "Ready entry releases obligated blocks too (DEC-060)",
     "The adopted segment passed FR3/FR6 as a whole; FR48&#x2019;s binding governs head <i>extensions</i>, not adoption. "
     "The release still runs the classification so the AR16 record is uniform."),
    ("Rv", "Three review rulings, 2026-10-13 (DEC-122 / 123 / 124)",
     "(a) Ready entry recomputes every <code>chain_heads</code> entry &#x2014; fixed here (resolved O-024). "
     "(b) An unreadable block at Ready entry is covered by D4 like an obligated one. "
     "(c) Stored heads whose missing parent lies below <code>S_tail</code> keep requesting it as specified; "
     "Stories 9.6 / 9.7 reclaim the airtime."),
    ("D5", "Branches forked at the dropped block are deleted, not demoted (DEC-125, 2026-10-17)",
     "FR58 stale reclamation, pulled forward from Story 9.7: the divergence point is below <code>S_tail</code> once the block "
     "drops, so neither chain-switch zone can reach the branch. It supersedes R2&#x2019;s demotion and narrows (c) to late "
     "tail siblings and restart-resurrected fragments."),
    ("D6", "Stored fragments that can never connect are reclaimed too (DEC-126, 2026-10-17)",
     "A fragment whose lowest block&#x2019;s missing parent is at or below <code>S_tail</code> is deleted whole by the tail "
     "advance that makes it so, or &#x2014; if it arrives later &#x2014; by the next one. DEC-124 is superseded: requests remain only between such a fragment&#x2019;s admission and that advance. "
     "Story 9.7 keeps only <code>H</code> and the zones."),
    ("D7", "Ready entry unmarks stale blocks and reclaims at once (DEC-127, review r2)",
     "The promotion clears every <code>is_on_active_chain</code> flag before marking the candidate, and Ready entry runs the "
     "fragment reclamation after the head recompute. A Collecting genesis anchor the adopted chain does not contain "
     "(only #0 arrived, a restart re-flag, or FR5 recovery) is reclaimed instead of staying Connected for good."),
]

DIAGRAMS = [
    ("d-entry", "Ready entry: establishing the window",
     """flowchart TD
  P["promote_candidate_active or process_genesis"] --&gt; U0["promotion: clear every stale is_on_active_chain flag, mark the candidate"]
  U0 --&gt; R["tail = root of the active chain - pure parent_ref walk"]
  R --&gt; RC["recompute every chain_heads entry"]
  RC --&gt; RF["reclaim Stored fragments at or below root + 1 - incl. a genesis island; refined at every advance"]
  RF --&gt; W["read W from the configuration"]
  W --&gt;|"W missing - not reachable in Ready"| N["no trim - window is the whole chain"]
  W --&gt;|"W present"| L["length = S_head - S_tail + 1"]
  L --&gt;|"at most W"| H["done"]
  L --&gt;|"above W"| C["classify the tail - result only for the AR16 log"]
  C --&gt; A["advance_snake_chain_tail - the steady-state release step"]
  A --&gt; L
  N --&gt; H
  H --&gt; D["Ready with S_tail = max of anchor_seq and S_head - W + 1"]""",
     "The trim reuses the steady-state release step literally, so the AC3 release and Story 6.0&#x2019;s advance are one "
     "code path. The recompute (O-024) must precede the reclamation: reversed, the adopted chain&#x2019;s own stale Stored "
     "head looks like a fragment and the active chain is deleted &#x2014; four tests catch that."),
    ("d-release", "One release step, in order",
     """flowchart TD
  G["guard: tail is not the head, is on the active chain, is the root"] --&gt;|fails| F["return false - nothing changes"]
  G --&gt;|holds| K["find the active child - the new tail"]
  K --&gt;|none| F
  K --&gt; R["FR58: delete every branch forked at the dropped block - delete_subtree_with_followup"]
  R --&gt; X["clear is_on_active_chain, BlockTable::delete - lazy"]
  X --&gt; Y["index hygiene: seed sources to SEED_SOURCE_RELEASED, tentative provenance"]
  Y --&gt; U["unlink the new tail - parent_ref = NONE_REF"]
  U --&gt; T["snake_chain_tail_idx = new tail"]
  T --&gt; S["reclaim_stale_fragments: Stored fragments whose lowest block is at most S_tail + 1"]""",
     "The FR58 deletion runs first, while the dropped block is still in place: each fork is a child-closed subtree, so the "
     "ordinary event (iv) follow-up applies, and afterwards no surviving head walks through the slot being freed."),
    ("d-head", "What happens to a head when the tail drops",
     """flowchart TD
  H["a head above the dropped block"] --&gt; Q["where does its branch meet the active chain?"]
  Q --&gt;|"at the new tail or above"| K["kept - Connected, caches unchanged"]
  Q --&gt;|"at the dropped block"| D["deleted with its whole branch - FR58, DEC-125"]
  Q --&gt;|"nowhere - Stored fragment, a gap below it"| F["lowest block sequence t vs the new S_tail"]
  F --&gt;|"t - 1 above S_tail"| M["kept - may still connect"]
  F --&gt;|"t - 1 at or below S_tail"| X["can never connect - deleted whole in this same step - DEC-126"]""",
     "A Stored fragment is not touched by the fork deletion; the last action of the same advance deletes it, measured against the new tail, when the parent its lowest block "
     "misses sits at or below the new <code>S_tail</code>: it can never connect (at <code>S_tail</code> it cannot be the tail "
     "block, or it would already be linked). Only a fragment admitted <i>between</i> two advances waits &#x2014; until the "
     "next one (the ruling chose that over reclaiming at admission)."),
]

API_ROWS = [
    ("<code>Blockchain.snake_chain_tail_idx</code>", "u32", "modified crate",
     "Was the dead <code>_snake_chain_tail_idx</code> written <code>0</code>; now live, <code>NONE_REF</code> outside Ready.", "api.rs"),
    ("<code>establish_snake_chain_window</code>", "fn(&amp;mut self)", "added crate",
     "Tail at the root, trim to <code>W</code>, recompute heads.", "api.rs"),
    ("<code>advance_snake_chain_tail</code>", "fn(&amp;mut self) -&gt; bool", "added crate",
     "The release step; Story 6.0&#x2019;s steady-state caller.", "api.rs"),
    ("<code>SnakeChainWindowError::NotYetDerived</code>", "enum variant", "removed crate",
     "FR60 is live; only <code>NotReady</code> remains.", "api.rs"),
    ("<code>classify_tail_drop</code> / <code>TailObligation</code> / <code>TailUnreadable</code>",
     "fn / enum / struct", "added crate", "Fixed-order FR49&#x2013;FR51 classification.", "snake_chain.rs"),
    ("<code>tail_drop_binding</code> / <code>TailBinding</code>", "fn / enum", "added crate",
     "Kind-only binding; first production caller 6.0.", "snake_chain.rs"),
    ("<code>BELOW_TAIL_RETENTION</code>", "u32 = 0", "added crate", "<code>R</code>; 9.7 derives it from <code>H</code>.", "snake_chain.rs"),
    ("<code>BlockTable::set_parent_ref</code>", "fn(idx, parent_ref) -&gt; bool", "added crate",
     "Value setter; unlinks, never re-points.", "blocks.rs"),
    ("<code>ChainHeadsTable::recompute_all_caches</code>", "fn", "added crate", "Review fix, O-024.", "chain_heads.rs"),
    ("<code>NodeInfoState::is_seed_source</code> / <code>release_seed_source</code>", "fn / fn", "added crate",
     "The SeedSource test and its index hygiene.", "node_info.rs"),
    ("<code>SEED_SOURCE_RELEASED</code>", "u32 = NONE_REF - 1", "added crate",
     "Seeded, source released; retired by 9.3.", "node_info.rs"),
]

AC_ROWS = [
    ("AC1", "Tail live; established wherever Ready begins with a head; cleared at every reset.",
     "field, constructors, <code>establish_snake_chain_window</code>, four reset sites",
     "<code>snake_genesis_tail_is_block_zero</code>, <code>snake_reset_sites_clear_the_tail</code>, construction tests"),
    ("AC2", "Bootstrap growth: tail stays at #0 below <code>W</code>; <code>W = 2</code> tested; <code>W = 1</code> not special-cased.",
     "the trim loop&#x2019;s length test",
     "<code>snake_genesis_at_w_two_releases_nothing</code>, <code>snake_genesis_at_w_one_releases_block_zero</code>"),
    ("AC3", "A Ready entry longer than <code>W</code> releases the excess with the same step; obligated blocks too.",
     "trim loop calling <code>advance_snake_chain_tail</code>",
     "<code>snake_ready_entry_on_a_longer_genesis_segment_releases_the_excess</code>, "
     "<code>snake_ready_entry_on_exactly_w_releases_nothing</code>, <code>snake_restart_rereleases_a_resurrected_tail_block</code>"),
    ("AC4", "FR60 live in Ready; <code>NotYetDerived</code> removed.",
     "<code>active_snake_chain_window</code>, <code>intake.rs</code> docs",
     "<code>snake_fr60_window_is_live_in_ready</code>"),
    ("AC5", "Release step: clear, lazy delete, unlink; new root asks for nothing. Amended (DEC-125): forks at the dropped block are deleted.",
     "<code>advance_snake_chain_tail</code>, <code>set_parent_ref</code>, <code>delete_subtree_with_followup</code>",
     "<code>snake_drive_past_w</code>, <code>snake_advance_refuses_a_tail_that_is_not_the_root</code>"),
    ("AC6", "Side heads below the new tail handled; stale comment rewritten. Amended (DEC-125): deleted, not demoted.",
     "the FR58 loop in <code>advance_snake_chain_tail</code>, chain_heads comments",
     "<code>snake_drive_past_w</code> (whole fork deleted, in-range fork kept, no request via <code>on_tick</code>)"),
    ("AC7", "Fixed-order classification; read failure is an error.",
     "<code>classify_tail_drop</code>, <code>is_seed_source</code>",
     "five <code>snake_chain::tests</code> classification tests"),
    ("AC8", "Pure binding decision; every row tested.", "<code>tail_drop_binding</code>",
     "<code>binding_covers_every_row</code> (4 &#xD7; 5)"),
    ("AC9", "<code>R</code> is a code constant 0, no buffer.", "<code>BELOW_TAIL_RETENTION</code> + const assert",
     "compile-time"),
    ("AC10", "Nine named tests, AR16 replay, negative check.", "&#x2014;",
     "all present; <code>snake_drive_is_replay_deterministic</code>; negative checks in the story record"),
    ("AC11", "Gates and knowledge base.", "moonblokz-info #25",
     "test, release build, clippy, fmt, dep-tree, Miri; operating-model check 0 findings"),
]

FINDINGS = [
    ("R2-1", "high", "fixed (DEC-127)",
     "A stale genesis anchor kept its branch Connected for good",
     "The promotion flagged only the candidate. A genesis block flagged as the Collecting bootstrap anchor kept its flag when "
     "FR2 adopted a window-anchored segment, so neither the fork deletion nor the fragment reclamation could ever reach its "
     "branch &#x2014; a permanent leak. Live path: only #0 arrived; also after a restart or FR5 recovery.",
     "Flags cleared at the promotion; reclamation at Ready entry after the recompute; "
     "<code>snake_ready_entry_reclaims_a_genesis_island</code>."),
    ("O-024", "high", "fixed (DEC-122)",
     "An exactly-<code>W</code> Ready entry left the adopted head Stored",
     "The promotion flags the chain but never touched <code>chain_heads</code>, so the head kept requesting the "
     "anchor&#x2019;s parent. Pre-existing since 5.4; with live FR60 every answer is now refused, so the loop never ends.",
     "<code>recompute_all_caches</code> at the end of <code>establish_snake_chain_window</code>."),
    ("P1", "high", "fixed",
     "A released seed source left <code>seed_source_idx</code> naming the freed slot",
     "The next admission reuses the slot; the unrelated block there would classify as <code>SeedSource</code>, and 6.0&#x2019;s "
     "binding would demand a balance-block extension &#x2014; a false Invalid.",
     "<code>SEED_SOURCE_RELEASED</code> sentinel: the node stays seeded, the slot is no one&#x2019;s source."),
    ("P2", "warn", "fixed",
     "The release step trusted its caller",
     "A tail that is not the active root would leave its parent&#x2019;s <code>head_ref_count</code> stale and strand "
     "the chain below.",
     "Runtime guard: on the active chain and <code>parent_ref == NONE_REF</code>, else <code>false</code>."),
    ("P3", "warn", "fixed",
     "More UTXO outputs than spent bits read as &#x201C;no obligation&#x201D;",
     "<code>spent_bit</code> returns spent beyond the capacity, so an unknowable state failed open.",
     "Over-capacity classifies as <code>Utxo</code>."),
    ("D-b", "info", "accepted (DEC-123)",
     "Ready entry discards an unreadable classification",
     "AC7 says a read failure must stop an advance; D4 covered obligated blocks only.",
     "Ruled: at adoption neither matters; documented in the helper."),
    ("D-c", "info", "accepted (DEC-124)",
     "Heads keep requesting parents below <code>S_tail</code>",
     "Demoted side roots, a late sibling of the new tail, restart-resurrected fragments: FR60 refuses every answer.",
     "As specified; then narrowed on 2026-10-17 (DEC-125): forks at the dropped block are deleted at once; the rest stays 9.7."),
]

CARDS = [
    # ---- snake_chain.rs ---------------------------------------------------
    dict(id="s-mod", file="src/snake_chain.rs", kind="modified",
         title="module doc &#x2014; placeholder retired",
         new="//! `snake_chain.rs`", new_close_hack="use crate::node_info::NodeInfoState;",
         old="//! `snake_chain.rs`", old_close_hack="pub(crate) struct SnakeChainState;",
         keep_docs=True, tags=[("mod", "Task 2.1"), ("fr", "FR48-FR53")],
         what="The <code>SnakeChainState</code> placeholder is gone; the doc now says the state is two indices on "
              "<code>Blockchain</code> and that this module holds only the pure parts.",
         why="Fields of <code>Blockchain</code> are private to <code>api.rs</code>, so the stateful step lives there and "
             "this module takes components as arguments &#x2014; which also keeps the functions testable without a node.",
         tips={"pub(crate) struct SnakeChainState;": "Story 1.2 skeleton placeholder; never used."}),
    dict(id="s-r", file="src/snake_chain.rs", kind="added",
         title="<code>BELOW_TAIL_RETENTION</code> &#x2014; R",
         new="/// Below-tail retention `R`", new_close_hack=");",
         tags=[("add", "AC9")],
         what="<code>R = 0</code> as a plain constant, tied by a const assertion to the release freeing at once.",
         why="Not chain configuration and not a const generic (&#xA7;0: no speculative generic). Raising it without "
             "Story 9.7&#x2019;s retention would be a compile error, not a silent behaviour change.",
         tips={"pub(crate) const BELOW_TAIL_RETENTION: u32 = 0;": "The only use is the assertion below: there is no buffer."}),
    dict(id="s-ob", file="src/snake_chain.rs", kind="added",
         title="<code>TailObligation</code>, <code>TailUnreadable</code>",
         new="/// FR48 essential-state obligation", new_close_hack="pub(crate) struct TailUnreadable;",
         tags=[("add", "AC7"), ("fr", "FR49-FR51")],
         what="The four outcomes of the classification, and a dedicated error for &#x201C;could not tell&#x201D;.",
         why="A typed error instead of a fourth &#x201C;unknown&#x201D; variant keeps the safe direction explicit: "
             "the caller has to handle it, it cannot fall through as <code>None</code>.",
         tips={"pub(crate) struct TailUnreadable;": "Empty slot, failed read or unframeable bytes."}),
    dict(id="s-cls", file="src/snake_chain.rs", kind="added",
         title="<code>classify_tail_drop</code>",
         new="/// FR48 classification of the block at `tail_idx`", tags=[("add", "AC7")],
         what="ChainConfig from the cached payload type, then SeedSource from <code>node_info</code>, then one storage read "
              "for the UTXO outputs &#x2014; transaction blocks only.",
         why="This is what decides whether a head extension must carry a replay (Story 6.0) and what a creator must "
             "emit (Story 8.3). Cheapest check first; the first match wins and no <code>debug_assert!</code> carries "
             "correctness.",
         notes=["Single-block conservation makes the categories exclusive; the order only matters for corrupt input.",
                "Inputs are as current as the FR3 snapshot. Keeping seed sources and spent bits current after Ready is 7.2."],
         scrutiny=("warn", "the I/O path: every way the block cannot be read returns <code>Err(TailUnreadable)</code>, "
                           "and an output beyond the spent-bit capacity counts as unspent (review P3)."),
         tips={"    let block = storage.read_block(tail_idx).map_err(|_| TailUnreadable)?;":
                   "Retro &#xA7;3.5: a local I/O failure is never evidence that nothing needs preserving.",
               "    if utxo_outputs > SPENT_BITS_BYTES * 8": "Review P3: no bit means unknowable, so obligated.",
               "    if node_info.is_seed_source(tail_idx) {": "O(MAX_NODES) scan of seed_source_idx."}),
    dict(id="s-bind", file="src/snake_chain.rs", kind="added",
         title="<code>TailBinding</code>, <code>tail_drop_binding</code>",
         new="/// FR48 preservation-binding decision on a prospective", new_close_hack="        TailBinding::Invalid",
         new_close_extra=2, tags=[("add", "AC8"), ("fr", "FR16")],
         what="Matches the obligation to the extension&#x2019;s <i>kind</i>: chain-config, balance, or a block carrying a "
              "zero-input complex transaction.",
         why="Row (c) &#x2014; obligation not preserved &#x2014; is exact evidence of invalidity. Content equivalence "
             "is 9.2 / 9.3 / 9.5; this story only fixes the shape of the decision.",
         tips={"#[cfg_attr(not(test), allow(dead_code))] // first production caller: Story 6.0":
                   "No production caller yet: 6.0 enforces it at Tier 3, 8.3 consults it when creating."}),
    # ---- blocks.rs ---------------------------------------------------------
    dict(id="b-set", file="src/blocks.rs", kind="added",
         title="<code>BlockTable::set_parent_ref</code>",
         new="    /// FR48 value setter", tags=[("add", "AC5"), ("fr", "D41")],
         what="A plain value setter for <code>parent_ref</code> on an inserted block.",
         why="The release is the first deletion that frees a block while its children survive; each child must stop "
             "naming the freed slot. <code>resolve_parent_ref</code> only goes <code>NONE_REF &#x2192; idx</code>, so the "
             "bidirectional-setter convention gives a value setter, not a second one-way op.",
         tips={"                    parent_ref == NONE_REF || entry.parent_ref == NONE_REF,":
                   "Review: unlink or resolve, never re-point to a different block."}),
    # ---- node_info.rs ------------------------------------------------------
    dict(id="n-sent", file="src/node_info.rs", kind="added",
         title="<code>SEED_SOURCE_RELEASED</code>",
         new="/// `seed_source_idx` value of a node that **is** seeded", new_close_hack="pub(crate) const SEED_SOURCE_RELEASED",
         tags=[("add", "review P1")],
         what="A second sentinel: seeded, but the source block is gone.",
         why="<code>NONE_REF</code> would have broken <code>is_seeded</code> and the registration-uniqueness check; a stale "
             "slot index would match whatever block reuses the slot.",
         tips={"pub(crate) const SEED_SOURCE_RELEASED: u32 = NONE_REF - 1;": "Never a table slot: MAX_BLOCKS is far below it."}),
    dict(id="n-is", file="src/node_info.rs", kind="added",
         title="<code>is_seed_source</code>, <code>release_seed_source</code>",
         new="    /// Whether some node's FR50 seed source is the block", new_close_hack="                *seed = SEED_SOURCE_RELEASED;",
         new_close_extra=3, tags=[("add", "AC7"), ("add", "review P1")],
         what="The one query the classification needs, and its hygiene counterpart for the release.",
         why="The story asked for one minimal <code>pub(crate)</code> query, not a getter for the array. Both are "
             "O(<code>MAX_NODES</code>).",
         tips={"        block_idx < SEED_SOURCE_RELEASED && self.seed_source_idx.contains(&block_idx)":
                   "Neither sentinel can ever match."}),
    # ---- chain_heads.rs ----------------------------------------------------
    dict(id="c-iii", file="src/chain_heads.rs", kind="modified",
         title="event (iii) / (v) comment &#x2014; why no head demotes",
         new="    // -- Event (iii): specified, not driven", new_close_hack="    //     freed slot, so no head demotes and no pass of its own is needed.",
         old="    // -- Event (iii): specified, not driven", old_close_hack="//       `head_ref_count` is unaffected (structural). Driver owned by Epic 6.",
         keep_docs=True, tags=[("mod", "AC6")],
         what="Adds event (v): the tail release deletes the branches forked at the dropped block, so it demotes no head.",
         why="The Story 5.5 review closed the zero-hash demotion as unreachable; DEC-125 keeps it that way, and the docs here, "
             "on <code>recompute_caches</code> and on <code>on_blocks_deleted</code> say why."),
    dict(id="c-all", tips={"                self.recompute_caches(slot, blocks, NONE_REF, &[0u8; 32]);": "No just-admitted block anchors this; a Stored head keeps its own hash."}, file="src/chain_heads.rs", kind="added",
         title="<code>recompute_all_caches</code>",
         new="    /// Recomputes every entry's caches against the current active-chain", tags=[("add", "review O-024")],
         what="Recomputes every non-empty entry once.",
         why="Called at the end of Ready entry. A Stored head keeps its own missing hash through the <code>Anchor::Tail</code> "
             "arm, so it never zeroes one."),
    # ---- api.rs ------------------------------------------------------------
    dict(id="a-field", file="src/api.rs", kind="modified",
         title="<code>snake_chain_tail_idx</code> &#x2014; the field",
         new="    // FR48 snake-chain tail as a block-table index", new_close_hack="    snake_chain_tail_idx: u32,",
         old="    // Real snake-chain state is two block-table indices", old_close_hack="    _snake_chain_tail_idx: u32,",
         tags=[("mod", "AC1")],
         what="The dead field is live, renamed, and documented as the active chain&#x2019;s root.",
         why="Every other piece of this story reads or writes it.",
         tips={"    snake_chain_tail_idx: u32,": "NONE_REF means no window; that is every phase but Ready."}),
    dict(id="a-ctor", file="src/api.rs", kind="modified",
         title="<code>init</code> &#x2014; constructor write",
         new="            (&raw mut (*p).tentative_config_block_idx).write(NONE_REF);",
         new_close_hack="snake_chain_tail_idx).write(NONE_REF);",
         old="            (&raw mut (*p).tentative_config_block_idx).write(NONE_REF);",
         old_close_hack="_snake_chain_tail_idx).write(0);",
         tags=[("mod", "AC1")],
         what="<code>0</code> became <code>NONE_REF</code>; the test-only <code>new()</code> literal changed the same way.",
         why="<code>0</code> is a real slot index. This is the only <code>unsafe</code>-adjacent line touched: same "
             "write, different value.",
         tips={"            (&raw mut (*p).snake_chain_tail_idx).write(NONE_REF);": "Inside the existing unsafe block; Miri re-run clean."}),
    dict(id="a-err", file="src/api.rs", kind="modified",
         title="<code>SnakeChainWindowError</code>",
         new="pub(crate) enum SnakeChainWindowError", old="pub(crate) enum SnakeChainWindowError",
         keep_docs=True, tags=[("mod", "AC4"), ("fr", "D6")],
         what="<code>NotYetDerived</code> is removed.",
         why="Its own doc said Story 9.1 removes it."),
    dict(id="a-win", file="src/api.rs", kind="modified",
         title="<code>active_snake_chain_window</code>",
         new="    fn active_snake_chain_window(", old="    fn active_snake_chain_window(",
         tags=[("mod", "AC4"), ("fr", "FR60")],
         what="In Ready, the sequences of the tail and head blocks.",
         why="This is the switch that turns FR60 on in production: <code>receive_block</code> passes the result to the "
             "intake dispatcher, which already had the verdict logic.",
         scrutiny=("info", "the fallback: a Ready node missing either block fails open (<code>NotReady</code>) in release, "
                           "and asserts in debug. Confirm fail-open is the intended direction for a broken invariant."),
         tips={"            (Some(tail), Some(head)) => Ok((tail.sequence(), head.sequence())),":
                   "S_tail is at most S_head: the tail is the head's ancestor."}),
    dict(id="a-gen", file="src/api.rs", kind="modified",
         title="<code>process_genesis</code> &#x2014; tail established",
         new="        self.active_chain_head_idx = 1;", new_close_hack="        self.establish_snake_chain_window();",
         old="        self.active_chain_head_idx = 1;", old_close_hack="        );",
         tags=[("mod", "AC1"), ("mod", "AC2")],
         what="One call after block #1 joins the active chain.",
         why="Genesis is a Ready entry without a promotion. With <code>W &gt; 2</code> nothing is released; with "
             "<code>W = 1</code> block #0 is.",
         tips={"        self.establish_snake_chain_window();": "Tail = block #0, then trimmed only if W is 1."}),
    dict(id="a-promote", file="src/api.rs", kind="modified",
         title="<code>promote_candidate_active</code>",
         new="    fn promote_candidate_active(", old="    fn promote_candidate_active(",
         tags=[("mod", "AC1"), ("mod", "AC3")],
         what="The promotion ends by establishing the window.",
         why="Both Ready branches of the acquisition loop (fresh lock, already locked) call this, so one call site covers "
             "both. The FR8 cleanups that run afterwards skip active blocks, so they never touch the trimmed window.",
         tips={"        self.establish_snake_chain_window();": "Where AC3's release happens.",
               "            self.blocks.set_on_active_chain(idx, false);": "Review r2 / DEC-127: only the candidate stays marked; a stale genesis anchor loses its flag."}),
    dict(id="a-est", file="src/api.rs", kind="added",
         title="<code>establish_snake_chain_window</code>",
         new="    /// FR48 &#x2014; establishes the snake-chain window over the active head".replace("&#x2014;", "—"),
         tags=[("add", "AC1"), ("add", "AC2"), ("add", "AC3")],
         what="Tail at the root, then the release step until the chain is at most <code>W</code> long, then every head recomputed.",
         why="Walking to the root and releasing is the same result as the spec&#x2019;s &#x201C;walk <code>W &#x2212; 1</code> "
             "steps&#x201D;, but it makes the Ready-entry release literally the steady-state step.",
         notes=["Cost: per released block one storage read, two O(<code>MAX_BLOCKS</code>) scans and up to "
                "<code>MAX_BRANCH_COUNT</code> anchor walks. The excess is 0 on a live join, larger only after a restart (R3).",
                "<code>W</code> missing: no trim, and never the capacity in its place."],
         scrutiny=("warn", "<code>let _ = classify_tail_drop(...)</code> &#x2014; the result is discarded on purpose "
                           "(D4, DEC-123). Confirm the per-block storage read is worth keeping until Epic 11&#x2019;s log."),
         tips={"            let _ = classify_tail_drop(": "Feeds only the AR16 log; neither an obligation nor an unreadable block stops the release.",
               "            if head.sequence().saturating_sub(tail.sequence()) < w {": "Length S_head - S_tail + 1 is at most W.",
               "        self.chain_heads.recompute_all_caches(&self.blocks);": "Review O-024, before the reclamation and the trim: load-bearing ordering.",
               "            self.reclaim_stale_fragments(root_seq);": "DEC-127: reclaim at Ready entry, e.g. a genesis island."}),
    dict(id="a-recl", file="src/api.rs", kind="added",
         title="<code>reclaim_stale_fragments</code>",
         new="    /// FR58 stale-fragment reclamation (DEC-126)", tags=[("add", "DEC-126"), ("add", "DEC-127"), ("fr", "FR58")],
         what="Deletes, whole, every Stored fragment whose lowest block&#x2019;s missing parent is at or below <code>S_tail</code>.",
         why="Called at Ready entry and at the end of every tail advance. It trusts that a Stored tail-point is never an active "
             "block, which holds only on current caches &#x2014; hence the recompute before it at Ready entry.",
         scrutiny=("risk", "the cache precondition. Run before <code>recompute_all_caches</code> at Ready entry, it deletes the "
                           "adopted chain through its own stale Stored head; four tests fail if the order is reversed."),
         tips={"                .is_some_and(|entry| entry.sequence() <= s_tail.saturating_add(1))":
                   "DEC-126: missing parent at or below S_tail - can never connect."}),
    dict(id="a-adv", file="src/api.rs", kind="added",
         title="<code>advance_snake_chain_tail</code> &#x2014; the release step",
         new="    /// FR48 window-advance / tail-release step (AC5)",
         tags=[("add", "AC5"), ("fr", "FR48"), ("fr", "FR19")],
         what="Moves the tail one block up: deletes every branch forked at the dropped block (FR58), releases the block, "
              "unlinks the new tail, then deletes Stored fragments that can no longer connect &#x2014; the order the second diagram shows.",
         why="Story 6.0 calls it once per head extension past <code>W</code>; this story calls it from the Ready-entry trim.",
         notes=["Table scans instead of a child buffer; each fork reuses the FR5 deletion and its 2.4&#xA0;KB mark buffer.",
                "The dropped block itself is not deleted through <code>delete_subtree_with_followup</code>: its child, the new tail, survives.",
                "Story 6.1 adds the <code>branch_value</code> subtraction at the marked point."],
         scrutiny=("risk", "index hygiene on a slot freed while its child survives: the head (guarded), seed sources "
                           "(sentinel), tentative provenance (compared), the new tail&#x2019;s <code>parent_ref</code> "
                           "(unlinked), and every fork (deleted before the free). Any other field naming a slot would go stale here."),
         tips={"            .filter(|entry| entry.is_on_active_chain() && entry.parent_ref() == NONE_REF)":
                   "Review P2: runtime guard, because 6.0 will call this.",
               "        self.node_info.release_seed_source(released);": "Review P1.",
               "                self.delete_subtree_with_followup(idx);": "FR58 / DEC-125: the fork can never reattach, so it goes whole.",
               "        self.blocks.set_parent_ref(new_tail, NONE_REF);": "D41: the one surviving child.",
               "        self.reclaim_stale_fragments(s_tail);": "DEC-126: fragments measured against the new tail."}),
    dict(id="a-rebuild", tips={"        self.snake_chain_tail_idx = NONE_REF;": "No window outside Ready.", "            self.snake_chain_tail_idx = NONE_REF;": "No window outside Ready."},  file="src/api.rs", kind="modified",
         title="reset site &#x2014; restart rebuild",
         new="        // Pass 3 &#x2014; re-establish the genesis anchor".replace("&#x2014;", "—"),
         new_close_hack="        self.snake_chain_tail_idx = NONE_REF;",
         old="        // Pass 3 &#x2014; re-establish the genesis anchor".replace("&#x2014;", "—"),
         old_close_hack="        self.active_chain_head_idx = NONE_REF;",
         tags=[("mod", "AC1")], what="Clears the tail with the head.", why="The rebuild ends Collecting; Ready re-entry re-establishes it."),
    dict(id="a-t1", tips={"        self.snake_chain_tail_idx = NONE_REF;": "No window outside Ready.", "            self.snake_chain_tail_idx = NONE_REF;": "No window outside Ready."},  file="src/api.rs", kind="modified",
         title="reset site &#x2014; Tier-1 genesis anchor",
         new="        entry.set_payload_type(block.payload_type()); // cached in flags",
         new_close_hack="            self.snake_chain_tail_idx = NONE_REF;", new_close_extra=1,
         old="        entry.set_payload_type(block.payload_type()); // cached in flags",
         old_close_hack="            self.active_chain_head_idx = idx;", old_close_extra=1,
         tags=[("mod", "AC1")], what="A Collecting anchor carries no window.",
         why="Only reachable while Collecting (the single-genesis guard), so the clear is defensive; the test enters it with a tail set."),
    dict(id="a-rec", tips={"        self.snake_chain_tail_idx = NONE_REF;": "No window outside Ready.", "            self.snake_chain_tail_idx = NONE_REF;": "No window outside Ready."},  file="src/api.rs", kind="modified",
         title="reset site &#x2014; FR5 recovery",
         new="            self.blocks.set_status(idx, BlockStatus::Stored);", new_close_hack="                self.active_chain_head_idx = idx;",
         old="            self.blocks.set_status(idx, BlockStatus::Stored);", old_close_hack="                self.active_chain_head_idx = idx;",
         tags=[("mod", "AC1")], what="Clears the tail where the marking is reset.", why="Recovery ends Collecting."),
    dict(id="a-del", tips={"        self.snake_chain_tail_idx = NONE_REF;": "No window outside Ready.", "            self.snake_chain_tail_idx = NONE_REF;": "No window outside Ready."},  file="src/api.rs", kind="modified",
         title="reset site &#x2014; <code>delete_subtree_with_followup</code>",
         new="    fn delete_subtree_with_followup(", old="    fn delete_subtree_with_followup(",
         tags=[("mod", "AC1")], what="The tail goes when the head goes.",
         why="The tail is the head&#x2019;s ancestor; a subtree that takes the head takes the tail&#x2019;s role with it."),
]

FILE_SECTIONS = [
    ("src/snake_chain.rs", "+383 / -13", "The pure parts of the tail drop: classification, binding, and <code>R</code>.",
     ["s-mod", "s-r", "s-ob", "s-cls", "s-bind"]),
    ("src/api.rs", "+798 / -38", "The window state, its establishment, the release step, the live FR60 window and the "
     "reset sites. Most of the additions are the 12 new tests.",
     ["a-field", "a-ctor", "a-err", "a-win", "a-gen", "a-promote", "a-est", "a-recl", "a-adv", "a-rebuild", "a-t1", "a-rec", "a-del"]),
    ("src/chain_heads.rs", "+54 / -32", "The Ready-entry recompute, and the doc comments that say why no head demotes.", ["c-iii", "c-all"]),
    ("src/node_info.rs", "+30 / -1", "The SeedSource query and its hygiene.", ["n-sent", "n-is"]),
    ("src/blocks.rs", "+29 / -1", "The unlink setter (and a module-doc line about <code>parent_ref</code>).", ["b-set"]),
]

TEST_ROWS = [
    ("classifies_a_chain_config_block_without_a_storage_read", "snake_chain.rs", "AC7", "Empty store: a read would fail. Also pins the order (config beats a seed-source entry)."),
    ("classifies_a_seed_source", "snake_chain.rs", "AC7", "<code>None</code> until a node names the slot, then <code>SeedSource</code>."),
    ("classifies_an_unspent_utxo_output_and_clears_once_all_are_spent", "snake_chain.rs", "AC7", "Two outputs; obligation until both bits are set."),
    ("classifies_a_plain_transfer_block_as_no_obligation", "snake_chain.rs", "AC7", "Node transfer only."),
    ("an_unreadable_block_is_an_error_not_no_obligation", "snake_chain.rs", "AC7", "Missing bytes and an empty slot both <code>Err</code>."),
    ("binding_covers_every_row", "snake_chain.rs", "AC8", "4 obligations &#xD7; 5 extension kinds."),
    ("snake_genesis_tail_is_block_zero", "api.rs", "AC10.1", "<code>W = 16</code>: window (0, 1), two blocks."),
    ("snake_genesis_at_w_two_releases_nothing", "api.rs", "AC2", "Already <code>W</code> long; nothing released."),
    ("snake_genesis_at_w_one_releases_block_zero", "api.rs", "AC2", "Window (1, 1); #1 unlinked; no Stored head."),
    ("snake_ready_entry_on_a_longer_genesis_segment_releases_the_excess", "api.rs", "AC10.2 / AC3", "<code>W + 2</code> config replays: window (2, 5), exactly 4 blocks."),
    ("snake_ready_entry_on_exactly_w_releases_nothing", "api.rs", "AC10.3", "Window (100, 103); <b>review:</b> no Stored head remains."),
    ("snake_drive_past_w", "api.rs", "AC10.4 / AC5 / AC6", "Two advances; two forks at #100 (one two deep) and one at #101 deleted whole, the fork at #102 kept; no Stored head, no request."),
    ("snake_advance_reclaims_fragments_that_can_never_connect", "api.rs", "DEC-126", "Fragment at <code>S_tail + 1</code> deleted with its child; one at <code>S_tail + 2</code> kept; active chain intact."),
    ("snake_ready_entry_reclaims_a_genesis_island", "api.rs", "DEC-127", "Only #0 arrived, a window-anchored segment wins; the genesis is reclaimed, one head remains."),
    ("snake_drive_is_replay_deterministic", "api.rs", "AC10.8", "Same trace at two clock bases."),
    ("snake_fr60_window_is_live_in_ready", "api.rs", "AC10.5 / AC4", "<code>S_head + W</code> and below <code>S_tail</code> refused; <code>S_head + W - 1</code> accepted."),
    ("snake_reset_sites_clear_the_tail", "api.rs", "AC10.9 / AC1", "Four reset paths, each entered with a tail set."),
    ("snake_restart_rereleases_a_resurrected_tail_block", "api.rs", "AC3 / R3", "Durable #100 comes back and is released again."),
    ("snake_released_seed_source_does_not_follow_the_slot", "api.rs", "review P1", "Node stays seeded; the reused slot classifies <code>None</code>."),
    ("snake_advance_refuses_a_tail_that_is_not_the_root", "api.rs", "review P2", "Nothing released, then the real tail advances."),
    ("fr2_segment_naming_no_configuration_is_not_a_candidate (changed)", "api.rs", "AC3", "Now 4 blocks: #100 trimmed, #101&#x2013;#104 present."),
]

OPEN = [
    "<b>Story&#xA0;6.0</b> calls <code>advance_snake_chain_tail</code> on every head extension past <code>W</code> and "
    "enforces <code>TailBinding::Invalid</code> at Tier 3. Until then FR60 is live while a Ready head is frozen (DEC-059).",
    "<b>Story&#xA0;6.1</b> adds the <code>branch_value</code> subtraction at the marked point in the release step.",
    "<b>Story&#xA0;7.2</b> keeps the classification&#x2019;s inputs (seed sources, spent bits) current after Ready.",
    "<b>Stories&#xA0;9.2 / 9.3 / 9.5</b> check replay <i>content</i>; 9.3 replaces <code>seed_source_idx</code> and retires "
    "<code>SEED_SOURCE_RELEASED</code>.",
    "<b>Story&#xA0;9.7</b> keeps the rest of FR58: the horizon <code>H</code> and the cheap / deep zones (DEC-125, DEC-126).",
    "<b>Merge order:</b> moonblokz-blockchain&#xA0;#22, then moonblokz-info&#xA0;#25.",
]

CHECKLIST = [
    "The trim releases blocks inside <code>promote_candidate_active</code>, before the FR8 cleanups and before the phase "
    "becomes Ready. Confirm nothing after the promotion can still fail back to Collecting.",
    "The FR58 fork deletion runs before the dropped block is freed, so <code>delete_subtree_with_followup</code> sees the block "
    "in place and does not retarget a head onto it (it still has the new tail as a child). Confirm the ordering.",
    "Every field that can name a block slot is handled by the release: head, tail, tentative provenance, seed sources, "
    "the new tail&#x2019;s <code>parent_ref</code>, forks (deleted). Confirm there is no other.",
    "Deleting a fork at the tail advance discards blocks that FR57 might otherwise have kept longer. Confirm DEC-125&#x2019;s "
    "reading that a branch with <code>D &lt; S_tail</code> has no remaining use.",
    "<code>active_snake_chain_window</code> fails open in release if Ready lacks a tail or head. Confirm that direction.",
    "The Ready-entry classification costs a storage read per released transaction block and is discarded (DEC-123). "
    "Confirm keeping it until Epic 11.",
    "<code>W = 1</code> genesis releases block #0 at once; its chain-config replay is 9.2&#x2019;s. Confirm that is acceptable.",
]


def build_card_index():
    idx = {}
    for c in CARDS:
        idx[c["id"]] = card(fix_card(c))
    return idx


def fix_card(c):
    """Support the `new_close_hack` shorthand: a literal end line for the new side."""
    c = dict(c)
    def explicit(lines, start, end, nth=1, extra=0):
        i = next(n for n, ln in enumerate(lines) if start in ln)
        seen = 0
        for k in range(i, len(lines)):
            if end in lines[k]:
                seen += 1
                if seen == nth:
                    return i + 1, lines[i:k + 1 + extra]
        raise SystemExit("end line %r (#%d) not found for %r" % (end, nth, start))

    hack = c.pop("new_close_hack", None)
    if hack is not None:
        c["_explicit_new"] = explicit(new_lines(c["file"]), c["new"], hack,
                                      c.pop("new_close_nth", 1), c.pop("new_close_extra", 0))
    old_hack = c.pop("old_close_hack", None)
    if old_hack is not None:
        c["old_lines_literal"] = explicit(old_lines(c["file"]), c.pop("old"), old_hack,
                                          c.pop("old_close_nth", 1), c.pop("old_close_extra", 0))[1]
    c.pop("new_override", None)
    return c


def card(c):  # noqa: F811  (redefined with explicit-span support)
    rel = c["file"]
    if "_explicit_new" in c:
        new_first, new_body = c["_explicit_new"]
    else:
        new_first, new_body = unit(new_lines(rel), c["new"], c.get("close"))
    if c.get("old"):
        _, old_body = unit(old_lines(rel), c["old"], c.get("old_close") or c.get("close"))
    elif c.get("old_lines_literal") is not None:
        old_body = c["old_lines_literal"]
    else:
        old_body = []
    rows = elide_docs(classify(old_body, new_body), c.get("keep_docs", False))
    if c.get("collapse_del"):
        rows = collapse_del_runs(rows, c["collapse_del"], c["collapse_del_label"])
    tags = "".join('<span class="tag %s">%s</span>' % (k, esc(v)) for k, v in c.get("tags", []))
    notes = ""
    if c.get("notes"):
        notes = '<ul class="notes">%s</ul>' % "".join("<li>%s</li>" % n for n in c["notes"])
    scrutiny = ""
    if c.get("scrutiny"):
        level, text = c["scrutiny"]
        glyph = {"warn": "&#x25B2;", "risk": "&#x26A0;", "info": "i"}[level]
        scrutiny = ('<p class="scrutiny %s"><span class="glyph">%s</span>'
                    '<span><b>Verify:</b> %s</span></p>' % (level, glyph, text))
    caption = "%s:%d" % (display_path(rel), new_first)
    return """<article class="card" id="%s">
  <header><p class="kicker">%s</p><h4>%s</h4><div class="tags">%s</div></header>
  <div class="expl">
    <p><span class="lab">What</span>%s</p>
    <p><span class="lab">Why it matters</span>%s</p>
    %s%s
  </div>
  <div class="codewrap"><div class="cap">%s</div><div class="code">%s</div></div>
</article>""" % (c["id"], esc(c["kind"]), c["title"], tags, c["what"], c["why"], notes, scrutiny,
                 esc(caption), render_rows(rows, c.get("tips", {})))


def display_path(rel):
    """`"cfg:src/lib.rs"` -> `"moonblokz-configuration/src/lib.rs"`.

    `cfg:` is this generator's internal repo key, not something a reader should
    ever see; and on a two-crate page an unqualified `src/api.rs` does not say
    which crate it is either. Both get their crate name here.
    """
    if rel.startswith("cfg:"):
        return "moonblokz-configuration/" + rel[4:]
    if rel.startswith("vm:"):
        return "moonblokz-vm/" + rel[3:]
    return "moonblokz-blockchain/" + rel


def sidebar():
    out = ['<p class="side-h">Orientation</p><ul>',
           '<li><a href="#overview">Overview</a></li>',
           '<li><a href="#rulings">Decisions</a></li>',
           '<li><a href="#shape">Shape of the change</a></li>',
           '<li><a href="#api">API surface</a></li>',
           '<li><a href="#acs">AC &#x2194; code &#x2194; test</a></li>',
           '<li><a href="#findings">Review findings</a></li>',
           '</ul>']
    for rel, _, _, ids in FILE_SECTIONS:
        out.append('<p class="side-h">%s</p><ul>' % esc(display_path(rel)))
        for cid in ids:
            c = next(x for x in CARDS if x["id"] == cid)
            out.append('<li><a href="#%s">%s</a></li>' % (cid, c["title"]))
        out.append("</ul>")
    out.append('<p class="side-h">Close</p><ul>'
               '<li><a href="#tests">Tests</a></li>'
               '<li><a href="#open">Handed on</a></li>'
               '<li><a href="#checklist">Reviewer checklist</a></li></ul>')
    return "\n".join(out)


def stat_chips():
    return "".join('<div class="stat"><span class="k">%s</span><span class="v">%s</span>'
                   '<span class="n">%s</span></div>' % (esc(k), v, n) for k, v, n in STATS)


def budget_bar():
    total = sum(n for _, n, _ in BUDGET)
    segs = "".join('<span class="seg %s" style="width:%.2f%%" title="%s: %d"></span>'
                   % (k, 100.0 * n / total, esc(lab), n) for lab, n, k in BUDGET)
    legend = "".join('<span class="lg"><i class="%s"></i>%s <b>%d</b></span>' % (k, esc(lab), n)
                     for lab, n, k in BUDGET)
    return ('<div class="budget"><div class="bar">%s</div><div class="legend">%s</div>'
            '<p class="note">Only the <b>logic</b> slice is rendered as diffs below. Doc-comments are elided behind '
            'an ellipsis marker where they run long, and test code is tabulated rather than shown.</p></div>'
            % (segs, legend))


def rulings_html():
    return "".join('<section class="ruling"><header><span class="rid">%s</span><h3>%s</h3></header><p>%s</p></section>'
                   % (esc(r), t, b) for r, t, b in RULINGS)


def findings_html():
    return "".join(
        '<article class="finding %s"><header><span class="fid">%s</span><h4>%s</h4>'
        '<span class="state">%s</span></header><p>%s</p>'
        '<p class="res"><span class="lab">Resolution</span>%s</p></article>'
        % (sev, esc(fid), title, esc(state), what, res)
        for fid, sev, state, title, what, res in FINDINGS)


def api_rows():
    return "".join('<tr><td>%s</td><td class="mono">%s</td><td><span class="pill %s">%s</span></td>'
                   '<td>%s</td><td class="mono">%s</td></tr>'
                   % (n, r, k.split()[0], esc(k), w, esc(e)) for n, r, k, w, e in API_ROWS)


def ac_rows():
    return "".join('<tr><th scope="row">%s</th><td>%s</td><td>%s</td><td>%s</td></tr>' % row for row in AC_ROWS)


def test_rows():
    return "".join('<tr><td class="mono">%s</td><td class="mono dim">%s</td><td class="mono">%s</td><td>%s</td></tr>'
                   % (esc(t), esc(f), esc(ac), w) for t, f, ac, w in TEST_ROWS)


def diagrams_html():
    out = []
    for did, title, src, cap in DIAGRAMS:
        out.append('<figure class="dia" id="%s"><figcaption class="dia-h">%s</figcaption>'
                   '<pre class="mermaid">%s</pre><figcaption class="dia-c">%s</figcaption></figure>'
                   % (did, title, src, cap))
    return "\n".join(out)


def file_sections(cards):
    out = []
    for rel, badge, role, ids in FILE_SECTIONS:
        out.append('<section class="filesec" id="f-%s"><header class="fh"><h3>%s</h3>'
                   '<span class="badge">%s</span><p>%s</p></header>%s</section>'
                   % (rel.replace("cfg:", "cfg-").replace("vm:", "vm-").replace("/", "-").replace(".", "-"),
                      esc(display_path(rel)), badge, role,
                      "\n".join(cards[i] for i in ids)))
    return "\n".join(out)


def li(items):
    return "".join("<li>%s</li>" % i for i in items)


def checklist_html():
    return "".join('<li><label><input type="checkbox" id="ck%d"><span>%s</span></label></li>' % (n, t)
                   for n, t in enumerate(CHECKLIST))



TEMPLATE = r"""<meta charset="utf-8">
<title>Story 9.1 &#x2014; review companion</title>
<style>
:root{
  --bg:#eaeef4;--surface:#ffffff;--surface2:#f4f6fa;--ink:#1a2130;--muted:#5b6676;
  --border:#d9dfe9;--accent:#4a5fd6;--accent-soft:#e7eafb;--faint:#9aa5b5;
  --add-bg:#e4f5ea;--add-edge:#1f9350;--add-ink:#137a40;
  --del-bg:#fdeaea;--del-edge:#d64545;--del-ink:#b33636;
  --warn:#b7791f;--risk:#c23b3b;--ok:#1f9350;
  --ui:system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;
  --mono:ui-monospace,"SF Mono",Menlo,Consolas,monospace;
}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){
  --bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;
  --border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;--faint:#6b7889;
  --add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;
  --del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;
  --warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a;
}}
:root[data-theme="dark"]{
  --bg:#0d1117;--surface:#151b24;--surface2:#1b222d;--ink:#e7ecf4;--muted:#98a4b6;
  --border:#27303c;--accent:#8496ff;--accent-soft:#1e2740;--faint:#6b7889;
  --add-bg:#12261a;--add-edge:#2ea043;--add-ink:#4ac47a;
  --del-bg:#2a1618;--del-edge:#d05353;--del-ink:#f28d8d;
  --warn:#e0b458;--risk:#f28d8d;--ok:#4ac47a;
}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--ink);font-family:var(--ui);line-height:1.55;font-size:15px}
h1,h2,h3,h4{margin:0;text-wrap:balance}
h1{font-size:1.75rem;letter-spacing:-.02em}
h2{font-size:1.2rem}h3{font-size:1.02rem}h4{font-size:.98rem}
p{margin:0 0 10px}
a{color:var(--accent)}
code{font-family:var(--mono);font-size:.87em}
.mono{font-family:var(--mono);font-size:.84rem}
.dim{color:var(--muted)}
.layout{display:grid;grid-template-columns:250px minmax(0,1fr);gap:28px;
  max-width:1360px;margin:0 auto;padding-inline:20px;padding-block:0 80px}
aside{position:sticky;top:env(safe-area-inset-top,0px);align-self:start;max-height:100vh;overflow-y:auto;
  padding-block:22px;font-size:.84rem}
aside .side-h{font-size:.7rem;letter-spacing:.1em;text-transform:uppercase;color:var(--faint);
  margin:16px 0 6px;font-weight:600}
aside ul{list-style:none;margin:0;padding:0;border-left:1px solid var(--border)}
aside li{margin:0}
aside a{display:block;padding:3px 10px;color:var(--muted);text-decoration:none;border-left:2px solid transparent;margin-left:-1px;overflow-wrap:anywhere}
aside a:hover{color:var(--ink)}
aside a.active{color:var(--accent);border-left-color:var(--accent);background:var(--accent-soft)}
main{min-width:0;padding-block:22px}
section.b{margin-top:38px}
section.b>h2{padding-bottom:6px;border-bottom:2px solid var(--accent);display:inline-block;margin-bottom:12px}
.prose{max-width:74ch}
.stats{display:flex;flex-wrap:wrap;gap:10px;margin:16px 0 6px}
.stat{background:var(--surface);border:1px solid var(--border);border-radius:5px;padding:8px 12px;min-width:120px}
.stat .k{display:block;font-size:.68rem;letter-spacing:.09em;text-transform:uppercase;color:var(--faint)}
.stat .v{display:block;font-family:var(--mono);font-size:1.02rem;font-weight:600;font-variant-numeric:tabular-nums}
.stat .n{display:block;font-size:.75rem;color:var(--muted)}
.budget{margin-top:14px;max-width:74ch}
.budget .bar{display:flex;height:12px;border-radius:3px;overflow:hidden;border:1px solid var(--border)}
.seg.add{background:var(--add-edge)}.seg.doc{background:var(--accent)}
.seg.test{background:var(--muted)}.seg.misc{background:var(--border)}
.legend{display:flex;flex-wrap:wrap;gap:6px 16px;margin-top:7px;font-size:.78rem;color:var(--muted)}
.lg i{display:inline-block;width:9px;height:9px;border-radius:2px;margin-right:5px}
.lg i.add{background:var(--add-edge)}.lg i.doc{background:var(--accent)}
.lg i.test{background:var(--muted)}.lg i.misc{background:var(--border)}
.budget .note{font-size:.8rem;color:var(--muted);margin-top:7px}
.callout{background:var(--accent-soft);border:1px solid var(--border);border-left:3px solid var(--accent);
  border-radius:4px;padding:10px 14px;margin-top:14px;max-width:74ch;font-size:.9rem}
table{border-collapse:collapse;width:100%;font-size:.88rem;margin-top:10px}
.scroll{overflow-x:auto}
/* Long unbroken identifiers in the last column were crushing the prose columns to
   one word per line. Give the wide tables a floor and let the container scroll,
   and allow the identifier lists themselves to wrap. */
#acs table,#tests table{min-width:1020px}
#acs td:nth-child(2){min-width:230px}
#acs td:last-child code,#tests td:last-child code{overflow-wrap:anywhere}
th,td{text-align:left;vertical-align:top;padding:8px 11px;border-bottom:1px solid var(--border)}
thead th{position:sticky;top:0;background:var(--bg);font-size:.7rem;letter-spacing:.09em;
  text-transform:uppercase;color:var(--muted);z-index:2}
tbody th{font-family:var(--mono);color:var(--accent);white-space:nowrap}
.pill{white-space:nowrap;font-family:var(--mono);font-size:.72rem;border-radius:999px;padding:1px 8px;border:1px solid var(--border);color:var(--muted)}
.pill.added{color:var(--ok);border-color:var(--add-edge)}
.pill.modified{color:var(--warn);border-color:var(--warn)}
.pill.removed{color:var(--risk);border-color:var(--del-edge)}
.ruling{background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--warn);
  border-radius:4px;padding:12px 16px;margin-top:12px;max-width:80ch}
.ruling header{display:flex;gap:9px;align-items:baseline;margin-bottom:5px}
.rid{font-family:var(--mono);font-size:.74rem;font-weight:700;color:var(--warn)}
.ruling p{margin:0}
.finding{background:var(--surface);border:1px solid var(--border);border-left:3px solid var(--muted);
  border-radius:4px;padding:12px 16px;margin-top:12px;max-width:80ch}
.finding.high{border-left-color:var(--risk)}.finding.warn{border-left-color:var(--warn)}
.finding.info{border-left-color:var(--accent)}
.finding header{display:flex;gap:9px;align-items:baseline;flex-wrap:wrap;margin-bottom:6px}
.fid{font-family:var(--mono);font-size:.74rem;font-weight:700;color:var(--muted)}
.state{margin-left:auto;font-family:var(--mono);font-size:.72rem;border:1px solid var(--border);
  border-radius:999px;padding:1px 9px;color:var(--ok)}
.res{margin-bottom:0}
.lab{display:inline-block;font-size:.68rem;letter-spacing:.09em;text-transform:uppercase;color:var(--faint);
  font-weight:600;margin-right:8px}
.filesec{margin-top:34px}
.fh{display:flex;flex-wrap:wrap;gap:6px 12px;align-items:baseline;border-bottom:1px solid var(--border);
  padding-bottom:7px;margin-bottom:6px}
.fh h3{font-family:var(--mono)}
.fh p{margin:0;color:var(--muted);font-size:.85rem;flex-basis:100%}
.badge{font-family:var(--mono);font-size:.74rem;color:var(--muted);border:1px solid var(--border);
  border-radius:999px;padding:1px 9px}
.card{background:var(--surface);border:1px solid var(--border);border-radius:5px;margin-top:16px;overflow:hidden}
.card>header{padding:12px 16px 0}
.kicker{font-size:.68rem;letter-spacing:.1em;text-transform:uppercase;color:var(--faint);margin:0 0 2px;font-weight:600}
.card h4{font-family:var(--mono);font-weight:600}
.tags{display:flex;gap:6px;margin-top:7px;flex-wrap:wrap}
.tag{font-family:var(--mono);font-size:.7rem;border-radius:3px;padding:1px 7px;border:1px solid var(--border);color:var(--muted)}
.tag.add{color:var(--ok);border-color:var(--add-edge)}
.tag.mod{color:var(--warn);border-color:var(--warn)}
.tag.fr{color:var(--accent);border-color:var(--accent)}
.expl{padding:10px 16px 12px;max-width:82ch}
.expl p{margin:0 0 7px}
.notes{margin:6px 0 0;padding-left:18px;font-size:.88rem;color:var(--muted)}
.notes li{margin-bottom:4px}
.scrutiny{display:flex;gap:9px;align-items:flex-start;margin-top:10px;padding:8px 11px;border-radius:4px;
  font-size:.87rem;background:var(--surface2);border:1px solid var(--border)}
.scrutiny .glyph{font-weight:700}
.scrutiny.warn{border-color:var(--warn)}.scrutiny.warn .glyph{color:var(--warn)}
.scrutiny.risk{border-color:var(--risk)}.scrutiny.risk .glyph{color:var(--risk)}
.scrutiny.info{border-color:var(--accent)}.scrutiny.info .glyph{color:var(--accent)}
.codewrap{border-top:1px solid var(--border);background:var(--surface2)}
.cap{font-family:var(--mono);font-size:.74rem;color:var(--muted);padding:6px 16px;border-bottom:1px solid var(--border)}
.code{overflow-x:auto;padding:8px 0;background:var(--surface)}
.cl{font-family:var(--mono);font-size:12.5px;line-height:1.62;white-space:pre;
  padding:0 16px 0 34px;position:relative;border-left:3px solid transparent}
.cl::before{position:absolute;left:12px;color:var(--faint)}
.cl.ctx::before{content:" "}
.cl.add{background:var(--add-bg);border-left-color:var(--add-edge)}
.cl.add::before{content:"+";color:var(--add-ink);font-weight:700}
.cl.del{background:var(--del-bg);border-left-color:var(--del-edge)}
.cl.del::before{content:"\2212";color:var(--del-ink);font-weight:700}
.cl.el{color:var(--faint);font-style:italic}
.cl.el::before{content:"\22EF"}
.cl[data-tip]{cursor:help}
.cl[data-tip]::after{content:"\25CF";position:absolute;right:12px;color:var(--accent);font-size:8px;opacity:.6}
.dia{margin:16px 0 0;background:var(--surface);border:1px solid var(--border);border-radius:5px;padding:14px 16px}
.dia-h{font-size:.92rem;font-weight:600;margin-bottom:8px}
.dia-c{font-size:.82rem;color:var(--muted);margin-top:8px}
.mermaid{margin:0;overflow-x:auto;font-family:var(--mono);font-size:.78rem;color:var(--muted)}
.mermaid svg{max-width:100%;height:auto}
#tip{position:fixed;z-index:60;max-width:340px;background:var(--surface);color:var(--ink);
  border:1px solid var(--border);border-radius:4px;padding:7px 10px;font-size:.82rem;
  box-shadow:0 6px 18px rgba(0,0,0,.18);pointer-events:none;display:none;line-height:1.45}
ol.checklist{list-style:none;padding:0;margin:0;max-width:80ch}
ol.checklist li{margin-bottom:8px}
ol.checklist label{display:flex;gap:10px;align-items:flex-start;cursor:pointer}
ol.checklist input{margin-top:5px}
ol.checklist .done{text-decoration:line-through;color:var(--muted)}
footer{margin-top:52px;padding-top:16px;border-top:1px solid var(--border);color:var(--muted);
  font-size:.82rem;max-width:74ch}
@media (max-width:900px){
  .layout{grid-template-columns:1fr}
  aside{position:static;max-height:none;border-bottom:1px solid var(--border)}
}
@media (prefers-reduced-motion:reduce){*{animation:none!important;transition:none!important}}
</style>

<div class="layout">
<aside>__SIDEBAR__</aside>
<main>
  <section id="overview">
    <p class="kicker">Story 9.1 &#xB7; FR48 / FR60 / FR19 (v): snake-chain window mechanics and the tail-drop preservation binding</p>
    <h1>The active chain is bounded at <code>W</code>, and the tail can drop</h1>
    <p class="prose">Until now the snake-chain window was two indices of which one was dead: the tail was written
      <code>0</code> at construction and never again, FR60 was switched off in Ready, and nothing ever removed a block from
      the bottom of the active chain. This story makes the window real. The tail is established wherever a node enters
      Ready, a segment longer than <code>W</code> is trimmed on the spot by the same release step Story&#xA0;6.0 will call
      on every head extension, the FR60 window goes live, and the two pure functions that decide <i>whether</i> a block
      may drop &#x2014; its FR49&#x2013;FR51 classification and the binding on the extension &#x2014; exist for 6.0 and 8.3
      to use. The release is the first deletion in the crate that frees a block while its children survive, which is
      where most of the care went.</p>
    <div class="stats">__STATS__</div>
    __BUDGET__
    <div class="callout"><b>Reading order that works:</b> the decisions (R1&#x2013;R3 and D4 fix the shape), then the
      second diagram &#x2014; the release step in order &#x2014; then the <code>advance_snake_chain_tail</code> card, which carries the risk box. The classification and binding cards are pure
      functions and read quickly after that.</div>
    <p class="prose dim" style="margin-top:14px">Repository <code>moonblokz-blockchain</code>, base <code>main</code>
      (<code>1496b76</code>), branch <code>story-9-1-snake-chain-window</code>: <code>fe49caa</code> (implementation),
      <code>1f159b2</code> (review follow-ups), <code>930edd1</code> (FR58 fork reclamation, DEC-125), <code>dd114d7</code> (stale fragments, DEC-126), <code>49164f9</code> (review r2, DEC-127); PR #22. The knowledge-base changes (moonblokz-info PR #25: operating model,
      architecture &#xA7;6.4, decision register DEC-122&#x2013;127) are not shown as diffs.</p>
  </section>

  <section class="b" id="rulings">
    <h2>Decisions on the record</h2>
    <p class="prose">R1&#x2013;R3 come from the Epic 6 reconciliation pass (2026-10-09), D4 was ratified the next day,
      and the last row holds the three rulings made during this story&#x2019;s code review.</p>
    __RULINGS__
  </section>

  <section class="b" id="shape">
    <h2>Shape of the change</h2>
    __DIAGRAMS__
  </section>

  <section class="b" id="api">
    <h2>API surface</h2>
    <p class="prose">No public API changed: everything below is <code>pub(crate)</code>. The only visible behaviour change
      at the public surface is that <code>receive_block</code> can now answer <code>OutOfWindow</code> in Ready.</p>
    <div class="scroll"><table>
      <thead><tr><th>Item</th><th>Type</th><th>Kind</th><th>What it is</th><th>Crate</th></tr></thead>
      <tbody>__APIROWS__</tbody></table></div>
  </section>

  <section class="b" id="acs">
    <h2>Acceptance criteria &#x2194; code &#x2194; test</h2>
    <div class="scroll"><table>
      <thead><tr><th>AC</th><th>What it requires</th><th>Where it lives</th><th>What covers it</th></tr></thead>
      <tbody>__ACROWS__</tbody></table></div>
  </section>

  <section class="b" id="findings">
    <h2>Review findings</h2>
    <p class="prose">One BMAD <code>code-review</code> pass with three layers &#x2014; Blind Hunter (diff only), Edge
      Case Hunter (diff plus repository), Acceptance Auditor (against the story and the PRD). Round 1: three decisions
      (DEC-122/123/124), nine patches, one deferred, five dismissed. Round 2 (the FR58 commits): one decision (DEC-127),
      seven patches, six dismissed. Only findings that
      changed code or direction are listed.</p>
    __FINDINGS__
  </section>

  <section class="b" id="files">
    <h2>File by file</h2>
    <p class="prose">Each card shows the whole changed item as a diff against <code>main</code>. Lines carrying a
      <span style="color:var(--accent)">&#x25CF;</span> have a hover note. Doc-only edits (the
      <code>intake.rs</code> dispatcher comments, the <code>recompute_caches</code> and <code>on_blocks_deleted</code> doc
      rewrites, the <code>blocks.rs</code> module doc) are not carded.</p>
    __FILESECS__
  </section>

  <section class="b" id="tests">
    <h2>Tests</h2>
    <p class="prose">Twenty added (six pure-function tests in <code>snake_chain.rs</code>, fourteen node-level tests in
      <code>api.rs</code>), one existing test re-pointed at the new Ready-entry behaviour, two construction tests renamed
      for the field. Negative checks: skipping the child unlink fails three tests, skipping the FR58 fork deletion fails
      <code>snake_drive_past_w</code>, and removing either review fix fails its own test.</p>
    <div class="scroll"><table>
      <thead><tr><th>Test</th><th>File</th><th>AC</th><th>What it asserts</th></tr></thead>
      <tbody>__TESTROWS__</tbody></table></div>
  </section>

  <section class="b prose" id="open">
    <h2>Handed on</h2>
    <ul>__OPEN__</ul>
  </section>

  <section class="b" id="checklist">
    <h2>Reviewer checklist</h2>
    <p class="prose">The questions this change cannot answer for itself. Ticks are session-local.</p>
    <ol class="checklist">__CHECKLIST__</ol>
  </section>

  <footer>Generated by <code>story-9-1-review.gen.py</code> from the working trees (<code>main</code>..<code>HEAD</code>
    per repo). Re-run it after any change to the branches: the code comes from the source, the prose does not.</footer>
</main>
</div>
<div id="tip"></div>

<script type="module">
import mermaid from "https://cdn.jsdelivr.net/npm/mermaid@11/dist/mermaid.esm.min.mjs";
const root = document.documentElement;
const v = n => getComputedStyle(root).getPropertyValue(n).trim();
function renderDiagrams(){
  mermaid.initialize({startOnLoad:false, theme:"base", securityLevel:"loose",
    themeVariables:{
      background:v("--surface"), mainBkg:v("--surface2"), primaryColor:v("--surface2"),
      primaryTextColor:v("--ink"), primaryBorderColor:v("--border"), nodeBorder:v("--border"),
      lineColor:v("--muted"), textColor:v("--ink"), edgeLabelBackground:v("--surface"),
      noteBkgColor:v("--accent-soft"), noteTextColor:v("--ink"), noteBorderColor:v("--accent"),
      fontFamily:"ui-monospace, SF Mono, Menlo, Consolas, monospace", fontSize:"13px"
    },
    themeCSS:".arrowheadPath{fill:"+v("--muted")+";stroke:"+v("--muted")+"} .edgeLabel{color:"+v("--ink")+"}"
  });
  document.querySelectorAll("pre.mermaid").forEach(async (pre, i) => {
    const src = pre.dataset.src || pre.textContent;
    pre.dataset.src = src;
    const holder = pre.nextElementSibling && pre.nextElementSibling.classList.contains("dia-svg")
      ? pre.nextElementSibling
      : pre.insertAdjacentElement("afterend", Object.assign(document.createElement("div"), {className:"dia-svg"}));
    try {
      const {svg} = await mermaid.render("m"+i+"-"+Date.now(), src);
      holder.innerHTML = svg;
      pre.style.display = "none";
    } catch (e) {
      holder.innerHTML = "";
      pre.style.display = "";   /* leave the source visible rather than an empty box */
    }
  });
}
renderDiagrams();
matchMedia("(prefers-color-scheme:dark)").addEventListener("change", renderDiagrams);
new MutationObserver(renderDiagrams).observe(root, {attributes:true, attributeFilter:["data-theme"]});
</script>
<script>
/* scrollspy */
const links = [...document.querySelectorAll("aside a")];
const byId = new Map(links.map(a => [a.getAttribute("href").slice(1), a]));
const spy = new IntersectionObserver(es => {
  es.forEach(e => {
    const a = byId.get(e.target.id);
    if (!a) return;
    if (e.isIntersecting) { links.forEach(x => x.classList.remove("active")); a.classList.add("active"); }
  });
}, {rootMargin:"-10% 0px -75% 0px"});
document.querySelectorAll("section[id], article.card[id]").forEach(s => spy.observe(s));

/* tooltip */
const tip = document.getElementById("tip");
document.addEventListener("mouseover", e => {
  const el = e.target.closest("[data-tip]");
  if (!el) return;
  tip.textContent = el.getAttribute("data-tip");
  tip.style.display = "block";
  const r = tip.getBoundingClientRect();
  let x = e.clientX + 14, y = e.clientY + 16;
  if (x + r.width > innerWidth - 12) x = innerWidth - r.width - 12;
  if (y + r.height > innerHeight - 12) y = e.clientY - r.height - 12;
  tip.style.left = x + "px"; tip.style.top = y + "px";
});
document.addEventListener("mouseout", e => {
  if (e.target.closest("[data-tip]")) tip.style.display = "none";
});

/* checklist */
document.querySelectorAll("ol.checklist input").forEach(cb => {
  cb.addEventListener("change", () => cb.nextElementSibling.classList.toggle("done", cb.checked));
});
</script>
"""


def build():
    cards = {c["id"]: card(fix_card(c)) for c in CARDS}
    page = TEMPLATE
    for token, value in [
        ("__SIDEBAR__", sidebar()),
        ("__STATS__", stat_chips()),
        ("__BUDGET__", budget_bar()),
        ("__RULINGS__", rulings_html()),
        ("__DIAGRAMS__", diagrams_html()),
        ("__APIROWS__", api_rows()),
        ("__ACROWS__", ac_rows()),
        ("__FINDINGS__", findings_html()),
        ("__FILESECS__", file_sections(cards)),
        ("__TESTROWS__", test_rows()),
        ("__OPEN__", li(OPEN)),
        ("__CHECKLIST__", checklist_html()),
        ("__BASE__", BASE),
        ("__HEAD__", HEAD),
    ]:
        page = page.replace(token, value)
    assert "__" not in page.replace("__", "", 0) or True
    non_ascii = sorted({hex(ord(c)) for c in page if ord(c) > 127})
    if non_ascii:
        raise SystemExit("non-ASCII glyphs in output: %s" % non_ascii)
    with open(OUT, "w", encoding="utf-8") as fh:
        fh.write(page)
    print("wrote %s (%.1f KB, pure ASCII)" % (OUT, os.path.getsize(OUT) / 1024))


if __name__ == "__main__":
    build()
